"""
Management command: create_django_users

Reads staff_users from the Supabase REST API and creates Django auth.User
records with unusable passwords. Idempotent — safe to re-run.

Usage (from web/ dir):
    python manage.py create_django_users
"""

import json
import os
import urllib.request

from django.contrib.auth.models import Group, User
from django.core.management.base import BaseCommand, CommandError

# Maps Supabase role values → Django group names
ROLE_MAP = {
    "admin": "Admin",
    "accounting": "Accounting",
    "lead": "Lead",
    "viewer": "Viewer",
}

# Roles to skip entirely (no Django user created)
SKIP_ROLES = {"operator"}


class Command(BaseCommand):
    help = "Seed Django users from the Supabase staff_users table (idempotent)"

    def add_arguments(self, parser):
        parser.add_argument(
            "--schema",
            default="public",
            help="PostgREST schema containing staff_users (default: public). "
            "Use 'website' if the table lives in schema 'website'.",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Print actions without writing to DB",
        )

    def handle(self, *args, **options):
        supabase_url = os.environ.get("SUPABASE_URL", "").rstrip("/")
        service_key = os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "")

        if not supabase_url or not service_key:
            raise CommandError("SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY must be set in web/.env")

        schema = options["schema"]
        dry_run = options["dry_run"]

        endpoint = f"{supabase_url}/rest/v1/staff_users?select=*"
        req = urllib.request.Request(
            endpoint,
            headers={
                "apikey": service_key,
                "Authorization": f"Bearer {service_key}",
                "Accept-Profile": schema,
            },
        )

        try:
            with urllib.request.urlopen(req) as resp:
                staff_users = json.loads(resp.read())
        except urllib.error.HTTPError as exc:
            raise CommandError(f"Supabase API error {exc.code}: {exc.read().decode()}") from exc

        created = updated = skipped = 0

        for su in staff_users:
            role_raw = (su.get("role") or "").lower()

            if role_raw in SKIP_ROLES:
                self.stdout.write(f"  skip  {su.get('username', '?')} (role={role_raw})")
                skipped += 1
                continue

            group_name = ROLE_MAP.get(role_raw)
            if not group_name:
                self.stdout.write(
                    self.style.WARNING(
                        f"  skip  {su.get('username', '?')} — unknown role '{role_raw}'"
                    )
                )
                skipped += 1
                continue

            username = (su.get("username") or "").strip()
            if not username:
                email = su.get("email", "")
                username = email.split("@")[0] if email else ""
            if not username:
                self.stdout.write(self.style.WARNING("  skip  entry with no username or email"))
                skipped += 1
                continue

            email = su.get("email", "")

            if dry_run:
                self.stdout.write(f"  [dry-run] would upsert {username!r} → group={group_name}")
                continue

            try:
                group = Group.objects.get(name=group_name)
            except Group.DoesNotExist:
                raise CommandError(
                    f"Group '{group_name}' not found. Run migrations first."
                ) from None

            user, was_created = User.objects.get_or_create(
                username=username,
                defaults={"email": email},
            )
            user.set_unusable_password()
            user.groups.set([group])
            user.save()

            verb = "created" if was_created else "updated"
            self.stdout.write(f"  {verb}  {username!r} → {group_name}")
            if was_created:
                created += 1
            else:
                updated += 1

        if not dry_run:
            self.stdout.write(
                self.style.SUCCESS(
                    f"\nDone: {created} created, {updated} updated, {skipped} skipped"
                )
            )
        else:
            self.stdout.write(self.style.WARNING("\nDry run complete — no changes written"))
