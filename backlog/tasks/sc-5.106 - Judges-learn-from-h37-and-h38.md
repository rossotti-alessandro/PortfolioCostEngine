---
id: SC-5.106
title: The models that judge rows and pages learn from h37 and h38
status: "Done"
assignee: []
owner: "Fix fee type and product labelling"
model: "claude-opus-5-6"
progress: 100
branch: "claude/sc-5.106-judges"
pr: "https://github.com/rossotti-alessandro/PortfolioCostEngine/pull/358"
created_date: "2027-01-02 20:00"
updated_date: "2027-01-02 19:09"
labels:
  - extraction
dependencies: [SC-5.105]
parent_task_id: SC-5
priority: P1
paths_owned:
  - backend/src/pce/evaluation/train_rows.py
  - backend/src/pce/extraction/data/rows.pkl
  - backend/src/pce/extraction/proposals.py
spec_ref: docs/research/DOCUMENT_TAXONOMY.md
rule_refs: [".claude/rules/extraction.md", ".claude/rules/finance.md"]
---

> **One-liner**: the row and page models are trained again with the two newest sets; a small gain, mostly fewer wrong rows counted.

## Description

### Context
The models of SC-5.98 and SC-5.101 learned from the sets up to h36. h37 and h38 are used now, so they can teach too.

### User Flow Impact
- More pages without a client's list are recognised, so their rows wait for a person.

### Performance / Efficiency Impact
None: same models, same size.

### Proposed Approach
- `train_rows.SETS` names h37 and h38; `data/rows.pkl` and its pinned hash are new

### Risks & Follow-ups
- the gain is small, and single documents move both ways; the next unseen set (h39) tells

## Acceptance Criteria

- [x] #1 every document is judged by models that never saw its issuer
- [x] #2 fewer wrong rows counted, no fewer right ones

## Outcome

Each document judged by models that never saw its issuer (for h37 and h38, the old models had seen neither).

| | Old models | New models |
|---|---|---|
| pages without holdings taken for a list, of 1,097 | 164 | 138 |
| pages with holdings missed, of 476 | 23 | 24 |
| 127 documents: counted right | 5,818 | 5,831 |
| 127 documents: counted wrong | 61 | 47 |
| 127 documents: waiting right | 1,121 | 1,095 |
| 127 documents: waiting wrong | 316 | 334 |

## Branch & Commits

| Branch | Hash | Date | Description |
|---|---|---|---|
| claude/sc-5.106-judges | dd5e59a1 | 2027-01-02 | models and the list of sets |
