# SCM Enterprise Diagnostic System — Implementation Plan

Source spec: `docs/spec/SCM_Enterprise_Diagnostic_System_Specification_v2.0_Waste_SMME.pdf` (v2.0, 26 Nov 2026).
Status: plan only. Nothing is built. Items marked **[Proposed]** in the spec need SCM sign-off.

## 1. What we are building

An audit and risk-assessment platform for SCM Management Consulting. Client companies invite SCM; SCM auditors score each management area against graded evidence, write findings, and a reviewer approves. The system produces a health score (EHI), classification, funding readiness (FRI), prioritised interventions and five report types. It is a standalone application (Elanora is the owning company).

## 2. Decisions

| Topic | Decision |
|---|---|
| Backend | Python, Django + Django REST Framework |
| Engine | Pure Python package, `decimal.Decimal` (exact at band boundaries) |
| Frontend | React + Vite + TypeScript, ECharts for dashboard charts |
| Database | PostgreSQL |
| File storage | Database now (`FileBlob` table), configurable to S3 via `STORAGE_BACKEND=database\|s3` |
| Reports | `python-docx`/`docxtpl` (DOCX), WeasyPrint (PDF), `matplotlib` (charts) |
| Auth | Django sessions + groups now; OIDC later |
| Offline | Out of scope (changed from spec) |
| Excel | Out of scope (changed from spec) |
| Branding | SCM logo; palette navy + blue from the logo (Option A, no teal). Exact colours sampled from the logo file at build time |
| Narrative | Templates only, no AI. English first, translation-ready schema |
| Tests | pytest, Playwright; golden fixtures TF-01 |
| Delivery | Docker, CI |

### Spec amendments requiring SCM approval
1. Drop the Excel workbook (spec §9, EX-01..04) and the "two interoperable products" mandate (§2.1).
2. Drop offline field capture and sync (ED-04, §10.3 channel, offline acceptance tests and non-functional target). Photo/GPS capture stays via the browser.
3. Add **client management response** to findings (not in spec; see M11).
4. Cross-product parity test becomes unnecessary (single engine).

### Defaults adopted for open questions
- Sectors: build the five in Exhibit 2; sectors are versioned config; add the remaining six when supplied.
- Maturity: store 0–5; the 1–6 "source levels" are display labels.
- Critical indicator at 0–1 with Grade C evidence: not a cap-triggering gap; raises a mandatory "obtain better evidence" flag and blocks final publication.
- Weights, bands, FRI set, 5% mass-balance threshold, gate set: Annexure B recommended values, versioned config, labelled provisional.
- Domain names D01–D12: keep IDs; placeholder names with a mapping table to official names.
- Legal register: seeded as "unreviewed"; final publication blocked until a reviewer signs off the current version.
- Tier 1→2 escalation funding threshold: per-fund setting.
- Stage 5 re-assessment: 6 and 12 months after EDP approval, then annually.
- Other Elanora modules: adapter interfaces with manual capture fallback.
- Content (72 indicators, 432 actions, overlays, legal register): drafted as [Proposed] seeds for SCM approval; engine is unblocked by the 3 exemplar indicators + TF-01.

## 3. Architecture

```
React web app (responsive, browser camera/GPS for evidence)
        │ HTTPS (session cookie + CSRF)
        ▼
Django + DRF ── services layer ──► engine package (pure Python)
   │  workflow · tenancy · rules · reports
   ▼
PostgreSQL (data, versioned config, FileBlob)   [S3 later via storage setting]
```

Principles
- All authoritative calculation runs server-side in one engine package with no Django imports.
- Configuration is data: indicators, weights, bands, gates, FRI, rules, legal register are versioned records. Historic assessments keep the version they used.
- Tenancy: every record belongs to the SCM organisation and a client company; queries are scoped in a base manager; client/funder roles see approved outputs only.
- Audit trail on all assessment, approval and configuration changes.
- Reports are rendered from an immutable approved snapshot (JSON) so every figure reconciles.

