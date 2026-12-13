# Digitising the manual audits: what the system already does

Source documents: the programme diagnostic report (128 pp.), its 10-slide executive summary, and five enterprise
analyses (PTK, Holistic Future Networks, Thabang/Mathokge, Matoboe, Kgodiso). They are samples of the manual
audit. Nothing in them is pre-filled in the system: every figure is entered per engagement and every list is
configurable.

Aim: the client (or an officer, assisted) enters the details, the system scores them by preset rules, and the
report is generated. This table maps each part of the manual audits to what exists, **by purpose, not by name**,
so nothing is built twice.

Legend: **Covered** = exists and does the same job. **Partial** = exists, one piece missing (the missing piece is
named). **Missing** = no equivalent. "Reuse" says which existing module to extend instead of adding a new one.

## A. Enterprise audit (one per hub)

| # | Manual audit section | What already does this (different name) | Status | Action |
|---|---|---|---|---|
| 1 | Identity, owner, location, registration, staffing, education, languages | `Engagement` (+ `profile` JSON, `Site`), `Beneficiary` (BP-1 profile, consent), questionnaire Parts A–B | Covered | none |
| 2 | Participant questionnaire, assisted interview, literacy-sensitive entry, officer-only part | `questionnaire` app: invitations, self/assisted mode, translations, estimate flag, Part G officer-only | Covered | none |
| 3 | Scoring: 12 domains × 6 dimensions, 72 indicators, 0–5 anchors, weights 15/20/20/20/10/15 | `methodology` seed v2.0 + `engine/calc.py` (same domains, dimensions, weights, FRI codes) | Covered | none |
| 4 | Evidence grades A–D, "missing is never zero", coverage rule (80%), seven critical indicators | `Response.grade`, `calc.calculate` (coverage, critical cap, suppression) | Covered | none |
| 5 | "Planning scenario" with P (assumption) cells (Holistic report) | `calc.sensitivity` + report "Rating robustness" (what the headline would be if unscored indicators took each level) | Covered (principled equivalent) | Do **not** add a P score type; it would put guesses into the index. Optionally label the robustness range as the planning scenario in the dashboard |
| 6 | Heatmap by domain × dimension with coverage per domain; domain bars | `charts.heatmap`, `charts.domain_bars` in the full report | Covered | none |
| 7 | Per-indicator rationale pages (Kgodiso D01–D12) | `Response.rationale`, technical annexure | Covered: full report section "Domain by domain" | Done: every indicator with score, target, evidence grade and reasoning; unscored shown as not scored |
| 8 | Dashboard tiles: EHI, classification, coverage, FRI, open critical gaps | `glance()` in `reports/builder.py` | Covered | none |
| 9 | Tile: trading status (confirmed by inspection), current revenue | `MaterialFlow.sales_zar`, `Evidence` (observation), programme `activity` | Covered: `Engagement.trading_status` + basis; revenue from `MaterialFlow.sales_zar` | Done: dashboard card, report KPI and context table |
| 10 | Tile: annual capture tonnes (2.5% of supply), specialist-buyer distance | `MarketModel`, `SupplyArea`, `Buyer`, `market.py` | Covered: market module now works for an enterprise's own `Site` (tab "Market and economics") | Done: capture scenarios, price grid, transport per kg by load, break-even, ambition check |
| 11 | Market page: generation by municipality, capture at 1/2.5/5%, price grid (R2/4.50/8), cost per kg by load, break-even load, ambition vs price check | `market.py` has distances, supply, break-even; `MarketModel.price_per_kg`, `capture_pct`, `target_income_monthly`, `operating_cost_monthly` | Covered: market module now works for an enterprise's own `Site` (tab "Market and economics") | Done: capture scenarios, price grid, transport per kg by load, break-even, ambition check |
| 12 | Financial reconciliation (questionnaire vs inspection, stock, receipts) | `MaterialFlow` (mass-balance variance), `Contradiction`, `Triangulation`, evidence requests | Covered | none |
| 13 | Qualitative analysis, root causes, management view | `QualTheme/QualQuote/Triangulation`, `Finding`, `RootCause`, `ManagementResponse` (all editions) | Covered | none |
| 14 | Risk register 5×5, containment, owners | `delivery/riskregister.py`, `AuthoredRisk`, risk report type | Covered | none |
| 15 | Eight funding gates G1–G8, statuses (Pending / Blocked / Conditional / Not cleared) | `Gate`, `GateResult` (pending / pass / conditional / fail with condition text, due date, evidence) | Covered | The reports' "Blocked / Not cleared" = `fail`; no new state needed |
| 16 | Funding Readiness Index (14 indicators, "not yet ready") | `calc.fri_readiness`, `FRI_CODES` | Covered | none |
| 17 | Intervention priority scores (seven weighted criteria, P1–P4, safety/regulatory override to urgent) | `Intervention.ips_*`, `calc.ips`, `override_p1`, priority set on approval | Covered | none |
| 18 | Support envelope by line, "service envelope, not a grant", tranche conditions | `Intervention.cost_zar`, `funding_line`, `release_condition`; `support_envelope()`; envelope card in Interventions; section in funder brief and full report | **Done** | Built on `Intervention`; no new table. Budgets are set while an action is proposed, and the snapshot carries approved actions only |
| 19 | Decisions requested from the sponsor | `GovernanceItem` kind = decision | Covered | Feed "Decisions required" in the full report from these (today it lists critical gaps only) |
| 20 | Implementation timeline (days 1–60, months 2–3, 4–6, 7–12), owners | `Intervention.start_date/due_date/owner`, `PlanAction.horizon`, roadmap windows | Covered | none |
| 21 | Targets at M3 / M6 / M12 (index, FRI, volume, suppliers, buyers, sales) and re-assessment at days 30/60/90/180/365 | `Checkpoint` + `RoadmapMeasure` (targets per checkpoint, projected index), `Reassessment` | Covered | none |
| 22 | Graduation criteria (e.g. three months positive cash flow) | None as data | Covered: `RoadmapMeasure.kind` (graduation / funnel) | Done: criteria with met date; stages with count, goal and optional conversion; both in the report |
| 23 | Enterprise and individual development plans, competency, effort allocation | `DevelopmentPlan` (EDP/IDP), `PlanAction`, `CompetencyAssessment`, VCAM pack | Covered | The percentage-effort split in the manual report is narrative; no feature needed |
| 24 | Market activation funnel (20 prospects → 10 → 5 → 2 arrangements) | None | Covered: `RoadmapMeasure.kind` (graduation / funnel) | Done: criteria with met date; stages with count, goal and optional conversion; both in the report |
| 25 | Evidence notes, source trail, limitations, evidence still required | `assumptions_section`, `limitations`, `trace_lines`, `EvidenceRequest`, evidence register | Covered | none |
| 26 | Photographic evidence pages (with privacy rule: no personal identifiers) | `Evidence` kind photo with GPS, time, access level, consent flags | Covered: `Evidence.plate` + caption | Done: open, captioned JPEG/PNG photos print as plates in the full report; EXIF removed |
| 27 | Source-precedence rules (sighted beats reported, later beats earlier) | Grades A–D, `participant_answer` kept separate from assessor score | Partial | Rules are method, applied by the assessor. Optional: a warning when a participant answer and an observation disagree (reuse `Contradiction`) |
| 28 | Municipal context (population, households, poverty %) | None | Covered: optional context fields on `SupplyArea` | Done: population, households, poverty %, source; kg per person derived; in both market report sections |
| 29 | Enterprise ↔ programme link ("enterprise-to-site linkage confirmed", name mismatches) | `enterprise_ref` only | Covered: `ProgrammeSite.enterprise` link | Done: programme shows each hub's classification and name check; enterprise report cites programme context |
| 30 | Report layout of the enterprise analysis ("investment case" first page, chapters) | Report types: owner brief, funder brief, full, risk, VCAM pack, annexure | Covered: report type "Investment Case" | Done: built from the existing sections (envelope, gates, market, roadmap, graduation, plates). Rows 7 and 9 stay open |

