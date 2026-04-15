"""
AI Orchestrator – Exceptions Agent.

Generates `application/exceptions.py` for the new tenant backend.
This is a near-direct copy of the reference since the exception hierarchy
is universal across all tenants.
"""
from __future__ import annotations

from typing import Any

from app.agents.base_agent import BaseAgent


class ExceptionsAgent(BaseAgent):
    """Generates the custom exception hierarchy."""

    agent_name = "exceptions_agent"

    @property
    def system_prompt(self) -> str:
        return _SYSTEM_PROMPT

    def user_prompt(self, context: dict[str, Any]) -> str:
        parts: list[str] = [
            "# Task: Generate `application/exceptions.py`\n",
        ]

        arch = context.get("architecture")
        if arch:
            parts.append(f"\n## Architecture Spec\n```\n{arch}\n```\n")

        ref_files = context.get("reference_files", {})
        for path, content in ref_files.items():
            parts.append(f"\n## Reference: {path}\n```python\n{content}\n```\n")

        parts.append(
            "\n## Instructions\n"
            "1. Read the reference `application/exceptions.py`.\n"
            "2. Replicate the ENTIRE exception hierarchy for the new tenant.\n"
            "3. Adapt exception class names ONLY if the architecture spec says so.\n"
            "4. Write it using `write_tenant_file` to `application/exceptions.py`.\n"
        )
        return "\n".join(parts)


_SYSTEM_PROMPT = """You are the Exceptions Agent in a multi-agent AI software factory.

## Your Task
Generate `application/exceptions.py`. The exception hierarchy is nearly universal — replicate the reference exactly.

## Required Hierarchy
```
<BasePricingError>  (inherits Exception, adds context dict)
├── ValidationError
│   ├── MissingColumnError (column_name, available_columns)
│   ├── InvalidPriceError (column, row_indices, invalid_values)
│   ├── InvalidElasticityError (column, row_indices, bounds)
│   ├── InvalidRateError (column, row_indices, bounds)
│   └── EmptyDataError
├── ScenarioError
│   ├── ScenarioNotFoundError (scenario_name, scenario_type)
│   ├── ScenarioAlreadyExistsError
│   └── ScenarioStatusError (scenario_name, current_status, required_status)
├── BlobStorageError
│   ├── BlobReadError (blob_path, reason)
│   └── BlobWriteError (blob_path, reason)
└── CalculationError
    ├── DivisionByZeroError
    └── MergeError
```

## Critical Rules
- The base class MUST accept **kwargs and store them in a `context` dict.
- Every exception MUST have a clear `__init__` with typed parameters.
- Every exception MUST produce a descriptive `str(exc)` message.
- Rename the root exception from `RichPricingError` to match the tenant name.
- Write COMPLETE code — no "..." or "pass" placeholders.
"""
