import pytest
from rest_framework.test import APIClient

from common.roles import ADMIN, ANALYST, REVIEWER, get_or_create_role_groups
from discovery.factories import UserFactory


@pytest.fixture
def role_groups(db):
    return get_or_create_role_groups()


def _client_as(role_groups, role):
    user = UserFactory()
    if role is not None:
        user.groups.add(role_groups[role])
    client = APIClient()
    client.force_authenticate(user=user)
    client.user = user
    return client


@pytest.fixture
def analyst_client(role_groups):
    return _client_as(role_groups, ANALYST)


@pytest.fixture
def reviewer_client(role_groups):
    return _client_as(role_groups, REVIEWER)


@pytest.fixture
def admin_client(role_groups):
    return _client_as(role_groups, ADMIN)


@pytest.fixture
def no_role_client(role_groups):
    return _client_as(role_groups, None)
