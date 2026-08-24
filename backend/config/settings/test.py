from .base import *  # noqa: F401,F403

DEBUG = False
SECRET_KEY = "test-secret-key"

PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]

# Enqueue is asserted; nothing executes — design §7.
TASKS = {
    "default": {
        "BACKEND": "django_tasks.backends.dummy.DummyBackend",
    }
}

LLM_CLIENT = "assistant.llm.fake.FakeLLMClient"
