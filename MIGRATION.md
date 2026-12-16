# INCO Invoice Automation — Django Migration Plan

**Branch:** `django-migration`
**Django project root:** `web/`
**Live Streamlit app:** untouched on `main` throughout all phases
**Last updated:** 2026-12-15

---

## 1. Target Folder Structure

```
web/
├── manage.py
├── requirements-django.txt          # Django-only deps (doesn't replace root requirements.txt)
├── .env.django                      # Django env vars (gitignored)
├── config/                          # Django project package
│   ├── __init__.py
│   ├── settings/
│   │   ├── base.py                  # Shared settings
│   │   ├── dev.py                   # Local overrides (DEBUG=True)
│   │   └── prod.py                  # Render production
│   ├── urls.py                      # Root URL conf
│   ├── wsgi.py
│   └── asgi.py
├── apps/
│   ├── core/                        # Login, logout, base views, auth middleware
│   │   ├── models.py                # Empty (Django auth handled in config)
│   │   ├── views.py                 # login_view, logout_view, home redirect
│   │   ├── urls.py
│   │   ├── middleware.py            # Role-enforcement middleware
│   │   └── templatetags/
│   │       └── role_tags.py         # {% if_role "admin" %} template tag
│   ├── invoices/                    # Admin pipeline, approve, export, processed
│   │   ├── models.py                # ClientInvoice, ProviderInvoice (managed=False)
│   │   ├── views/
│   │   │   ├── pipeline.py
│   │   │   ├── approve.py
│   │   │   ├── export.py
│   │   │   └── processed.py
│   │   ├── urls.py
│   │   └── forms.py
│   ├── accounting/                  # Accounting dashboard: QB import, email clients
│   │   ├── models.py
│   │   ├── views/
│   │   │   ├── review.py
│   │   │   ├── qb_import.py
│   │   │   └── email_client.py
│   │   └── urls.py
│   ├── ratecards/                   # Rate card editor (admin only)
│   │   ├── models.py                # (data lives in Supabase; model is unmanaged)
│   │   ├── views.py
│   │   └── urls.py
│   ├── bol/                         # Bill of Lading dashboard
│   │   ├── models.py                # BolRecord (managed=False)
│   │   ├── views.py
│   │   └── urls.py
│   ├── workers/                     # Operator form (future worker temperature page)
│   │   ├── models.py
│   │   ├── views.py
│   │   └── urls.py
│   ├── reports/                     # Lead dashboard, reports
│   │   ├── models.py
│   │   ├── views.py
│   │   └── urls.py
│   └── qbo/                         # QuickBooks OAuth routes
│       ├── models.py                # QboToken (managed=False)
│       ├── views.py                 # connect, callback, disconnect, status
│       └── urls.py
├── templates/
│   ├── base.html                    # DaisyUI shell, HTMX cdn, Tailwind CDN play
│   ├── components/
│   │   ├── navbar.html
│   │   ├── sidebar.html
│   │   ├── invoice_card.html
│   │   ├── status_badge.html
│   │   ├── pagination.html
│   │   └── toast.html
│   ├── partials/                    # HTMX swap targets (no base.html extend)
│   │   ├── invoice_table_rows.html
│   │   ├── pipeline_column.html
│   │   ├── pdf_preview.html
│   │   └── export_batch_row.html
│   └── apps/                        # Full-page templates per app
│       ├── core/login.html
│       ├── invoices/
│       │   ├── pipeline.html
│       │   ├── approve.html
│       │   ├── export.html
│       │   └── processed.html
│       ├── accounting/
│       │   ├── review.html
│       │   ├── qb_import.html
│       │   └── email_client.html
│       ├── ratecards/editor.html
│       ├── bol/dashboard.html
│       ├── workers/form.html
│       ├── reports/dashboard.html
│       └── qbo/connect.html
└── static/
    ├── css/app.css                  # Tailwind CLI output (or CDN in dev)
    └── js/
        ├── htmx.min.js
        └── theme-toggle.js
```

> **Business logic is never copied.** All `invoice_logic/`, `csv_exporter.py`,
> `qb_product_map.py`, `data_manager.py`, and `integrations/` are imported
> directly from the repo root via Python path (`sys.path.insert` in settings or
> a `conftest`-style shim). The `web/` tree adds zero business-logic code.

---

## 2. Screen → Django Page Mapping

