"""
AI Orchestrator – URLs Agent.

Generates `application/urls.py`. Simplest agent — maps endpoint names to views.
"""
from __future__ import annotations

from typing import Any

from app.agents.base_agent import BaseAgent


class URLsAgent(BaseAgent):
    """Generates the URL routing module."""

    agent_name = "urls_agent"

    @property
    def system_prompt(self) -> str:
        return _SYSTEM_PROMPT

    def user_prompt(self, context: dict[str, Any]) -> str:
        parts: list[str] = [
            "# Task: Generate `application/urls.py`\n",
        ]

        arch = context.get("architecture")
        if arch:
            parts.append(f"\n## Architecture Spec\n```\n{arch}\n```\n")

        ref_files = context.get("reference_files", {})
        for path, content in ref_files.items():
            parts.append(f"\n## Reference: {path}\n```python\n{content}\n```\n")

        for path, content in self.prior_outputs.items():
            if "views" in path:
                parts.append(f"\n## Already Generated: {path}\n```python\n{content}\n```\n")

        parts.append(
            "\n## Instructions\n"
            "1. Read the reference `application/urls.py`.\n"
            "2. Map ALL endpoints from the architecture spec to generated view functions.\n"
            "3. Write using `write_tenant_file` to `application/urls.py`.\n"
        )
        return "\n".join(parts)


_SYSTEM_PROMPT = """You are the URLs Agent in a multi-agent AI software factory.

## Your Task
Generate `application/urls.py` that maps URL patterns to view functions.

## Pattern
```python
from django.urls import path
from application import views

urlpatterns = [
    # ── Scenario Library ─────────────────────────────────
    path('getAllScenariosData', views.get_all_scenarios_data, name='get-all-scenarios'),
    ...
]
```

## Critical Rules
- Function names in views.py use snake_case: `get_all_scenarios_data`
- URL names use kebab-case: `name='get-all-scenarios'`
- URL paths use camelCase: `'getAllScenariosData'`
- Group URLs with section comments (Scenario Library, Step 1, Step 2, Step 3)
- MUST match the view function names in the already-generated views.py
"""
