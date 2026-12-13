# UX audit

Scope: every top-level screen (Engagements, Portfolio, Settings and its tabs, and the engagement stages Gather, Assess, Findings, Recommendations, Report) walked as an engagement lead, an assessor and a client viewer at 1300 px, with spot checks at 800 px and 390 px. Evidence is screenshots plus automated counts (controls, headings, unlabelled inputs, small targets, overflow, console and network errors). The data was a QA database, so repeated values (every indicator scored 2, "qa" rationales) are partly an artefact; findings that depend on that are marked.

**Not covered:** no sessions with real users, no screen-reader run, no colour-contrast measurement, and the participant (client self-report) flow was not re-walked in this pass. Treat the severities as expert judgement, not measured impact.

Severity: **S1** blocks or misleads the user, **S2** slows or confuses a common task, **S3** polish.

## Summary

| Area | Verdict |
|---|---|
| Navigation | Strong stage model (Gather → Report), but three nested levels on the busiest screen and no way to see "where am I in the whole job" beyond the stage bar. |
| Density | Engagements list, Risk, Actions and Scoring are long undifferentiated scrolls. |
| Consistency | Good shared components; leaks of raw/system wording (`technical_review`, "Ips Missing", Django 404 text). |
| Accessibility | Good baseline (skip link, landmarks, tab roles, labelled controls after the last pass); missing page titles, `h1` on some screens, roving tab focus. |
| Errors and edge cases | Long unbroken text breaks the layout; raw server errors reach the user. |

No console errors or failed requests occurred on any screen except the expected 404 for an engagement the user cannot see.

## Findings

### S1: misleading or broken

1. **Raw server error for an inaccessible engagement.** A client viewer opening `#/e/49/...` sees "No Engagement matches the given query." (Django wording) in a red bar with a bare link. Show "You don't have access to this engagement, or it doesn't exist", say who to ask, and keep the same message for both cases.
2. **Long unbroken text destroys the Engagements list.** An engagement named with a long run of characters makes the table 108,935 px wide; the Client, Tier, Size and Status columns are pushed off-screen on every row, so the list looks like it only has two columns. Fix: `overflow-wrap:anywhere` and `max-width` with ellipsis plus tooltip on names; the same hazard exists in the Settings people table.
3. **Browser tab title never changes.** After sign-in the title is still "Sign in · SCM Diagnostic System". Users with several tabs open cannot tell engagements apart, and screen-reader users get no page-change announcement. Set `document.title` per route ("Dashboard · QA Programme · SCM").

### S2: slows or confuses common tasks

4. **Engagements list has no paging or grouping.** 50 rows is a 5,300 px page. The "Needs your decision" card is good but the list below it has no sort, no column for owner or last-updated, and the reference column wraps over three lines (`G-26-000004-7-R1`). Add paging or "show 25", sortable columns, a non-wrapping reference, and remember the last filter.
5. **Recommendations is a flat list of 72 near-identical sentences.** Every action begins "Structured: apply …" and carries the same trailing clause. The reader cannot tell what matters. Group by domain with collapsible sections, show the first sentence plus an expander for rationale, and put owner/due date as columns. (Part of the repetition is QA data, but the structure would still be 36 items in the High band.)
6. **Risk page repeats the same information four times** (summary tiles, "Where to act first", matrix, heat map, then a 12-item card list ending in "Show all 72"). Heading count is 36 and button count 125. Keep tiles, matrix and heat map; fold "Where to act first" into the card list's first group; collapse each problem card to one line by default.
7. **Scoring screen: seven controls per indicator, 72 indicators.** Score buttons, evidence grade, target, critical flag, not-applicable and a rationale box all show at once for every indicator. Offer a compact row (score, grade, one-line rationale) that expands on focus, a "next unscored" button, and keyboard shortcuts 0 to 5. The domain chips already show progress; add a "Next domain" button at the bottom of each domain so the user is not scrolling back up.
8. **Three levels of navigation on the busiest screen.** Stage tabs, then workspace tab groups, then 12 domain chips. Users must keep a mental map of all three. Mitigated by the grouped tabs and completion dots added earlier; further relief: breadcrumb text in the page heading ("Assess › Scoring › Finance and funding"), and sticky tab groups on scroll.
9. **Dashboard visual encoding.** In "Domain scores" and "Maturity gaps vs targets" the number sits on its own line under each bar, so each row costs two lines and the eye has to pair them. Put the value at the end of the bar on the same line. The sixth KPI tile ("Total maturity gap") wraps alone onto a second row; use a 6-up grid at this width or move it into the gap card. The heatmap is clipped on the right (the sixth dimension is cut) and needs either a smaller cell width or a visible scroll hint.
10. **Review and approval: unclear order of actions.** The decision buttons (Publish final / Reopen / Publish as provisional) sit above the checks that decide whether they are allowed. Put the checks first, disable the buttons with the reason shown beside them, and label the comment box (two inputs on this page have no accessible name).
11. **System words reach the user.** "technical_review" and "draft → submitted" in the history table, badges "Ips Missing" (should be "IPS missing") and "Critical Evidence" produced by automatic title-casing, and a blocker line that runs two sentences together ("…have not been reviewed A methodology administrator…"). Map statuses to display labels in one place and stop auto-capitalising badge text for free-form messages.
12. **Toast covers content.** The "Welcome back" toast sits over the list's right edge and, on the new-engagement form, over the Scope field. Move toasts to a corner that never overlaps primary controls or auto-dismiss sooner, and make them dismissible.
13. **New engagement form is one long page with nine segment checkboxes before the key numbers.** Name, client, edition, tier, sector, nine segments, FTE, turnover, funding, scope. Group into "Who and what" and "Size and funding", mark which are required, and put the Create button in a sticky footer.
14. **Settings has nine tabs and a flat people table.** The people table gives each user a tall row with only a username visible at this width; role and organisation are hard to find. Show name, role, organisation and last sign-in in a compact table with a role filter, and group the nine tabs (People, Methodology, Reference).
15. **Findings navigation naming is inconsistent.** The same tab is "Findings and working detail" for staff and "Shared findings" for clients; the stage is "3. Findings" but the sub-tab "Dashboard". Align labels and use one noun.

