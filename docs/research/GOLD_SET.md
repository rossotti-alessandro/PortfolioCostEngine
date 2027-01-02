# Gold set and scorecard

Story SC-17.1. Status: living document; the numbers are refreshed by the scorecard command.

This page says, for every task FeeLens performs, which gold data measures it, how the metric is defined,
the target, the gate, and today's value with its 95% confidence bound. One command prints it:

```bash
cd backend && uv run python -m pce.evaluation.scorecard --refresh
```

The command reads `data/evaluation/scorecard.json` (counts and dates only) and refreshes the rows that have
a machine-written source (KID gold, accuracy protocol). Other rows are copied by hand from the scorer named
in the row, with the date of the run.

## 1. Principles

1. **Gold comes from the document, never from the app.** A gold value is what the page prints. It is
   written by a person, or drafted by a model and spot-checked by a person (Ale decided on 2026-12-02 that
   Claude may draft gold labels on public documents, with Ale checking a random 10%).
2. **Self-consistent gold where the document allows it.** A PRIIPs KID prints each cost twice: as a rate
   and as an amount on the 10,000 example, and the amounts add up to the printed total. A KID is gold only
   when its own arithmetic closes (`pce.evaluation.kid_gold`). This catches drafting errors without a
   second reader.
3. **Exact values.** Values compare as `Decimal`, no tolerance. A fee off by one hundredth is wrong.
4. **Three outcomes, never two.** `correct`, `missed` (the analyst sees a gap: honest), `wrong` (a
   confident wrong number: the dangerous one). Missing is never scored as zero; a zero where the page
   prints a cost is a wrong value and is counted again as `missing_as_zero`.
5. **Non-compensatory gates.** Each critical task has its own gate. High recall on KIDs does not buy back
   wrong values on price lists. One failed gate fails the scorecard.
6. **Say how sure we are.** Every rate carries a one-sided 95% Clopper-Pearson bound. With 0 errors in n
   items the upper bound on the error rate is about 3/n (rule of three), so a claim of "under 1% wrong"
   needs at least 299 gold items without an error. A row whose point value meets the target but whose
   bound does not says `pass, not proven`: the gold set is too small for the claim.
7. **Held-out data.** A gold set that was used to tune a parser is a regression floor, not proof of
   accuracy. The synthetic prospects and the ocrbench pages were both used while writing parsers. The KID
   gold was built after the parsers; the outside datasets (FinTabNet, CORD) were never used for tuning.

## 2. Two meanings of "found" (why 4.6% and 87% are both true)

Earlier reports quoted 87 to 90% of fees found on real pages, while the accuracy protocol reports 4.6%
recall on the same pages. They measure different things:

| Metric | What counts as found | Today |
|---|---|---|
| Candidate recall (protocol `mention_recall`) | the fee figure appears among the candidates the app shows the analyst to confirm, label words matching | 75% of 736 |
| Lab "found" (ocrbench harness, 14 Nov) | the value appears among the app's fee facts on that page, label ignored | 87 to 90% |
| Counted recall (protocol `recall`) | the figure became a typed fee in the cost ledger, counted in the total without a person | 4.6% of 744 |
| Found, best pairing (model factory, 11 Dec, single pages) | same rule as candidate recall, but the largest one-to-one pairing and fee sizes compared (debit signs ignored) | app 90.7%, finder alone 94.8%, app + hosted reviewer 98.5% (clean pages; scans/photos in [MODEL_FACTORY.md](MODEL_FACTORY.md) §5) |

The model factory (SC-17.14, [MODEL_FACTORY.md](MODEL_FACTORY.md)) ranks 146 pipeline permutations on the
same 54 pages in 5 conditions with document-bootstrap intervals, paired tests and a held-out half. On the
same facts the greedy pairing above gives the app 82.8% and best pairing 90.7%: the greedy rule is
order-dependent (SC-17.15).

**Definition change, 2026-12-12 (SC-17.15).** `pce.evaluation.metrics.score` now pairs by best matching:
value-equal pairs first by maximum matching (fee sizes compared), then each open figure takes the first
remaining fact that fits its label (a wrong value). `pairing="greedy"` keeps the old rule. On ocrbench
(48 documents, 787 gold figures whose source still matches its recorded hash on 12 Dec), same app, same
facts: candidate recall 75.9% -> 85.9% (669/779), counted 37 -> 46, wrong among counted 14 -> 4 of 50,
missing-as-zero 2 -> 0. Both "missing-as-zero" cases were greedy artefacts: a KID's "Transaction costs 0%"
row also fits the label "Entry costs" (half the words) and was paired with the entry figure. The 4 wrong
left: one label split over two lines (value right), two Vontobel "Minimum" look-alike rows, one BNL
transfer commission typed as custody (real, SC-5.28).

The ledger types only the fees it can apply to a portfolio (custody, brokerage, fund costs); a price list
prints dozens of other figures (minimums, tiers, services). So counted recall on an exhaustive page gold
is low by design, and is tracked, not gated. What is gated is the **wrong rate of what is counted**: of
the 49 counted fees that match a gold figure on 2026-12-02, 15 carry another value. Read by hand: 5 are
scorer artefacts (the label-word rule pairs a fee with another row of the same page, or a gross amount
with its net line), 2 are unclear, 8 are real: tier tables read on the wrong row (Vontobel, 4), insurance
KIDs read as 0.00 or 1.00 where another rate is printed (3), an autocall entry cost read as 0 (1). They are the next extraction stories.

## 3. Tasks, gold data and targets

| # | Task | Gold data | Metric (exact definition) | Target | Gate |
|---|---|---|---|---|---|
| 1 | Fund ongoing charge from a KID | 89 public PRIIPs KIDs whose cost table closes (`data/specimens/kid_gold/gold.json`) | app rate equals the printed rate | ≥ 98% | yes |
| 2 | Same, wrong values | same | app rate present and different | ≤ 1% | yes |
| 3 | Fund transaction costs from a KID | same | as 1 | ≥ 98% | yes |
| 4 | Same, wrong values | same | as 2 | ≤ 1% | yes |
| 5 | Fee figures on official public pages offered to the analyst | ocrbench: 744 hand-checked fee figures on 47 public documents | gold figure matched by a candidate with the same value | ≥ 95% | yes |
| 6 | Fee figures counted automatically | same | gold figure matched by a ledger fee with the same value | tracked | no |
| 7 | Wrong values among counted fees | same | matched ledger fee with another value / matched ledger fees | ≤ 1% | yes |
| 8 | Regression floor P-1042, P-2077 | SYNTHETIC prospects, every value | recall, wrong values, provenance, portfolio totals | 98% / 0 | yes (in the gate) |
| 9 | Document type | 391 public specimen documents, type from the manifest | type equals manifest type | ≥ 95% | yes |
| 10 | Holdings and AUM, real statements | 4 public sample statements (`data/specimens/statements`) | holdings exact, AUM exact | 100% | yes |
| 11 | Holdings and fees on photos and scans | 18 SYNTHETIC statements in 6 layouts x conditions (`pce.evaluation.realistic`) | per condition: holdings exact, fees exact, wrong unflagged | ≥ 95%, 0 wrong unflagged | yes |
| 12 | Numbers from table images (outside data) | FinTabNet 100 images | numbers read exactly | tracked | no |
| 13 | Receipt photo totals (outside data) | CORD 100 photos | total read exactly | tracked | no |
| 14 | Critical financial facts (expert gold) | FinCriticalED (gated, access requested) | fact accuracy | tracked | no, until run |
| 15 | All-in cost, end to end | 2 SYNTHETIC banks + 15 public KIDs through the browser | total equals the engine and the hand check | exact | yes |
| 16 | Name and address masking | SYNTHETIC PII set, 1,275 items | items hidden; fund and bank names untouched | ≥ 99% | yes, once wired |
| 17 | Speed | 17-file upload, dashboard | upload to done; dashboard load | ≤ 60 s; ≤ 1 s | tracked |
| 18 | Fee figures on unseen pages, per condition (SC-17.18) | held-out gold: 77 public pages, 1,338 figures, every family (`data/gold`) | factory "found" (best one-to-one pairing, label and value) for the app's own pipeline; wrong accepted | ≥ 95% (digital, scan, photo), ≥ 90% (fax-like, dark photo); ≤ 1% wrong | yes |

## 4. Today's scorecard

Run of 2026-12-03 (`uv run python -m pce.evaluation.scorecard --refresh`). The "Run" column is the
artifact folder or the date of the scorer run.

