"""Base settings shared by every environment."""

import os
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent.parent
REPO_ROOT = BASE_DIR.parent

load_dotenv(REPO_ROOT / ".env")

SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "insecure-dev-key")
DEBUG = os.environ.get("DJANGO_DEBUG", "False") == "True"
ALLOWED_HOSTS = os.environ.get("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "rest_framework_simplejwt",
    "drf_spectacular",
    "django_filters",
    "django_tasks",
    "common",
    "discovery",
    "opportunities",
    "prototypes",
    "patterns",
    "assistant",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

ASGI_APPLICATION = "config.asgi.application"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.environ.get("POSTGRES_DB", "discoveryforge"),
        "USER": os.environ.get("POSTGRES_USER", "discoveryforge"),
        "PASSWORD": os.environ.get("POSTGRES_PASSWORD", "discoveryforge"),
        "HOST": os.environ.get("POSTGRES_HOST", "localhost"),
        "PORT": os.environ.get("POSTGRES_PORT", "5432"),
    }
}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": (
        "rest_framework_simplejwt.authentication.JWTAuthentication",
    ),
    "DEFAULT_PERMISSION_CLASSES": ("rest_framework.permissions.IsAuthenticated",),
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_PAGINATION_CLASS": "common.pagination.DefaultCursorPagination",
    "PAGE_SIZE": 25,
    "DEFAULT_FILTER_BACKENDS": ("django_filters.rest_framework.DjangoFilterBackend",),
}

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=30),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=1),
}

SPECTACULAR_SETTINGS = {
    "TITLE": "DiscoveryForge API",
    "DESCRIPTION": "Agentic Discovery Analyst",
    "VERSION": "0.1.0",
    "SERVE_INCLUDE_SCHEMA": False,
    # ScoreLevel (1-5) and DataReadinessTriState back several fields across
    # discovery/opportunities — collapse the per-field enums spectacular would
    # otherwise generate (ImpactEnum, PainLevelEnum, ...) into one shared type
    # each, so the generated TS client has one enum, not five near-duplicates.
    "ENUM_NAME_OVERRIDES": {
        "ScoreLevelEnum": "discovery.models.ScoreLevel.choices",
        "DataReadinessTriStateEnum": "opportunities.models.DataReadinessTriState.choices",
    },
    # Generates separate FooRequest components without read-only fields (id,
    # created_at, ...), so the generated TS client types create/update bodies
    # correctly instead of demanding a client-supplied id. Additive — does not
    # change any endpoint's runtime behaviour, only how the schema documents it.
    "COMPONENT_SPLIT_REQUEST": True,
}

# Django 6.0 Tasks API — backend is overridden per environment.
TASKS = {
    "default": {
        "BACKEND": "django_tasks.backends.immediate.ImmediateBackend",
    }
}

# LLM integration (assistant/llm/) — see design §8.
LLM_CLIENT = os.environ.get("LLM_CLIENT", "assistant.llm.fake.FakeLLMClient")
LLM_DAILY_COST_CAP = float(os.environ.get("LLM_DAILY_COST_CAP", "5.00"))
ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")
# Sonnet for chat (design §8/§2). Matches prototypes/services/runner.py's
# DEFAULT_PROTOTYPE_MODEL — same tier, different call site.
ANTHROPIC_CHAT_MODEL = os.environ.get("ANTHROPIC_CHAT_MODEL", "claude-sonnet-4-5-20250929")
