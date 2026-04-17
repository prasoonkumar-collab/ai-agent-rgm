"""
AI Orchestrator – Multi-Agent Software Factory Pipeline.

Implements the full pipeline:
  Phase 1: Ingest & Normalize (deterministic, no LLM)
  Phase 2: Architecture Synthesis (architecture_agent)
  Phase 3: Dependency-Ordered Code Generation (10 specialist agents)
  Phase 4: Verification & Repair Loop

Agent execution order respects dependencies:
  storage → exceptions → models → validators → serializers →
  calculations → views → urls
"""
from __future__ import annotations

import logging
import os
import time
import uuid
from pathlib import Path
from typing import Any

from app.agents.architecture_agent import ArchitectureAgent
from app.agents.base_agent import AgentResult
from app.agents.calculations_agent import CalculationsAgent
from app.agents.exceptions_agent import ExceptionsAgent
from app.agents.models_agent import ModelsAgent
from app.agents.serializers_agent import SerializersAgent
from app.agents.storage_agent import StorageAgent
from app.agents.urls_agent import URLsAgent
from app.agents.validators_agent import ValidatorsAgent
from app.agents.views_agent import ViewsAgent
from app.core.config import get_settings
from app.ingestion.business_context_parser import parse_business_context
from app.ingestion.csv_profiler import profile_csv
from app.ingestion.requirements_parser import parse_requirements
from app.schemas.generator import (
    TenantOnboardingRequest,
    TenantOnboardingResponse,
)
from app.schemas.ingestion import (
    DataProfile,
    NormalizedBusinessContext,
    NormalizedRequirements,
    TenantArchitecture,
)
from app.verification.repair_router import route_failures
from app.verification.runner import VerificationRunner

logger = logging.getLogger(__name__)
settings = get_settings()


# ============================================================================
# Agent Execution Order (dependency graph as a flat list)
# ============================================================================
AGENT_ORDER = [
    "storage_agent",         # Settings, Config, DatabricksWorkspace — no deps
    "exceptions_agent",      # Exception hierarchy — no deps
    "models_agent",          # ORM models — depends on settings/exceptions
    "validators_agent",      # Validation — depends on exceptions
    "serializers_agent",     # Swagger serializers — depends on models
    "calculations_agent",    # Calc engine (6 files) — depends on models/exceptions/validators
    "views_agent",           # API views — depends on ALL above
    "urls_agent",            # URL routing — depends on views
]

# Map agent names to their classes
AGENT_CLASSES: dict[str, type] = {
    "storage_agent": StorageAgent,
    "exceptions_agent": ExceptionsAgent,
    "models_agent": ModelsAgent,
    "validators_agent": ValidatorsAgent,
    "serializers_agent": SerializersAgent,
    "calculations_agent": CalculationsAgent,
    "views_agent": ViewsAgent,
    "urls_agent": URLsAgent,
}


# ============================================================================
# Phase 1: Ingestion (Deterministic — No LLM)
# ============================================================================

async def ingest_tenant_data(
    csv_path: str | None = None,
    requirements_path: str | None = None,
    business_context_path: str | None = None,
) -> dict[str, Any]:
    """Ingest and normalize all tenant input files.

    Returns
    -------
    dict with keys: data_profile, requirements, business_context
    """
    result: dict[str, Any] = {}

    if csv_path and os.path.exists(csv_path):
        logger.info("Phase 1: Profiling CSV: %s", csv_path)
        result["data_profile"] = profile_csv(csv_path)
    else:
        logger.warning("No CSV file provided or file not found: %s", csv_path)
        result["data_profile"] = None

    if requirements_path and os.path.exists(requirements_path):
        logger.info("Phase 1: Parsing requirements: %s", requirements_path)
        result["requirements"] = parse_requirements(requirements_path)
    else:
        logger.warning("No requirements file provided or file not found: %s", requirements_path)
        result["requirements"] = None

    if business_context_path and os.path.exists(business_context_path):
        logger.info("Phase 1: Parsing business context: %s", business_context_path)
        result["business_context"] = parse_business_context(business_context_path)
    else:
        logger.warning("No business context file provided or file not found: %s", business_context_path)
        result["business_context"] = None

    return result


# ============================================================================
# Phase 2: Architecture Synthesis
# ============================================================================

