# QA tester and LLM judge

Story: SC-9.13. First run: 2026-12-16 on `main` 71344d9. Data: the SC-16.3 pack only (two SYNTHETIC
statements of a fictitious family plus the issuers' public KIDs). No client data, no hosted model on
anything but that pack.

The question it answers: does FeeLens work the way a careful person would expect, on every screen, in
English and Italian, on a desktop and a phone, including the PDF the client receives?

## How to run

```bash
cd backend && uv run python -m pce.evaluation.realistic.pack ../var/fullrun     # once (needs var/specimens)
cd ../frontend && PCE_QA=1 pnpm exec playwright test tests/e2e/qa-tester.spec.ts  # ~3 min, 4 configurations
cd ../backend && uv run python -m pce.evaluation.qa_judge ../artifacts/qa/run --judge agent
```

- `--judge none`: deterministic checks only. `--judge agent`: writes one packet per functionality to
  `artifacts/qa/run/packets/`; a Claude Code session (one sub-agent per group of packets) opens every
  screenshot and PDF page and writes `verdicts/<id>.json`; run the command again to build `report.md`.
  `--judge anthropic`: the same packets through the Messages API (`ANTHROPIC_API_KEY`, through
  `pce.egress`, screenshots only, no screen text).
- The tester never runs in the normal e2e suite or CI: it skips without `PCE_QA=1`.

## What is judged

| Layer | What | Where |
|---|---|---|
| Tester | New prospect, upload 16 files, a document, review, costs, trace (headline, a fund line), compare, client report, internal, settings, client PDF. Per step: screenshot, visible text, console errors (React templates filled), failed requests, sideways scroll, time. A step that fails is a finding, not a crash. | `frontend/tests/e2e/qa-tester.spec.ts` |
| Checks (proof) | Failed steps; console errors; 5xx (major) and 4xx (minor) requests; sideways scroll; raw tokens (`None`, `NaN`, `undefined`); zero ranges (`CHF 0 to CHF 0`); English left in Italian; headline = engine total; client report and PDF: planted IBAN / account / AHV absent, no margin, total shown. | `pce/evaluation/qa_judge/checks.py` |
| Judge (opinion) | 5 criteria on every screen (works, answer first, plain language, language, layout) plus per functionality: correct total, missing not zero, no double count, no invented fee, traceable, fair comparison, client safe, report numbers, readable. Scored 0-4 per configuration with the evidence seen. | `pce/evaluation/qa_judge/rubric.py` |

Pass: no blocker and a mean of at least 75/100. The rubric quotes CLAUDE.md, `finance.md`, `privacy.md`
and `frontend.md`; it adds no rule of its own.

## First run, 2026-12-16, `main` 71344d9

Pack: 16 files, engine total CHF 54,526.22 (157.4 bps of CHF 3,464,369.62), 2 KIDs missing (their funds
must show as not determined). 4 of 4 configurations driven to the end; every step done. Judge: Claude
Opus 5.5 sub-agents (agent mode), 3 in parallel plus one re-judge of the trace after a tester fix.

| Functionality | en-desktop | en-phone | it-desktop | it-phone | Mean | Verdict |
|---|---|---|---|---|---|---|
| Sign-in home (CRM) | 83 | 83 | 79 | 79 | 81 | PASS |
| New prospect and document upload | 57 | 54 | 54 | 50 | 54 | FAIL |
| Values to check (review queue) | 65 | 60 | 60 | 55 | 60 | FAIL |
| Current costs dashboard | 75 | 69 | 75 | 67 | 72 | FAIL |
| Trace a number to its source | 79 | 75 | 75 | 62 | 73 | FAIL |
| Compare with the proposal | 67 | 58 | 58 | 50 | 58 | FAIL |
| Client report (screen and PDF) | 66 | 66 | 59 | 59 | 63 | FAIL (4 blockers) |
| Internal economics (analyst only) | 88 | 83 | 83 | 79 | 83 | PASS |
| Firm settings | 88 | 88 | 83 | 83 | 85 | PASS |

What holds (checked by script, confirmed by the judge): the headline equals the engine to the franc in all
four runs; layers and the billed/fund split add up; the fund line traces to `299,915.72 × 1.93%` and the
KID page with the box; the two missing KIDs are "not determined" and requested, never 0; no IBAN, account,
AHV number or margin in the client report or PDF; the analyst cannot open internal economics.

### Findings, triaged by a person (the fixing thread) against the screenshots

| # | Finding | Proof | Status |
|---|---|---|---|
| 1 | Client PDF headline "Current known annual cost CHF 53,689" vs dashboard CHF 54,526: the PDF shows the like-for-like subtotal (stamp duty CHF 838 excluded) under the all-in label; nothing reconciles the two | check + judge (blocker) | finance decision for Ale |
| 2 | "Encountered two children with the same key `STAMP_DUTY_CH`" on costs, trace, compare (two Swiss banks) | check | fixed, SC-8.36 |
| 3 | Italian phone: costs and trace scroll sideways by 44 px; request buttons and trace amounts cut | check + judge | fixed, SC-8.36 |
| 4 | Review list heading shows raw `fee_mention` | judge | fixed, SC-8.36 |
| 5 | Client PDF "Hidden costs: CHF 0 to CHF 0 a year" (IT "da CHF 0 a CHF 0") with 4 not estimated | check + judge | fixed, SC-8.37 |
| 6 | Italian PDF lists fee names in English although the taxonomy has `label_it` | judge | fixed, SC-8.37 |
| 7 | Evidence "Calculation reported for None – None" on a reported amount | check | fixed in open PR #135 (SC-8.35) |
| 8 | Server-written numbers use US grouping: "Adds 10,357.68 CHF", formula "299,915.72 × 1.93%" (rule 5) | judge | story to file (touches `finance/` display strings) |
| 9 | Compare: trading today (billed) vs proposal (assumed volume) shown as like-for-like; proposal custody base CHF 3,107,368 vs assets 3,464,370 unexplained; funds row "CHF 0" difference while 2 funds unknown | judge | finance questions for Ale |
| 10 | Costs: "Hidden costs CHF 0 + 4 not estimated"; "Known costs read from documents 51%" unexplained; two fund costs flagged in review are counted with no mark | judge | UI stories to file |
| 11 | Upload: every file listed twice after upload; KID issuer read as "Basisinformationsblatt"; document page leads with a processing log (ms timings), not the values read | judge | stories to file |
| 12 | Review: tab badge "231" vs queue "Needs you · 1"; opens on a ready document, not the flagged photo | judge | story to file |
| 13 | Every prospect page calls `/api/crm/by-prospect/<id>` and gets 404 when the prospect has no CRM contact | check | minor, story to file |
| 14 | Settings: "Strict" is "recommended for the pilot" but "Balanced" is the default | judge | decision for Ale |

Judge mistakes caught in triage: the first trace verdict reported a blocker ("fund line opens the VAT
line"); the tester had clicked the first row containing "%", which was VAT. The tester now clicks a TER
row and the re-judge scored the trace 73. "English left in Italian" on "Brokerage commission" is the
English statement's own text, not the UI. Rule: a judge finding becomes a story only after a person or
the fixing thread confirms it on the screenshot.

### After SC-8.36 and SC-8.37 (same pack, 2026-12-16)

Deterministic checks, main + harness vs + both fixes: major or blocker findings 27 → 8 (all findings 67 → 48), all 8 the report
total of finding 1 (4 configurations x screen and PDF). No console error, no sideways scroll, no zero range.

## Limits

- One pack, two banks, one family. It proves the flow and the arithmetic, not extraction accuracy on other
  layouts (that is the model factory and the realistic benchmark).
- A language-model judge is an opinion with evidence. Scores move by a few points between runs; the checks
  carry the hard rules (total, identifiers, zero ranges) and are exact.
- The tester signs in as the E2E admin in the demo "Analyst" role; the senior-reviewer approval and the
  internal page as a senior are not driven yet.
