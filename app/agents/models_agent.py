"""
AI Orchestrator – Models Agent.

Generates `application/models.py` for the new tenant backend by:
  1. Reading the reference models.py from rich-pricing-backend
  2. Applying the tenant architecture spec (different filter fields, KPI fields, etc.)
  3. Preserving ALL patterns: UUID PKs, status state machine, to_dict(), covers_filter(), etc.
"""
from __future__ import annotations

from typing import Any

from app.agents.base_agent import BaseAgent


class ModelsAgent(BaseAgent):
    """Generates Django ORM models for the new tenant."""

    agent_name = "models_agent"

    @property
    def system_prompt(self) -> str:
        return _SYSTEM_PROMPT

    def user_prompt(self, context: dict[str, Any]) -> str:
        parts: list[str] = [
            "# Task: Generate `application/models.py`\n",
        ]

        # Architecture spec
        arch = context.get("architecture")
        if arch:
            parts.append(f"\n## Architecture Spec\n```\n{arch}\n```\n")

        # Reference files (auto-loaded by base)
        ref_files = context.get("reference_files", {})
        for path, content in ref_files.items():
            parts.append(f"\n## Reference: {path}\n```python\n{content}\n```\n")

        # Prior outputs (exceptions.py may be available)
        for path, content in self.prior_outputs.items():
            if path.endswith(".py"):
                parts.append(f"\n## Already Generated: {path}\n```python\n{content}\n```\n")

        parts.append(
            "\n## Instructions\n"
            "1. Read the reference `application/models.py`.\n"
            "2. Generate the tenant's `application/models.py` following the architecture spec.\n"
            "3. Write it using `write_tenant_file` to `application/models.py`.\n"
        )
        return "\n".join(parts)


_SYSTEM_PROMPT = """You are the Models Agent in a multi-agent AI software factory.

## Your Task
Generate `application/models.py` for a new tenant backend. You MUST:

1. **Follow the reference exactly** — replicate every pattern:
   - UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
   - STATUS_DRAFT=1, STATUS_PROCESSING=2, STATUS_DELETED=0, STATUS_COMPLETE=3, STATUS_FAILED=4
   - STATUS_CHOICES with labels
   - BaseScenario → PriceScenario FK with CASCADE + related_name='price_scenarios'
   - Filter fields as TextField(blank=True, default='') — NOT ArrayField or JSONField
   - KPI fields as FloatField(null=True, blank=True)
   - CSV path fields as CharField(max_length=1000, blank=True)
   - Meta.db_table set to the SQL table name
   - Meta.ordering = ['-created_on']
   - __str__ method
   - to_dict() method that returns serializable dict
   - _parse_filter() helper for JSON-list filter fields
   - get_<filter>_list() methods for each filter field
   - covers_filter() method for Scenario Library filtering

2. **Adapt from the architecture spec**:
   - Use the tenant's filter fields (may differ from reference)
   - Use the tenant's KPI fields (may differ from reference)
   - Use the tenant's model names (if specified)
   - Add any extra models the architecture requires

3. **Imports**:
   ```python
   import json
   import uuid
   from django.db import models
   from authentication.models import Users
   from <project_name>.settings import CONST
   ```

## Critical Rules
- NEVER use ArrayField, JSONField, or M2M for filters — always TextField with JSON string.
- ALWAYS include the ForeignKey from Users (on_delete=DO_NOTHING, null=True)
- ALWAYS include PriceScenario.unique_together = ('base_scenario', 'scenario_name')
- ALWAYS include both year1 and year2 CSV path fields on PriceScenario
- The `to_dict()` method MUST return ALL fields including KPIs
- Write COMPLETE code — no "..." or "pass" placeholders

## Tool Usage
1. Use `read_reference_file` to read `application/models.py` from the reference.
2. Use `write_tenant_file` to write the generated models to `application/models.py`.
"""
