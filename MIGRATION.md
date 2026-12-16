# INCO Invoice Automation — Django Migration Plan

**Branch:** `django-migration`
**Django project root:** `web/`
**Live Streamlit app:** untouched on `main` throughout all phases
**Last updated:** 2026-12-16 (rev 5 — export review removed, cold_storage analysis, status values, .env isolation, logging, kiosk tables, staff schema)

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
    ├── test_reports.py
    └── test_qbo.py
```

> **Business logic is never copied.** `invoice_logic/`, `data_manager.py`,
> and `integrations/` are imported directly from the repo root.
> `web/config/settings/base.py` inserts the repo root into `sys.path`;
> the Render service sets `PYTHONPATH` to the repo root.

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
| **Accounting → Invoice Review** | accounting | `/accounting/review/` | `accounting.views.review` | detail panel |
| **Accounting → Import to QB** | accounting | `/accounting/qb-import/` | `accounting.views.qb_import` | validation row |
| **Accounting → Email Clients** | accounting | `/accounting/email/` | `accounting.views.email_client` | .eml preview |
| **Accounting → Export to QB CSV** | admin, accounting | `/export/` | `export.views` | `invoice_table_rows.html`, CSV preview |
| **Lead → Summary + Reports** | lead, admin | `/reports/` | `reports.views` | filter result rows |
| **Lead → Account Management** | lead | `/accounts/` | `core.views.accounts` | user row |
| **BOL Dashboard** | admin, lead | `/bol/` | `bol.views` | BOL section partials (poll 15 s) |
| **QBO Connect** | admin | `/qbo/connect/` | `qbo.views.connect` | status badge |
| **QBO Callback** | — | `/qbo/callback/` | `qbo.views.callback` | — (redirect) |
| **QBO Disconnect** | admin | `/qbo/disconnect/` | `qbo.views.disconnect` | — (POST) |

> **Worker Form and Operation Photos** are deferred. See the Deferred
> section at the end of this document.

---

## 3. Decisions & Conventions

### Dev Database

The development and test database is Supabase project **"Inco Dev"**
(ref `lnlwtuelhggnurskkhdj`). This is the only database used during all
phases before the final switchover. Never connect to the production project
during migration.

Django connects to Inco Dev via `DATABASE_URL` (direct psycopg2 connection)
only. The Supabase anon key has no access to Inco Dev. Do not use the anon
key or the Supabase REST API from Django views. `DataManager` continues to
use the service-role REST API for its own write path (business-logic sync),
but all Django ORM queries go through `DATABASE_URL`.

**Startup guard** — `config/settings/base.py` raises `ImproperlyConfigured`
at startup if any of the following checks fail:

| Check | Rule |
|---|---|
| `DATABASE_URL` set and contains project ref | `lnlwtuelhggnurskkhdj` appears in the URL |
| `SUPABASE_URL` set and contains project ref | `lnlwtuelhggnurskkhdj` appears in the URL |
| `SUPABASE_SERVICE_ROLE_KEY` set and non-empty | Required by `DataManager` for its write path |

This prevents any accidental connection to the production Supabase project
during development or test deployments.

---

### `web/.env` Isolation

Django loads **only** `web/.env`. It never reads the root `.env`.

**Why this matters:** `data_manager.py` imports from `config.py` at module
level, and `config.py` calls `load_dotenv()` at import time. This means
importing `DataManager` inside Django would silently load the root `.env`
(containing production credentials) unless Django loads `web/.env` first.

**Fix:** `config/settings/base.py` calls
`load_dotenv(Path(__file__).parents[2] / ".env", override=True)` as the
first statement — before any import that chains to `config.py`. Because
Python's `load_dotenv(override=True)` sets vars in `os.environ` before
`config.py` runs its own `load_dotenv()` (which does NOT override), the
`web/.env` values always win.

`web/.env` is git-ignored. It must contain at minimum:

```
DATABASE_URL=postgresql://...lnlwtuelhggnurskkhdj...
SUPABASE_URL=https://lnlwtuelhggnurskkhdj.supabase.co
SUPABASE_SERVICE_ROLE_KEY=<service role key for Inco Dev>
DJANGO_SECRET_KEY=<random 50-char string>
QBO_CLIENT_ID=<sandbox>
QBO_CLIENT_SECRET=<sandbox>
QBO_REDIRECT_URI=http://localhost:8000/qbo/callback/
QBO_ENVIRONMENT=sandbox
MS_CLIENT_ID=<for AlertManager>
MS_CLIENT_SECRET=<for AlertManager>
MS_TENANT_ID=<for AlertManager>
ADMIN_EMAIL=<admin email>
WORKER_EMAIL=<worker email>
ALERT_EMAILS_ENABLED=false
USE_SUPABASE=true
```

Variables NOT in `web/.env` (Streamlit-only; Django never needs them):
`ANTHROPIC_API_KEY`, `CLAUDE_MODEL`, `SECRET_KEY` (Streamlit token signing),
`LOGIN_URL`.

---

### Staff Schema Must Never Be Exposed via Supabase API

The `staff` schema (created in Phase 1) holds Django auth tables and
`staff.qbo_token` (QuickBooks tokens). It must **never** be added to
Supabase's exposed schema list (Settings → API → Exposed Schemas). Doing
so would make QB tokens queryable via the REST API.

The `website` schema (which holds `website.staff_users`) is already exposed
and must remain so for the Streamlit app. Leave it as-is.

The `logs` schema is discussed below.

---

### Logging

**Current situation:** `utils/supabase_log_handler.py` sends ERROR-level logs
to `logs.invoice_logger` via Supabase PostgREST with a `Content-Profile: logs`
header. The `logs` schema is not exposed in Inco Dev's API settings, so every
write returns HTTP 406. The handler has a circuit breaker: it disables itself
after 3 consecutive failures, so it is benign but completely non-functional.

**Django logging plan:**

1. Django does **not** use `supabase_log_handler.py`. Do not import it.
2. All Django application logs go to stdout via Python's standard `logging`
   module. Render captures stdout and makes it searchable in the dashboard.
3. For structured audit logging (invoice state changes, QB operations),
   create a new managed table `staff.invoice_audit_log` in Phase 1 and
   write to it via Django ORM. This keeps sensitive operational logs inside
   the `staff` schema, inaccessible via Supabase's API.
4. Do **not** expose the `logs` schema to fix the 406 — it's not needed
   by Django and adding it widens the API surface.

`staff.invoice_audit_log` columns: `id` (bigserial PK), `created_at`
(timestamptz), `actor` (username), `action` (text), `entity_type` (text),
`entity_id` (text), `detail` (jsonb).

---

### Invoice Status Values

Confirmed from code and production data:

| Status | Found in | Meaning |
|---|---|---|
| `to_be_received` | Data only (not in code) | Invoice created; awaiting physical arrival |
| `received` | `status_badge.py` | Physical shipment received |
| `parsed` | `status_badge.py` | Provider PDF parsed |
| `pending_review` | `status_badge.py` | Awaiting admin review |
| `pending_worker` | `status_badge.py` | Waiting on worker form submission |
| `ready_to_invoice` | Code + `status_badge.py` | Transitional: set by "Return to Admin"; triggers re-review |
| `invoiced` | Code | Invoice approved; ready to export |
| `exported_to_qb` | Code | Exported to QuickBooks CSV |
| `error` | `status_badge.py` | Processing error |

**Confirmed absent as status values:** `draft`, `approved` are never written anywhere in the codebase. `emailed` and `paid` are **boolean fields** on the invoice dict, not status strings. Do not use them as pipeline statuses.

The Phase 5 Approve action sets `status = 'invoiced'`. The Phase 13 Export tab filters on `status == 'invoiced'` (and optionally `ready_for_export == True`). The Phase 3 pipeline board groups invoices by all statuses in the table above.

---

### `cold_storage_invoices` Discrepancy Analysis

**Keep `supabase_sync.py` and `cold_storage_invoices` as-is.** Do not retire or modify them. Never use `cold_storage_invoices` for paid amounts or account balances.

**Why 35 paid invoices show as unpaid in `cold_storage_invoices`:**
- `paid = True` is set on local records by `qbo_sync.sync_balances()`.
- If `sync_balances()` ran *after* the last cold_storage sync, the updated `paid` flag was never pushed to `cold_storage_invoices`.
- Additionally, the "newer-remote" timestamp guard in `supabase_sync._sync_one()` blocks writes if `cold_storage.updated_at > local.updated_at`, preventing subsequent syncs that would carry the `paid=True` update.
- `patch_invoice_paid()` exists to push payment status explicitly but may not be called consistently after every payment event.

**Why 134 status values differ:**
- Sync only triggers for invoices that have reached a "processed" stage (needs `ready_for_export`, `ready_to_email`, `quickbooks_exported`, `emailed`, or `paid` flag). Earlier-stage status changes don't re-trigger sync.
- The "newer-remote" guard blocks re-syncs for already-synced rows, so `pipeline_status` in cold storage is a point-in-time snapshot.
- `cold_storage_invoices` is intentionally a snapshot, not a live mirror.

**Rule:** `cold_storage_invoices` is a reporting-only snapshot. Never query it for `paid`, `qbo_balance`, or `total` for accounting or financial purposes. Only runs when `RENDER == "true"` (production env); does not run locally.

---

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

3. **Roles and login.** Django uses four roles: `admin`, `accounting`,
   `lead`, and `viewer` (view-only; placeholder for the future worker
   temperature page). Login is by **username only** — no email field on
   the login form. Only the `lead` role can create, edit, and reset
   passwords for other accounts via the account management view.
   The `operator` role exists only in the live Streamlit app and is not
   created or migrated in Django. Do not change anything about the
   `operator` role in the Streamlit app.

4. **No real emails during migration.** Django's email backend is set to
   `django.core.mail.backends.console.EmailBackend` in both `dev.py` and
   `prod.py` for the test deployment. Any code path that fires `AlertManager`
   (MS Graph) is controlled by `ALERT_EMAILS_ENABLED` (default `false`).
   Set `true` only on the final production service. The `.eml` file download
   (accounting workflow) generates a file for local Outlook use and never
   sends directly — no change needed there.

5. **QuickBooks: sandbox only during migration.** The Django service uses
   sandbox credentials only: `QBO_CLIENT_ID`, `QBO_CLIENT_SECRET`,
   `QBO_REDIRECT_URI`, `QBO_ENVIRONMENT=sandbox`. QB tokens exchanged by
   the Django service are stored only in the test database. The production
   QB credentials and production `qbo_tokens` row are never touched during
   migration.

6. **Never print or commit secrets.** Documents, logs, and code contain only
   environment variable *names*. Secret *values* go into Render's environment
   variable panel or a local `.env.django` file that is git-ignored.
   `.env.django` is added to `.gitignore` in Phase 1.

---

### Database & LegacyRouter

**Actual table schemas (confirmed from code and dev DB):**

| Supabase table | Schema | Structure | Note |
|---|---|---|---|
| `pipeline_client_invoices` | `public` | `(local_id TEXT PK, data JSONB, updated_at TIMESTAMPTZ)` | JSONB key-value store; one special row `local_id = '__clients__'` holds a client-data backup blob — **exclude from every invoice query** |
| `pipeline_provider_invoices` | `public` | `(local_id TEXT PK, data JSONB, updated_at TIMESTAMPTZ)` | Same JSONB pattern |
| `bol_records` | `public` | Relational or JSONB (confirm on dev DB) | Kiosk writes `status`, `checkin_at`, `checkin_notified` here |
| `staff_users` | `website` | `(username, password_hash, salt, role)` | Read-only from Django; not used for auth |
| `client_registry` | `public` | Relational (confirm on dev DB) | Client metadata |

The `pipeline_*` tables use a JSONB envelope pattern. Each invoice's fields
(`client_name`, `status`, `total`, etc.) live inside the `data` JSONB column,
not as dedicated columns. Django ORM accesses these with JSONB lookups
(`data__status='draft'`). See Section 7 for model details.

**The `__clients__` row:** `pipeline_client_invoices` has a row with
`local_id = '__clients__'` that stores a full JSON snapshot of all client
configuration data (rates, addresses, emails, etc.). It is not an invoice.
Every Django ORM query and every DataManager `get_client_invoices()` call
already filters it out. Django models must enforce this via a custom default
manager (see Section 7).

**QB tokens:** There is no Supabase table for QB tokens. The Streamlit app
stores them only in `data/qbo_tokens.json` (ephemeral on Render, lost on
each redeploy). Django will persist tokens in a new managed table
`staff.qbo_token` (created by Django migration, lives in the `staff` schema,
does not conflict with any existing table). See Phase 8.

- `DataManager` is instantiated once per Django process (module-level
  singleton behind a lock). Must be initialised in Supabase-only mode:
  `USE_SUPABASE=true` env var on Render so it never writes local JSON.
- `DATABASE_ROUTERS = ["config.routers.LegacyRouter"]`

---

### Authentication & Roles

- Django's built-in `django.contrib.auth` for sessions, groups, passwords.
- **Four groups:** `Admin`, `Accounting`, `Lead`, `Viewer`.
  Created by a data migration in Phase 1.
- **Source table:** `website.staff_users` (schema `website`, not `public`).
  Columns: `username`, `password_hash` (salted SHA-256), `salt`, `role`.
  Accessed by the Streamlit app via Supabase REST API (`/rest/v1/staff_users`
  with the `website` schema exposed). Django reads this table once during
  seeding, then ignores it.
- **Password strategy:** Django uses PBKDF2 by default; it cannot reuse the
  SHA-256 hashes from `website.staff_users`. The `create_django_users`
  management command copies `username` and `role` only, then calls
  `user.set_unusable_password()`. Before go-live, Lead uses the account
  management page (`/accounts/`) to set a real password for each user.
  Add "Lead sets passwords for all accounts via `/accounts/`" to the Phase 17
  switchover checklist. The command **skips any user with `role = 'operator'`**.
- Login: username and password only (no email field).
- Role enforcement: `RoleRequiredMixin`, `@role_required` decorator,
  `{% if_role %}` template tag.
- Account management (`/accounts/`): accessible to `Lead` only.
- `Viewer` role currently has no writable pages; it can reach a
  placeholder home page. Future worker temperature page will be gated here.

---

### No Emails During Migration

| Email type | Mechanism | Migration setting |
|---|---|---|
| Django system mail | `EMAIL_BACKEND` | `console.EmailBackend` in dev + test deployment |
| MS Graph admin alerts | `AlertManager` | Disabled via `ALERT_EMAILS_ENABLED=false` |
| Client invoice .eml | File download only | No change; never sends |

Set `ALERT_EMAILS_ENABLED=true` only on the final production service.

---

### QuickBooks Sandbox Isolation

- Django service env vars: `QBO_CLIENT_ID`, `QBO_CLIENT_SECRET`,
  `QBO_REDIRECT_URI`, `QBO_ENVIRONMENT`.
- `QBO_ENVIRONMENT=sandbox` for all pre-switchover deployments.
- The Streamlit app's production `QBO_REDIRECT_URI` is never modified.
  The Django sandbox service registers a *different* redirect URI in the
  Intuit Developer portal.
- QB tokens stored by the Django service go into the `qbo_tokens` row in
  the **test** Supabase DB only.

---

### UI Stack

- **Tailwind CSS** via CDN Play script in dev; Tailwind CLI output in prod.
- **DaisyUI** component classes; light/dark via `data-theme` on `<html>`,
  toggled by `theme-toggle.js`, persisted in `localStorage`.
- **HTMX** for all partial updates. No full-page reload for filter changes,
  row actions, or charge recalculations.
- **PDF preview:** `<iframe src="/invoices/<id>/provider-pdf/">` — a Django
  view streams PDF bytes from Supabase Storage as `application/pdf`.
- **Pagination:** server-side, 50 rows; `hx-push-url` preserves filter
  state in URL query params.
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
# → repo root on path; Django views can do:
#   from invoice_logic.charge_calculator import calculate_charges
#   from data_manager import DataManager
#   from integrations.qbo_auth import QBOAuth
```

