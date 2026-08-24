import pytest
from django.contrib.auth import get_user_model

from common.permissions import IsAdmin, IsAnalyst, IsReviewer, IsReviewerOrAdmin
from common.roles import ADMIN, ANALYST, REVIEWER, get_or_create_role_groups, has_role

pytestmark = pytest.mark.django_db

User = get_user_model()


class _Request:
    def __init__(self, user):
        self.user = user


def test_role_groups_are_created_by_migration():
    from django.contrib.auth.models import Group

    assert set(Group.objects.filter(name__in=[ANALYST, REVIEWER, ADMIN]).values_list("name", flat=True)) == {
        ANALYST,
        REVIEWER,
        ADMIN,
    }


def test_has_role_reflects_group_membership():
    groups = get_or_create_role_groups()
    user = User.objects.create_user(username="alice")
    assert not has_role(user, ANALYST)

    user.groups.add(groups[ANALYST])
    assert has_role(user, ANALYST)
    assert not has_role(user, REVIEWER)


def test_superuser_has_every_role():
    user = User.objects.create_superuser(username="root", email="root@example.com", password="x")
    assert has_role(user, ANALYST)
    assert has_role(user, REVIEWER)
    assert has_role(user, ADMIN)


def test_analyst_denied_reviewer_only_permission():
    groups = get_or_create_role_groups()
    analyst = User.objects.create_user(username="analyst")
    analyst.groups.add(groups[ANALYST])

    assert IsAnalyst().has_permission(_Request(analyst), None) is True
    assert IsReviewer().has_permission(_Request(analyst), None) is False
    assert IsAdmin().has_permission(_Request(analyst), None) is False
    assert IsReviewerOrAdmin().has_permission(_Request(analyst), None) is False


def test_reviewer_passes_reviewer_or_admin_permission():
    groups = get_or_create_role_groups()
    reviewer = User.objects.create_user(username="reviewer")
    reviewer.groups.add(groups[REVIEWER])

    assert IsReviewerOrAdmin().has_permission(_Request(reviewer), None) is True
