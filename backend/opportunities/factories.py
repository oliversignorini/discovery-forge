import factory
from django.utils import timezone

from discovery.factories import WorkflowFactory

from .models import AiRole, AutomationOpportunity, OpportunityScore, RecommendationId


class AutomationOpportunityFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = AutomationOpportunity

    workflow = factory.SubFactory(WorkflowFactory)
    title = factory.Sequence(lambda n: f"Opportunity {n}")
    proposed_solution = factory.Faker("paragraph")
    ai_role = AiRole.SUMMARISE
    human_in_loop_required = True


class OpportunityScoreFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = OpportunityScore

    opportunity = factory.SubFactory(AutomationOpportunityFactory)
    value = 3
    feasibility = 3
    risk = 2
    data_readiness = 3
    matched_rule_ids = factory.LazyFunction(lambda: ["R1_build"])
    primary_recommendation = RecommendationId.BUILD_PROTOTYPE
    rationale = factory.LazyFunction(dict)
    algorithm_version = "v1"
    computed_at = factory.LazyFunction(timezone.now)
