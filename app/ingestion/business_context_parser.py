"""
AI Orchestrator – Business Context Parser.

Uses Gemini LLM to extract structured sections from the business
understanding markdown file. Falls back to regex-based extraction
when LLM is not available.
"""
from __future__ import annotations

import logging
import re
from pathlib import Path

from app.schemas.ingestion import (
    FormulaSpec,
    NormalizedBusinessContext,
    ValidationRule,
)

logger = logging.getLogger(__name__)


def parse_business_context(file_path: str | Path) -> NormalizedBusinessContext:
    """Parse a business context markdown file.

    This uses deterministic regex extraction for the structured sections
    (formulas, validation rules) and preserves raw text for the LLM to
    process during architecture synthesis.

    Parameters
    ----------
    file_path : str | Path
        Path to the business context markdown file.

    Returns
    -------
    NormalizedBusinessContext
    """
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"Business context file not found: {path}")

    logger.info("Parsing business context: %s", path.name)

    with open(path, "r", encoding="utf-8") as f:
        content = f.read()

    # Extract client name from title
    client_name = _extract_title(content)

    # Extract sections by heading
    sections = _split_sections(content)

    # Parse formulas from "Pricing Logic" / "Math" sections
    formulas = _extract_formulas(sections)

    # Parse validation rules from "Validation" / "Constraints" sections
    rules = _extract_validation_rules(sections)

    # Extract agent instructions
    agent_instructions = _extract_agent_instructions(sections)

    # Extract client profile
    profile_text = sections.get("client_profile", sections.get("overview", ""))

    # Detect industry from content
    industry = _detect_industry(content)

    result = NormalizedBusinessContext(
        client_name=client_name,
        industry=industry,
        client_profile=profile_text or None,
        pricing_logic=formulas,
        validation_constraints=rules,
        agent_instructions=agent_instructions,
        additional_notes=sections.get("notes", None),
    )

    logger.info(
        "Business context parsed: client=%s, %d formulas, %d rules.",
        client_name,
        len(formulas),
        len(rules),
    )
    return result


# ---------------------------------------------------------------------------
# Private helpers
# ---------------------------------------------------------------------------

def _extract_title(content: str) -> str:
    """Extract client name from the first H1 heading."""
    match = re.search(r"^#\s+(?:Business Understanding:\s*)?(.+)$", content, re.MULTILINE)
    if match:
        return match.group(1).strip()
    # Fallback: first line
    first_line = content.strip().split("\n")[0]
    return first_line.lstrip("#").strip()


def _split_sections(content: str) -> dict[str, str]:
    """Split the markdown into sections by H2/H3 headings."""
    sections: dict[str, str] = {}
    current_key: str = "overview"
    current_lines: list[str] = []

    for line in content.split("\n"):
        heading_match = re.match(r"^#{2,3}\s+\d*\.?\s*(.+)$", line)
        if heading_match:
            # Save previous section
            if current_lines:
                sections[current_key] = "\n".join(current_lines).strip()

            # Normalize new section key
            raw_key = heading_match.group(1).strip()
            current_key = _normalize_section_key(raw_key)
            current_lines = []
        else:
            current_lines.append(line)

    # Save last section
    if current_lines:
        sections[current_key] = "\n".join(current_lines).strip()

    return sections


def _normalize_section_key(heading: str) -> str:
    """Normalize a heading into a snake_case key."""
    s = heading.lower()
    s = re.sub(r"[^\w\s]", "", s)
    s = re.sub(r"\s+", "_", s).strip("_")
    # Map common variations to canonical keys
    key_map = {
        "client_profile": "client_profile",
        "core_pricing_logic__math": "pricing_logic",
        "core_pricing_logic_math": "pricing_logic",
        "pricing_logic": "pricing_logic",
        "channel_validation_constraints": "validation_constraints",
        "validation_constraints": "validation_constraints",
        "ai_factory_instructions": "agent_instructions",
        "factory_instructions": "agent_instructions",
    }
    return key_map.get(s, s)


def _extract_formulas(sections: dict[str, str]) -> list[FormulaSpec]:
    """Extract pricing formulas from the business context."""
    formulas: list[FormulaSpec] = []
    text = sections.get("pricing_logic", "")
    if not text:
        return formulas

    # Match patterns like: **Name:** `formula = expression`
    # or: * **Name:** `expression`
    formula_patterns = [
        re.compile(r"\*\*(.+?)(?:Calculation|:)\*\*\s*[`:]?\s*(.+?)(?:`|$)", re.MULTILINE),
        re.compile(r"`([^`]+?)\s*=\s*([^`]+?)`", re.MULTILINE),
    ]

    for pattern in formula_patterns:
        for match in pattern.finditer(text):
            name = match.group(1).strip().rstrip(":")
            formula = match.group(2).strip()
            if name and formula and len(formula) > 3:
                formulas.append(FormulaSpec(
                    name=_to_snake_case(name),
                    formula=formula,
                    description=name,
                ))

    return formulas


def _extract_validation_rules(sections: dict[str, str]) -> list[ValidationRule]:
    """Extract validation rules from the business context."""
    rules: list[ValidationRule] = []
    text = sections.get("validation_constraints", "")
    if not text:
        return rules

    # Match numbered rules: "1. **Channel:** Rule description"
    rule_pattern = re.compile(
        r"\d+\.\s+\*\*(.+?)(?:Channel)?:?\*\*\s*(.+?)(?=\n\d+\.|\n##|\Z)",
        re.DOTALL,
    )

    for match in rule_pattern.finditer(text):
        name = match.group(1).strip().rstrip(":")
        condition = match.group(2).strip()
        rules.append(ValidationRule(
            name=_to_snake_case(name),
            condition=condition,
            error_message=f"Validation failed: {name}",
        ))

    return rules


def _extract_agent_instructions(sections: dict[str, str]) -> dict[str, str]:
    """Extract per-agent instructions from the AI Factory Instructions section."""
    instructions: dict[str, str] = {}
    text = sections.get("agent_instructions", "")
    if not text:
        return instructions

    # Match patterns like: "* **Agent Name:** Instruction"
    pattern = re.compile(r"\*\s+\*\*(.+?):\*\*\s*(.+?)(?=\n\*|\Z)", re.DOTALL)
    for match in pattern.finditer(text):
        agent_name = _to_snake_case(match.group(1).strip())
        instruction = match.group(2).strip()
        instructions[agent_name] = instruction

    return instructions


def _detect_industry(content: str) -> str | None:
    """Detect industry from content keywords."""
    content_lower = content.lower()
    industry_keywords = {
        "fmcg": "FMCG",
        "beverage": "Beverage",
        "food": "Food & Beverage",
        "consumer packaged goods": "CPG",
        "cpg": "CPG",
        "retail": "Retail",
        "pharmaceutical": "Pharmaceutical",
    }
    for keyword, industry in industry_keywords.items():
        if keyword in content_lower:
            return industry
    return None


def _to_snake_case(text: str) -> str:
    """Convert text to snake_case."""
    s = re.sub(r"[^\w\s]", "", text)
    s = re.sub(r"\s+", "_", s)
    return s.lower().strip("_")
