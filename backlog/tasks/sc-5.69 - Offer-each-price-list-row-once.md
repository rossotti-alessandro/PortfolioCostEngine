---
id: SC-5.69
title: Offer each price list row once, under its own name
status: "Done"
assignee: []
owner: "Fix fee type and product labelling"
model: "claude-opus-5-6"
progress: 100
branch: "claude/sc-5.69-row-already-read"
pr: "https://github.com/rossotti-alessandro/PortfolioCostEngine/pull/249"
created_date: "2026-12-24 21:30"
updated_date: "2026-12-24 21:56"
labels:
  - extraction
dependencies: []
parent_task_id: SC-5
priority: P1
paths_owned:
  - backend/src/pce/extraction/linker.py
  - backend/tests/test_linker.py
spec_ref: docs/research/LABELLING.md
rule_refs: [".claude/rules/extraction.md"]
---

> **One-liner**: a price list row that was already read is no longer listed a second time under another row's name.

## Description

### Context
On the SYNTHETIC demo price schedule the analyst was asked to accept "CHF 80.00" (minimum per trade) and "CHF 100.00"
(transfer of securities) as "Brokerage on stock exchange trades". Both rows had been read rightly before. The parser
stores the whole printed row as evidence, so the linker step did not see that the figure was the same one.

### User Flow Impact
Six fewer figures to check on the demo price schedule, none under a wrong name.

### Performance / Efficiency Impact
None.

### Proposed Approach
A figure whose box lies in the row of a rule of the same size is the same figure. When the linker named another row it
is dropped. Section words it found in front of the row's own words are added to a label without a section. Rows that
print the same figure twice, and labels that differ otherwise, stay for a person as before.

### Risks & Follow-ups
None.

## Acceptance Criteria

- [x] #1 the demo price schedule lists each row once, with its own name
- [x] #2 no practice page loses a fee

## Implementation Notes

None.

## Outcome

- **Status**: completed

Demo price schedule: 12 -> 6 fee figures. 502 practice and regression pages: 14,410 of 14,697 fees found before and
after, accepted figures unchanged, 51 repeated figures fewer. h11 to h16 and s1: no fee lost.

## Issues Encountered

None.

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/sc-5.69-row-already-read | 014db5d | 2026-12-24 | each price list row once |
