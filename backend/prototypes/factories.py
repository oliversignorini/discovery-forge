import factory

from opportunities.factories import AutomationOpportunityFactory

from .models import (
    AgentPrototype,
    EvaluationResult,
    EvaluationRun,
    PromptVersion,
    PrototypeStatus,
    TestCase,
)


class AgentPrototypeFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = AgentPrototype

    opportunity = factory.SubFactory(AutomationOpportunityFactory)
    name = factory.Sequence(lambda n: f"Prototype {n}")
    goal = factory.Faker("sentence")
    context_recipe = "opportunity_default"
    tool_allowlist = factory.LazyFunction(list)
    output_schema = factory.LazyFunction(dict)
    status = PrototypeStatus.DRAFT


class PromptVersionFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = PromptVersion

    prototype = factory.SubFactory(AgentPrototypeFactory)
    version = factory.Sequence(lambda n: n + 1)
    system_prompt = "You are a careful discovery analyst assistant."
    notes = ""


class TestCaseFactory(factory.django.DjangoModelFactory):
    __test__ = False  # not a pytest test class — this factory just builds TestCase rows

    class Meta:
        model = TestCase

    prototype = factory.SubFactory(AgentPrototypeFactory)
    name = factory.Sequence(lambda n: f"Test case {n}")
    input = factory.LazyFunction(dict)
    expected_behaviour = factory.Faker("sentence")
    assertions = factory.LazyFunction(list)


class EvaluationRunFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = EvaluationRun

    prototype = factory.SubFactory(AgentPrototypeFactory)
    prompt_version = factory.SubFactory(PromptVersionFactory)
    provider = "anthropic"
    model_id = "claude-sonnet"
    temperature = 0.0
    test_case_ids = factory.LazyFunction(list)


class EvaluationResultFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = EvaluationResult

    run = factory.SubFactory(EvaluationRunFactory)
    test_case = factory.SubFactory(TestCaseFactory)
    raw_output = factory.Faker("paragraph")
    assertion_results = factory.LazyFunction(list)
