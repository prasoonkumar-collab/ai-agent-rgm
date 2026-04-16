"""
AI Orchestrator – Pricing Router (Legacy).
This router provides the /ask-pricing endpoint for natural language processing
queries and a /health endpoint for service monitoring.

NOTE:This is from the original pricing-query orchestrator. The primary
workflow is now the tenant onboarding pipeline in onboard.py
"""
from __future__ import annotations

import httpx
from fastapi import APIRouter, HTTPException, status

from app.core.config import get_settings
from app.core.logging import get_logger
from app.schemas.pricing import (
    ErrorResponse,
    HealthResponse,
    PricingRequest,
    PricingResponse,
)


logger = get_logger(__name__)
settings = get_settings()

router = APIRouter(prefix="/api/v1", tags=["Pricing AI"])


# ============================================================================
# POST /api/v1/ask-pricing
# ============================================================================

@router.post(
    "/ask-pricing",
    response_model=PricingResponse,
    responses={
        200: {"description": "Successful pricing analysis"},
        400: {"model": ErrorResponse, "description": "Invalid request"},
        500: {"model": ErrorResponse, "description": "Internal server error"},
        503: {"model": ErrorResponse, "description": "Upstream service unavailable"},
    },
    summary="Ask Pricing AI",
    description=(
        "Submit a natural-language pricing question or analysis request. "
        "The AI Orchestrator routes to the appropriate tool:\n\n"
        "  • **Standard Math** — Queries the existing Django pricing API\n"
        "  • **Custom Sandbox** — Generates and executes custom Python/Pandas code\n\n"
        "Returns a structured response with the LLM's natural-language summary "
        "and metadata about each tool execution."
    ),
)
async def ask_pricing(request: PricingRequest) -> PricingResponse:
    """
    Main pricing endpoint — accepts user prompt, orchestrates LLM + tools,
    returns a summarised answer.
    NOTE: This endpoint  requires a separate pricing orchestration service.
    to be implemented. Currently returns a placeholder response.
    """
    logger.info(
        "ask_pricing_request",
        tenant_id=request.tenant_id,
        prompt_preview=request.prompt[:100],
        session_id=request.session_id,
    )

   #placeholder-the original orchestrate_pricing_request was removed
   # when the orchestrator was rewritten for multi-agent code factory
    raise HTTPException(
    status_code=status.HTTP_501_NOT_IMPLEMENTED,
    detail="The /ask-pricing endpoint requires the pricing query orchestrator,"
    "which is not yet integrated into this version"
    "Use /api/va/onboard-tenant for the code generation pipeline" 
   )

# ============================================================================
# GET /api/v1/health
# ============================================================================

@router.get(
    "/health",
    response_model=HealthResponse,
    summary="Health Check",
    description="Returns service health including upstream dependency checks.",
)
async def health_check() -> HealthResponse:
    """Check service health and upstream dependencies."""

    # Check Django backend reachability
    django_reachable = False
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.get(f"{settings.DJANGO_BACKEND_BASE_URL}/api/getWeekOptions")
            django_reachable = resp.status_code < 500
    except Exception:
        django_reachable = False

    # Check OpenAI configuration
    gemini_configured = bool(settings.GEMINI_API_KEY and settings.GEMINI_MODEL)

    return HealthResponse(
        status="healthy" if (django_reachable and gemini_configured) else "degraded",
        version=settings.APP_VERSION,
        django_backend_reachable=django_reachable,
        gemini_configured=gemini_configured,
    )
