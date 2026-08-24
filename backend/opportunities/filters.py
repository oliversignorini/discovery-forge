import django_filters as filters

from .models import AutomationOpportunity, OpportunityStatus, RecommendationId


class AutomationOpportunityFilter(filters.FilterSet):
    """value/risk/data_readiness filter against the *latest* OpportunityScore —
    there's no such field on AutomationOpportunity itself (scores are append-only
    and live only on OpportunityScore, design §4.2). The viewset annotates
    `latest_value`/`latest_risk`/`latest_data_readiness` onto the queryset via a
    correlated subquery; these filters target those annotations."""

    # Not one of design §10's named filters (business unit, status, value, risk,
    # data readiness) but needed to scope an opportunity register to one workflow
    # — the workflow detail page (frontend-authoring) has nowhere else to get this,
    # and an unrecognised query param is silently ignored rather than erroring, so
    # without it the "Opportunities" list there quietly showed every opportunity.
    workflow = filters.NumberFilter(field_name="workflow_id")
    business_unit = filters.NumberFilter(field_name="workflow__business_unit_id")
    status = filters.ChoiceFilter(choices=OpportunityStatus.choices)
    value = filters.NumberFilter(field_name="latest_value")
    risk = filters.NumberFilter(field_name="latest_risk")
    data_readiness = filters.NumberFilter(field_name="latest_data_readiness")
    # Targets the same latest-score annotation as value/risk/data_readiness above
    # — recommendation lives only on OpportunityScore, never on the opportunity
    # itself (design §4.2), so filtering it requires the same subquery approach.
    recommendation = filters.ChoiceFilter(
        field_name="latest_recommendation", choices=RecommendationId.choices
    )

    class Meta:
        model = AutomationOpportunity
        fields = ["workflow", "business_unit", "status", "value", "risk", "data_readiness", "recommendation"]
