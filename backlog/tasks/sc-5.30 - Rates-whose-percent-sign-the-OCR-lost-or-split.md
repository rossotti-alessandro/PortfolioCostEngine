---
id: SC-5.30
title: Rates whose percent sign the OCR lost or split stay rates
status: "Done"
assignee: []
owner: "Raise FeeLens result quality for pilot"
model: "claude-opus-5-5"
progress: 100
branch: "claude/sc-5.30-ocr-dropped-percent"
pr: ""
created_date: "2026-12-13 11:30"
updated_date: "2026-12-13 11:10"
labels:
  - extraction
dependencies: []
parent_task_id: SC-5
priority: P1
paths_owned:
  - backend/src/pce/extraction/finder.py
  - backend/src/pce/extraction/layout.py
  - backend/tests/test_fee_detection_leaks.py
spec_ref: docs/research/MODEL_FACTORY.md
rule_refs: [".claude/rules/extraction.md"]
---

> **One-liner**: On poor copies the OCR prints "3.00 of the amount you pay" or "0.45.%"; the rate was read as an amount of 3 or lost, so the figure did not count.

## Description

### Context
Loss analysis of 13 Dec on the model factory's fax-like copies: of 26 KID figures the app missed, 19 had
the right number on the page but as an amount: the "%" was not read ("3.00  of the amount that you pay",
"0.14  of the value of your investment per year"). On price lists the sign is split off by a stray mark
("Wertschriften mit Domizil Ausland 0.45.%", "Transaktionsvolumen bis CHF 500'000 0.30.%").

### User Flow Impact
The analyst sees "3.00" as an amount instead of a 3.00% entry cost; a split rate is not read by the
price-list parser at all.

### Performance / Efficiency Impact
No measurable impact.

### Proposed Approach
1. `layout.ocr_text`: OCR cell text only, "0.45.%" / "0,30 ,%" become "0.45%" / "0,30%".
2. Finder: a number with decimals, no currency and at most 100, followed by a KID rate phrase ("of the amount",
   "of the value", "des Betrags", "du montant", "dell'importo", ...), is a percentage.
3. Re-run the factory (fresh OCR in the app pipeline).

### Risks & Follow-ups
A real amount printed before "of the amount" without a currency would be read as a rate; KIDs print amounts
with a currency, and the rule needs decimals and a value of at most 100.

## Acceptance Criteria

- [x] #1 SYNTHETIC tests: lost sign in a KID sentence is a rate, an amount with a currency stays an amount; OCR text rejoins a split rate and leaves sentences alone.
- [x] #2 Factory: fax-like and dark copies better, clean pages unchanged. (fax-like 83.4 -> 84.0%, dark unchanged, clean unchanged; MODEL_FACTORY.md §5.6)

## Implementation Notes

Digital text never passes through `ocr_text` (only the Tesseract and RapidOCR line builders call it).

## Outcome

- **Status**: completed. Fax-like copies 83.4 -> 84.0% found (3 documents better, none worse); other copies unchanged.

## Issues Encountered

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/sc-5.30-ocr-dropped-percent | ed722ce | 2026-12-13 | OCR text rejoins split rates, finder reads lost signs, tests |
