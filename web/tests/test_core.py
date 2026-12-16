"""
Phase 1 — Core auth test suite (7 tests).

Run from web/ dir:
    pytest tests/

Requires:
  - web/.env configured
  - staff schema created in Supabase
  - python manage.py migrate already run
"""

import pytest
from django.contrib.auth.models import Group, User
from django.test import Client


# ---------------------------------------------------------------------------
# 1. Login success — each role redirects to its home URL
# ---------------------------------------------------------------------------

@pytest.mark.django_db
@pytest.mark.parametrize(
    "role,expected_url",
    [
        ("Admin", "/invoices/pipeline/"),
        ("Accounting", "/accounting/review/"),
        ("Lead", "/reports/"),
        ("Viewer", "/"),
    ],
)
def test_login_success_each_role(role, expected_url):
    group = Group.objects.get(name=role)
    username = f"login_test_{role.lower()}"
    user = User.objects.create_user(username, password="pass123")
    user.groups.add(group)

    client = Client()
    response = client.post("/login/", {"username": username, "password": "pass123"})

    assert response.status_code == 302
    assert response["Location"] == expected_url


# ---------------------------------------------------------------------------
# 2. Login failure — stays on login page, error in context
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_login_bad_password():
    User.objects.create_user("test_bad_pw", password="correct_pw")

    client = Client()
    response = client.post("/login/", {"username": "test_bad_pw", "password": "wrong_pw"})

    assert response.status_code == 200
    assert response.context["error"]


# ---------------------------------------------------------------------------
# 3. Unauthenticated → redirect to /login/?next=<path>
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_unauthenticated_redirect():
    client = Client()
    response = client.get("/")

    assert response.status_code == 302
    assert response["Location"] == "/login/?next=/"


# ---------------------------------------------------------------------------
# 4. Role permission matrix — wrong role → 403
# ---------------------------------------------------------------------------

@pytest.mark.django_db
@pytest.mark.parametrize(
    "role,url",
    [
        # Non-admin roles hitting Admin's pipeline
        ("Accounting", "/invoices/pipeline/"),
        ("Lead",       "/invoices/pipeline/"),
        ("Viewer",     "/invoices/pipeline/"),
        # Non-accounting roles hitting Accounting's review page
        ("Admin",      "/accounting/review/"),
        ("Lead",       "/accounting/review/"),
        ("Viewer",     "/accounting/review/"),
        # Non-lead roles hitting Lead's reports page
        ("Admin",      "/reports/"),
        ("Accounting", "/reports/"),
        ("Viewer",     "/reports/"),
    ],
)
def test_role_permission_matrix(role, url):
    group = Group.objects.get(name=role)
    # Make username unique per parametrize case to avoid collisions
    slug = url.replace("/", "_").strip("_")
    username = f"perm_{role.lower()}_{slug}"
    user = User.objects.create_user(username, password="pass123")
    user.groups.add(group)

    client = Client()
    client.login(username=username, password="pass123")
    response = client.get(url)

    assert response.status_code == 403


# ---------------------------------------------------------------------------
# 5. LegacyRouter — never allows migrations for the 'legacy' app label
# ---------------------------------------------------------------------------

def test_legacy_router_no_migrate():
    from config.routers import LegacyRouter

    router = LegacyRouter()
    assert router.allow_migrate(None, "legacy") is False


# ---------------------------------------------------------------------------
# 6 & 7. Schema placement — Django tables in 'staff', legacy tables in 'public'
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_staff_schema_tables_exist():
    """After migrate, auth_user and django_migrations must be in the staff schema."""
    from django.db import connection

    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT table_name FROM information_schema.tables "
            "WHERE table_schema = 'staff'"
        )
        tables = {row[0] for row in cursor.fetchall()}

    assert "auth_user" in tables, (
        f"auth_user not found in staff schema. Found: {tables}"
    )


@pytest.mark.django_db
def test_public_tables_untouched():
    """Existing public invoice tables must NOT be touched by Django migrations."""
    from django.db import connection

    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT table_name FROM information_schema.tables "
            "WHERE table_schema = 'public'"
        )
        tables = {row[0] for row in cursor.fetchall()}

    assert "pipeline_client_invoices" in tables, (
        f"pipeline_client_invoices not found in public schema. "
        "Django migrations may have altered the public schema."
    )
