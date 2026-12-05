# SCM Enterprise Diagnostic System — QA Report

Date: 2026-12-05 · Branch `claude/epic-pascal-d63t14` · Tester: automated QA (Claude) · **No application code was changed; defects are reported, not fixed.**

## 0. Fix status (added after the fixes)

All 9 confirmed bugs were fixed in the follow-up commit; regression tests are in `backend/tests/test_qa_fixes.py` (48 cases) and the QA scripts were re-run against the fixed code (`docs/qa/evidence/rerun*.out`).

| Bug | Fix | Verified |
|---|---|---|
| BUG-01 | New `apps/core/validate.py` validators on every endpoint listed; DRF `EXCEPTION_HANDLER` (`apps/core/exceptions.py`) maps Django `ValidationError`→400 and `ObjectDoesNotExist`→404; unknown indicator/gate codes now 404; missing `to`/`text` keys no longer `KeyError` | QA re-run: no 500 left on these inputs; unit tests |
| BUG-02 | `target` validated 0–5 at entry; risk engine also clamps legacy bad data so approval cannot crash | test with legacy `target=99` row approves |
| BUG-03 | `load()` now refuses funders by default; only dashboard, gates, engagement summary, methodology catalogue and reports (still filtered to the funder brief) opt in | test checks 14 endpoints return 403/404 for a funder. **Correction:** the CSV score export for *client viewers* is intended (rationale column withheld) so R07 was a false positive and is not a bug; only the funder access was. |
| BUG-04/05 | One shared `_clean_engagement()` for create and update; length, range, date-order, finite-number, choice, email/username, channel/destination/language checks; participant numbers must be finite and below 1e15 | parametrised tests (20 create + 20 update cases) |
| BUG-06 | A user can no longer change their own role | test |
| BUG-07 | Revoke returns 404 for unknown invitations and writes an audit entry | test |
| BUG-08 | Risk list grid/card `min-width:0`; badges may wrap | Playwright: mobile scrollWidth 390 = viewport |
| BUG-09 | Portfolio route is gated by role in the SPA, so clients no longer trigger the 403 | Playwright: no failed requests |

Judgement calls: a hand-typed `enterprise_ref` is still allowed (it is how a second round R2 is created) but must be 1–30 letters, numbers, `.`, `_`, `-`; response `rationale` is capped at 20 000 characters. The concurrent-create failures were SQLite locking; `next_ref()` already uses `select_for_update` inside a transaction, so it should be safe on PostgreSQL (still to be confirmed there). V37 (foreign-organisation assessor) was a false alarm.

## 1. Scope, environment and method

| Item | Detail |
|---|---|
| System under test | Django + DRF API, React/Vite SPA, report generator (ReportLab/python-docx) |
| Environment | Sandbox. Isolated **copy** of the demo database (SQLite) served on port 8100; Vite dev server proxied to it. Production and the original demo DB were never touched. All test data were created in the copy with test accounts (`lee`, `ann`, `rev`, `admin_m`, `client_view`, `view_acme`, `funder_view`). |
| Browser | Chromium (Playwright), 4 viewports: desktop 1440×900, laptop 1024×768, tablet 768×1024, mobile 390×844 |
| **Major limitation** | **No PostgreSQL in the sandbox.** SQLite does not enforce `max_length`/numeric width and locks under concurrent writes. Length/width and concurrency findings are therefore *potential risks*, not confirmed bugs, and are labelled so. |
| Harness | `docs/qa/evidence/qa_api*.py` (API), `qa_ui.js` (browser sweep); raw results `api*.json`, `ui_sweep*.json` |

Methods: API tests asserting status code **and** body/DB state (not "HTTP 200 = pass"); direct SQL integrity queries on the QA DB; role matrix; browser sweep of every route per role and viewport capturing console errors, failed `/api` requests, horizontal overflow and "undefined/NaN/[object" text; PDF/DOCX generation with unicode/HTML/RTL data; timing of 19 endpoints.

