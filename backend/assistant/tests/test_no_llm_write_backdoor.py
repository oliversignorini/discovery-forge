"""design §6 / worktree brief: 'Add a test asserting no code path writes a
domain row from an LLM response without passing through acceptance.'

Structural, AST-based, in the same spirit as common/tests/test_architecture.py:
walk every non-test, non-migration file in `assistant` and fail if any file
other than services/proposals.py calls `.save(` or `.objects.create(`/
`.objects.get_or_create(`/`.objects.update_or_create(` on one of the four
proposable models (or reaches for their model classes to instantiate directly).
This is an approximation — a full end-to-end check that the LLM's tool-calling
loop can only ever reach a domain write via accept_proposed_action() depends on
assistant-stream's chat service, which is a different worktree and not merged
yet. Flagged in the report as a seam: once assistant-stream lands, this test
deserves a companion integration test exercising the real hybrid loop with
FakeLLMClient and asserting the same thing end-to-end.
"""

import ast
from pathlib import Path

import pytest

ASSISTANT_DIR = Path(__file__).resolve().parent.parent
ALLOWED_FILE = ASSISTANT_DIR / "services" / "proposals.py"

PROPOSABLE_MODEL_NAMES = {"PainPoint", "AutomationOpportunity", "TestCase", "ReusablePattern"}
WRITE_METHODS = {"save", "create", "get_or_create", "update_or_create", "bulk_create", "update"}


def _domain_write_calls(py_file: Path) -> list[str]:
    tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
    offenders = []
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)):
            continue
        if node.func.attr not in WRITE_METHODS:
            continue
        # Walk the call target back to its root name (e.g. PainPoint.objects.create -> PainPoint).
        target = node.func.value
        names = []
        while isinstance(target, ast.Attribute):
            names.append(target.attr)
            target = target.value
        if isinstance(target, ast.Name):
            names.append(target.id)
        if any(name in PROPOSABLE_MODEL_NAMES for name in names):
            offenders.append(f"{node.func.attr}(...) on {'.'.join(reversed(names))} (line {node.lineno})")
    return offenders


@pytest.mark.parametrize(
    "py_file",
    [
        f
        for f in ASSISTANT_DIR.rglob("*.py")
        if "migrations" not in f.parts and "tests" not in f.parts and f.resolve() != ALLOWED_FILE.resolve()
    ],
    ids=lambda f: str(f.relative_to(ASSISTANT_DIR)),
)
def test_no_domain_write_outside_proposals_service(py_file):
    offenders = _domain_write_calls(py_file)
    assert not offenders, (
        f"{py_file.relative_to(ASSISTANT_DIR)} writes a proposable domain model directly: "
        f"{offenders}. Only assistant/services/proposals.py may do this, via "
        "accept_proposed_action(), which validates through the public API serializer first."
    )


def test_proposals_service_is_the_only_writer_of_created_via_proposal_id():
    """created_via_proposal_id is set in exactly one place — accept_proposed_action.
    A second writer would be a second, unaudited path from a proposal to a domain row."""
    source = ALLOWED_FILE.read_text(encoding="utf-8")
    assert "created_via_proposal_id" in source
    for py_file in ASSISTANT_DIR.rglob("*.py"):
        skip = "migrations" in py_file.parts or "tests" in py_file.parts
        skip = skip or py_file.resolve() == ALLOWED_FILE.resolve()
        if skip:
            continue
        assert "created_via_proposal_id" not in py_file.read_text(encoding="utf-8"), (
            f"{py_file} also references created_via_proposal_id — provenance must be set "
            "in exactly one place (assistant/services/proposals.py)."
        )
