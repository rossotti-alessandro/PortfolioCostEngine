# End-to-end run: upload to the traceable cost dashboard

Story: SC-16.3. Date: 2026-12-02. App on branch `claude/project-thread-alr4s0` (= `main` plus this story).
All statements are SYNTHETIC (fictitious family, fictitious banks "Banca Lemano (Synthetic)" and "Banca
Verbano (Synthetic)"); the KIDs are the issuers' real public documents from the specimen corpus. No client
data.

## How to run it

```bash
cd backend && uv run python -m pce.evaluation.realistic.pack ../var/fullrun   # build pack + offline result
cd ../frontend && pnpm exec playwright test tests/e2e/fullrun.spec.ts          # browser run, screenshots
```

The spec skips itself when `var/fullrun/expected.json` is missing (CI has no specimen corpus). Screenshots
and `timings.json` go to `artifacts/e2e/fullrun/` (git-ignored).

## The pack

| Bank (SYNTHETIC) | Layout | How it arrives | Assets | Positions | Fees printed | KIDs |
|---|---|---|---|---|---|---|
| Banca Verbano | Ticino bank, Italian | phone photos of the paper statement | CHF 1,683,582.00 | 15 | CHF 10,357.68 | 7 |
| Banca Lemano | Lugano private bank, English | born-digital PDF | CHF 1,780,787.62 | 14 | CHF 17,379.41 | 8 |

17 files in one upload: two statements and 15 public KIDs (4 ISINs are held at both banks; their KID is
uploaded once). The browser does exactly what an analyst does: new prospect, drag in all files, wait,
open Costs, click the headline, click a fund line, open the holding it was applied to, click a bank fee,
open Compare and the client report.

## Result

| What | Expected (hand-checked or engine offline) | Dashboard |
|---|---|---|
| Upload and extraction, 17 files | budget 60 s | 24.4 s (38 to 41 s while a benchmark shared the CPU) |
| Dashboard load | budget 2 s | 0.6 s |
| All-in known annual cost | CHF 54,638.47 (engine offline) | CHF 54,638, 1.58% (157.7 bps) of CHF 3,464,369.62 |
| Billed costs (custody, management, trading, taxes) | CHF 27,737.09 printed on the statements | CHF 27,737.09, exact |
| Fund costs (KID ongoing charge × holding value) | CHF 22,636.82 hand-checked | CHF 22,636.82, exact; plus KID transaction costs and one performance fee (CHF 75), CHF 26,901.38 embedded in all |
| Holdings reconcile with the printed totals | both banks | both checks pass |
| Still missing | KID of LU0815114383 (not in the corpus under its plain name) | listed as "not determined", with the request for that KID |
| Hidden-cost range | no trade list in the pack; cash drag is 0 at a negative 12-month SARON average | "CHF 0 to CHF 0, + 2 not estimated" (offline without reference rates: 4 not estimated) |
| Values read | | 241 from 17 documents; 56 review points (21 "check first", mostly the photographed bank where no second reader confirmed the value) |

Trace (screenshots 03 to 06): the headline opens "Sum of 43 counted lines"; a fund line shows
"299,915.72 × 1.93%" and opens the KID page with the ongoing-charge box highlighted; "Holding value used as
basis" opens the statement page with the holding's box; a custody fee opens the phone photo with its box.

## What the run found and fixed

| Finding | Effect before | Fix |
|---|---|---|
| KID transaction cost printed above its wrapped label (DE, FR layouts) | 11 funds showed transaction cost "unknown"; total CHF 50,919.26 | SC-16.8 (PR #93), plus the German "die beim Kauf und Verkauf" wording in this story (6 more German KIDs read, e.g. LU0231459107 0.68%; none of the 159 corpus KIDs changed any other value). SC-16.8 alone: KIDs with a transaction cost 36 → 122 of 149 |
| Hidden-cost box said "CHF 0 – CHF 0" with nothing else | looked like "no hidden costs" while 2 items were not estimated (missing is not zero) | the box now adds "+ N not estimated" |
| "1 costs are not determined", "1 documents to ask for" | wrong grammar in EN and IT | singular and plural strings (`tn()` in `i18n.ts`) |
| Clean screenshots warped to A4 by the photo cleanup | found by the public benchmark | SC-16.7 |

## Limits

- One pack, two banks. It proves the pipeline end to end and the arithmetic against hand-checked figures;
  it does not replace the realistic benchmark (18 statements × 7 picture conditions) or real-statement tests.
- Timings: 4 CPU cores, local SQLite, one analyst; 24.4 s on an idle machine.
- No trade list in the pack, so FX margin and stamp duty are not exercised here (they are covered by
  `backend/tests/test_cost_edge_cases.py`).

## Correction, 2026-12-24 (SC-5.62)

The totals above are about CHF 9,300 too low. Both statements print fees for 01.01.2026 to 30.09.2026, and the
reader dropped that period, so nine months counted as a year. The check could not see it: the expected total was
the engine's own output. The pack now works out the full-year fees by itself and refuses to build on a mismatch.

| | Before | After |
|---|---|---|
| Bank fees, printed for 273 days | CHF 27,737.09 | CHF 27,737.09 |
| Bank fees, full year (x 365/273) | not computed | CHF 37,084.39 |
| All-in known annual cost (16 files) | CHF 54,526.22 (157.4 bps) | CHF 63,873.52 (184.4 bps) |
