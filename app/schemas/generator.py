"""
AI Orchestrator – Generator Schemas.

Strict Pydantic schemas for the Tenant Onboarding & Code Generation workflow.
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
    """Canonical names for the new code generation tools."""
    READ_REFERENCE_FILE = "read_reference_file"
    WRITE_TENANT_FILE = "write_tenant_file"
    RUN_DJANGO_MAKEMIGRATIONS = "run_django_makemigrations"


class MessageRole(str, Enum):
    """OpenAI chat message roles."""
    SYSTEM = "system"
    USER = "user"
    ASSISTANT = "assistant"
    TOOL = "tool"


# ============================================================================
# Request / Response — /api/v1/onboard-tenant
# ============================================================================

class DataSchemaColumn(BaseModel):
    """Definition of a column in the new tenant's data dictionary."""
    name: str = Field(..., description="Column name (e.g., 'Gross_Sales', 'Promo_Rate')")
    data_type: str = Field(..., description="E.g., 'float', 'string', 'int'")
    description: str | None = Field(None, description="What this data point represents")


class BusinessLogicFormula(BaseModel):
    """A specific math rule for the tenant."""
    kpi_name: str = Field(..., description="E.g., 'Net_Margin_Pct'")
    formula: str = Field(..., description="E.g., '(Gross_Sales - Trade_Spend) / Gross_Sales'")
    description: str | None = None


class TenantRequirements(BaseModel):
    """The structured business rules and data schemas for the new tenant."""
    data_dictionary: list[DataSchemaColumn] = Field(
        default_factory=list,
        description="The columns present in the new tenant's data."
    )
    math_formulas: list[BusinessLogicFormula] = Field(
        default_factory=list,
        description="The pricing math/logic specific to this tenant."
    )
    additional_context: str | None = Field(
        None,
        description="Any extra rules, e.g., 'Do not create PPG level forecasts, only Brand.'"
    )


class TenantOnboardingRequest(BaseModel):
    """Inbound payload to generate a new pricing backend."""
    tenant_name: str = Field(
        ...,
        min_length=1,
        max_length=100,
        description="Name of the new client (e.g., 'kelloggs')",
        examples=["kelloggs"],
    )
    reference_backend_dir: str = Field(
        default="c:/Users/prasoon.k.dp/Desktop/backend/Agent/rich-pricing-backend",
        description="Absolute path to the reference Django backend to learn from."
    )
    target_backend_dir: str | None = Field(
        default=None,
        description="Absolute path where the new codebase will be stored. Defaults to sibling of reference."
    )
    requirements: TenantRequirements = Field(
        default_factory=TenantRequirements,
        description="The specific data & math rules for this new tenant."
    )

    # ── Input file paths (for the ingestion pipeline) ─────────────────
    csv_path: str | None = Field(
        default=None,
        description="Absolute path to the tenant's data CSV file.",
    )
    requirements_path: str | None = Field(
        default=None,
        description="Absolute path to the tenant's requirements YAML file.",
    )
    business_context_path: str | None = Field(
        default=None,
        description="Absolute path to the tenant's business context MD file.",
    )


class ToolExecutionDetail(BaseModel):
    """Detail block describing a built-in function execution (e.g., read file, write file)."""
    tool_name: ToolName
    tool_arguments: dict[str, Any]
    raw_result: Any
    execution_time_ms: float = Field(ge=0)
    success: bool


class TenantOnboardingResponse(BaseModel):
    """Outbound payload returning status of the codebase generation."""
    message: str = Field(..., description="Status message explaining what was generated.")
    target_directory: str = Field(..., description="Where the new backend is located.")
    files_generated: list[str] = Field(default_factory=list, description="List of created/modified files.")
    tool_executions: list[ToolExecutionDetail] = Field(default_factory=list)
    model_used: str = Field(default="gpt-4o")
    total_tokens: int | None = None
    request_id: str
    timestamp: datetime = Field(default_factory=datetime.utcnow)


class ErrorResponse(BaseModel):
    """Standard error envelope."""
    error: str
    detail: str | None = None
    request_id: str = ""


# ============================================================================
# Tool argument schemas
# ============================================================================

class ReadReferenceFileArgs(BaseModel):
    """Args for reading a reference file."""
    relative_path: str = Field(
        ..., 
        description="Path relative to the reference backend directory (e.g., 'application/models.py')."
    )

class WriteTenantFileArgs(BaseModel):
    """Args for writing a generated file to the new tenant's codebase."""
    relative_path: str = Field(
        ..., 
        description="Path relative to the target backend directory (e.g., 'application/models.py')."
    )
    content: str = Field(
        ..., 
        description="The complete python/django source code for this file."
    )

class RunDjangoMakemigrationsArgs(BaseModel):
    """Runs makemigrations in the new generated codebase to verify models."""
    app_name: str = Field(..., description="e.g., 'application'")
