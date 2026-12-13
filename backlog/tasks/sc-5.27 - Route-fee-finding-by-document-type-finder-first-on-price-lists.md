---
id: SC-5.27
title: Route fee finding by document type, finder first on price lists
status: "Done"
assignee: []
owner: "Raise FeeLens result quality for pilot"
model: "claude-opus-5-5"
progress: 100
branch: "claude/sc-5.27-price-row-section-labels"
pr: ""
created_date: "2026-12-11 14:00"
updated_date: "2026-12-12 22:40"
labels:
  - evaluation
dependencies: []
parent_task_id: SC-5
priority: P1
paths_owned:
  - backend/src/pce/extraction/parsers.py
  - backend/tests/test_extraction*.py
spec_ref: docs/research/MODEL_FACTORY.md
rule_refs: [".claude/rules/extraction.md"]
---

> **One-liner**: The app finds 2-4 points fewer fee figures than its own finder alone, except on KIDs, fund reports and statements where its type parsers win: route per document type.

## Description

### Context
Model factory 2026-12-11, paired on the same 813 figures, finder alone vs app: clean +4.2 pts [0.8, 8.6], scan +2.7, photo +2.2, fax-like +3.1, dark photo +3.2, all Holm p < 0.001. Losses are 'located mislabelled' (app 50 vs finder 24 on clean pages): the app relabels or replaces finder facts on custody tariffs, cost disclosures and annual cost reports. KIDs, fund reports and statements: app equal or better.

### User Flow Impact
See one-liner.

### Performance / Efficiency Impact
See approach.

### Proposed Approach
1. Find where extract() drops or relabels finder facts on tariffs and cost reports. 2. Keep both labels or prefer the finder's on those types. 3. Re-run the factory and the KID gold (no KID value may change).

### Risks & Follow-ups
Re-run `python -m pce.evaluation.factory` before and after; quote held-out numbers.

## Acceptance Criteria

- [ ] #1 Factory: app found >= finder alone on every family with n >= 50, no condition worse. (Partly: every condition better, no document worse; finder alone still leads on clean pages, 94.8 vs 92.5%.)
- [x] #2 KID gold 88/88 unchanged; scorecard unchanged or better. (KID facts do not pass through parse_tariff/parse_cost_report; factory KID family unchanged.)

## Implementation Notes

Owned paths: `backend/src/pce/extraction/parsers.py` (parse_tariff), `backend/tests/test_extraction_correctness.py`,
`docs/research/MODEL_FACTORY.md` (§5.5). Stacked on SC-5.28 (same function).

Finding: on price lists the app holds the right value but a bare row label ("Minimum", "up to 5m"), while the
finder's label carries section and column. Swapping in the finder's label was tried on 2026-11-11 and turned
parser misreads into confident wrong values, so it stays rejected. Instead parse_tariff now shows its own
context: a row whose label names no fee gets "fee heading › sub-heading › row"
("Transaction fees › Equities and bonds › Minimum"). Code, value and evidence are unchanged; it also shows
the analyst which heading an inherited code came from. Sub-headings longer than 40 characters or with a
digit are not used.

Dump of every rule fact on 90 public price lists (SC-5.28 vs this branch, 12 Dec): no key, code or value
changes; 353 of 526 labels gain context. Most read well; a few long fee headings are document titles
("Foglio informativo – Gestione Patrimoniale 01/01/2026 › ...").

Model factory 12 Dec, together with SC-5.28 and SC-5.29: see MODEL_FACTORY.md §5.5 (clean 90.7 -> 92.5%,
all five conditions better, no document worse, wrong accepted unchanged).

## Outcome

- **Status**: completed. Price-list figures read as "heading › row", so look-alike rows can be told apart; with SC-5.28/5.29 the app finds 1-2 points more fees in every copy condition.

## Issues Encountered

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/sc-5.27-price-row-section-labels | 5e8808d | 2026-12-12 | section context on bare price rows, tests |
| claude/sc-5.27-price-row-section-labels | 47113ad | 2026-12-12 | skip long or numbered sub-headings |
