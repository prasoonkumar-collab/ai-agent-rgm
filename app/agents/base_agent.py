"""
AI Orchestrator – Base Agent.

Provides the common infrastructure for all specialist code-generation agents:
  - Gemini tool-calling loop (reuses the existing pattern)
  - Auto-loads reference files for the agent
  - Injects previous agent outputs as context
  - Configurable max_tokens per agent
  - Memory bank integration
"""
from __future__ import annotations

import logging
import os
import time
from dataclasses import dataclass, field
from typing import Any

from google import genai
from google.genai import types

from app.core.config import get_settings
from app.core.reference_patterns import get_reference_files

logger = logging.getLogger(__name__)
settings = get_settings()


# ---------------------------------------------------------------------------
# Agent result
# ---------------------------------------------------------------------------

@dataclass
class AgentResult:
    """Result returned by a specialist agent after execution."""
    agent_name: str
    files_written: list[str] = field(default_factory=list)
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    llm_response: str = ""
    tokens_used: int = 0
    execution_time_ms: float = 0.0
    success: bool = True
    error: str | None = None


# ---------------------------------------------------------------------------
# Base Agent
# ---------------------------------------------------------------------------

class BaseAgent:
    """Base class for all specialist code-generation agents.

    Subclasses must implement:
      - ``system_prompt`` (property): the system prompt for this agent
      - ``user_prompt(context)`` (method): build the user prompt from context
      - ``tool_definitions`` (property): list of Gemini tool definitions

    Usage::

        class ModelsAgent(BaseAgent):
            agent_name = "models_agent"
            ...

        agent = ModelsAgent(target_dir="/path/to/new/backend")
        result = await agent.run(context={...})
    """

    agent_name: str = "base_agent"

    def __init__(
        self,
        target_dir: str,
        reference_dir: str | None = None,
        blueprint_path: str | None = None,
        prior_outputs: dict[str, str] | None = None,
    ):
        """Initialize the agent.

        Parameters
        ----------
        target_dir : str
            Absolute path to the new tenant's backend directory.
        reference_dir : str | None
            Absolute path to the reference backend (defaults to settings).
        blueprint_path : str | None
            Path to the tenant's architecture blueprint YAML.
        prior_outputs : dict | None
            Map of file_path → content from prior agents.
        """
        self.target_dir = target_dir
        self.reference_dir = reference_dir or settings.REFERENCE_BACKEND_DIR
        self.blueprint_path = blueprint_path
        self.prior_outputs = prior_outputs or {}

        # Gemini client
        self._client = genai.Client(api_key=settings.GEMINI_API_KEY)

    # ------------------------------------------------------------------
    # Subclass interface
    # ------------------------------------------------------------------

    @property
    def system_prompt(self) -> str:
        """System prompt for this agent. Must be overridden."""
        raise NotImplementedError

    def user_prompt(self, context: dict[str, Any]) -> str:
        """Build the user prompt from the context dict. Must be overridden."""
        raise NotImplementedError

    @property
    def tool_definitions(self) -> list[types.Tool]:
        """Gemini tool definitions for this agent."""
        return [types.Tool(function_declarations=self._get_function_declarations())]

    def _get_function_declarations(self) -> list[dict]:
        """Return function declarations for tool calling. Override to customize."""
        return [
            {
                "name": "read_reference_file",
                "description": "Read a file from the reference backend to understand its pattern.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "relative_path": {
                            "type": "string",
                            "description": "Path relative to the reference backend root (e.g., 'application/models.py').",
                        }
                    },
                    "required": ["relative_path"],
                },
            },
            {
                "name": "write_tenant_file",
                "description": "Write a generated file to the new tenant's backend.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "relative_path": {
                            "type": "string",
                            "description": "Path relative to the target backend root.",
                        },
                        "content": {
                            "type": "string",
                            "description": "Complete file content to write.",
                        },
                    },
                    "required": ["relative_path", "content"],
                },
            },
            {
                "name": "read_generated_file",
                "description": "Read a file already generated by a prior agent in this pipeline.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "relative_path": {
                            "type": "string",
                            "description": "Path relative to the target backend root.",
                        }
                    },
                    "required": ["relative_path"],
                },
            },
            {
                "name": "save_agent_memory",
                "description": (
                    "Save a critical technical deduction or lesson to your permanent memory bank. "
                    "This will be loaded into your context on every future run so you never repeat "
                    "the same mistake. Use this when you discover an important pattern, fix a bug, "
                    "or learn something about a client's specific requirements."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "agent_name": {
                            "type": "string",
                            "description": "Your agent name (e.g., 'models_agent').",
                        },
                        "learning_note": {
                            "type": "string",
                            "description": "The detailed technical lesson to remember permanently.",
                        },
                    },
                    "required": ["agent_name", "learning_note"],
                },
            },
            {
                "name": "list_generated_files",
                "description": "List all files generated so far in the target backend.",
                "parameters": {
                    "type": "object",
                    "properties": {},
                },
            },
        ]

    # ------------------------------------------------------------------
    # Core execution
    # ------------------------------------------------------------------

    async def run(self, context: dict[str, Any]) -> AgentResult:
        """Execute the agent: build prompts, call Gemini, process tool calls.

        Parameters
        ----------
        context : dict
            Contextual data (blueprint, data profile, requirements, etc.)

        Returns
        -------
        AgentResult
        """
        start = time.time()
        result = AgentResult(agent_name=self.agent_name)

        try:
            # 1. Pre-load reference files into context
            ref_context = self._load_reference_files()

            # 1b. Load memory bank (learnings from past runs)
            memory_notes = self._load_memory_bank()

            # 2. Build messages — inject memory into system prompt
            system = self.system_prompt
            if memory_notes:
                system += (
                    "\n\n## MEMORY BANK — Lessons from Past Runs\n"
                    "The following are critical lessons you learned from previous client "
                    "onboarding runs. **You MUST follow these rules** to avoid repeating "
                    "past mistakes:\n\n"
                    f"{memory_notes}\n"
                )
            user = self.user_prompt({**context, "reference_files": ref_context})

            # 3. Determine model and token limit
            model = self._get_model()
            max_tokens = self._get_max_tokens()

            logger.info(
                "agent_start",
                extra={
                    "agent": self.agent_name,
                    "model": model,
                    "max_tokens": max_tokens,
                },
            )

            # 4. Tool-calling loop
            messages = [
                types.Content(role="user", parts=[types.Part.from_text(text=user)]),
            ]

            max_iterations = 15
            for iteration in range(max_iterations):
                response = self._client.models.generate_content(
                    model=model,
                    contents=messages,
                    config=types.GenerateContentConfig(
                        system_instruction=system,
                        tools=self.tool_definitions,
                        max_output_tokens=max_tokens,
                        temperature=settings.GEMINI_TEMPERATURE,
                    ),
                )

                if not response.candidates:
                    logger.warning("No candidates in response for %s", self.agent_name)
                    break

                candidate = response.candidates[0]

                # Check for function calls
                has_function_call = False
                if candidate.content and candidate.content.parts:
                    for part in candidate.content.parts:
                        if part.function_call:
                            has_function_call = True

                if not has_function_call:
                    # No tool calls → final response
                    if candidate.content and candidate.content.parts:
                        result.llm_response = "".join(
                            p.text for p in candidate.content.parts if p.text
                        )
                    break

                # Process tool calls
                messages.append(candidate.content)
                tool_results = []

                for part in candidate.content.parts:
                    if not part.function_call:
                        continue

                    fc = part.function_call
                    tool_name = fc.name
                    tool_args = dict(fc.args) if fc.args else {}

                    logger.info(
                        "tool_call",
                        extra={
                            "agent": self.agent_name,
                            "tool": tool_name,
                            "args": tool_args,
                            "iteration": iteration,
                        },
                    )

                    # Execute tool
                    tool_result = self._execute_tool(tool_name, tool_args)
                    result.tool_calls.append({
                        "tool": tool_name,
                        "args": tool_args,
                        "success": tool_result.get("success", True),
                    })

                    if tool_name == "write_tenant_file" and tool_result.get("success"):
                        result.files_written.append(tool_args.get("relative_path", ""))

                    tool_results.append(
                        types.Part.from_function_response(
                            name=tool_name,
                            response=tool_result,
                        )
                    )

                messages.append(
                    types.Content(role="user", parts=tool_results)
                )

            # Capture token usage
            if response.usage_metadata:
                result.tokens_used = (
                    (response.usage_metadata.prompt_token_count or 0)
                    + (response.usage_metadata.candidates_token_count or 0)
                )

        except Exception as exc:
            logger.exception("Agent %s failed", self.agent_name)
            result.success = False
            result.error = str(exc)

        result.execution_time_ms = (time.time() - start) * 1000
        logger.info(
            "agent_complete",
            extra={
                "agent": self.agent_name,
                "files_written": len(result.files_written),
                "tool_calls": len(result.tool_calls),
                "tokens": result.tokens_used,
                "time_ms": round(result.execution_time_ms),
                "success": result.success,
            },
        )
        return result

    # ------------------------------------------------------------------
    # Tool execution
    # ------------------------------------------------------------------

    def _execute_tool(self, tool_name: str, tool_args: dict) -> dict:
        """Execute a tool call and return the result dict."""
        try:
            if tool_name == "read_reference_file":
                return self._tool_read_reference_file(tool_args["relative_path"])
            elif tool_name == "write_tenant_file":
                return self._tool_write_tenant_file(
                    tool_args["relative_path"],
                    tool_args["content"],
                )
            elif tool_name == "read_generated_file":
                return self._tool_read_generated_file(tool_args["relative_path"])
            elif tool_name == "save_agent_memory":
                return self._tool_save_agent_memory(
                    tool_args.get("agent_name", self.agent_name),
                    tool_args.get("learning_note", ""),
                )
            elif tool_name == "list_generated_files":
                return self._tool_list_generated_files()
            else:
                return {"success": False, "error": f"Unknown tool: {tool_name}"}
        except Exception as exc:
            return {"success": False, "error": str(exc)}

    def _tool_read_reference_file(self, relative_path: str) -> dict:
        """Read a file from the reference backend."""
        full_path = os.path.join(self.reference_dir, relative_path)
        if not os.path.exists(full_path):
            return {"success": False, "error": f"File not found: {relative_path}"}
        with open(full_path, "r", encoding="utf-8") as f:
            content = f.read()
        return {"success": True, "content": content, "path": relative_path}

    def _tool_write_tenant_file(self, relative_path: str, content: str) -> dict:
        """Write a file to the new tenant's backend."""
        full_path = os.path.join(self.target_dir, relative_path)
        os.makedirs(os.path.dirname(full_path), exist_ok=True)
        with open(full_path, "w", encoding="utf-8") as f:
            f.write(content)
        logger.info("Wrote file: %s", relative_path)
        return {"success": True, "path": relative_path, "bytes_written": len(content)}

    def _tool_read_generated_file(self, relative_path: str) -> dict:
        """Read a file from the target backend (generated by a prior agent)."""
        # First check prior_outputs (in-memory)
        if relative_path in self.prior_outputs:
            return {
                "success": True,
                "content": self.prior_outputs[relative_path],
                "path": relative_path,
            }
        # Then check on disk
        full_path = os.path.join(self.target_dir, relative_path)
        if not os.path.exists(full_path):
            return {"success": False, "error": f"File not found: {relative_path}"}
        with open(full_path, "r", encoding="utf-8") as f:
            content = f.read()
        return {"success": True, "content": content, "path": relative_path}

    def _tool_save_agent_memory(self, agent_name: str, learning_note: str) -> dict:
        """Persist a learning note to the memory bank for error recovery."""
        import datetime
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        memory_dir = os.path.join(base_dir, "memory_bank")
        os.makedirs(memory_dir, exist_ok=True)

        file_path = os.path.join(memory_dir, f"{agent_name}.markdown")
        try:
            timestamp = datetime.datetime.now().isoformat()
            with open(file_path, "a", encoding="utf-8") as f:
                f.write(f"\n### Memory Entry: {timestamp}\n")
                f.write(f"{learning_note}\n")
            return {"success": True, "message": f"Saved memory to {agent_name}.markdown"}
        except Exception as exc:
            return {"success": False, "error": f"Failed to save memory: {exc}"}

    def _tool_list_generated_files(self) -> dict:
        """List all Python files generated so far in the target backend."""
        from pathlib import Path
        target_path = Path(self.target_dir)
        found = []
        if target_path.exists():
            for py_file in sorted(target_path.rglob("*.py")):
                found.append(str(py_file.relative_to(target_path)))
        return {"success": True, "files": found, "count": len(found)}

    # ------------------------------------------------------------------
    # Reference file loading
    # ------------------------------------------------------------------

    def _load_reference_files(self) -> dict[str, str]:
        """Pre-load all reference files for this agent."""
        ref_files: dict[str, str] = {}
        try:
            file_list = get_reference_files(self.agent_name)
        except KeyError:
            logger.warning("No reference files registered for agent '%s'", self.agent_name)
            return ref_files

        for rel_path in file_list:
            full_path = os.path.join(self.reference_dir, rel_path)
            if os.path.exists(full_path):
                try:
                    with open(full_path, "r", encoding="utf-8") as f:
                        ref_files[rel_path] = f.read()
                except Exception as exc:
                    logger.warning("Could not read reference file %s: %s", rel_path, exc)
            else:
                logger.warning("Reference file not found: %s", full_path)

        return ref_files

    # ------------------------------------------------------------------
    # Memory bank (learning over time)
    # ------------------------------------------------------------------

    def _load_memory_bank(self) -> str:
        """Load accumulated learning notes from past runs.

        Each agent has a persistent memory file at:
            memory_bank/{agent_name}.markdown

        These contain lessons learned from verification failures, repair
        cycles, and successful patterns discovered during past client
        onboarding runs. The content is injected into the system prompt
        so the agent never repeats the same mistake.

        Returns
        -------
        str
            Accumulated memory notes, or empty string if no memories exist.
        """
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        memory_file = os.path.join(base_dir, "memory_bank", f"{self.agent_name}.markdown")

        if not os.path.exists(memory_file):
            logger.info("No memory bank found for %s (first run)", self.agent_name)
            return ""

        try:
            with open(memory_file, "r", encoding="utf-8") as f:
                content = f.read().strip()
            if content:
                # Count entries
                entry_count = content.count("### Memory Entry:")
                logger.info(
                    "Loaded memory bank for %s: %d entries, %d chars",
                    self.agent_name, entry_count, len(content),
                )
            return content
        except Exception as exc:
            logger.warning("Could not load memory bank for %s: %s", self.agent_name, exc)
            return ""

    def _record_success(self, tenant_name: str, files_written: list[str]) -> None:
        """Record a successful generation to the memory bank.

        Called after verification passes. Records which files were generated
        and for which client, so the agent builds up a history of what works.

        Parameters
        ----------
        tenant_name : str
            Name of the client that was successfully onboarded.
        files_written : list[str]
            Relative paths of files this agent successfully generated.
        """
        import datetime
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        memory_dir = os.path.join(base_dir, "memory_bank")
        os.makedirs(memory_dir, exist_ok=True)

        file_path = os.path.join(memory_dir, f"{self.agent_name}.markdown")
        try:
            timestamp = datetime.datetime.now().isoformat()
            with open(file_path, "a", encoding="utf-8") as f:
                f.write(f"\n### Success Log: {timestamp}\n")
                f.write(f"- Client: {tenant_name}\n")
                f.write(f"- Files generated: {', '.join(files_written)}\n")
                f.write(f"- All verification checks passed.\n")
            logger.info("Recorded success for %s (client: %s)", self.agent_name, tenant_name)
        except Exception as exc:
            logger.warning("Could not record success: %s", exc)

    def _get_model(self) -> str:
        """Determine which Gemini model to use for this agent."""
        # Agent-specific overrides
        if self.agent_name == "architecture_agent" and settings.GEMINI_ARCHITECTURE_MODEL:
            return settings.GEMINI_ARCHITECTURE_MODEL
        if self.agent_name in ("urls_agent",) and settings.GEMINI_SIMPLE_MODEL:
            return settings.GEMINI_SIMPLE_MODEL
        if settings.GEMINI_CODEGEN_MODEL:
            return settings.GEMINI_CODEGEN_MODEL
        return settings.GEMINI_MODEL

    def _get_max_tokens(self) -> int:
        """Determine the max output tokens for this agent."""
        return settings.AGENT_TOKEN_LIMITS.get(
            self.agent_name,
            settings.GEMINI_MAX_TOKENS,
        )