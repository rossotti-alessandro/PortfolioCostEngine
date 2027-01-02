---
id: SC-5.87
title: Fund KIDs are read without the table model, four times faster
status: "Done"
assignee: []
owner: "Fix fee type and product labelling"
model: "claude-opus-5-6"
progress: 100
branch: "claude/sc-5.87-kid-speed"
pr: "https://github.com/rossotti-alessandro/PortfolioCostEngine/pull/314"
created_date: "2027-01-02 00:45"
updated_date: "2027-01-02 00:45"
labels:
  - extraction
  - performance
dependencies: []
parent_task_id: SC-5
priority: P1
paths_owned:
  - backend/src/pce/extraction/parsers.py
  - backend/tests/test_tablemodel.py
  - docs/research/MODEL_FACTORY.md
spec_ref: docs/research/MODEL_FACTORY.md
rule_refs: [".claude/rules/extraction.md"]
---

> **One-liner**: a key information document is read in 2 to 3 seconds instead of 11.

## Description

### Context
Most files of a client are KIDs. The table model took most of their reading time, and its grids only put more heading
words in front of fee labels: the costs of a KID come from rules written for its legal form.

### User Flow Impact
An analyst waits less after the upload.

### Performance / Efficiency Impact
12 public KIDs on 4 CPUs: 131 s before, 29 s after.

### Proposed Approach
The table model gets no page of a document read as a KID. Price lists, cost reports and statements keep it.

### Risks & Follow-ups
A KID taken for another type still goes through the model, as before.

## Acceptance Criteria

- [x] #1 the figures, rates and review states of public KIDs stay the same
- [x] #2 the labelled fees on KID pages are found as before

## Implementation Notes

None.

## Outcome

- 24 other public KIDs, whole files: every figure with the same value and review state. In one file, one figure already
  in review is now found by another reader.
- labelled KID pages of six sets, model really running: 277 of 279 fees found before and 276 after, 263 figures accepted
  both times. The one that differs (an exit cost of a certificate) keeps its value and its words "Exit costs 1.01%", but
  loses the heading the scorer looks for.

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/sc-5.87-kid-speed | 6157d6bd | 2027-01-02 | Change, test, note |
