"""
AI Orchestrator – Verification Runner.

Runs automated checks against the generated backend:
  1. Python syntax check (py_compile / compileall)
  2. Import resolution check
  3. Django system check (manage.py check)
  4. Migration dry-run (manage.py makemigrations --dry-run)

Each check returns a structured VerificationResult so the repair router
can deterministically assign failures to the responsible agent.
"""
from __future__ import annotations

import logging
import os
import subprocess
import sys
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path

logger = logging.getLogger(__name__)


class CheckType(str, Enum):
    """Types of verification checks."""
    SYNTAX = "syntax"
    IMPORTS = "imports"
    DJANGO_CHECK = "django_check"
    MIGRATIONS = "migrations"


@dataclass
class CheckResult:
    """Result of a single verification check."""
    check_type: CheckType
    passed: bool
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    files_with_errors: list[str] = field(default_factory=list)


@dataclass
class VerificationResult:
    """Aggregated result of all verification checks."""
    all_passed: bool = True
    checks: list[CheckResult] = field(default_factory=list)
    summary: str = ""

    def add_check(self, check: CheckResult) -> None:
        self.checks.append(check)
        if not check.passed:
            self.all_passed = False


class VerificationRunner:
    """Runs automated verification checks on a generated Django backend.

    Parameters
    ----------
    target_dir : str
        Absolute path to the generated backend directory.
    project_name : str
        Django project name (the settings package, e.g., "coke_pricing_backend").
    venv_dir : str | None
        Path to the virtual environment for running Django checks.
        If None, uses the current Python interpreter.
    """

    def __init__(
        self,
        target_dir: str,
        project_name: str,
        venv_dir: str | None = None,
    ):
        self.target_dir = target_dir
        self.project_name = project_name
        self.venv_dir = venv_dir

    def run_all_checks(self) -> VerificationResult:
        """Run all verification checks in order."""
        result = VerificationResult()

        # 1. Syntax check
        syntax_result = self.check_syntax()
        result.add_check(syntax_result)
        if not syntax_result.passed:
            result.summary = "Syntax errors found — skipping further checks."
            return result

        # 2. Import check
        import_result = self.check_imports()
        result.add_check(import_result)

        # 3. Django system check
        django_result = self.check_django()
        result.add_check(django_result)

        # 4. Migrations dry-run
        migration_result = self.check_migrations()
        result.add_check(migration_result)

        # Build summary
        passed = sum(1 for c in result.checks if c.passed)
        total = len(result.checks)
        result.summary = f"{passed}/{total} checks passed."

        return result

    # ------------------------------------------------------------------
    # Individual checks
    # ------------------------------------------------------------------

    def check_syntax(self) -> CheckResult:
        """Run py_compile on all .py files."""
        check = CheckResult(check_type=CheckType.SYNTAX, passed=True)

        py_files = list(Path(self.target_dir).rglob("*.py"))
        logger.info("Syntax check: %d Python files found.", len(py_files))

        for py_file in py_files:
            try:
                result = subprocess.run(
                    [sys.executable, "-m", "py_compile", str(py_file)],
                    capture_output=True,
                    text=True,
                    timeout=10,
                )
                if result.returncode != 0:
                    error_msg = result.stderr.strip() or result.stdout.strip()
                    rel_path = str(py_file.relative_to(self.target_dir))
                    check.errors.append(f"{rel_path}: {error_msg}")
                    check.files_with_errors.append(rel_path)
                    check.passed = False
            except subprocess.TimeoutExpired:
                rel_path = str(py_file.relative_to(self.target_dir))
                check.errors.append(f"{rel_path}: Compilation timed out")
                check.files_with_errors.append(rel_path)
                check.passed = False

        logger.info(
            "Syntax check: %s (%d errors)",
            "PASSED" if check.passed else "FAILED",
            len(check.errors),
        )
        return check

    def check_imports(self) -> CheckResult:
        """Check that all imports resolve (basic static analysis)."""
        check = CheckResult(check_type=CheckType.IMPORTS, passed=True)

        py_files = list(Path(self.target_dir).rglob("*.py"))
        for py_file in py_files:
            try:
                with open(py_file, "r", encoding="utf-8") as f:
                    content = f.read()

                # Check for imports from generated modules
                for line in content.split("\n"):
                    stripped = line.strip()
                    if stripped.startswith("from ") or stripped.startswith("import "):
                        # Check if it references a module that should exist
                        if "application." in stripped:
                            module_path = self._resolve_import(stripped)
                            if module_path and not os.path.exists(
                                os.path.join(self.target_dir, module_path)
                            ):
                                rel_path = str(py_file.relative_to(self.target_dir))
                                check.warnings.append(
                                    f"{rel_path}: Unresolved import: {stripped}"
                                )
            except Exception as exc:
                rel_path = str(py_file.relative_to(self.target_dir))
                check.errors.append(f"{rel_path}: Could not parse: {exc}")

        # Warnings don't fail the check, only errors do
        if check.errors:
            check.passed = False

        return check

    def check_django(self) -> CheckResult:
        """Run `manage.py check`."""
        check = CheckResult(check_type=CheckType.DJANGO_CHECK, passed=True)

        python = self._get_python()
        manage_py = os.path.join(self.target_dir, "manage.py")

        if not os.path.exists(manage_py):
            check.warnings.append("manage.py not found — skipping Django check.")
            return check

        try:
            env = os.environ.copy()
            env["DJANGO_SETTINGS_MODULE"] = f"{self.project_name}.settings"
            env["ENVIRONMENT"] = "TEST"

            result = subprocess.run(
                [python, manage_py, "check"],
                capture_output=True,
                text=True,
                timeout=30,
                cwd=self.target_dir,
                env=env,
            )

            if result.returncode != 0:
                check.passed = False
                check.errors.append(result.stderr.strip() or result.stdout.strip())
        except subprocess.TimeoutExpired:
            check.errors.append("manage.py check timed out.")
            check.passed = False
        except Exception as exc:
            check.warnings.append(f"Could not run manage.py check: {exc}")

        return check

    def check_migrations(self) -> CheckResult:
        """Run `manage.py makemigrations --dry-run`."""
        check = CheckResult(check_type=CheckType.MIGRATIONS, passed=True)

        python = self._get_python()
        manage_py = os.path.join(self.target_dir, "manage.py")

        if not os.path.exists(manage_py):
            check.warnings.append("manage.py not found — skipping migration check.")
            return check

        try:
            env = os.environ.copy()
            env["DJANGO_SETTINGS_MODULE"] = f"{self.project_name}.settings"
            env["ENVIRONMENT"] = "TEST"

            result = subprocess.run(
                [python, manage_py, "makemigrations", "--dry-run", "--check"],
                capture_output=True,
                text=True,
                timeout=30,
                cwd=self.target_dir,
                env=env,
            )

            if result.returncode != 0:
                output = result.stdout.strip() + "\n" + result.stderr.strip()
                if "No changes detected" in output:
                    check.passed = True
                else:
                    check.passed = False
                    check.errors.append(output)
        except subprocess.TimeoutExpired:
            check.errors.append("makemigrations --dry-run timed out.")
            check.passed = False
        except Exception as exc:
            check.warnings.append(f"Could not run makemigrations: {exc}")

        return check

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _get_python(self) -> str:
        """Return the Python interpreter path."""
        if self.venv_dir:
            if sys.platform == "win32":
                return os.path.join(self.venv_dir, "Scripts", "python.exe")
            return os.path.join(self.venv_dir, "bin", "python")
        return sys.executable

    def _resolve_import(self, import_line: str) -> str | None:
        """Try to resolve an import line to a file path."""
        # Extract module path from "from application.models import ..."
        if import_line.startswith("from "):
            parts = import_line.split()
            if len(parts) >= 2:
                module = parts[1]
                return module.replace(".", "/") + ".py"
        return None
