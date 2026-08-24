import pytest
from django.core.management import call_command

from discovery.models import BusinessUnit, Workflow
from patterns.models import PatternExample, ReusablePattern

pytestmark = pytest.mark.django_db


def test_seed_demo_runs_clean_on_empty_database():
    call_command("seed_demo")

    assert BusinessUnit.objects.count() == 3
    assert Workflow.objects.count() == 6
    assert ReusablePattern.objects.filter(is_seeded=True).count() == 6

    fnol = Workflow.objects.get(name="First Notice of Loss (FNOL)")
    assert fnol.steps.count() >= 6
    assert fnol.pain_points.count() >= 3
    assert fnol.opportunities.count() >= 2
    assert fnol.opportunities.filter(prototypes__isnull=False).exists()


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