### Storage design
- Custom Django storage backend writes to table `FileBlob(sha256, size, content bytea)`; `Evidence` holds metadata and a file reference.
- Blob content is never loaded in list queries.
- Limits: 10 MB per file; images compressed client-side; ClamAV scan is a pluggable upload step.
- Switch to S3 with `django-storages`; a management command copies existing blobs and rewrites references.

### Repository layout (proposed)
```
backend/
  engine/            pure calculation, gating, rules (no Django)
  config/            Django project settings
  apps/              one Django app per module group (see section 4)
frontend/            React app
docs/                spec, plan, decisions
tests/fixtures/      TF-01 and variants, acceptance cases
```

## 4. Modules

| ID | Module | Scope | Spec refs | Phase |
|---|---|---|---|---|
| M01 | Platform core | Users, roles, client tenancy, audit log, settings, storage backend, branding shell | §10.1, §11.3 | 0 |
| M02 | Methodology library | 72 indicator records, anchors, weights, segment overlays, size-class schedule, gate sets, FRI set, legal register (LR-01), config versioning, seed loaders, admin screens | §3, §5, §7, Annex A | 0 |
| M03 | Calculation engine | Domain/enterprise scores, coverage, banding, classification rules, critical-gap cap, gates, FRI, IPS, maturity gap, calculation trace | §6 | 1 |
| M04 | Engagements | Client companies, sites, tier, segments, size class (provisional flag), roles, targets, enterprise profile | ED-01, §2.2 | 2 |
| M05 | Assessment workspace | Scoring, N/A with rationale, grades, comments, progress counters, missing-evidence filter, Rapid Screen and Standard tiers, escalation rules | ED-03, §4.1 | 2 |
| M06 | Evidence | Upload, SHA-256, GPS/time metadata, grade A–D, access classification, many-to-many links to responses | §5.3, §11 | 2 |
| M07 | Review workflow | Draft → submitted → technical review → returned/approved → published → superseded; no self-approval; reopen invalidates approvals; publication blocks (§14) | §10.1, §14 | 2 |
| M08 | Gates and funding | Gate results with evidence, FRI status, conditions tracking, funder brief hand-off | §6.4–6.5, ED-11 | 2 |
| M09 | Executive dashboard | Heatmap, domain bars, maturity gaps, priority distribution, filters by site/segment/period | ED-08 | 2 |
| M10 | Material flow and KPIs | Tonnage records, mass balance, KPI dictionary and trends, no interpolation of missing periods | §7.4 | 3 |
| M11 | Findings, root causes and management response | Findings, hypotheses, Five Whys, validation tests, reviewer approval of causes; **client management response** per finding (see below) | ED-06, §6.6 | 3 |
| M12 | Recommendations and interventions | Rule matching with precedence, 432 actions, alternatives, VCAM stage tag (mandatory), sequencing gates, action register, approve/reject with reason | ED-07, §8 | 3 |
| M13 | Report studio | Five reports (owner brief, funder brief, full report, VCAM hand-over pack, technical annexure) as DOCX and PDF, template narrative, charts, draft watermark | ED-09, §12–13 | 3 |
| M14 | VCAM and beneficiaries | Beneficiary baseline BP-1..5, competency assessment, IDP and EDP, operational readiness, locked Stage 1 baseline, Stage 5 re-assessment, impact scorecard | §2.4, §4.2, §12.2 | 3 |
| M15 | Integrations | Adapters for Elanora W2W modules with manual fallback, funding hand-off API, imported data graded on entry | §10.2 | 3 |
| M16 | Portfolio and administration | Cohort views with minimum cohort size, benchmarks, retention, exports, methodology releases | ED-12 | 3–4 |
| M17 | Security and operations | POPIA masking, encryption, backups and restore tests, performance tests, deployment | §11.3, §15 | 4 |

