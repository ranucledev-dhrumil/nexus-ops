"""Import-boundary tests between core and services."""

import ast
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
CORE_DIR = REPO_ROOT / "core"


def test_services_imports_core_cleanly() -> None:
    """Verify services imports core without errors or circular imports."""
    import core
    import services

    assert services.CORE_VERSION == core.__version__


def test_core_never_imports_services() -> None:
    """Verify no Python module under core/ imports services."""
    py_files = sorted(CORE_DIR.rglob("*.py"))
    assert py_files, "Expected at least one Python file under core/"

    violations: list[str] = []
    for py_file in py_files:
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name == "services" or alias.name.startswith("services."):
                        violations.append(
                            f"{py_file.relative_to(REPO_ROOT)}:{node.lineno} import {alias.name}"
                        )
            elif isinstance(node, ast.ImportFrom):
                module = node.module or ""
                if module == "services" or module.startswith("services."):
                    violations.append(
                        f"{py_file.relative_to(REPO_ROOT)}:{node.lineno} from {module} import ..."
                    )

    assert not violations, "core/ must never import services/:\n" + "\n".join(violations)
