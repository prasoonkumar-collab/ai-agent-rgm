"""
AI Orchestrator – Storage Agent.

Generates the infrastructure/settings files:
  - <project>/settings/__init__.py
  - <project>/settings/base.py (Config + Constant classes)
  - <project>/settings/environment.py
  - <project>/wrkspc_handler.py (DatabricksWorkspace)
  - <project>/middleware.py
  - <project>/auth_view.py
  - <project>/urls.py (root URL config)
  - <project>/wsgi.py
  - <project>/asgi.py
  - manage.py
  - requirements.txt
"""
from __future__ import annotations

from typing import Any

from app.agents.base_agent import BaseAgent


class StorageAgent(BaseAgent):
    """Generates settings, storage handler, and project infrastructure."""

    agent_name = "storage_agent"

    @property
    def system_prompt(self) -> str:
        return _SYSTEM_PROMPT

    def user_prompt(self, context: dict[str, Any]) -> str:
        parts: list[str] = [
            "# Task: Generate Project Infrastructure & Settings\n",
            "\n## Files to Generate\n"
            "1. `<project>/settings/__init__.py`\n"
            "2. `<project>/settings/base.py` (with Config + Constant classes)\n"
            "3. `<project>/settings/environment.py`\n"
            "4. `<project>/wrkspc_handler.py`\n"
            "5. `<project>/middleware.py`\n"
            "6. `<project>/auth_view.py`\n"
            "7. `<project>/urls.py` (root)\n"
            "8. `<project>/wsgi.py`\n"
            "9. `<project>/asgi.py`\n"
            "10. `manage.py`\n"
            "11. `requirements.txt`\n",
        ]

        arch = context.get("architecture")
        if arch:
            parts.append(f"\n## Architecture Spec\n```\n{arch}\n```\n")

        ref_files = context.get("reference_files", {})
        for path, content in ref_files.items():
            parts.append(f"\n## Reference: {path}\n```python\n{content}\n```\n")

        for path, content in self.prior_outputs.items():
            if "models" in path:
                parts.append(f"\n## Already Generated: {path}\n```python\n{content}\n```\n")

        parts.append(
            "\n## Instructions\n"
            "1. Read the reference settings and wrkspc_handler files.\n"
            "2. Generate all infrastructure files adapted for this tenant.\n"
            "3. The Config class MUST have ALL column name constants from the architecture.\n"
            "4. The Constant class MUST have all status codes and message strings.\n"
            "5. Write each file using `write_tenant_file`.\n"
        )
        return "\n".join(parts)


_SYSTEM_PROMPT = """You are the Storage Agent in a multi-agent AI software factory.

## Your Task
Generate ALL project infrastructure and settings files.

## Most Critical: `settings/base.py`
Must contain:

### `Constant` Class (ALL string keys used across the app):
```python
class Constant:
    SUCCESS = 'Success'
    ALREADY_EXISTS = 'Already exists'
    NOT_FOUND = 'Not found'
    STATUS_DRAFT = 1
    STATUS_PROCESSING = 2
    STATUS_COMPLETED = 3
    STATUS_DELETED = 0
    STATUS_FAILED = 4
    # ... 30+ more constants
```

### `Config` Class (ALL column name constants):
```python
class Config:
    # Payload keys
    BASE_SCENARIO_NAME = 'base_scenario_name'
    # Input data columns
    COL_RETAILER = 'retailer'
    COL_CATEGORY = 'category'
    # ... ALL columns from the architecture's config_columns
    # Calculated output columns
    COL_NEW_PRICE = 'New_Price'
    COL_GROSS_REVENUE = 'Gross_Revenue'
    # ... ALL output columns
    # Filter lists
    GEO_FILTER_LIST = [...]
    PRODUCT_FILTER_LIST = [...]
```

## DatabricksWorkspace (`wrkspc_handler.py`)
```python
class DatabricksWorkspace:
    def __init__(self): ...
    def read_from_volume(self, path: str) -> pd.DataFrame: ...
    def upload_to_volume(self, df_or_file, path: str) -> None: ...
    def delete_scenario_files(self, path: str) -> None: ...
```

## Critical Rules
- Config column names MUST match the DataFrame column names in the CSV
- The Config class MUST have EVERY column used by the calculations agent
- INSTALLED_APPS must include: corsheaders, rest_framework, drf_yasg, application, authentication
- Database config must support both SQLite (TEST) and PostgreSQL (PROD)
- Write COMPLETE code — no "..." or "pass" placeholders
"""
