---
id: SC-8.35
title: Evidence panel period and Italian document warnings
status: "Done"
assignee: []
owner: "Raise FeeLens result quality for pilot"
model: "claude-opus-5-5"
progress: 100
branch: "claude/sc-8.35-evidence-period-it-warnings"
pr: ""
created_date: "2026-12-12 21:30"
updated_date: "2026-12-12 21:06"
labels:
  - ui
dependencies: []
parent_task_id: SC-8
priority: P2
paths_owned:
  - backend/src/pce/analysis.py
  - backend/tests/test_analysis*.py
  - frontend/src/lib/it.ts
  - frontend/src/lib/i18n.test.ts
  - frontend/src/pages/Documents.tsx
  - frontend/src/pages/Pipeline.tsx
spec_ref: docs/design/DESIGN_SYSTEM.md
rule_refs: [".claude/rules/frontend.md"]
---

> **One-liner**: A fee from a statement without a stated period reads "reported for None – None" in the evidence panel, and every document warning stays English in the Italian UI.

## Description

### Context
Seen in the 11 Dec walkthrough run: `analysis.py` builds the atom formula from `period_start`/`period_end`
even when the document states no period. `Documents.tsx` prints `profile.warnings` raw and `it.ts` has no
Italian for any parser warning (OCR, type unclear, KID without ISIN, price columns, ...).

### User Flow Impact
The evidence panel says "reported, period not stated"; Italian users read the warnings in Italian.

### Performance / Efficiency Impact
No measurable impact.

### Proposed Approach
1. `analysis.py`: formula "reported for {start} – {end}" only when both dates are known.
2. `it.ts`: Italian for every fixed parser warning, patterns for the ones with an ISIN or a row.
3. `Documents.tsx` and `Pipeline.tsx` show warnings through `tm()`.

### Risks & Follow-ups
Atom formulas themselves are still English in the Italian UI (separate story if wanted).

## Acceptance Criteria

- [x] #1 A fee row from a document without period shows no "None" (test_analysis_debits).
- [x] #2 Every parser warning has Italian (i18n test sample per pattern).

## Implementation Notes

## Outcome

- **Status**: completed. Formula reads "reported, period not stated" when the document gives no period; 9 fixed parser warnings and 2 patterns have Italian; Documents and Pipeline pages show them through `tm()`.

## Issues Encountered

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/sc-8.35-evidence-period-it-warnings | 893d95f | 2026-12-12 | period text, Italian warnings, tests |