| Task | Gold data | Metric | Target | Today | 95% bound | n | Verdict | Run |
|---|---|---|---|---|---|---|---|---|
| Fund ongoing charge from a KID | KID gold: 89 public PRIIPs KIDs whose own cost table adds up | exact rate | ≥ 98.0% | 100.0% | ≥ 96.7% | 89 | pass, not proven | 20261202T213631Z |
| Fund ongoing charge from a KID | KID gold | confident wrong rate | ≤ 1.0% | 0.0% | ≤ 3.3% | 89 | pass, not proven | 20261202T213631Z |
| Fund transaction costs from a KID | KID gold | exact rate | ≥ 98.0% | 100.0% | ≥ 96.7% | 89 | pass, not proven | 20261202T213631Z |
| Fund transaction costs from a KID | KID gold | confident wrong rate | ≤ 1.0% | 0.0% | ≤ 3.3% | 89 | pass, not proven | 20261202T213631Z |
| Fund ongoing charge from a KID, office scan | KID gold, same 89 KIDs as a degraded copy | exact rate | ≥ 95.0% | 100.0% | ≥ 96.7% | 89 | pass | 20261203T010242Z |
| Fund ongoing charge from a KID, office scan | KID gold, same 89 KIDs as a degraded copy | confident wrong rate | ≤ 1.0% | 0.0% | ≤ 3.3% | 89 | pass, not proven | 20261203T010242Z |
| Fund transaction costs from a KID, office scan | KID gold, same 89 KIDs as a degraded copy | exact rate | ≥ 95.0% | 97.8% | ≥ 93.1% | 89 | pass, not proven | 20261203T010242Z |
| Fund transaction costs from a KID, office scan | KID gold, same 89 KIDs as a degraded copy | confident wrong rate | ≤ 1.0% | 0.0% | ≤ 3.3% | 89 | pass, not proven | 20261203T010242Z |
| Fund ongoing charge from a KID, poor (fax-like) scan | KID gold, same 89 KIDs as a degraded copy | exact rate | ≥ 90.0% | 60.7% | ≥ 51.4% | 89 | FAIL | 20261203T140637Z |
| Fund ongoing charge from a KID, poor (fax-like) scan | KID gold, same 89 KIDs as a degraded copy | confident wrong rate | ≤ 1.0% | 0.0% | ≤ 3.3% | 89 | pass, not proven | 20261203T140637Z |
| Fund transaction costs from a KID, poor (fax-like) scan | KID gold, same 89 KIDs as a degraded copy | exact rate | ≥ 90.0% | 51.7% | ≥ 42.5% | 89 | FAIL | 20261203T140637Z |
| Fund transaction costs from a KID, poor (fax-like) scan | KID gold, same 89 KIDs as a degraded copy | confident wrong rate | ≤ 1.0% | 0.0% | ≤ 3.3% | 89 | pass, not proven | 20261203T140637Z |
| Fund ongoing charge from a KID, phone photo | KID gold, same 89 KIDs as a degraded copy | exact rate | ≥ 95.0% | 89.9% | ≥ 83.0% | 89 | FAIL | 20261203T015717Z |
| Fund ongoing charge from a KID, phone photo | KID gold, same 89 KIDs as a degraded copy | confident wrong rate | ≤ 1.0% | 0.0% | ≤ 3.3% | 89 | pass, not proven | 20261203T015717Z |
| Fund transaction costs from a KID, phone photo | KID gold, same 89 KIDs as a degraded copy | exact rate | ≥ 95.0% | 91.0% | ≥ 84.4% | 89 | FAIL | 20261203T015717Z |
| Fund transaction costs from a KID, phone photo | KID gold, same 89 KIDs as a degraded copy | confident wrong rate | ≤ 1.0% | 1.1% | ≤ 5.2% | 89 | FAIL | 20261203T015717Z |
| Fund ongoing charge from a KID, dark, tilted phone photo | KID gold, same 89 KIDs as a degraded copy | exact rate | ≥ 90.0% | 69.7% | ≥ 60.7% | 89 | FAIL | 20261203T145704Z |
| Fund ongoing charge from a KID, dark, tilted phone photo | KID gold, same 89 KIDs as a degraded copy | confident wrong rate | ≤ 1.0% | 3.4% | ≤ 8.5% | 89 | FAIL | 20261203T145704Z |
| Fund transaction costs from a KID, dark, tilted phone photo | KID gold, same 89 KIDs as a degraded copy | exact rate | ≥ 90.0% | 67.4% | ≥ 58.3% | 89 | FAIL | 20261203T145704Z |
| Fund transaction costs from a KID, dark, tilted phone photo | KID gold, same 89 KIDs as a degraded copy | confident wrong rate | ≤ 1.0% | 1.1% | ≤ 5.2% | 89 | FAIL | 20261203T145704Z |
| Every fee figure on official public pages offered to the analyst | ocrbench gold: hand-checked fee figures on 47 public documents (tariffs, KIDs, statements) | candidate recall | ≥ 95.0% | 75.1% | ≥ 72.4% | 736 | FAIL | 20261202T220545Z |
| Fee figures counted automatically in the cost ledger | ocrbench gold | recall | ≥ 50.0% | 4.6% | ≥ 3.4% | 744 | tracked | 20261202T220545Z |
| Fee figures counted automatically in the cost ledger | ocrbench gold | wrong_value | ≤ 1.0% | 30.6% | ≤ 43.2% | 49 | FAIL | 20261202T220545Z |
| Regression floor: synthetic prospect P-1042, every value | SYNTHETIC P-1042 documents | recall | ≥ 98.0% | 100.0% | ≥ 95.3% | 62 | pass, not proven | 20261202T220545Z |
| Regression floor: synthetic prospect P-1042, every value | SYNTHETIC P-1042 documents | wrong_value | ≤ 1.0% | 0.0% | ≤ 4.7% | 62 | pass, not proven | 20261202T220545Z |
| Regression floor: synthetic prospect P-2077, every value | SYNTHETIC P-2077 documents | recall | ≥ 98.0% | 100.0% | ≥ 89.1% | 26 | pass, not proven | 20261202T220545Z |
| Document type recognised | 399 public specimen documents, type from the manifest (320 read here; the rest crashed or were rejected at intake) | accuracy | ≥ 95.0% | 86.6% | ≥ 83.0% | 320 | FAIL | 2026-12-03 |
| Numbers read from table images (outside data, no tuning) | FinTabNet, 100 table images (CDLA-Permissive-1.0) | exact numbers | ≥ 90.0% | 71.3% | – | – | tracked | 2026-12-02 |
| Totals read from receipt photos (outside data, no tuning) | CORD, 100 receipt photos (CC-BY-4.0) | total read | ≥ 90.0% | 84.0% | ≥ 76.7% | 100 | tracked | 2026-12-02 |
| Financial critical facts from document images (expert gold) | FinCriticalED (TheFinAI, Apache-2.0, gated) | fact accuracy | ≥ 95.0% | – | – | – | not run | – |
| Holdings on real public statements | Fidelity US sample, 34 printed holdings (data/specimens/statements) | exact value | ≥ 98.0% | 100.0% | ≥ 91.6% | 34 | pass, not proven | 2026-12-02 |
| AUM wrong without an alarm, real statements | 4 public sample statements | silent AUM error | ≤ 0.0% | 0.0% | ≤ 52.7% | 4 | pass, not proven | 2026-12-02 |
| All-in cost end to end (browser) | 2 SYNTHETIC banks + 15 public KIDs, 17 files | total equals engine and hand check | ≥ 100.0% | 100.0% | ≥ 5.0% | 1 | pass, not proven | 2026-12-02 |
| Names and addresses masked (model ready, not wired into exits) | SYNTHETIC PII set, 1,275 items | items hidden | ≥ 99.0% | 98.5% | ≥ 97.8% | 1275 | tracked | 2026-11-27 |
| Upload to done, 17 files (idle 4-core machine) | e2e pack | seconds | ≤ 60 s | 24.4 s | – | – | tracked | 2026-12-02 |
| Holdings, digital PDF | 18 SYNTHETIC statements, 6 layouts, real ISINs | exact value | ≥ 99.0% | 100.0% | ≥ 98.8% | 240 | pass, not proven | 20261202T214345Z |
| Fees, digital PDF | 18 SYNTHETIC statements, 6 layouts, real ISINs | exact value | ≥ 98.0% | 100.0% | ≥ 96.9% | 96 | pass, not proven | 20261202T214345Z |
| Wrong figure accepted without a flag, digital PDF | 18 SYNTHETIC statements, 6 layouts, real ISINs | silent wrong rate | ≤ 1.0% | 0.0% | ≤ 0.9% | 336 | pass | 20261202T214345Z |
| Holdings, office scan | 18 SYNTHETIC statements, 6 layouts, real ISINs | exact value | ≥ 97.0% | 100.0% | ≥ 98.8% | 240 | pass | 20261202T214345Z |
| Fees, office scan | 18 SYNTHETIC statements, 6 layouts, real ISINs | exact value | ≥ 95.0% | 100.0% | ≥ 96.9% | 96 | pass | 20261202T214345Z |
| Wrong figure accepted without a flag, office scan | 18 SYNTHETIC statements, 6 layouts, real ISINs | silent wrong rate | ≤ 1.0% | 0.0% | ≤ 0.9% | 336 | pass | 20261202T214345Z |
| Holdings, poor (fax-like) scan | 18 SYNTHETIC statements, 6 layouts, real ISINs | exact value | ≥ 90.0% | 80.0% | ≥ 75.3% | 240 | FAIL | 20261202T214345Z |
| Fees, poor (fax-like) scan | 18 SYNTHETIC statements, 6 layouts, real ISINs | exact value | ≥ 90.0% | 45.8% | ≥ 37.1% | 96 | FAIL | 20261202T214345Z |
| Wrong figure accepted without a flag, poor (fax-like) scan | 18 SYNTHETIC statements, 6 layouts, real ISINs | silent wrong rate | ≤ 1.0% | 0.0% | ≤ 0.9% | 336 | pass | 20261202T214345Z |
| Holdings, phone photo | 18 SYNTHETIC statements, 6 layouts, real ISINs | exact value | ≥ 95.0% | 100.0% | ≥ 98.8% | 240 | pass | 20261202T214345Z |
| Fees, phone photo | 18 SYNTHETIC statements, 6 layouts, real ISINs | exact value | ≥ 95.0% | 100.0% | ≥ 96.9% | 96 | pass | 20261202T214345Z |
| Wrong figure accepted without a flag, phone photo | 18 SYNTHETIC statements, 6 layouts, real ISINs | silent wrong rate | ≤ 1.0% | 0.0% | ≤ 0.9% | 336 | pass | 20261202T214345Z |
| Holdings, dark, skewed phone photo | 18 SYNTHETIC statements, 6 layouts, real ISINs | exact value | ≥ 85.0% | 78.3% | ≥ 73.5% | 240 | FAIL | 20261202T214345Z |
| Fees, dark, skewed phone photo | 18 SYNTHETIC statements, 6 layouts, real ISINs | exact value | ≥ 85.0% | 87.5% | ≥ 80.5% | 96 | pass, not proven | 20261202T214345Z |
| Wrong figure accepted without a flag, dark, skewed phone photo | 18 SYNTHETIC statements, 6 layouts, real ISINs | silent wrong rate | ≤ 1.0% | 0.0% | ≤ 0.9% | 336 | pass | 20261202T214345Z |
| Holdings, pen-marked copy | 18 SYNTHETIC statements, 6 layouts, real ISINs | exact value | ≥ 95.0% | 98.3% | ≥ 96.2% | 240 | pass | 20261202T214345Z |
| Fees, pen-marked copy | 18 SYNTHETIC statements, 6 layouts, real ISINs | exact value | ≥ 95.0% | 89.6% | ≥ 83.0% | 96 | FAIL | 20261202T214345Z |
| Wrong figure accepted without a flag, pen-marked copy | 18 SYNTHETIC statements, 6 layouts, real ISINs | silent wrong rate | ≤ 1.0% | 0.0% | ≤ 0.9% | 336 | pass | 20261202T214345Z |

**All gates: FAIL.** What fails, in order of harm:

1. **Wrong values among fees counted on real price lists and insurance KIDs** (8 real of 49 matched).
   A confident wrong number is the error the product principle forbids. SC-17.12 fixed one family:
   multi-option insurance KIDs print each cost as a range ("da 0,00% a 3,23%"), and the first number was
   kept as the rate; it is now left unknown. Still open: tier tables (Vontobel), autocall entry cost.
2. **Document type on public documents: 87%** (277 of 320 read here; 81% before SC-17.11). Swiss
   tariffs went from 15 to 29 of 36 when SC-17.11 started counting fee rows. An unrecognised document
   yields no fees at all, so this is still the largest recall loss on real documents.
