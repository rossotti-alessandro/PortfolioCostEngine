---
id: SC-8.34
title: Add a missing figure by hand and read a document again
status: Done
assignee: []
owner: "Close gaps for production-ready FeeLens"
model: "claude-opus-5-5"
progress: 100
branch: "claude/project-thread-kxlevl"
pr: ""
created_date: "2026-12-09 20:40"
updated_date: "2026-12-09 20:31"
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

- [x] #1 A prospect with no document gets a full analysis from one hand-typed position (verdict no longer "no positions")
- [x] #2 A hand-typed cost is counted as estimated, shows who typed it and the source note, and loses to a document's figure for the same bank and cost type
- [x] #3 A hand entry needs a source note, a positive amount and a known cost type; viewer cannot add
- [x] #4 Read again replaces unreviewed values and keeps accepted, corrected and hand-typed ones; it is in the activity log
- [x] #5 Erasing a prospect with hand entries works; hand documents have no file to download

## Implementation Notes

- `POST /api/prospects/{pid}/manual` (`ManualIn`): one hand document per bank and kind (sha256 of
  "manual:<kind>:<bank>", no file, profile built from `DocumentProfile` plus `manual: true`), a fact with status
  `manual`, `value_extracted` = the typed value (undo returns there), the source note as evidence snippet and in
  `extra.manual`, a `Review` row with action `add` (four-eyes preparer), activity entry `fact.added_by_hand`.
- `analysis.py`: a fee line of a hand document is `estimated` with formula "entered by hand"; a hand statement
  raises no "no printed total" warning. The existing latest-report rule already lets a dated report win over an
  undated hand entry for the same bank and code (tested both document orders).
- `POST /api/documents/{did}/reread`: re-extracts, deletes only `extracted` facts, drops new readings at the
  key of a kept fact, logs `document.reread` with reader versions and counts. `fact_row()` now builds every
  freshly read fact (ingest, reclassify, read again).
- `erasure.py`: hand documents have an empty storage path; it is skipped (unlinking "" would hit the cwd).
- Frontend: `ManualEntry.tsx` dialog (position or annual cost, source required), "Add by hand" on Documents,
  "Enter the value by hand" on the empty Costs page, "Read again" per uploaded document, EN and IT.

## Outcome

- **Status**: completed
- A new synthetic prospect with only a hand-typed portfolio value (CHF 2.5m) gets a full analysis: AUM, ledger,
  verdict "Incomplete" with the missing cost report as the reason, request letter for the bank.
- Tests: `test_manual_entry.py` (7: full result from one hand value, estimated with source and author, undo,
  validation and viewer 403, document wins over hand entry, read again keeps reviewed values, erasure),
  `ReadSummary.test.tsx` (hand entry offered).
- Gate: GATE PASSED (596 passed, 6 skipped backend; 35 frontend).

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/project-thread-kxlevl | 95ca67d | 2026-12-09 | add a missing figure by hand, read a document again |

## Issues Encountered
