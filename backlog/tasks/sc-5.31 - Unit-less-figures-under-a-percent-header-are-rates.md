---
id: SC-5.31
title: Unit-less figures under a percent header are rates
status: "Done"
assignee: []
owner: "Build complete gold set for benchmarks"
model: "claude-opus-5-5"
progress: 100
branch: "claude/project-thread-sptync"
pr: "https://github.com/rossotti-alessandro/PortfolioCostEngine/pull/154"
created_date: "2026-12-16 21:05"
updated_date: "2026-12-16 22:48"
labels:
  - extraction
dependencies: []
parent_task_id: SC-5
priority: P1
paths_owned:
  - backend/src/pce/extraction/finder.py
  - backend/tests/test_extraction_strategy.py
  - data/gold/fees.txt
  - data/gold/fees.json
spec_ref: docs/research/MODEL_FACTORY.md
rule_refs: [".claude/rules/extraction.md", ".claude/rules/finance.md"]
---

> **One-liner**: A cost table that prints the unit once in its row or column header ("Einstiegskosten ... in %", "Ongoing (%)") gets its figures read as rates, not as amounts, so "0.42" is 0.42% and not CHF 0.42.

## Description

### Context
On the held-out gold pages (SC-17.18) 70 of 623 printed rates were found by the app only as amounts: the
finder sets `rate_pct` only when the "%" sits next to the number. Insurance KIDs (Allianz RIY composition:
"Einmalige Kosten ohne Risikokosten in %" with bare "0,42") and fee reports with "Ongoing (%)" columns
(Morningstar) print the unit once in the header. The figure then shows as an amount, and the scorer cannot
pair it with the printed rate.

### User Flow Impact
The analyst sees "0.42 %" instead of "0.42" with no unit (or a currency); a rate is never added as money.

### Performance / Efficiency Impact
None.

### Proposed Approach
In `finder.find_fees`, a number with no unit and no currency, at most 100, whose own row label or column
header carries a percent marker ("in %", "(%)", "[%]", "% p.a.") and no currency, is a `rate_pct`.
Tuned on the dev half of the gold pages only (Allianz), measured on the held-out half (Morningstar) and on
ocrbench and KID gold for regressions.

### Risks & Follow-ups
A header that names both units ("in CHF / in %") is left alone.

## Acceptance Criteria

- [x] #1 Unit-less figures under a percent row label or column header are `rate_pct`; under a currency header they stay amounts.
- [x] #2 Factory on the gold pages: held-out half not worse, found up on the affected families; ocrbench and KID gold not worse.
- [x] #3 A test covers both header placements and the currency guard.

## Implementation Notes

- `finder._header_unit`: the percent marker must appear once in the value's own row label or column header,
  with no currency in that text. A header cell printing "(%)" twice spans several columns (Morningstar
  "Weight (%) Purchase (%)" merged over a "($)" column): a first version turned those dollar zeros into
  rates (8 figures lost, 8 gained on that page), so such cells are skipped.
- Owned paths widened to `data/gold/fees.*`: nine gold labels gave the minimum of a printed percent range
  ("0,06–0,14%" under "in %", "tra lo 0 e lo 0.84%", "0-5%") as a bare number. They are rates; the
  minima now carry "%". Both runs below are scored against the corrected labels.

## Outcome

- **Status**: Done.
- Factory units, app pipeline (production extract), cached reads, before (main 34be3f3) vs after, same
  scorer and gold:
  - Gold pages, dev half (tuned on): digital found 455 -> 476 of 701, wrong accepted 33 -> 26; scan
    482 -> 494, photo 472 -> 484, fax-like 377 -> 386, dark photo 394 -> 397. Insurance digital 31 -> 52
    of 114, wrong accepted 7 -> 0.
  - Gold pages, held-out half: digital 366 -> 366 of 637, wrong 27 -> 27; scan, photo, fax-like unchanged;
    dark photo 318 -> 322. No figure found before is lost on any unit.
  - ocrbench (54 pages x 5 conditions): unchanged in every condition and half, no figure lost.
  - KID gold: not affected (`kid_gold` reads KIDs with `parse_kid`, not the finder).

## Issues Encountered

- The first test page had no fee word in its column headers, so the finder skipped the values.

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/project-thread-sptync | ab57862 | 2026-12-16 | fix(extraction): read bare figures under a percent header as rates |
| claude/project-thread-sptync | 2f6fac8 | 2026-12-16 | fix(evaluation): gold minima of a percent range are rates |
