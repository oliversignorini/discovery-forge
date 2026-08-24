import pytest

from assistant.context_builder import RefTarget
from assistant.factories import ChatMessageFactory
from assistant.models import ChatCitation
from assistant.services.citations import extract_ref_ids, persist_citations, resolve_citations
from discovery.factories import PainPointFactory, WorkflowFactory

pytestmark = pytest.mark.django_db


def test_extract_ref_ids_finds_all_bracketed_tokens_in_order():
    text = "The workflow [wf:12] has a pain point [pp:88] and again [wf:12]."
    assert extract_ref_ids(text) == ["wf:12", "pp:88", "wf:12"]


def test_extract_ref_ids_handles_compound_refs():
    text = "See [wf:12:step:3] for detail."
    assert extract_ref_ids(text) == ["wf:12:step:3"]


def test_resolve_citations_separates_known_from_hallucinated():
    ref_map = {"wf:12": RefTarget("discovery.workflow", 12)}
    text = "Grounded in [wf:12] but also cites [wf:999] which was never shown."

    result = resolve_citations(text, ref_map)

    assert [c.ref_id for c in result.valid] == ["wf:12"]
    assert result.hallucinated_ref_ids == ["wf:999"]


def test_resolve_citations_dedupes_repeated_ref_ids():
    ref_map = {"wf:12": RefTarget("discovery.workflow", 12)}
    text = "[wf:12] ... and again [wf:12]"

    result = resolve_citations(text, ref_map)

    assert len(result.valid) == 1


def test_persist_citations_creates_chatcitation_rows_only_for_valid_refs():
    workflow = WorkflowFactory()
    pain_point = PainPointFactory(workflow=workflow)
    message = ChatMessageFactory()
    ref_map = {
        f"wf:{workflow.id}": RefTarget("discovery.workflow", workflow.id),
        f"pp:{pain_point.id}": RefTarget("discovery.painpoint", pain_point.id),
    }
    text = f"See [wf:{workflow.id}] and the hallucinated [pp:99999999]."

    result = persist_citations(message, text, ref_map)

    citations = ChatCitation.objects.filter(message=message)
    assert citations.count() == 1
    assert citations.first().ref_id == f"wf:{workflow.id}"
    assert citations.first().target_object_id == workflow.id
    assert result.hallucinated_ref_ids == ["pp:99999999"]
