"""
AI Orchestrator – Validators Agent.

Generates `application/validators.py` for the new tenant backend.
Adapts validation logic per the tenant's column names and business rules.
"""
from __future__ import annotations

from typing import Any

from app.agents.base_agent import BaseAgent


class ValidatorsAgent(BaseAgent):
    """Generates input validation functions."""

    agent_name = "validators_agent"

    @property
    def system_prompt(self) -> str:
        return _SYSTEM_PROMPT

    def user_prompt(self, context: dict[str, Any]) -> str:
        parts: list[str] = [
            "# Task: Generate `application/validators.py`\n",
        ]

        arch = context.get("architecture")
        if arch:
            parts.append(f"\n## Architecture Spec\n```\n{arch}\n```\n")

        ref_files = context.get("reference_files", {})
        for path, content in ref_files.items():
            parts.append(f"\n## Reference: {path}\n```python\n{content}\n```\n")

        for path, content in self.prior_outputs.items():
            if "exceptions" in path:
                parts.append(f"\n## Already Generated: {path}\n```python\n{content}\n```\n")

        parts.append(
            "\n## Instructions\n"
            "1. Read the reference `application/validators.py` and `application/exceptions.py`.\n"
            "2. Adapt the validators for the tenant's column names.\n"
            "3. Ensure validators import from the generated exceptions module.\n"
            "4. Write it using `write_tenant_file` to `application/validators.py`.\n"
        )
        return "\n".join(parts)


_SYSTEM_PROMPT = """You are the Validators Agent in a multi-agent AI software factory.

## Your Task
Generate `application/validators.py` for a new tenant.

## Required Functions
1. **validate_base_df(df, label)** — Validates the master SKU DataFrame:
   - Required columns check → MissingColumnError
   - Positive base price check → InvalidPriceError
   - Elasticity bounds check → InvalidElasticityError
   - Rate range check (0-1 for COGS, trade, margins) → InvalidRateError
   - Empty DataFrame check → EmptyDataError

2. **validate_user_price_df(df, label)** — Validates user price input:
   - Required columns (retailer, upc, new_price) check
   - Positive new_price check → InvalidPriceError
   - Duplicate key check

3. **validate_scenario_name(name)** — String validation:
   - Length limits (1-255 chars)
   - Forbidden characters

4. **validate_week_range(start_year, start_week)** — Week validation:
   - Year range (2020-2030)
   - Week range (1-52)

5. **validate_output_df(df, label)** — Post-calculation sanity check:
   - No NaN/Inf in output columns
   - No negative revenue

## Critical Rules
- MUST import from `application.exceptions` (the generated one)
- Column names MUST match the architecture spec's config_columns
- Return None on success; raise typed exceptions on failure
- Every function MUST have a complete docstring
"""
