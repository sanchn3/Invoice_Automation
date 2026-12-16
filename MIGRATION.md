# INCO Invoice Automation — Django Migration Plan

**Branch:** `django-migration`
**Django project root:** `web/`
**Live Streamlit app:** untouched on `main` throughout all phases
**Last updated:** 2026-12-16 (rev 2 — full audit + safety rules)

---

## 1. Target Folder Structure

```
web/
├── manage.py
├── requirements-django.txt       # Django-only deps; does not replace root requirements.txt
├── config/
│   ├── __init__.py
│   ├── settings/
│   │   ├── base.py               # Shared; loads DATABASE_URL, sys.path shim for repo root
│   │   ├── dev.py                # DEBUG=True, console email backend
│   │   └── prod.py               # DEBUG=False, WhiteNoise, SECURE_SSL_REDIRECT
│   ├── urls.py
│   ├── routers.py                # LegacyRouter — allow_migrate=False for app_label="legacy"
│   ├── wsgi.py
│   └── asgi.py
├── apps/
│   ├── core/                     # Login, logout, role middleware, account management
│   │   ├── models.py
│   │   ├── views.py              # login_view, logout_view, home_redirect, account management
│   │   ├── urls.py
│   │   ├── middleware.py         # Redirect unauthenticated → /login/
│   │   ├── mixins.py             # RoleRequiredMixin, role_required decorator
│   │   └── templatetags/
│   │       └── role_tags.py      # {% if_role "admin" %} template tag
│   ├── invoices/                 # Pipeline board, approve, processed
│   │   ├── models.py             # ClientInvoice, ProviderInvoice (managed=False)
│   │   ├── views/
│   │   │   ├── pipeline.py
│   │   │   ├── approve.py
│   │   │   └── processed.py
│   │   ├── urls.py
│   │   └── forms.py
│   ├── intake/                   # Manual PDF upload → provider invoice creation
│   │   ├── models.py
│   │   ├── views.py
│   │   └── urls.py
│   ├── export/                   # QB CSV export, batch history, undo
│   │   ├── models.py             # ExportBatch (managed=False)
│   │   ├── views.py
│   │   └── urls.py
│   ├── accounting/               # Accounting dashboard: QB import, email clients
│   │   ├── models.py
│   │   ├── views/
│   │   │   ├── review.py
│   │   │   ├── qb_import.py
│   │   │   └── email_client.py
│   │   └── urls.py
│   ├── ratecards/                # Rate card editor (admin) + read-only view (lead)
│   │   ├── models.py
│   │   ├── views.py
│   │   └── urls.py
│   ├── bol/                      # BOL dashboard
│   │   ├── models.py             # BolRecord (managed=False)
│   │   ├── views.py
│   │   └── urls.py
│   ├── workers/                  # Operator form + operation photos (admin view)
│   │   ├── models.py             # OperatorSubmission (managed=False or new table)
│   │   ├── views.py
│   │   └── urls.py
│   ├── reports/                  # Lead dashboard, reports
│   │   ├── models.py
│   │   ├── views.py
│   │   └── urls.py
│   └── qbo/                      # QuickBooks OAuth routes
│       ├── models.py             # QboToken (managed=False)
│       ├── views.py              # connect, callback, disconnect, status
│       └── urls.py
├── templates/
│   ├── base.html                 # DaisyUI shell, HTMX, Tailwind CDN, theme toggle
│   ├── components/
│   │   ├── navbar.html
│   │   ├── sidebar.html
│   │   ├── status_badge.html
│   │   ├── pagination.html
│   │   └── toast.html
│   ├── partials/                 # HTMX swap targets; never extend base.html
│   │   ├── invoice_table_rows.html
│   │   ├── pipeline_column.html
│   │   ├── pdf_preview.html
│   │   ├── line_items.html       # Charge recalculation result
│   │   └── export_batch_row.html
│   └── apps/
│       ├── core/
│       │   ├── login.html
│       │   └── accounts.html
│       ├── invoices/
│       │   ├── pipeline.html
│       │   ├── approve.html
│       │   └── processed.html
│       ├── intake/upload.html
│       ├── export/export.html
│       ├── accounting/
│       │   ├── review.html
│       │   ├── qb_import.html
│       │   └── email_client.html
│       ├── ratecards/editor.html
│       ├── bol/dashboard.html
│       ├── workers/
│       │   ├── form.html
│       │   └── photos.html
│       ├── reports/dashboard.html
│       └── qbo/connect.html
├── static/
│   ├── css/app.css               # Tailwind CLI output; CDN Play script in dev
│   └── js/
│       ├── htmx.min.js
│       └── theme-toggle.js
└── tests/
    ├── conftest.py               # pytest-django setup; shared fixtures
    ├── fixtures/
    │   └── seed_test_data.py     # Seeds test DB with known invoices/rates/clients
    ├── test_core.py
    ├── test_invoices.py
    ├── test_intake.py
    ├── test_export.py
    ├── test_accounting.py
    ├── test_ratecards.py
    ├── test_bol.py
    ├── test_workers.py
    ├── test_reports.py
    └── test_qbo.py
```

> **Business logic is never copied.** `invoice_logic/`, `csv_exporter.py`,
> `qb_product_map.py`, `data_manager.py`, and `integrations/` are imported
> directly from the repo root. `web/config/settings/base.py` inserts the repo
> root into `sys.path`; the Render service sets `PYTHONPATH` to the repo root.

---

## 2. Screen → Django URL Mapping

| Streamlit screen | Role(s) | Django URL | View | HTMX partials |
|---|---|---|---|---|
| Login | all | `/login/` | `core.views.login_view` | — |
| **Admin → Pipeline Board** | admin | `/invoices/pipeline/` | `invoices.views.pipeline` | `pipeline_column.html` |
| **Admin → Approve** | admin | `/invoices/<id>/approve/` | `invoices.views.approve` | `line_items.html`, `pdf_preview.html` |
| **Admin → Sent to Accounting** | admin, accounting | `/invoices/processed/` | `invoices.views.processed` | `invoice_table_rows.html` |
| **Admin → Rate Card Editor** | admin | `/ratecards/` | `ratecards.views` | per-client rate rows |
| **Admin → Upload/Review (PDF intake)** | admin | `/intake/upload/` | `intake.views` | upload status partial |
| **Admin → Operation Photos** | admin | `/workers/photos/` | `workers.views.photos` | photo grid partial |
| **Accounting → Invoice Review** | accounting | `/accounting/review/` | `accounting.views.review` | detail panel |
| **Accounting → Import to QB** | accounting | `/accounting/qb-import/` | `accounting.views.qb_import` | validation row |
| **Accounting → Email Clients** | accounting | `/accounting/email/` | `accounting.views.email_client` | .eml preview |
| **Accounting → Export to QB CSV** | admin, accounting | `/export/` | `export.views` | `invoice_table_rows.html`, CSV preview |
| **Lead → Summary + Reports** | lead, admin | `/reports/` | `reports.views` | filter result rows |
| **Lead → Account Management** | lead | `/accounts/` | `core.views.accounts` | user row |
| **BOL Dashboard** | admin, lead | `/bol/` | `bol.views` | BOL section partials (poll 15 s) |
| **Worker/Operator Form** | operator | `/workers/form/` | `workers.views.form` | toast confirmation |
| **QBO Connect** | admin | `/qbo/connect/` | `qbo.views.connect` | status badge |
| **QBO Callback** | — | `/qbo/callback/` | `qbo.views.callback` | — (redirect) |
| **QBO Disconnect** | admin | `/qbo/disconnect/` | `qbo.views.disconnect` | — (POST) |

---

## 3. Decisions & Conventions

### Safety Rules

1. **Test database only.** Develop and test exclusively against a separate
   Supabase project ("test project") that has the same schema as production.
   The `DATABASE_URL` env var is **required**; the app refuses to start if it
   is unset. Before every session that touches data, verify the project ref
   embedded in `DATABASE_URL` matches your test project. Never connect to
   the production Supabase project before the final switchover. If there is
   any doubt about which database is configured, stop and ask before
   proceeding.

