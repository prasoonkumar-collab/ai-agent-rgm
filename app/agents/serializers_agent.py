"""
AI Orchestrator – Serializers Agent.

Generates DRF serializers. Note: the reference Rich backend does NOT use
serializers heavily (it uses raw request.data). This agent generates minimal
serializers for Swagger documentation via drf-yasg.
"""
from __future__ import annotations

from typing import Any

from app.agents.base_agent import BaseAgent


class SerializersAgent(BaseAgent):
    """Generates DRF serializers for Swagger docs."""

    agent_name = "serializers_agent"

    @property
    def system_prompt(self) -> str:
        return _SYSTEM_PROMPT

    def user_prompt(self, context: dict[str, Any]) -> str:
        parts: list[str] = [
            "# Task: Generate `application/serializers.py`\n",
        ]

        arch = context.get("architecture")
        if arch:
            parts.append(f"\n## Architecture Spec\n```\n{arch}\n```\n")

        ref_files = context.get("reference_files", {})
        for path, content in ref_files.items():
            parts.append(f"\n## Reference: {path}\n```python\n{content}\n```\n")

        for path, content in self.prior_outputs.items():
            if "models" in path:
                parts.append(f"\n## Already Generated: {path}\n```python\n{content}\n```\n")

        parts.append(
            "\n## Instructions\n"
            "1. Read the generated `application/models.py`.\n"
            "2. Create serializers that match the architecture spec's endpoints.\n"
            "3. Write it using `write_tenant_file` to `application/serializers.py`.\n"
        )
        return "\n".join(parts)


_SYSTEM_PROMPT = """You are the Serializers Agent in a multi-agent AI software factory.

## Your Task
Generate `application/serializers.py` for Swagger/drf-yasg documentation.

## Required Serializers
1. **BaseScenarioCreateSerializer** — request body for creating a base scenario
2. **PriceScenarioCreateSerializer** — request body for creating a price scenario
3. **BaseScenarioSerializer** — response serializer (from to_dict())
4. **PriceScenarioSerializer** — response serializer
5. **Any additional serializers** from the architecture spec

## Pattern
```python
from rest_framework import serializers

class BaseScenarioCreateSerializer(serializers.Serializer):
    base_scenario_name = serializers.CharField(required=True, max_length=255)
    start_year = serializers.IntegerField(required=True)
    start_week = serializers.IntegerField(required=True)
    # filter fields as ListField(child=CharField(), required=False)
```

## Critical Rules
- These serializers are for DOCUMENTATION only (drf-yasg @swagger_auto_schema)
- The views use raw `request.data` — NOT serializer.validated_data
- Import from `rest_framework.serializers`, not DRF ModelSerializers
- Write COMPLETE code — no "..." or "pass" placeholders
"""
