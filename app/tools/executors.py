"""
AI Orchestrator – Code Generator Tool Executors.

These functions manipulate the local file system to read the reference backend
and write the new generated backend files.

Includes both the original tools AND the new enhanced tools from the
implementation plan (Component 4).
"""
from __future__ import annotations
import asyncio
import datetime
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)
settings = get_settings()

# ============================================================================
# Shared HTTP client (for Django backend calls, if used)
# ============================================================================

_django_client = None


async def close_django_client() -> None:
    """Close the shared HTTP client gracefully on shutdown."""
    global _django_client
    if _django_client is not None:
        try:
            import httpx
            if isinstance(_django_client, httpx.AsyncClient):
                await _django_client.aclose()
        except Exception:
            pass
        _django_client = None
    logger.info("django_client_closed")


# ============================================================================
# Original tools
# ============================================================================

async def read_reference_file(arguments: dict[str, Any], reference_backend_dir: str) -> dict[str, Any]:
    """Reads a file from the reference backend."""
    relative_path = arguments.get("relative_path", "")
    full_path = os.path.normpath(os.path.join(reference_backend_dir, relative_path))
    
    # Path traversal protection
    if not full_path.startswith(os.path.normpath(reference_backend_dir)):
        return {"status": "error", "error": f"Security boundary violation. Path {relative_path} is outside reference directory."}

    logger.info("read_reference_file", file=full_path)
    
    if not os.path.isfile(full_path):
        return {"status": "error", "error": f"File does not exist: {relative_path}"}
        
    try:
        with open(full_path, "r", encoding="utf-8") as f:
            content = f.read()
        return {"status": "success", "content": content}
    except Exception as exc:
        return {"status": "error", "error": f"Failed to read file: {exc}"}

async def write_blueprint_file(arguments: dict[str, Any]) -> dict[str, Any]:
    """Writes a synthesized YAML blueprint to the blueprints/ folder."""
    file_name = arguments.get("file_name", "")
    yaml_content = arguments.get("yaml_content", "")
    
    # Force it into the blueprints directory
    base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    blueprints_dir = os.path.join(base_dir, "blueprints")
    full_path = os.path.normpath(os.path.join(blueprints_dir, file_name))
    
    if not full_path.startswith(os.path.normpath(blueprints_dir)):
         return {"status": "error", "error": "Security violation. Must write to blueprints directory."}
         
    try:
        os.makedirs(blueprints_dir, exist_ok=True)
        with open(full_path, "w", encoding="utf-8") as f:
            f.write(yaml_content)
        return {"status": "success", "message": f"Successfully wrote blueprint to {file_name}", "path": full_path}
    except Exception as exc:
        return {"status": "error", "error": f"Failed to write blueprint: {exc}"}


async def write_tenant_file(arguments: dict[str, Any], target_backend_dir: str) -> dict[str, Any]:
    """Writes a newly generated file to the specific tenant's directory."""
    relative_path = arguments.get("relative_path", "")
    content = arguments.get("content", "")
    full_path = os.path.normpath(os.path.join(target_backend_dir, relative_path))
    
    if not full_path.startswith(os.path.normpath(target_backend_dir)):
        return {"status": "error", "error": f"Security boundary violation. Path {relative_path} is outside target directory."}
        
    logger.info("write_tenant_file", file=full_path, chars=len(content))
    
    try:
        os.makedirs(os.path.dirname(full_path), exist_ok=True)
        with open(full_path, "w", encoding="utf-8") as f:
            f.write(content)
        return {"status": "success", "message": f"Wrote file {relative_path}", "path": full_path}
    except Exception as exc:
        return {"status": "error", "error": f"Failed to write file: {exc}"}