Render service sets `PYTHONPATH=/opt/render/project/src` (repo root).

---

### Testing Conventions

Every phase builds on a **shared test fixture**:
- `web/tests/fixtures/seed_test_data.py` — idempotent seed script writing
  a fixed set of records to the test DB (3 clients, 6 invoices at known
  totals, one rate card, two export batches, three BOL records).
- **Charge comparison:** for every phase involving `calculate_charges()`,
  a parametrised pytest calls the function directly with fixture inputs and
  asserts returned totals match expected values to the cent
  (`assert result["total"] == Decimal("123.45")`). The Django view must
  produce the same numbers.
- **Streamlit comparison:** point the local Streamlit app at the test DB,
  load the same seed records, and verify the Django page shows identical
  data. Document any intentional display differences.
- **Role permission tests:** every phase includes at least one test that
  (a) confirms the allowed role gets HTTP 200 and (b) confirms each
  disallowed role gets HTTP 302→`/login/` or HTTP 403.
- Framework: `pytest-django`; marker `@pytest.mark.django_db`.

---

### File Downloads

- CSV export: `HttpResponse` + `Content-Disposition: attachment`.
- PDF download: same, `content_type="application/pdf"`.
- `.eml` download: same, `content_type="message/rfc822"`.

---

### Caching