## 2. Modules and features exercised

Engagements (list/create/update/validation) · Scoring responses · N/A approval · Gates · Workflow (draft→submitted→review→approved→published, returned) and segregation of duties · Evidence upload/download/verify · Review comments · Dashboard / Risk / Action plan / Findings (read paths) · Reports (owner, funder, full, risk, VCAM; PDF + DOCX) · Invitations and participant portal (token + one-time code, consent, answers, check, submit, lockout, revoke) · Users / organisations / settings RBAC · Authentication (login, throttle, CSRF, anonymous access) · Role-based UI navigation · Responsive layouts · Performance timings · Data integrity.

## 3. Results summary

| Measure | Count |
|---|---|
| API/security test cases executed | **262** (6 scripts) |
| Passed | 175 |
| Failed (recorded) | 87 → after triage: **~60 true failures** collapsing to the 9 defects below; **~27 invalid tests** (my harness errors: wrong field name `body` vs `text`, wrong consent payload, session token taken from the wrong invitation, role/org mismatch, cascade from BUG-02). Invalid tests were corrected and re-run manually; their original rows stay in the JSON for transparency. |
| Blocked | 0 hard-blocked; 2 limited by environment (SQLite: field-length overflow; concurrency) |
| Browser route checks | **912** (672 + 240 page loads: 6 roles × 4 viewports × ~28 routes, plus a targeted client/funder pass on their own engagements) |
| Browser results | 0 uncaught page errors; 0 "undefined/NaN/[object" text; horizontal overflow in **1 place** (BUG-08); every non-200 API response seen in the browser was an *expected* denial (403 portfolio / 404 other-tenant engagement for a client user) |
| Confirmed bugs | **Critical 0 · High 3 · Medium 4 · Low 2** |
| Potential risks (not confirmed bugs) | 6 |

## 4. Confirmed bugs

Format: ID · Module · Category · Severity · Environment (all: QA copy of demo DB, SQLite, `runserver`, API as stated user) · Preconditions · Steps · Expected · Actual · Evidence · Root cause · Fix.

### BUG-01 · High · API robustness — unhandled bad input returns HTTP 500 (HTML page)
- **Module:** Engagements, Responses, Gates, Transition, Comments, Evidence, Participant answers. **Category:** validation / error handling.
- **Preconditions:** logged in as the role allowed to call the endpoint (e.g. `lee`, `ann`).
- **Steps / Actual (each returns `500 text/html` with a Django traceback page):**
  - `POST /engagements/` or `PATCH /engagements/{id}/` with `tier:"x"|null`, `fte:-5|"abc"`, `turnover:"abc"|"NaN"`, `funding:"abc"`, `period_start:"2026-13-45"`.
  - `PUT /engagements/{id}/responses/{code}/` with `score:"abc"`, `target:"abc"`, `red_flag:"maybe"`; unknown indicator code `ZZZ99`.
  - `PUT /engagements/{id}/gates/{code}/` with `due_date:"not-a-date"`, `"2026-13-45"`, `evidence:["a"]`; unknown gate `NOPE`.
  - `POST /engagements/{id}/transition/` with `{}` or `{"to":"bogus"}`.
  - `POST /engagements/{id}/comments/` with `{}` (field `text` missing).
  - `POST /engagements/{id}/evidence/` with `evidence_date:"31-31-2026"` or `gps_lat:"abc"`.
  - `PUT /p/answers/` (participant) with `value:"NaN"`, with an answer entry that is not an object, or `answers` that is a list.
