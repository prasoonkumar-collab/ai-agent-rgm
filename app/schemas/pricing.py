"""
AI Orchestrator – Pydantic Schemas.

Strict I/O contracts for every FastAPI endpoint, tool call argument,
and tool execution result.  All schemas use Pydantic v2.
"""
from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


# ============================================================================
# Enums
# ============================================================================

class ToolName(str, Enum):
    """Canonical names for the two routing targets."""
    STANDARD_MATH = "use_standard_django_math"
    CUSTOM_SANDBOX = "execute_custom_python_sandbox"


class MessageRole(str, Enum):
    """OpenAI chat message roles."""
    SYSTEM = "system"
    USER = "user"
    ASSISTANT = "assistant"
    TOOL = "tool"


# ============================================================================
# Request / Response — /api/v1/ask-pricing
# ============================================================================

class PricingRequest(BaseModel):
    """Inbound payload for the pricing orchestration endpoint."""
    prompt: str = Field(
        ...,
        min_length=1,
        max_length=4000,
        description="Natural-language pricing question or request.",
        examples=[
            "What is the gross revenue for base scenario 'Q1 Walmart' with retailer Walmart?",
            "Calculate the margin impact if I raise prices 5% for all Kroger SKUs in snacks category.",
        ],
    )
    tenant_id: str = Field(
        default="default",
        description="Multi-tenant identifier — routes to the correct data partition.",
    )
    session_id: str | None = Field(
        default=None,
        description="Optional conversation session ID for multi-turn context.",
    )
    context: dict[str, Any] | None = Field(
        default=None,
        description="Additional context to pass through (e.g. selected scenario IDs, filters).",
    )


class ToolExecutionDetail(BaseModel):
    """Detail block describing a single tool invocation & result."""
    tool_name: ToolName
    tool_arguments: dict[str, Any]
    raw_result: Any
    execution_time_ms: float = Field(ge=0)
    success: bool


class PricingResponse(BaseModel):
    """Outbound payload returned by the pricing orchestration endpoint."""
    answer: str = Field(
        ...,
        description="Natural-language summary produced by the LLM after tool execution.",
    )
    tool_executions: list[ToolExecutionDetail] = Field(
        default_factory=list,
        description="Metadata for every tool call that was executed during orchestration.",
    )
    model_used: str = Field(
        default="gpt-4o",
        description="Azure OpenAI deployment name used.",
    )
    total_tokens: int | None = Field(
        default=None,
        description="Total tokens consumed (prompt + completion).",
    )
    request_id: str = Field(
        default="",
        description="Unique ID for tracing this request end-to-end.",
    )
    timestamp: datetime = Field(
        default_factory=datetime.utcnow,
        description="UTC timestamp when the response was generated.",
    )


class ErrorResponse(BaseModel):
    """Standard error envelope."""
    error: str
    detail: str | None = None
    request_id: str = ""


# ============================================================================
# Tool argument schemas — used for OpenAI function-call parameter validation
# ============================================================================

class StandardMathArgs(BaseModel):
    """
    Arguments for the `use_standard_django_math` tool.

    These fields are extracted by the LLM from the user's prompt and map
    directly to query parameters / body fields on the Django DRF API.
    """
    endpoint: str = Field(
        ...,
        description=(
            "Django API endpoint path to call, e.g. "
            "'getAllScenariosData', 'getOutputSummary', 'getFilterOptions', "
            "'getDataTemplate', 'dynamicFilter', 'getProductTransferSummary'."
        ),
    )
    method: str = Field(
        default="GET",
        description="HTTP method — GET or POST.",
        pattern="^(GET|POST|PUT|DELETE)$",
    )
    params: dict[str, Any] | None = Field(
        default=None,
        description="Query parameters for GET requests (e.g. {'base_scenario_name': 'Q1 Walmart'}).",
    )
    body: dict[str, Any] | None = Field(
        default=None,
        description="JSON body for POST requests.",
    )
    filters: dict[str, Any] | None = Field(
        default=None,
        description=(
            "Optional filter selections to narrow results "
            "(e.g. {'retailer': ['Walmart'], 'category': ['Snacks']})."
        ),
    )


class DataExtractionSpec(BaseModel):
    """
    Specification for the 'Data Extract Pattern' —
    the intermediate step that fetches data from the Django backend
    and prepares it for sandbox execution.
    """
    django_endpoint: str = Field(
        ...,
        description="Django API endpoint to fetch data from (e.g. 'getDataTemplate', 'getOutputSummary').",
    )
    django_method: str = Field(
        default="POST",
        description="HTTP method for the Django data-extraction call.",
    )
    django_body: dict[str, Any] | None = Field(
        default=None,
        description="JSON body for the data-extraction call.",
    )
    django_params: dict[str, Any] | None = Field(
        default=None,
        description="Query parameters for the data-extraction call.",
    )
    columns_to_extract: list[str] | None = Field(
        default=None,
        description="If specified, only these columns are mounted to the sandbox DataFrame.",
    )


class CustomSandboxArgs(BaseModel):
    """
    Arguments for the `execute_custom_python_sandbox` tool.

    The LLM generates both the data extraction spec AND the analysis code.
    Data is fetched from Django first, then mounted into the sandbox,
    and finally the code is executed against that data.
    """
    task_description: str = Field(
        ...,
        description="Natural-language description of the custom analysis to perform.",
    )
    data_extraction: DataExtractionSpec = Field(
        ...,
        description="Specification for fetching data from Django before sandbox execution.",
    )
    python_code: str = Field(
        ...,
        description=(
            "Python/Pandas code to execute inside the sandbox. "
            "Must use `df` as the input DataFrame variable. "
            "Must assign the final result to a variable called `result`."
        ),
    )
    required_packages: list[str] = Field(
        default_factory=lambda: ["pandas", "numpy"],
        description="Python packages required in the sandbox environment.",
    )


# ============================================================================
# Health check
# ============================================================================

class HealthResponse(BaseModel):
    """Response for the /health endpoint."""
    status: str = "healthy"
    version: str
    django_backend_reachable: bool
    openai_configured: bool
