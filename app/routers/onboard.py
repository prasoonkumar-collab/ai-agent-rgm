"""
AI Orchestrator – Code Factory Router.

Endpoints for triggering the generation of a new tenant's codebase.
"""
from __future__ import annotations

import httpx
from fastapi import APIRouter, HTTPException, status

from app.core.config import get_settings
from app.core.logging import get_logger
from app.schemas.generator import (
    ErrorResponse,
    TenantOnboardingRequest,
    TenantOnboardingResponse,
)
from app.services.orchestrator import orchestrate_tenant_generation

logger = get_logger(__name__)
settings = get_settings()

router = APIRouter(prefix="/api/v1", tags=["AI Code Factory"])

@router.post(
    "/onboard-tenant",
    response_model=TenantOnboardingResponse,
    responses={
        200: {"description": "Successful code generation"},
        500: {"model": ErrorResponse, "description": "Internal server error"},
    },
    summary="Generate Tenant Backend",
    description=(
        "Submit a data schema and business rules for a new client. "
        "The AI Factory will analyze the existing 'Rich Foods' reference backend, "
        "and sequentially generate the models, serializers, and views for the new client."
    ),
)
async def generate_tenant(request: TenantOnboardingRequest) -> TenantOnboardingResponse:
    """Trigger the multi-agent code generation pipeline."""
    logger.info(
        "generate_tenant_request",
        tenant_name=request.tenant_name,
        reference_dir=request.reference_backend_dir
    )

    try:
        raw_payload = request.model_dump_json()
        response = await orchestrate_tenant_generation(request, raw_tenant_payload=raw_payload)
        logger.info(
            "generate_tenant_response",
            request_id=response.request_id,
        )
        return response

    except Exception as exc:
        logger.error("generate_tenant_error", error=str(exc), exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Generation pipeline failed: {exc}",
        ) from exc
