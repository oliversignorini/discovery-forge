"""POST /api/prototypes/{id}/evaluate/ — design §10. Enqueues an EvaluationRun
and returns immediately; does not block on execution (test settings use
DummyBackend, so nothing actually runs)."""

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework.test import APIClient

from prototypes.factories import AgentPrototypeFactory, PromptVersionFactory, TestCaseFactory
from prototypes.models import EvaluationRun

pytestmark = pytest.mark.django_db

User = get_user_model()


def _authed_client():
    user = User.objects.create_user(username="analyst")
    client = APIClient()
    client.force_authenticate(user=user)
    return client


def test_evaluate_enqueues_run_and_returns_202():
    prototype = AgentPrototypeFactory()
    prompt_version = PromptVersionFactory(prototype=prototype)
    test_case = TestCaseFactory(prototype=prototype)
    client = _authed_client()

    response = client.post(
        reverse("prototype-evaluate", kwargs={"pk": prototype.pk}),
        data={"prompt_version_id": prompt_version.pk, "test_case_ids": [test_case.pk]},
        format="json",
    )

    assert response.status_code == 202
    run = EvaluationRun.objects.get(pk=response.data["run_id"])
    assert run.prototype_id == prototype.pk
    assert run.test_case_ids == [test_case.pk]


def test_evaluate_requires_authentication():
    prototype = AgentPrototypeFactory()
    prompt_version = PromptVersionFactory(prototype=prototype)
    test_case = TestCaseFactory(prototype=prototype)
    client = APIClient()

    response = client.post(
        reverse("prototype-evaluate", kwargs={"pk": prototype.pk}),
        data={"prompt_version_id": prompt_version.pk, "test_case_ids": [test_case.pk]},
        format="json",
    )

    assert response.status_code == 401


def test_evaluate_rejects_test_case_from_another_prototype():
    prototype = AgentPrototypeFactory()
    prompt_version = PromptVersionFactory(prototype=prototype)
    foreign_case = TestCaseFactory()  # belongs to a different prototype
    client = _authed_client()

    response = client.post(
        reverse("prototype-evaluate", kwargs={"pk": prototype.pk}),
        data={"prompt_version_id": prompt_version.pk, "test_case_ids": [foreign_case.pk]},
        format="json",
    )

    assert response.status_code == 400


def test_evaluate_404s_for_unknown_prototype():
    client = _authed_client()

    response = client.post(
        reverse("prototype-evaluate", kwargs={"pk": 999999}),
        data={"prompt_version_id": 1, "test_case_ids": []},
        format="json",
    )

    assert response.status_code == 404
