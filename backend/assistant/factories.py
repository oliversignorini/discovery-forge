import factory

from discovery.factories import UserFactory

from .models import ChatContextType, ChatMessage, ChatRole, ChatSession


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