| Streamlit screen | Role(s) | Django URL | View module | HTMX partials |
|---|---|---|---|---|
| Login page (custom form) | All | `/login/` | `core.views.login_view` | — |
| **Admin → Pipeline Board** | admin | `/invoices/pipeline/` | `invoices.views.pipeline` | `partials/pipeline_column.html` (per column) |
| **Admin → Approve tab** | admin | `/invoices/<id>/approve/` | `invoices.views.approve` | `partials/pdf_preview.html`, charge recalc |
| **Admin → Export to QB tab** | admin, accounting | `/invoices/export/` | `invoices.views.export` | `partials/invoice_table_rows.html`, CSV preview |
| **Admin → Sent to Accounting tab** | admin, accounting | `/invoices/processed/` | `invoices.views.processed` | `partials/invoice_table_rows.html` |
| **Admin → Rate Card Editor** | admin | `/ratecards/` | `ratecards.views` | per-client rate rows |
| **Accounting → Invoice Review** | accounting | `/accounting/review/` | `accounting.views.review` | invoice detail panel |
| **Accounting → Import to QB** | accounting | `/accounting/qb-import/` | `accounting.views.qb_import` | validation status row |
| **Accounting → Email Clients** | accounting | `/accounting/email/` | `accounting.views.email_client` | .eml preview |
| **Lead → Summary + Reports** | lead, admin | `/reports/` | `reports.views` | filter result rows |
| **BOL Dashboard** | admin, lead | `/bol/` | `bol.views` | BOL inbox/status rows (SSE or HTMX poll) |
| **Worker/Operator Form** | operator (viewer) | `/workers/form/` | `workers.views` | toast confirmation |
| **QBO Connect** | admin | `/qbo/connect/` | `qbo.views.connect` | status badge |
| **QBO OAuth callback** | — | `/qbo/callback/` | `qbo.views.callback` | — (redirect) |
| **QBO Disconnect** | admin | `/qbo/disconnect/` | `qbo.views.disconnect` | — (POST) |

---

## 3. Decisions & Conventions

### Database
- **Existing tables** (`client_invoices`, `provider_invoices`, `email_intake_log`,
  `export_batches`, `bol_records`, `qbo_tokens`) → Django models with
  `class Meta: managed = False`. Django reads/writes them; never alters schema.
- **Django auth tables** (`auth_user`, `auth_group`, `auth_permission`,
  `django_session`, etc.) → new tables, migrated normally into the same Supabase
  DB. Use a custom `DATABASE_ROUTERS` entry (`LegacyRouter`) that returns
  `allow_migrate = False` for the `legacy` app label, so `manage.py migrate`
  only touches Django's own tables.
- **DataManager** is instantiated once per request (or via a lightweight
  `get_dm()` cached at module level) and used exactly as-is.

### Authentication
- Django's built-in `django.contrib.auth` for sessions, groups, passwords.
- **Groups/roles:** `Admin`, `Accountant`, `Viewer` (operator maps to Viewer for now).
- The existing `staff_users` Supabase table is **not used by Django**. Users are
  migrated/re-created in `auth_user` during Phase 1 (one-time `create_users`
  management command).
- Role-enforcement: a `RoleRequiredMixin` and a standalone `role_required`
  decorator check `request.user.groups`.
- No SSO/token URLs from the Streamlit app; Django uses standard
  `SessionMiddleware` + cookie-based login.

### UI Stack
- **Tailwind CSS** via CDN Play script in dev; Tailwind CLI output (`app.css`)
  in production.
- **DaisyUI** component classes; light/dark theme via `data-theme` on `<html>`,
  toggled by `theme-toggle.js`, persisted in `localStorage`.
- **HTMX** for all partial updates (table rows, PDF preview pane, charge
  recalculation, pipeline column refresh). No full-page reloads for filter
  changes or row actions.
- **PDF preview:** served as a Django view that returns `Content-Type:
  application/pdf` or base64 inline; rendered with a `<iframe>` or the browser's
  native PDF viewer. No third-party Streamlit component needed.
- **Pagination:** server-side, 50 rows per page; HTMX `hx-push-url` preserves
  filter state in URL query params.

### QuickBooks
- Sandbox credentials only during migration; set via env vars
  `QBO_CLIENT_ID`, `QBO_CLIENT_SECRET`, `QBO_REDIRECT_URI_DJANGO`.
- The existing live `QBO_REDIRECT_URI` (pointing to the Streamlit app on
  `main`) is **not modified**. The Django service registers a *separate*
  sandbox redirect URI.
