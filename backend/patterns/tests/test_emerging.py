import pytest

from discovery.factories import BusinessUnitFactory, WorkflowFactory
from opportunities.factories import AutomationOpportunityFactory
from opportunities.models import AiRole
from patterns.factories import PatternExampleFactory, ReusablePatternFactory
from patterns.services.emerging import find_shape_groups

pytestmark = pytest.mark.django_db


def _opportunity(business_unit, ai_role, human_in_loop_required=True):
    workflow = WorkflowFactory(business_unit=business_unit)
    return AutomationOpportunityFactory(
        workflow=workflow, ai_role=ai_role, human_in_loop_required=human_in_loop_required
    )


def test_shape_seen_in_two_business_units_is_emerging():
    bu_a = BusinessUnitFactory(name="Claims")
    bu_b = BusinessUnitFactory(name="Finance")
    _opportunity(bu_a, AiRole.RETRIEVE)
    _opportunity(bu_b, AiRole.RETRIEVE)

    groups = find_shape_groups()

    emerging = [g for g in groups if g.is_emerging]
    assert len(emerging) == 1
    assert emerging[0].ai_role == AiRole.RETRIEVE
    assert emerging[0].human_in_loop_required is True
    assert emerging[0].business_unit_count == 2
    assert sorted(emerging[0].business_units) == ["Claims", "Finance"]
    assert emerging[0].opportunity_count == 2


def test_shape_seen_in_only_one_business_unit_is_insufficient_evidence():
    bu_a = BusinessUnitFactory(name="Claims")
    _opportunity(bu_a, AiRole.DRAFT)

    groups = find_shape_groups()

    assert len(groups) == 1
    assert groups[0].is_emerging is False
    assert groups[0].business_unit_count == 1
    assert "one business unit" in groups[0].note.lower()


def test_shape_key_includes_human_in_loop_required():
    bu_a = BusinessUnitFactory(name="Claims")
    bu_b = BusinessUnitFactory(name="Finance")
    _opportunity(bu_a, AiRole.CLASSIFY, human_in_loop_required=True)
    _opportunity(bu_b, AiRole.CLASSIFY, human_in_loop_required=False)

    groups = find_shape_groups()

    assert len(groups) == 2
    assert all(g.business_unit_count == 1 for g in groups)
    assert all(not g.is_emerging for g in groups)


def test_min_business_units_threshold_is_configurable():
    bu_a = BusinessUnitFactory(name="Claims")
    bu_b = BusinessUnitFactory(name="Finance")
    bu_c = BusinessUnitFactory(name="Motor Underwriting")
    _opportunity(bu_a, AiRole.MONITOR)
    _opportunity(bu_b, AiRole.MONITOR)

    assert find_shape_groups(min_business_units=2)[0].is_emerging is True
    assert find_shape_groups(min_business_units=3)[0].is_emerging is False

    _opportunity(bu_c, AiRole.MONITOR)
    assert find_shape_groups(min_business_units=3)[0].is_emerging is True


def test_no_opportunities_returns_empty_list():
    assert find_shape_groups() == []


def test_matched_patterns_includes_library_pattern_linked_to_an_opportunity_in_the_group():
    bu_a = BusinessUnitFactory(name="Claims")
    bu_b = BusinessUnitFactory(name="Finance")
    opp_a = _opportunity(bu_a, AiRole.DRAFT)
    _opportunity(bu_b, AiRole.DRAFT)
    pattern = ReusablePatternFactory(name="Draft-but-don't-send")
    PatternExampleFactory(pattern=pattern, target=opp_a)

    groups = find_shape_groups()

    assert groups[0].matched_patterns == ["Draft-but-don't-send"]


def test_matched_patterns_includes_pattern_linked_to_the_workflow_of_an_opportunity_in_the_group():
    bu_a = BusinessUnitFactory(name="Claims")
    bu_b = BusinessUnitFactory(name="Finance")
    opp_a = _opportunity(bu_a, AiRole.RECOMMEND)
    _opportunity(bu_b, AiRole.RECOMMEND)
    pattern = ReusablePatternFactory(name="Exception surfacing")
    PatternExampleFactory(pattern=pattern, target=opp_a.workflow)

    groups = find_shape_groups()

    assert groups[0].matched_patterns == ["Exception surfacing"]


def test_matched_patterns_is_empty_when_no_pattern_example_links_to_the_group():
    bu_a = BusinessUnitFactory(name="Claims")
    bu_b = BusinessUnitFactory(name="Finance")
    _opportunity(bu_a, AiRole.MONITOR)
    _opportunity(bu_b, AiRole.MONITOR)

    groups = find_shape_groups()

    assert groups[0].matched_patterns == []


def test_emerging_groups_sort_before_insufficient_evidence():
    bu_a = BusinessUnitFactory(name="Claims")
    bu_b = BusinessUnitFactory(name="Finance")
    _opportunity(bu_a, AiRole.SUMMARISE)
    _opportunity(bu_a, AiRole.RECOMMEND)
    _opportunity(bu_b, AiRole.RECOMMEND)

    groups = find_shape_groups()

    assert groups[0].is_emerging is True
    assert groups[0].ai_role == AiRole.RECOMMEND
    assert groups[-1].is_emerging is False