async def synthesize_architecture(
    target_dir: str,
    tenant_name: str,
    ingested_data: dict[str, Any],
    blueprint_path: str | None = None,
) -> AgentResult:
    """Run the Architecture Agent to produce architecture.yaml."""
    logger.info("Phase 2: Synthesizing architecture for '%s'", tenant_name)

    agent = ArchitectureAgent(
        target_dir=target_dir,
        blueprint_path=blueprint_path,
    )

    context = {
        "tenant_name": tenant_name,
        "data_profile": ingested_data.get("data_profile"),
        "requirements": ingested_data.get("requirements"),
        "business_context": ingested_data.get("business_context"),
    }

    return await agent.run(context)


# ============================================================================
# Phase 3: Code Generation (Dependency-Ordered)
# ============================================================================

async def generate_code(
    target_dir: str,
    architecture_yaml: str,
) -> list[AgentResult]:
    """Run all specialist agents in dependency order.

    Parameters
    ----------
    target_dir : str
        Path to the new tenant's backend directory.
    architecture_yaml : str
        Raw YAML content of the architecture spec.

    Returns
    -------
    list[AgentResult]
        Results from each agent, in execution order.
    """
    results: list[AgentResult] = []
    prior_outputs: dict[str, str] = {}

    for agent_name in AGENT_ORDER:
        agent_class = AGENT_CLASSES.get(agent_name)
        if not agent_class:
            logger.error("Unknown agent: %s", agent_name)
            continue

        logger.info(
            "Phase 3: Running %s (%d/%d)",
            agent_name,
            len(results) + 1,
            len(AGENT_ORDER),
        )

        agent = agent_class(
            target_dir=target_dir,
            prior_outputs=prior_outputs.copy(),
        )

        context = {"architecture": architecture_yaml}
        result = await agent.run(context)
        results.append(result)

        if not result.success:
            logger.error(
                "Agent %s FAILED: %s — continuing pipeline",
                agent_name,
                result.error,
            )
            continue

        # Collect outputs for downstream agents
        for file_path in result.files_written:
            full_path = os.path.join(target_dir, file_path)
            if os.path.exists(full_path):
                try:
                    with open(full_path, "r", encoding="utf-8") as f:
                        prior_outputs[file_path] = f.read()
                except Exception:
                    pass

    return results


# ============================================================================
# Phase 4: Verification & Repair
# ============================================================================

async def verify_and_repair(
    target_dir: str,
    architecture_yaml: str,
    project_name: str,
    max_retries: int | None = None,
) -> dict[str, Any]:
    """Run verification checks and repair loop.

    Parameters
    ----------
    target_dir : str
    architecture_yaml : str
    project_name : str
        Django project name.
    max_retries : int | None
        Max repair iterations (defaults to settings.MAX_REPAIR_RETRIES).

    Returns
    -------
    dict
        {"passed": bool, "checks": list, "repair_iterations": int}
    """
    max_retries = max_retries or settings.MAX_REPAIR_RETRIES
    runner = VerificationRunner(target_dir=target_dir, project_name=project_name)

    for attempt in range(max_retries + 1):
        logger.info("Phase 4: Verification attempt %d/%d", attempt + 1, max_retries + 1)
        result = runner.run_all_checks()

        if result.all_passed:
            logger.info("Phase 4: ALL checks passed! ✓")
            return {
                "passed": True,
                "checks": [
                    {
                        "type": c.check_type.value,
                        "passed": c.passed,
                        "errors": c.errors,
                    }
                    for c in result.checks
                ],
                "repair_iterations": attempt,
            }

        if attempt == max_retries:
            logger.warning("Phase 4: Max repair retries reached. Some checks still failing.")
            break

        # Route failures to agents
        failed_checks = [c for c in result.checks if not c.passed]
        repair_tasks = route_failures(failed_checks)

        if not repair_tasks:
            logger.warning("Phase 4: Failures found but no repair tasks generated.")
            break

        # Re-run failing agents with error context
        prior_outputs: dict[str, str] = {}
        for task in repair_tasks:
            agent_class = AGENT_CLASSES.get(task.agent_name)
            if not agent_class:
                continue

            logger.info(
                "Phase 4: Repairing %s (file: %s, %d errors)",
                task.agent_name,
                task.file_path,
                len(task.error_messages),
            )

            agent = agent_class(
                target_dir=target_dir,
                prior_outputs=prior_outputs,
            )

            repair_context = {
                "architecture": architecture_yaml,
                "repair_mode": True,
                "errors": task.error_messages,
                "file_to_fix": task.file_path,
            }

            await agent.run(repair_context)

    # Final result after all retries
    final_result = runner.run_all_checks()
    return {
        "passed": final_result.all_passed,
        "checks": [
            {
                "type": c.check_type.value,
                "passed": c.passed,
                "errors": c.errors,
            }
            for c in final_result.checks
        ],
        "repair_iterations": max_retries,
    }


