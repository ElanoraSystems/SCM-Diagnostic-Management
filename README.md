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

The tests need PostgreSQL (the same engine as production). Point them at a server with `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD` (the database role must be able to create a test database). CI runs the full suite and the migration checks against PostgreSQL 16 on Python 3.11 and 3.13.

## Production deployment

```bash
cp .env.example .env        # then fill in DJANGO_SECRET_KEY, DJANGO_ALLOWED_HOSTS, PUBLIC_URL, DB_PASSWORD, email
docker compose up --build -d
```

The stack is PostgreSQL, the API (gunicorn, non-root, migrations on start-up) and the React app behind
nginx on port 8080. Put TLS in front of the `frontend` service (load balancer, ingress or a reverse proxy
that sets `X-Forwarded-Proto`). Setting `DJANGO_ENV=production` (done by the image) makes the app refuse to
start without a strong secret key and explicit hosts, forces DEBUG off, and enables secure cookies, HSTS,
HTTPS redirect and static-file serving. `/api/health/` checks the database for container health checks.
Back up with `manage.py backup_db` and prove restores with `manage.py verify_backup`; schedule
`manage.py purge_stale` for data retention.

Local development needs none of this: `manage.py` keeps DEBUG on by default.

### Demo data

`python manage.py seed_demo` creates seven fictional clients (published to draft, plus a Rapid Screen) with scores, evidence,
findings, interventions, reports and questionnaire submissions. It runs freely in development (`DJANGO_DEBUG=1`, password
`demo-pass-2026` or `DEMO_PASSWORD`). On a deployment it needs `SEED_DEMO_DATA=1` and your own strong `DEMO_PASSWORD`, and it
refuses if the database holds any engagement that is not demo data (`SEED_DEMO_DATA=force` overrides that for a disposable test database). Approved snapshots are protected in normal use, so prefer a separate demo database; to clear it later, run
`python manage.py backup_db`, then `python manage.py purge_demo` (dry run) and `purge_demo --yes`. That removes the sample
engagements, their sample client companies and the dummy logins, and never touches the methodology. Unset `SEED_DEMO_DATA` and
`DEMO_PASSWORD` first or it is seeded again at the next start. The Blueprint runs it on start-up
when `SEED_DEMO_DATA=1`; it is idempotent.

### Deploying on Render

`render.yaml` is a Render Blueprint for the whole application:

| Resource | Type | What it is |
|---|---|---|
| `scm-web` | Web service (public) | nginx serving the React app and proxying `/api`, `/admin` and `/static` to the API |
| `scm-api` | Private service | Django + gunicorn; runs migrations and first-start setup on every deploy |
| `scm-db` | PostgreSQL | The database; evidence files are stored in it too |

1. In the Render dashboard choose **New > Blueprint** and select this repository (branch `main` once merged).
2. Render asks for the values marked in the blueprint (nothing secret is committed; the secret key is generated for you):
   - `DJANGO_ALLOWED_HOSTS`: the public host name(s), e.g. `scm-web.onrender.com` (add your custom domain, comma separated).
   - `PUBLIC_URL`: the address people use, e.g. `https://scm-web.onrender.com`. It is used in emailed links and for CSRF.
   - `BOOTSTRAP_ADMIN_USERNAME`, `BOOTSTRAP_ADMIN_EMAIL`, `BOOTSTRAP_ADMIN_PASSWORD`: your first administrator.
   - `DEFAULT_FROM_EMAIL`, `EMAIL_HOST`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`: your SMTP service, for invitations and one-time codes.
3. On first start the API migrates the database, loads the methodology and creates the administrator. Sign in at
   your `PUBLIC_URL`, open **Settings > Organisations & people**, and invite an engagement lead and the rest of the team.
   Afterwards delete `BOOTSTRAP_ADMIN_PASSWORD` from the service's environment; an existing user is never changed by it.
4. If you use a custom domain, add it in Render and to `DJANGO_ALLOWED_HOSTS`, and update `PUBLIC_URL`.

Plans and region in `render.yaml` are starting points (`starter` services, `basic-256mb` database, Frankfurt, the
nearest region to South Africa). The first deploy can show the web service starting before the API is ready; nginx looks
the API up when a request arrives, so it recovers on its own.

Demo data for local development only: `DJANGO_DEBUG=1 .venv/bin/python manage.py seed_demo` creates one
consultancy, one client, users (`lee` lead, `ann` assessor, `rev` reviewer, `client_view`, `client_edit`)
and a TF-01 engagement. The password is `DEMO_PASSWORD` or the development default in
`apps/core/management/commands/seed_demo.py`; it refuses to run with DEBUG off.

Participant questionnaire links and one-time codes are sent by email through Django's mail backend
(printed to the console in development; set `EMAIL_HOST`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD` in
production). SMS and WhatsApp use the hook in `apps/questionnaire/services.py` (`MESSAGING_PROVIDER`).

Reports (DOCX with python-docx, PDF with ReportLab, charts with matplotlib) render from an approved
snapshot only. Backups: `manage.py backup_db <file>` (needs `pg_dump`) and `manage.py verify_backup <file>`.

Settings: sign in as an engagement lead or methodology administrator and open **Settings**. Under
*Organisations & people* add client companies and funders, invite people (they get an emailed link and
choose their own password) and link funders to engagements. The other tabs (methodology administrators
can edit, others can view) hold everything the diagnostic is built from: indicators and their score
anchors, scoring structure (domains, dimensions, bands, segments, sectors and size classes), funding
gates, the participant questionnaire, action rules, the legal register, dropdown lists and the KPI
dictionary. All of it is seeded on first start from the shipped defaults and is then data, not code.
Versions are frozen once approved: copy one with *New version* to change it, and approved or
published assessments never change. The first consultancy user is created with `manage.py createsuperuser` plus an
organisation and role in the Django admin (`/admin/`).

Frontend: `cd frontend && npm install && npm run dev` (proxies `/api` to Django on port 8000).

Evidence files are stored in PostgreSQL by default. Set `STORAGE_BACKEND=s3`
(with `django-storages` installed) to move to S3 later.
