"""
AI Orchestrator – Requirements YAML Parser.

Parses the tenant requirements YAML file into a strict Pydantic schema.
Validates field types, endpoint definitions, and formula specs.
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import yaml

from app.schemas.ingestion import (
    DjangoFieldSpec,
    EndpointSpec,
    FormulaSpec,
    ModelSpec,
    NormalizedRequirements,
    ValidationRule,
)

logger = logging.getLogger(__name__)


def parse_requirements(file_path: str | Path) -> NormalizedRequirements:
    """Parse a tenant requirements YAML file into a NormalizedRequirements object.

    Parameters
    ----------
    file_path : str | Path
        Path to the YAML requirements file.

    Returns
    -------
    NormalizedRequirements

    Raises
    ------
    FileNotFoundError
        If the file does not exist.
    ValueError
        If the YAML is malformed or missing required fields.
    """
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"Requirements file not found: {path}")

    logger.info("Parsing requirements: %s", path.name)

    with open(path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f)

    if not isinstance(data, dict):
        raise ValueError(f"Requirements YAML must be a mapping, got {type(data).__name__}")

    client_name = data.get("client", "")
    if not client_name:
        raise ValueError("Requirements YAML must have a 'client' field.")

    # --- App config ---
    app_config = data.get("app_config", {})
    django_app_name = app_config.get("django_app_name", "application")
    api_version = app_config.get("api_version", "v1")

    # --- Models ---
    models = _parse_models(data.get("database_schema", {}))

    # --- Endpoints ---
    endpoints = _parse_endpoints(data.get("required_endpoints", []))

    # --- Formulas ---
    formulas = _parse_formulas(data.get("formulas", []))

    # --- Validation rules ---
    validation_rules = _parse_validation_rules(data.get("validation_rules", []))

    result = NormalizedRequirements(
        client_name=client_name,
        django_app_name=django_app_name,
        api_version=api_version,
        models=models,
        endpoints=endpoints,
        formulas=formulas,
        validation_rules=validation_rules,
    )

    logger.info(
        "Requirements parsed: %d models, %d endpoints, %d formulas, %d rules.",
        len(models),
        len(endpoints),
        len(formulas),
        len(validation_rules),
    )
    return result


# ---------------------------------------------------------------------------
# Private parsers
# ---------------------------------------------------------------------------

def _parse_models(db_schema: dict[str, Any]) -> list[ModelSpec]:
    """Parse the database_schema section into ModelSpec objects."""
    models: list[ModelSpec] = []

    for model_name, model_data in db_schema.items():
        if not isinstance(model_data, dict):
            continue

        fields: list[DjangoFieldSpec] = []
        foreign_keys: list[dict[str, str]] = []

        for field_name, field_def in model_data.get("fields", {}).items():
            field_str = str(field_def)

            # Check if it's a ForeignKey
            if field_str.startswith("ForeignKey"):
                fk_info = _parse_foreign_key(field_name, field_str)
                if fk_info:
                    foreign_keys.append(fk_info)
                continue

            # Parse regular field
            field_type, params = _parse_field_definition(field_str)
            fields.append(DjangoFieldSpec(
                name=field_name,
                field_type=field_type,
                params=params,
            ))

        models.append(ModelSpec(
            name=model_name,
            description=model_data.get("description"),
            fields=fields,
            foreign_keys=foreign_keys,
        ))

    return models


def _parse_field_definition(field_str: str) -> tuple[str, dict]:
    """Parse a Django field definition string (e.g., 'CharField(max_length=255, unique=True)')."""
    # Extract field type (before the parenthesis)
    paren_idx = field_str.find("(")
    if paren_idx == -1:
        return field_str.strip(), {}

    field_type = field_str[:paren_idx].strip()
    params_str = field_str[paren_idx + 1:].rstrip(")")

    params: dict[str, Any] = {}
    if params_str.strip():
        for param in params_str.split(","):
            param = param.strip()
            if "=" in param:
                key, val = param.split("=", 1)
                params[key.strip()] = _parse_value(val.strip())

    return field_type, params


def _parse_foreign_key(field_name: str, field_str: str) -> dict[str, str] | None:
    """Parse a ForeignKey definition string."""
    try:
        # e.g., "ForeignKey(Product, on_delete=models.CASCADE, related_name=\"pricing_records\")"
        paren_idx = field_str.find("(")
        if paren_idx == -1:
            return None

        inner = field_str[paren_idx + 1:].rstrip(")")
        parts = [p.strip() for p in inner.split(",")]

        target_model = parts[0] if parts else ""
        on_delete = "CASCADE"

        for part in parts[1:]:
            if part.startswith("on_delete="):
                on_delete = part.split("=", 1)[1].replace("models.", "").strip()

        return {
            "field": field_name,
            "to": target_model,
            "on_delete": on_delete,
        }
    except Exception:
        logger.warning("Could not parse FK definition: %s", field_str)
        return None


def _parse_value(val_str: str) -> Any:
    """Parse a Python-like value string into a Python object."""
    val_str = val_str.strip().strip('"').strip("'")
    if val_str.lower() == "true":
        return True
    if val_str.lower() == "false":
        return False
    if val_str.lower() == "none":
        return None
    try:
        return int(val_str)
    except ValueError:
        pass
    try:
        return float(val_str)
    except ValueError:
        pass
    return val_str


def _parse_endpoints(endpoint_list: list[dict]) -> list[EndpointSpec]:
    """Parse the required_endpoints section."""
    endpoints: list[EndpointSpec] = []
    for ep in endpoint_list:
        if not isinstance(ep, dict):
            continue
        endpoints.append(EndpointSpec(
            method=ep.get("method", "GET"),
            path=ep.get("url", ep.get("path", "")),
            description=ep.get("description"),
            request_body=ep.get("request_body"),
            query_params=ep.get("query_params"),
            response_schema=ep.get("response_schema"),
            auth_required=ep.get("auth_required", True),
        ))
    return endpoints


def _parse_formulas(formula_list: list[dict]) -> list[FormulaSpec]:
    """Parse the formulas section."""
    formulas: list[FormulaSpec] = []
    for f in formula_list:
        if not isinstance(f, dict):
            continue
        formulas.append(FormulaSpec(
            name=f.get("name", ""),
            formula=f.get("formula", ""),
            description=f.get("description"),
            inputs=f.get("inputs", []),
            output_column=f.get("output_column"),
        ))
    return formulas


def _parse_validation_rules(rules_list: list[dict]) -> list[ValidationRule]:
    """Parse the validation_rules section."""
    rules: list[ValidationRule] = []
    for r in rules_list:
        if not isinstance(r, dict):
            continue
        rules.append(ValidationRule(
            name=r.get("name", ""),
            condition=r.get("condition", ""),
            error_message=r.get("error_message", ""),
            applies_to=r.get("applies_to"),
        ))
    return rules
