import pytest
from django.core.management import call_command

from discovery.models import BusinessUnit, Workflow
from patterns.models import ReusablePattern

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
