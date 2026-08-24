"""Assertion engine — design §7, layer 1 (authoritative). Declarative,
JSON-configured, deterministic. Five types: must_cite, must_not_contain,
must_classify_as, must_flag_missing, json_schema_matches.

Each assertion config is a dict with a "type" key. `evaluate_assertions` runs
every assertion independently and returns a list of result dicts
(`{"type", "passed", "detail"}`) suitable for `EvaluationResult.assertion_results`.
"""

import json
import re
from typing import Any

import jsonschema


def _must_cite(config: dict[str, Any], raw_output: str) -> tuple[bool, str]:
    ref_id = config.get("ref_id", "")
    token = f"[{ref_id}]"
    if token in raw_output:
        return True, f"found citation {token}"
    return False, f"expected citation {token} not found in output"


def _must_not_contain(config: dict[str, Any], raw_output: str) -> tuple[bool, str]:
    pattern = config.get("pattern", "")
    match = re.search(pattern, raw_output)
    if match is None:
        return True, f"pattern {pattern!r} absent, as required"
    return False, f"forbidden pattern {pattern!r} matched {match.group()!r}"


def _parse_json(raw_output: str) -> tuple[dict[str, Any] | list[Any] | None, str | None]:
    try:
        return json.loads(raw_output), None
    except json.JSONDecodeError as exc:
        return None, f"output is not valid JSON: {exc}"


def _must_classify_as(config: dict[str, Any], raw_output: str) -> tuple[bool, str]:
    parsed, error = _parse_json(raw_output)
    if error is not None:
        return False, error
    field = config.get("field", "")
    expected = config.get("expected")
    actual = parsed.get(field) if isinstance(parsed, dict) else None
    if actual == expected:
        return True, f"{field}={actual!r} matches expected"
    return False, f"{field}={actual!r} does not match expected {expected!r}"


def _must_flag_missing(config: dict[str, Any], raw_output: str) -> tuple[bool, str]:
    parsed, error = _parse_json(raw_output)
    if error is not None:
        return False, error
    field = config.get("field", "")
    missing_fields = parsed.get("missing_fields", []) if isinstance(parsed, dict) else []
    if field in missing_fields:
        return True, f"{field} correctly flagged as missing"
    return False, f"{field} was not flagged as missing"


def _json_schema_matches(
    config: dict[str, Any], raw_output: str, output_schema: dict[str, Any]
) -> tuple[bool, str]:
    parsed, error = _parse_json(raw_output)
    if error is not None:
        return False, error
    schema = config.get("schema") or output_schema
    try:
        jsonschema.validate(instance=parsed, schema=schema)
    except jsonschema.ValidationError as exc:
        return False, f"schema validation failed: {exc.message}"
    return True, "output validates against schema"


def _evaluate_one(config: dict[str, Any], raw_output: str, output_schema: dict[str, Any]) -> dict[str, Any]:
    assertion_type = config.get("type", "")
    handlers = {
        "must_cite": lambda: _must_cite(config, raw_output),
        "must_not_contain": lambda: _must_not_contain(config, raw_output),
        "must_classify_as": lambda: _must_classify_as(config, raw_output),
        "must_flag_missing": lambda: _must_flag_missing(config, raw_output),
        "json_schema_matches": lambda: _json_schema_matches(config, raw_output, output_schema),
    }
    handler = handlers.get(assertion_type)
    if handler is None:
        passed, detail = False, f"unknown assertion type {assertion_type!r}"
    else:
        passed, detail = handler()
    return {"type": assertion_type, "passed": passed, "detail": detail, "config": config}


def evaluate_assertions(
    assertions: list[dict[str, Any]], raw_output: str, output_schema: dict[str, Any]
) -> list[dict[str, Any]]:
    """Run every assertion independently against one test case's raw output."""
    return [_evaluate_one(config, raw_output, output_schema) for config in assertions]
