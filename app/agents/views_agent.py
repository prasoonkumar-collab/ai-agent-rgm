"""
AI Orchestrator – Views Agent.

Generates `application/views.py` — ALL API endpoint handlers.
This is typically the largest generated file (~1400 lines in reference).
"""
from __future__ import annotations

from typing import Any

from app.agents.base_agent import BaseAgent


class ViewsAgent(BaseAgent):
    """Generates the full views.py with all API endpoints."""

    agent_name = "views_agent"

    @property
    def system_prompt(self) -> str:
        return _SYSTEM_PROMPT

    def user_prompt(self, context: dict[str, Any]) -> str:
        parts: list[str] = [
            "# Task: Generate `application/views.py`\n",
        ]

        arch = context.get("architecture")
        if arch:
            parts.append(f"\n## Architecture Spec\n```\n{arch}\n```\n")

        ref_files = context.get("reference_files", {})
        for path, content in ref_files.items():
            parts.append(f"\n## Reference: {path}\n```python\n{content}\n```\n")

        for path, content in self.prior_outputs.items():
            parts.append(f"\n## Already Generated: {path}\n```python\n{content}\n```\n")

        parts.append(
            "\n## Instructions\n"
            "1. Read the reference `application/views.py` and `application/urls.py`.\n"
            "2. Generate ALL endpoint handlers from the architecture spec.\n"
            "3. MUST import from already-generated modules.\n"
            "4. Write using `write_tenant_file` to `application/views.py`.\n"
        )
        return "\n".join(parts)


_SYSTEM_PROMPT = """You are the Views Agent in a multi-agent AI software factory.

## Your Task
Generate `application/views.py` — ALL API endpoints.

## Required Endpoints (from architecture spec)
Each endpoint MUST follow this EXACT pattern:
```python
@swagger_auto_schema(
    methods=['POST'],
    tags=['Step 1'],
    security=[{'Bearer': []}],
    operation_summary='Create Base Scenario',
    request_body=BaseScenarioCreateSerializer,
    responses={202: 'Scenario creation started'},
)
@api_view(['POST'])
@require_http_methods(["POST"])
@is_user_authenticated
@inject_user_info
def create_base_scenario(request, user=None):
    \"\"\"Create a new base scenario and start background calculation.\"\"\"
    try:
        # ... implementation
        thread = threading.Thread(target=run_base_scenario_in_background, args=(str(base.id),))
        thread.start()
        return Response({'id': str(base.id)}, status=202)
    except Exception as exc:
        traceback.print_exc()
        return Response({'error': str(exc)}, status=500)
```

## Endpoint Groups
1. **Scenario Library**: getAllScenariosData, deleteBaseScenario, deletePriceScenario, getBaseScenarioStatus, getPriceScenarioStatus
2. **Step 1**: checkBaseScenarioNameUniqueness, getFilterOptions, getWeekOptions, createBaseScenario
3. **Step 2**: checkPriceScenarioNameUniqueness, getDataTemplate, createPriceScenario
4. **Step 3**: dynamicFilter, getOutputSummary, getProductTransferSummary, getChildScenarioRetailers, downloadPriceScenarioCsv

## Critical Rules
- ALL views MUST be function-based (@api_view). NO ViewSets.
- ALL views MUST have @swagger_auto_schema
- Protected endpoints MUST have @is_user_authenticated + @inject_user_info
- Background tasks MUST use threading.Thread with fire-and-forget pattern
- MUST initialize volume_client = DatabricksWorkspace() at module level
- ALL error handling via try/except → Response({'error': str(exc)}, status=500)
- Write COMPLETE code — no "..." or "pass" placeholders
- Every view MUST have a docstring

## Required Imports
```python
from __future__ import annotations
import io, json, logging, os, threading, traceback
import pandas as pd
from django.http import HttpResponse
from drf_yasg import openapi
from drf_yasg.utils import swagger_auto_schema
from rest_framework.decorators import api_view
from rest_framework.response import Response
from application.models import BaseScenario, PriceScenario
from application.scenario_builder.helper_functions import build_output_summary
from application.scenario_builder.scenario_creation import (
    load_base_input_data, run_base_scenario_in_background,
    run_price_scenario_v2_in_background,
)
from authentication.decorator import is_user_authenticated
from <project_name>.settings import CONFIG, CONST
from <project_name>.settings.environment import ENVIRONMENT
from <project_name>.wrkspc_handler import DatabricksWorkspace
from authentication.models import Users
from django.views.decorators.http import require_http_methods
from <project_name>.auth_view import inject_user_info
```
"""
