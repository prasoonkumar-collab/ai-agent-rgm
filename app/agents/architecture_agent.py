"""
AI Orchestrator – Architecture Agent.

The Architecture Agent is the FIRST specialist agent in the pipeline. It:
  1. Reads the golden blueprint YAML (rich_foods_architecture.yaml)
  2. Receives normalized DataProfile, Requirements, and BusinessContext
  3. Synthesizes a tenant-specific architecture specification
  4. Outputs a machine-checkable TenantArchitecture (YAML) that drives
     all downstream code-gen agents

The output architecture spec is NOT free-form text — it must parse into
a strict Pydantic TenantArchitecture schema. This enables downstream agents
to deterministically read their assignments from the architecture.
"""
from __future__ import annotations

import os
from typing import Any

import yaml
from google.genai import types

from app.agents.base_agent import BaseAgent
from app.schemas.ingestion import TenantArchitecture


class ArchitectureAgent(BaseAgent):
    """Synthesizes a tenant-specific architecture from blueprint + inputs."""

    agent_name = "architecture_agent"

    @property
    def system_prompt(self) -> str:
        return _SYSTEM_PROMPT

    def user_prompt(self, context: dict[str, Any]) -> str:
        parts: list[str] = [
            "# Task: Generate Tenant Architecture Specification\n",
        ]

        # Inject the golden blueprint
        ref_files = context.get("reference_files", {})
        for path, content in ref_files.items():
            parts.append(f"\n## Reference Blueprint ({path})\n```yaml\n{content}\n```\n")

        # Inject tenant data profile
        data_profile = context.get("data_profile")
        if data_profile:
            parts.append(f"\n## Data Profile\n```json\n{data_profile.model_dump_json(indent=2)}\n```\n")

        # Inject tenant requirements
        requirements = context.get("requirements")
        if requirements:
            parts.append(f"\n## Requirements\n```json\n{requirements.model_dump_json(indent=2)}\n```\n")

        # Inject business context
        business_context = context.get("business_context")
        if business_context:
            parts.append(
                f"\n## Business Context\n```json\n{business_context.model_dump_json(indent=2)}\n```\n"
            )

        # Inject the tenant name
        tenant_name = context.get("tenant_name", "unknown_tenant")
        parts.append(f"\n## Tenant Name\n{tenant_name}\n")

        parts.append(
            "\n## Output Instruction\n"
            "Generate the architecture YAML and write it using the `write_tenant_file` tool.\n"
            "The file MUST be written to: `architecture.yaml`\n"
            "Also read the reference backend files you need to understand patterns.\n"
        )

        return "\n".join(parts)

    @property
    def tool_definitions(self) -> list[types.Tool]:
        """Architecture agent gets the base tools + ability to read blueprint."""
        return [types.Tool(function_declarations=self._get_function_declarations())]

    async def run(self, context: dict[str, Any]) -> "AgentResult":
        """Run the architecture agent and parse the output spec."""
        result = await super().run(context)

        # If the agent wrote architecture.yaml, parse and validate it
        if result.success and "architecture.yaml" in result.files_written:
            arch_path = os.path.join(self.target_dir, "architecture.yaml")
            if os.path.exists(arch_path):
                try:
                    with open(arch_path, "r", encoding="utf-8") as f:
                        raw = yaml.safe_load(f.read())
                    if isinstance(raw, dict):
                        tenant_arch = TenantArchitecture(**raw)
                        result.llm_response = f"Architecture generated for {tenant_arch.tenant_name}"
                except Exception as exc:
                    result.llm_response += f"\n\nWarning: Architecture YAML did not validate: {exc}"

        return result


# ---------------------------------------------------------------------------
# System Prompt
# ---------------------------------------------------------------------------

_SYSTEM_PROMPT = """You are the Architecture Agent in a multi-agent AI software factory.

## Your Role
You synthesize a **tenant-specific architecture specification** by comparing:
1. A golden blueprint YAML (the reference architecture from an existing backend)
2. Tenant-specific data profile (CSV column analysis)
3. Tenant-specific requirements (YAML spec)
4. Tenant-specific business context (pricing logic, validation rules)

## Your Output
You MUST produce a single YAML file (`architecture.yaml`) that downstream code-generation agents will consume. The file MUST contain:

```yaml
tenant_name: "<name>"
reference_template: "rich_foods"

# What's different from the reference
diff:
  inherited:
    - "BaseScenario model"
    - "PriceScenario model"
    - "Status state machine (0-4)"
    - "UUID primary keys"
    - "Threading pattern"
    - "DatabricksWorkspace storage"
    - "Azure AD auth"
  modified:
    - component: "BaseScenario.filter_fields"
      before: ["outlet_type", "retailer", "division", "category", "ppg", "upc", "sub_segment", "manufacturer", "brand"]
      after: ["channel", "customer", "category", "brand", "pack_type"]
      reason: "Tenant data has different filter dimensions"
  added:
    - component: "PromotionScenario model"
      reason: "Tenant requires promotional pricing separate from base pricing"
  removed:
    - "VTM (Velocity Transfer Matrix) — not needed for this tenant"

models:
  - name: "BaseScenario"
    description: "..."
    table_name: "base_scenario_new"
    fields: [...]
    ...

endpoints:
  - method: "GET"
    path: "/api/getAllScenariosData"
    ...

formulas:
  - name: "net_revenue"
    formula: "gross_revenue - trade_spend"
    inputs: ["gross_revenue", "trade_spend"]
    output_column: "net_revenue"

config_columns:
  COL_RETAILER: "retailer"
  COL_CATEGORY: "category"
  ...

storage_conventions:
  base_prefix: "scenarios/{base_id}_{base_scenario_name}/"
  ...

file_structure:
  "application/models.py": "Django ORM models"
  "application/exceptions.py": "Exception hierarchy"
  "application/validators.py": "Input validation"
  ...
```

## Critical Rules
1. **Replicate + Adapt Strategy**: Start from the reference architecture and ONLY change what the tenant data/requirements demand. Do NOT invent new patterns.
2. **Machine-Checkable**: Every field must have concrete values — no placeholders or "TODO" items. Downstream agents parse this programmatically.
3. **Diff is Key**: The `diff` section tells humans AND agents exactly what changed. Be comprehensive.
4. **Config Columns**: Map EVERY column name from the tenant's CSV to the Config class constant. Missing mappings = broken code.
5. **Formulas**: List EVERY pricing formula. Use the reference's formula naming convention.
6. **File Structure**: List EVERY file that needs to be generated.

## Tool Usage
1. First, read the reference blueprint (already provided in context).
2. Use `read_reference_file` to examine specific reference backend files you need.
3. Synthesize the architecture.
4. Use `write_tenant_file` to write `architecture.yaml`.

## Do NOT
- Generate actual Python code (that's for downstream agents)
- Skip tenant-specific formulas or columns
- Assume anything not in the data profile or requirements
"""
