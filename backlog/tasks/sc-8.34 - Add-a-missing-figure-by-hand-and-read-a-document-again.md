---
id: SC-8.34
title: Add a missing figure by hand and read a document again
status: "In Progress"
assignee: []
owner: "Close gaps for production-ready FeeLens"
model: "claude-opus-5-5"
progress: 5
branch: "local-sc-8.34"
pr: ""
created_date: "2026-12-09 20:40"
updated_date: "2026-12-09 20:20"
labels:
  - ui
  - finance
dependencies:
  - SC-7.29
parent_task_id: SC-8
priority: P0
paths_owned:
  - "backend/src/pce/api.py"
  - "backend/src/pce/analysis.py"
  - "backend/src/pce/erasure.py"
  - "backend/tests/test_manual_entry.py"
  - "frontend/src/components/ManualEntry.tsx"
  - "frontend/src/components/ReadSummary.tsx"
  - "frontend/src/pages/Documents.tsx"
  - "frontend/src/lib/api.ts"
  - "frontend/src/lib/types.ts"
  - "frontend/src/lib/it.ts"
spec_ref: docs/research/COST_PROTOCOL.md
rule_refs:
  - ".claude/rules/finance.md"
  - ".claude/rules/frontend.md"
---

> **One-liner**: The analyst can type a missing position or cost with its source note, and read a document again with the current reader, so every analysis can be completed inside the app.

## Description

### Context

Accept, correct, reject and undo exist, but a figure the reader missed, or a figure the prospect gave without a
document, cannot be added: the `manual` status exists with no way to create it. Without a statement there is no
result at all. A document read by an older reader keeps its old values after an upgrade (the reader version is
stored, nothing re-runs it). Gaps A1 and A6 of the 2026-12-09 production gap analysis.

### User Flow Impact

- "Add by hand" on the Documents page and on the empty Costs page: a position (bank, name, value, currency,
  optional ISIN) or a cost (bank, cost type, annual amount, currency), always with "where does this come from".
- Hand entries appear as one item per bank, "Entered by hand", with each figure marked as typed by a person.
- A hand-typed cost counts as **estimated** (no document behind it), never as charged; the trace shows who typed
  it and the source note. A real document of the same bank and cost type wins over a hand entry.
- "Read again" on each uploaded document: values nobody reviewed are replaced by the current reader's; values a
  person accepted, corrected or added stay.

### Performance / Efficiency Impact

Read again costs one extraction of that file (about 1 s digital, tens of seconds for a scan).

### Proposed Approach

1. `POST /api/prospects/{pid}/manual`: one hand document per bank and kind, a `manual` fact, a review row
   (`add`, so four-eyes treats the person as a preparer), an activity entry.
2. `analysis.py`: a hand-typed cost is `estimated` with formula "entered by hand"; positions unchanged.
3. `POST /api/documents/{did}/reread`: re-extract stored bytes; keep reviewed facts.
4. Hand documents have no file: download answers 404, erasure skips the empty path.
5. Frontend dialog and buttons, EN and IT.

### Risks & Follow-ups

Counting a hand-typed cost as estimated is a finance semantics choice: rule 9, Ale approves the PR.

## Acceptance Criteria

- [ ] #1 A prospect with no document gets a full analysis from one hand-typed position (verdict no longer "no positions")
- [ ] #2 A hand-typed cost is counted as estimated, shows who typed it and the source note, and loses to a document's figure for the same bank and cost type
- [ ] #3 A hand entry needs a source note, a positive amount and a known cost type; viewer cannot add
- [ ] #4 Read again replaces unreviewed values and keeps accepted, corrected and hand-typed ones; it is in the activity log
- [ ] #5 Erasing a prospect with hand entries works; hand documents have no file to download

## Implementation Notes

## Outcome

## Issues Encountered
