import factory
from django.contrib.auth import get_user_model

from .models import (
    BusinessUnit,
    Control,
    ControlType,
    PainPoint,
    PainPointCategory,
    System,
    SystemType,
    Workflow,
    WorkflowStatus,
    WorkflowStep,
)

User = get_user_model()


class UserFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = User

    username = factory.Sequence(lambda n: f"user{n}")
    email = factory.LazyAttribute(lambda o: f"{o.username}@example.com")


class BusinessUnitFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = BusinessUnit

    name = factory.Sequence(lambda n: f"Business Unit {n}")
    description = factory.Faker("sentence")


class SystemFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = System

    name = factory.Sequence(lambda n: f"System {n}")
    description = factory.Faker("sentence")
    system_type = SystemType.CORE


class WorkflowFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Workflow

    name = factory.Sequence(lambda n: f"Workflow {n}")
    business_unit = factory.SubFactory(BusinessUnitFactory)
    description = factory.Faker("paragraph")
    current_state_summary = factory.Faker("paragraph")
    desired_outcome = factory.Faker("sentence")
    volume_per_month = 100
    frequency = "daily"
    criticality = "medium"
    status = WorkflowStatus.DISCOVERY


class WorkflowStepFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = WorkflowStep

    workflow = factory.SubFactory(WorkflowFactory)
    sequence = factory.Sequence(lambda n: n + 1)
    actor = "Claims consultant"
    action = factory.Faker("sentence")
    manual_effort_minutes = 10


class PainPointFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = PainPoint

    workflow = factory.SubFactory(WorkflowFactory)
    category = PainPointCategory.REWORK
    description = factory.Faker("sentence")
    evidence = factory.Faker("paragraph")


class ControlFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Control

    step = factory.SubFactory(WorkflowStepFactory)
    control_type = ControlType.APPROVAL
    description = factory.Faker("sentence")
    is_automated = False
    owner = "Team lead"
