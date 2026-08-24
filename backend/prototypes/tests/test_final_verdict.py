import pytest

from prototypes.factories import EvaluationResultFactory
from prototypes.models import HumanVerdict

pytestmark = pytest.mark.django_db


def test_final_verdict_none_when_nothing_recorded():
    result = EvaluationResultFactory()
    assert result.final_verdict is None


def test_final_verdict_uses_judge_when_only_judge_present():
    result = EvaluationResultFactory(judge_score=0.8)
    assert result.final_verdict == HumanVerdict.PASS_

    result = EvaluationResultFactory(judge_score=0.2)
    assert result.final_verdict == HumanVerdict.FAIL


def test_final_verdict_assertions_override_judge():
    result = EvaluationResultFactory(
        judge_score=0.9,
        assertion_results=[{"type": "must_cite", "passed": False}],
    )
    assert result.final_verdict == HumanVerdict.FAIL  # assertions are authoritative


def test_final_verdict_human_overrides_everything():
    result = EvaluationResultFactory(
        judge_score=0.9,
        assertion_results=[{"type": "must_cite", "passed": True}],
        human_verdict=HumanVerdict.FAIL,
    )
    assert result.final_verdict == HumanVerdict.FAIL
