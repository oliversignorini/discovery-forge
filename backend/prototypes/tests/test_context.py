"""Context provider seam. design §7 says the runner "builds context from the
prototype's context_recipe" — that's assistant-core's ContextBuilder
(`build_context(context_type, object_id, budget_tokens) -> ContextBundle`), but
`prototypes` may not import `assistant`. So the runner depends on a small local
Protocol, resolved via a dotted-path setting (`PROTOTYPE_CONTEXT_PROVIDER`,
mirroring `LLM_CLIENT`) exactly like the LLM client already is. Default is a
minimal stub; assistant-core wires the real ContextBuilder in via settings once
it exists."""

import pytest
from django.test import override_settings

from opportunities.factories import AutomationOpportunityFactory
from prototypes.factories import AgentPrototypeFactory, TestCaseFactory
from prototypes.services.context import ContextResult, StubContextProvider, get_context_provider

pytestmark = pytest.mark.django_db


def test_stub_context_provider_renders_opportunity_anchor():
    opportunity = AutomationOpportunityFactory(title="Faster FNOL triage")
    prototype = AgentPrototypeFactory(opportunity=opportunity)
    test_case = TestCaseFactory(prototype=prototype)

    result = StubContextProvider().build(prototype, test_case)

    assert isinstance(result, ContextResult)
    assert "Faster FNOL triage" in result.system_prompt_suffix
    assert result.truncated is False


def test_get_context_provider_defaults_to_stub():
    provider = get_context_provider()
    assert isinstance(provider, StubContextProvider)


class _CustomProvider:
    def build(self, prototype, test_case):
        return ContextResult(system_prompt_suffix="custom", ref_map={}, truncated=True)


def test_get_context_provider_honours_settings_override():
    with override_settings(
        PROTOTYPE_CONTEXT_PROVIDER="prototypes.tests.test_context._CustomProvider"
    ):
        provider = get_context_provider()
        assert isinstance(provider, _CustomProvider)