2. **Separate Postgres schema for Django tables.** Django's own tables
   (`auth_user`, `auth_group`, `django_session`, etc.) are created in the
   `staff` schema inside the Supabase DB, not in `public`. Set in
   `settings/base.py`:
   ```python
   DATABASES = {
       "default": {
           ...
           "OPTIONS": {"options": "-c search_path=staff,public"},
       }
   }
   ```
   Run `CREATE SCHEMA IF NOT EXISTS staff;` once against the test project
   before the first migration. All unmanaged legacy models include an explicit
   `public` schema qualifier:
   ```python
   class Meta:
       managed = False
       db_table = '"public"."client_invoices"'
       app_label = "legacy"
   ```
   `LegacyRouter` returns `allow_migrate = False` for `app_label = "legacy"`
   as an extra safety net.

3. **Roles and login.** Preserve the four existing roles exactly as found in
   the code: `admin`, `accounting`, `lead`, `operator`. Add a fifth role
   `viewer` (read-only; reserved for the future worker temperature page).
   Login is by username only — no email field on the login form. Only the
   `lead` role can create, edit, and reset passwords for other accounts via
   the account management view.

4. **No real emails during migration.** Django's email backend is set to
   `django.core.mail.backends.console.EmailBackend` in both `dev.py` and
   `prod.py` for the test deployment. Any code path that fires `AlertManager`
   (MS Graph) is controlled by an env var `ALERT_EMAILS_ENABLED`; it defaults
   to `False` and must be explicitly set `True` only on the final production
   service. The `.eml` file download (accounting workflow) generates a file
   for local Outlook use and never sends directly — no change needed there.

5. **QuickBooks: sandbox only during migration.** The Django service uses
   sandbox credentials only: `QBO_CLIENT_ID`, `QBO_CLIENT_SECRET`,
   `QBO_REDIRECT_URI` (env var names for Django; see Section 3 → QuickBooks).
   QB tokens exchanged by the Django service are stored only in the test
   database. The production QB credentials and the production `qbo_tokens`
   row in Supabase are never touched during migration.

6. **Never print or commit secrets.** Documents, logs, and code contain only
   environment variable *names*. Secret *values* go into Render's environment
   variable panel or a local `.env.django` file that is git-ignored. The
   `.env.django` file name is added to `.gitignore` in Phase 1.

---

### Database & LegacyRouter

- Existing tables (`client_invoices`, `provider_invoices`, `email_intake_log`,
  `export_batches`, `bol_records`, `qbo_tokens`, `staff_users`) → unmanaged
  Django models with `managed = False` and `db_table = '"public"."<table>"'`.
  Django reads and writes these; it never creates, alters, or drops them.