## B. Programme audit (the 128-page report and slides)

| # | Manual audit section | What already does this | Status | Action |
|---|---|---|---|---|
| 31 | Programme health index, domain bars, 12 programme domains | Programme Edition (methodology P1.0.0), `programme_score` | Covered | none |
| 32 | Delivery vs operating outcomes ("not a nested funnel"), barrier counts, SAPS by district | `site_rollup` (equipped, trading, authorised, barriers, districts), `ProgrammeSite` | Covered | none |
| 33 | Compliance and licensing deep dive (movement, stuck, expiry) | Compliance tracker (`SiteEvent`) | Covered | none |
| 34 | Financial stewardship (grant spent, per enterprise, uncommitted) | `SpendLine`, `UnitBasis` | Covered | none |
| 35 | Market access (19/22 supply sufficient, 15/22 beyond 100 km, hubs) | Market mapping | Covered | none |
| 36 | Recovery trajectory (current → P1 actions → all actions → target) | `calc.project`, `roadmap()` scenarios, checkpoints | Covered | none |
| 37 | Governance framework (design risks, decisions, cadence, ToR) | Governance pack (`GovernanceItem`) | Covered | none |
| 38 | Stakeholder register and responsibility matrix (14C) | None | Covered: `GovernanceItem` kind `stakeholder` | Done: engagement status, role per action (R/A/C/I), one-accountable check, report matrix |
| 39 | Root-cause hypotheses with validation tests | `RootCause` (status, test, result) | Covered | none |
| 40 | Evidence requests and data gaps | `EvidenceRequest` | Covered | none |
| 41 | Executive summary as a 10-slide deck | PDF and Word output only | Covered: report type "Executive Slides" (.pptx) | Done: up to 10 slides from the snapshot, empty ones left out |
| 42 | Workshop confirmation of assumptions, field tests | `QualSource` + `Triangulation` | Covered | none |

## C. What "do not duplicate" rules out

- No second market module: extend the existing one to an enterprise site.
- No new budget table: extend `Intervention` (numeric cost, funding line, release condition).
- No new milestones table: `Checkpoint` and `RoadmapMeasure` already hold M3/M6/M12 targets.
- No planning-score (P) type: the existing robustness range answers the same question without putting guesses into the index.
- No new decisions list: `GovernanceItem` already holds decisions for the client.
- No new questionnaire: the participant questionnaire, assisted mode and officer part exist.

## D. Suggested build order (each step extends what exists)

1. **Support envelope** on `Intervention` plus the funder-brief total (item 18, 19).
2. **Market and economics for an enterprise site** (items 10, 11, 28).
3. **Enterprise ↔ programme link** (item 29), then the hub scorecard in the programme report.
4. **Photo plates** in reports (item 26).
5. **Graduation criteria and activation funnel** as flagged `RoadmapMeasure`s (items 22, 24).
6. **Report template** for the enterprise "investment case" (items 7, 9, 30).
7. Stakeholder kind in the governance pack (item 38); slides last (item 41).

Items marked "verify" in review: rows 7, 9 and 32 were judged from the code, not run end-to-end against these
documents; check them against a real engagement when building.
