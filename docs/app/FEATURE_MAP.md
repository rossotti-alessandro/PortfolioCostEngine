# FeeLens feature map: what matters most, what exists, what is missing

Status on `main` as of 2026-12-25. This is the one list of what works; the gate checks its open rows against the backlog. Ranked by value to Safe Capital: an
analyst must go from a prospect's documents to a cost figure they can defend, and a proposal, in one sitting.
Requirements and measured numbers: [SYSTEM_DESIGN.md](../design/SYSTEM_DESIGN.md). Backlog: `backlog/tasks/`.

Legend: **Done** works on `main` with tests · **Partial** works with a known gap · **Gap** not built.

## 1. The core promise (without these there is no product)

| # | Feature | Status | Evidence / gap | Story |
|---|---|---|---|---|
| 1 | Upload anything: PDF, scan, phone photo, XLSX/CSV; many files; drag and drop; camera | Done | FR-1, e2e `dragdrop`, `scan` | — |
| 2 | Read holdings and every fee with page + box | Partial | Measured numbers: [ACCURACY](../ACCURACY.md). Statements are the weak spot: a person checks every figure. **Never tested on real Swiss or Italian client statements** (the pilot is the test) | SC-9.6 (P0), SC-11.1 |
| 3 | All-in cost: ten layers, inclusion graph, unknown never zero, "at least" | Done | `finance/`, cost edge-case matrix | — |
| 3a | Cost on average assets and a cost period per figure | Gap | Product cost uses current value | SC-7.10 |
| 3b | Prospect base currency (not only CHF) | Partial | ECB fallback done (SC-7.11); totals still CHF | SC-7.22 |
| 3c | Implicit costs (FX margin, spreads, bond mark-ups, cash drag, stamp duty) as a separate range | Done | Shown apart from proven costs | SC-16.4 |
| 4 | Every number opens its source page and decision trail | Done | Trace panel, e2e full run | — |
| 5 | Analyst review: accept, correct, reject, four-eyes approval | Done | FR-5, RBAC, MFA | — |
| 6 | Missing documents: ranked list, letter PDF per bank (marks sent, days open), received-but-still-open flag | Done | e2e `requests` | SC-8.33 |
| 7 | Comparison with the Safe Capital proposal, payback | Done | Same holdings and optimised scenarios; own prices in Settings (SC-11.28) | — |
| 8 | Client report PDF in EN and IT, no internal margin; sections, note and branding are options ([REPORT_OPTIONS](REPORT_OPTIONS.md)) | Done | FR-10, test | — |

## 2. Running it every day

| # | Feature | Status | Evidence / gap | Story |
|---|---|---|---|---|
| 9 | **Client scorecard**: cost level, data confidence 0-100 with its four parts, saving, next steps | Done | `pce/scorecard.py`, Costs page fold, client list | SC-7.25 |
| 10 | Per-figure confidence and source tiers (T1-T8) | Done | `finance/claims.py`, score in each number's source panel; totals unchanged | SC-7.13 |
| 11 | Score calibrated on the pilot, shown in the client report | Gap | Needs pilot data and Ale's approval | **SC-7.26 (new)** |
| 12 | Firm overview: cost spread across clients, average confidence, saving pipeline | Done | Above the client list, e2e `firm-stats` | SC-8.32 |
| 13 | Market cost bands with a public source | Done | Result of the research: no public all-in range exists for CH or IT private clients. ESMA fund costs and the cheapest Swiss mandates only, see [MARKET_COST_BANDS](../research/MARKET_COST_BANDS.md) | SC-2.6 |
| 14 | CRM home: contacts, pipeline board, funnel, activity | Done | FR-12 | — |
| 15 | Phone and tablet: no sideways scroll, menu, camera scan | Done | e2e `responsive`, `scan` | — |
| 15a | Phone bottom navigation bar, camera capture | Done | e2e `responsive`, `scan` | SC-8.31 |
| 16 | Many documents at once; reading continues after the page closes or the server restarts | Done | `test_jobs`, e2e `jobs` | SC-5.15 |
| 17 | Per-stage timings and a latency gate | Gap | Partly measured | SC-16.6 |

## 3. Going live with real client data

| # | Feature | Status | Evidence / gap | Story |
|---|---|---|---|---|
| 18 | Named users, roles with their own pages, two-step sign-in, assigned clients only | Done | SC-11.7, SC-11.12, SC-11.42, SC-11.45 | — |
| 18a | Tamper-evident log of who opened and changed what | Done | SC-11.8, SC-11.44 | — |
| 19 | Erasure on request, retention job | Done | SC-11.11 | — |
| 20 | Pilot install kit (Docker, HTTPS, encrypted backups) | Blocked | Needs a walkthrough on the pilot machine | SC-11.6 |
| 21 | Egress guard (one outbound client, allowlist, PII block) | Done | `pce/egress.py` | SC-11.5 |
| 22 | True redaction of exports | Gap | | SC-11.4 |
| 22a | Name and address masking at exits | Done, not perfect | `pce/pii.py`, `pce/pii_names.py` on every call to an outside model; some names on unseen documents are missed, so outside AI stays off by default | SC-11.9 |
| 23 | Live demo on the latest version | **Blocked on Ale** | Render still deploys the 6 Nov branch (no login, none of the new work) until Ale sets two secrets and switches the branch to `main` | — |
| 24 | A firm can limit people to their own clients | Done | Off by default | SC-11.42 |
| 25 | A senior approves a client's score or sends it back with a reason | Done | | SC-8.58 |
| 26 | PostgreSQL instead of SQLite, with backup and restore | Done | Tested in CI and in containers, not on a real network | SC-11.41, SC-11.43 |

## 4. Helpers

| # | Feature | Status | Evidence / gap | Story |
|---|---|---|---|---|
| 27 | Ask the documents: answers cite printed lines | Partial | The right line is often missed: [QA_SEARCH](../research/QA_SEARCH.md) | SC-21.4, SC-16.9 |
| 28 | Guided tour at the first sign-in | Done | | SC-8.49 |
| 29 | Settings, team, activity log and library screens | Done | | SC-11.36 |

## Recommended order

1. SC-9.6 and the pilot (SC-11.1): real statements are the biggest unknown.
2. Ale: put the current version on a private server (item 23).
3. SC-7.10 average assets, SC-7.22 base currency, SC-11.4 redaction.
4. SC-7.26, once the pilot gives data to calibrate the score.
