import pytest

from patterns.factories import ReusablePatternFactory

pytestmark = pytest.mark.django_db


def test_analyst_cannot_write_patterns(analyst_client):
    resp = analyst_client.post(
        "/api/patterns/",
        {"name": "Draft-but-don't-send", "polarity": "pattern"},
    )
    assert resp.status_code == 403


def test_reviewer_can_write_patterns(reviewer_client):
    resp = reviewer_client.post(
        "/api/patterns/",
        {"name": "Draft-but-don't-send", "polarity": "pattern"},
    )
    assert resp.status_code == 201
    assert resp.data["is_seeded"] is False


def test_is_seeded_is_not_client_settable(reviewer_client):
    resp = reviewer_client.post(
        "/api/patterns/",
        {"name": "x", "polarity": "pattern", "is_seeded": True},
    )
    assert resp.status_code == 201
    assert resp.data["is_seeded"] is False


def test_filter_by_polarity(reviewer_client):
    pattern = ReusablePatternFactory(polarity="anti_pattern")
    ReusablePatternFactory(polarity="pattern")
    resp = reviewer_client.get("/api/patterns/?polarity=anti_pattern")
    ids = [row["id"] for row in resp.data["results"]]
    assert ids == [pattern.id]
