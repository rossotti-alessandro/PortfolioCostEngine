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
| Fund ongoing charge from a KID, poor (fax-like) scan | KID gold, same 89 KIDs as a degraded copy | exact rate | ≥ 90.0% | 49.4% | ≥ 40.3% | 89 | FAIL | 20261203T035909Z |
| Fund ongoing charge from a KID, poor (fax-like) scan | KID gold, same 89 KIDs as a degraded copy | confident wrong rate | ≤ 1.0% | 1.1% | ≤ 5.2% | 89 | FAIL | 20261203T035909Z |
| Fund transaction costs from a KID, poor (fax-like) scan | KID gold, same 89 KIDs as a degraded copy | exact rate | ≥ 90.0% | 40.4% | ≥ 31.7% | 89 | FAIL | 20261203T035909Z |
| Fund transaction costs from a KID, poor (fax-like) scan | KID gold, same 89 KIDs as a degraded copy | confident wrong rate | ≤ 1.0% | 0.0% | ≤ 3.3% | 89 | pass, not proven | 20261203T035909Z |
| Fund ongoing charge from a KID, phone photo | KID gold, same 89 KIDs as a degraded copy | exact rate | ≥ 95.0% | 89.9% | ≥ 83.0% | 89 | FAIL | 20261203T015717Z |
| Fund ongoing charge from a KID, phone photo | KID gold, same 89 KIDs as a degraded copy | confident wrong rate | ≤ 1.0% | 0.0% | ≤ 3.3% | 89 | pass, not proven | 20261203T015717Z |
| Fund transaction costs from a KID, phone photo | KID gold, same 89 KIDs as a degraded copy | exact rate | ≥ 95.0% | 91.0% | ≥ 84.4% | 89 | FAIL | 20261203T015717Z |
| Fund transaction costs from a KID, phone photo | KID gold, same 89 KIDs as a degraded copy | confident wrong rate | ≤ 1.0% | 1.1% | ≤ 5.2% | 89 | FAIL | 20261203T015717Z |
| Fund ongoing charge from a KID, dark, tilted phone photo | KID gold, same 89 KIDs as a degraded copy | exact rate | ≥ 90.0% | 52.8% | ≥ 43.6% | 89 | FAIL | 20261203T050313Z |
| Fund ongoing charge from a KID, dark, tilted phone photo | KID gold, same 89 KIDs as a degraded copy | confident wrong rate | ≤ 1.0% | 2.2% | ≤ 6.9% | 89 | FAIL | 20261203T050313Z |
| Fund transaction costs from a KID, dark, tilted phone photo | KID gold, same 89 KIDs as a degraded copy | exact rate | ≥ 90.0% | 53.9% | ≥ 44.7% | 89 | FAIL | 20261203T050313Z |
| Fund transaction costs from a KID, dark, tilted phone photo | KID gold, same 89 KIDs as a degraded copy | confident wrong rate | ≤ 1.0% | 1.1% | ≤ 5.2% | 89 | FAIL | 20261203T050313Z |
| Every fee figure on official public pages offered to the analyst | ocrbench gold: hand-checked fee figures on 47 public documents (tariffs, KIDs, statements) | candidate recall | ≥ 95.0% | 75.1% | ≥ 72.4% | 736 | FAIL | 20261202T220545Z |
| Fee figures counted automatically in the cost ledger | ocrbench gold | recall | ≥ 50.0% | 4.6% | ≥ 3.4% | 744 | tracked | 20261202T220545Z |
| Fee figures counted automatically in the cost ledger | ocrbench gold | wrong_value | ≤ 1.0% | 30.6% | ≤ 43.2% | 49 | FAIL | 20261202T220545Z |
| Regression floor: synthetic prospect P-1042, every value | SYNTHETIC P-1042 documents | recall | ≥ 98.0% | 100.0% | ≥ 95.3% | 62 | pass, not proven | 20261202T220545Z |
| Regression floor: synthetic prospect P-1042, every value | SYNTHETIC P-1042 documents | wrong_value | ≤ 1.0% | 0.0% | ≤ 4.7% | 62 | pass, not proven | 20261202T220545Z |
| Regression floor: synthetic prospect P-2077, every value | SYNTHETIC P-2077 documents | recall | ≥ 98.0% | 100.0% | ≥ 89.1% | 26 | pass, not proven | 20261202T220545Z |
| Document type recognised | 399 public specimen documents, type from the manifest | accuracy | ≥ 95.0% | 81.1% | ≥ 77.5% | 391 | FAIL | 2026-11-13 |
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
   A confident wrong number is the error the product principle forbids. Stories to come: tier tables
   (Vontobel), insurance KIDs read as 0, autocall entry cost.
2. **Document type on public documents: 81%.** Swiss tariffs are recognised 17 of 42 times, and an
   unrecognised document yields no fees at all. This is the largest recall loss on real documents.
3. **Candidate recall on official pages: 75%** against a 95% target (the lab's looser "found" is 87-90%).
4. **Poor (fax-like) scans and dark photos:** fees 46% and holdings 78-80%. No wrong figure was accepted
   without a flag (0 of 336 in every condition), so these fail loudly, not silently.
5. **KIDs read from poor scans and photos.** The same 89 gold KIDs as copies: office scan 100% and 98%
   (ongoing, transaction), phone photo 90% and 91%, fax-like scan 49% and 40%, dark tilted photo 53% and
   54%. Unlike the statements, a few wrong rates came through before SC-17.7: 3 on fax-like scans,
   1 on phone photos, 4 on dark photos ("1.83%" read as "83%", "0.11%" read as "0.1%"). SC-17.7 leaves a
   rate unknown when it is above any KID's range or contradicts the row's own amount on the 10,000
   example: fax-like scans 3 -> 1 wrong, dark photos 4 -> 3, with no correct rate lost. The rest are
   plausible misreads with no amount on the same row (0.03 for 0.18, 1.4 for 1.46); catching them needs
   a second reading or a person. Office scan and phone photo were not re-run after SC-17.7.
6. **Pen-marked copies:** fees 90% against 95%.

What passes but is **not proven** (the gold set is too small for the claim): KID rates on digital files
and office scans (89 per field),
the synthetic regression floor, real statement holdings (34), end-to-end total (1 run).

## 5. What the gold set still lacks

- **Scans and photos of official documents with their own labels.** 14 official files in the corpus have
  image-only pages (tariffs of AEK, Baloise, BCGE, Bordier, EFG, GKB, Rothschild, Swissquote, ZKB; an
  Allianz insurance KID; utrade and Fidelity statements). They need fee labels (SC-17.8).
- **More KIDs without arithmetic closure.** 70 of 159 KIDs are not gold yet (structured products,
  insurance KIDs, totals that do not close). They need hand labels; insurance KIDs are where wrong values
  live today.
- **Size.** To prove "under 1% wrong" a task needs about 300 gold items with no error. The KID gold has
  89 per field; the counted-fee rows have 49.
- **Swiss and Italian client statements.** Public ones barely exist; the pilot is the real test.
