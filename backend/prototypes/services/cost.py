"""Cost cap enforcement for prototype evaluation runs — design §7/§8.

`assistant.llm.base.check_daily_spend_cap()` already enforces `LLM_DAILY_COST_CAP`
against `assistant.models.LLMCall`, but `prototypes` may not import `assistant`
(architecture test). Each `EvaluationResult` already records its own
`cost_estimate`, so the runner enforces the same setting against its own
recorded spend. This is a local ledger, not the shared one — see report.
"""

from django.conf import settings
from django.db.models import Sum
from django.utils import timezone

from ..models import EvaluationResult


class CostCapExceeded(Exception):
    """Raised when today's summed EvaluationResult.cost_estimate exceeds
    settings.LLM_DAILY_COST_CAP."""


def check_prototype_cost_cap() -> None:
    cap = getattr(settings, "LLM_DAILY_COST_CAP", None)
    if cap is None:
        return
    today = timezone.now().date()
    spent = (
        EvaluationResult.objects.filter(created_at__date=today).aggregate(total=Sum("cost_estimate"))[
            "total"
        ]
        or 0
    )
    if float(spent) >= float(cap):
        raise CostCapExceeded(
            f"Daily LLM spend cap of {cap} reached for prototype evaluations (spent {spent})."
        )
