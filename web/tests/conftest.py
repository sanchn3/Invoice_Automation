"""
pytest configuration for web/ Django tests.

Database strategy
-----------------
We connect directly to the Supabase DB (DATABASE_URL in web/.env) rather
than creating a throw-away test database.  Django cannot CREATE DATABASE on
a managed Supabase instance, so we override django_db_setup to skip that
step.  Each test that uses @pytest.mark.django_db runs inside a savepoint
that is rolled back on teardown — real data is never modified.

Prerequisites (run once before `pytest`):
  1. CREATE SCHEMA IF NOT EXISTS staff;   ← in Supabase Studio
  2. python manage.py migrate
"""

import pytest


@pytest.fixture(scope="session")
def django_db_setup():
    """
    No-op: skip test-DB creation/teardown.
    Use the DATABASE_URL as-is; rely on transaction rollback for isolation.
    """
    pass
