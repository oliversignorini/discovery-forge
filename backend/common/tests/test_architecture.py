"""Enforces the dependency direction the whole design rests on: assistant may
import domain apps, but no app underneath it — the domain apps, and `common`,
which every domain app builds on — may depend on assistant (design §3 / review F2).

This used to check only literal `import assistant` statements. That missed a real
violation: common.AuditEvent.proposed_action was a
`models.ForeignKey("assistant.ProposedAction", ...)` — a dependency expressed as a
string model reference, which never shows up as an `ast.Import`/`ast.ImportFrom`
node. A hard FK from `common` to `assistant` is worse than one from a domain app:
`assistant` imports `common` (for TimeStampedModel), so it closes a real cycle
(common -> assistant -> common), not just a one-way violation. The check now also
walks every string constant in the file for an `assistant.<Model>` reference,
which is how Django resolves lazy FK/GenericForeignKey targets.
"""

import ast
import re
from pathlib import Path

import pytest

# Every app that sits underneath `assistant` in the dependency direction —
# domain apps plus `common`, which they all build on and which `assistant` itself
# imports.
NON_ASSISTANT_APPS = ["common", "discovery", "opportunities", "prototypes", "patterns"]
BACKEND_DIR = Path(__file__).resolve().parent.parent.parent
THIS_FILE = Path(__file__).resolve()

_ASSISTANT_MODEL_REF = re.compile(r"^assistant\.[A-Za-z_]")


def _assistant_references(py_file: Path) -> list[str]:
    """Every way a file could depend on `assistant`: a Python import, or a string
    constant naming an `assistant.<Model>` (a lazy FK/GenericForeignKey target)."""
    tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
    reasons = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            if any(alias.name == "assistant" or alias.name.startswith("assistant.") for alias in node.names):
                reasons.append(f"import {', '.join(a.name for a in node.names)} (line {node.lineno})")
        elif isinstance(node, ast.ImportFrom):
            if node.module and (node.module == "assistant" or node.module.startswith("assistant.")):
                reasons.append(f"from {node.module} import ... (line {node.lineno})")
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            if _ASSISTANT_MODEL_REF.match(node.value):
                reasons.append(f"string reference {node.value!r} (line {node.lineno})")
    return reasons


@pytest.mark.parametrize("app_name", NON_ASSISTANT_APPS)
def test_app_does_not_depend_on_assistant(app_name):
    app_dir = BACKEND_DIR / app_name
    offenders = {}
    for py_file in app_dir.rglob("*.py"):
        if "migrations" in py_file.parts:
            continue
        if py_file.resolve() == THIS_FILE:
            # This module's own regression tests intentionally contain the
            # `assistant.ProposedAction` literal as a fixture for the detector below —
            # that's test-of-the-test scaffolding, not a real dependency.
            continue
        reasons = _assistant_references(py_file)
        if reasons:
            offenders[str(py_file.relative_to(BACKEND_DIR))] = reasons
    assert not offenders, f"{app_name} depends on assistant: {offenders}"


def test_string_fk_reference_detector_catches_the_bug_that_slipped_through(tmp_path):
    """Regression test for the detector itself: the historical bug was
    `models.ForeignKey("assistant.ProposedAction", ...)` in common/models.py, which
    an import-only check could never see."""
    offending_file = tmp_path / "models.py"
    offending_file.write_text(
        'from django.db import models\n\n'
        'class Example(models.Model):\n'
        '    proposed_action = models.ForeignKey(\n'
        '        "assistant.ProposedAction", null=True, on_delete=models.SET_NULL\n'
        '    )\n',
        encoding="utf-8",
    )
    reasons = _assistant_references(offending_file)
    assert any("assistant.ProposedAction" in r for r in reasons)


def test_string_fk_reference_detector_ignores_unrelated_strings(tmp_path):
    clean_file = tmp_path / "models.py"
    clean_file.write_text(
        'from django.db import models\n\n'
        'class Example(models.Model):\n'
        '    name = models.CharField(max_length=100, help_text="not about assistant")\n',
        encoding="utf-8",
    )
    assert _assistant_references(clean_file) == []
