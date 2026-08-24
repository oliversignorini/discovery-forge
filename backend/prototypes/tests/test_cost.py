"""Cost cap — design §7/§8. "If the daily spend cap trips mid-run, remaining
cases are marked skipped_cost_cap."

`assistant.llm.base.check_daily_spend_cap()` already does this against
`assistant.models.LLMCall`, but `prototypes` may not import `assistant`. Since
each `EvaluationResult` already records its own `cost_estimate`, the runner
enforces the same `settings.LLM_DAILY_COST_CAP` against its own recorded spend
instead of a shared ledger — see report for why a fully shared cap needs a
cross-app seam this worktree doesn't own."""

import pytest
from django.test import override_settings

from prototypes.factories import EvaluationResultFactory
from prototypes.services.cost import CostCapExceeded, check_prototype_cost_cap

pytestmark = pytest.mark.django_db


def test_check_prototype_cost_cap_allows_when_under_cap():
    EvaluationResultFactory(cost_estimate=1)
    with override_settings(LLM_DAILY_COST_CAP=5.0):
        check_prototype_cost_cap()  # should not raise


def test_check_prototype_cost_cap_blocks_once_exceeded():
    EvaluationResultFactory(cost_estimate=10)
    with override_settings(LLM_DAILY_COST_CAP=5.0):
        with pytest.raises(CostCapExceeded):
            check_prototype_cost_cap()


def test_check_prototype_cost_cap_sums_across_results():
    EvaluationResultFactory(cost_estimate=3)
    EvaluationResultFactory(cost_estimate=3)
    with override_settings(LLM_DAILY_COST_CAP=5.0):
        with pytest.raises(CostCapExceeded):
            check_prototype_cost_cap()
