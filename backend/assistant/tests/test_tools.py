import pytest

from assistant.tools import TOOL_REGISTRY, run_tool
from discovery.factories import WorkflowFactory
from opportunities.factories import AutomationOpportunityFactory, OpportunityScoreFactory
from opportunities.models import RecommendationId
from patterns.factories import ReusablePatternFactory
from prototypes.factories import EvaluationRunFactory

pytestmark = pytest.mark.django_db


def test_registry_has_the_five_read_only_tools():
    assert set(TOOL_REGISTRY) == {
        "search_workflows",
        "get_opportunity",
        "list_evaluations",
        "find_patterns",
        "compare_opportunities",
    }


def test_search_workflows_matches_by_name_and_returns_blocks_with_ref_ids():
    match = WorkflowFactory(name="Claims FNOL intake")
    WorkflowFactory(name="Unrelated finance thing")

    result = run_tool("search_workflows", {"query": "Claims"})

    ref_ids = [b.ref_id for b in result.blocks]
    assert f"wf:{match.id}" in ref_ids
    assert result.ref_map[f"wf:{match.id}"].object_id == match.id


def test_get_opportunity_returns_context_bundle_style_blocks():
    opportunity = AutomationOpportunityFactory()
    OpportunityScoreFactory(opportunity=opportunity, primary_recommendation=RecommendationId.BUILD_PROTOTYPE)

    result = run_tool("get_opportunity", {"opportunity_id": opportunity.id})

    ref_ids = [b.ref_id for b in result.blocks]
    assert f"opp:{opportunity.id}" in ref_ids


def test_list_evaluations_filters_by_prototype():
    run = EvaluationRunFactory()
    other_run = EvaluationRunFactory()

    result = run_tool("list_evaluations", {"prototype_id": run.prototype_id})

    ref_ids = [b.ref_id for b in result.blocks]
    assert f"eval:{run.id}" in ref_ids
    assert f"eval:{other_run.id}" not in ref_ids


def test_find_patterns_matches_by_name_or_description():
    pattern = ReusablePatternFactory(name="Draft-but-don't-send", description="AI drafts, human approves")
    ReusablePatternFactory(name="Something else entirely")

    result = run_tool("find_patterns", {"query": "draft"})

    ref_ids = [b.ref_id for b in result.blocks]
    assert f"pattern:{pattern.id}" in ref_ids


def test_compare_opportunities_returns_a_block_per_opportunity():
    opp_a = AutomationOpportunityFactory()
    opp_b = AutomationOpportunityFactory()

    result = run_tool("compare_opportunities", {"opportunity_ids": [opp_a.id, opp_b.id]})

    ref_ids = [b.ref_id for b in result.blocks]
    assert f"opp:{opp_a.id}" in ref_ids
    assert f"opp:{opp_b.id}" in ref_ids


def test_run_tool_unknown_name_raises():
    with pytest.raises(KeyError):
        run_tool("delete_everything", {})