# ============================================================================
# Main Orchestrator Entry Point
# ============================================================================

async def orchestrate_tenant_generation(
    request: TenantOnboardingRequest,
    blueprint_path: str | None = None,
    raw_tenant_payload: str | None = None,
) -> TenantOnboardingResponse:
    """Full end-to-end pipeline for generating a tenant backend.

    Pipeline:
      1. Ingest & normalize input data (deterministic)
      2. Synthesize architecture (LLM)
      3. Generate code via specialist agents (LLM)
      4. Verify & repair (deterministic + LLM repair)
    """
    start_time = time.time()
    request_id = str(uuid.uuid4())
    target_dir = request.target_backend_dir or f"../{request.tenant_name}-backend"
    tenant_name = request.tenant_name

    logger.info(
        "=== PIPELINE START: %s (request_id=%s) ===",
        tenant_name,
        request_id,
    )

    # Ensure target directory exists
    os.makedirs(target_dir, exist_ok=True)

    all_files: list[str] = []
    agent_results: list[dict[str, Any]] = []

    try:
        # ── Phase 1: Ingestion ────────────────────────────────────────
        ingested = await ingest_tenant_data(
            csv_path=getattr(request, "csv_path", None),
            requirements_path=getattr(request, "requirements_path", None),
            business_context_path=getattr(request, "business_context_path", None),
        )

        # ── Phase 2: Architecture Synthesis ───────────────────────────
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        bp_path = blueprint_path or os.path.join(
            base_dir, "blueprints", "rich_foods_architecture.yaml"
        )

        arch_result = await synthesize_architecture(
            target_dir=target_dir,
            tenant_name=tenant_name,
            ingested_data=ingested,
            blueprint_path=bp_path,
        )

        agent_results.append({
            "agent": "architecture_agent",
            "success": arch_result.success,
            "files": arch_result.files_written,
            "tokens": arch_result.tokens_used,
        })

        # Load architecture YAML for downstream agents
        arch_yaml_path = os.path.join(target_dir, "architecture.yaml")
        architecture_yaml = ""
        if os.path.exists(arch_yaml_path):
            with open(arch_yaml_path, "r", encoding="utf-8") as f:
                architecture_yaml = f.read()
        else:
            logger.warning("Architecture YAML not generated — using raw blueprint")
            if os.path.exists(bp_path):
                with open(bp_path, "r", encoding="utf-8") as f:
                    architecture_yaml = f.read()

        # ── Phase 3: Code Generation ──────────────────────────────────
        code_results = await generate_code(
            target_dir=target_dir,
            architecture_yaml=architecture_yaml,
        )

        for r in code_results:
            agent_results.append({
                "agent": r.agent_name,
                "success": r.success,
                "files": r.files_written,
                "tokens": r.tokens_used,
            })
            all_files.extend(r.files_written)

        # ── Phase 4: Verification ─────────────────────────────────────
        # Infer the Django project name from the tenant name
        project_name = tenant_name.replace("-", "_").replace(" ", "_") + "_pricing_backend"

        verification = await verify_and_repair(
            target_dir=target_dir,
            architecture_yaml=architecture_yaml,
            project_name=project_name,
        )

        elapsed = round(time.time() - start_time, 2)

        # ── Phase 5: Record Success to Memory Bank ────────────────────
        if verification["passed"]:
            logger.info("Phase 5: Recording success to memory bank for all agents")
            for r in code_results:
                if r.success and r.files_written:
                    try:
                        agent_class = AGENT_CLASSES.get(r.agent_name)
                        if agent_class:
                            agent = agent_class(target_dir=target_dir)
                            agent._record_success(tenant_name, r.files_written)
                    except Exception as exc:
                        logger.warning(
                            "Could not record success for %s: %s",
                            r.agent_name, exc,
                        )

        logger.info(
            "=== PIPELINE COMPLETE: %s (%.2fs, %d files, verified=%s) ===",
            tenant_name,
            elapsed,
            len(all_files),
            verification["passed"],
        )

        return TenantOnboardingResponse(
            message=f"Pipeline completed in {elapsed}s. "
                    f"{'All checks passed ✓' if verification['passed'] else 'Some checks failed'}.",
            target_directory=target_dir,
            files_generated=all_files,
            request_id=request_id,
        )

    except Exception as exc:
        logger.exception("Pipeline failed for %s", tenant_name)
        return TenantOnboardingResponse(
            message=f"Pipeline failed: {str(exc)}",
            target_directory=target_dir,
            files_generated=all_files,
            request_id=request_id,
        )