# FeeLens feature map: what matters most, what exists, what is missing

Status on `main` as of 2026-12-02 (after PR #102 and SC-8.32). Ranked by value to Safe Capital: an
analyst must go from a prospect's documents to a cost figure they can defend, and a proposal, in one sitting.
Requirements and measured numbers: [SYSTEM_DESIGN.md](../design/SYSTEM_DESIGN.md) section 11. Backlog: `backlog/tasks/`.

Legend: **Done** works on `main` with tests · **Partial** works with a known gap · **Gap** not built.

## 1. The core promise (without these there is no product)

| # | Feature | Status | Evidence / gap | Story |
|---|---|---|---|---|
| 1 | Upload anything: PDF, scan, phone photo, XLSX/CSV; many files; drag and drop; camera | Done | FR-1, e2e `dragdrop`, `scan` | — |
| 2 | Read holdings and every fee with page + box | Partial | Synthetic statements 100% digital, scans/photos 87-100%; real public fee pages 87-90%; **never tested on real Swiss or Italian bank statements** (pilot is the test) | SC-9.6 (P0), SC-11.1 |
| 3 | All-in cost: ten layers, inclusion graph, unknown never zero, "at least" | Done | `finance/`, cost edge-case matrix | — |
| 3a | Cost on average assets and a cost period per figure | Gap | Product cost uses current value | SC-7.10 |
| 3b | Prospect base currency (not only CHF) | Partial | ECB fallback done (SC-7.11); totals still CHF | SC-7.22 |
| 3c | Implicit costs (FX margin, cash drag, stamp duty) as a separate range | Partial | Spreads and bond mark-ups open | SC-16.4 |
| 4 | Every number opens its source page and decision trail | Done | Trace panel, e2e full run | — |
| 5 | Analyst review: accept, correct, reject, four-eyes approval | Done | FR-5, RBAC, MFA | — |
| 6 | Missing documents: ranked list, letter PDF per bank (marks sent, days open), received-but-still-open flag | Done | e2e `requests` | SC-8.33 |
| 7 | Comparison with the Safe Capital proposal, payback | Done | Same holdings and optimised scenarios | firm tariff PR #40 awaits Ale |
| 8 | Client report PDF in EN and IT, no internal margin; sections, note and branding are options ([REPORT_OPTIONS](REPORT_OPTIONS.md)) | Done | FR-10, test | — |

## 2. Running it every day

| # | Feature | Status | Evidence / gap | Story |
|---|---|---|---|---|
| 9 | **Client scorecard**: cost level, data confidence 0-100 with its four parts, saving, next steps | Done | `pce/scorecard.py`, Costs page fold, client list | SC-7.25 |
| 10 | Per-figure confidence and source tiers (T1-T8) | Done | `finance/claims.py`, score in each number's source panel; totals unchanged | SC-7.13 |
| 11 | Score calibrated on the pilot, shown in the client report | Gap | Needs pilot data and Ale's approval | **SC-7.26 (new)** |
| 12 | Firm overview: cost spread across clients, average confidence, saving pipeline | Done | Above the client list, e2e `firm-stats` | SC-8.32 |
| 13 | Market cost bands with a public source | Researched | No public all-in range for CH or IT private clients; only ESMA fund OCF (L4) and moneyland cheapest Swiss mandates (L1+L4), see docs/research/MARKET_COST_BANDS.md | SC-2.6 Done |
| 14 | CRM home: contacts, pipeline board, funnel, activity | Done | FR-12 | — |
| 15 | Phone and tablet: no sideways scroll, menu, camera scan | Done | e2e `responsive`, `scan` | — |
| 15a | Phone bottom navigation bar, camera capture polish | In progress | Thread "Make FeeLens UI professional and simple" | SC-8.31 |
| 16 | Many documents at once; reading continues after the page closes or the server restarts | Done | `test_jobs`, e2e `jobs` | SC-5.15 |
| 17 | Per-stage timings and a latency gate | Gap | Partly measured | SC-16.6 |

## 3. Going live with real client data

| # | Feature | Status | Evidence / gap | Story |
|---|---|---|---|---|
| 18 | Named users, roles, two-step sign-in, audit of views | Done | SC-11.7, SC-11.8, SC-11.12 | — |
| 19 | Erasure on request, retention job | Done | SC-11.11 | — |
| 20 | Pilot install kit (Docker, HTTPS, encrypted backups) | Blocked | Needs a walkthrough on the pilot machine | SC-11.6 |
| 21 | Egress guard (one outbound client, allowlist, PII block) | Gap | Needs Ale's approval (rule 9) | SC-11.5 |
| 22 | True redaction of exports | Gap | | SC-11.4 |
| 22a | Name and address masking at exits | Partial | Model 99% on synthetic set, not wired to exits | SC-11.9 |
| 23 | Live demo on the latest version | **Blocked on Ale** | Render still deploys the 6 Nov branch (no login, none of the new work) until Ale sets two secrets and switches the branch to `main` | — |

## 4. Housekeeping that misleads today

SC-1.5 (2026-12-03) closed 18 skeleton stories the app already covered, with a test per criterion, and rescoped 8
to their real remaining gap. The board's To Do count is now real work.

## Recommended order

1. Ale: switch the live demo to `main` (item 23) so Safe Capital can open it on a phone.
2. SC-9.6 / pilot: real statements are the biggest unknown.
3. ~~SC-8.33 request tracking~~ done 2026-12-02.
4. ~~SC-5.15 background reading~~ done 2026-12-03.
5. ~~SC-7.13 per-figure confidence~~ done 2026-12-03; then SC-7.26 calibrated client score.
6. ~~SC-8.32 firm overview~~ done 2026-12-03; ~~SC-2.6 market bands~~ done 2026-12-03 (no all-in band exists).
7. ~~SC-1.5 board clean-up~~ done 2026-12-03.
