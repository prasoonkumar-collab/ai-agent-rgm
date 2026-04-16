"""
AI Orchestrator – FastAPI Application Entry Point.

This is the main application factory. It creates and configures the
FastAPI app with:
  • CORS middleware
  • Lifespan management (startup/shutdown hooks)
  • Router registration
  • OpenAPI metadata
"""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings
from app.core.logging import get_logger, setup_logging
from app.routers.onboard import router as onboard_router
from app.routers.pricing import router as pricing_router
from app.tools.executors import close_django_client

settings = get_settings()

# Initialise structured logging before anything else
setup_logging(settings.LOG_LEVEL)
logger = get_logger(__name__)


# ============================================================================
# Lifespan – startup & shutdown hooks
# ============================================================================

@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Manage application lifecycle resources.

    Startup:
      • Log service configuration
      • Validate critical settings

    Shutdown:
      • Close shared HTTP clients gracefully
    """
    logger.info(
        "startup",
        app_name=settings.APP_NAME,
        version=settings.APP_VERSION,
        django_backend=settings.DJANGO_BACKEND_BASE_URL,
        llm_provider="gemini",
        model=settings.GEMINI_MODEL,
        sandbox_enabled=settings.SANDBOX_ENABLED,
    )

    if not settings.GEMINI_API_KEY:
        logger.warning(
            "gemini_api_key_missing",
            message="GEMINI_API_KEY (or GOOGLE_API_KEY) is not set — LLM calls will fail.",
        )

    yield  # Application is running

    # ── Shutdown ────────────────────────────────────────────────────────────
    logger.info("shutdown", message="Closing shared HTTP clients...")
    await close_django_client()
    logger.info("shutdown_complete")


# ============================================================================
# Application factory
# ============================================================================

app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description=(
        "Multi-Agent AI Software factory for RGM."
        "Takes 3 input files (csv, business understanding md, requirements yaml)"
        "Outputs a complete Django pricing backend"
        "Using 10+ agents with verification and repair loops."
    ),
    docs_url="/swagger",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
    lifespan=lifespan,
)


# ── CORS Middleware ────────────────────────────────────────────────────────

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── Register routers ──────────────────────────────────────────────────────

app.include_router(onboard_router)
app.include_router(pricing_router)

# ── Root endpoint ──────────────────────────────────────────────────────────

@app.get("/", tags=["Root"])
async def root():
    """Service info endpoint."""
    return {
        "service": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "docs": "/docs",
        "health": "/api/v1/health",
    }
