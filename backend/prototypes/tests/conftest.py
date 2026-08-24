"""Closes thread-local DB connections opened by async tests via sync_to_async
so pytest-django's test-database teardown doesn't warn about a lingering
session (the same class of issue the Phase 0 report flagged for
assistant/tests/test_llm_fake_client.py)."""

import pytest
from django.db import close_old_connections


@pytest.fixture(autouse=True)
def _close_async_db_connections():
    yield
    close_old_connections()
