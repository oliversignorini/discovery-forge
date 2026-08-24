import factory
from django.contrib.contenttypes.models import ContentType

from discovery.factories import UserFactory

from .models import ChatContextType, ChatMessage, ChatRole, ChatSession, ProposedAction, ProposedActionType


class ChatSessionFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = ChatSession

    user = factory.SubFactory(UserFactory)
    context_type = ChatContextType.GLOBAL
    title = factory.Sequence(lambda n: f"Session {n}")


class ChatMessageFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = ChatMessage

    session = factory.SubFactory(ChatSessionFactory)
    role = ChatRole.USER
    content = factory.Faker("sentence")


class ProposedActionFactory(factory.django.DjangoModelFactory):
    """Builds a CREATE proposal by default. For an UPDATE, pass `target=<instance>`
    (via Params below) and this sets target_content_type/target_object_id/target_version
    to match — the concurrency check needs target_version to agree with the row's
    current updated_at unless a test deliberately wants to provoke a 409."""

    class Meta:
        model = ProposedAction

    payload = factory.LazyFunction(dict)
    rationale = factory.Faker("sentence")
    source_message = factory.SubFactory(ChatMessageFactory)

    class Params:
        target = None
        model_hint = None  # the model class this CREATE proposal is for

    @factory.lazy_attribute
    def action_type(self):
        return ProposedActionType.UPDATE if self.target is not None else ProposedActionType.CREATE

    @factory.lazy_attribute
    def target_content_type(self):
        model_cls = self.target.__class__ if self.target is not None else self.model_hint
        return ContentType.objects.get_for_model(model_cls) if model_cls is not None else None

    @factory.lazy_attribute
    def target_object_id(self):
        return self.target.pk if self.target is not None else None

    @factory.lazy_attribute
    def target_version(self):
        return self.target.updated_at if self.target is not None else None