### S3: polish

16. Stage tabs are numbered but nothing says what a completed stage looks like; reuse the completion dots on the stage tabs.
17. Tab lists have every tab as a separate Tab stop; use a roving tabindex so Tab leaves the list (arrow keys already work).
18. Pages lack an `h1` for the enterprise engagement views (only the programme view has one). Use the engagement name as `h1` everywhere.
19. The tab "Delivery tracking: off" pill is a button in the tab order before the main tabs but looks like a status badge; give it a visible control affordance or move it into settings.
20. Mixed empty-state styles ("Nothing here yet.", "None recorded.", "No sites.") with different tones; use one pattern: what is missing, why it matters, the next step.
21. Small targets: Settings has 28 controls under 30 px; the Reports page 14. Raise inline link-buttons to a 32 px minimum hit area.
22. Reference codes (`G-26-…`, `P02-G`) appear without explanation in blockers and actions; add a hover/tap tooltip with the indicator name.
23. Unsaved-changes guard works, but the confirm text is generic; name the form that has changes.
24. Dates in tables use ISO with time (`2026-12-11 15:43`) while elsewhere they are "11 Dec 2026"; use `niceDate` everywhere.

## What works well (keep)

- The stage bar plus status chips give a clear sense of the workflow.
- "Needs your decision" on Engagements surfaces work that is waiting.
- Reports as audience/purpose cards with progress feedback.
- Grouped workspace tabs with completion dots and the collapsible readiness checklist.
- Colour is never the only signal in the heat maps (values are printed, critical items are marked).
- Skip link, landmarks and dialog semantics are present.

## Suggested order of work

1. Quick wins (about a day): findings 1, 2, 3, 11, 12, 21, 24.
2. Reading load (two to three days): 4, 5, 6, 9, 10.
3. Task flow (larger): 7, 8, 13, 14, 15, and the S3 items.
4. Validate with 3 to 5 real assessors working through one engagement, because the biggest risk (scoring 72 indicators) can only be judged by watching people do it.

## Status (all 24 findings addressed)

Re-crawled with the same script: Engagements page 5,312 px → 2,966 px, Risk 5,770 → 3,849, no unlabelled controls on any screen, small targets on Settings 28 → 0, no console errors.

| # | Result |
|---|---|
| 1 | Fixed: friendly "You can't open this engagement" state with next step |
| 2 | Fixed: names clip with a tooltip, long text wraps in cells, list columns stay visible |
| 3 | Fixed: per-screen page titles (Engagements, Settings, Portfolio, and `Page · Engagement`) |
| 4 | Fixed: sort control, 25 at a time with Show more / Show all, non-wrapping reference |
| 5 | Fixed: actions grouped by priority then domain; only the top priority open; metadata shortened |
| 6 | Fixed: problem cards collapsed by default (open when filtered) |
| 7 | Fixed: Next/Previous domain, compact rows (grade only; target, red flag and N/A fold into an expander that opens when set), and 0 to 5 key shortcuts on a focused row |
| 8 | Fixed: breadcrumb shows stage and page; the workspace tab groups stay pinned (compact) while scrolling on wide screens |
| 9 | Fixed: bar values inline, six KPI tiles on one row, heatmap fits |
| 10 | Fixed: checks first, then Decision; reason shown for blocked final publish; comment inputs labelled |
| 11 | Fixed: one status-label helper, check labels ("IPS missing"), sentence-ending punctuation |
| 12 | Fixed: toast moved to bottom centre |
| 13 | Fixed: form grouped (Who and what / Kind of enterprise / Size and funding), sticky Create bar |
| 14 | Fixed: grouped tabs, clipped values, readable roles, search and role filter |
| 15 | Fixed: "Detailed findings" for staff and clients |
| 16 | Fixed: Assess and Report stage tabs show completion dots (the other stages have no meaningful completion state) |
| 17 | Fixed: roving tabindex on tab lists |
| 18 | Fixed: heading falls back to the reference when the name is blank |
| 19 | Fixed: the tracking control is a labelled on/off switch |
| 20 | Fixed: one "No X yet." wording across tables |
| 21 | Fixed: 32 px minimum for inline link buttons, chips and tabs |
| 22 | Fixed on Review: indicator codes in checks carry the indicator name on hover or focus |
| 23 | Fixed: the prompt names the section with unsaved changes |
| 24 | Fixed: all tables and notes use one date style |
