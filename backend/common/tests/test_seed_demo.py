import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command

from discovery.models import BusinessUnit, Workflow
from patterns.models import PatternExample, ReusablePattern

pytestmark = pytest.mark.django_db

User = get_user_model()


def test_seed_demo_runs_clean_on_empty_database():
    call_command("seed_demo")

    assert BusinessUnit.objects.count() == 3
    assert Workflow.objects.count() == 6
    assert ReusablePattern.objects.filter(is_seeded=True).count() == 6

    complaint = Workflow.objects.get(name="Water Quality Complaint Intake")
    assert complaint.steps.count() >= 6
    assert complaint.pain_points.count() >= 3
    assert complaint.opportunities.count() >= 2
    assert complaint.opportunities.filter(prototypes__isnull=False).exists()


def test_seed_demo_seeds_the_six_canonical_patterns_with_real_examples():
    call_command("seed_demo")

    seeded_names = set(ReusablePattern.objects.filter(is_seeded=True).values_list("name", flat=True))
    assert seeded_names == {
        "Draft-but-don't-send",
        "Classify-with-confirmation",
        "Retrieve-before-reasoning",
        "Suggest-don't-write",
        "Evidence-first summary",
        "Exception surfacing",
    }
    # Only patterns with a genuine seeded instance get an example — not every
    # pattern is force-linked (see seed_demo._seed_pattern_examples).
    assert PatternExample.objects.count() == 4
    linked_names = set(PatternExample.objects.values_list("pattern__name", flat=True))
    assert linked_names == {
        "Draft-but-don't-send",
        "Classify-with-confirmation",
        "Retrieve-before-reasoning",
        "Exception surfacing",
    }


def test_seed_demo_is_idempotent_on_repeated_runs():
    """TASK.md §7: a re-seed must produce a clean workspace, not accumulate
    duplicate workflows every run."""
    call_command("seed_demo")
    call_command("seed_demo")
    call_command("seed_demo")

    assert Workflow.objects.count() == 6
    assert BusinessUnit.objects.count() == 3
    assert ReusablePattern.objects.filter(is_seeded=True).count() == 6
    assert PatternExample.objects.count() == 4


def test_seed_demo_users_can_actually_log_in_after_repeated_runs():
    """Regression test: `get_or_create()` leaves a freshly created user with
    `password=""`, and Django's `has_usable_password()` treats that as usable
    (it only special-cases `None`/an unusable-password marker) — so a naive
    `if not user.has_usable_password(): set_password(...)` guard silently
    never sets a real password. Three worktrees independently hit this as a
    blank-password login failure; see seed_demo._seed_user for the fix."""
    call_command("seed_demo")
    call_command("seed_demo")

    for username in ("demo.analyst", "demo.reviewer"):
        user = User.objects.get(username=username)
        assert user.check_password("demo") is True