async def save_agent_memory(arguments: dict[str, Any]) -> dict[str, Any]:
    """Persistently saves a learning note into the memory bank directory via append."""
    agent_name = arguments.get("agent_name", "")
    learning_note = arguments.get("learning_note", "")
    
    if not agent_name or not learning_note:
        return {"status": "error", "error": "Missing agent_name or learning_note."}
        
    base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    memory_dir = os.path.join(base_dir, "memory_bank")
    os.makedirs(memory_dir, exist_ok=True)
    
    file_path = os.path.join(memory_dir, f"{agent_name}.markdown")
    
    try:
        timestamp = datetime.datetime.now().isoformat()
        with open(file_path, "a", encoding="utf-8") as f:
            f.write(f"\n### Memory Entry: {timestamp}\n")
            f.write(f"{learning_note}\n")
        return {"status": "success", "message": f"Saved memory to {agent_name}.markdown"}
    except Exception as exc:
        return {"status": "error", "error": f"Failed to save memory: {exc}"}

async def run_django_makemigrations(arguments: dict[str, Any], target_backend_dir: str) -> dict[str, Any]:
    """Runs makemigrations in the new codebase to verify syntax and model integrity."""
    app_name = arguments.get("app_name", "")
    logger.info("run_makemigrations", app_name=app_name, target_dir=target_backend_dir)
    
    manage_py_path = os.path.join(target_backend_dir, "manage.py")
    if not os.path.isfile(manage_py_path):
         return {"status": "error", "error": f"manage.py not found at {manage_py_path}. Cannot run migrations."}
         
    try:
        # We run this asynchronously using asyncio.create_subprocess_exec
        process = await asyncio.create_subprocess_exec(
            "python", "manage.py", "makemigrations", app_name, "--dry-run", # dry-run for validation only
            cwd=target_backend_dir,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE
        )
        stdout, stderr = await process.communicate()
        
        return {
            "status": "success" if process.returncode == 0 else "error",
            "return_code": process.returncode,
            "stdout": stdout.decode("utf-8", errors="replace"),
            "stderr": stderr.decode("utf-8", errors="replace"),
        }
    except Exception as exc:
        return {"status": "error", "error": f"Subprocess execution failed: {exc}"}


# ============================================================================
# New tools (Component 4 from implementation plan)
# ============================================================================

async def read_generated_file(arguments: dict[str, Any], target_backend_dir: str) -> dict[str, Any]:
    """Read a file already generated by a prior agent in this pipeline.

    Parameters
    ----------
    arguments : dict
        Must contain ``relative_path`` (e.g. ``'application/models.py'``).
    target_backend_dir : str
        Absolute path to the generated backend root.

    Returns
    -------
    dict with ``status``, ``content`` (on success), or ``error`` (on failure).
    """
    relative_path = arguments.get("relative_path", "")
    full_path = os.path.normpath(os.path.join(target_backend_dir, relative_path))

    # Path traversal protection
    if not full_path.startswith(os.path.normpath(target_backend_dir)):
        return {
            "status": "error",
            "error": f"Security boundary violation. Path {relative_path} is outside target directory.",
        }

    if not os.path.isfile(full_path):
        return {"status": "error", "error": f"File not found: {relative_path}"}

    try:
        with open(full_path, "r", encoding="utf-8") as f:
            content = f.read()
        return {"status": "success", "content": content, "path": relative_path}
    except Exception as exc:
        return {"status": "error", "error": f"Failed to read file: {exc}"}


async def run_compileall(arguments: dict[str, Any], target_backend_dir: str) -> dict[str, Any]:
    """Run ``python -m compileall`` on the target directory.

    This performs a syntax-only check on every ``.py`` file without executing
    them, catching SyntaxError / IndentationError quickly.

    Parameters
    ----------
    arguments : dict
        Optionally contains ``target_dir`` to override the default.
    target_backend_dir : str
        Fallback directory if ``target_dir`` not in arguments.
    """
    target = arguments.get("target_dir", target_backend_dir)
    logger.info("run_compileall", target_dir=target)

    try:
        result = subprocess.run(
            [sys.executable, "-m", "compileall", "-q", target],
            capture_output=True,
            text=True,
            timeout=60,
        )
        return {
            "status": "success" if result.returncode == 0 else "error",
            "return_code": result.returncode,
            "stdout": result.stdout.strip(),
            "stderr": result.stderr.strip(),
        }
    except subprocess.TimeoutExpired:
        return {"status": "error", "error": "compileall timed out after 60 seconds."}
    except Exception as exc:
        return {"status": "error", "error": f"compileall failed: {exc}"}


