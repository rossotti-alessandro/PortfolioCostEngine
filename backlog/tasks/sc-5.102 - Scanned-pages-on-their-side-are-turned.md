---
id: SC-5.102
title: Scanned pages that lie on their side are turned before they are read
status: "Done"
assignee: []
owner: "Fix fee type and product labelling"
model: "claude-opus-5-6"
progress: 100
branch: "claude/sc-5.102-scans-turned"
pr: "https://github.com/rossotti-alessandro/PortfolioCostEngine/pull/352"
created_date: "2027-01-02 16:40"
updated_date: "2027-01-02 15:41"
labels:
  - extraction
dependencies: [SC-5.95]
parent_task_id: SC-5
priority: P2
paths_owned:
  - backend/src/pce/extraction/turned.py
  - backend/tests/test_scans_on_their_side.py
spec_ref: docs/research/DOCUMENT_TAXONOMY.md
rule_refs: [".claude/rules/extraction.md"]
---

> **One-liner**: a page scanned sideways was read as noise; it is now turned upright first.

## Description

### Context
SC-5.95 turns pages whose text layer stands sideways. A scanned page has no text layer, so nine table pages of a public trust file
were read sideways and gave unusable figures.

### User Flow Impact
- A wide table scanned sideways is read like an upright one; the evidence still points at the page as it was uploaded.

### Performance / Efficiency Impact
About one second more for each scanned page, and two small readings for each page that lies on its side. Pages with text: nothing.

### Proposed Approach
- `turned._scan_turn`: lines of text taller than wide mean the page lies on its side; the way the reader is surer of is up

### Risks & Follow-ups
- a scan upside down is not turned
- the trust file prints blocks with an opening and a closing holding; they are now legible but not yet read as holdings

## Acceptance Criteria

- [x] #1 a scanned table turned left or right gives the same holdings, with the evidence on the uploaded page
- [x] #2 an upright scan is left alone

## Outcome

107 scanned pages in 14 labelled public documents: the nine pages that lie on their side were turned the right way, no other page was.
Synthetic scans turned left and right are read completely. No document gains a holding yet, so no accuracy claim.

## Branch & Commits

| Branch | Hash | Date | Description |
|---|---|---|---|
| claude/sc-5.102-scans-turned | 74c9981d | 2027-01-02 | turn scans, tests |
