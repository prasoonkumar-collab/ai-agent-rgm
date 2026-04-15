"""
AI Orchestrator – Repair Router.

Deterministically routes verification failures to the responsible agent
so it can re-generate the broken file with error context.

Routing logic:
  - Syntax errors → route to the agent that generated the file
  - Import errors → route to the file with the missing import
  - Django model errors → models_agent
  - Migration errors → models_agent
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass

from app.verification.runner import CheckResult, CheckType

logger = logging.getLogger(__name__)

# Map file patterns to responsible agents
_FILE_TO_AGENT: dict[str, str] = {
    "models.py": "models_agent",
    "exceptions.py": "exceptions_agent",
    "validators.py": "validators_agent",
    "serializers.py": "serializers_agent",
    "scenario_creation.py": "calculations_agent",
    "price_scenario_calculation.py": "calculations_agent",
    "helper_functions.py": "calculations_agent",
    "dynamic_filters.py": "calculations_agent",
    "views.py": "views_agent",
    "urls.py": "urls_agent",
    "settings/base.py": "storage_agent",
    "settings/environment.py": "storage_agent",
    "wrkspc_handler.py": "storage_agent",
    "middleware.py": "storage_agent",
    "auth_view.py": "storage_agent",
    "manage.py": "storage_agent",
    "requirements.txt": "storage_agent",
}


@dataclass
class RepairTask:
    """A repair task assigned to a specific agent."""
    agent_name: str
    file_path: str
    error_messages: list[str]
    context: str = ""  # additional context for the repair


def route_failures(check_results: list[CheckResult]) -> list[RepairTask]:
    """Route verification failures to responsible agents.

    Parameters
    ----------
    check_results : list[CheckResult]
        Failed check results from the verification runner.

    Returns
    -------
    list[RepairTask]
        Repair tasks grouped by agent, ready for re-execution.
    """
    tasks: dict[str, RepairTask] = {}

    for check in check_results:
        if check.passed:
            continue

        if check.check_type == CheckType.SYNTAX:
            _route_syntax_errors(check, tasks)
        elif check.check_type == CheckType.IMPORTS:
            _route_import_errors(check, tasks)
        elif check.check_type == CheckType.DJANGO_CHECK:
            _route_django_errors(check, tasks)
        elif check.check_type == CheckType.MIGRATIONS:
            _route_migration_errors(check, tasks)

    result = list(tasks.values())
    logger.info(
        "Routed %d repair tasks to %d agents: %s",
        len(result),
        len(set(t.agent_name for t in result)),
        [t.agent_name for t in result],
    )
    return result


# ---------------------------------------------------------------------------
# Routing helpers
# ---------------------------------------------------------------------------

def _route_syntax_errors(check: CheckResult, tasks: dict[str, RepairTask]) -> None:
    """Route syntax errors to the agent that generated the file."""
    for error in check.errors:
        file_path = error.split(":")[0].strip()
        agent = _resolve_agent(file_path)
        _add_task(tasks, agent, file_path, error)


def _route_import_errors(check: CheckResult, tasks: dict[str, RepairTask]) -> None:
    """Route import errors to the agent responsible for the missing module."""
    for error in check.errors + check.warnings:
        # Try to extract the imported module path
        match = re.search(r"from\s+([\w.]+)\s+import", error)
        if match:
            module_path = match.group(1).replace(".", "/") + ".py"
            agent = _resolve_agent(module_path)
        else:
            file_path = error.split(":")[0].strip()
            agent = _resolve_agent(file_path)
        _add_task(tasks, agent, error.split(":")[0].strip(), error)


def _route_django_errors(check: CheckResult, tasks: dict[str, RepairTask]) -> None:
    """Route Django system check errors."""
    for error in check.errors:
        # Django errors often mention the model or app
        if "models" in error.lower() or "field" in error.lower():
            _add_task(tasks, "models_agent", "application/models.py", error)
        elif "url" in error.lower() or "view" in error.lower():
            _add_task(tasks, "views_agent", "application/views.py", error)
        else:
            _add_task(tasks, "storage_agent", "settings/base.py", error)


def _route_migration_errors(check: CheckResult, tasks: dict[str, RepairTask]) -> None:
    """Route migration errors — almost always a models issue."""
    for error in check.errors:
        _add_task(tasks, "models_agent", "application/models.py", error)


def _resolve_agent(file_path: str) -> str:
    """Resolve a file path to the responsible agent name."""
    file_path = file_path.replace("\\", "/")
    for pattern, agent in _FILE_TO_AGENT.items():
        if pattern in file_path:
            return agent
    # Default: storage agent handles unknown files
    return "storage_agent"


def _add_task(
    tasks: dict[str, RepairTask],
    agent_name: str,
    file_path: str,
    error: str,
) -> None:
    """Add or append to a repair task for the given agent."""
    if agent_name not in tasks:
        tasks[agent_name] = RepairTask(
            agent_name=agent_name,
            file_path=file_path,
            error_messages=[error],
        )
    else:
        tasks[agent_name].error_messages.append(error)