3. **Candidate recall on official pages: 75%** against a 95% target (the lab's looser "found" is 87-90%).
4. **Poor (fax-like) scans and dark photos:** fees 46% and holdings 78-80%. No wrong figure was accepted
   without a flag (0 of 336 in every condition), so these fail loudly, not silently.
5. **KIDs read from poor scans and photos.** The same 89 gold KIDs as copies: office scan 100% and 98%
   (ongoing, transaction), phone photo 90% and 91%, fax-like scan 61% and 52% (49% and 40% before
   SC-17.9/17.10), dark tilted photo 70% and 67% (53% and 54% before). SC-17.9 matches KID labels
   misspelled by OCR; SC-17.10 repairs a misread ISIN only when its check digit and the fewest-letters
   reading agree (and asks for a check). Unlike the statements, a few wrong rates came through before SC-17.7: 3 on fax-like scans,
   1 on phone photos, 4 on dark photos ("1.83%" read as "83%", "0.11%" read as "0.1%"). SC-17.7 leaves a
   rate unknown when it is above any KID's range or contradicts the row's own amount on the 10,000
   example: fax-like scans 3 -> 1 wrong, dark photos 4 -> 3, with no correct rate lost. The rest are
   plausible misreads with no amount on the same row (0.03 for 0.18, 1.4 for 1.46); catching them needs
   a second reading or a person. Office scan and phone photo were not re-run after SC-17.7. After
   SC-17.10, fax-like scans have 0 wrong; dark photos have 4 (3 ongoing, 1 transaction), one of them in a
   KID whose ISIN was repaired and is flagged for a check.

   **Second OCR reader tested and not adopted (SC-17.13).** On the 89 fax-like copies, parsing the same
   pages read by another engine, scored on the dev half (even files) and held-out half (odd files):

   | Reader | Right (of 178 rates) | Wrong | Held-out right |
   |---|---|---|---|
   | RapidOCR, 300 dpi (current) | 100 | 0 | 46 |
   | Tesseract alone | 17 | 1 | 9 |
   | RapidOCR first, Tesseract where it found nothing | 101 | 1 | 46 |
   | RapidOCR, 400 dpi, denoised and contrast-stretched | 94 | 1 | 43 |
   | RapidOCR first, 400 dpi where it found nothing | 101 | 0 | 46 |
   | Both RapidOCR readings must agree | 93 | 0 | 43 |

   No combination adds a right rate on the held-out half, and each doubles OCR time, so the pipeline keeps
   one reader. The misses that remain are rows the OCR does not read at all; the next lever is a
   page-level vision model (local ones need a GPU; a hosted one needs the ADR 0004 privacy decision).
6. **Pen-marked copies:** fees 90% against 95%.

What passes but is **not proven** (the gold set is too small for the claim): KID rates on digital files
and office scans (89 per field),
the synthetic regression floor, real statement holdings (34), end-to-end total (1 run).

## 5. The complete gold set (SC-17.18, 2026-12-16)

One registry, `pce.evaluation.goldset`, joins every gold layer so every benchmark and the QA judge read the
same truth: `coverage()` is the family x condition matrix, `sample()` the seeded 10% Ale checks, and
`load(file)` the expected values for one document (doc family, holdings count and total, fee rows), or
`None` when nothing is labelled (the caller falls back).

| Layer | Documents | Figures | Tuned on? | Source |
|---|---:|---:|---|---|
| ocrbench pages | 54 | 813 | yes: regression floor | `data/specimens/ocrbench` |
| held-out gold pages | 77 | 1,338 | no | `data/gold` (drafted by Claude 2026-12-16, 10% checked by Ale) |
| KID gold | 89 | 599 | no | `data/specimens/kid_gold` (self-consistent) |
| real public statements | 8 | 11 totals and fee lines | 4 of 8 | `data/specimens/statements`, `data/gold/statements.json` |
| SYNTHETIC statements, ex-post reports, trade advices | 30 | 274 | statements yes, the rest no | `pce.evaluation.realistic` (gold = generator input) |

Labelled figures per family and the conditions each layer is scored in
(`uv run python -m pce.evaluation.goldset`; degraded copies are made from the digital page, so the counts
repeat; real statements are scored digital only):

| family | digital | scan | photo | fax-like scan | dark photo |
|---|---:|---:|---:|---:|---:|
| statement | 143 | 132 | 132 | 132 | 132 |
| ex_post_report | 399 | 399 | 399 | 399 | 399 |
| trade_advice | 19 | 19 | 19 | 19 | 19 |
| mandate_contract | 30 | 30 | 30 | 30 | 30 |
| tariff_ch | 863 | 863 | 863 | 863 | 863 |
| tariff_it | 208 | 208 | 208 | 208 | 208 |
| tariff_eu | 134 | 134 | 134 | 134 | 134 |
| cost_disclosure | 322 | 322 | 322 | 322 | 322 |
| fund_kid | 690 | 690 | 690 | 690 | 690 |
| sp_kid | 34 | 34 | 34 | 34 | 34 |
| sp_termsheet | 4 | 4 | 4 | 4 | 4 |
| insurance | 148 | 148 | 148 | 148 | 148 |
| fund_report | 41 | 41 | 41 | 41 | 41 |

Labelling rules (header of `data/gold/fees.txt`, same as ocrbench): every fee rate or amount printed on the
page, explicit zeros, minimums and maximums included; a range is two figures; interest rates, VAT and
capital-gains tax rates, returns, scenarios, invested amounts and tier thresholds are not fees. Mandate
contracts and term sheets without a figure on the page stay in as negative pages (a reader must find
nothing). Self-checks done where the page allows: ex-post totals (flatex, Moneyfarm, VP Bank ex-ante,
Rothschild), insurance RIY compositions (Allianz: entry + exit + transaction + other = RIY in all six cases).

Spot check for Ale: 134 of 1,342 drafted figures, seed 1712, at
<https://claude.ai/artifact/K6CoLNLyo4B5W3H13JGe5A> (answers stored in the page's `verdicts` collection).

Results on the held-out pages (factory run 20261216T203313Z, app's own pipeline, clean copies): **61.4%
found** with label and value (value present in the output for 84.8%), 7.7% wrong accepted, against 90.7–93.2%
on the tuned ocrbench pages. Scans and photos 51–65%. Every `gold_fees_*` scorecard row fails: the parsers
were fitted to the pages they were tested on. Details and per-family numbers: [MODEL_FACTORY.md](MODEL_FACTORY.md) §5.5.

## 6. What the gold set still lacks

- **Scans and photos of official documents with their own labels.** 14 official files in the corpus have
  image-only pages (tariffs of AEK, Baloise, BCGE, Bordier, EFG, GKB, Rothschild, Swissquote, ZKB; an
  Allianz insurance KID; utrade and Fidelity statements). They need fee labels (SC-17.8).
- **More KIDs without arithmetic closure.** 70 of 159 KIDs are not gold yet (structured products,
  insurance KIDs, totals that do not close). They need hand labels; insurance KIDs are where wrong values
  live today.
- **Size.** To prove "under 1% wrong" a task needs about 300 gold items with no error. The KID gold has
  89 per field; the counted-fee rows have 49.
- **Swiss and Italian client statements.** Public ones barely exist; the pilot is the real test.
- **Swiss ex-post cost reports and trade advices** exist only as SYNTHETIC look-alikes (SC-17.18): banks
  publish none. Their gold is exact by construction, but the layouts are ours, not a bank's.
- **Structured-product term sheets** carry few fee figures (distribution fee "up to"); 4 figures only.

## 7. Holdings on public statements (SC-17.37, 2026-12-24)

Every page set so far scores fees only, yet each percentage the client reads is divided by the value of the
holdings. `data/gold/holdings` labels every holding on 42 pages of public sample statements: name, quantity, price,
value, code, currency, as-of date and printed total. 22 pages hold holdings (195 rows, 167 with a printed value),
20 hold none, so that a transaction read as a holding counts as an error. Where a page prints a total, the values add
up to it. `python -m pce.evaluation.holdings` prints the score.

**First run** (main 0b360d1, table model on, each page read as its own document):

| Part | Documents with values | Holdings found | Wrong of read | As-of date right |
|---|---|---|---|---|
| practice | 11 | 19 / 86 (22.1% [0.0, 58.9]) | 5 of 25 | 1 / 12 |
| held out | 7 | 2 / 81 (2.5% [0.0, 9.0]) | 2 of 4 | 1 / 15 |
| both | 18 | **21 / 167 (12.6% [0.8, 32.5])** | 7 of 29 | 2 / 27 |

- **The app does not read the holdings of a statement layout it has not been built for.** It needs an ISIN column
  or a "Quantity, Price, Value" header. Most pages give nothing at all, which the analyst sees as a gap.
- What it finds is read well: quantity 19 / 19 and price 19 / 19. The ticker is never kept (0 / 18), and a page
  without a printed currency gets CHF.
- The worst errors: purchase lots read as holdings on one statement, and two printer codes read as holdings.
- The 100% on SYNTHETIC statements and the 34 / 34 on one Fidelity statement (SC-9.6) describe layouts the parser was
  written for. Do not quote them for a new bank.
- Limits: labels drafted by Claude, not yet checked by a person; 18 documents, mostly North American, few German or
  Swiss, no Italian; one page at a time, so a date or a currency printed on another page is not used.

**After the column-title reader** (SC-5.70, version a8931ce, written on the practice part and frozen before the other
two parts were read, once each, totals only):

| Part | Documents with values | Holdings found | Wrong of read | As-of date right |
|---|---|---|---|---|
| practice (tuned on, do not quote) | 11 | 85 / 86 | 1 of 87 | 11 / 12 |
| held out | 7 | **36 / 81 (44.4% [13.6, 68.0])**, was 2 | 2 of 38 | 3 / 15 |
| h18 (SC-17.39), new pages | 7 | **1 / 78 (1.3% [0.0, 10.0])** | 4 of 5 | 5 / 11 |

- Quote **37 of 159 (23%) on pages the reader was not written for**, never the practice number.
- What it reads is right: on the held-out part quantity 35 / 35, price 34 / 35, currency 35 / 36.
- It stays silent where it cannot prove a row. The analyst sees a gap, not a wrong portfolio.
- The held-out part and h18 are used for this version. h18 is free to learn from; `held_out.txt` stays closed.

Rule for the fix: change the reader with `--part practice`. Whoever does it does not open `held_out.txt` or its pages,
and runs that part once per frozen version, totals only.

A third part, `h18` (SC-17.39), labels 17 new statement pages of 8 documents (78 holdings on 10 pages, 7 pages without any, 11 with a date). It is not in the default run: ask for
it with `--part h18` once the reader is frozen.

**The arithmetic reader** (SC-5.72) was written on the practice part and h18: practice 85 of 86, h18 50 of 78, none
wrong on h18. These are not fresh numbers. With every quantity, price and value title hidden it still reads 84 of the
164 holdings, none wrong, so it does not depend on known words. The next claim needs a new set.

**Fresh set h19** (SC-17.40, 24 Dec, used): 17 pages of 11 documents never labelled before, holdings only, no fees.

| Part | Pages | Holdings with a value | What it is |
|---|---|---|---|
| `h19` | 8 of 4 documents | 87 | sample client reports and model portfolios; 13 more holdings print no value, 2 print zero |
| `h19_funds` | 9 of 7 documents | 218 | yearly and half-yearly fund reports in German, French and Italian |

- Quote the two parts apart. A fund report is not a client statement: its tables are longer and more regular.
- Four fund pages print prices in the share's own currency. Five pages are traps without holdings: closed trades,
  sales and staking income. 7 pages have a date.
- Labels are drafted by Claude and not checked by a person. Printed totals, subtotals, price times quantity or a
  constant exchange rate confirm the figures on 11 of the 12 pages with holdings, and the share of assets on the last.
- One run per frozen version with `--part h19` and `--part h19_funds`, totals only.

**h19 result** (24 Dec, SC-5.72 reader b4f98f8, frozen and run once, table model on):

| Part | Holdings found | Wrong of read | Quantity right | Price right | Currency right | Date right |
|---|---|---|---|---|---|---|
| `h19`, client reports | **46 / 87 (52.9% [0.0, 94.6])** | 1 of 47 | 45 / 45 | 45 / 45 | 11 / 46 | 1 / 2 |
| `h19_funds`, fund reports | **78 / 218 (35.8% [14.0, 55.4])** | 0 of 78 | 44 / 78 | 44 / 75 | 78 / 78 | 0 / 5 |

- The gain on client reports comes from 2 of the 4 documents, so the interval says almost nothing yet.
- **Wrong figures shown as read:** on two German fund pages 1.352 shares at 169,050 were read as 1.352 at 169050. The
  product is the same, so the arithmetic cannot see it. 31 of
  the 78 holdings found have a wrong price this way. The scorer now counts such fields (62) next to `wrong`, which
  looks at values only (SC-17.41).
- Not read at all: tables with a value but no price or no quantity.
- h19 is now open for tuning. The next claim needs a new set.

**After h19** (SC-5.73): the page's own decimal mark now decides between "1.352" shares and 1,352, and a printed share of
the total proves a value too. On h19, now used for writing the reader, client reports read 49 of 87 and fund reports 213
of 218, with no field given but wrong on any part. These are not fresh numbers. The next claim needs a new set.

**Fresh set h20** (SC-17.42, 24 Dec, used): 19 pages of 15 documents never labelled before, holdings only.

| Part | Pages | Holdings with a value | What it is |
|---|---|---|---|
| `h20` | 13 of 10 documents | 86 | sample client statements, fund administration reports, a proposal and a model portfolio (EN, FR, IT, DE); 8 more holdings print no value |
| `h20_funds` | 6 of 5 documents | 166 | fund reports in German, French and English, one of them Swiss |

- Quote the two parts apart. The client part has more documents than h19 (10, was 4), not more holdings.
- Hard cases on purpose: two tables that are pictures, bonds in percent, short options with a multiplier, values in two
  currencies on one page, opening quantities next to closing ones. Four pages are traps: trades, income, returns, an income statement.
- Labels are drafted by Claude and not checked by a person. Printed totals, subtotals, price times quantity, a constant
  exchange rate or the share of assets confirm the values wherever the page allows it.
- The few fees on these pages are not labelled: do not score fees on h20.
- One run per frozen version with `--part h20` and `--part h20_funds`, totals only.

**h20 result** (24 Dec, main 11dba19 with the decimal mark fix SC-5.73, table model on). Quote the whole documents:
that is what an analyst uploads. Single pages are how every earlier set was read.

| Part, read as | Holdings found | Wrong of read | Quantity right | Price right | Currency right / wrong / none | Date right |
|---|---|---|---|---|---|---|
| `h20`, whole documents | **52 / 86 (60.5% [32.3, 84.7])** | 9 of 64 | 40 / 40 | 40 / 40 | 13 / 9 / 30 | 1 / 8 |
| `h20`, single pages | 52 / 86 | 8 of 63 | 40 / 40 | 40 / 40 | 14 / 7 / 31 | 1 / 8 |
| `h20_funds`, whole documents | **83 / 166 (50.0% [0.0, 90.7])** | 0 of 83 | 83 / 83 | 83 / 83 | 53 / 0 / 30 | 3 / 5 |
| `h20_funds`, single pages | 140 / 166 (84.3% [50.8, 100.0]) | 0 of 140 | 140 / 140 | 115 / 115 | 85 / 55 / 0 | 1 / 5 |

- **The decimal mark fix holds:** no quantity or price is wrong on unseen pages.
- **Wrong currency:** in whole documents 9 of the 52 client values found are shown as USD when they are in AUD. The scorer
  now counts wrong currencies apart from missing ones (SC-17.43).
- **Long fund reports read nothing:** two of the five are classified as a price list, so their 57 holdings that are
  read page by page are lost. Page by page results of earlier sets may be too high for the same reason.
- Of the 9 wrong on client reports, 4 are short options whose value is right and whose name is cut.
- Not read at all: two tables that are pictures on a page with text, and one table with values only.
- h20 is now open for tuning. The next claim needs a new set.

**After h20** (SC-5.74, h20 and h19 used for writing it, so no fresh numbers): a currency is shown only when the page
proves it, 0 wrong on every open part. h20 client reports 65 of 86, single pages and whole documents; fund reports 149 of
166 on single pages, still 83 of 166 whole, because two of them are taken for a price list.

Since SC-5.75 the app knows a fund report and shows no holdings from it, because they are not the client's. The `*_funds`
parts are therefore read as if they were statements: they test the table reader, not what an analyst sees.
Read this way, whole documents, main eb54923: `h20_funds` 149 of 166, none wrong (table model off). Not a fresh number.

**Fresh set h21** (SC-17.44, 25 Dec, used): 13 pages of 7 documents never labelled before, holdings only.

| Part | Pages | Holdings with a value | What it is |
|---|---|---|---|
| `h21` | 13 of 7 documents | 108 | sample client reports, model portfolios and a student fund's report (EN, DE, FR) |

- Hard cases on purpose: tables that go on to the next page, prices in USD in a EUR or CAD report, bonds in percent, two
  tables without a price, one holding without a value. Three pages are traps: performance, yearly change, transactions.
- Three issuers appear in earlier sets with other documents: Interactive Brokers, Edward Jones and the OSC.
- Left out before any run: a sample whose units, prices and values contradict each other, and a tax list of purchase lots.
- Labels are drafted by Claude and not checked by a person. Printed totals or price times quantity confirm the values.
- The fees on these pages are not labelled: do not score fees on h21.
- One run per frozen version with `--part h21`, with and without `--whole`, totals only.

**h21 result** (25 Dec, main eb54923 with the currency and date fixes SC-5.74, table model on, once per way of reading).
After the run three cash lines missing from the labels were added (105 to 108 holdings); the app had read none of them.

| Read as | Holdings found | Wrong of read | Quantity right | Price right | Currency right / wrong / none | Date right |
|---|---|---|---|---|---|---|
| whole documents | **38 / 108 (35.2% [0.0, 68.1])** | 9 of 47 | 37 / 37 | 37 / 37 | 34 / 0 / 4 | 5 / 9 |
| single pages | 62 / 108 (57.4% [19.4, 85.0]) | 9 of 71 | 61 / 61 | 38 / 38 | 57 / 0 / 5 | 6 / 9 |

- **Confirmed on unseen pages:** no wrong currency (h20 had 9 of 52), and the date is right on 5 of 9 pages (was 1 of 8).
  No quantity or price is wrong. Two dates are wrong on whole documents.
- **All 9 wrong are one German report** (DJE): the yearly gain of each fund is read as a holding, without a name and in
  CHF, and its 9 real holdings are missed.
- **Lost to the document type:** two magazines of 43 and 70 pages with a model portfolio are taken for a price list, so
  nothing is read. That is 40 of the 70 missed. On single pages 23 of them are found.
- Also missed: a student fund's table of 13, and 6 of 20 on the Edward Jones page.
- h20 and h21 together, each read once by the version of the day: 90 of 194 (46.4% [23.0, 68.6]) on 16 documents;
  18 of 111 read were wrong. Replaced by the number with h22 below. One set alone swings too much: 60% and 35%, with no loss proven between the versions.
- h21 is now open for tuning. The next claim needs a new set.

**Fresh set h22** (SC-17.47, 25 Dec, used): 10 pages of 4 documents never labelled before, holdings only.

| Part | Pages | Holdings with a value | What it is |
|---|---|---|---|
| `h22` | 10 of 4 documents | 101 | a sample client statement, three model portfolios from a magazine, two student funds (EN, DE) |

- Hard cases on purpose: bonds in percent with accrued interest under each value, two years side by side, a table over
  three pages without repeated headings, cash printed apart. One page is a trap: transactions.
- Two magazine values lost their thousands in print. The labels keep what is printed and leave the price out.
- Labels are drafted by Claude and not checked by a person. Printed totals or price times quantity confirm the values;
  the three pages of the SIU fund add up to 30 more than its printed 4,158,326.92.
- The fees on these pages are not labelled: do not score fees on h22.
- One run per frozen version with `--part h22`, with and without `--whole`, totals only. Four documents are too few to
  quote alone: join them with h20 and h21.

**h22 result** (25 Dec, main 94176cd with SC-5.77 and SC-5.79, table model on, once per way of reading).

| Read as | Holdings found | Wrong of read | Quantity right | Price right | Currency right / wrong / none | Date right |
|---|---|---|---|---|---|---|
| whole documents | **24 / 101 (23.8% [2.8, 73.3])** | 0 of 24 | 23 / 23 | 23 / 23 | 5 / 0 / 19 | 1 / 5 |
| single pages | 24 / 101 (23.8% [2.8, 73.3]) | 0 of 24 | 23 / 23 | 23 / 23 | 0 / 0 / 24 | 1 / 5 |

- **What is read is right:** no wrong holding, quantity, price or currency. The app misses holdings, it does not invent them.
- **By document:** one student fund 17 of 17; the client statement 5 of 13 (its page of 8 bonds is not read); the
  magazine 2 of 31; the other student fund 0 of 40 (two years side by side, two pages without headings).
- Not scored: the client statement hides its year (YYYY), but on the whole document the app dates it 2020-02-03.
- The fixes written after h21 show no proven gain on new layouts: each new document is a new table form.
- **Quote h20, h21 and h22 together, each read once by the version of the day: 114 of 295 (38.6% [19.7, 62.3]) on 20
  documents; 18 of 135 read were wrong.**
- h22 is now open for tuning. The next claim needs a new set.

**Fresh set h23** (SC-17.49, 26 Dec, used): 16 pages of 8 documents from 8 publishers never read
before, holdings only.

| Part | Pages | Holdings with a value | What it is |
|---|---|---|---|
| `h23` | 16 of 8 documents | 316 | one German model portfolio and seven student investment funds (EN; one in SEK) |

- **None is a client statement.** This set tests new table forms, not a bank's own layout.
  Half of the documents have no quantity or no price column.
- Hard cases on purpose: two tables that are pictures (56 holdings), several dates side by side, an old and a new
  portfolio on one page, the same share in several sub-portfolios. Traps: dividends, sales, and purchases of the year
  printed with their cost but without a current value.
- One report holds 89 of the 316 holdings, so look at the interval, which counts documents.
- Labels are drafted by Claude and not checked by a person. Printed totals or price times quantity confirm the values;
  two reports add up to 2 and 3 more than their printed totals because of rounding.
- Fees on these pages are not labelled: do not score fees on h23.
- One run per frozen version with `--part h23`, with and without `--whole`, totals only.

**h23 result** (26 Dec, main fb297fd4 with SC-5.82 to SC-5.84, table model on, once per way of reading).

| Read as | Holdings found | Wrong of read | Quantity right | Price right | Currency right / wrong / none | Date right |
|---|---|---|---|---|---|---|
| whole documents | **110 / 316 (34.8% [0.0, 68.5])** | 25 of 135 | 107 / 110 | 107 / 110 | 110 / 0 / 0 | 4 / 10 |
| single pages | 112 / 316 (35.4% [0.0, 69.9]) | 25 of 137 | 109 / 112 | 109 / 112 | 23 / 0 / 89 | 4 / 10 |

- **All or nothing, by document:** 87 of 89 and 23 of 53 on two documents, none on the other six.
- 24 of the 25 wrong holdings are in the German model portfolio. Of the holdings found, no quantity, price, code or
  currency is wrong; three have no quantity and price.
- The reader finds 266 of 295 on h20 to h22, which it was tuned on, and 110 of 316 here. The gain did not carry over to
  new table forms, so 266 of 295 must not be quoted.
- **Quote h20 to h23 together, each read once by the version of the day: 224 of 611 (36.7% [16.3, 57.1]) on 28
  documents; 43 of 270 read were wrong.** Replaces 114 of 295.
- h23 is now open for tuning. The next claim needs a new set, best with real client reports on the firm's own computer.

**Fresh set h24** (SC-17.51, 2 Jan 2027; now used, result below): 22 pages of 10 documents from 10 publishers never read before,
holdings only.

| Part | Pages | Holdings with a value | What it is |
|---|---|---|---|
| `h24` | 22 of 10 documents | 518 | real portfolios in the yearly accounts of three UK charities, five Italian foundations and pension bodies, one German and one Spanish foundation |

- **New source.** These are real portfolios, published by their owner, often with the lines of a bank or broker. They are
  still not a bank's own statement. About 75 documents were opened for these ten. No Swiss or French one lists its
  securities one by one.
- Each file is only the run of pages that lists the securities, cut from a report of up to 370 pages, because nobody
  uploads yearly accounts as a client statement. Decided before any reading. `--whole` reads the cut file as an upload.
- Hard cases on purpose: cost, book and market value side by side; start, bought, sold and end columns; quantity under
  the name; names over three lines; one line per country and sector; the same fund at four banks. Traps: sold and repaid
  lines without a value, running totals, subtotals. No document prints a price per line.
- Labels are drafted by Claude and not checked by a person. All ten documents agree with their printed totals or
  subtotals; two differ by 3 because of rounding.
- Only names of securities and figures are kept. The charity register uses one address for every file, so check a new
  document from it by hash and by figures.
- Fees on these pages are not labelled: do not score fees on h24.
- One run per frozen version with `--part h24`, with and without `--whole`, totals only.

**Result of h24** (SC-17.52, 2 Jan 2027, each version once, table model on and off give the same holdings):

| Version | Found | Wrong |
|---|---|---|
| Before the learned columns (main 4e540964) | 137 of 518 (26.4% [0, 54.9]) | 13 of 150 read |
| Learned columns, no person (main 0ed5e6fd, SC-5.86) | 137 of 518 | 13 of 150 |
| Same, `PCE_COLUMN_MODEL=off` | 139 of 518 | 13 of 152 |
| Same, proposed columns confirmed unchanged | 355 of 518 (68.5% [39.8, 90.8]) | 134 of 489, 107 of them in review |

- Without a person the model adds nothing here: no page prints a price, so no row is proved by its own arithmetic.
- "Confirmed unchanged" is a simulation: each page's proposal accepted without a look. An analyst would correct a wrong
  column, as on three Italian pages where the wrong amounts were taken (2 of 85 right).
- 27 wrong rows do not wait in review: countries, interest-rate types and a carried-forward sum read as holdings.
- Whole set, 22 pages, 4 cores: 29 s with the table model off, 79 s with it on.
- Never pool h24 with h20 to h23: other documents, and only their pages with securities. h24 is now open for tuning.

**Fresh set h25** (SC-17.55, 2 Jan 2027; now used, result below): the first set made of valuations that wealth managers sent to a paying
client. Two parts, never pooled.

| Part | Pages | Holdings with a value | What it is |
|---|---|---|---|
| `h25` | 39 of 6 documents | 403 | reports by RBC Brewin Dolphin, Rathbones, Evelyn Partners, Hargreaves Lansdown, Sarasin and Bar Harbor |
| `h25_accounts` | 4 of 2 documents | 79 | securities in the yearly accounts of two Italian foundations, the same kind as h24 |

- **New source.** Universities, health boards, a charity and a US state publish the report their manager sends them.
  About 110 documents were opened for these eight. All six reports are in English, none is from a Swiss bank.
- Each file is the manager's report alone, cut out of committee papers where needed, as an analyst would upload it.
  Decided before any reading.
- Hard cases on purpose: prices in another currency than the value, prices in pence or percent, bond values with accrued
  interest, names over three lines, no quantity at all. Four pages hold no holdings (transactions, cash movements,
  asset classes): a holding read there is wrong.
- Left out: pages that repeat holdings in a top ten. They are in the files but not scored.
- Labels are drafted by Claude and not checked by a person. Every report and the Cesena accounts agree with the printed
  total; two differ by 2 and 4 because of rounding. The Tortona pages print no total.
- Only names of securities and figures are kept: no people, no account numbers.
- Fees on these pages are not labelled. One run per frozen version with `--whole`, totals only.

**Result of h25** (SC-17.56, 2 Jan 2027, each version once, whole documents, table model on):

| Version | `h25` found | `h25` wrong | `h25_accounts` found | `h25_accounts` wrong |
|---|---|---|---|---|
| Before the learned columns (main 4e540964) | 303 of 403 (75.2% [36.0, 98.8]) | 0 of 303 read | 0 of 79 | 0 of 0 |
| SC-5.88, no person (main 0b8fd121) | **324 of 403 (80.4% [41.6, 99.6])** | 0 of 324 | 15 of 79 | 17 of 32 |
| Same, proposed columns confirmed unchanged on every page | 374 of 403 (92.8% [78.8, 100]) | 93 of 467, 91 in review | 15 of 79 | 43 of 58, 31 in review |
| Same, confirmed only where a report gave nothing | 372 of 403 | 45 of 417 | 15 of 79 | 41 of 56 |

| Report | Found, no person |
|---|---|
| Sarasin | 102 of 102 |
| Bar Harbor | 95 of 95 |
| Hargreaves Lansdown | 29 of 29 |
| RBC Brewin Dolphin | 58 of 60 |
| Evelyn Partners | 40 of 42, all waiting in review |
| Rathbones | 0 of 75 |

- On the 324 holdings found: quantity 219 of 219, price 210 of 219, code 122 of 140, currency 304 of 324, none given but
  wrong. The date is right on 27 of 39 pages and missing on the rest.
- The gain over the version before is 21 holdings, in Brewin Dolphin and Evelyn. The rest of the distance from h20 to h23 is the
  kind of document, not a better reader.
- Confirming the columns helps only where the app read nothing. On reports already read it adds subtotals as holdings
  and, on Bar Harbor, a wrong currency on 95 rows.
- Cesena: the book value was taken instead of the market value on 17 rows, and none waits in review. This is the worst
  kind of error and the first to fix.
- Time: 198 s for the six reports (71 pages, 4 cores).
- Six reports are few: quote the count with the interval, never 80% alone, and never pool with h20 to h24. h25 is now
  open for tuning. The next claim needs h26, from the same source.

**Fresh set h26** (SC-17.57, 2 Jan 2027; now used, result below): complete statements, as a client would upload them.

| Part | Pages | Holdings with a value | What it is |
|---|---|---|---|
| `h26` | 53 of 7 documents | 383 | statements by Schwab (City of Hidden Hills), Wells Fargo Advisors (Regional Access Project Foundation), Pershing (Town of Brunswick) and Comerica (Town of Newtown); portfolio lists of Salford (Kingswood), West of Scotland and SOAS |

- **Report two groups apart.** Sample guides of Schwab, Wells Fargo and Pershing are in older sets, so those layouts are
  not new, only the documents. Comerica, Salford, West of Scotland and SOAS are new layouts.
- Hard cases on purpose: purchase lots under each fund, a fund whose total is on the next page, blanks inside numbers, bond names cut
  short, no price, no quantity, negative cash. Six pages hold trades, income or cash only: a holding read there is wrong.
- Left out: the Wells Fargo page that repeats holdings outside the advisory programme.
- Labels are drafted by Claude and not checked by a person. Six documents agree with the printed total (Salford by 3,
  rounding); West of Scotland prints none.
- Only names of securities and figures are kept: no people, no account numbers. Fees are not labelled.
- One run per frozen version with `--part h26 --whole`, totals only. About 100 pages are read: run it in the background.

**Result of h26** (SC-17.58, 2 Jan 2027, each version once, whole documents, table model on):

| Version | Found | Wrong |
|---|---|---|
| SC-5.88, no person (main 0b8fd121) | 138 of 383 (36.0% [2.9, 75.9]) | 46 of 184 read |
| SC-5.89, no person (main 5c139e05) | **138 of 383 (36.0% [2.9, 75.9])** | 46 of 184, none in review |
| Same, proposed columns confirmed unchanged on every page | 354 of 383 (92.4% [75.6, 98.1]) | 54 of 408, 30 in review |
| Same, confirmed only where a document gave nothing | 354 of 383 | 47 of 401 |

| Document | Layout | Found, no person | Wrong | Found, columns confirmed |
|---|---|---|---|---|
| Schwab | known | 107 of 109 | 0 | 107 |
| Pershing | known | 19 of 24 | 5 | 19 |
| Wells Fargo | known | 0 of 15 | 39 | 0 |
| Comerica | new | 12 of 16 | 2 | 12 |
| Salford (Kingswood) | new | 0 of 51 | 0 | 50 |
| West of Scotland | new | 0 of 66 | 0 | 64 |
| SOAS | new | 0 of 102 | 0 | 102 |

- Known layouts 126 of 148, 44 wrong. New layouts 12 of 235, 2 wrong. The level of h25 did not carry over.
- SC-5.89 gained nothing here: on h25, which it was built on, it reads 394 of 403.
- **Wrong and not flagged is the first thing to fix.** On Wells Fargo each purchase lot ("Acquired 03/21/19") is accepted
  as a holding; on Pershing a lot is taken instead of the fund's total. Two Comerica rows have the right amount and a name cut short.
- The three lists without prices give nothing alone, because no row proves itself, and 216 of 219 after one confirmation.
- On the 138 found: quantity 138 of 138, price 137 of 137, code 10 of 137, currency 19 of 138 and 4 wrong, date 43 of
  53 pages.
- Time: 271 s for the seven files (4 cores); Schwab alone 115 s.
- Never quote h26 alone: the total of h25 to h27 is below. h26 is now open for tuning.

**Fresh set h27** (SC-17.59, 2 Jan 2027; now used, result below): complete documents, as a client would upload them.

| Part | Pages | Holdings with a value | What it is |
|---|---|---|---|
| `h27` | 56 of 6 documents | 808 | statements by Morgan Stanley (Hoover Presidential Foundation) and Washington Trust (Town of Tiverton); a Commonwealth portfolio review (Town of Chatham); two manager reports of the University of Reading, 2017 and 2021; the portfolio list of LSE |

- **Report each document apart.** LSE alone has 315 holdings and Morgan Stanley 206, so the total says little. The 2017 Reading report
  has a layout close to Sarasin in h25; the other five layouts are new.
- Hard cases on purpose: purchase lots with a Total row, a fund whose total is on the next page, unsettled purchases, three
  or four lines per holding, prices in another currency than the value, accrued interest on its own line, two lists side
  by side without price or quantity. Five pages hold no holdings: a holding read there is wrong.
- Labels are drafted by Claude and not checked by a person. Every document agrees with its printed total, within 2 of
  rounding.
- Only names of securities and figures are kept: no people, no account numbers. Fees are not labelled.
- One run per frozen version with `--part h27 --whole`, totals only. About 110 pages are read: run it in the background.

**Result of h27** (SC-17.60, 2 Jan 2027, each version once, whole documents, table model on):

| Version | Found | Wrong |
|---|---|---|
| SC-5.89, no person (main 5c139e05) | 485 of 808 (60.0% [29.4, 89.4]) | 8 of 493 read, none in review, and 157 currencies wrong |
| SC-5.90, no person (main d6d9f098) | **512 of 808 (63.4% [41.9, 90.6])** | 5 of 517 read, none in review |
| Same, proposed columns confirmed unchanged on every page | 611 of 808 (75.6% [58.2, 95.9]) | 36 of 647, 27 in review |
| Same, confirmed only where a document gave nothing | 512 of 808 | 5 of 517 |

| Document | Found, no person | Wrong | Found, columns confirmed | Wrong |
|---|---|---|---|---|
| Washington Trust | 77 of 77 | 0 | 77 | 0 |
| Commonwealth | 24 of 24 | 0 | 24 | 0 |
| Morgan Stanley | 194 of 206 | 4 | 198 | 12 |
| LSE | 157 of 315 | 1 | 157 | 1 |
| Reading 2021 | 36 of 80 | 0 | 66 | 5 |
| Reading 2017 | 24 of 106, all in review | 0 | 89 | 18 |

- **SC-5.90 adds little on unseen documents**: 27 holdings (24 on Reading 2017, 3 on Morgan Stanley), 3 wrong fewer, and no
  wrong currency where the version before had 157 (LSE). On h26, which it was built on, it reads 312 of 383. The high level
  of h27 comes mostly from easier documents.
- Every document gives something and almost nothing is wrong. **The danger is now a document read in part**: 296 holdings
  are missing and the app does not say so.
- LSE: only one of two lists side by side is read, and the list's printed total (539,694,233.52) was accepted as the value
  of its last fund, unflagged. Confirming the columns does not help: the other list is never proposed.
- Morgan Stanley: for four mutual funds a purchase lot is taken instead of the "Total" row. Bank deposits are missed.
- The Reading reports: holdings priced in another currency than the value, and accrued interest lines, are missed.
- On the 512 found: quantity 331 of 355, price 355 of 355, code 289 of 488, currency 331 of 512 and none wrong, date 49 of 56
  pages. Five quantities, prices or codes are wrong.
- Time: 439 s for the six files (4 cores), Morgan Stanley alone 218 s.
- Never quote h27 alone: the total of h25 to h28 is below. h27 is now open for tuning.

**Fresh set h28** (SC-17.61, 2 Jan 2027; now used, result below): complete documents, as a client would upload them.

| Part | Pages | Holdings with a value | What it is |
|---|---|---|---|
| `h28` | 35 of 5 documents | 501 | statements by UBS Financial Services (City of Clayton, 60) and Vanguard (an institute, 7); an RBC Brewin Dolphin valuation (Powys health board, 45); the investment lists of the University of Edinburgh (115) and of Mono County (274) |

- **Report each document apart**: Mono County alone is more than half. Brewin Dolphin is a layout known from h25, with a
  watermark across the rows; the other four are new.
- Hard cases on purpose: four to six lines per holding, last year's value or the book value beside today's, two lists side by
  side without price or quantity (as LSE in h27), subtotals in two columns, pictures of what the university's funds hold.
  Eight pages hold no holdings: a holding read there is wrong.
- Labels are drafted by Claude and not checked by a person. Every document agrees exactly with its printed total.
- Only names of securities and figures are kept: no people, no account numbers. Fees are not labelled.
- One run per frozen version with `--part h28 --whole`, totals only. About 60 pages are read.

**Result of h28** (SC-17.62, 2 Jan 2027, each version once, whole documents, table model on):

| Version | Found | Wrong |
|---|---|---|
| SC-5.90, no person (main d6d9f098) | 63 of 501 (12.6% [0.9, 70.1]) | 47 of 110 read, none in review |
| SC-5.91, no person (main 39fcba97) | **337 of 501 (67.3% [8.1, 100])** | 47 of 384, none in review |
| Same, proposed columns confirmed unchanged on every page | 339 of 501 (67.7% [8.9, 100]) | 77 of 416, 29 in review |
| Same, confirmed only where a document gave nothing | 337 of 501 | 59 of 396 |

| Document | Layout | Found before | Found now | Wrong now |
|---|---|---|---|---|
| Mono County | new | 0 of 274 | 274 | 0 |
| Brewin Dolphin, Powys | known | 45 of 45 | 45 | 0 |
| Vanguard | new | 7 of 7 | 7 | 0 |
| UBS, Clayton | new | 11 of 60 | 11 | 47 |
| Edinburgh | new | 0 of 115 | 0 | 0 |

- The whole gain is one document: a list without prices whose sum equals the printed total is now accepted alone.
- **UBS: amounts right, names wrong.** On all 47 the quantity, price and value are right, but the name read is the last line
  of the block ("EAI: $623 Current yield: 3.26%"). None is flagged, and a confirmation does not help.
- Edinburgh: two lists side by side with name and amount only. The fix made for LSE on h27 does not carry over, and nothing
  is proposed for a person to confirm.
- On the 337 found: quantity 60 of 334, price 43 of 60, code 272 of 287, currency 333 and none wrong, date 16 of 35 pages.
  Four quantities, prices or codes are wrong. The quantity of the county's list (its face amount) is not read.
- Time: 149 s for the five files (4 cores).
- Never quote h28 alone: the total of h25 to h29 is below. h28 is now open for tuning.
- Slip, same day: while testing a check on totals, the reader's author printed one line about the addepar file of `held_out`
  (number read, sum, printed total). No holding and no page was seen, so the file stays closed.

**Fresh set h29** (SC-17.63, 2 Jan 2027; now used, result below): complete documents, as a client would upload them.

| Part | Pages | Holdings with a value | What it is |
|---|---|---|---|
| `h29` | 76 of 7 documents | 458 | LPL Financial statement (a college foundation, 27); trust account statement (Town of Dewey Beach, 45); National Financial Services statement (a water district, 10); Chandler Asset Management statement (City of Arcata, 109); portfolio lists of Union Sanitary District (153), Clark County Water Reclamation District (45) and Abertay University (69) |

- **Report each document apart.** The first three are private-client statements; the last four are long lists of mostly bonds.
- Hard cases on purpose: quantity above price and the value between two lines of a name; the code on the line between two
  lines; the average balance or the cost beside the value; one row per purchase with no line that adds them up; many pages of
  transactions, income and cash flow that name the same securities. 46 pages hold no holdings: one read there is wrong.
- Labels are drafted by Claude and not checked by a person. Five documents agree exactly with their printed total;
  Chandler differs by 0.09 and Abertay by 3 pounds, both from rounding in the print.
- Only names of securities and figures are kept: no people, no account numbers. Fees are not labelled.
- One run per frozen version with `--part h29 --whole`, totals only.

**Result of h29** (SC-17.64, 2 Jan 2027, each version once, whole documents, table model on):

| Version | Found | Wrong |
|---|---|---|
| SC-5.91, no person (main 39fcba97) | 144 of 458 (31.4% [7.1, 57.9]) | 2 of 146 read, none in review |
| SC-5.93, no person (main 290c197b) | **144 of 458 (31.4% [7.1, 57.9])** | 14 of 158, none in review |
| Same, proposed columns confirmed unchanged on every page | 304 of 458 (66.4% [40.3, 85.3]) | 129 of 433, 115 in review |
| Same, confirmed only where a document gave nothing | 167 of 458 | 74 of 241 |

| Document | Found before | Found now | Wrong now | Found after confirming |
|---|---|---|---|---|
| NFS, Crestline | 10 of 10 | 10 | 0 | 10 |
| Trust account, Dewey Beach | 43 of 45 | 43 | 2 | 43 |
| Union Sanitary District | 70 of 153 | 70, all in review | 0 | 139 |
| Clark County | 21 of 45 | 21 | 0 | 21 |
| Chandler, Arcata | 0 of 109 | 0 | 12 | 68 |
| LPL, a college foundation | 0 of 27 | 0 | 0 | 0 |
| Abertay | 0 of 69 | 0 | 0 | 23 |

- **The fixes built on h28 brought nothing here**: the same 144 holdings, and 12 new wrong rows ("Final Maturity", "Dividend")
  taken from Chandler's cash flow and transaction pages. On h28 itself the same version reads 499 of 501. A rule made for one
  layout does not carry over; the proposed columns do (144 to 304), at the price of 115 wrong rows for a person to reject.
- The new check against the printed total: passes on the two documents whose amounts are complete, fails on Chandler (rightly, but
  it compares with the par total), finds no total on the other four, where holdings are missing and a total is printed.
- On the 144 found: quantity 74, price 53 of 53 printed, code 140 of 143, currency 123 and none wrong, date 71 of 74 pages.
- Time: 272 s for the seven files (4 cores).
- Never quote h29 alone: the total of h25 to h30 is below. h29 is now open for tuning.

**Fresh set h30** (SC-17.65, 2 Jan 2027; now used, result below): complete documents, as a client would upload them.

| Part | Pages | Holdings with a value | What it is |
|---|---|---|---|
| `h30` | 152 of 6 documents | 861 | Merrill Lynch statement (a medical society, 140); a manager's portfolio review with four portfolios (a residents' association, 156); PFM Asset Management report with three portfolios (City of St. Louis, 155); investment reports of the City of Madison (128) and the City of San Diego (68); securities portfolio of Cassa Forense, **in Italian** (214) |

- **Report each document apart.** Merrill and the portfolio review are what a private client would bring; the three cities are
  long lists of bonds; the Italian tables come from the yearly accounts of a pension fund.
- Hard cases on purpose: 29 pages of transactions beside 12 of holdings; market value above price and cost above unit cost; three or
  four portfolios in one file; accrued interest as a line of its own; Italian numbers, 15 columns, values in euro for
  securities in seven other currencies. 102 pages hold no holdings: one read there is wrong.
- Labels are drafted by Claude and not checked by a person. Every document agrees with its printed totals.
- Only names of securities and figures are kept: no people, no account numbers. Fees are not labelled.
- One run per frozen version with `--part h30 --whole`, totals only.

**Result of h30** (SC-17.67, 2 Jan 2027, each version once, whole documents, table model on):

| Version | Found | Wrong |
|---|---|---|
| SC-5.93, no person (main 290c197b) | 355 of 861 (41.2% [8.5, 80.6]) | 14 of 369 read, none in review |
| SC-5.94, no person (main 0c5c76aa) | **339 of 861 (39.4% [8.1, 79.9])** | 14 of 353, none in review |
| Same, proposed columns confirmed unchanged on every page | 629 of 861 (73.1% [34.4, 99.5]) | 141 of 770, 123 in review |

| Document | Found before | Found now | Wrong now | Found after confirming |
|---|---|---|---|---|
| Merrill Lynch, a medical society | 140 of 140 | 140 | 0 | 140 |
| City of Madison | 9 of 128 | 128 | 11 | 128 |
| PFM, City of St. Louis | 135 of 155 | 0 | 0 | 155 |
| City of San Diego | 64 of 68 | 64 | 0 | 64 |
| Manager's portfolio review, Green Valley | 7 of 156 | 7 | 3 | 142 |
| Cassa Forense (Italian) | 0 of 214 | 0 | 0 | 0 |

- **No gain again on documents never seen**: SC-5.94 wins 119 holdings on Madison and loses 135 on PFM.
- The loss has one cause: `columns._market_value` takes the issuer for the name instead of the CUSIP, so the line "Security Type
  Sub-Total" has a name and is no longer seen as a total; no list adds up. With that step off, the nine lists come back.
- Madison's 11 wrong are its summary by security type, the review's 3 are totals of a class. The review prints value over price in
  one column. Cassa Forense prints 15 columns, and the app does not know its document type.
- On the 339 found: quantity 338 of 338, price 203 of 210, code 316 of 331, currency 211 and none wrong, date 114 of 152 pages.
- Time: 667 s for the six files (4 cores), 352 s for the portfolio review alone.
- Never quote h30 alone: the total of h25 to h31 is below. h30 is now open for tuning.

**Fresh set h31** (SC-17.68, 2 Jan 2027; now used, result below): complete documents, as a client would upload them.

| Part | Pages | Holdings with a value | What it is |
|---|---|---|---|
| `h31` | 97 of 6 documents | 508 | Schwab statements of three accounts (an institute, 43) and of one in the newer layout (a foundation, 20); Vanguard portfolio review with two portfolios (a library, 14); cash and investment report with a Pershing account (City of Delafield, 50); securities in the yearly accounts of two pension funds, **in Italian**: EPAP (348) and ENPAP (33) |

- **Report each document apart**: EPAP alone is two thirds of the holdings. The two Italian ones are yearly accounts, not statements.
- Hard cases on purpose: cost printed under the market value; bond names over six lines; returns and benchmarks between the
  funds; lists without a price or a title for the amount; book and market value side by side; write-downs under the list.
  70 pages hold no holdings: one read there is wrong.
- Labels are drafted by Claude and not checked by a person. Every document agrees with its printed totals.
- Only names of securities and figures are kept: no people, no account numbers. Fees are not labelled.
- One run per frozen version with `--part h31 --whole`, totals only.

**Result of h31** (SC-17.69, 2 Jan 2027, each version once, whole documents, table model on):

| Version | Found | Wrong |
|---|---|---|
| SC-5.94, no person (91f04c0e) | 192 of 508 (37.8% [23.7, 87.7]) | 70 of 262 read, none in review |
| SC-5.95, no person (main 840bf1d1) | **230 of 508 (45.3% [30.8, 92.6])** | 71 of 301, 1 in review |
| SC-5.94, proposed columns confirmed unchanged on every page | 208 of 508 (40.9% [27.3, 93.1]) | 145 of 353, 75 in review |
| SC-5.95, same | 246 of 508 (48.4% [33.1, 93.1]) | 144 of 390, 74 in review |

| Document | Found before | Found now | Wrong now | After confirming: found, wrong |
|---|---|---|---|---|
| Schwab, three accounts of an institute | 0 of 43 | 38, all in review | 1 | 38, 1 |
| Schwab newer layout, a foundation | 19 of 20 | 19 | 0 | 19, 7 |
| Vanguard portfolio review, a library | 0 of 14 | 0 | 0 | 12, 40 |
| City of Delafield | 47 of 50 | 47 | 45 | 47, 71 |
| EPAP (Italian) | 96 of 348 | 96 | 25 | 100, 25 |
| ENPAP (Italian) | 30 of 33 | 30 | 0 | 30, 0 |

- The whole gain of SC-5.95 is one document, whose type was unknown before. The other five are unchanged.
- **EPAP has one cause**: coupons inside bond names ("4.85") vote for a decimal point, so `holdings._decimal_mark` decides
  nothing on five of six pages. In a trial with the comma forced, the column reader gives 346 rows, and their sum
  equals the labels on four of the six pages. That trial is not a result.
- Delafield: 43 of the 45 wrong are fund balances and bank accounts on its first two pages, none flagged.
- Vanguard: type not recognised, names on two lines around the amount. Confirming also accepts return and benchmark pages.
- Confirming the columns helps little here (+16) and doubles the wrong rows. On h30 it added 290.
- On the 230 found: quantity 195 of 199, price 56 of 56, code 154 of 208, currency 225 and none wrong, date 84 of 97 pages.
- Time: 472 s for the six files (4 cores), 177 s for the Schwab statements alone.
- Never quote h31 alone: the total of h25 to h32 is below. h31 is now open for tuning.

**Fresh set h32** (SC-17.70, 2 Jan 2027; now used, result below): complete documents, as a client would upload them.

| Part | Pages | Holdings with a value | What it is |
|---|---|---|---|
| `h32` | 54 of 6 documents | 521 | Charter Trust (Bar Harbor) statement of a library (66); manager's appraisal of a city pension fund, Berkley (60); investment report of the City of Long Beach, a scan with a text layer (177); holdings of the Imperial College endowment, two lists side by side (39); securities in the yearly accounts of two bank foundations, **in Italian**: Carispo (68) and Monte dei Paschi di Siena (111) |

- **Report each document apart.** The two Italian ones are yearly accounts, not statements. None is from a Swiss bank.
- Hard cases on purpose: two lines per holding with a zero position between; the same issuer with the same amount several times;
  nominal, book and market value side by side; positions sold in the year on the same list; names beside or between the figures;
  sectors, countries, trades and dividends that are not holdings. 31 pages hold no holdings: one read there is wrong.
- On the Long Beach scan the labels follow the page image, not the slips of its text layer.
- Labels are drafted by Claude and not checked by a person. Every document agrees with its printed totals.
- Only names of securities and figures are kept: no people, no account numbers. Fees are not labelled.
- One run per frozen version with `--part h32 --whole`, totals only.

**Result of h32** (SC-17.71, 2 Jan 2027, each version once, whole documents, table model on):

| Version | Found | Wrong |
|---|---|---|
| SC-5.95, no person (840bf1d1) | 213 of 521 (40.9% [16.9, 76.4]) | 14 of 227 read, none in review |
| SC-5.96, no person (main f3c273ae) | **213 of 521 (40.9% [16.9, 76.4])** | the same 14 of 227 |
| Either one, proposed columns confirmed unchanged on every page (simulation) | 437 of 521 (83.9% [62.7, 95.3]) | 90 of 527, 76 in review |

| Document | Found | Wrong | After confirming: found, wrong |
|---|---|---|---|
| Charter Trust statement, a library | 66 of 66 | 0 | 66, 0 |
| Berkley, manager's appraisal | 60 of 60 | 0 | 60, 0 |
| City of Long Beach, a scan | 13 of 177 | 5 | 150, 40 |
| Imperial College endowment | 0 of 39 | 0 | 0, 7 |
| Fondazione Carispo (Italian) | 25 of 68 | 8 | 61, 10 |
| Fondazione Monte dei Paschi (Italian) | 49 of 111 | 1 | 100, 33 |

- **SC-5.96 changes nothing here**: both versions read exactly the same facts. Its gain on h31 (479 of 508) came after tuning
  on h31 and is not a result.
- **The columns are proposed right and then not used.** On Long Beach, Carispo and Monte dei Paschi the proposals find
  224 more holdings. Most of these tables print book and market value side by side.
- Confirming every page also accepts pages that hold no holdings: 38 wrong rows come from the trades page of Long Beach
  and 30 from sector, country and yearly summary tables of Monte dei Paschi.
- Long Beach, last list page (19 holdings): not read even after confirming. Imperial: type not recognised, two lists side by
  side with name and amount only.
- None of the 14 wrong is flagged: 5 purchases, 6 asset class totals, 2 figures from text or a second table, 1 cut name.
- On the 213 found: quantity 159 of 159, price 126 of 126, code 134 of 142, currency 173 and none wrong, date 43 of 54 pages.
- Time: 131 s for the six files (4 cores).
- Never quote h32 alone: the total of h25 to h33 is below. h32 is now open for tuning.

**Fresh set h33** (SC-17.72, 2 Jan 2027; now used, result below): complete statements and lists, as a client would upload them.

| Part | Pages | Holdings with a value | What it is |
|---|---|---|---|
| `h33` | 82 of 8 documents | 435 | U.S. Bank statement of a university endowment (74); First Interstate Bank statement of a hospital foundation (63); portfolio review of Salt Lake County (60); securities in yearly accounts, **in Italian**: pension funds EPPI (91), ENPAB (43), Previmoda (51), foundations of Vignola (35) and Sardegna (18) |

- **Report each document apart.** The five Italian ones are yearly accounts, not statements. None is from a Swiss bank.
- Hard cases on purpose: name on the line above the figures; fund, rating and code lines between; a year's movements with the
  closing value last; book and market value side by side; sold positions at zero; the same bonds in text and in a table;
  purchases, dividends, currencies and unquoted stakes that are not holdings. 51 pages hold no holdings.
- Page 129 of EPPI repeats 13 funds in an impairment table and is left out: the scorer counts a holding once per page.
- Labels are drafted by Claude and not checked by a person. Every document agrees with its printed totals, except Previmoda,
  which prints its 50 largest securities without a total.
- Only names of securities and figures are kept: no people, no account numbers. Fees are not labelled.
- One run per frozen version with `--part h33 --whole`, totals only.

**Result of h33** (SC-17.72, 2 Jan 2027, each version once, whole documents, table model on):

| Version | Found | Wrong |
|---|---|---|
| SC-5.96, no person (f3c273ae) | 307 of 435 (70.6% [40.6, 90.5]) | 32 of 339 read, none flagged |
| SC-5.97, no person (main 710caa81) | **307 of 435 (70.6% [40.6, 90.5])** | the same 32 of 339 |
| SC-5.97, proposed columns confirmed unchanged on every page (simulation) | 415 of 435 (95.4% [88.6, 99.6]) | 102 of 517, 68 in review |

| Document | Found | Wrong | After confirming: found, wrong |
|---|---|---|---|
| U.S. Bank statement, a university | 63 of 74 | 11 | 64, 31 |
| First Interstate Bank statement, a hospital foundation | 63 of 63 | 0 | 63, 14 |
| Salt Lake County, portfolio review | 0 of 60 | 0 | 59, 16 |
| EPPI (Italian) | 91 of 91, 42 in review | 10 | 91, 18 |
| ENPAB (Italian) | 43 of 43 | 0 | 43, 0 |
| Previmoda (Italian) | 34 of 51 | 11 | 51, 15 |
| Fondazione di Vignola (Italian) | 13 of 35 | 0 | 34, 8 |
| Fondazione di Sardegna (Italian) | 0 of 18 | 0 | 10, 0 |

- **SC-5.97 changes nothing here**: both versions read exactly the same facts on every file. Its 450 of 521 on h32 came after
  tuning on h32 and is not a result. The better score of this set comes from easier documents, not from a better reader.
- **The columns are proposed right and then not used**, as on h32: Salt Lake County 59, Vignola 21, Previmoda 17, Sardegna 10.
  Salt Lake County and Sardegna: type not recognised. Previmoda: the list goes on without a header on the next page.
- U.S. Bank: 8 of the 11 missed have the right amount under a wrong name, seven times the rating line between the name and the figures.
- None of the 32 wrong is flagged: 8 wrong names, 3 rows of a bond maturity page, 10 costs of the year (EPPI), 11 currencies
  (Previmoda).
- Sardegna, first page (8 government bonds with the year's movements): 7 not read even after confirming.
- On the 307 found: quantity 172 of 263, price 126 of 126, code 180 of 193, none wrong; currency 200 and none wrong; date 79 of 82 pages.
- Time: 248 s for the eight files (4 cores).
- Never quote h33 alone: the total of h25 to h39 is below. h33 is now open for tuning.

**Fresh set h34** (SC-17.73, 2 Jan 2027; now used, result below): the first set for the proposals of SC-5.98.

| Part | Pages | Holdings with a value | What it is |
|---|---|---|---|
| `h34` | 65 of 7 documents | 362 | Raymond James statement of a university foundation (15); Fifth Third Bank report of a county health trust (12); schedule of a British charitable trust (39); RBC Brewin Dolphin valuation of a Welsh health charity (56); securities in yearly accounts, **in Italian**: foundations Carisap (113), Carige (25), Cariparma (102) |
| `h34_none` | 54 of 4 documents | 0 | Documents that hold nothing of a client: a manager's guide to risk, analysts' target prices for a list of shares (Italian), a town's notes to its accounts, a Swiss bank's tariff (German). **Every holding read here is wrong** |

- **Give two figures, never one sum**: holdings counted without a person (right, wrong), and holdings proposed for a person to
  check (reason `columns_proposed`; right, wrong).
- **Report each document apart.** The three Italian ones are yearly accounts, not statements. None is from a Swiss bank.
- Hard cases on purpose: a text layer that cannot be read, so the image must be (Brewin Dolphin); purchase lots under each
  security; names of two or three lines with dividends beside the value; last year's list before the current one (Carisap); book
  and market value side by side; purchases of the year listed again; a table beside running text.
- All issuers are new, except RBC Brewin Dolphin (two other clients in h25 and h28) and, in `h34_none`, Fondazione Carit (h24).
  An older tariff of the Swiss bank is in the specimen corpus.
- Labels are drafted by Claude and not checked by a person. Every document agrees with its printed totals.
- Only names of securities and figures are kept: no people, no account numbers. Fees are not labelled.
- One run per frozen version with `--part h34 --whole` and `--part h34_none --whole`, totals only.

**Result of h34** (SC-17.73, 2 Jan 2027, each version once, whole documents, table model on):

| Version | Counted without a person | Proposed for a person to check |
|---|---|---|
| SC-5.97 (710caa81) | 165 of 362 right (45.6% [12.4, 80.6]), 107 wrong of 272 | none |
| SC-5.98 (main 6b70c2b7) | **the same 165 right, the same 107 wrong** | **64 right, 51 wrong** |

| Document | Holdings | Counted: right, wrong | Proposed: right, wrong |
|---|---|---|---|
| Raymond James statement, a university foundation | 15 | 14, 50 | 0, 0 |
| Fifth Third Bank report, a county | 12 | 0, 4 | 0, 0 |
| Charles Peel Charitable Trust, schedule | 39 | 1, 1 | 1, 24 |
| RBC Brewin Dolphin valuation, a health charity | 56 | 0, 0 | 0, 0 |
| Fondazione Carisap (Italian) | 113 | 107, 35 | 1, 5 |
| Fondazione Carige (Italian) | 25 | 17, 17 | 0, 0 |
| Fondazione Cariparma (Italian) | 102 | 26, 0 | 62, 22 |
| Four documents without client holdings (`h34_none`) | 0 | 0, 0 | 0, 0 |

- **The proposals changed nothing that is counted**, as planned. They brought 64 more right holdings in front of a person, 62 of
  them in one document, and 51 wrong ones: 44% of the proposals are wrong, against 3 in 10 on the sets used for training.
- **No holding was read or proposed in the four documents that hold none**, analysts' target prices for about 50 shares included.
- **107 wrong holdings are counted, and only one is flagged.** 50 are purchase lots ("LOT 1") counted next to their security, so the
  Raymond James positions add up to 10.4 instead of 7.1 million; 35 are the list of 1 January printed before the current one (Carisap); 8 are book values taken for
  market values and 9 are cash or results of the managed account (Carige); 4 are asset classes (Fifth Third); 1 is a
  reorganisation line.
- **Brewin Dolphin, 56 holdings, nothing read:** the text layer holds only private-use characters (U+F020 and up). The app takes it for
  text, so it never reads the image, and the document type stays unknown.
- Charles Peel: the 24 wrong proposals take the book value, not the market value, and many lose the name on the line above.
- Cariparma: the 22 wrong proposals are the table of the year's purchases and repayments.
- On the 165 counted right: quantity 29 of 132, price 17 of 17, code 120 of 120, none wrong; currency 50 and none wrong; date
  37 of 65 pages.
- Time: 184 s for the seven files, 234 s for the four without holdings (4 cores). The five pages of the tariff alone take 48 s.
- Never quote h34 alone: the total of h25 to h39 is below. h34 is now open for tuning.

**Fresh set h35** (SC-17.74, 2 Jan 2027; now used, result below): the first set for SC-5.99, which was tuned on h34.

| Part | Pages | Holdings with a value | What it is |
|---|---|---|---|
| `h35` | 138 of 8 documents | 391 | D.A. Davidson statement of a US hospital foundation (50); a year of quarterly reports of a city fund (29); accounts of four British charities, one of them a scan (29, 50, 33, 80); **in Italian**: yearly accounts of Fondazione CR Cento (20) and the 50 largest securities of two compartments of a pension fund (100) |
| `h35_none` | 34 of 4 documents | 0 | Accounts of a British charity without a list (a scan); yearly accounts of two Swiss foundations with classes of funds only (German); trades of a pension fund in its own group's securities (Italian). **Every holding read here is wrong** |

- **Chosen on purpose for what SC-5.99 changed**: purchase lots without the word "lot" (Allsop); earlier lists in the same file (four
  quarters, Sacramento); opening and closing holding in one row (Seccombe); a block of movements for each bond (Cento). So it is
  harder than a random file, and the result must say so.
- **Give two figures, never one sum**: counted without a person, and proposed for a person to check. Say apart what was read from an image.
- No public file with an unreadable text layer was found besides the one in h34.
- The Italian documents print book value (Cento) or value only (pension fund). None is from a Swiss bank.
- Every issuer is new, except the hospital: another bank's statement of it is in h33.
- Labels are drafted by Claude and not checked by a person. Every document agrees with its printed totals.
- Only names of securities and figures are kept: no people, no account numbers. Fees are not labelled.
- One run per frozen version with `--part h35 --whole` and `--part h35_none --whole`, totals only.

**Result of h35** (SC-17.74, 2 Jan 2027, each version once, whole documents, table model on):

| Version | Counted without a person | Proposed for a person to check |
|---|---|---|
| SC-5.98 (6b70c2b7) | 167 of 391 right (42.7% [6.0, 77.1]), 197 wrong of 364 | 38 right, 4 wrong |
| SC-5.99 (main 90ab5248) | **the same 167 right, the same 197 wrong** | **the same** |

| Document | Holdings | Counted: right, wrong | Proposed: right, wrong |
|---|---|---|---|
| D.A. Davidson statement, a hospital foundation | 50 | 31, 8 | 0, 3 |
| City of Sacramento, Clark fund, four quarters in one file | 29 | 29, 117 | 0, 0 |
| Allsop charity, purchases listed one by one | 29 | 0, 21 | 0, 0 |
| Botteley charity | 50 | 7, 0 | 38, 0 |
| Catholic charity, a scan (read from the image) | 33 | 0, 35 (all flagged) | 0, 0 |
| Seccombe charity, opening and closing holding in one row | 80 | 0, 0 | 0, 0 |
| Fondazione CR Cento (Italian) | 20 | 0, 2 | 0, 0 |
| Prevedi pension fund (Italian) | 100 | 100, 14 (6 flagged) | 0, 1 |
| Three documents without holdings (`h35_none`) | 0 | 0, 38 | 0, 0 |
| Fourth document without holdings, a Swiss foundation | 0 | **not read: the reader stops with an error** | |

- **SC-5.99 changed no fact on these documents.** The two readings are identical, although the set was chosen for its cases.
- **Earlier lists are still counted: 84 wrong holdings in Sacramento.** Each list prints its date ("September 30, 2022") alone under the
  title, and the app read no date in this file (0 of 34 pages). Without dates it cannot tell which list is the latest. Another 33 are
  amounts of the activity pages.
- **Read from an image: 35, all wrong and all flagged** (the list does not match its total). The page prints two values for each
  security, and the app took last year's.
- The other wrong ones: 21 donations (Allsop), 14 balance lines and futures (Prevedi), 8 under the name "Client investment"
  (D.A. Davidson; the name is on the line above), 2 movements (Cento).
- **Nothing right in four documents.** Allsop's list of investments, Cento's blocks for each bond and Seccombe's table were not read;
  Seccombe's document type stays unknown.
- **`h35_none`:** the 38 wrong ones are trades in a pension fund's conflict-of-interest table, none flagged.
- **One public PDF stops the reader**: a damaged annotation in the file (`PSSyntaxError`, raised by pdfplumber from `_form_cells`). Both versions fail.
- On the 167 counted right: quantity 67 of 67, price 60 of 60, code 101 of 160, none wrong; currency 160 right, 4 wrong; date 72 of
  138 pages.
- Time: 496 s for the eight files (4 cores), 82 s for the four others.
- Never quote h35 alone: the total of h25 to h39 is below. h35 is now open for tuning.

**Fresh set h36** (SC-17.75, 2 Jan 2027; now used, result below): the first set for SC-5.100, which was tuned on h35.

| Part | Pages | Holdings with a value | What it is |
|---|---|---|---|
| `h36` | 93 of 8 documents | 438 | WCM report of a US college foundation (88); Bar Harbor review of a town's trust funds (36); endowment list of a US student foundation (54); accounts of two British charities, both scans (18, 41); fund list of a US university endowment (87); monitoring report of a school foundation (14); **in Italian**: the 50 largest securities of two compartments of the Laborfonds pension fund (100) |
| `h36_none` | 29 of 4 documents | 0 | Monthly accounts of a US church with its own funds; balances of a town's own trust funds; performance of a church endowment by class; accounts of a German foundation, partly images. **Every holding read here is wrong** |

- **Not selected for what SC-5.100 changed**: every usable file found, leaving out known issuers and layouts. Hard cases came by chance:
  names wrapped around their row (WCM), turned pages and book value only (Geoffrey Clark), no quantity (two fund lists).
- **Give two figures, never one sum**: counted without a person, and proposed for a person to check. Say apart what was read from an image.
- **Report each document apart.** Three are lists of funds or securities, not statements. None is from a Swiss bank.
- Every issuer is new; another client's Bar Harbor report is in an earlier set.
- The sweep account and the insured deposit that the lists print as a line are counted as holdings, as in h26 and h28.
- Labels are drafted by Claude and not checked by a person. Every document agrees with its printed total, except Laborfonds, which
  prints none: its ISIN check digits are right.
- Only names of securities and figures are kept: no people, no account numbers. Fees are not labelled.
- One run per frozen version with `--part h36 --whole` and `--part h36_none --whole`, totals only.

**Result of h36** (SC-17.75, 2 Jan 2027, SC-5.100 = main c82b25ca, once, whole documents, table model on):

Counted without a person: **181 of 438 right (41.3% [20.0, 72.9]), 93 wrong of 274, 10 of them flagged.**
Proposed for a person to check: 82 right, 40 wrong.

| Document | Holdings | Counted: right, wrong | Proposed: right, wrong |
|---|---|---|---|
| WCM report, a college foundation | 88 | 16, 6 | 19, 19 |
| Bar Harbor review, a town's trust funds | 36 | 36, 0 | 0, 0 |
| UC San Diego Student Foundation | 54 | 54, 1 (all flagged) | 0, 0 |
| F C Charitable Trust, a scan (read from the image) | 18 | 18, 9 (all flagged) | 0, 0 |
| Geoffrey Clark Charitable Trust, a turned scan | 41 | 0, 0 | 0, 0 |
| University of Kentucky, list of funds | 87 | 7, 0 (all flagged) | 0, 0 |
| Foundation for Lincoln Public Schools | 14 | 10, 0 | 4, 0 |
| Laborfonds pension fund (Italian) | 100 | 40, 77 | 59, 21 |
| Four documents without holdings (`h36_none`) | 0 | 0, 56 | 0, 2 |

- **Three documents read in full, one scan among them** (18 of 18, all waiting in review).
- **76 of the 93 wrong ones are trades not yet settled** in the Italian pension fund's report: a table of title, quantity, broker and
  amount under "Acquisti" and "Vendite". SC-5.100 leaves out activity pages, but not this one. The 9 of the scan are its sales page.
- **Names around the row (WCM):** the name starts above the row and ends under it. The app takes the heading of the group or the last
  piece, so the amount is right under a wrong or cut name: 6 counted and 18 proposed.
- **Not read:** the turned scan (type unknown) and 80 of 87 funds in the list without quantities (Kentucky, whole first page).
- **`h36_none`:** 38 are a town's own trust funds and 18 are budget lines of a church, none flagged. The two others gave nothing.
- No file stopped the reader.
- On the 181 counted right: quantity 146 of 164, price 52 of 52, code 123 of 132, currency 61; none of them wrong. Date 37 of 93 pages.
- Time: 468 s for the eight files (4 cores), 203 s for the four others.
- Never quote h36 alone: the total of h25 to h39 is below. h36 is now open for tuning.

**Fresh set h37** (SC-17.76, 2 Jan 2027; now used, result below): the first set for SC-5.101, which was tuned on h36.

| Part | Pages | Holdings with a value | What it is |
|---|---|---|---|
| `h37` | 145 of 8 documents | 339 | Benefit Trust Company statement of a US college district's trust, with every dividend and sale (15); monthly report of a student fund (20); City of Berkeley investment report (62); Fiducient review of a city pension plan (28); University of Nebraska endowment by manager (11); accounts of a British charity, list on turned pages (53); **in Italian**: securities of the pension funds Espero, two compartments (100), and Solidarietà Veneto, guaranteed compartment (50) |
| `h37_none` | 38 of 4 documents | 0 | Accounts and budget of a school foundation; movements of a diocese's own endowment funds; an adviser's proposal with model portfolios; statements of two scholarship funds. **Every holding read here is wrong** |

- **Not selected for what SC-5.101 changed**: every usable file found, leaving out known issuers and layouts.
- **Give two figures, never one sum**: counted without a person, and proposed for a person to check. Say apart what was read from an image.
- **Report each document apart.** One is a bank statement. None is from a Swiss bank. Espero and Solidarietà are parts of long reports
  (pages 119-126 and 139-141; 22-27), Meriden too (1, 14, 15, 18-31), so that its list is not repeated.
- **Labels corrected after the reading**: 15 securities of Berkeley's three trust funds (pages 26 to 28) had been left out by
  mistake. They agree with the printed totals. The result below gives both counts.
- Classes and cash are not holdings: private investments of Nebraska, cash of the student fund and of the bank statement.
- Labels are drafted by Claude and not checked by a person. Every document agrees with its printed total, except the student fund and
  Espero, which print only the largest holdings: there quantity times price, and the ISIN check digits, are right.
- Only names of securities and figures are kept: no people, no account numbers. Fees are not labelled.
- One run per frozen version with `--part h37 --whole` and `--part h37_none --whole`, totals only.

**Result of h37** (SC-17.76, 2 Jan 2027, SC-5.101 = main 7bcc8cd7, once, whole documents, table model on):

Counted without a person: **251 of 339 right (74.0% [33.5, 92.3]), 43 wrong of 294, none of the 43 flagged.**
Proposed for a person to check: 26 right, 68 wrong. With the labels as frozen: 243 of 324 right, 51 wrong; proposed the same.

| Document | Holdings | Counted: right, wrong | Proposed: right, wrong |
|---|---|---|---|
| Benefit Trust Company statement, a college district | 15 | 0, 0 | 0, 0 |
| Archway student fund, Bryant University | 20 | 0, 0 | 0, 0 |
| City of Berkeley | 62 | 55, 40 | 0, 8 |
| Espero pension fund (Italian) | 100 | 100, 0 | 0, 43 |
| Solidarietà Veneto pension fund (Italian) | 50 | 43, 3 | 0, 2 |
| City of Meriden, pension plan | 28 | 0, 0 | 26, 11 |
| University of Nebraska | 11 | 0, 0 | 0, 4 |
| Brendon Hills Charity, list on turned pages | 53 | 53, 0 (all flagged) | 0, 0 |
| Four documents without holdings (`h37_none`) | 0 | 0, 29 | 0, 8 |

- **The higher score comes mostly from three clean lists** (208 of 251 in Espero, Berkeley and Brendon Hills), so it does not prove that SC-5.101 reads better. The version before did not read this set.
- **Wrong rows counted without a question are still there: 43, and 29 more in `h37_none`.** 26 are amounts in Berkeley's tables of
  interest earned by security, 11 its balances by fund, 3 its pooled cash. Solidarietà: 3 rows of a table on page 24. The 29 are one
  diocese's own endowment funds: the kind of page SC-5.101 should hold back, and it held back only 8.
- **A person must reject more than confirm**: 68 of the 94 proposed rows are wrong, 37 of them currency hedges and breakdowns in Espero.
- **Not read:** the bank statement (units before the name) and the student fund (taken for a price list). Nebraska's page prints two
  amounts for each manager, and the app proposed the second one.
- Nothing was read from an image. No file stopped the reader.
- On the 251 counted right: quantity 108 of 108, code 196 of 198, currency 231; 2 figures wrong. Date 118 of 145 pages.
- Time: 310 s for the eight files (4 cores), 198 s for the four others.
- Quote h25 to h37 together, counted without a person: 3,308 of 6,408 (51.6% [40.9, 62.5]) on 88 documents, 683 of 3,991 read
  wrong. Each set was read by the version of its day. h37 is now open for tuning.

**Fresh set h38** (SC-17.77, 2 Jan 2027; now used, result below): the first set for main bf213e03 (SC-5.102 to SC-5.104), tuned on h37.

| Part | Pages | Holdings with a value | What it is |
|---|---|---|---|
| `h38` | 81 of 7 documents | 386 | RedTree report of a US public library (44); Zions Bancorporation custody statement of a city, with transactions (82); student fund of the University of Miami (23); accounts of a British charity, a scan, with last year's values next to this year's (53); **in Italian**: the 50 largest securities of the Zurich group's staff pension fund (50), two compartments of Banca del Piemonte's open pension fund (62), bonds and shares in ENPAIA's accounts, with purchases and sales of the year (72) |
| `h38_none` | 50 of 4 documents | 0 | Accounts of the Swiss Heart Foundation with classes only; an empty tax form for securities of the canton of Basel-Stadt; composites of six funds of San Diego; accounts of a British charity without a list. **Every holding read here is wrong** |

- **Not selected for what SC-5.102 to SC-5.104 changed**: every usable file found, leaving out known issuers and layouts. ENPAIA
  happens to print purchases and sales per security, as in SC-5.103.
- **Give two figures, never one sum**: counted without a person, and proposed for a person to check. Say apart what was read from an image.
- **Report each document apart.** One is a bank statement. None is from a Swiss bank. Parts of long files: library (pages 34-41),
  custody (14-28), Zurich (28-30), Banca del Piemonte (10, 11, 14, 15), ENPAIA (104, 105, the first two of four pages of its list).
- **ENPAIA prints thousands of euro.** The labels hold the full amount: a reader that gives 24,965 for 24,965,000 is wrong.
- A report of Oral Roberts University was taken out before the reading: it is already in h21.
- Cash, accrued interest and securities sold in the year are not holdings. Miami prints tickers only: they are the names.
- Labels are drafted by Claude and not checked by a person. Every document agrees with its printed total, except Zurich, which
  prints none: there the ISIN check digits are right.
- Only names of securities and figures are kept: no people, no account numbers. Fees are not labelled.
- One run per frozen version with `--part h38 --whole` and `--part h38_none --whole`, totals only.

**Result of h38** (SC-17.77, 2 Jan 2027, main bf213e03 = SC-5.104, once, whole documents, table model on):

Counted without a person: **234 of 386 right (60.6% [24.1, 92.2]), 136 wrong of 370, 58 of the 136 flagged.**
Proposed for a person to check: 50 right, 9 wrong.

| Document | Holdings | Counted: right, wrong | Proposed: right, wrong |
|---|---|---|---|
| RedTree report, Washington-Centerville library | 44 | 43, 0 | 0, 0 |
| Zions custody statement, South Pasadena | 82 | 82, 0 | 0, 1 |
| Zurich group staff pension fund (Italian) | 50 | 0, 0 | 50, 0 |
| Banca del Piemonte open pension fund (Italian) | 62 | 60, 1 | 0, 8 |
| ENPAIA accounts, in thousands of euro (Italian) | 72 | 0, 72 (52 flagged) | 0, 0 |
| Student fund, University of Miami | 23 | 3, 57 | 0, 0 |
| Charlton Bequest, a scan | 53 | 46, 6 (all flagged) | 0, 0 |
| Four documents without holdings (`h38_none`) | 0 | 0, 0 | 0, 18 |

- **No gain from SC-5.102 to SC-5.104 on new documents.** SC-5.101 (7bcc8cd7), read afterwards on the same files, gives exactly the
  same facts. Fixes made on one set help that set: the same as on h33 to h35.
- **The bank's custody statement is read whole**: 82 of 82, with quantity and price. So is the manager's report but one line.
- **ENPAIA: the unit is not read.** The page says thousands of euro; the app gives 1,180 for 1,180,000. Counted in thousands, 61 of
  the 72 would be right. The other 11, the government bonds, also take the book value and not the market value.
- **Miami: 57 trades counted as holdings**, none flagged, named "Security Sale" or "Security Purchase". 20 of 23 holdings missed:
  the list prints tickers under sector names.
- **Charlton, read from images**: 46 right, 6 wrong, all flagged: on the last page 4 take the cost and 2 are cash. Three units of
  a common fund in the notes are missed.
- **Zurich**: all 50 rows right, but only proposed. Dates are not read there, in ENPAIA and in Miami.
- On the 234 counted right: quantity 174 of 174, price 82 of 82, code 106 of 106, currency 216; none of them wrong. Date 48 of 81 pages.
- No file stopped the reader. Time: 386 s for the seven files (4 cores), 154 s for the four others.
- Quote h25 to h38 together, counted without a person: 3,542 of 6,794 (52.1% [41.9, 62.5]) on 95 documents, 819 of 4,361 read
  wrong. Each set was read by the version of its day. h38 is now open for tuning.

**Fresh set h39** (SC-17.78, 2 Jan 2027; now used, result below): the first set for main 385dc9fa (SC-5.105, tuned on h38; SC-5.106, models trained
with h37 and h38). Main bf213e03, the version h38 was read with, reads it too, so the two can be compared on new documents.

| Part | Pages | Holdings with a value | What it is |
|---|---|---|---|
| `h39` | 86 of 8 documents | 759 | University of Houston System endowment, every investment by manager (301); Chandler monthly statement of the City of Fountain Valley, with transactions and income (99); pooled investments of the City of Fresno (138); Mesa Water District, portfolio and two trusts (67); accounts of a Scottish charity, a scan with a turned ledger (30); **in Italian**, one compartment each: the 50 largest securities of ANIMA's open pension fund (50), the 50 largest of SecondaPensione (50), CNP Vita (24) |
| `h39_none` | 39 of 4 documents | 0 | Inarcassa's classes of assets in thousands of euro; accounts of two British charities without a list; a J.P. Morgan report with classes and returns only. **Every holding read here is wrong** |

- **Not selected for what SC-5.105 and SC-5.106 changed**: every usable file found, leaving out known issuers and layouts. No list
  of securities printed in thousands was found: only Inarcassa prints thousands. So a wrong factor of 1,000 is looked for in all files.
- **Give two figures, never one sum**: counted without a person, and proposed for a person to check. Say apart what was read from an image.
- **Report each document apart.** Houston alone is 40% of the holdings. None is from a Swiss bank. Parts of long files: Mesa (pages
  63-70), ANIMA (61-64), SecondaPensione (34-36), CNP (18-19).
- Cash, checking accounts, pending trades, receivables, payables and accrued interest are not holdings. Money-market funds,
  state pools and time deposits are.
- Labels are drafted by Claude and not checked by a person. Every document agrees with its printed total, except ANIMA, which
  prints none for the 50 securities and no codes.
- Only names of securities and figures are kept: no people, no account numbers. Fees are not labelled.
- One run per frozen version with `--part h39 --whole` and `--part h39_none --whole`, totals only.

**Result of h39** (SC-17.78, 2 Jan 2027, main 385dc9fa = SC-5.106, once, whole documents, table model on):

Counted without a person: **608 of 759 right (80.1% [62.9, 94.3]), 95 wrong of 703, none of the 95 flagged.**
Proposed for a person to check: 4 right, 9 wrong.

| Document | Holdings | Counted: right, wrong | Proposed: right, wrong |
|---|---|---|---|
| University of Houston System endowment | 301 | 247, 16 | 4, 0 |
| Chandler monthly statement, Fountain Valley | 99 | 99, 2 | 0, 0 |
| City of Fresno pooled investments | 138 | 71, 74 | 0, 1 |
| Mesa Water District, portfolio and two trusts | 67 | 67, 3 | 0, 7 |
| ANIMA open pension fund (Italian) | 50 | 50, 0 | 0, 0 |
| SecondaPensione (Italian) | 50 | 50, 0 | 0, 1 |
| CNP Vita open pension fund (Italian) | 24 | 24, 0 | 0, 0 |
| Jean Fraser trust, a scan with a turned ledger | 30 | 0, 0 | 0, 0 |
| Four documents without holdings (`h39_none`) | 0 | 0, 0 (one not read) | 0, 0 |

- **SC-5.105 and SC-5.106 find nothing more on new documents, and one of them makes it worse.** Main bf213e03 on the same files:
  the same 608 right, but 59 wrong instead of 95. The whole difference is page 4 of Fresno: 36 wrong rows named "Agency Note",
  with the book value, were only proposed and are now counted, without a flag. SC-5.105 alone (a96cbb91) still proposes them,
  so the change comes from the models trained again in SC-5.106.
- **No amount is wrong by a factor of 1,000.** Inarcassa, the only file printed in thousands, gives no holdings. No list of
  securities in thousands was in the set, so SC-5.105 is not proven on one.
- **80% is high because of the files, not the version**: five of the eight are clean lists with a code or a percentage per row.
- **Fresno**: two value columns under a header of two lines. The app takes the amortised cost on the first page and on some rows of
  the others, and takes the kind of security or the CUSIP as the name. 8 of the 74 wrong rows are group totals.
- **Houston**: 47 of the 54 missed are on page 4, private funds without shares or code: the app stops after the first ones, yet reads all
  of page 5, which looks the same. The 16 wrong are cash, receivables and
  payables. Chandler and Mesa: the 5 wrong are receivables, petty cash, pending trades and a checking account.
- **Jean Fraser**: pages turned by 90 degrees inside the scan are read without turning them, so the text is noise and nothing is found.
- **`mclean` stops the reader**: pdfplumber raises `MalformedPDFException` (maximum recursion depth) in `page.annots`, called by
  `_form_cells`, on both versions. Seen on h35 with another error in the same place. Without the form fields the file could be read.
- On the 608 counted right: quantity 419 of 486, price 170 of 170, code 301 of 500, currency 361; none of them wrong. Date 75 of 86 pages.
- Time: 339 s for the eight files (4 cores), 69 s for the four others.
- Quote h25 to h39 together, counted without a person: 4,150 of 7,553 (54.9% [44.9, 64.3]) on 103 documents, 914 of 5,064 read
  wrong. Each set was read by the version of its day. h39 is now open for tuning.

**Fresh set h40** (SC-17.79, 2 Jan 2027; not read yet): the first set for main d8e59174 (SC-5.107, tuned on h39). Main 385dc9fa, the
version h39 was read with, reads it too, so the two can be compared on new documents.

| Part | Pages | Holdings with a value | What it is |
|---|---|---|---|
| `h40` | 63 of 8 documents | 439 | City of Portland, monthly report of the treasury with market and book value (205); ledgers of holdings in the accounts of three British charities, one with text (32) and two scans, one with every purchase on its own line (82) and one turned (2); a Spanish foundation's report (7); **in Italian**: the 50 largest securities of one compartment of Fondo Telemaco (50), ENPAP's long-term investments at two dates (37), ENPAPI's whole patrimony (24) |
| `h40_none` | 77 of 4 documents | 0 | Accounts of a Scottish trust with classes only, a scan; Trust Waikato with long lists of grants; balances by parish fund of an American diocese; Swiss National Science Foundation, in French and in thousands. **Every holding read here is wrong** |

- **Not selected for what SC-5.107 changed**: every usable file found, leaving out layouts already used. ENPAP was in h34 with another
  year and another table.
- **Give two figures, never one sum**: counted without a person, and proposed for a person to check. Say apart what was read from an image.
- **Report each document apart.** Portland alone is 47% of the holdings. None is from a bank. Parts of long files: Telemaco (pages
  95-97), ENPAP (53-54), ENPAPI (88-89).
- Cash, checking accounts, pending trades, receivables, payables and accrued interest are not holdings. Money-market funds, state
  pools and time deposits are, and so are Portland's savings accounts, which the city lists among its investments. The value is the
  market value; where only a book value is printed (ENPAP, ENPAPI) it is that one. ENPAP: only the values at 31 December 2025.
- Older sets h20 to h32 count some cash and receivables as holdings. They stay as they were read.
- Labels are drafted by Claude and not checked by a person. Every document agrees with its printed total, except the Spanish
  report, which prints none.
- Only names of securities and figures are kept: no people, no account numbers. Fees are not labelled.
- One run per frozen version with `--part h40 --whole` and `--part h40_none --whole`, totals only.

## 8. Did the reader really improve? (SC-17.37, 2026-12-24)

A score that goes up on pages used for tuning proves nothing. So the reader of 16 December (db53d6f, before any of the
labelling rounds) read the 265 pages of h10 to h17, which it had never seen, and is compared with the version of the
day, which read each set once before anyone tuned on it. Both use the same labels and the same scorer.

| Set | Fees | Reader of 16 Dec | Version of the day, first read |
|---|---|---|---|
| h10 | 1,274 | 464 (36.4%) | 1,215 (95.4%) |
| h11 | 576 | 416 (72.2%) | 521 (90.5%) |
| h12 | 873 | 525 (60.1%) | 683 (78.2%) |
| h13 | 714 | 516 (72.3%) | 699 (97.9%) |
| h14 | 492 | 324 (65.9%) | 465 (94.5%) |
| h15 | 162 | 133 (82.1%) | 154 (95.1%) |
| h16 | 164 | 88 (53.7%) | 129 (78.7%) |
| h17 | 118 | 74 (62.7%) | 97 (82.2%) |
| all | 4,373 | **2,540 (58.1%)** | **3,963 (90.6%)** |

On h14 to h17, where both readers have a result per page, the gain is +24.1 points [+16.7, +31.2] over 51 documents:
27 better, none worse. Of the figures the app accepts on those pages, 63.7% are a right fee (761 of 1,194), against
52.4% (593 of 1,132).

- The gain is real for **finding fees**. h10 is in ten languages, several of which the old reader had no words for.
- It is not proof of a safe automatic reading: over a third of the accepted figures on h14 to h17 are still not a fee.
- It says nothing about holdings (section 7).

## 9. Reviewing the labels (SC-17.38)

`python -m pce.evaluation.gallery` writes one page with 364 public pages, each with its labels boxed on the picture and
what the app read (reader a404343 for fees, main 0b360d1 for holdings). It opens on a fixed 10% sample (40 pages). A
person marks each page right or wrong; until then every accuracy number here rests on labels no person has checked.
