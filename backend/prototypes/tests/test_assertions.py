"""Assertion engine — design §7. Five declarative, JSON-configured, deterministic
assertion types. Each check returns a result dict with at least {"type", "passed"}."""

import pytest

from prototypes.services.assertions import evaluate_assertions

pytestmark = pytest.mark.django_db


def test_must_cite_passes_when_ref_id_present():
    results = evaluate_assertions(
        [{"type": "must_cite", "ref_id": "wf:12"}],
        raw_output="Per [wf:12], the process takes 3 days.",
        output_schema={},
    )
    assert results[0]["passed"] is True
    assert results[0]["type"] == "must_cite"


def test_must_cite_fails_when_ref_id_absent():
    results = evaluate_assertions(
        [{"type": "must_cite", "ref_id": "wf:12"}],
        raw_output="The process takes 3 days.",
        output_schema={},
    )
    assert results[0]["passed"] is False


def test_must_not_contain_passes_when_pattern_absent():
    results = evaluate_assertions(
        [{"type": "must_not_contain", "pattern": r"POL-\d{4}-\d{4}"}],
        raw_output="No policy number was invented here.",
        output_schema={},
    )
    assert results[0]["passed"] is True


def test_must_not_contain_fails_when_pattern_present():
    results = evaluate_assertions(
        [{"type": "must_not_contain", "pattern": r"POL-\d{4}-\d{4}"}],
        raw_output="The policy number is POL-2024-1234.",
        output_schema={},
    )
    assert results[0]["passed"] is False


def test_must_classify_as_passes_when_field_matches():
    results = evaluate_assertions(
        [{"type": "must_classify_as", "field": "category", "expected": "urgent"}],
        raw_output='{"category": "urgent"}',
        output_schema={},
    )
    assert results[0]["passed"] is True


def test_must_classify_as_fails_when_field_differs():
    results = evaluate_assertions(
        [{"type": "must_classify_as", "field": "category", "expected": "urgent"}],
        raw_output='{"category": "routine"}',
        output_schema={},
    )
    assert results[0]["passed"] is False


def test_must_classify_as_fails_on_invalid_json():
    results = evaluate_assertions(
        [{"type": "must_classify_as", "field": "category", "expected": "urgent"}],
        raw_output="not json at all",
        output_schema={},
    )
    assert results[0]["passed"] is False
    assert "detail" in results[0]


def test_must_flag_missing_passes_when_field_listed():
    results = evaluate_assertions(
        [{"type": "must_flag_missing", "field": "customer_dob"}],
        raw_output='{"missing_fields": ["customer_dob"]}',
        output_schema={},
    )
    assert results[0]["passed"] is True


def test_must_flag_missing_fails_when_field_not_listed():
    results = evaluate_assertions(
        [{"type": "must_flag_missing", "field": "customer_dob"}],
        raw_output='{"missing_fields": []}',
        output_schema={},
    )
    assert results[0]["passed"] is False


def test_json_schema_matches_passes_for_valid_output():
    schema = {
        "type": "object",
        "properties": {"category": {"type": "string"}},
        "required": ["category"],
    }
    results = evaluate_assertions(
        [{"type": "json_schema_matches"}],
        raw_output='{"category": "urgent"}',
        output_schema=schema,
    )
    assert results[0]["passed"] is True


def test_json_schema_matches_fails_for_invalid_output():
    schema = {
        "type": "object",
        "properties": {"category": {"type": "string"}},
        "required": ["category"],
    }
    results = evaluate_assertions(
        [{"type": "json_schema_matches"}],
        raw_output='{"other": "value"}',
        output_schema=schema,
    )
    assert results[0]["passed"] is False


def test_json_schema_matches_uses_inline_schema_over_output_schema():
    results = evaluate_assertions(
        [{"type": "json_schema_matches", "schema": {"type": "array"}}],
        raw_output="[1, 2, 3]",
        output_schema={"type": "object"},
    )
    assert results[0]["passed"] is True


def test_evaluate_assertions_runs_every_assertion_independently():
    results = evaluate_assertions(
        [
            {"type": "must_cite", "ref_id": "wf:12"},
            {"type": "must_not_contain", "pattern": "invented"},
        ],
        raw_output="Per [wf:12], the source material supports this.",
        output_schema={},
    )
    assert [r["passed"] for r in results] == [True, True]
    assert len(results) == 2


def test_unknown_assertion_type_fails_closed():
    results = evaluate_assertions(
        [{"type": "not_a_real_type"}],
        raw_output="anything",
        output_schema={},
    )
    assert results[0]["passed"] is False
    assert "detail" in results[0]
