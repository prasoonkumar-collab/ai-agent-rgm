"""
AI Orchestrator – Code Generator Tool Definitions.

These are the JSON-schema tool definitions passed to Azure OpenAI
so the AI acts as a codebase generator.
"""
from __future__ import annotations
from typing import Any

TOOL_READ_REFERENCE_FILE: dict[str, Any] = {
    "type": "function",
    "function": {
        "name": "read_reference_file",
        "description": (
            "Read a file from the existing Reference Django Backend (e.g., 'application/models.py'). "
            "Use this to understand the architectural patterns, naming conventions, and logic formats "
            "of the original codebase before generating the new tenant's code."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "relative_path": {
                    "type": "string",
                    "description": "Path relative to the reference backend root, e.g. 'application/models.py'."
                }
            },
            "required": ["relative_path"],
            "additionalProperties": False,
        },
    },
}

TOOL_WRITE_BLUEPRINT_FILE: dict[str, Any] = {
    "type": "function",
    "function": {
        "name": "write_blueprint_file",
        "description": (
            "Write the newly synthesized YAML architecture blueprint down to disk."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "file_name": {
                    "type": "string",
                    "description": "The name of the blueprint, e.g. 'coke_architecture.yaml'."
                },
                "yaml_content": {
                    "type": "string",
                    "description": "The full merged YAML string content."
                }
            },
            "required": ["file_name", "yaml_content"],
            "additionalProperties": False,
        },
    },
}

TOOL_WRITE_TENANT_FILE: dict[str, Any] = {
    "type": "function",
    "function": {
        "name": "write_tenant_file",
        "description": (
            "Write a completely generated Python/Django file to the new tenant's codebase. "
            "Pass the fully synthesized source code. "
            "If the file does not exist, it will be created. If it exists, it will be overwritten."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "relative_path": {
                    "type": "string",
                    "description": "Path relative to the target backend root, e.g. 'application/models.py'."
                },
                "content": {
                    "type": "string",
                    "description": "The full source code to write to the file."
                }
            },
            "required": ["relative_path", "content"],
            "additionalProperties": False,
        },
    },
}

TOOL_SAVE_MEMORY: dict[str, Any] = {
    "type": "function",
    "function": {
        "name": "save_agent_memory",
        "description": (
            "Save a critical technical deduction or business rule instruction permanently to your memory bank. "
            "This will be injected into your future prompts so you never repeat a mistake."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "agent_name": {
                    "type": "string",
                    "description": "Your agent persona name (e.g., 'models_agent', 'views_agent', 'services_agent')."
                },
                "learning_note": {
                    "type": "string",
                    "description": "The highly detailed technical lesson or rule to remember."
                }
            },
            "required": ["agent_name", "learning_note"],
            "additionalProperties": False,
        },
    },
}

TOOL_RUN_MAKEMIGRATIONS: dict[str, Any] = {
    "type": "function",
    "function": {
        "name": "run_django_makemigrations",
        "description": (
            "Run 'python manage.py makemigrations' inside the new tenant's codebase folder "
            "to verify your generated models are syntactically valid and recognized by Django."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "app_name": {
                    "type": "string",
                    "description": "The Django app name being migrated, e.g. 'application'."
                }
            },
            "required": ["app_name"],
            "additionalProperties": False,
        },
    },
}

TOOLS: list[dict[str, Any]] = [
    TOOL_READ_REFERENCE_FILE,
    TOOL_WRITE_BLUEPRINT_FILE,
    TOOL_WRITE_TENANT_FILE,
    TOOL_SAVE_MEMORY,
    TOOL_RUN_MAKEMIGRATIONS,
]