- **Expected:** `400` JSON with a field message (or `404` for unknown codes).
- **Evidence:** `docs/qa/evidence/api2.json`, `api3.json`, `api4.json`, `api6.json` (V03–V14, V28–V32, S03/S13/S15/S23, G04–G06/G10, T01/T02, C03, E08/E09); tracebacks: `ValueError: invalid literal for int()`, `KeyError: 'to'`, `KeyError: 'text'`, `ValueError: 'bogus' is not a valid Status`, `ValueError: month must be in 1..12`, `django ValidationError` (uncaught), `Decimal InvalidOperation` (NaN), `Response.DoesNotExist`, `IntegrityError: CHECK constraint failed: fte`.
- **Root cause:** services read `request.data` directly (`int()`, `request.data["to"]`, `Model.save()` without `full_clean`), with no serializer layer; Django's `ValidationError`, `ObjectDoesNotExist`, `KeyError` and `ValueError` are not translated to DRF errors.
- **Fix:** add input serializers (or per-field validators) for these endpoints; register a DRF `EXCEPTION_HANDLER` that maps `django.core.exceptions.ValidationError`→400 and `ObjectDoesNotExist`→404; use `get_object_or_404` for code lookups.
- **User impact:** the SPA shows a friendly message, but API clients get HTML tracebacks; also floods error logs.

### BUG-02 · High · Data integrity — out-of-range `target` blocks approval
- **Module:** Scoring → Workflow. **Preconditions:** engagement in draft; assessor.
- **Steps:** `PUT …/responses/D01-C/ {"score":3,"grade":"B","target":99}` → `200` (accepted). Submit, start review, approve.
- **Expected:** `400` "Target must be 0–5" at entry; approval succeeds.
- **Actual:** save accepted (DB row has `target=99`); `POST …/transition/ {"to":"approved"}` → `500`, `KeyError: 99` in `engine/risk.py:102 LIKELIHOOD[max(score, req)]` via `build_snapshot_data → snapshot_extras → register`. The engagement cannot be approved until someone edits the value (and the same data probably breaks Risk page rendering).
- **Evidence:** `api3.json` S14/T10/T11; server log; SQL `select target from assessments_response where target>5` → `(22, 99)`.
- **Root cause:** `save_response` range-checks `score` but not `target`; the risk engine indexes a fixed table with it.
- **Fix:** validate `0 ≤ target ≤ 5` (integer) in `save_response`; make `rate()` clamp/guard.

### BUG-03 · High · Authorization — funder can read data the spec withholds
- **Module:** Delivery/Assessments read APIs, export. **Preconditions:** `funder_view` (funder org) on a published engagement it funds.
- **Steps:** `GET /engagements/2/interventions/`, `/plans/`, `/baseline/`, `/export/` (CSV of indicator-level data), responses-derived data.
- **Expected (spec §10.1):** funder sees gate status, FRI and the funder brief only; annexures only with `owner_consents_annexures`. (The `dashboard/` endpoint *does* restrict funders — the other endpoints do not.)
- **Actual:** all return `200` with full content; the CSV export is also readable by `client_viewer`.
- **Evidence:** `api1.json` R06, R07, R08.
- **Root cause:** funder restriction was implemented only in `Dashboard`; other read views use `load()` which grants any user with access to the engagement.
- **Fix:** central policy helper (`can_read(user, eng, resource)`) applied to every read view; deny-by-default for funder organisations; add a test per endpoint. *If the product owner decides the clients should see the export, update spec and tests so the behaviour is intentional.*

### BUG-04 · Medium · Validation gaps on engagements (accepted bad data)
- **Actual (all `201/200`):** blank `name`; 300- and 10 000-char names; negative turnover; `period_end` before `period_start`; `profile` that is a string; free-text `enterprise_ref` (`"X"`) with no format or uniqueness check; **PATCH** accepts unknown `segments` (`["ZZ"]`) and `sector` (`"Nope"`) that the create path rejects.
- **Evidence:** `api2.json` V02, V08, V12, V15, V17, V18, V91, V33–V36; direct check after PATCH: `segments: ['ZZ'] sector: Nope`.
- **Root cause:** validation lives only in `create_engagement`; `update_engagement` and several fields skip it; no DB `CheckConstraint`s on dates/turnover.
- **Fix:** one shared `clean_engagement()` used by create and update; add model constraints; require non-blank name ≤ field length.
- *(Note: foreign-organisation assessor is correctly ignored — V37 was a false alarm.)*

