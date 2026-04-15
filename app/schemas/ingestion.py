"""
AI Orchestrator – Ingestion Schemas.

Strict Pydantic schemas for all normalized outputs from the ingestion layer.
These schemas serve as the machine-checkable contract between ingestion and
the downstream specialist agents.
"""
from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


# ============================================================================
# CSV Profiler schemas
# ============================================================================

class InferredDtype(str, Enum):
    """Inferred data types for CSV columns."""
    INTEGER = "integer"
    FLOAT = "float"
    STRING = "string"
    DATE = "date"
    BOOLEAN = "boolean"
    UNKNOWN = "unknown"


class ColumnProfile(BaseModel):
    """Profile of a single CSV column."""
    name: str = Field(..., description="Column name (after normalization)")
    original_name: str = Field(..., description="Original column name from CSV")
    inferred_dtype: InferredDtype = Field(..., description="Inferred data type")
    null_count: int = Field(0, description="Number of null / empty values")
    null_pct: float = Field(0.0, description="Null percentage (0-100)")
    unique_count: int = Field(0, description="Number of unique values")
    sample_values: list[str] = Field(
        default_factory=list,
        description="Up to 5 sample values (as strings)",
    )
    min_value: str | None = Field(None, description="Min value (for numeric/date)")
    max_value: str | None = Field(None, description="Max value (for numeric/date)")
    is_potential_key: bool = Field(
        False,
        description="True if this column looks like an identifier/key",
    )
    is_potential_filter: bool = Field(
        False,
        description="True if this column has low cardinality (good for dropdowns)",
    )
    domain_values: list[str] | None = Field(
        None,
        description="All unique values if cardinality <= 50 (for categorical columns)",
    )


class DataProfile(BaseModel):
    """Complete profile of a CSV dataset."""
    filename: str = Field(..., description="Source CSV filename")
    row_count: int = Field(..., description="Total rows in the CSV")
    column_count: int = Field(..., description="Total columns in the CSV")
    columns: list[ColumnProfile] = Field(
        default_factory=list,
        description="Per-column profiles",
    )
    detected_key_columns: list[str] = Field(
        default_factory=list,
        description="Columns detected as likely primary/join keys (e.g., retailer, upc, sku)",
    )
    detected_filter_columns: list[str] = Field(
        default_factory=list,
        description="Columns detected as categorical filters (e.g., category, brand)",
    )
    detected_metric_columns: list[str] = Field(
        default_factory=list,
        description="Columns detected as numeric metrics (e.g., price, units, revenue)",
    )


# ============================================================================
# Requirements Parser schemas
# ============================================================================

class DjangoFieldSpec(BaseModel):
    """Specification of a single Django model field."""
    name: str = Field(..., description="Field name (snake_case)")
    field_type: str = Field(..., description="Django field type (e.g., 'CharField', 'FloatField')")
    params: dict[str, Any] = Field(
        default_factory=dict,
        description="Field kwargs (e.g., {'max_length': 255, 'null': True})",
    )
    description: str | None = None


class ModelSpec(BaseModel):
    """Specification of a Django model."""
    name: str = Field(..., description="Model class name (PascalCase)")
    description: str | None = None
    table_name: str | None = Field(None, description="Custom db_table name")
    fields: list[DjangoFieldSpec] = Field(default_factory=list)
    foreign_keys: list[dict[str, str]] = Field(
        default_factory=list,
        description="List of {'field': name, 'to': model, 'on_delete': action}",
    )
    unique_constraints: list[list[str]] = Field(
        default_factory=list,
        description="List of unique_together field groups",
    )


class EndpointSpec(BaseModel):
    """Specification of a REST API endpoint."""
    method: str = Field(..., description="HTTP method (GET, POST, DELETE, etc.)")
    path: str = Field(..., description="URL path (e.g., '/api/v1/coke/prices/')")
    description: str | None = None
    request_body: dict[str, Any] | None = Field(
        None,
        description="Request body schema (field_name → type)",
    )
    query_params: dict[str, Any] | None = Field(
        None,
        description="Query parameter schema",
    )
    response_schema: dict[str, Any] | None = None
    auth_required: bool = True


