from django.urls import path

from .views import chat_session_messages

urlpatterns = [
    path(
        "chat/sessions/<int:pk>/messages/",
        chat_session_messages,
        name="chat-session-messages",
    ),
]