### BUG-05 · Medium · Validation gaps on other inputs
- Evidence: `grade:"Z"` stored (E12 → DB shows grade `Z`); GPS `999/999` stored (E10 → DB confirms); gate `status:"bogus"` accepted `200` (G02); response `score:2.5`→stored `2`, `score:true`→`1` silently coerced (S04, S08); empty review comment `""` stored (C02); user creation accepts email `a@`, username with spaces, a 300-char username (U01–U03); invitation accepts channel `pigeon`, SMS destination `abc`, language `xx`, 1000-char name (I04, I05, I07–I09) — for an unknown channel the message is only printed to the console but the invitation is recorded as sent; participant numeric answers accept `Infinity`, `1e999` and 60-digit numbers (these are stored).
- **Root cause:** same as BUG-04 — allow-lists exist for evidence `kind`/`access` but not for grade, gate status, channel, language; numeric cleaning uses `Decimal()` without `is_finite()`/magnitude bound.
- **Fix:** choice validators, `Decimal.is_finite()` and max magnitude, email/username validators (`validate_email`, Django `UnicodeUsernameValidator`), channel/destination consistency check.

### BUG-06 · Medium · Last-lead lockout / privilege self-demotion
- `PATCH /users/1/ {"role":"assessor"}` as that same lead → `200`. The only engagement lead can demote themselves (self-*deactivation* is blocked, role change is not), leaving no one able to administer users. Evidence: `api5.json` U10. **Fix:** block changing own role (and removal of the last admin).

### BUG-07 · Medium · Revoke endpoint silently succeeds for unknown invitation
- `POST …/invitations/999999/revoke/` → `204`; the `update()` matches zero rows with no check. Also no audit record. Evidence: `api6.json` PA21. **Fix:** `get_object_or_404`; log `revoke`.

### BUG-08 · Low · Mobile layout — horizontal overflow on Risk heat map
- Roles: all staff. Viewport 390 px, `#/e/2/risk`: `scrollWidth 429 > 390`; the element `.rk-card.rk-critical` (and its header/strong text) extends to x=429 px, producing sideways scroll. Evidence: `ui_sweep.json` (4 staff roles), screenshot `screens/BUG_mobile_risk.png`. Other 29 routes × 4 viewports × 6 roles had no overflow. **Fix:** `min-width:0` / `overflow-wrap:anywhere` on risk cards; check long indicator names.

### BUG-09 · Low · Client user can open a staff-only URL and triggers 403 in console
- `client_view` at `#/portfolio` renders the friendly "Staff only." page but the SPA still calls `/api/portfolio/` first → two `403` console errors per load. Harmless but noisy. **Fix:** gate the fetch by role before requesting.

## 5. Potential risks (NOT confirmed bugs)

1. **Concurrent engagement creates** returned 5×`500` out of 6 (`database is locked`). This is SQLite write locking in the sandbox; on PostgreSQL the reference counter row (`core_refcounter`) is the thing to review. **Unconfirmed; retest on PostgreSQL.**
2. **Field-length overflow** (BUG-04/05 inputs of 300–10 000 chars) will raise `DataError` → 500 on PostgreSQL (SQLite hides it); related: huge numeric values stored in SQLite made `GET /engagements/` return 500 for every user. Retest on Postgres.
3. **Login throttle is per IP (20/h)**: several users behind one office NAT can lock each other out; a throttled attacker can lock out a real user's IP.
4. **`/p/check/` is unauthenticated-callable by design** (computes totals only); keep it free of data lookups.
5. **List endpoints are not paginated** (`GET /engagements/` 33 KB for ~30 rows; `risk` 65 KB, `interventions` 46 KB). Fine now; will degrade with portfolio growth.
6. **Free-text text inputs** (rationale 100 KB, comments 200 KB) accepted without size cap; stored XSS payloads (`<script>`) are stored verbatim — React escapes on output and report builders escape, but check any future `dangerouslySetInnerHTML`.

