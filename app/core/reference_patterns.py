"""
AI Orchestrator – Reference Pattern Pack.

Maps each specialist agent to the specific reference files it must read
from the golden-template backend.  This ensures agents only receive the
context they need (separation of concerns) and never hallucinate patterns.

Usage
-----
>>> from app.core.reference_patterns import get_reference_files
>>> files = get_reference_files("models_agent")
>>> # ['application/models.py']
"""

from __future__ import annotations

from typing import Final


# ---------------------------------------------------------------------------
# Agent → reference file mapping
# ---------------------------------------------------------------------------
# Paths are relative to the reference backend root
# (e.g. c:/Users/prasoon.k.dp/Desktop/backend/Agent/rich-pricing-backend)

AGENT_REFERENCE_FILES: Final[dict[str, list[str]]] = {
    # Phase 2 — Architecture synthesis
    "architecture_agent": [
        "blueprints/rich_foods_architecture.yaml",
    ],

    # Phase 3 — Code generation (one agent per concern)
    "models_agent": [
        "application/models.py",
    ],
    "exceptions_agent": [
        "application/exceptions.py",
    ],
    "validators_agent": [
        "application/validators.py",
        "application/exceptions.py",
    ],
    "serializers_agent": [
        "application/models.py",
    ],
    "calculations_agent": [
        "application/scenario_builder/scenario_creation.py",
        "application/scenario_builder/price_scenario_calculation.py",
        "application/scenario_builder/helper_functions.py",
    ],
    "views_agent": [
        "application/views.py",
        "application/urls.py",
    ],
    "urls_agent": [
        "application/urls.py",
    ],
    "storage_agent": [
        "rich_pricing_backend/wrkspc_handler.py",
        "rich_pricing_backend/settings/base.py",
        "rich_pricing_backend/settings/environment.py",
    ],
    "dynamic_filters_agent": [
        "application/common/dynamic_filters.py",
    ],
    "settings_agent": [
        "rich_pricing_backend/settings/base.py",
        "rich_pricing_backend/settings/environment.py",
        "rich_pricing_backend/settings/__init__.py",
    ],
}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def get_reference_files(agent_name: str) -> list[str]:
    """Return the list of reference file paths for the given agent.

    Parameters
    ----------
    agent_name : str
        Canonical agent name (e.g. ``"models_agent"``).

    Returns
    -------
    list[str]
        Relative paths inside the reference backend.

    Raises
    ------
    KeyError
        If the agent name is not registered.
    """
    if agent_name not in AGENT_REFERENCE_FILES:
        raise KeyError(
            f"Unknown agent '{agent_name}'. "
            f"Registered agents: {sorted(AGENT_REFERENCE_FILES.keys())}"
        )
    return AGENT_REFERENCE_FILES[agent_name]


def get_all_agent_names() -> list[str]:
    """Return a sorted list of all registered agent names."""
    return sorted(AGENT_REFERENCE_FILES.keys())
