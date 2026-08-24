"""Enforces the dependency direction the whole design rests on: assistant may
import domain apps, domain apps never import assistant (design §3 / review F2)."""

import ast
from pathlib import Path

import pytest

DOMAIN_APPS = ["discovery", "opportunities", "prototypes", "patterns"]
BACKEND_DIR = Path(__file__).resolve().parent.parent.parent


def _imports_assistant(py_file: Path) -> bool:
    tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            if any(alias.name == "assistant" or alias.name.startswith("assistant.") for alias in node.names):
                return True
        elif isinstance(node, ast.ImportFrom):
            if node.module and (node.module == "assistant" or node.module.startswith("assistant.")):
                return True
    return False


@pytest.mark.parametrize("app_name", DOMAIN_APPS)
def test_domain_app_does_not_import_assistant(app_name):
    app_dir = BACKEND_DIR / app_name
    offenders = [
        str(py_file.relative_to(BACKEND_DIR))
        for py_file in app_dir.rglob("*.py")
        if "migrations" not in py_file.parts and _imports_assistant(py_file)
    ]
    assert not offenders, f"{app_name} imports assistant in: {offenders}"