## 6. Verified working (selected; not exhaustive)

Anonymous access blocked; CSRF enforced; wrong/forged participant tokens rejected; participant lockout after repeated wrong codes (the correct code is also refused afterwards); revoked invitations stop working (start and existing sessions → 401); cross-tenant engagement/evidence/invitation access → 404/403; client cannot score/submit/upload/comment/read events and audit; reviewer cannot score; assessor cannot start review, verify evidence or publish; **self-approval blocked** (reviewer = assessor → 403); double approval blocked; approved/published engagements immutable (score edit, PATCH → blocked); scores 6/−1/1e30 rejected; N/A needs rationale; evidence: `.exe`, empty, 60 MB, extension/content mismatch, bad kind rejected; path-traversal filename sanitised (`passwd.pdf`); evidence from another engagement not downloadable via wrong path; SQL-injection-style filter safe; settings writes admin-only; duplicate usernames (case-insensitive) rejected; all five report types generate as valid PDF and DOCX with unicode/HTML/RTL/long text (0.2–2.3 s).

## 7. Data integrity (SQL on QA copy)

No duplicate engagement references, no orphan responses, every approved/published engagement has a snapshot, no self-approved engagement, no duplicate usernames, scores all within 0–5, audit rows written for score/gate/evidence/transition/invite/login/report download. Found: `target=99`, evidence grade `Z`, GPS out of range, blank-named engagement, period_end < period_start (all consequences of BUG-02/04/05).

## 8. Performance (median of 5, sandbox single-thread dev server, 8–30 engagements)

All 19 read endpoints 10–164 ms (slowest: `interventions` 164 ms / 46 KB; `dashboard` 80 ms). Report generation: 0.2–2.3 s (`full` 1.3–2.3 s). 40 dashboard GETs with 20 in parallel: all 200, total 6.1 s, max 4.2 s — `runserver` is single-process, so this is **not** representative of production (gunicorn). No production-scale load test was run.

## 9. Console / backend log explanation

Browser: 0 uncaught errors; 68 console error lines in sweep 1 and 4 in sweep 2 are the expected 403/404 responses of tenant/role denials (client opening Acme's engagement or `#/portfolio`). Backend: 38 tracebacks, all attributed to BUG-01/02 (input errors) or the SQLite lock (risk 1).

## 10. Areas NOT tested / needing more testing

PostgreSQL-specific behaviour (lengths, concurrency, migrations on real data); production deployment (Render, HTTPS, cookies flags, static files, email/SMS delivery); DOCX/PDF visual review on every report type (only generation validity and one PDF type were visually reviewed earlier); delivery sub-modules in depth — findings/root causes, management responses, intervention decisions, development plans, beneficiaries/competency/IDP, KPI observations, material flow, imports (`imports/validate|commit`), funding handoff, re-assessment; settings write paths beyond RBAC (indicator/anchor edits, version publish, legal register review); methodology version immutability; accessibility audit (keyboard/screen reader/contrast); cross-browser (Firefox/Safari); real touch devices; session expiry/idle timeout; file upload virus scanning; load/stress at production scale; localisation of participant questionnaire languages; backup/restore. **Testing is therefore not complete** for these modules.

## 11. Recommended fix order

1. BUG-02 and BUG-01 (500s; one exception handler + serializers removes most of them).
2. BUG-03 (authorization policy centralisation).
3. BUG-04/05 (shared validation, constraints).
4. BUG-06, BUG-07, then BUG-08/09.
5. Re-run `docs/qa/evidence/qa_api*.py` against PostgreSQL to close risks 1–2.

## 12. Evidence index

`docs/qa/evidence/api1–6.json` (all assertions with detail), `ui_sweep.json`, `ui_sweep2.json` (per route/role/viewport), harness scripts, screenshots in `docs/qa/screens/` (`BUG_mobile_risk.png` plus desktop/mobile/funder reference captures).
