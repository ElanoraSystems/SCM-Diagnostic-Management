# SCM Enterprise Diagnostic System

Audit and risk-assessment platform for SCM Management Consulting.
Spec: `docs/spec/`. Plan: `docs/IMPLEMENTATION_PLAN.md`.

## Backend (Django + DRF + PostgreSQL)

```bash
cd backend
python3.11 -m venv .venv && .venv/bin/pip install -r requirements.txt
createdb scm_diagnostic
.venv/bin/python manage.py migrate
.venv/bin/python manage.py load_methodology      # seeds methodology v2.0.0 (provisional)
.venv/bin/python manage.py createsuperuser
.venv/bin/python manage.py runserver
.venv/bin/pytest
```

Or `docker compose up --build`.

Demo data for local development only: `DJANGO_DEBUG=1 .venv/bin/python manage.py seed_demo` creates one
consultancy, one client, users (`lee` lead, `ann` assessor, `rev` reviewer, `client_view`, `client_edit`)
and a TF-01 engagement. The password is `DEMO_PASSWORD` or the development default in
`apps/core/management/commands/seed_demo.py`; it refuses to run with DEBUG off.

Participant questionnaire links and one-time codes are sent by email through Django's mail backend
(printed to the console in development; set `EMAIL_HOST`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD` in
production). SMS and WhatsApp use the hook in `apps/questionnaire/services.py` (`MESSAGING_PROVIDER`).

Reports (DOCX with python-docx, PDF with ReportLab, charts with matplotlib) render from an approved
snapshot only. Backups: `manage.py backup_db <file>` (needs `pg_dump`) and `manage.py verify_backup <file>`.

Onboarding: sign in as an engagement lead or methodology administrator and open **Admin** to add client
companies and funders, invite people (they get an emailed link and choose their own password) and link
funders to engagements. The first consultancy user is created with `manage.py createsuperuser` plus an
organisation and role in the Django admin (`/admin/`).

Frontend: `cd frontend && npm install && npm run dev` (proxies `/api` to Django on port 8000).

Evidence files are stored in PostgreSQL by default. Set `STORAGE_BACKEND=s3`
(with `django-storages` installed) to move to S3 later.