- `QBOAuth` and `QBOClient` imported directly from `integrations/`; no wrapper.

### Imports from business-logic modules
In `web/config/settings/base.py` (or a `web/conftest.py` shim):
```python
import sys, os
sys.path.insert(0, os.path.join(BASE_DIR, ".."))  # repo root
```
This makes `from invoice_logic.charge_calculator import calculate_charges` work
inside Django views without any `PYTHONPATH` trickery on Render (the `web/`
service sets `PYTHONPATH=.` to the repo root).

### File downloads
- CSV export: `HttpResponse` with `Content-Disposition: attachment`.
- PDF download: same pattern.
- `.eml` download: same pattern.

### Background tasks / auto-refresh
- BOL auto-refresh (was `@st.fragment(run_every="15s")`) →
  HTMX polling: `hx-trigger="every 15s"` on the inbox table partial.
- Email alerts (`AlertManager`) remain fire-and-forget daemon threads; no change.
- QBO sync (`sync_balances`) called on-demand before the Accounting review
  renders; no scheduler required in Phase 1.

### Caching
- PDF generation cached with Django's low-level cache (`django.core.cache`)
  keyed by `ci_id` + field hash; 1-hour TTL, same as Streamlit.
- DataManager LRU cache behaviour is unchanged (it's inside `data_manager.py`).

---

## 4. Unmanaged Model Cheat-Sheet

```python
# apps/invoices/models.py  (representative — not production code)
class ClientInvoice(models.Model):
    id              = models.UUIDField(primary_key=True)
    client_name     = models.TextField()
    status          = models.TextField()
    total           = models.DecimalField(max_digits=12, decimal_places=2)
    quickbooks_exported = models.BooleanField(default=False)
    # … remaining fields …
    class Meta:
        managed     = False
        db_table    = "client_invoices"
        app_label   = "legacy"           # LegacyRouter skips migrations for this label
```

---

## 5. Phases

Each phase is scoped to fit one focused work session.
"Done when" is the acceptance criterion before moving on.

---

### Phase 1 — Setup & Login
**Goal:** Bare Django project, DB connected, login/logout working, base template rendered.

**Checklist**
- [ ] Create `web/` directory; run `django-admin startproject config .` inside it
- [ ] Add `requirements-django.txt` (django, psycopg2-binary, python-dotenv,
      whitenoise, gunicorn, django-htmx)
- [ ] `config/settings/base.py`: Supabase Postgres via `DATABASE_URL` env var;
      `INSTALLED_APPS` includes all `apps.*`; `sys.path` shim for repo root
- [ ] `config/settings/dev.py` and `prod.py` split
- [ ] `LegacyRouter` in `config/routers.py`; registered in `DATABASE_ROUTERS`
- [ ] Run `python manage.py migrate` → only Django auth tables created; confirm
      Supabase `client_invoices` table untouched
- [ ] `apps/core`: login form (`UserAuthenticationForm`), login view, logout view
- [ ] `base.html`: DaisyUI navbar, sidebar slot, theme toggle, HTMX script tag
- [ ] `apps/core/middleware.py`: redirect unauthenticated requests to `/login/`
- [ ] `RoleRequiredMixin` and `role_required` decorator
- [ ] Management command `create_django_users` to seed users from env or CSV
- [ ] Manual test: log in as Admin, Accountant, Viewer; confirm role-based redirect

**Done when:** `/login/` renders a DaisyUI form; successful login redirects to
`/invoices/export/` (placeholder page); wrong credentials show an error; role
middleware blocks cross-role access.

---

### Phase 2 — Export Tab
**Goal:** Full CSV export workflow: select invoices, preview, export, download, undo.

**Checklist**
- [ ] `ClientInvoice` unmanaged model (fields needed for export tab only)
- [ ] `invoices/export.py` view: `GET` → paginated list of exportable invoices
      (status not `exported_to_qb`, not `quickbooks_exported`)
- [ ] HTMX partial: checkbox table rows, client/date filters update table without
      reload; filter state preserved in URL (`hx-push-url`)
- [ ] "Preview CSV" action: HTMX POST → returns inline CSV preview partial
- [ ] "Export" action: POST → calls `csv_exporter.generate_csv()`; records batch;
      marks invoices; returns `HttpResponse` with CSV attachment
- [ ] Export history table (last 20 batches) with "Undo" button per row
- [ ] "Undo" action: POST → calls `dm.undo_export_batch(id)`; HTMX refreshes
      both history table and invoice list
- [ ] Error display: validation errors from `generate_csv` shown inline (no
      full-page reload)
- [ ] Role guard: Admin + Accountant only

**Done when:** Admin can select invoices, download a valid QB CSV, see it in
export history, and undo the batch — all without leaving the page.

---

### Phase 3 — Admin Pipeline Board
**Goal:** Kanban board showing invoices grouped by status, with status-advance actions.

**Checklist**
- [ ] `invoices/pipeline.py` view: query `get_client_invoices()` grouped by status
- [ ] Template: DaisyUI card columns (draft → approved → exported → invoiced →
      emailed → paid)
- [ ] HTMX partial per column: `GET /invoices/pipeline/column/<status>/` returns
      `partials/pipeline_column.html`
- [ ] "Advance status" button: POST → updates status via `dm.update_client_invoice`;
      HTMX swaps both source and destination columns
- [ ] Stuck-invoice highlight (>24 h in same status) — computed in view, CSS class
      applied
- [ ] Pipeline summary counts in navbar/header refresh on each column action
- [ ] Role guard: Admin only

**Done when:** Pipeline board loads; status counts are correct; advancing a card
moves it to the next column without full reload.

---

### Phase 4 — Admin Approve Tab
**Goal:** Per-invoice review/edit form with charge recalculation and PDF preview.

**Checklist**
- [ ] `invoices/approve.py` view: `GET /invoices/<id>/approve/` renders full edit
      form with current invoice data
- [ ] Form fields: service date, PO number, service type, pallet count, temp
      recorder, extra charges, QBO invoice number, net days
- [ ] "Recalculate" button: HTMX POST to `GET /invoices/<id>/recalc/` → calls
      `calculate_charges()`; returns line-items partial with updated totals
- [ ] Provider PDF preview pane: HTMX GET `/invoices/<id>/provider-pdf/` → Django
      view fetches PDF from Supabase storage, streams as `application/pdf` inside
      `<iframe>`
- [ ] "Preview client invoice" button: HTMX GET → calls `generate_pdf()`; returns
      PDF bytes as inline iframe src
- [ ] "Stamp received" button: calls `stamp_pdf()`; downloads stamped PDF
- [ ] "Approve" button: POST → saves edits + sets `status=approved`; redirects to
      pipeline
- [ ] Form validation errors rendered inline
- [ ] Role guard: Admin only

**Done when:** Admin can open an invoice, adjust charges, see updated line items,
preview both PDFs, and approve — all without navigating away.

---

### Phase 5 — Processed Invoices (Sent to Accounting)
**Goal:** Filtered table of approved/exported invoices with PDF preview and inline filters.

**Checklist**
- [ ] `invoices/processed.py` view: paginated query filtered by status ∈
      {approved, exported_to_qb, invoiced, emailed, paid}
- [ ] Inline column filters (client, date range, status, QB exported flag) —
      HTMX `hx-trigger="change"` on each filter input, updates table rows partial
- [ ] "View PDF" button per row: HTMX GET → streams PDF in a modal/side-panel
- [ ] Row actions: mark emailed, mark paid (POST, HTMX row refresh)
- [ ] Download PDF button: standard `<a href>` link to PDF download view
- [ ] Role guard: Admin + Accountant

**Done when:** Table loads with correct data; all column filters work without
full reload; PDF modal opens inline.

---

### Phase 6 — Rate Card Editor
**Goal:** View and edit default rates and per-client rate overrides.

**Checklist**
- [ ] `ratecards/views.py`: `GET /ratecards/` → loads `dm.get_rate_card()` and
      all client overrides; renders editor form
- [ ] Default rates form: `charged_by_pallet`, `in_out`, `transfer`,
      `temp_recorder_hardware_fee`, `temp_recorder_installation_fee`,
      `quality_inspection_fee`, `broker_fee`, `mexican_broker_fee`,
      `overtime_fee`, `restack_fee`, `stamps_fee`
- [ ] Per-client overrides: accordion or tab per client name; each editable inline
- [ ] "Save" for default rates: POST → `dm.update_rate_card()`; HTMX toast
- [ ] "Save" for per-client rate: HTMX POST per client; row refreshes with saved
      values
- [ ] Role guard: Admin only (read-only view for Lead in Phase 10)

**Done when:** Admin can edit and save both default and per-client rates; values
persist to Supabase via DataManager.

---

### Phase 7 — Accounting Dashboard
**Goal:** Invoice review, QB API import, and email-client (.eml) workflow.

**Checklist**
- [ ] `accounting/review.py`: paginated invoice list with status filter; expand
      row to see detail panel (HTMX GET of detail partial)
- [ ] `accounting/qb_import.py`:
  - Validate selected invoices via `qbo_invoices.validate_for_qbo()`; show errors
    inline
  - "Create in QB" action: calls `qbo_invoices.create_invoice()`; updates local
    record with `qbo_invoice_id`; HTMX refreshes row status
  - QBO balance sync: button triggers `qbo_sync.sync_balances()`; updates `paid`
    / `qbo_balance` fields; HTMX refreshes table
- [ ] `accounting/email_client.py`:
  - Select invoice → compose email form (pre-filled subject, body, recipient)
  - "Preview .eml" partial renders email body
  - "Download .eml" returns `HttpResponse` with `.eml` attachment
- [ ] QBO connect status badge in sidebar (populated from `qbo.views.status`)
- [ ] Role guard: Accountant + Admin

**Done when:** Accountant can validate, create in QB, sync balance, and
download a client .eml for any approved invoice.

---

### Phase 8 — BOL Dashboard
**Goal:** BOL inbox → checkin → inspection → printed workflow with auto-refresh.

**Checklist**
- [ ] `BolRecord` unmanaged model
- [ ] `bol/views.py`: four status sections (inbox, pending_checkin, bol_inspection,
      printed) in one page, each section backed by an HTMX partial
- [ ] Auto-refresh: HTMX polling `hx-trigger="every 15s"` on the inbox partial
      replaces `@st.fragment(run_every="15s")`
- [ ] Inline PDF viewer: same `<iframe>` pattern from Phase 4
- [ ] Status-advance buttons: POST → update Supabase; HTMX refreshes affected
      sections
- [ ] Delete BOL record: POST with confirmation (`hx-confirm`)
- [ ] "Print" action: opens PDF in new tab (browser print dialog)
- [ ] Role guard: Admin + Lead

**Done when:** BOL list refreshes automatically; records advance through all four
stages; PDF preview opens inline.

---

### Phase 9 — Lead Dashboard & Reports
**Goal:** Read-only summary stats and filterable invoice report.

**Checklist**
- [ ] `reports/views.py`: revenue by client, counts by status, outstanding balance
      computed in view from `dm.get_client_invoices()`
- [ ] Summary cards (DaisyUI stat components)
- [ ] Reports table: client, date-range, status filters; HTMX partial refresh;
      server-side pagination
- [ ] Rate card read-only view (reuses `ratecards` template, no edit controls)
- [ ] Role guard: Lead + Admin

**Done when:** Lead can view summary stats, filter the invoice report, and see
the current rate card — all read-only.

---

### Phase 10 — Worker / Operator Form
**Goal:** Simple form for operator submissions (future temperature page).

**Checklist**
- [ ] `workers/views.py`: `GET /workers/form/` renders form; `POST` saves
      submission to Supabase `operator_submissions` table (or JSON file)
- [ ] Fields: lot number, notes, photo upload (stored in Supabase Storage)
- [ ] Success: HTMX swaps form with DaisyUI toast "Submitted!"
- [ ] Role guard: Viewer (operator) + Admin

**Done when:** Operator can submit a form and see the success toast.

---

### Phase 11 — QuickBooks OAuth Routes
**Goal:** Connect, callback, disconnect, and status routes as standard Django views.

**Checklist**
- [ ] `qbo/views.py`:
  - `connect`: builds authorization URL via `QBOAuth.get_authorization_url()`;
    redirects user to Intuit login
  - `callback`: handles `?code=...&realmId=...`; calls
    `QBOAuth.exchange_code()`; stores tokens via `dm.set_qbo_tokens()`; redirects
    to `/qbo/connect/` with success message
  - `disconnect`: POST → `QBOAuth.disconnect()`; redirects back
  - `status` (HTMX partial): returns connected/disconnected badge based on
    `QBOAuth.is_connected()`
- [ ] Env vars: `QBO_CLIENT_ID_DJANGO`, `QBO_CLIENT_SECRET_DJANGO`,
      `QBO_REDIRECT_URI_DJANGO` (sandbox, separate from live Streamlit URI)
- [ ] `QBO_ENVIRONMENT=sandbox` hardcoded for the Django service during migration
- [ ] Role guard: Admin only for connect/disconnect; status badge visible to Admin
      + Accountant

**Done when:** Admin can click "Connect QuickBooks", complete Intuit OAuth flow,
see "Connected" badge, and disconnect — all via Django routes, without touching
the live Streamlit QB integration.

---

### Phase 12 — Render Deployment
**Goal:** Django service live on Render, deploying from `django-migration` branch.

**Checklist**
- [ ] `web/render.yaml` (or new entry in root `render.yaml`): separate service
      named `inco-django-portal`; build command `pip install -r
      web/requirements-django.txt`; start command
      `gunicorn config.wsgi --chdir web`
- [ ] Env vars on Render: `DATABASE_URL`, `DJANGO_SECRET_KEY`,
      `DJANGO_SETTINGS_MODULE=config.settings.prod`, `PYTHONPATH=/opt/render/project/src`,
      `QBO_CLIENT_ID_DJANGO`, `QBO_CLIENT_SECRET_DJANGO`, `QBO_REDIRECT_URI_DJANGO`,
      all Supabase + MS Graph vars
- [ ] `config/settings/prod.py`: `DEBUG=False`, `ALLOWED_HOSTS` from env,
      WhiteNoise for static files, `SECURE_SSL_REDIRECT=True`
- [ ] Run `python manage.py collectstatic` as part of build command
- [ ] Smoke test: login, export CSV, pipeline board, QBO connect flow
- [ ] SSL cert auto-managed by Render

**Done when:** `https://inco-django-portal.onrender.com/login/` loads, all
roles work, CSV export downloads successfully.

---

### Phase 13 — Final Switchover Checklist
**Goal:** Cut live traffic from Streamlit to Django; decommission Streamlit service.

**Checklist (manual, one-time)**
- [ ] All Phase 1–12 "done when" criteria verified on the Render Django service
- [ ] Update Intuit Developer app: add production `QBO_REDIRECT_URI_DJANGO` to
      allowed redirect URIs (keep sandbox URI too)
- [ ] Update `QBO_ENVIRONMENT` env var on Django service to `production`; update
      `QBO_CLIENT_ID_DJANGO` / `QBO_CLIENT_SECRET_DJANGO` to production keys
- [ ] One-time user migration: run `create_django_users` management command
      against production DB to seed `auth_user` from `staff_users`
- [ ] Update incogrp.com SSO/login link (if any) to point to Django URL
- [ ] Merge `django-migration` → `main`
- [ ] On Render: change live service (`inco-staff-portal`) start command to
      `gunicorn config.wsgi --chdir web` (or update deploy branch to `main`)
      **OR** create a new Render service from `main` and swap the custom domain
- [ ] Verify all role logins, pipeline board, QB export, QB OAuth, BOL
      auto-refresh on production
- [ ] Remove Streamlit-specific packages from root `requirements.txt` (optional
      cleanup, low priority)
- [ ] Archive / disable old Streamlit Render service (do NOT delete yet — keep
      for 2 weeks as rollback)

**Done when:** Live URL serves the Django app; all workflows confirmed by a human
tester; Streamlit service kept idle as rollback for 2 weeks, then decommissioned.

---

## 6. Status / Handoff Notes

> Update this section at the end of every session.

**2026-12-15 — Initial plan authored**
- Inventory complete (see commit).
- Branch `django-migration` created; this file is the first commit.
- No code written yet. All phases are `[ ] pending`.
- **Next session:** begin Phase 1 (create `web/`, install Django, wire Supabase,
  implement login).
- **Known risks:**
  - `data_manager.py` uses local JSON files as a cache layer; on Render the
    filesystem is ephemeral. The Django service must ensure `DataManager` is
    initialized in Supabase-only mode (set `USE_SUPABASE=true` env var).
  - `stamp_pdf.py` searches for Windows/Linux system fonts; confirm font path
    works on Render (Linux) before Phase 4.
  - `streamlit-pdf-viewer` is a Streamlit component; not available in Django.
    Use `<iframe src="/invoices/<id>/pdf/">` pattern instead (confirmed in plan).
  - QB production redirect URI change requires Intuit Developer portal access —
    coordinate with account owner before Phase 13.
  - `export_batches` stores full CSV text as a JSON blob in Supabase; for large
    batches this may exceed column size limits. Investigate during Phase 2.