### M11 — client management response (addition to spec)
- Each finding can carry a management response from the client: agree/disagree/partially agree, response text, committed action, owner, due date.
- Client users with the client-contributor role can enter responses on findings shared with them; they cannot edit the finding, score or evidence.
- Responses are versioned, time-stamped and kept in the audit log; the auditor can accept, query or reject a response with a reason.
- Responses appear in the full report and technical annexure, labelled as management's view, and never change scores or classification.
- The published snapshot includes responses present at approval time; later responses create a new revision.
- Needs SCM approval as a spec addition.

### M18 — participant self-service questionnaire (addition; source: "SCM Waste to Work Diagnostic Questionnaire (participant edition)", Ed. 1.0)
Decision: participants complete the questionnaire themselves, online. The paper form was designed for officer read-out, so the digital version must be redesigned, not transcribed.
- **Scope:** Parts A–F, plus consent and routing (individual, co-op, Rapid Screen, Standard). Part G stays officer-only and is never shown to participants.
- **Access:** invitation link or one-time code sent by email, SMS or WhatsApp (whichever the participant has; message cost accepted); consent and POPIA notice recorded in-app; no password to remember.
- **UX:** mobile-first, one question per screen, the picture-tick format kept, server-side autosave and resume (data is intermittent, so no offline mode but cheap, small pages), seven languages with English first, large touch targets, "ask for help" that hands over to an officer who completes it on the participant's behalf (recorded as assisted).
- **Co-op rule:** every member completes Part A; one designated respondent completes B–F per business.
- **Data model:** `Participant` (individual, personal data, restricted), `QuestionnaireTemplate/Version`, `Response` (answer, answered-by, mode self/assisted, timestamps). Responses are self-reported and never feed scores directly: they pre-fill the assessment workspace as evidence grade C at most until the officer verifies (Part G).
- **Methodology link:** the 72 B2 questions are stored as participant-facing wording on each indicator (codes D01-SA..D12-V). Domain display names come from the questionnaire. Double-barrelled items are split or reworded before release.
- **Computed, not typed:** Part C totals and the mass-balance and cash checks are calculated by the system; estimates are flagged "E", unknown "?".
- **Agreed form fixes (see `docs/QUESTIONNAIRE_REVISIONS.md`):** 29 double-barrelled B2 questions reworded, "Excel" removed from G3, one reference-number scheme (`P-/E-/A-` with check digit, system-generated), optional gender and disability fields plus derived youth flag (disability handled as POPIA special information). Still open: a rubric for free-text answers (A9, E2, F2).
- Needs SCM approval as a spec addition. Depends on M01, M02, M05, M14.

## 5. Phases and exit gates

**Phase 0 — Foundation and content (spec M0):** M01, M02, CI, branding, config schema and seed loaders, storage abstraction. Exit: SCM signs off the 72 indicators, legal register and weights, or accepts them as provisional.

**Phase 1 — Engine (spec M1):** M03 with golden tests. Exit: every TF-01 result reproduced exactly, plus its three variants and the §15.1 boundary cases (all 0, all 5, all N/A, exactly 20.0 and 40.0).

**Phase 2 — Core audit app (spec M2):** M04–M09. Exit: a full Standard assessment runs from set-up to reviewer approval with evidence.

**Phase 3 — Findings and reporting (spec M3):** M10–M15 (M16 begun). Exit: five report types generate from one approved snapshot; interventions require a VCAM tag; sequencing gates block unsafe actions.

**Phase 4 — Pilot and release (spec M4):** M16, M17. Pilot with at least six enterprises across three segments and three maturity levels. Exit: SCM reviewers approve low-, mid- and high-maturity reports.

No dates or budget are committed, matching the spec.

## 6. Testing and definition of done

- Engine: golden fixtures, property tests for score ranges, Decimal boundary tests.
- API: permission tests per role, cross-tenant access denied, workflow transitions, self-approval blocked.
- Reports: every material figure traces to the snapshot; charts reconcile with tables.
- End-to-end (Playwright): set-up → assess → evidence → review → publish → report.
- Non-functional targets [Proposed]: calculation p95 < 2 s for 72 indicators; standard report < 60 s; 99.5% monthly availability; RPO 24 h, RTO 8 h.
- A module is done when its acceptance tests pass, migrations are reversible, and the audit log covers its writes.

