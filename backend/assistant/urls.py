from django.urls import path
from rest_framework.routers import DefaultRouter

from .views import ChatMessageViewSet, ChatSessionViewSet, chat_session_messages

router = DefaultRouter()
router.register("chat/sessions", ChatSessionViewSet, basename="chat-session")
router.register("chat/messages", ChatMessageViewSet, basename="chat-message")

urlpatterns = [
    path(
        "chat/sessions/<int:pk>/messages/",
        chat_session_messages,
        name="chat-session-messages",
    ),
    *router.urls,
]