- `DataManager` is instantiated once per Django process (module-level singleton
  behind a lock) and used exactly as-is. It must be initialised in
  Supabase-only mode: set `USE_SUPABASE=true` in the env so it never writes
  local JSON on Render (Render's filesystem is ephemeral).
- `DatabaseRouter` list in settings: `["config.routers.LegacyRouter"]`.

---

### Authentication & Roles

- Django's built-in `django.contrib.auth` for sessions, groups, passwords.
- Groups mirror the five roles: `Admin`, `Accounting`, `Lead`, `Operator`,
  `Viewer`. Created by a data migration in Phase 1.
- The existing `staff_users` Supabase table is **not used by Django**. Users
  are seeded into `auth_user` during Phase 1 by a management command
  `python manage.py create_django_users`.
- Login: `AuthenticationForm` with username and password only (no email
  field). No SSO, no token URLs from the Streamlit app.
- Role enforcement: `RoleRequiredMixin` for class-based views; `@role_required`
  decorator for function-based views; `{% if_role %}` template tag for
  conditional UI rendering.
- Account management (create user, set password, assign role, deactivate):
  `/accounts/` — accessible to `Lead` only.

---

### No Emails During Migration

| Email type | Mechanism | Migration setting |
|---|---|---|
| Django system mail | `EMAIL_BACKEND` | `console.EmailBackend` in dev + test deployment |
| MS Graph admin alerts | `AlertManager` | Disabled via `ALERT_EMAILS_ENABLED=false` |
| Client invoice .eml | File download only | No change; never sends |

Set `ALERT_EMAILS_ENABLED=true` only on the final production service after
switchover is confirmed.

---

### QuickBooks Sandbox Isolation

- Django service env vars (separate from Streamlit's): `QBO_CLIENT_ID`,
  `QBO_CLIENT_SECRET`, `QBO_REDIRECT_URI`, `QBO_ENVIRONMENT`.
- `QBO_ENVIRONMENT` is `sandbox` for all pre-switchover deployments.
- The Streamlit app's production `QBO_REDIRECT_URI` is never modified.
  The Django sandbox service registers a *different* redirect URI in the
  Intuit Developer portal.
- QB tokens stored by the Django service go into the `qbo_tokens` row in
  the **test** Supabase DB only. The production `qbo_tokens` row is
  untouched until Phase 18.

---

### UI Stack

- **Tailwind CSS** via CDN Play script in dev; Tailwind CLI output in prod.
- **DaisyUI** component classes; light/dark via `data-theme` on `<html>`,
  toggled by `theme-toggle.js`, persisted in `localStorage`.
- **HTMX** for all partial updates. No full-page reload for filter changes,
  row actions, or charge recalculations.
- **PDF preview:** `<iframe src="/invoices/<id>/provider-pdf/">` — a Django
  view streams PDF bytes from Supabase Storage as `application/pdf`. No
  third-party Streamlit PDF component.
- **Pagination:** server-side, 50 rows; `hx-push-url` preserves filter state
  in URL query params.
- **BOL auto-refresh:** `hx-trigger="every 15s"` on the inbox partial
  replaces Streamlit's `@st.fragment(run_every="15s")`.
- **Windows toast notifications (plyer):** not applicable on Render/Linux.
  Replaced by HTMX-driven DaisyUI toast on the BOL page.

---

### Business-Logic Imports

```python
# web/config/settings/base.py
import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3]))
# → repo root is now on the path; Django views can do:
#   from invoice_logic.charge_calculator import calculate_charges
#   from data_manager import DataManager
#   from integrations.qbo_auth import QBOAuth
```

Render service sets `PYTHONPATH=/opt/render/project/src` (repo root).

---

### Testing Conventions

Every phase builds on a **shared test fixture**:
- `web/tests/fixtures/seed_test_data.py` — idempotent seed script that
  writes a fixed set of records to the test DB (3 clients, 6 invoices at
  known totals, one rate card, two export batches, three BOL records).
- **Charge comparison:** for every phase that involves `calculate_charges()`,
  a pytest parametrised test calls the function directly with fixture inputs
  and asserts the returned totals match expected values to the cent
  (`assert result["total"] == Decimal("123.45")`). The Django view must
  produce the same numbers.
- **Streamlit comparison:** point the local Streamlit app at the test DB
  (`SUPABASE_URL` / `SUPABASE_SERVICE_ROLE_KEY` set to test project), load
  the same seed records, and visually verify the Django page shows identical
  data. Document any intentional display differences.
- **Role permission tests:** every phase includes at least one `pytest` test
  that (a) confirms the allowed role gets HTTP 200, and (b) confirms each
  disallowed role gets HTTP 302→`/login/` or HTTP 403.
- Framework: `pytest-django`; marker `@pytest.mark.django_db` with
  `transaction=True` where needed.

---

### File Downloads

- CSV export: `HttpResponse(content, content_type="text/csv")` +
  `Content-Disposition: attachment; filename="QB_export_...csv"`.
- PDF download: same, `content_type="application/pdf"`.
- `.eml` download: same, `content_type="message/rfc822"`.

---

### Caching

- PDF generation: Django's low-level cache (`django.core.cache`) keyed by
  `ci_id` + a hash of editable fields; 1-hour TTL, same as Streamlit.
- DataManager LRU cache: unchanged, lives inside `data_manager.py`.

---

## 4. Files That Depend on Streamlit

All Streamlit-dependent files are in `streamlit_app/`. **None of the
business-logic modules** (`invoice_logic/`, `data_manager.py`,
`integrations/`, `alerting/`, `utils/`, `scheduler/`, `email_pipeline/`)
import Streamlit. They can be imported by Django views without any
modification.

The `streamlit_app/` files are **never imported by Django**. Django has its
own views and templates. No changes to these files are needed for the
migration.

| File | Streamlit usage | Minimum fix if ever imported outside Streamlit | Imported by Django? |
|---|---|---|---|
| `streamlit_app/app_production.py` | `st.set_page_config`, `@st.cache_resource`, `st.query_params`, `st.session_state`, `st.rerun`, `st.link_button`, `st.sidebar.*` | Full rewrite as Django entry point | No — replaced by `config/urls.py` |
| `streamlit_app/app.py` | Same as above + local dev token store | Full rewrite | No |
| `streamlit_app/auth.py` | `st.session_state` for `_auth_role`, `_auth_username` | Replace `st.session_state` with `request.session`; `create_user()` can still write to Supabase `staff_users` if needed | No — replaced by Django auth |
| `streamlit_app/views/admin_dashboard.py` | `@st.cache_data`, `st.tabs`, `st.form`, `st.download_button`, `st.file_uploader`, `st.session_state`, `st.query_params`, `st.rerun` | Full rewrite as Django views | No |
| `streamlit_app/views/accounting_dashboard.py` | Same pattern | Full rewrite | No |
| `streamlit_app/views/lead_dashboard.py` | `st.tabs`, `st.cache_data`, `st.dataframe`, `st.download_button` | Full rewrite | No |
| `streamlit_app/views/worker_form.py` | `st.text_input`, `st.text_area`, `st.file_uploader`, `st.button`, `st.stop` | Full rewrite | No |
| `streamlit_app/views/bol_dashboard.py` | `@st.fragment(run_every="15s")`, `st.session_state`, `st.rerun`, `st.download_button` | Full rewrite; fragment → HTMX polling | No |
| `streamlit_app/components/invoice_card.py` | `st.write`, `st.markdown`, `st.columns`, `st.button` | Rewrite as Django template include | No |
| `streamlit_app/components/status_badge.py` | `st.markdown` | Rewrite as template tag | No |

---

## 5. Local File I/O Inventory

The app reads and writes several local directories. Render's filesystem is
ephemeral (wiped on redeploy), so only content that is also persisted to
Supabase Storage survives. The Django service must treat the local filesystem
as a **temp workspace only**.

| Path | Contents | Current persistence | Django approach |
|---|---|---|---|
| `data/email_intake_log.json` | Email ingestion log | Local only on dev; Supabase table in prod | Read/write via `DataManager`; Supabase table is source of truth |
| `data/provider_invoices.json` | Provider invoices | Local + Supabase | Same |
| `data/client_invoices.json` | Client invoices | Local + Supabase | Same |
| `data/providers.json` | Provider registry | Local only | Read via `DataManager`; consider moving to Supabase table in a future phase |
| `data/rate_card.json` | Default rates | Local + Supabase | Same |
| `data/client_rates.json` | Per-client rate overrides | Local + Supabase | Same |
| `data/client_addresses.json` | Client addresses | Local only | Read via `DataManager`; Supabase-backed copy preferred |
| `data/client_emails.json` | Client emails | Local only | Same |
| `data/client_initials.json` | Client initials | Local only | Same |
| `data/client_rfcs.json` | Client RFC tax IDs | Local only | Same |
| `data/client_invoice_counters.json` | Sequential invoice counters | Local + Supabase | Critical: must not reset on redeploy; Supabase-backed |
| `data/bol_records.json` | BOL records | Local + Supabase | Same |
| `data/export_batches.json` | QB export batch history | Local + Supabase | Same |
| `data/qbo_tokens.json` | QB OAuth tokens | Local + Supabase | Same; `USE_SUPABASE=true` required on Render |
| `data/client_qb_ids.json` | Client name → QB customer ID | Local + Supabase | Same |
| `data/qbo_cache.json` | QB API response cache | Local only | Ephemeral; acceptable to lose on redeploy |
| `data/operator_submissions.json` | Operator form submissions | Local only | Migrate to Supabase `operator_submissions` table (Phase 12) |
| `pdfs/` | Received provider PDF files | Supabase Storage `unprocessed-invoices` bucket | Serve from Supabase Storage; local path is temp only |
| `bols/` | BOL PDF files | Supabase Storage (assumed) | Same |
| `photos/<lot>_<ts>/` | Operator-submitted photos | Local only | Upload to Supabase Storage `operator-photos` bucket on submit (Phase 12) |
| `exports/QB_export_*.csv` | QB CSV export files | Stored in `export_batches.content` field | Return directly as `HttpResponse`; do not write to disk |

**Key rule:** The Django service must never depend on a local file surviving
a redeploy. Any file read that cannot fall back to Supabase is a bug.

---

## 6. Features Inventory

| Feature | Streamlit status | Assigned phase | Decision needed? |
|---|---|---|---|
| Login / logout | Implemented | Phase 1 | No |
| Role-based routing | Implemented | Phase 1 | No |
| Account management UI (create/edit/reset) | Not implemented (script only) | Phase 13 | No |
| Pipeline Board | Implemented | Phase 3 | No |
| Invoice approve form + charge recalc | Implemented | Phases 4–5 | No |
| Provider PDF viewer | Implemented | Phase 5 | No |
| Client PDF generation + download | Implemented | Phase 5 | No |
| Received stamp (stamp_pdf) | Implemented | Phase 5 | No |
| Processed Invoices table | Implemented | Phase 6 | No |
| Rate Card Editor | Implemented | Phase 7 | No |
| QB OAuth connect/disconnect | Implemented | Phase 8 | No |
| Accounting review panel | Implemented | Phase 9 | No |
| QB validate + create invoice | Implemented | Phase 9 | No |
| QB balance sync | Implemented | Phase 9 | No |
| Client .eml compose + download | Implemented | Phase 10 | No |
| BOL Dashboard (all stages) | Implemented | Phase 11 | No |
| BOL auto-refresh (15 s) | Implemented via `@st.fragment` | Phase 11 | No — HTMX polling |
| Windows BOL toast (plyer) | Implemented (Windows only) | Phase 11 | No — replaced by DaisyUI toast |
| Worker / operator form | Implemented | Phase 12 | No |
| Operation photos gallery (admin view) | Implemented | Phase 12 | No |
| Photo upload to storage | Local only | Phase 12 | No — add Supabase Storage upload |
| Lead Dashboard + reports | Implemented | Phase 13 | No |
| Rate card read-only view (lead) | Implemented | Phase 13 | No |
| QB CSV export tab | Implemented | Phase 14 | **Ask me — may be dropped** |
| Export history + undo | Implemented | Phase 14 | **Ask me** |
| Manual PDF upload (invoice intake) | Implemented in admin tab | Phase 15 | No |
| Email ingestion pipeline | Stubbed (`parsed = {}`) | **Not migrating** | **Needs approval** |
| Claude / AI invoice extraction | Key configured, code empty | **Not migrating** | **Needs approval** |
| Supabase cold-storage sync (`supabase_sync.py`) | Manual trigger, prod only | **Not migrating** | **Needs approval — confirm if still needed** |
| Stuck-invoice reconciliation alerts | Utility written, not scheduled | Phase 16 | No — Render cron job |
| APScheduler daemon | Installed, never running | **Not migrating** | No — Render cron replaces it |
| MS Graph admin alerts (`AlertManager`) | Implemented | Phase 15 (enable in test) | No — `ALERT_EMAILS_ENABLED` gate |
| `o365` package | Installed, unused | **Not migrating** | No |
| Public / legal pages | Not in app | **Not migrating** | No — out of scope |
| Webhooks / REST JSON API | Not in app | **Not migrating** | No — out of scope |

---

## 7. Unmanaged Model Cheat-Sheet

```python
# Pattern for all legacy tables. Never set managed=True.
class ClientInvoice(models.Model):
    id                       = models.UUIDField(primary_key=True)
    created_at               = models.DateTimeField()
    updated_at               = models.DateTimeField()
    client_name              = models.TextField()
    service_number           = models.TextField(blank=True)
    invoice_date             = models.DateField(null=True)
    due_date                 = models.DateField(null=True)
    po_number                = models.TextField(blank=True)
    quickbooks_invoice_number = models.TextField(blank=True)
    status                   = models.TextField()
    line_items               = models.JSONField(default=list)
    subtotal                 = models.DecimalField(max_digits=12, decimal_places=2, null=True)
    total                    = models.DecimalField(max_digits=12, decimal_places=2, null=True)
    quickbooks_exported      = models.BooleanField(default=False)
    qbo_invoice_id           = models.TextField(blank=True)
    qbo_balance              = models.DecimalField(max_digits=12, decimal_places=2, null=True)
    paid                     = models.BooleanField(default=False)
    paid_partial_amount      = models.DecimalField(max_digits=12, decimal_places=2, null=True)
    emailed                  = models.BooleanField(default=False)
    ready_to_email           = models.BooleanField(default=False)
    received_date            = models.DateField(null=True)
    net_days                 = models.IntegerField(null=True)
    provider_invoice_id      = models.UUIDField(null=True)

    class Meta:
        managed   = False
        db_table  = '"public"."client_invoices"'
        app_label = "legacy"
```

Add similar models for `ProviderInvoice`, `EmailIntakeLog`, `ExportBatch`,
`BolRecord`, `QboToken`. Unmanaged models are for reading and writing via the
ORM for convenience; `DataManager` remains the authoritative write path.

---

## 8. Phases

Each phase fits one focused session.
Every phase requires: **automated tests**, a **role-permission check**, and a
**Streamlit comparison** against the same test-DB records.
Totals and line-item amounts must match the Streamlit screen **exactly**
(to the cent) wherever charges are displayed.

---

### Phase 1 — Test DB, Django Setup, Login, and Roles

**Goal:** Bare Django project connected to the test Supabase DB; login/logout
working for all five roles; base template rendered; safety rails in place.

**Checklist**
- [ ] Add `web/` to `.gitignore`-exempt paths; add `.env.django` to
      `.gitignore`
- [ ] `django-admin startproject config web/` then reorganise into
      `web/config/settings/` split
- [ ] `requirements-django.txt`: `django`, `psycopg2-binary`, `python-dotenv`,
      `whitenoise`, `gunicorn`, `django-htmx`, `pytest-django`
- [ ] `settings/base.py`: `DATABASE_URL` required (fail fast if unset);
      `search_path=staff,public` in `OPTIONS`; `sys.path` shim for repo root;
      `EMAIL_BACKEND = 'django.core.mail.backends.console.EmailBackend'`
- [ ] `settings/dev.py`: `DEBUG=True`; `settings/prod.py`: `DEBUG=False`,
      WhiteNoise, `SECURE_SSL_REDIRECT=True`
- [ ] Run `CREATE SCHEMA IF NOT EXISTS staff;` on test DB (manual, one-time)
- [ ] `config/routers.py`: `LegacyRouter`
- [ ] `python manage.py migrate` → confirms only `staff.*` tables created;
      open Supabase Studio and verify `public.client_invoices` is untouched
- [ ] Data migration: create five Groups (`Admin`, `Accounting`, `Lead`,
      `Operator`, `Viewer`)
- [ ] Management command `create_django_users`: reads user list from env
      (`DJANGO_SEED_USERS` JSON) and creates `auth_user` rows with group
      assignments; idempotent (safe to re-run)
- [ ] `apps/core`: login form (username + password, no email field), login
      view, logout view, home redirect (role-based)
- [ ] `apps/core/middleware.py`: unauthenticated → `/login/`; active but
      wrong role → 403 page
- [ ] `RoleRequiredMixin`, `@role_required` decorator
- [ ] `templates/base.html`: DaisyUI navbar, theme toggle, HTMX CDN,
      `{% block content %}`
- [ ] `templates/apps/core/login.html`: DaisyUI card form

**Tests (`web/tests/test_core.py`)**
- [ ] `test_login_success_each_role`: POST to `/login/` with each role's
      credentials; assert 302 to correct landing page
- [ ] `test_login_bad_password`: assert 200 with form error
- [ ] `test_unauthenticated_redirect`: GET any protected URL without login;
      assert 302 → `/login/`
- [ ] `test_role_permission_[role]_[page]`: parametrised; each disallowed
      role → 403 or redirect
- [ ] `test_legacy_router_no_migrate`: call `allow_migrate(None, "legacy")`;
      assert False
- [ ] `test_staff_schema_tables_exist`: query `information_schema.tables`
      where `table_schema = 'staff'`; assert `auth_user` present
- [ ] `test_public_client_invoices_untouched`: query
      `information_schema.tables` where `table_schema = 'public'`; assert
      `client_invoices` present and unchanged

**Streamlit comparison**
- Not applicable (login only); verify login behaviour is equivalent.

**Done when:** `/login/` renders a DaisyUI form; all five roles log in and
land on their correct page; wrong-role access returns 403; all tests pass;
`python manage.py migrate` does not alter any `public.*` table.

---

### Phase 2 — Render Test Deployment (Login Page Only)

**Goal:** Django service live on Render, deploying from `django-migration`
branch, connected to the test DB. Only the login page is functional.

**Checklist**
- [ ] Add a new service entry to `render.yaml` (or a new `web/render.yaml`):
      name `inco-django-portal-test`; build cmd
      `pip install -r web/requirements-django.txt && python web/manage.py collectstatic --noinput`;
      start cmd `gunicorn config.wsgi:application --chdir web`
- [ ] Render env vars (names only — values in Render dashboard):
      `DATABASE_URL`, `DJANGO_SECRET_KEY`,
      `DJANGO_SETTINGS_MODULE=config.settings.prod`,
      `PYTHONPATH=/opt/render/project/src`,
      `USE_SUPABASE=true`,
      `ALERT_EMAILS_ENABLED=false`
- [ ] Confirm `DATABASE_URL` points to the test Supabase project
- [ ] `python manage.py migrate` runs as part of build (add to build cmd)
- [ ] Smoke test: load `/login/`; log in as each role; verify 200 and correct
      redirect; verify no `public.*` tables were altered

**Tests**
- [ ] Re-run Phase 1 tests against the Render URL using `httpx` or the
      Django test client pointed at the deployed service (Render preview URL)

**Streamlit comparison**
- Not applicable (login only).

**Done when:** `https://inco-django-portal-test.onrender.com/login/` loads;
all roles authenticate; the Render build log shows no migration errors; test
DB tables are unmodified.

---

### Phase 3 — Pipeline Board

**Goal:** Kanban board showing all client invoices grouped by status;
status-advance actions; stuck-invoice highlighting.

**Checklist**
- [ ] `ClientInvoice` unmanaged model (full field list)
- [ ] `invoices/views/pipeline.py`: query `get_client_invoices()` via
      `DataManager`; group by status; compute stuck flag (>24 h unchanged)
- [ ] Template: DaisyUI column layout; six status columns
      (draft → approved → exported_to_qb → invoiced → emailed → paid)
- [ ] HTMX partial per column: `GET /invoices/pipeline/column/<status>/`
- [ ] "Advance status" button: POST → `dm.update_client_invoice`;
      HTMX out-of-band swap refreshes source + destination columns
- [ ] Pipeline summary counts in navbar; refreshed on each action
- [ ] Role guard: `Admin` only

**Tests (`web/tests/test_invoices.py`)**
- [ ] `test_pipeline_loads_all_statuses`: seed fixture; GET `/invoices/pipeline/`;
      assert each status column present in HTML
- [ ] `test_pipeline_advance_status`: POST advance on a `draft` invoice;
      assert DB record status = `approved`; HTMX partial returns updated column
- [ ] `test_pipeline_stuck_flag`: seed invoice with `updated_at` > 25 h ago;
      assert stuck CSS class in response
- [ ] `test_pipeline_role_admin_ok`: Admin → 200
- [ ] `test_pipeline_role_accounting_blocked`: Accounting → 403

**Streamlit comparison**
- Run Streamlit admin dashboard (Pipeline Board tab) against same test DB.
- Verify invoice counts per column match.
- Verify stuck invoices are highlighted in both.

**Done when:** Pipeline board loads with correct counts; advancing a card
moves it without full reload; all tests pass.

---

### Phase 4 — Approve Part 1: Edit Form + Charge Recalculation

**Goal:** Invoice edit form with live charge recalculation via HTMX; totals
match the Streamlit Approve tab exactly.

**Checklist**
- [ ] `invoices/views/approve.py`: `GET /invoices/<id>/approve/` renders form
      pre-filled with current invoice data
- [ ] `InvoiceApproveForm`: fields: service type, pallet count, temp recorder,
      extra charges (quality inspection, stamps, broker fee, Mexican broker
      fee), hours overtime, restack count, broker fee override, Mexican
      broker fee override, PO number, QB invoice number, net days
- [ ] "Recalculate" endpoint: `POST /invoices/<id>/recalc/` → calls
      `calculate_charges(dm, **form_data)` → returns `line_items.html`
      partial with updated line items and totals (no page reload)
- [ ] "Save draft" button: POST → `dm.update_client_invoice`; redirects back
      to form with success toast
- [ ] Form validation errors rendered inline via HTMX
- [ ] Role guard: `Admin` only

**Tests (`web/tests/test_invoices.py`)**
- [ ] `test_recalc_in_out_pallets`: POST recalc with 5 pallets, in-out,
      no extras; assert returned totals match
      `calculate_charges(dm, service_type="in_out", pallet_count=5, ...)` output
      **to the cent**
- [ ] `test_recalc_transfer_with_overtime`: POST recalc; assert totals match
      function output
- [ ] `test_recalc_all_extras`: POST with all extra charges enabled; assert
      every line item description, quantity, unit_price, and total matches
      function output
- [ ] `test_save_draft_persists`: POST save; re-fetch from DataManager; assert
      fields updated
- [ ] `test_approve_role_admin_ok` / `test_approve_role_lead_blocked`

**Streamlit comparison**
- Open the same invoice in Streamlit Approve tab.
- Enter identical form values; click Recalculate.
- Assert Django line items and subtotal/total are **byte-for-byte identical**
  to the Streamlit screen. If any difference exists, it is a bug — stop and
  investigate before proceeding.

**Done when:** Recalculate returns updated line items without page reload;
all charge totals match Streamlit exactly; all tests pass.

---

### Phase 5 — Approve Part 2: PDFs, Received Stamp, Approve Action

**Goal:** Provider PDF viewer, generated client invoice PDF, stamp-received
download, and final approve action completing the edit workflow.

**Checklist**
- [ ] `GET /invoices/<id>/provider-pdf/`: fetches PDF bytes from Supabase
      Storage via `pdf_storage.fetch_pdf_bytes()`; returns `application/pdf`;
      rendered in `<iframe>` in the approve template
- [ ] `GET /invoices/<id>/client-pdf/`: calls `generate_pdf(ci_dict)`;
      returns PDF bytes as `application/pdf`; rendered in second `<iframe>`
- [ ] `GET /invoices/<id>/stamp-pdf/`: calls `stamp_pdf(path, date)`;
      returns stamped PDF as download attachment
- [ ] "Approve" button: `POST /invoices/<id>/approve/` → saves current form
      state + sets `status=approved`; redirects to pipeline board with toast
- [ ] Handle case where `pdf_local_path` is missing (Supabase Storage fetch
      fails gracefully with an error message in the iframe placeholder)
- [ ] Confirm `stamp_pdf.py` font path works on Linux (Render); document
      fallback font used
- [ ] Role guard: `Admin` only

**Tests (`web/tests/test_invoices.py`)**
- [ ] `test_provider_pdf_returns_bytes`: mock `fetch_pdf_bytes`; GET
      `/invoices/<id>/provider-pdf/`; assert `Content-Type: application/pdf`
- [ ] `test_client_pdf_returns_bytes`: GET `/invoices/<id>/client-pdf/`;
      assert `Content-Type: application/pdf` and non-empty body
- [ ] `test_stamp_pdf_returns_download`: mock `stamp_pdf`; assert
      `Content-Disposition: attachment`
- [ ] `test_approve_action_sets_status`: POST approve; assert
      `dm.get_client_invoice_by_id(id)["status"] == "approved"`
- [ ] `test_approve_redirects_to_pipeline`: assert 302 → `/invoices/pipeline/`

**Streamlit comparison**
- Open same invoice in Streamlit Approve tab; verify both PDF previews load.
- Compare generated client PDF (page count, line items table, totals) against
  Django `/invoices/<id>/client-pdf/` response.

**Done when:** Both PDFs render in iframes; approve action moves invoice to
pipeline board; stamp download works; all tests pass.

---

### Phase 6 — Processed Invoices

**Goal:** Filtered, paginated table of approved/post-approved invoices with
inline column filters and PDF download.

**Checklist**
- [ ] `invoices/views/processed.py`: query invoices with status ∈
      {approved, exported_to_qb, invoiced, emailed, paid}; server-side
      pagination (50/page)
- [ ] Inline column filters: client name, date range, status, QB exported
      flag; `hx-trigger="change"` on each input updates the table partial
      without reload; filter state pushed to URL
- [ ] "View PDF" per row: HTMX GET → streams client PDF in a DaisyUI modal
- [ ] "Download PDF" per row: `<a href="/invoices/<id>/client-pdf/">` with
      download attribute
- [ ] Row actions: "Mark emailed" (POST, HTMX row refresh), "Mark paid"
      (POST, HTMX row refresh)
- [ ] Role guard: `Admin` + `Accounting`

**Tests (`web/tests/test_invoices.py`)**
- [ ] `test_processed_loads_correct_statuses`: seed fixture; GET
      `/invoices/processed/`; assert only approved+ invoices shown; `draft`
      invoice absent
- [ ] `test_processed_filter_by_client`: add `?client=PRODEMEX`; assert only
      PRODEMEX invoices in response
- [ ] `test_processed_filter_date_range`: add `?date_from=...&date_to=...`
- [ ] `test_processed_mark_emailed`: POST; assert `emailed=True` in DB
- [ ] `test_processed_role_accounting_ok` / `test_processed_role_lead_blocked`

**Streamlit comparison**
- Run Streamlit "Sent to Accounting" tab against same test DB.
- Verify row count, client names, invoice numbers, totals all match Django
  output for the same filters.

**Done when:** Table loads; all column filters work without full reload; row
actions persist; tests pass.

---

### Phase 7 — Rate Card Editor

**Goal:** Edit default rates and per-client overrides; read-only view
reserved for Lead (implemented in Phase 13).

**Checklist**
- [ ] `ratecards/views.py`: `GET /ratecards/` → `dm.get_rate_card()` +
      all client overrides
- [ ] Default rates form: all rate fields from `charge_calculator.py`
      (`charged_by_pallet`, `in_out`, `transfer`, `temp_recorder_hardware_fee`,
      `temp_recorder_installation_fee`, `quality_inspection_fee`,
      `broker_fee`, `mexican_broker_fee`, `overtime_fee`, `restack_fee`,
      `stamps_fee`)
- [ ] Per-client overrides: accordion per client; HTMX inline edit per row
- [ ] "Save default rates" POST → `dm.update_rate_card()`; HTMX toast
- [ ] "Save client override" HTMX POST per client
- [ ] Role guard: `Admin` only (Lead gets read-only in Phase 13)

**Tests (`web/tests/test_ratecards.py`)**
- [ ] `test_rate_card_loads`: GET `/ratecards/`; assert each default rate
      field present in HTML
- [ ] `test_save_default_rate`: POST with updated `in_out` value; assert
      `dm.get_rate_card()["in_out"]` reflects the change
- [ ] `test_save_client_override`: POST client rate; assert stored correctly
- [ ] `test_rate_affects_recalc`: update a rate; run Phase 4 recalc test
      again with same input; assert total changed proportionally
- [ ] `test_rate_role_admin_ok` / `test_rate_role_accounting_blocked`

**Streamlit comparison**
- Open Streamlit Rate Card editor; verify all displayed values match Django.

**Done when:** Default and per-client rates save correctly; recalc reflects
updated rates; tests pass.

---

### Phase 8 — QuickBooks OAuth (Sandbox)

**Goal:** Connect, callback, disconnect, and status badge for QuickBooks
sandbox, fully isolated from the live Streamlit QB integration.

**Checklist**
- [ ] `qbo/views.py`:
  - `connect` (`GET`): `QBOAuth.get_authorization_url()`; redirect to Intuit
  - `callback` (`GET ?code=...&realmId=...`): `QBOAuth.exchange_code()`;
    store tokens via `dm.set_qbo_tokens()`; redirect → `/qbo/connect/`
    with success toast
  - `disconnect` (`POST`): `QBOAuth.disconnect()`; clear tokens; redirect
  - `status` (HTMX partial `GET`): returns connected/disconnected DaisyUI
    badge based on `QBOAuth.is_connected()`
- [ ] Env vars: `QBO_CLIENT_ID`, `QBO_CLIENT_SECRET`, `QBO_REDIRECT_URI`
      (sandbox values only during migration), `QBO_ENVIRONMENT=sandbox`
- [ ] `QBO_REDIRECT_URI` for the Django service registered in Intuit
      Developer portal as a **separate** sandbox app (not the app used by
      Streamlit)
- [ ] Tokens stored only in test DB `qbo_tokens` row
- [ ] Role guard: `Admin` only for connect/disconnect; status badge visible
      to `Admin` + `Accounting`

**Tests (`web/tests/test_qbo.py`)**
- [ ] `test_connect_redirects_to_intuit`: GET `/qbo/connect/`; assert 302
      to `intuit.com` authorization URL
- [ ] `test_callback_stores_tokens`: mock `QBOAuth.exchange_code()`; GET
      `/qbo/callback/?code=x&realmId=y`; assert `dm.get_qbo_tokens()` has
      `access_token`
- [ ] `test_disconnect_clears_tokens`: mock `QBOAuth.disconnect()`; POST
      `/qbo/disconnect/`; assert tokens cleared
- [ ] `test_status_badge_connected` / `test_status_badge_disconnected`
- [ ] `test_qbo_role_accounting_blocked_connect`: Accounting → 403 for
      connect/disconnect; 200 for status badge

**Streamlit comparison**
- Verify the sandbox QB connect flow in Django produces a valid token the
  same way the Streamlit accounting dashboard does.

**Done when:** Admin completes Intuit OAuth flow; status badge shows
"Connected"; disconnect clears tokens; Streamlit's live QB is untouched;
tests pass.

---

### Phase 9 — Accounting Part 1: Review, QB Validate/Create/Balance Sync

**Goal:** Accounting invoice review panel; validate, create, and sync
invoices with QuickBooks sandbox.

**Checklist**
- [ ] `accounting/views/review.py`: paginated invoice list (all
      post-approved statuses); expand row → HTMX detail partial
- [ ] `accounting/views/qb_import.py`:
  - "Validate" per invoice: `qbo_invoices.validate_for_qbo(ci, dm, client)`;
    show error list inline or ✓ badge
  - "Create in QB" (POST): `qbo_invoices.create_invoice()`; update
    `qbo_invoice_id` in DB; HTMX refreshes row
  - "Sync balances" (POST): `qbo_sync.sync_balances(dm, client)`; updates
    `paid` / `qbo_balance`; HTMX refreshes table rows
- [ ] QB connect status badge in sidebar (HTMX partial from Phase 8)
- [ ] Role guard: `Accounting` + `Admin`

**Tests (`web/tests/test_accounting.py`)**
- [ ] `test_review_loads_approved_invoices`: GET `/accounting/review/`; assert
      correct invoices shown
- [ ] `test_validate_ok_invoice`: mock `validate_for_qbo` returning `[]`;
      assert ✓ badge in response
- [ ] `test_validate_error_invoice`: mock returning `["Missing QB number"]`;
      assert error shown inline
- [ ] `test_create_in_qb`: mock `create_invoice` returning
      `{"Id": "999"}`; POST create; assert `qbo_invoice_id` updated in DB
- [ ] `test_sync_balances_marks_paid`: mock `sync_balances` updating
      `paid=True`; assert row shows paid status
- [ ] `test_accounting_role_lead_blocked`

**Streamlit comparison**
- Open Streamlit accounting dashboard against same test DB.
- Validate the same invoice in both apps; assert validation errors (or
  success) are identical.
- After creating in QB via Django, verify Streamlit shows the same
  `qbo_invoice_id`.

**Done when:** Validate, create, and sync all work against QB sandbox; DB
state updated correctly; tests pass.

---

### Phase 10 — Accounting Part 2: Client Email Compose/Download

**Goal:** Compose a pre-filled .eml email with the client invoice PDF
attached, ready for download and manual dispatch from Outlook.

**Checklist**
- [ ] `accounting/views/email_client.py`: `GET /accounting/email/` → invoice
      selector with client/date filter; HTMX partial loads compose form for
      selected invoice
- [ ] Compose form: pre-fills To (from `dm.get_client_emails()`), Subject,
      Body; editable before download
- [ ] "Preview .eml" HTMX GET: renders message body in a read-only panel
- [ ] "Download .eml": calls `_build_eml(invoice, pdf_bytes, to, subject, body)`;
      returns `HttpResponse` with `Content-Type: message/rfc822` and
      `Content-Disposition: attachment`
- [ ] Invoice PDF bytes from `generate_pdf(ci_dict)` or Supabase Storage
      (cached 1 h)
- [ ] Role guard: `Accounting` + `Admin`

**Tests (`web/tests/test_accounting.py`)**
- [ ] `test_eml_download_has_pdf_attachment`: POST download; parse returned
      .eml bytes; assert PDF attachment present and non-empty
- [ ] `test_eml_to_field_matches_client_email`: assert `To:` header = client
      email from `dm.get_client_emails()`
- [ ] `test_eml_subject_contains_invoice_number`: assert Subject includes QB
      invoice number
- [ ] `test_email_role_viewer_blocked`

**Streamlit comparison**
- Download .eml from Streamlit accounting tab for same invoice.
- Compare Django .eml: To, Subject, PDF attachment byte size must match
  (body text may differ in formatting).

**Done when:** .eml downloads with PDF attached; To/Subject pre-filled
correctly; tests pass; `ALERT_EMAILS_ENABLED=false` confirmed throughout.

---

### Phase 11 — BOL Dashboard

**Goal:** Full BOL lifecycle with automatic inbox refresh and inline PDF viewer.

**Checklist**
- [ ] `BolRecord` unmanaged model
- [ ] `bol/views.py`: four-section page — inbox, pending_checkin, bol_inspection,
      printed — each backed by an HTMX partial
- [ ] Auto-refresh: `hx-trigger="every 15s"` on `#bol-inbox` partial (replaces
      `@st.fragment(run_every="15s")`)
- [ ] Inline PDF viewer: `<iframe src="/bol/<id>/pdf/">` using the same
      Supabase Storage pattern as Phase 5
- [ ] Status-advance buttons: `POST /bol/<id>/advance/` → update status;
      HTMX refreshes inbox + destination section
- [ ] Delete: `POST /bol/<id>/delete/` with `hx-confirm`
- [ ] "Print": `<a href="/bol/<id>/pdf/" target="_blank">` (browser prints
      via Ctrl+P)
- [ ] DaisyUI toast on new check-in (replaces Windows `plyer` toast)
- [ ] Auto-transition checked_in → bol_inspection after 30 s: implement as a
      flag checked on each inbox refresh rather than a background thread
- [ ] Role guard: `Admin` + `Lead`

**Tests (`web/tests/test_bol.py`)**
- [ ] `test_bol_loads_all_sections`: seed three BOL records at different
      statuses; GET `/bol/`; assert all sections present
- [ ] `test_bol_advance_to_pending_checkin`: POST advance; assert status updated
- [ ] `test_bol_inbox_partial`: GET inbox partial; assert only inbox BOLs
- [ ] `test_bol_auto_transition_30s`: seed checked_in record with
      `updated_at` > 31 s ago; GET inbox partial; assert status now
      `bol_inspection`
- [ ] `test_bol_role_accounting_blocked`

**Streamlit comparison**
- Run Streamlit BOL dashboard against same test DB.
- Verify BOL counts per section match; advance one record in Django; confirm
  Streamlit shows the updated status.

**Done when:** Auto-refresh works; all four stages advance correctly; PDF
opens in iframe; tests pass.

---

### Phase 12 — Worker Form + Operation Photos

**Goal:** Operator submission form with photo upload to Supabase Storage;
admin operation photos gallery.

**Checklist**
- [ ] Supabase Storage bucket `operator-photos` created on test project
      (manual, one-time)
- [ ] `workers/views.py`:
  - `GET /workers/form/`: renders form
  - `POST /workers/form/`: validates; saves submission to Supabase
    `operator_submissions` table (or `data/operator_submissions.json`
    via DataManager); uploads photos to `operator-photos` bucket; HTMX
    swaps form with DaisyUI success toast
- [ ] Form fields: lot number (required), notes (optional), photos
      (multi-file; JPEG/PNG only; max 10 MB each)
- [ ] `workers/views.py` admin photos gallery: `GET /workers/photos/`;
      paginates submissions; each row shows lot number, timestamp, thumbnail
      grid; "Download all" returns ZIP
- [ ] Role guard: `Operator` only for form; `Admin` only for gallery

**Tests (`web/tests/test_workers.py`)**
- [ ] `test_form_submit_saves_submission`: POST form with lot number + notes
      (no photos); assert record saved to DataManager
- [ ] `test_form_submit_uploads_photo`: POST with mock photo file; assert
      Supabase Storage upload called with correct bucket
- [ ] `test_form_success_toast`: assert HTMX response contains toast HTML
- [ ] `test_gallery_loads_submissions`: seed two submissions; GET
      `/workers/photos/`; assert both shown
- [ ] `test_form_role_admin_blocked_form` / `test_gallery_role_operator_blocked`

**Streamlit comparison**
- Submit via Streamlit worker form; confirm record appears in both Streamlit
  admin dashboard photos gallery and Django gallery.

**Done when:** Form submits; photos stored in Supabase; gallery shows
submissions; tests pass.

---

### Phase 13 — Lead Dashboard + Account Management

**Goal:** Read-only summary stats, filterable invoice report, rate card view,
and Lead-managed account administration.

**Checklist**
- [ ] `reports/views.py`: revenue by client, counts by status, outstanding
      balance — computed from `dm.get_client_invoices()`
- [ ] Summary: DaisyUI stat cards
- [ ] Reports table: client, date range, status filters; HTMX partial
      refresh; server-side pagination
- [ ] Rate card read-only view: reuses `ratecards/editor.html` template with
      all inputs set `disabled`; no save buttons
- [ ] `core/views.py` account management (`GET/POST /accounts/`):
  - List all `auth_user` rows with group
  - Create user (username + initial password + role)
  - Edit role / active status
  - Reset password (generates a temporary password shown once)
  - Deactivate (sets `is_active=False`)
- [ ] Role guard: `Lead` + `Admin` for reports/rate card; `Lead` **only**
      for account management

**Tests (`web/tests/test_reports.py` + `web/tests/test_core.py`)**
- [ ] `test_summary_counts_match_fixture`: compare stat card numbers against
      fixture data
- [ ] `test_report_filter_by_client`: assert filtered rows correct
- [ ] `test_rate_card_readonly`: assert no `<input>` or `<button>` with save
      action present in Lead's rate card view
- [ ] `test_account_create_user`: POST create; assert `auth_user` created
      with correct group
- [ ] `test_account_reset_password`: POST reset; assert user can log in with
      new password
- [ ] `test_account_lead_only`: Admin → 403 on `/accounts/`
- [ ] `test_reports_role_operator_blocked`

**Streamlit comparison**
- Run Streamlit lead dashboard; compare summary counts and report rows
  against Django for same test DB records.

**Done when:** Summary, reports, and rate card view load correctly; Lead can
create and reset user accounts; Admin cannot access account management; tests
pass.

---

### Phase 14 — Export Tab (Pending Decision — Ask Before Starting)

> **STOP:** Before starting this phase, confirm whether the Export tab is
> still required. The accounting dashboard in Streamlit also contains QB CSV
> export functionality. If the two overlap, one may be dropped.

**Goal (if kept):** Select invoices, preview and download QB CSV, view batch
history, undo.

**Checklist**
- [ ] `export/views.py`: `GET /export/` → paginated list of exportable
      invoices (not `quickbooks_exported`, not in final states)
- [ ] Checkbox table; client/date filters via HTMX; filter state in URL
- [ ] "Preview CSV" HTMX POST → renders CSV content in `<pre>` partial
- [ ] "Export" POST → `csv_exporter.generate_csv()`; records batch;
      marks invoices; returns CSV attachment
- [ ] Export history table (last 20 batches); "Undo" button per row
- [ ] "Undo" POST → `dm.undo_export_batch(id)`; HTMX refreshes history +
      invoice table
- [ ] Error display inline (validation errors from `generate_csv`)
- [ ] Role guard: `Admin` + `Accounting`

**Tests (`web/tests/test_export.py`)**
- [ ] `test_export_csv_valid`: select two fixture invoices; POST export;
      assert CSV columns match expected QB format; assert totals correct
- [ ] `test_export_csv_marks_exported`: after export; assert
      `quickbooks_exported=True` for each invoice
- [ ] `test_export_validation_error`: attempt export of invoice with missing
      QB number; assert error shown; no batch recorded
- [ ] `test_undo_export`: POST undo; assert `quickbooks_exported` reverted
- [ ] `test_export_csv_matches_streamlit`: run `generate_csv` with same
      invoice IDs in both contexts; assert CSV content identical
- [ ] `test_export_role_lead_blocked`

**Streamlit comparison**
- Export same invoices from Streamlit Export tab.
- Assert Django CSV and Streamlit CSV are byte-for-byte identical (or
  identical after line sort to account for order differences).

**Done when:** Export, preview, and undo all work; CSV matches Streamlit
output exactly; tests pass.

---

### Phase 15 — Invoice Intake (Manual PDF Upload + Alert Manager)

**Goal:** Admin can upload a provider PDF to start the intake pipeline;
AlertManager fires for real on the test deployment (gated by env var).

**Checklist**
- [ ] `intake/views.py`: `GET /intake/upload/` → upload form
- [ ] `POST /intake/upload/`: accept PDF file; validate type/size; save to
      `pdfs/` temp path + upload to Supabase Storage `unprocessed-invoices`;
      call `email_pipeline.attachment_handler.process_pdf_from_path()`;
      display result (created provider invoice ID or error)
- [ ] `process_pdf_from_path` currently returns `parsed = {}`; display
      partial parse result with a warning "parsing not yet implemented — review
      and complete manually"
- [ ] On success, redirect to approve form for the new provider invoice
- [ ] Enable `AlertManager` test: set `ALERT_EMAILS_ENABLED=true` on the
      Render test deployment; upload a PDF; verify admin receives the
      "new invoice received" MS Graph alert
- [ ] Disable `ALERT_EMAILS_ENABLED` again after test; leave as `false` by
      default
- [ ] Role guard: `Admin` only

**Tests (`web/tests/test_intake.py`)**
- [ ] `test_upload_creates_provider_invoice`: POST PDF file; assert
      `dm.get_provider_invoices()` has new record
- [ ] `test_upload_invalid_file_type`: POST a `.txt` file; assert 400 error
- [ ] `test_upload_calls_attachment_handler`: mock
      `attachment_handler.process_pdf_from_path`; assert called with correct
      path and email_log_id
- [ ] `test_upload_role_accounting_blocked`

**Streamlit comparison**
- Upload same PDF via Streamlit admin Upload/Review tab.
- Compare resulting provider invoice record (ID, provider name, status)
  against Django intake result.

**Done when:** PDF upload creates a provider invoice; Supabase Storage
contains the file; intake alert fires when enabled; tests pass.

---

### Phase 16 — Reconciliation + Background Jobs

**Goal:** Stuck-invoice reconciliation runs on a schedule; Render cron
replaces the never-running APScheduler.

**Checklist**
- [ ] Management command `python manage.py check_stuck_invoices`: wraps
      `scheduler.reconciliation.check_stuck_invoices(dm, alert_manager)`;
      exits 0 on success
- [ ] Add Render cron job in `render.yaml`: runs
      `python web/manage.py check_stuck_invoices` daily
- [ ] `ALERT_EMAILS_ENABLED` gate: command respects the env var
- [ ] `scheduler/supabase_sync.py` assessment: with Django writing directly
      to Supabase, the cold-storage sync may be redundant.
      **Decision required (see Open Questions #4).**
- [ ] Remove `APScheduler` from `requirements-django.txt` (not used)
- [ ] Remove `plyer` from `requirements-django.txt` (Linux; replaced by
      HTMX toast in Phase 11)

**Tests (`web/tests/test_core.py`)**
- [ ] `test_check_stuck_invoices_command`: seed invoice with
      `updated_at` > 25 h ago; run command via `call_command`; assert
      `AlertManager.invoice_stuck` called (mocked)
- [ ] `test_command_respects_alert_flag`: set `ALERT_EMAILS_ENABLED=false`;
      run command; assert `AlertManager` not called

**Streamlit comparison**
- Not applicable (scheduler; no Streamlit equivalent).

**Done when:** Management command runs clean; Render cron entry in YAML;
all tests pass.

---

### Phase 17 — Full Smoke Test on Render

**Goal:** End-to-end verification of every workflow on the Render test
deployment against the test DB, before switching production traffic.

**Checklist (manual tester + automated)**
- [ ] All Phase 1–16 "done when" criteria re-verified against Render URL
- [ ] Run `web/tests/fixtures/seed_test_data.py` against test DB; confirm
      all seed records present
- [ ] Run full pytest suite against Render service (`BASE_URL` env var)
- [ ] Manual walkthrough (each role, each workflow):
  - Admin: login → pipeline board → approve invoice (recalculate charges, compare to Streamlit) → approve → processed invoices
  - Admin: upload PDF → partial parse warning → manual approve
  - Admin: rate card edit → verify recalc updates
  - Admin: QB connect → sandbox → verify token stored → disconnect
  - Accounting: review → validate → create in QB sandbox → sync balance → download .eml
  - Export (if kept): select invoices → preview CSV → export → undo
  - BOL: add record → inbox → advance to checkin → inspection → printed → verify 15 s refresh
  - Operator: submit form with photo → verify in admin gallery
  - Lead: summary counts match; filter report; view rate card; create/reset user account
  - Viewer: login → verify only allowed pages accessible
- [ ] Charge totals across all workflows verified against Streamlit on same
      test records
- [ ] Confirm `ALERT_EMAILS_ENABLED=false` throughout; no emails sent
- [ ] Confirm no `public.*` schema changes in test DB (check Supabase Studio)
- [ ] Performance: pipeline board < 2 s; approve form with recalc < 1 s

**Done when:** All manual steps pass; full pytest suite green; no DB schema
mutations; Render service stable for 48 h.

---

### Phase 18 — Final Switchover

**Goal:** Cut live traffic to Django; Streamlit kept as read-only standby.

**Pre-switchover checklist (complete before any DNS/routing changes)**
- [ ] All Phase 17 criteria met
- [ ] **Database backup:** take a full Supabase production DB backup (pg_dump
      or Supabase dashboard backup). Save backup reference. Do not proceed
      without a confirmed backup.
- [ ] **Rollback procedure (written, agreed before proceeding):**
  1. Stop the Django Render service (set deploy to suspended).
  2. Re-enable the Streamlit Render service (un-suspend `inco-staff-portal`).
  3. Verify Streamlit is serving traffic.
  4. Restore DB from backup if data was corrupted (Supabase restore).
  5. Notify team. Expected rollback time: < 5 minutes.
- [ ] **Single-writer rule:** From switchover start until Django is confirmed
      stable, only Django writes data and refreshes QB tokens. Shut down or
      suspend the Streamlit service *before* Django goes live. Never run both
      services writing to the same `qbo_tokens` row simultaneously; whichever
      service refreshes the token last wins, and the other service's token
      becomes invalid, causing silent QB failures.
- [ ] Run `create_django_users` against the **production** DB to seed
      `auth_user` from `staff_users`
- [ ] Run `python manage.py migrate` against the production DB (creates
      `staff.*` Django tables only; `public.*` untouched — confirm in logs)
- [ ] **QuickBooks production redirect URI:**
  1. Log into Intuit Developer portal.
  2. In the production QB app, add the Django service URL as an allowed
     redirect URI (e.g. `https://inco-django-portal.onrender.com/qbo/callback/`).
  3. Keep the Streamlit redirect URI listed — removing it breaks the
     Streamlit app before Django is confirmed live.
  4. Update Django service env vars: `QBO_CLIENT_ID`, `QBO_CLIENT_SECRET`
     (production keys), `QBO_REDIRECT_URI` (Django production URL),
     `QBO_ENVIRONMENT=production`.
  5. Admin reconnects QB in the Django app after switchover.
- [ ] Update any incogrp.com login link to point to the Django URL
- [ ] Merge `django-migration` → `main`
- [ ] On Render: suspend `inco-staff-portal` (Streamlit); promote Django
      service to serve traffic (or swap custom domain)
- [ ] Verify production: login (all roles), pipeline board, charge
      recalculation, QB connect, export CSV, BOL refresh
- [ ] Confirm `ALERT_EMAILS_ENABLED=true` on the production Django service
- [ ] Remove Streamlit redirect URI from Intuit Developer portal after 2-week
      standby period
- [ ] Decommission Streamlit Render service after 2-week standby

**Done when:** Live URL serves Django; all workflows confirmed by a human
tester on production data; Streamlit service suspended (not deleted) for
2-week rollback window; backup reference documented; rollback procedure
tested in dry run.

---

## 9. Status / Handoff Notes

> Update this section at the end of every session.

**2026-12-15 — Rev 1:** Initial plan authored; inventory complete.

**2026-12-16 — Rev 2:** Full code audit completed. Safety rules added.
Correct roles confirmed (`admin`, `accounting`, `lead`, `operator`; added
`viewer`). Streamlit-dependent files audited. Local file I/O inventoried.
Features inventory completed; unimplemented features assigned to phases or
flagged "not migrating." Phase order rewritten per instructions (18 phases).
Every phase now has automated tests, role check, and Streamlit comparison
requirement. Switchover expanded with backup, rollback procedure, QB redirect
URI steps, and single-writer rule.

No code has been written. All phases are `[ ] pending`.

**Next session:** Begin Phase 1 — but first, answer the Open Questions below
so decisions are locked before coding starts.

**Known risks:**
- `data_manager.py` local JSON fallback: on Render, `USE_SUPABASE=true` must
  be set or the DataManager will silently write to ephemeral local files and
  lose data on redeploy.
- `stamp_pdf.py` font detection uses Windows paths first. On Render (Linux),
  it falls back to DejaVu Mono. Confirm Phase 5 font test before approving.
- `client_invoice_counters.json` holds sequential invoice numbers. If this
  file is lost on Render and the Supabase-backed copy is not up to date,
  invoice numbers could reset or duplicate. Verify the Supabase sync for
  this file is working before Phase 4.
- `export_batches` stores full CSV text in a Supabase JSON column. For large
  batches this may hit column size limits. Investigate during Phase 14.
- The QB production token refresh race condition (single-writer rule in Phase
  18) is the highest-risk moment of the entire migration.

---

## 10. Open Questions

Answers required before Phase 1 coding begins.

1. **Roles:** The code contains four roles: `admin`, `accounting`, `lead`,
   `operator`. No `warehouse` role was found anywhere. Is `operator` the same
   as the warehouse role you had in mind, or is `warehouse` a separate new
   role that should be added?

2. **Export Tab (Phase 14):** The Streamlit app has QB CSV export in the
   admin dashboard. The accounting dashboard also has export functionality.
   Should Phase 14 (Export Tab) be built as a standalone page, merged into
   the accounting dashboard, or dropped entirely? This determines whether
   Phase 14 proceeds as written or is removed.

3. **Email ingestion / Claude parsing (listed as "not migrating"):** The
   email pipeline (`email_pipeline/attachment_handler.py`) has
   `parsed = {}` — no extraction logic. The `parsing/` directory is empty.
   The Anthropic API key is configured but unused. Should we:
   a. Implement Claude vision–based PDF extraction in a future phase (after
      Phase 18)?
   b. Leave the stub as-is and rely on manual form entry?
   c. Build a simple manual "enter invoice details" form in Phase 15 instead?

4. **Cold-storage sync (`scheduler/supabase_sync.py`):** This script pushes
   local JSON invoices to a Supabase `cold_storage_invoices` table. After the
   Django migration, Django reads/writes Supabase directly. Is the
   `cold_storage_invoices` table still needed, or can the sync be retired?

5. **Test Supabase project:** Has a test Supabase project (separate from
   production) already been created with the same schema? If not, Phase 1
   cannot start until one exists. Confirm the test project URL/ref before
   the first coding session.