- PDF generation: Django low-level cache keyed by `ci_id` + field hash;
  1-hour TTL.
- DataManager LRU cache: unchanged inside `data_manager.py`.

---

## 4. Files That Depend on Streamlit

All Streamlit-dependent files are in `streamlit_app/`. **None of the
business-logic modules** (`invoice_logic/`, `data_manager.py`,
`integrations/`, `alerting/`, `utils/`, `scheduler/`, `email_pipeline/`)
import Streamlit. They can be imported by Django views without modification.

The `streamlit_app/` files are **never imported by Django**.

| File | Streamlit usage | Imported by Django? |
|---|---|---|
| `streamlit_app/app_production.py` | `st.set_page_config`, `@st.cache_resource`, `st.query_params`, `st.session_state`, `st.rerun`, `st.sidebar.*` | No — replaced by `config/urls.py` |
| `streamlit_app/app.py` | Same + local dev token store | No |
| `streamlit_app/auth.py` | `st.session_state` for `_auth_role`/`_auth_username` | No — replaced by Django auth |
| `streamlit_app/views/admin_dashboard.py` | `@st.cache_data`, `st.tabs`, `st.form`, `st.download_button`, `st.file_uploader`, `st.session_state` | No |
| `streamlit_app/views/accounting_dashboard.py` | Same pattern | No |
| `streamlit_app/views/lead_dashboard.py` | `st.tabs`, `st.cache_data`, `st.dataframe` | No |
| `streamlit_app/views/worker_form.py` | `st.text_input`, `st.file_uploader`, `st.stop` | No — deferred |
| `streamlit_app/views/bol_dashboard.py` | `@st.fragment(run_every=...)`, `st.session_state`, `st.rerun` | No |
| `streamlit_app/components/invoice_card.py` | `st.write`, `st.columns`, `st.button` | No |
| `streamlit_app/components/status_badge.py` | `st.markdown` | No |

---

## 5. Local File I/O Inventory

| Path | Contents | Current persistence | Django approach |
|---|---|---|---|
| `data/email_intake_log.json` | Email ingestion log | Local + Supabase table | Read/write via `DataManager`; Supabase is source of truth |
| `data/provider_invoices.json` | Provider invoices | Local + Supabase | Same |
| `data/client_invoices.json` | Client invoices | Local + Supabase | Same |
| `data/providers.json` | Provider registry | Local only | Read via `DataManager` |
| `data/rate_card.json` | Default rates | Local + Supabase | Same |
| `data/client_rates.json` | Per-client rate overrides | Local + Supabase | Same |
| `data/client_addresses.json` | Client addresses | Local only | Read via `DataManager` |
| `data/client_emails.json` | Client emails | Local only | Same |
| `data/client_initials.json` | Client initials | Local only | Same |
| `data/client_rfcs.json` | Client RFC tax IDs | Local only | Same |
| `data/client_invoice_counters.json` | Sequential invoice counters | Local + Supabase | Critical: must not reset; Supabase-backed |
| `data/bol_records.json` | BOL records | Local + Supabase | Same |
| `data/export_batches.json` | QB export batch history | Local + Supabase | Same |
| `data/qbo_tokens.json` | QB OAuth tokens | **Local only** (no Supabase table) | Tokens lost on every Render redeploy in Streamlit. Django stores tokens in new managed table `staff.qbo_token` instead; this file is not read by Django |
| `data/client_qb_ids.json` | Client name → QB customer ID | Local + Supabase | Same |
| `data/qbo_cache.json` | QB API response cache | Local only | Ephemeral; acceptable to lose |
| `data/operator_submissions.json` | Operator form submissions | Local only | **Deferred — preserve existing file; do not write to it from Django** |
| `pdfs/` | Received provider PDFs | Supabase Storage `unprocessed-invoices` | Serve from Supabase Storage; local path is temp only |
| `bols/` | BOL PDFs | Supabase Storage | Same |
| `photos/logo_smaller_2.jpg` | INCO Group logo | Local asset file | **Required by `pdf_generator.py`** — must exist on Render; deploy via static file or embed in repo |
| `photos/stamp_without_date.png` | Received stamp template | Local asset file | **Required by `stamp_pdf.py`** — same requirement |
| `photos/<lot>_<ts>/` | Operator-submitted photos | Local only | **Deferred — preserve existing files; do not write to this path from Django** |
| `exports/QB_export_*.csv` | QB CSV export files | Stored in `export_batches.content` field | Return directly as `HttpResponse`; do not write to disk |

> **Kiosk note:** The kiosk writes `status = 'checked_in'`, `checkin_at`,
> and `checkin_notified` directly to rows in `public.bol_records`. It also
> writes independently to `public.pickup_registrations` and
> `public.delivery_registrations`. **None of these three tables are read
> or written anywhere in this codebase.** Django's BOL dashboard (Phase 11)
> reads `bol_records` rows only and must not alter the kiosk's columns or
> workflow. No kiosk table, function, or log is modified during this
> migration.

> **Note on `photos/`:** This directory contains both business-logic assets
> (`logo_smaller_2.jpg`, `stamp_without_date.png`) and operator-submitted
> photos (subdirectories). The assets are needed by Django; the
> operator-submitted subdirectories are deferred. Consider moving the two
> asset files to `static/` or `web/static/` in Phase 5 so they do not
> depend on the ephemeral Render filesystem.

---

## 6. Features Inventory

| Feature | Streamlit status | Django phase | Notes |
|---|---|---|---|
| Login / logout | Implemented | Phase 1 | |
| Role-based routing (4 roles) | Implemented | Phase 1 | `operator` role not in Django |
| Account management UI | Not implemented (script only) | Phase 12 | Lead only |
| Pipeline Board | Implemented | Phase 3 | |
| Invoice approve form + charge recalc | Implemented | Phase 4 | |
| Provider PDF viewer | Implemented | Phase 5 | |
| Client PDF generation + download | Implemented | Phase 5 | |
| Received stamp (`stamp_pdf`) | Implemented | Phase 5 | Font path must work on Linux |
| Processed Invoices table | Implemented | Phase 6 | |
| Rate Card Editor | Implemented | Phase 7 | |
| QB OAuth connect/disconnect | Implemented | Phase 8 | |
| Accounting review panel | Implemented | Phase 9 | |
| QB validate + create invoice | Implemented | Phase 9 | |
| QB balance sync | Implemented | Phase 9 | |
| Client .eml compose + download | Implemented | Phase 10 | |
| BOL Dashboard (all stages) | Implemented | Phase 11 | |
| BOL auto-refresh (15 s) | `@st.fragment` | Phase 11 | HTMX polling |
| Windows BOL toast (`plyer`) | Windows only | Phase 11 | Replaced by DaisyUI toast |
| Lead Dashboard + reports | Implemented | Phase 12 | |
| Rate card read-only view (lead) | Implemented | Phase 12 | |
| QB CSV export tab | Implemented | Phase 13 | **Pending decision — ask before starting** |
| Export history + undo | Implemented | Phase 13 | Same |
| Manual PDF upload (invoice intake) | Implemented in admin tab | Phase 14 | No AI parsing |
| Reconciliation alerts | Utility written, not scheduled | Phase 15 | Render cron job |
| MS Graph admin alerts | Implemented | Phase 15 | Test with `ALERT_EMAILS_ENABLED=true` once |
| **Worker Form** | Implemented | **Deferred** | See Deferred section |
| **Operation Photos gallery** | Implemented | **Deferred** | Depends on Worker Form data |
| Email ingestion pipeline | Stubbed | **Not migrating** | Parsing not implemented |
| `supabase_sync.py` cold-storage | Manual trigger, prod only | **Not migrating** | Kept as reporting snapshot; never use for paid/owed amounts. See cold_storage discrepancy note in Decisions & Conventions. |
| `APScheduler` daemon | Never ran | **Not migrating** | Render cron replaces |
| `o365` package | Unused | **Not migrating** | |
| Anthropic / AI extraction | Key set, code empty | **Removed** | No phase, no future item |
| Public / legal pages | Don't exist | **Not migrating** | Out of scope |
| Webhooks / REST API | Don't exist | **Not migrating** | Out of scope |

---

## 7. Unmanaged Model Cheat-Sheet

The pipeline tables use a **JSONB envelope pattern**: every record is stored
as `{local_id, data, updated_at}` where `data` is the full invoice/record
dict. Invoice fields are accessed via JSONB lookups on the `data` column.

