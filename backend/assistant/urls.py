from django.urls import path
from rest_framework.routers import DefaultRouter

from .views import (
    ChatMessageViewSet,
    ChatSessionViewSet,
    ProposedActionViewSet,
    chat_session_messages,
)

router = DefaultRouter()
router.register("chat/sessions", ChatSessionViewSet, basename="chat-session")
router.register("chat/messages", ChatMessageViewSet, basename="chat-message")
router.register("proposals", ProposedActionViewSet, basename="proposed-action")

urlpatterns = [
    path(
        "chat/sessions/<int:pk>/messages/",
        chat_session_messages,
        name="chat-session-messages",
    ),
    *router.urls,
]
