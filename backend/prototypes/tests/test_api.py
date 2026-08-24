import pytest

from prototypes.factories import (
    AgentPrototypeFactory,
    EvaluationResultFactory,
    EvaluationRunFactory,
    PromptVersionFactory,
    TestCaseFactory,
)

pytestmark = pytest.mark.django_db


def test_analyst_cannot_write_prototypes(analyst_client):
    """design §10 does not list prototypes as analyst-writable — an analyst
    reaches them via ProposedAction instead (see the `api` worktree report)."""
    resp = analyst_client.post(
        "/api/prototypes/",
        {"opportunity": AgentPrototypeFactory().opportunity_id, "name": "x", "context_recipe": "y"},
    )
    assert resp.status_code == 403


def test_reviewer_can_write_prototypes(reviewer_client):
    prototype = AgentPrototypeFactory()
    resp = reviewer_client.post(
        "/api/prototypes/",
        {"opportunity": prototype.opportunity_id, "name": "New prototype", "context_recipe": "recipe"},
    )
    assert resp.status_code == 201


def test_prompt_version_immutability_enforced_via_full_clean(reviewer_client):
    prompt_version = PromptVersionFactory()
    EvaluationRunFactory(prototype=prompt_version.prototype, prompt_version=prompt_version)
    assert prompt_version.is_locked

    resp = reviewer_client.patch(
        f"/api/prompt-versions/{prompt_version.id}/",
        {"system_prompt": "changed"},
        format="json",
    )
    assert resp.status_code == 400


def test_prompt_version_editable_before_referenced_by_a_run(reviewer_client):
    prompt_version = PromptVersionFactory()
    assert not prompt_version.is_locked

    resp = reviewer_client.patch(
        f"/api/prompt-versions/{prompt_version.id}/",
        {"system_prompt": "changed"},
        format="json",
    )
    assert resp.status_code == 200


def test_frozen_test_case_rejects_direct_edit(reviewer_client):
    test_case = TestCaseFactory()
    test_case.freeze()

    resp = reviewer_client.patch(
        f"/api/test-cases/{test_case.id}/",
        {"name": "renamed"},
        format="json",
    )
    assert resp.status_code == 400


def test_unfrozen_test_case_can_be_edited(reviewer_client):
    test_case = TestCaseFactory()
    resp = reviewer_client.patch(
        f"/api/test-cases/{test_case.id}/",
        {"name": "renamed"},
        format="json",
    )
    assert resp.status_code == 200
    assert resp.data["name"] == "renamed"


def test_evaluation_run_and_result_are_read_only(analyst_client, reviewer_client):
    run = EvaluationRunFactory()
    resp = reviewer_client.post(
        "/api/evaluation-runs/",
        {"prototype": run.prototype_id, "prompt_version": run.prompt_version_id, "provider": "anthropic"},
    )
    assert resp.status_code == 405

    result = EvaluationResultFactory()
    resp = reviewer_client.patch(
        f"/api/evaluation-results/{result.id}/",
        {"human_verdict": "pass"},
        format="json",
    )
    assert resp.status_code == 405

    resp = analyst_client.get(f"/api/evaluation-results/{result.id}/")
    assert resp.status_code == 200
    assert resp.data["final_verdict"] is None
