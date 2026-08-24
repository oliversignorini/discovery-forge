import pytest

from prototypes.factories import TestCaseFactory

pytestmark = pytest.mark.django_db


def test_new_test_case_is_unfrozen():
    test_case = TestCaseFactory()
    assert not test_case.is_frozen
    assert test_case.frozen_at is None


def test_freeze_sets_frozen_at_once():
    test_case = TestCaseFactory()
    test_case.freeze()
    frozen_at = test_case.frozen_at
    assert frozen_at is not None

    test_case.freeze()  # idempotent
    test_case.refresh_from_db()
    assert test_case.frozen_at == frozen_at


def test_clone_for_edit_requires_frozen_case():
    test_case = TestCaseFactory()
    with pytest.raises(ValueError):
        test_case.clone_for_edit(name="new name")


def test_clone_for_edit_creates_unfrozen_successor():
    original = TestCaseFactory(name="v1", expected_behaviour="old behaviour")
    original.freeze()

    clone = original.clone_for_edit(expected_behaviour="new behaviour")

    assert clone.pk != original.pk
    assert not clone.is_frozen
    assert clone.supersedes_id == original.pk
    assert clone.expected_behaviour == "new behaviour"
    assert clone.name == original.name

    original.refresh_from_db()
    assert original.superseded_by.count() == 1
    assert original.superseded_by.first() == clone
    # The original is never altered by the clone.
    assert original.expected_behaviour == "old behaviour"
    assert original.is_frozen
