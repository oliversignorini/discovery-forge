from .base import *  # noqa: F401,F403

DEBUG = True

# Inline execution, no worker process to babysit — design §7.
TASKS = {
    "default": {
        "BACKEND": "django_tasks.backends.immediate.ImmediateBackend",
    }
}