```python
# apps/invoices/models.py

class _ExcludeClientBackupManager(models.Manager):
    """Default manager that always hides the __clients__ backup row."""
    def get_queryset(self):
        return super().get_queryset().exclude(local_id='__clients__')


class ClientInvoicePipeline(models.Model):
    """
    Maps public.pipeline_client_invoices.
    Actual invoice fields live inside the JSONB `data` column.
    Use data__<field> lookups for filtering, e.g.:
        ClientInvoicePipeline.objects.filter(data__status='invoiced')
        ClientInvoicePipeline.objects.filter(data__client_name='ACME')
    The default manager excludes local_id='__clients__' automatically.
    """
    local_id   = models.TextField(primary_key=True)
    data       = models.JSONField()
    updated_at = models.DateTimeField()

    # Convenience read-only properties for use in templates and views
    @property
    def status(self):        return self.data.get('status')
    @property
    def client_name(self):   return self.data.get('client_name')
    @property
    def total(self):         return self.data.get('total')
    @property
    def invoice_date(self):  return self.data.get('invoice_date')
    @property
    def quickbooks_invoice_number(self): return self.data.get('quickbooks_invoice_number')
    @property
    def quickbooks_exported(self): return self.data.get('quickbooks_exported', False)
    @property
    def paid(self):          return self.data.get('paid', False)

    objects = _ExcludeClientBackupManager()
    all_rows = models.Manager()  # escape hatch when __clients__ row is needed

    class Meta:
        managed   = False
        db_table  = '"public"."pipeline_client_invoices"'
        app_label = "legacy"


class ProviderInvoicePipeline(models.Model):
    """Maps public.pipeline_provider_invoices. Same JSONB envelope."""
    local_id   = models.TextField(primary_key=True)
    data       = models.JSONField()
    updated_at = models.DateTimeField()

    class Meta:
        managed   = False
        db_table  = '"public"."pipeline_provider_invoices"'
        app_label = "legacy"


class BolRecord(models.Model):
    """
    Maps public.bol_records. Confirm exact column structure on dev DB.
    The kiosk writes checkin_at / checkin_notified / status here directly.
    Django reads these; it must not alter kiosk-managed columns.
    """
    # TODO: confirm column structure against dev DB in Phase 11
    local_id   = models.TextField(primary_key=True)
    data       = models.JSONField()
    updated_at = models.DateTimeField()

    class Meta:
        managed   = False
        db_table  = '"public"."bol_records"'
        app_label = "legacy"
```

```python
# apps/qbo/models.py  — NEW managed table in staff schema

class QboToken(models.Model):
    """
    Persists QB OAuth tokens across Render redeploys.
    New Django-managed table; lives in the staff schema (not public).
    One row per realm_id; there is typically only one active connection.
    """
    realm_id      = models.TextField(unique=True)
    access_token  = models.TextField()
    refresh_token = models.TextField()
    expires_at    = models.FloatField(help_text="Unix timestamp of access_token expiry")
    updated_at    = models.DateTimeField(auto_now=True)

    class Meta:
        managed  = True          # Django creates and owns this table
        db_table = 'qbo_token'   # created in staff schema via search_path
        app_label = "qbo"
```

> **Why QboToken is managed:** No existing Supabase table stores QB tokens.
> The Streamlit app loses tokens on every Render redeploy. Django solves this
> permanently with `staff.qbo_token`. This is a new table with no conflict.

> **DataManager remains the authoritative write path** for all existing
> pipeline tables. The Django ORM models above are for reads and filtered
> queries inside views. For writes, call `dm.update_client_invoice()` etc.
> as today.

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
working for all four roles; base template rendered; safety rails in place.

**Checklist**
- [ ] Add `.env.django` to `.gitignore`
- [ ] `django-admin startproject config web/` then reorganise into
      `web/config/settings/` split
- [ ] `requirements-django.txt`: `django`, `psycopg2-binary`, `python-dotenv`,
      `whitenoise`, `gunicorn`, `django-htmx`, `pytest-django`
- [ ] `settings/base.py`: `DATABASE_URL` required (fail fast if unset);
      `search_path=staff,public` in `OPTIONS`; `sys.path` shim for repo root;
      `EMAIL_BACKEND = 'django.core.mail.backends.console.EmailBackend'`
- [ ] `settings/dev.py` (`DEBUG=True`) and `settings/prod.py` (`DEBUG=False`,
      WhiteNoise, `SECURE_SSL_REDIRECT=True`)
- [ ] Run `CREATE SCHEMA IF NOT EXISTS staff;` on test DB (manual, one-time)
- [ ] `config/routers.py`: `LegacyRouter`
- [ ] `python manage.py migrate` → confirms only `staff.*` tables created;
      open Supabase Studio and verify `public.client_invoices` is untouched
- [ ] Data migration: create four Groups (`Admin`, `Accounting`, `Lead`,
      `Viewer`)
- [ ] `InvoiceAuditLog` model in `core/models.py` (managed=True; `staff`
      schema via `search_path`; columns: `id` bigserial PK, `created_at`,
      `actor`, `action`, `entity_type`, `entity_id`, `detail` jsonb);
      included in first `python manage.py migrate` run