class FormulaSpec(BaseModel):
    """Specification of a business formula/calculation."""
    name: str = Field(..., description="Formula name (e.g., 'net_margin_pct')")
    formula: str = Field(..., description="Formula expression (e.g., '(price - cost) / price')")
    description: str | None = None
    inputs: list[str] = Field(
        default_factory=list,
        description="Input column/field names used in this formula",
    )
    output_column: str | None = Field(
        None,
        description="Output column name in the DataFrame",
    )


class ValidationRule(BaseModel):
    """A business validation rule."""
    name: str = Field(..., description="Rule name")
    condition: str = Field(..., description="Condition expression")
    error_message: str = Field("", description="Error message on violation")
    applies_to: str | None = Field(None, description="Which endpoint/model this applies to")


class NormalizedRequirements(BaseModel):
    """Fully parsed and validated tenant requirements."""
    client_name: str
    django_app_name: str = Field("application", description="Django app name")
    api_version: str = Field("v1", description="API version prefix")
    models: list[ModelSpec] = Field(default_factory=list)
    endpoints: list[EndpointSpec] = Field(default_factory=list)
    formulas: list[FormulaSpec] = Field(default_factory=list)
    validation_rules: list[ValidationRule] = Field(default_factory=list)


# ============================================================================
# Business Context Parser schemas
# ============================================================================

class NormalizedBusinessContext(BaseModel):
    """Structured business context extracted from the MD file."""
    client_name: str
    industry: str | None = None
    client_profile: str | None = Field(
        None,
        description="Brief description of the client",
    )
    pricing_logic: list[FormulaSpec] = Field(
        default_factory=list,
        description="Core pricing formulas from business context",
    )
    validation_constraints: list[ValidationRule] = Field(
        default_factory=list,
        description="Business validation rules from context",
    )
    storage_requirements: str | None = None
    agent_instructions: dict[str, str] = Field(
        default_factory=dict,
        description="Agent-specific instructions (e.g., {'data_architect': 'Map YAML strictly to ORM'})",
    )
    additional_notes: str | None = None


# ============================================================================
# Tenant Architecture (output of Architecture Agent)
# ============================================================================

class ArchitectureDiff(BaseModel):
    """Machine-checkable diff between reference and tenant architectures."""
    inherited: list[str] = Field(
        default_factory=list,
        description="Components inherited from reference (no changes needed)",
    )
    modified: list[dict[str, Any]] = Field(
        default_factory=list,
        description="Components modified (with before/after details)",
    )
    added: list[dict[str, Any]] = Field(
        default_factory=list,
        description="New components not in the reference",
    )
    removed: list[str] = Field(
        default_factory=list,
        description="Components from reference NOT needed for this tenant",
    )


class TenantArchitecture(BaseModel):
    """Complete architecture specification for a new tenant backend."""
    tenant_name: str
    reference_template: str = Field(
        "rich_foods",
        description="Which golden template this was derived from",
    )
    diff: ArchitectureDiff = Field(
        default_factory=ArchitectureDiff,
        description="Machine-checkable diff from reference",
    )
    models: list[ModelSpec] = Field(default_factory=list)
    endpoints: list[EndpointSpec] = Field(default_factory=list)
    formulas: list[FormulaSpec] = Field(default_factory=list)
    validation_rules: list[ValidationRule] = Field(default_factory=list)
    config_columns: dict[str, str] = Field(
        default_factory=dict,
        description="Mapping of CONFIG column names (e.g., COL_RETAILER → 'retailer')",
    )
    storage_conventions: dict[str, str] = Field(
        default_factory=dict,
        description="Storage path conventions for this tenant",
    )
    file_structure: dict[str, str] = Field(
        default_factory=dict,
        description="Target file path → description mapping",
    )