## 7. Risks

- SCM content approval is the critical path; seeds are provisional until M0 closes.
- Many weights and thresholds are [Proposed]; kept as configuration to limit rework.
- DB file storage grows backups; mitigated by size limits and the S3 switch.
- Personal data (reclaimers, workers, beneficiaries) needs masking from Phase 2.
- Self-reported answers can be unreliable (especially Part C numbers); mitigated by assisted mode, officer verification and the grade-C ceiling.
- Spec amendments (Excel, offline, management response) need written SCM approval.
- Reports in two formats can drift; both render from the same snapshot data and share section templates.

## 8. Build status (4 December 2026, nothing committed yet)

All modules M01–M18 are implemented and exercised by 75 automated tests (engine golden tests for TF-01, API and permission tests, report rendering, questionnaire flow). The React screens cover every module and were checked in a browser (sign-in, dashboard, scoring, interventions, participant portal). Two real defects found only by running it: the Vite proxy broke the CSRF origin check, and the participant-code lockout was undone by request transactions; both are fixed and covered.

**Known limits and open items**
- Content is provisional until SCM signs it off: only 3 indicators have authored anchors (the rest use the generic ladder); the 432 candidate actions are the generic ladder plus the nine Exhibit 18 rules; weights, size thresholds and the legal register are seed data (the register blocks final publication until reviewed).
- One-time codes go out by email today. SMS and WhatsApp use a provider hook (`MESSAGING_PROVIDER`) that still needs a real provider and credentials. Questionnaire text is English; the language choice is stored and ready for translations.
- Elanora integration is the staged import API plus manual fallback; there is no live connection because no Elanora API specification was supplied.
- Upload scanning checks file type, size and signature only; plug in ClamAV for real malware scanning.
- Settings (December 2026) replaced the hard-coded configuration: indicators with their anchors and weights, domains, dimensions, bands, segments, sectors and size classes, funding gates, the participant questionnaire (402 seeded questions), action rules, the legal register (with review), dropdown lists (evidence types, access levels, materials, beneficiary roles, languages) and the KPI dictionary are all editable data. Methodology versions can be copied, approved (read-only) and made the default; engagements stay on the version they were created with, in-progress engagements pick up edits, and approved or published results are read from their frozen snapshot. What stays fixed on purpose: the assessment tiers, workflow statuses, evidence grades A–D, VCAM stages 2–5 and user roles, because the calculation engine and permissions depend on them.
- Onboarding is built (now the first tab of Settings): engagement leads and methodology administrators create client companies and funders, invite users by emailed set-password link, deactivate users, and link funders to engagements. Funders see an engagement only after it is linked and published.
- UI redesigned (December 2026): design system with light and dark themes, self-hosted Inter font, sidebar shell, animated login, toasts and dialogs in place of browser prompts, loading and empty states, mobile layout, accessibility basics and reduced-motion support.
- Production setup is in place: gunicorn as a non-root user, WhiteNoise, an nginx frontend image with security headers, a health check that includes the database, and fail-fast configuration. Both images were built and the full stack (database, API, nginx) was run and exercised through nginx, including sign-in under the strict content-security policy; that run caught and fixed an unreadable-logo permissions bug.
- Render deployment is configured by `render.yaml` (web, private API, PostgreSQL). Verified locally with Docker: a first start from an empty database migrates, loads the methodology, creates the first administrator and serves through nginx, and nginx starts and serves the app even when the API's name does not exist yet. The blueprint itself has not been run on Render; the first deploy is the real test.
- Not done: Playwright end-to-end tests and load/performance tests against the 2 s and 60 s targets.
- Tier 3 deep-dive modules are covered by findings, root causes, KPIs and material flow; there are no separate module forms. Stage 5 re-assessment creates scheduled reminders but does not open the next engagement automatically.