- [ ] Management command `create_django_users`: connects to the DB via
      `DATABASE_URL`; reads `website.staff_users` (username, role only —
      ignores password_hash/salt); creates `auth_user` rows with group
      assignments; calls `user.set_unusable_password()` (SHA-256 hashes
      cannot be reused by Django's PBKDF2 hasher); skips
      `role = 'operator'`; idempotent
- [ ] **Inco Dev test accounts:** after running `create_django_users`,
      set working passwords for the three pre-existing test accounts:
      `python manage.py changepassword test_admin`,
      `python manage.py changepassword test_accounting`,
      `python manage.py changepassword test_lead`
- [ ] `apps/core`: login form (username + password, no email field), login
      view, logout view, home redirect (role-based)
- [ ] `apps/core/middleware.py`: unauthenticated → `/login/`; active but
      wrong role → 403
- [ ] `RoleRequiredMixin`, `@role_required` decorator
- [ ] `templates/base.html`: DaisyUI navbar, theme toggle, HTMX CDN
- [ ] `templates/apps/core/login.html`: DaisyUI card form

**Tests (`web/tests/test_core.py`)**
- [ ] `test_login_success_each_role`: POST to `/login/` with each of the
      four roles; assert 302 to correct landing page
- [ ] `test_login_bad_password`: assert 200 with form error
- [ ] `test_unauthenticated_redirect`: GET any protected URL; assert
      302 → `/login/`
- [ ] `test_role_permission_matrix`: parametrised; each disallowed role
      → 403 or redirect
- [ ] `test_legacy_router_no_migrate`: `allow_migrate(None, "legacy")`
      returns False
- [ ] `test_staff_schema_tables_exist`: query `information_schema.tables`
      where `table_schema = 'staff'`; assert `auth_user` present
- [ ] `test_public_tables_untouched`: query `information_schema.tables`
      where `table_schema = 'public'`; assert `client_invoices` present
      and unchanged

**Streamlit comparison**
- Not applicable (login only); verify login behaviour is equivalent.

**Done when:** `/login/` renders a DaisyUI form; all four roles log in and
land on their correct page; wrong-role access returns 403; all tests pass;
`python manage.py migrate` does not alter any `public.*` table.

---

### Phase 2 — Render Test Deployment (Login Page Only)

**Goal:** Django service live on Render, deploying from `django-migration`
branch, connected to the test DB. Only the login page is functional.

**Checklist**
- [ ] Add a new service to `render.yaml`: name `inco-django-portal-test`;
      build cmd `pip install -r web/requirements-django.txt && python web/manage.py collectstatic --noinput && python web/manage.py migrate`;
      start cmd `gunicorn config.wsgi:application --chdir web`
- [ ] Render env vars (names only — values in Render dashboard):
      `DATABASE_URL`, `DJANGO_SECRET_KEY`,
      `DJANGO_SETTINGS_MODULE=config.settings.prod`,
      `PYTHONPATH=/opt/render/project/src`,
      `USE_SUPABASE=true`,
      `ALERT_EMAILS_ENABLED=false`
- [ ] Confirm `DATABASE_URL` points to the test Supabase project before
      deploying
- [ ] Smoke test: load `/login/`; log in as each role; verify 200 and
      correct redirect; verify no `public.*` tables were altered

**Tests**
- [ ] Re-run Phase 1 tests against the Render preview URL

**Streamlit comparison**
- Not applicable.

**Done when:** `https://inco-django-portal-test.onrender.com/login/` loads;
all four roles authenticate; build log shows no migration errors; test DB
tables unmodified.

---

### Phase 3 — Pipeline Board

**Goal:** Kanban board showing all client invoices grouped by status;
status-advance actions; stuck-invoice highlighting.

**Checklist**
- [ ] `ClientInvoice` unmanaged model (full field list)
- [ ] `invoices/views/pipeline.py`: query `get_client_invoices()` via
      `DataManager`; group by status; compute stuck flag (>24 h unchanged)
- [ ] Template: DaisyUI column layout matching actual pipeline statuses:
      `to_be_received` → `received` → `parsed` → `pending_review` →
      `pending_worker` → `ready_to_invoice` → `invoiced` → `exported_to_qb`
      (plus `error`); each column is a separate HTMX partial
- [ ] HTMX partial per column: `GET /invoices/pipeline/column/<status>/`
- [ ] "Advance status": POST → `dm.update_client_invoice`; HTMX
      out-of-band swap refreshes source + destination columns
- [ ] Pipeline summary counts in navbar; refreshed on each action
- [ ] Role guard: `Admin` only

**Tests (`web/tests/test_invoices.py`)**
- [ ] `test_pipeline_loads_all_statuses`: seed fixture; GET
      `/invoices/pipeline/`; assert each column present
- [ ] `test_pipeline_advance_status`: POST advance on a `received` invoice;
      assert DB record status = `parsed`
- [ ] `test_pipeline_stuck_flag`: seed invoice with `updated_at` > 25 h
      ago; assert stuck CSS class in response
- [ ] `test_pipeline_role_admin_ok` / `test_pipeline_role_accounting_blocked`

**Streamlit comparison**
- Run Streamlit admin dashboard (Pipeline Board tab) against same test DB.
- Verify invoice counts per column match.

**Done when:** Pipeline board loads with correct counts; advancing a card
moves it without full reload; all tests pass.

---

### Phase 4 — Approve Part 1: Edit Form + Charge Recalculation

**Goal:** Invoice edit form with live charge recalculation via HTMX; totals
match the Streamlit Approve tab exactly.

**Checklist**
- [ ] `invoices/views/approve.py`: `GET /invoices/<id>/approve/` renders
      form pre-filled with current invoice data
- [ ] `InvoiceApproveForm`: service type, pallet count, temp recorder,
      extra charges (quality inspection, stamps, broker fee, Mexican broker
      fee), hours overtime, restack count, broker fee override, Mexican
      broker fee override, PO number, QB invoice number, net days
- [ ] "Recalculate" endpoint `POST /invoices/<id>/recalc/`: calls
      `calculate_charges(dm, **form_data)`; returns `line_items.html`
      partial with updated line items and totals (no page reload)
- [ ] "Save": POST → `dm.update_client_invoice`; redirects back
      with success toast
- [ ] Form validation errors rendered inline via HTMX
- [ ] Role guard: `Admin` only

**Tests (`web/tests/test_invoices.py`)**
- [ ] `test_recalc_in_out_pallets`: POST recalc with 5 pallets, in-out,
      no extras; assert returned totals match `calculate_charges(...)` output
      **to the cent**
- [ ] `test_recalc_transfer_with_overtime`: assert totals match function
      output
- [ ] `test_recalc_all_extras`: all extra charges enabled; assert every
      line item description, quantity, unit_price, and total matches
      function output exactly
- [ ] `test_save_persists`: POST save; re-fetch from DataManager;
      assert fields updated
- [ ] `test_approve_role_lead_blocked`

**Streamlit comparison**
- Open the same invoice in Streamlit Approve tab. Enter identical form
  values; click Recalculate. Assert Django line items and subtotal/total
  are **byte-for-byte identical** to the Streamlit screen. Any difference
  is a bug — stop and investigate before proceeding.

**Done when:** Recalculate returns updated line items without page reload;
all charge totals match Streamlit exactly; all tests pass.

---

### Phase 5 — Approve Part 2: PDFs, Received Stamp, Approve Action

**Goal:** Provider PDF viewer, generated client invoice PDF, stamp-received
download, and final approve action.

**Checklist**
- [ ] `GET /invoices/<id>/provider-pdf/`: fetches PDF bytes from Supabase
      Storage via `pdf_storage.fetch_pdf_bytes()`; returns `application/pdf`
      in `<iframe>`
- [ ] `GET /invoices/<id>/client-pdf/`: calls `generate_pdf(ci_dict)`;
      returns PDF bytes as `application/pdf` in second `<iframe>`
- [ ] `GET /invoices/<id>/stamp-pdf/`: calls `stamp_pdf(path, date)`;
      returns stamped PDF as download attachment
- [ ] "Approve" button: `POST /invoices/<id>/approve/` → saves form state
      + sets `status='invoiced'`; redirects to pipeline board with toast
- [ ] Handle missing `pdf_local_path` gracefully (error message in iframe
      placeholder)
- [ ] Move `photos/logo_smaller_2.jpg` and `photos/stamp_without_date.png`
      to `web/static/assets/` and update `pdf_generator.py` and
      `stamp_pdf.py` import paths (**ask before editing those files**)
- [ ] Confirm `stamp_pdf.py` font fallback works on Linux; document which
      font is used on Render
- [ ] Role guard: `Admin` only

**Tests (`web/tests/test_invoices.py`)**
- [ ] `test_provider_pdf_content_type`: mock `fetch_pdf_bytes`; assert
      `Content-Type: application/pdf`
- [ ] `test_client_pdf_non_empty`: GET client-pdf; assert non-empty body
- [ ] `test_stamp_pdf_attachment`: mock `stamp_pdf`; assert
      `Content-Disposition: attachment`
- [ ] `test_approve_action_sets_status`: POST approve; assert
      `status == "invoiced"` in DB
- [ ] `test_approve_redirects_to_pipeline`: assert 302 →
      `/invoices/pipeline/`

**Streamlit comparison**
- Open same invoice in Streamlit Approve tab; verify both PDF previews
  load. Compare generated client PDF page count, line items table, and
  totals against Django `/invoices/<id>/client-pdf/`.

**Done when:** Both PDFs render in iframes; approve moves invoice to
pipeline; stamp download works; logo/stamp assets confirmed on Render;
all tests pass.

---

### Phase 6 — Processed Invoices

**Goal:** Filtered, paginated table of approved/post-approved invoices with
inline column filters and PDF download.

**Checklist**
- [ ] `invoices/views/processed.py`: query invoices with status ∈
      {`invoiced`, `exported_to_qb`} (the two post-approve states);
      pagination 50/page
- [ ] Inline column filters: client name, date range, status, QB exported
      flag; `hx-trigger="change"` updates table partial; filter state in URL
- [ ] "View PDF" per row: HTMX GET → streams PDF in a DaisyUI modal
- [ ] "Download PDF": `<a href="/invoices/<id>/client-pdf/">` with download
      attribute
- [ ] Row actions: "Mark emailed" (POST, HTMX row refresh), "Mark paid"
      (POST, HTMX row refresh)
- [ ] Role guard: `Admin` + `Accounting`

**Tests (`web/tests/test_invoices.py`)**
- [ ] `test_processed_only_post_approve_statuses`: seed fixture with
      `to_be_received` and `received` invoices; assert they are absent from
      `/invoices/processed/`; assert an `invoiced` invoice is present
- [ ] `test_processed_filter_by_client`
- [ ] `test_processed_filter_date_range`
- [ ] `test_processed_mark_emailed`: POST; assert `emailed=True` in DB
- [ ] `test_processed_role_lead_blocked`

**Streamlit comparison**
- Run Streamlit "Sent to Accounting" tab against same test DB. Verify row
  count, invoice numbers, and totals match Django output for the same filters.

**Done when:** Table loads; all column filters work without full reload;
row actions persist; tests pass.

---

### Phase 7 — Rate Card Editor

**Goal:** Edit default rates and per-client overrides. Read-only view for
Lead implemented in Phase 12.

**Checklist**
- [ ] `ratecards/views.py`: `GET /ratecards/` → `dm.get_rate_card()` +
      all client overrides
- [ ] Default rates form: all fields from `charge_calculator.py`
      (`charged_by_pallet`, `in_out`, `transfer`,
      `temp_recorder_hardware_fee`, `temp_recorder_installation_fee`,
      `quality_inspection_fee`, `broker_fee`, `mexican_broker_fee`,
      `overtime_fee`, `restack_fee`, `stamps_fee`)
- [ ] Per-client overrides: accordion per client; HTMX inline edit per row
- [ ] "Save default rates" POST → `dm.update_rate_card()`; HTMX toast
- [ ] "Save client override" HTMX POST per client
- [ ] Role guard: `Admin` only

**Tests (`web/tests/test_ratecards.py`)**
- [ ] `test_rate_card_loads_all_fields`
- [ ] `test_save_default_rate`: POST updated `in_out`; assert persisted
- [ ] `test_save_client_override`: POST client rate; assert stored correctly
- [ ] `test_rate_affects_recalc`: update a rate; re-run a Phase 4 recalc
      test; assert total changed proportionally
- [ ] `test_rate_role_accounting_blocked`

**Streamlit comparison**
- Open Streamlit Rate Card editor; verify all displayed values match Django.

**Done when:** Default and per-client rates save correctly; recalc reflects
updated rates; tests pass.

---

### Phase 8 — QuickBooks OAuth (Sandbox)

**Goal:** Connect, callback, disconnect, and status badge for QuickBooks
sandbox, fully isolated from the live Streamlit QB integration.

**Checklist**
- [ ] Run `python manage.py migrate qbo` first to create `staff.qbo_token`
      table (new managed table; no existing Supabase table to conflict with)
- [ ] Implement a `DjangoQboTokenStore` adapter that satisfies the same
      `get_qbo_tokens()` / `set_qbo_tokens()` contract as `DataManager` but
      reads/writes `staff.qbo_token` via Django ORM. Pass this adapter to
      `QBOAuth` instead of the `DataManager` instance so tokens survive
      Render redeploys.
- [ ] `qbo/views.py`:
  - `connect` (GET): `QBOAuth.get_authorization_url()`; redirect to Intuit
  - `callback` (GET `?code=...&realmId=...`):
    `QBOAuth.exchange_code()`; store tokens via `DjangoQboTokenStore`;
    redirect → `/qbo/connect/` with success toast
  - `disconnect` (POST): `QBOAuth.disconnect()`; clear `staff.qbo_token`
    row; redirect back
  - `status` (HTMX partial GET): connected/disconnected DaisyUI badge
- [ ] Env vars: `QBO_CLIENT_ID`, `QBO_CLIENT_SECRET`, `QBO_REDIRECT_URI`
      (sandbox values), `QBO_ENVIRONMENT=sandbox`
- [ ] `QBO_REDIRECT_URI` for Django service registered in Intuit Developer
      portal as a **separate** sandbox app (not the app used by Streamlit)
- [ ] Tokens stored only in `staff.qbo_token` on the test DB (not in
      `data/qbo_tokens.json`; not in any `public.*` table)
- [ ] Role guard: `Admin` only for connect/disconnect; status badge to
      `Admin` + `Accounting`

**Tests (`web/tests/test_qbo.py`)**
- [ ] `test_connect_redirects_to_intuit`
- [ ] `test_callback_stores_tokens`: mock `exchange_code`; assert tokens
      saved in DB
- [ ] `test_disconnect_clears_tokens`: mock `disconnect`; assert tokens
      cleared
- [ ] `test_status_badge_connected` / `_disconnected`
- [ ] `test_qbo_connect_role_accounting_blocked`

**Streamlit comparison**
- Verify sandbox QB connect in Django produces a valid token the same way
  the Streamlit accounting dashboard does.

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
  - "Validate": `qbo_invoices.validate_for_qbo(ci, dm, client)`; show
    error list inline or ✓ badge
  - "Create in QB" (POST): `qbo_invoices.create_invoice()`; update
    `qbo_invoice_id`; HTMX refreshes row
  - "Sync balances" (POST): `qbo_sync.sync_balances(dm, client)`;
    updates `paid` / `qbo_balance`; HTMX refreshes table rows
- [ ] QB connect status badge in sidebar (HTMX partial from Phase 8)
- [ ] Role guard: `Accounting` + `Admin`

**Tests (`web/tests/test_accounting.py`)**
- [ ] `test_review_loads_approved_invoices`
- [ ] `test_validate_ok_invoice`: mock `validate_for_qbo` returning `[]`;
      assert ✓ badge
- [ ] `test_validate_error_invoice`: mock returning errors; assert inline
      error
- [ ] `test_create_in_qb`: mock `create_invoice`; assert `qbo_invoice_id`
      updated in DB
- [ ] `test_sync_marks_paid`: mock `sync_balances`; assert row shows paid
- [ ] `test_accounting_role_lead_blocked`

**Streamlit comparison**
- Validate the same invoice in both apps; assert validation errors (or
  success) are identical. After creating in QB via Django, verify Streamlit
  shows the same `qbo_invoice_id`.

**Done when:** Validate, create, and sync all work against QB sandbox;
tests pass.

---

### Phase 10 — Accounting Part 2: Client Email Compose/Download

**Goal:** Compose a pre-filled .eml with client invoice PDF attached, ready
for download and manual dispatch from Outlook.

**Checklist**
- [ ] `accounting/views/email_client.py`: `GET /accounting/email/` →
      invoice selector; HTMX loads compose form for selected invoice
- [ ] Compose form: pre-fills To (from `dm.get_client_emails()`), Subject,
      Body; editable before download
- [ ] "Preview .eml" HTMX GET: renders message body in read-only panel
- [ ] "Download .eml": `_build_eml(invoice, pdf_bytes, to, subject, body)`;
      `HttpResponse` with `Content-Type: message/rfc822` and
      `Content-Disposition: attachment`
- [ ] Invoice PDF bytes from `generate_pdf(ci_dict)` or Supabase Storage
      (cached 1 h)
- [ ] Role guard: `Accounting` + `Admin`

**Tests (`web/tests/test_accounting.py`)**
- [ ] `test_eml_has_pdf_attachment`: POST download; parse .eml bytes;
      assert PDF attachment present and non-empty
- [ ] `test_eml_to_field_matches_client_email`
- [ ] `test_eml_subject_contains_invoice_number`
- [ ] `test_email_role_viewer_blocked`

**Streamlit comparison**
- Download .eml from Streamlit accounting tab for same invoice. Compare
  To, Subject, and PDF attachment byte size with Django .eml.

**Done when:** .eml downloads with PDF attached; To/Subject pre-filled
correctly; `ALERT_EMAILS_ENABLED=false` confirmed; tests pass.

---

### Phase 11 — BOL Dashboard

**Goal:** Full BOL lifecycle with automatic inbox refresh and inline PDF viewer.

**Checklist**
- [ ] `BolRecord` unmanaged model
- [ ] `bol/views.py`: four-section page — inbox, pending_checkin,
      bol_inspection, printed — each backed by an HTMX partial
- [ ] Auto-refresh: `hx-trigger="every 15s"` on `#bol-inbox` partial
- [ ] Inline PDF viewer: `<iframe src="/bol/<id>/pdf/">` using Supabase
      Storage (same pattern as Phase 5)
- [ ] Status-advance: `POST /bol/<id>/advance/`; HTMX refreshes inbox +
      destination section
- [ ] Delete: `POST /bol/<id>/delete/` with `hx-confirm`
- [ ] "Print": `<a href="/bol/<id>/pdf/" target="_blank">` (browser
      Ctrl+P)
- [ ] DaisyUI toast on new check-in (replaces `plyer` Windows toast)
- [ ] Auto-transition checked_in → bol_inspection after 30 s: flag checked
      on each inbox refresh
- [ ] **Kiosk safety:** Django must only read `checkin_at`,
      `checkin_notified`, and `status` from BOL records; it must never
      overwrite those fields with stale values when saving other BOL
      edits. Use targeted field updates (`dm.update_bol_record(id, {"status": ...})`)
      not full-record overwrites. The kiosk also writes independently to
      `pickup_registrations` and `delivery_registrations` — Django must
      never read or write those tables.
- [ ] **Kiosk smoke test:** while Django BOL dashboard is open, simulate a
      kiosk check-in (write a `checked_in` status directly to a test
      `bol_records` row via Supabase Studio); verify the Django inbox
      refreshes and shows the updated status within 15 s.
- [ ] Role guard: `Admin` + `Lead`

**Tests (`web/tests/test_bol.py`)**
- [ ] `test_bol_loads_all_sections`: three BOL records at different
      statuses; assert all sections present
- [ ] `test_bol_advance_to_pending_checkin`: POST advance; assert status
      updated
- [ ] `test_bol_inbox_partial`: GET partial; assert only inbox BOLs
- [ ] `test_bol_auto_transition_30s`: checked_in record > 31 s old;
      GET inbox partial; assert status now `bol_inspection`
- [ ] `test_bol_role_accounting_blocked`

**Streamlit comparison**
- Run Streamlit BOL dashboard against same test DB. Verify BOL counts
  per section match; advance one record in Django; confirm Streamlit shows
  the updated status.

**Done when:** Auto-refresh works; all stages advance correctly; PDF opens
in iframe; tests pass.

---

### Phase 12 — Lead Dashboard + Account Management

**Goal:** Read-only summary stats, filterable invoice report, rate card
view, and Lead-managed account administration.

**Checklist**
- [ ] `reports/views.py`: revenue by client, counts by status, outstanding
      balance — computed from `dm.get_client_invoices()`
- [ ] Summary: DaisyUI stat cards
- [ ] Reports table: client, date range, status filters; HTMX partial
      refresh; server-side pagination
- [ ] Rate card read-only view: reuses `ratecards/editor.html` with all
      inputs `disabled`; no save buttons rendered for Lead
- [ ] `core/views.py` account management (`GET/POST /accounts/`):
  - List all `auth_user` rows with group
  - Create user (username + initial password + role; `Viewer` role
    available here for future use)
  - Edit role / active status
  - Reset password (temporary password shown once)
  - Deactivate (`is_active=False`)
- [ ] Role guard: `Lead` + `Admin` for reports/rate card; `Lead` **only**
      for account management

**Tests (`web/tests/test_reports.py` + `web/tests/test_core.py`)**
- [ ] `test_summary_counts_match_fixture`
- [ ] `test_report_filter_by_client`
- [ ] `test_rate_card_no_save_controls_for_lead`: assert no save button
      in Lead's rate card view
- [ ] `test_account_create_user`: POST create; assert `auth_user` created
      with correct group
- [ ] `test_account_reset_password`: POST reset; assert user can log in
      with new password
- [ ] `test_account_admin_blocked`: Admin → 403 on `/accounts/`

**Streamlit comparison**
- Run Streamlit lead dashboard; compare summary counts and report rows
  against Django for same test DB records.

**Done when:** Summary, reports, and rate card view load correctly; Lead can
create and reset user accounts; Admin cannot access account management;
tests pass.

---

### Phase 13 — Export Tab (Standalone — Review Step Removed)

**Decision (confirmed):** Keep as a standalone page. The pre-export review
step/window is removed. The Django export tab starts directly at the main
export table.

**Removed from the Streamlit export tab (not built in Django):**
- Review queue filter: invoices with `status == "invoiced"` AND
  `ready_for_export == False`
- Edit form in that review queue: Invoice Date, Due Date, PO Number,
  Service Number
- "Return to Admin" button (set `status = 'ready_to_invoice'` and exit
  the review window)
- "Ready for Export" button (set `ready_for_export = True`)

**What stays:** main export table (all exportable invoices), preview/confirm
CSV step, CSV download, QB API invoice creation, export history + undo.

**Goal:** Select invoices, preview and download QB CSV, view batch history,
undo.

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
- [ ] Error display inline
- [ ] Role guard: `Admin` + `Accounting`

**Tests (`web/tests/test_export.py`)**
- [ ] `test_export_csv_valid`: two fixture invoices; assert CSV columns
      match expected QB format; assert totals correct
- [ ] `test_export_csv_marks_exported`: after export; assert
      `quickbooks_exported=True`
- [ ] `test_export_validation_error`: invoice with missing QB number;
      assert error shown; no batch recorded
- [ ] `test_undo_export`: POST undo; assert `quickbooks_exported` reverted
- [ ] `test_export_csv_matches_streamlit`: run `generate_csv` with same
      invoice IDs in both contexts; assert CSV content identical
- [ ] `test_export_role_lead_blocked`

**Streamlit comparison**
- Export same invoices from Streamlit. Assert Django CSV and Streamlit CSV
  are byte-for-byte identical (or identical after line sort).

**Done when:** Export, preview, and undo all work; CSV matches Streamlit
output exactly; tests pass.

---

### Phase 14 — Invoice Intake (Manual PDF Upload)

**Goal:** Admin can upload a provider PDF to start the intake pipeline.
No AI parsing; partial parse result shown with a prompt to complete manually.

**Checklist**
- [ ] `intake/views.py`:
  - `GET /intake/upload/` → upload form
  - `POST /intake/upload/`: accept PDF (validate type/size); save to
    `pdfs/` temp path + upload to Supabase Storage
    `unprocessed-invoices`; call
    `email_pipeline.attachment_handler.process_pdf_from_path()`;
    display result
- [ ] `process_pdf_from_path` returns `parsed = {}`; display a warning
  "Parsing not yet implemented — review and complete the invoice manually"
  and link directly to the approve form for the new provider invoice
- [ ] On success, redirect to approve form for the newly created provider
      invoice
- [ ] Enable `AlertManager` test: set `ALERT_EMAILS_ENABLED=true` on the
      Render test deployment; upload a PDF; verify admin receives the
      "new invoice received" MS Graph alert; then reset to `false`
- [ ] Role guard: `Admin` only

**Tests (`web/tests/test_intake.py`)**
- [ ] `test_upload_creates_provider_invoice`: POST PDF file; assert
      `dm.get_provider_invoices()` has new record
- [ ] `test_upload_invalid_file_type`: POST `.txt` file; assert 400
- [ ] `test_upload_calls_attachment_handler`: mock
      `process_pdf_from_path`; assert called with correct path and
      `email_log_id`
- [ ] `test_upload_role_accounting_blocked`

**Streamlit comparison**
- Upload same PDF via Streamlit admin Upload/Review tab. Compare resulting
  provider invoice record (ID, provider name, status) against Django intake
  result.

**Done when:** PDF upload creates a provider invoice; Supabase Storage
contains the file; intake alert fires when enabled; tests pass.

---

### Phase 15 — Reconciliation + Background Jobs

**Goal:** Stuck-invoice reconciliation runs on a schedule; Render cron
replaces the never-running APScheduler.

**Checklist**
- [ ] Management command `python manage.py check_stuck_invoices`: wraps
      `scheduler.reconciliation.check_stuck_invoices(dm, alert_manager)`;
      exits 0 on success; respects `ALERT_EMAILS_ENABLED`
- [ ] Add Render cron job in `render.yaml`: runs
      `python web/manage.py check_stuck_invoices` daily
- [ ] `scheduler/supabase_sync.py` assessment: **decision required (see
      Open Questions)**. If retired, add to cleanup checklist.
- [ ] Remove `APScheduler` from `requirements-django.txt` (not used)
- [ ] Remove `plyer` from `requirements-django.txt` (Linux; replaced by
      HTMX toast)

**Tests (`web/tests/test_core.py`)**
- [ ] `test_stuck_invoices_command`: seed invoice > 25 h old; run command
      via `call_command`; assert `AlertManager.invoice_stuck` called
      (mocked)
- [ ] `test_command_respects_alert_flag`: `ALERT_EMAILS_ENABLED=false`;
      run command; assert `AlertManager` not called

**Streamlit comparison**
- Not applicable.

**Done when:** Management command runs clean; Render cron entry in YAML;
all tests pass.

---

### Phase 16 — Full Smoke Test on Render

**Goal:** End-to-end verification of every workflow on the Render test
deployment before switching production traffic.

**Checklist (manual tester + automated)**
- [ ] All Phase 1–15 "done when" criteria re-verified against Render URL
- [ ] Run `seed_test_data.py` against test DB; confirm all seed records
      present
- [ ] Run full `pytest` suite against Render service (`BASE_URL` env var)
- [ ] Manual walkthrough (each role, each workflow):
  - **Admin:** login → pipeline board → approve invoice (recalculate charges, compare to Streamlit) → approve → processed invoices
  - **Admin:** upload PDF → partial parse warning → manual approve
  - **Admin:** rate card edit → verify recalc updates
  - **Admin:** QB connect → sandbox → verify token stored → disconnect
  - **Accounting:** review → validate → create in QB sandbox → sync balance → download .eml
  - **Export (if kept):** select invoices → preview CSV → export → undo
  - **BOL:** add record → inbox → advance to checkin → inspection → printed → verify 15 s refresh
  - **Lead:** summary counts match; filter report; view rate card; create/reset user account
  - **Viewer:** login → verify only allowed pages accessible
- [ ] Charge totals across all workflows verified against Streamlit on
      same test records
- [ ] Confirm `ALERT_EMAILS_ENABLED=false` throughout; no emails sent
- [ ] Confirm no `public.*` schema changes in test DB (check Supabase Studio)
- [ ] Performance: pipeline board < 2 s; approve form with recalc < 1 s

**Done when:** All manual steps pass; full pytest suite green; no DB schema
mutations; Render service stable for 48 h.

---

### Phase 17 — Final Switchover

**Goal:** Cut live traffic to Django; Streamlit kept as read-only standby.

**Pre-switchover checklist (complete before any routing changes)**
- [ ] All Phase 16 criteria met
- [ ] **Database backup:** take a full Supabase production DB backup
      (pg_dump or Supabase dashboard backup). Save backup reference. Do
      not proceed without a confirmed backup.
- [ ] **Rollback procedure (written and agreed before proceeding):**
  1. Stop the Django Render service (suspend deployment).
  2. Re-enable the Streamlit Render service (`inco-staff-portal`).
  3. Verify Streamlit is serving traffic.
  4. Restore DB from backup if data was corrupted.
  5. Notify team. Expected rollback time: < 5 minutes.
- [ ] **Single-writer rule:** From switchover start until Django is
      confirmed stable, only Django writes data and refreshes QB tokens.
      Shut down or suspend the Streamlit service *before* Django goes
      live. Never run both services writing to the same `qbo_tokens` row
      simultaneously; whichever service refreshes the token last wins and
      the other's token becomes invalid, causing silent QB failures.
- [ ] Run `create_django_users` against the **production** DB; skip
      `operator` users (reads `website.staff_users`; sets unusable passwords)
- [ ] **Lead sets all account passwords** via `/accounts/` before any user
      tries to log in. All seeded accounts have unusable passwords until
      this step is complete.
- [ ] Run `python manage.py migrate` against the production DB (creates
      `staff.*` tables only, including `staff.qbo_token`;
      `public.*` untouched — confirm in logs)
- [ ] **QuickBooks production redirect URI:**
  1. Log into Intuit Developer portal.
  2. In the production QB app, add the Django service URL as an allowed
     redirect URI (e.g.
     `https://inco-django-portal.onrender.com/qbo/callback/`).
  3. Keep the Streamlit redirect URI listed until Streamlit is decommissioned.
  4. Update Django service env vars: `QBO_CLIENT_ID`, `QBO_CLIENT_SECRET`
     (production keys), `QBO_REDIRECT_URI` (Django production URL),
     `QBO_ENVIRONMENT=production`.
  5. Admin reconnects QB in the Django app after switchover.
- [ ] Update any incogrp.com login link to point to the Django URL
- [ ] Merge `django-migration` → `main`
- [ ] Suspend `inco-staff-portal` (Streamlit); promote Django service
      (or swap custom domain)
- [ ] Verify production: login (all roles), pipeline board, charge
      recalculation, QB connect, export CSV, BOL refresh
- [ ] **Kiosk still works:** simulate a check-in after Django is live;
      verify BOL dashboard picks it up within 15 s and that the kiosk's
      `checkin_at` / `checkin_notified` fields were not overwritten
- [ ] Set `ALERT_EMAILS_ENABLED=true` on the production Django service
- [ ] **Final cleanup checklist:**
  - [ ] Remove `ANTHROPIC_API_KEY` env var from the production Render
        service
  - [ ] Remove `anthropic` package from root `requirements.txt`
  - [ ] Remove `ANTHROPIC_API_KEY` and `CLAUDE_MODEL` from `config.py`
        (ask before editing)
  - [ ] Remove `APScheduler` and `plyer` from root `requirements.txt`
        (ask before editing)
  - [ ] Remove Streamlit-related packages from root `requirements.txt`
        after the standby period (ask before editing)
  - [ ] Remove Streamlit redirect URI from Intuit Developer portal after
        2-week standby
- [ ] Decommission Streamlit Render service after 2-week standby

**Done when:** Live URL serves Django; all workflows confirmed by a human
tester on production data; Streamlit service suspended (not deleted) for
2-week rollback window; backup reference documented; rollback procedure
tested in dry run.

---

## 9. Deferred Features

The following features are intentionally not included in any phase. They
depend on the `operator` role, which is Streamlit-only during this migration.
Existing data must be preserved; Django must not write to or delete any of it.

### Worker Form (Operator Submission)

**What it does:** Forklift operator submits a lot number, notes, and photos
(JPEG/PNG) from the Streamlit worker form.

**What depends on it:** Only the admin dashboard's "Operation Photos" tab
(`streamlit_app/views/admin_dashboard.py`), which reads
`data/operator_submissions.json` and displays photo thumbnails. No invoice
logic, no BOL logic, and no charge calculations read from operator
submissions.

**Preservation rule:** `data/operator_submissions.json` and all
`photos/<lot>_<ts>/` subdirectories must not be touched by Django.

**To activate in a future phase:**
- Create `apps/workers/` with form and gallery views.
- Decide whether to keep the `operator` Django group or merge into `Viewer`.
- Migrate existing photo storage to Supabase Storage bucket
  `operator-photos`.
- Add `OperatorSubmission` unmanaged model (or new managed table in `staff`
  schema).

### Operation Photos Gallery (Admin View)

**What it does:** Admin dashboard tab displaying all operator submissions
with photo thumbnails and a ZIP download.

**Deferred because:** Depends entirely on Worker Form submissions. No
useful data to show until the Worker Form is active.

---

## 10. Status / Handoff Notes

> Update this section at the end of every session.

**2026-12-15 — Rev 1:** Initial plan authored; inventory complete.

**2026-12-16 — Rev 2:** Full code audit. Safety rules, correct roles,
Streamlit file audit, local file I/O inventory, features inventory, 18-phase
plan.

**2026-12-16 — Rev 3:** Roles finalised to `admin`, `accounting`, `lead`,
`viewer`. `operator` dropped. Worker Form and Operation Photos deferred.
AI/Anthropic removed entirely. Phases renumbered to 17.

**2026-12-16 — Rev 4:** Dev database confirmed: Inco Dev,
ref `lnlwtuelhggnurskkhdj`. Django uses `DATABASE_URL` only (no anon key).
`pipeline_client_invoices` confirmed as JSONB `(local_id, data, updated_at)`;
`__clients__` row identified and excluded from invoice queries via custom
manager. QB tokens have no Supabase table; Django creates `staff.qbo_token`
(new managed table). `staff_users` is in `website` schema, not `public`;
SHA-256 hashes cannot be reused; Django seeds with unusable passwords and
Lead sets them before go-live. Kiosk writes to `bol_records`; kiosk safety
checklist items added to Phase 11 and Phase 17.

No code has been written. All phases are `[ ] pending`.

**2026-12-16 — Rev 5:** Correct invoice status values confirmed and documented
(`to_be_received`, `invoiced`, `exported_to_qb`; `draft`/`approved` are never
written; `emailed`/`paid` are boolean fields not status strings). Phases 3, 5,
and 6 updated with correct status references. Export tab (Phase 13) confirmed
kept as standalone with review step removed — exact list of removed items
documented. `cold_storage_invoices` kept as reporting snapshot — root causes of
35-paid/134-status discrepancies documented in Decisions & Conventions.
`web/.env` isolation strategy added. Startup guard (3-var project-ref check)
documented. `staff` schema Supabase API exposure rule added. Django logging plan
(stdout + `staff.invoice_audit_log`) added; `supabase_log_handler.py` not used.
Kiosk tables `pickup_registrations` and `delivery_registrations` explicitly
listed as off-limits in Phase 11, Section 5, and kiosk note. Phase 1 updated
with `InvoiceAuditLog` model creation and Inco Dev test account password steps
(test_admin, test_accounting, test_lead). Open Questions 1 and 2 closed.

**Next session:** All open questions answered. Begin Phase 1.

**Known risks:**
- `data_manager.py` local JSON fallback: `USE_SUPABASE=true` required on
  Render or DataManager writes to ephemeral local files.
- `stamp_pdf.py` font detection uses Windows paths first. Confirm Linux
  fallback works in Phase 5 before approving.
- `client_invoice_counters.json` holds sequential invoice numbers. If the
  Supabase-backed copy is not up to date, invoice numbers could reset or
  duplicate. Verify this sync in Phase 4.
- `photos/logo_smaller_2.jpg` and `photos/stamp_without_date.png` are needed
  by `pdf_generator.py` and `stamp_pdf.py`. On Render these will be lost on
  redeploy unless moved to `static/` or committed to the repo. Resolve in
  Phase 5 (ask before editing those files).
- `export_batches` stores full CSV text in a Supabase JSON column. For large
  batches this may hit column size limits. Investigate in Phase 13.
- QB production token refresh race (single-writer rule in Phase 17) is the
  highest-risk moment of the migration.

---

## 11. Open Questions

~~1. **Export Tab (Phase 13):** Keep as a standalone page, merge into the
   accounting dashboard, or drop?~~ — **Answered:** Keep as standalone;
   review step removed. See Phase 13.

~~2. **Cold-storage sync (`scheduler/supabase_sync.py`):** This script pushes
   local JSON invoices to a Supabase `cold_storage_invoices` table. After
   Django writes directly to Supabase, is this table still needed, or can
   the sync be retired?~~ — **Answered:** Keep as reporting snapshot; never
   use for financial amounts (paid, owed, balance). Root causes of the
   35-paid/134-status discrepancies documented in Decisions & Conventions.

~~3. Test Supabase project~~ — **Answered:** Inco Dev, ref `lnlwtuelhggnurskkhdj`.
