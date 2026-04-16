"""
AI Orchestrator – Application Configuration.

Loads settings from environment variables with sensible defaults.
Uses pydantic-settings for type-safe, validated configuration.
"""
from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings
from pydantic import AliasChoices, Field


class Settings(BaseSettings):
    """
    Central configuration for the AI Orchestrator.

    All values can be overridden via environment variables or a `.env` file.
    """

    # ── Application ────────────────────────────────────────────────────────
    APP_NAME: str = "RGM AI Orchestrator"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = False
    LOG_LEVEL: str = "INFO"

    # ── Gemini (Google AI) ────────────────────────────────────────────────
    GEMINI_API_KEY: str = Field(
        default="",
        validation_alias=AliasChoices("GEMINI_API_KEY", "GOOGLE_API_KEY"),
        description="Gemini API key (Google AI). Accepts GEMINI_API_KEY or GOOGLE_API_KEY.",
    )
    GEMINI_MODEL: str = Field(
        default="gemini-2.5-flash",
        description="Gemini model name, e.g. gemini-2.5-flash, gemini-2.5-pro.",
    )
    GEMINI_MAX_TOKENS: int = Field(
        default=65536,
        description="Max output tokens for LLM completions",
    )
    GEMINI_TEMPERATURE: float = Field(
        default=0.1,
        ge=0.0,
        le=2.0,
        description="LLM temperature — low for deterministic tool routing",
    )

    # ── Django (Math Engine) Backend ───────────────────────────────────────
    DJANGO_BACKEND_BASE_URL: str = Field(
        default="http://django-backend:8000",
        description="Base URL of the existing Django DRF pricing backend",
    )
    DJANGO_REQUEST_TIMEOUT: float = Field(
        default=30.0,
        description="HTTP request timeout in seconds for Django calls",
    )

    # ── Per-Agent Model Overrides ─────────────────────────────────────────
    GEMINI_ARCHITECTURE_MODEL: str = Field(
        default="",
        description="Model for architecture agent (defaults to GEMINI_MODEL)",
    )
    GEMINI_CODEGEN_MODEL: str = Field(
        default="",
        description="Model for code-gen agents (defaults to GEMINI_MODEL)",
    )
    GEMINI_SIMPLE_MODEL: str = Field(
        default="",
        description="Model for simple agents like URLs (defaults to GEMINI_MODEL)",
    )

    # ── Per-Agent Token Limits ────────────────────────────────────────────
    # These override GEMINI_MAX_TOKENS for specific agents
    AGENT_TOKEN_LIMITS: dict[str, int] = Field(
        default_factory=lambda: {
            "architecture_agent": 32768,
            "models_agent": 16384,
            "exceptions_agent": 8192,
            "validators_agent": 16384,
            "serializers_agent": 8192,
            "calculations_agent": 65536,
            "views_agent": 65536,
            "urls_agent": 4096,
            "storage_agent": 16384,
            "dynamic_filters_agent": 8192,
            "settings_agent": 8192,
        },
        description="Max output tokens per agent name",
    )

    # ── Reference Backend ─────────────────────────────────────────────────
    REFERENCE_BACKEND_DIR: str = Field(
        default="c:/Users/prasoon.k.dp/Desktop/backend/Agent/rich-pricing-backend",
        description="Absolute path to the golden-template reference backend",
    )
    BLUEPRINT_DIR: str = Field(
        default="blueprints",
        description="Relative path (from orchestrator root) to blueprint YAML files",
    )

    # ── Code Sandbox ──────────────────────────────────────────────────────
    SANDBOX_ENABLED: bool = Field(
        default=False,
        description="Whether to use a real sandbox (Azure Dynamic Sessions / E2B). "
                    "When False, sandbox execution is mocked.",
    )
    SANDBOX_TIMEOUT: float = Field(
        default=60.0,
        description="Maximum execution time (seconds) for sandbox code runs",
    )

    # ── Verification ──────────────────────────────────────────────────────
    MAX_REPAIR_RETRIES: int = Field(
        default=3,
        description="Maximum repair attempts per agent on verification failure",
    )

    # ── Security ──────────────────────────────────────────────────────────
    ALLOWED_ORIGINS: list[str] = ["*"]
    API_KEY_HEADER: str = "X-API-Key"

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
        "case_sensitive": True,
    }


@lru_cache()
def get_settings() -> Settings:
    """Return cached settings singleton."""
    return Settings()
