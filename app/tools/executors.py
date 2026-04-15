"""
AI Orchestrator – Code Generator Tool Executors.

These functions manipulate the local file system to read the reference backend
and write the new generated backend files.
"""
from __future__ import annotations
import asyncio
import datetime
import os
import time
from typing import Any

from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)
settings = get_settings()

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
