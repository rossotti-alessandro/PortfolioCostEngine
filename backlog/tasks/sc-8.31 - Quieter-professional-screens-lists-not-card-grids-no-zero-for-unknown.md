---
id: SC-8.31
title: Quieter professional screens, lists not card grids, no zero for unknown
status: "In Progress"
assignee: []
owner: "Make FeeLens UI professional and simple"
model: "claude-opus-5-5"
progress: 5
branch: "claude/project-thread-0hnd90"
pr: ""
created_date: "2026-12-02 21:05"
updated_date: "2026-12-02 20:41"
labels:
  - ui
dependencies:
  - SC-8.30
parent_task_id: SC-8
priority: P1
paths_owned:
  - "frontend/src/**"
  - "frontend/tests/e2e/**"
  - "docs/design/DESIGN_SYSTEM.md"
spec_ref: .claude/rules/frontend.md
rule_refs:
  - ".claude/rules/frontend.md"
---

> **One-liner**: Apply the SC-8.30 rules to the screens: the answer stays the only loud thing, records are compact lists with "Show all", nothing unknown is shown as CHF 0, and the generated-UI tells are gone.

## Description

### Context

Review of main on 2026-12-02 (synthetic two-bank family, 2 statements, KIDs missing) against
`.claude/rules/frontend.md` and DESIGN_SYSTEM.md § 9:

- Costs: 15 missing KIDs render as 15 identical amber cards (two columns, ~900 px); every review point
  starts with "Flagged at extraction:"; the answer sentence is a block of red text; hidden costs read
  "CHF 0 – CHF 0".
- Compare: the Funds layer shows CHF 0 / CHF 0 / CHF 0 while its cost is not determined, and the
  proposal list repeats 15 "Not determined" product rows with badge and amount.
- Report: "Not yet verified" is 15 long red lines.
- Everywhere: ALL CAPS table headers and panel labels; warm cream background (a generated-UI default);
  a 56 px desktop bar that holds only the menu button; the sidebar background stops at the first screen.
- Documents: the 15 missing product documents are all amber text.

### User Flow Impact

The analyst sees the answer, then short ranked lists; detail opens on demand. No layer whose cost is
unknown reads as zero.

### Performance / Efficiency Impact

No measurable impact (rendering only).

### Proposed Approach

1. Shell: menu button inside the sidebar on wide windows, desktop bar only when the sidebar is closed;
   sidebar column full height.
2. Tokens: cool neutral background and borders; DESIGN_SYSTEM § 1 updated.
3. Sentence-case headers and labels (drop `uppercase tracking-*`).
4. Costs: Documents to ask for as a table (5 then "Show all"); review points name the item first and the
   kind in the reason line; answer sentence in body colour with only the count coloured; hidden cost
   range printed once when low = high.
5. Compare: a layer with an undetermined cost shows "Not determined", not CHF 0; undetermined product
   lines grouped into one folded row.
6. Report: undetermined items as one line with the count, list folded.
7. Documents: missing product documents in body colour, icon carries the status.

### Risks & Follow-ups

- Evidence coverage shows "100% observed" while 15 product costs are undetermined (share of the known
  amount). Wording or definition change needs a finance decision: follow-up, not changed here.

## Acceptance Criteria

- [ ] #1 No `uppercase` class left on labels or table headers in `frontend/src`
- [ ] #2 Compare never prints CHF 0 for a layer with an undetermined cost (unit or e2e test)
- [ ] #3 Documents to ask for shows at most 5 rows before "Show all"
- [ ] #4 E2E suite green, responsive spec green; before/after screenshots desktop and phone
- [ ] #5 `./scripts/local-gate.sh` prints GATE PASSED

## Implementation Notes

## Outcome

- **Status**: 

## Issues Encountered
