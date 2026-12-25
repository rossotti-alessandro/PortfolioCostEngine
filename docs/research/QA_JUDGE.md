# QA tester and LLM judge

Story: SC-9.13. First run: 2026-12-16 on `main` 71344d9. Data: the SC-16.3 pack only (two SYNTHETIC
statements of a fictitious family plus the issuers' public KIDs). No client data, no hosted model on
anything but that pack.

The question it answers: does FeeLens work the way a careful person would expect, on every screen, in
English and Italian, on a desktop and a phone, including the PDF the client receives?

## How to run

```bash
cd backend && uv run python -m pce.evaluation.realistic.pack ../var/fullrun     # once (needs var/specimens)
cd ../frontend && PCE_QA=1 pnpm exec playwright test tests/e2e/qa-tester.spec.ts --trace off  # ~3 min, 4 configurations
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

## Wide run on real public documents (SC-9.14, 2026-12-16)

331 real public documents from `data/reference/specimen_corpus.csv` (19 added this run: sample statements, Italian
cost reports and tariffs, Swiss price lists), grouped into 17 bundles of 10-25 files by type and country, each
uploaded as one prospect. Tester in English on a desktop for all 17, in Italian on a phone for 3 (statements,
tariffs-it, cost-reports-2). Base: SC-9.13 branch (without SC-8.36/8.37/8.38). Judge: four Claude sub-agents,
each opening 4-5 documents per bundle (55 in all) next to the original PDF and what the app read (`api.json`).

How to repeat: build bundles (`var/qa-bundles/<name>/documents/` plus `bundle.json` listing file, issuer,
category, `expected_type`), then
`PCE_QA=1 PCE_QA_PACK=../var/qa-bundles/<name> PCE_QA_OUT=../artifacts/qa/wide/<name> PCE_QA_CONFIGS=en-desktop pnpm exec playwright test tests/e2e/qa-tester.spec.ts`
and `uv run python -m pce.evaluation.qa_judge ../artifacts/qa/wide/<name> --pack ../var/qa-bundles/<name>`.

### Proven by the checks

| What | Result |
|---|---|
| Files accepted | 324 of 331. 7 refused with a clear reason (6 over 200 pages, 1 over 25 MB) |
| Document type, KIDs | 155 of 155 |
| Document type, term sheets | 15 of 17 (2 read as KID) |
| Document type, bank price lists | 61 of 72 (8 unclassified, 3 read as statement of assets) |
| Document type, cost reports | 13 of 26 (7 read as price list, 2 as cash statement, 1 as KID, 3 unclassified) |
| Document type, statements | 2 of 10 (4 unclassified, 4 read as cash statement) |
| KID rates vs gold (81 gold KIDs) | ongoing and transaction cost: 0 wrong, 0 missed |
| Statement totals vs gold | Fidelity US exact (34 positions); Fidelity UK 476,312.84 vs 476,312.87; UBS US, NBIN, Edward Jones US and FR, Alight: 0 positions read |
| Crashes, server errors | none. `GET /api/crm/by-prospect/<id>` 404 on every prospect; Internal economics link shown to analysts, page 403 |
| Italian phone | "Document type", "Scanned pages", "not valued in CHF" left in English; costs page scrolls sideways 21-52 px (recheck after SC-8.36) |

### Found by the judge (each checked on the PDF; the five blockers re-checked in the data)

Blockers, a wrong figure that can reach a total:
1. EFG price list: "Minimum CHF 2‘500 p.a." stored as CHF 2 (U+2018 thousands mark cuts the number). Same family:
   Vontobel "CHF 500,000³" stored as 500.0003.
2. Nexent ex-ante report: "Custody Fee EUR 500" stored as an observed CHF 500 custody fee, from an example table.
3. Alte Leipziger insurance KID: the wrapper's costs (entry 0.20%, ongoing 1.00%) stored as product costs of the
   underlying ETF ISIN IE00B4L5Y983, so any holding of that ETF would inherit them.
4. Julius Baer term sheet: "bis zu 1.4859% des Emissionspreises" (one-off) stored as SP_ONGOING.
5. Goldman KID: the distributor's 2.00% brokerage (p5) stored as FUND_TRANSACTION; the KID table has none.

Majors that repeat across bundles:
- Bank or issuer name is a heading word or a data provider: "OBC.Batch.Seq.No:UK", "Branch office:", "Tarif",
  "Preise", "what", "Bloomberg Index Services Limited", "London Stock Exchange Group plc".
- Numbers that are not fees read as fees: phone numbers (Migros 845453, eCH-0196 44388), addresses (KBC "2 108"),
  law numbers (BCGE 950.1), share capital (BNL EUR 2,076,940,000), band limits, minimum investments.
- Fee codes: custody coded as VAT when the heading says "zzgl. MwSt." (BEKB), custody coded as mandate (SHKB, EFG),
  TER range "0.30% - 1.50%" read as 0.30 and -1.50 (Swiss Life).
- Currency empty although the column says CHF/USD (Gutzwiller, XTB).
- Real statements: holdings not read on 5 of 7 layouts; account values and holdings totals stored as fee lines.
- KIDs: ongoing cost missed on 3 of ~20 inspected (Ossiam 0.65%, BNP 0.27%, Xtrackers 0.70%), always left
  unknown, never zero; entry/exit printed but shown as "not found".
- Document page: a processing log with counts; it names neither the bank nor a single value, and shows a green
  "Done" when nothing was read.

### Proposed fix stories (for the coordinator to order)

| # | Story | Fixes |
|---|---|---|
| 1 | Amount parsing: U+2018 thousands mark, footnote digits, ranges with a dash | blockers 1, Swiss Life ranges |
| 2 | Fee currency from the column or document, never a CHF default; example tables are illustrative | blocker 2, Gutzwiller, XTB |
| 3 | Insurance KIDs: wrapper costs stay on the wrapper; option ISINs are not the product | blocker 3, AXA |
| 4 | Term sheets: "bis zu X%" without p.a. is one-off; a term sheet that says it is not a KID is not a KID | blocker 4, Leonteq |
| 5 | KIDs: only the KID cost table counts (not the distributor's page); entry/exit/ongoing rows in more layouts | blocker 5, Ossiam, BNP, Xtrackers |
| 6 | Real statement layouts: UBS US, NBIN, Edward Jones, Alight holdings and totals | statement gold |
| 7 | Not-a-fee filter: phone numbers, addresses, law references, share capital, band limits | 10+ majors |
| 8 | Issuer / bank name from the letterhead and legal entity, not headings | all bundles |
| 9 | Document page leads with bank, type and the values read; amber, not green, when nothing was read | UI |
| 10 | Italian labels left, CRM 404, Internal link hidden for analysts | UI |

Artifacts: `/mnt/project-files/qa-judge-2026-12-16/wide-real/` (per bundle: screenshots, `api.json`, `checks.json`,
packets, verdicts, `report.md`) and `summary.md`.

## Second run, 2026-12-24 (SC-9.15)

SYNTHETIC two-bank pack, 16 files, four configurations. "Before" is main with the full-year fee fix (SC-5.62),
"after" adds SC-8.42, SC-8.43 and SC-8.44.

| Functionality | Before | After | Result (pass at 75) |
|---|---|---|---|
| Sign-in home (CRM) | 85 | 88 | PASS |
| New prospect and document upload | 66 | 68 | FAIL |
| Ask the documents | 73 | 71 | FAIL |
| Values to check (review queue) | 75 | 75 | PASS |
| Current costs dashboard | 80 | 86 | PASS |
| Trace a number to its source | 80 | 75 | PASS |
| Compare with the proposal | 69 | 79 | PASS |
| Client report (screen and PDF) | 69 | 78 | PASS |
| Internal economics (senior reviewer only) | 84 | 88 | PASS |
| Firm settings | 92 | 92 | PASS |

Passing: 6 of 10 before, 8 of 10 after, no blockers. One area moves by up to 8 points between two judge runs
of nearly the same screens (client report 86, then 78), so read pass or fail, not single points. After this
run the phone source crop was corrected once more (it could scroll the figure out of view).

Third recording the same evening: main 243e15b (document search SC-21.4, faster reading SC-10.5) plus all fixes,
search models installed. Only upload, questions and review were judged again: upload 79 (pass), review 75 (pass),
Ask the documents 67 (fail). So 9 of 10 areas pass. The first answer takes 7 to 8 seconds instead of about 90, but
the custody question now shows one bank of two: the bank whose statement is in the language of the question.

Fourth recording: main 5e9c4af (all six fixes merged) plus PR #223 (SC-21.5). Only "Ask the documents" was judged
again: 77 (pass), so 10 of 10 areas pass, each on its latest judgement. The answer now shows both banks and nothing
else. Still open: an answer line shows no currency and no period.

What the judge found and what became of it:

| Finding | Story |
|---|---|
| Nine-month statement fees counted as a full year (all-in 54,526 instead of 63,874) | SC-5.62 |
| Report and screens led with different totals; appendix did not add up; English in the Italian PDF | SC-8.42 |
| Amounts cut on a phone | SC-8.43 |
| US number format, English in Italian screens, "CHF 0" for unknown hidden costs, unreadable source on a phone | SC-8.44 |
| Real statements typed as price lists since 19 Dec: Fidelity US lost all 34 holdings | SC-5.66 |
| First question to the documents takes over a minute | SC-21.4 |

Real documents, checks only, same files as 16 Dec: the ten statements 1 of 10 recognised (16 Dec: 2), 8 of 10
with SC-5.66; the first cost-report bundle has the same five wrong types as on 16 Dec.

Still open: fund names cut or unclear when the KID prints them that way ("Klasse R (Dist.)"); fee names shown
in the statement's own language; US statement layouts other than Fidelity are read only in part, and the app
says so.

## Is the judge itself right? (SC-9.15, 2026-12-24, judge: Claude Opus 5.6)

26 known errors (`data/qa/plants.json`: numbers, missing data, privacy, language, layout, documents) are
written into the page before the screenshot; the judge does not know. A person-style audit of every finding
of the clean run (`data/qa/audit-2026-12-24.json`) gives the other half.

```bash
cd frontend && PCE_QA=1 PCE_QA_PLANT=../data/qa/plants.json PCE_QA_OUT=/tmp/qa/planted pnpm exec playwright test tests/e2e/qa-tester.spec.ts --trace off
cd ../backend && uv run python -m pce.evaluation.qa_judge.calibrate /tmp/qa/planted --plants ../data/qa/plants.json --audit ../data/qa/audit-2026-12-24.json
```

| Question | Result |
|---|---|
| Planted errors found | 23 of 25 = 92% [77-99]; one more plant did not land |
| Found by the deterministic checks alone | 0 of 25: the judge is needed |
| Findings that are real defects | 54 of 75 = 72% [62-80]; 17 are taste, 4 are wrong |

Both misses were outside the picture (panel cut at the screen edge, tab bar over a long page). The tester now
takes the whole panel, hides the tab bar and keeps 15,000 characters of text. So: trust the judge to find
problems, and check each finding before fixing it. The auditor is also a Claude session, not Ale.

## Every screen, photographed (SC-9.16)

The tester above follows one job. This recorder photographs every page and dialog instead: empty app, then the
SYNTHETIC demo, EN and IT, desktop and phone (about 260 pictures, 4 minutes). `index-*.json` lists sideways
scroll, targets under 24 px, cut text and console errors.

```bash
cd frontend && PCE_SCREENS=1 PCE_SCREENS_OUT=/tmp/qa/screens pnpm exec playwright test tests/e2e/screens.spec.ts --trace off
```

Then give separate reviewers a few screens each, without telling them what changed. Brief: a demanding product
designer for a Swiss bank buyer; score each screen 0-4 on clear, simple, professional, wording, phone; at most
15 findings, each with severity, picture, problem and one-sentence fix; no taste. Check every blocker in its
picture before fixing it. First run, 24 Dec 2026: 60 findings, 2 blockers, both real. Second run the same day, main
a2bc9bc, new blind reviewers: the same 37 screens went from 2.67 to 2.96 of 4, with 1 blocker (amounts cut on Compare
at 1440 px, fixed in SC-8.54). Reviewers fill their 15 findings each time, so compare scores, not counts.
Third run, 24 Dec, main 81841ef with every thread's fixes: 3.06 on the same 37 screens, no blocker (45 screens: 3.07).
Confirmed findings on clients, documents, costs and compare fixed after it in SC-8.57, not scored again.
Fourth run, 25 Dec, branch SC-8.61 (texts, touch sizes, new phone, scan and role screens): the 45 screens of the third
run went from 3.07 to 3.24, all 53 score 3.23, no blocker. About 40 confirmed findings fixed after it, not scored again.
Lesson: a renamed check title silently emptied a tick on Documents; code now uses keys, never display text.

## Limits

- One pack, two banks, one family. It proves the flow and the arithmetic, not extraction accuracy on other
  layouts (that is the model factory and the realistic benchmark).
- A language-model judge is an opinion with evidence. Scores move by a few points between runs; the checks
  carry the hard rules (total, identifiers, zero ranges) and are exact.
- The tester signs in as the E2E admin in the demo "Analyst" role; the senior-reviewer approval and the
  internal page behind a real senior sign-in are not driven yet (the role switch is).