async def run_django_check(arguments: dict[str, Any], target_backend_dir: str) -> dict[str, Any]:
    """Run ``python manage.py check`` inside the generated backend.

    Parameters
    ----------
    arguments : dict
        Must contain ``project_name`` (e.g. ``'coke_pricing_backend'``).
    target_backend_dir : str
        Directory containing manage.py.
    """
    project_name = arguments.get("project_name", "")
    manage_py = os.path.join(target_backend_dir, "manage.py")

    if not os.path.isfile(manage_py):
        return {"status": "error", "error": f"manage.py not found at {manage_py}."}

    logger.info("run_django_check", project_name=project_name, target_dir=target_backend_dir)

    try:
        env = os.environ.copy()
        env["DJANGO_SETTINGS_MODULE"] = f"{project_name}.settings"
        env["ENVIRONMENT"] = "TEST"

        result = subprocess.run(
            [sys.executable, manage_py, "check"],
            capture_output=True,
            text=True,
            timeout=30,
            cwd=target_backend_dir,
            env=env,
        )
        return {
            "status": "success" if result.returncode == 0 else "error",
            "return_code": result.returncode,
            "stdout": result.stdout.strip(),
            "stderr": result.stderr.strip(),
        }
    except subprocess.TimeoutExpired:
        return {"status": "error", "error": "manage.py check timed out after 30 seconds."}
    except Exception as exc:
        return {"status": "error", "error": f"Django check failed: {exc}"}


async def run_import_check(arguments: dict[str, Any], target_backend_dir: str) -> dict[str, Any]:
    """Attempt to import a specific generated module.

    Parameters
    ----------
    arguments : dict
        Must contain ``module_path`` (e.g. ``'application.models'``).
    target_backend_dir : str
        Directory to add to sys.path before importing.
    """
    module_path = arguments.get("module_path", "")
    logger.info("run_import_check", module=module_path, target_dir=target_backend_dir)

    try:
        result = subprocess.run(
            [sys.executable, "-c", f"import sys; sys.path.insert(0, '{target_backend_dir}'); import {module_path}"],
            capture_output=True,
            text=True,
            timeout=15,
            cwd=target_backend_dir,
        )
        return {
            "status": "success" if result.returncode == 0 else "error",
            "return_code": result.returncode,
            "stdout": result.stdout.strip(),
            "stderr": result.stderr.strip(),
            "module": module_path,
        }
    except subprocess.TimeoutExpired:
        return {"status": "error", "error": f"Import check for {module_path} timed out."}
    except Exception as exc:
        return {"status": "error", "error": f"Import check failed: {exc}"}


async def list_generated_files(arguments: dict[str, Any], target_backend_dir: str) -> dict[str, Any]:
    """List all Python files generated so far in the target backend.

    Parameters
    ----------
    arguments : dict
        Currently unused — included for tool-calling consistency.
    target_backend_dir : str
        The directory to scan.

    Returns
    -------
    dict with ``files`` (list of relative paths) and ``count``.
    """
    logger.info("list_generated_files", target_dir=target_backend_dir)

    try:
        found: list[str] = []
        target_path = Path(target_backend_dir)

        if target_path.exists():
            for py_file in sorted(target_path.rglob("*.py")):
                found.append(str(py_file.relative_to(target_path)))

        return {
            "status": "success",
            "files": found,
            "count": len(found),
        }
    except Exception as exc:
        return {"status": "error", "error": f"Failed to list files: {exc}"}