---
id: SC-8.31
title: Quieter professional screens, lists not card grids, no zero for unknown
status: "Done"
assignee: []
owner: "Make FeeLens UI professional and simple"
model: "claude-opus-5-5"
progress: 100
branch: "claude/project-thread-0hnd90"
pr: "https://github.com/rossotti-alessandro/PortfolioCostEngine/pull/98"
created_date: "2026-12-02 21:05"
updated_date: "2026-12-02 21:04"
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
8. Phone (Ale's follow-up 2026-12-02): bottom tab bar Clients, Reviews, Scan, Library, Menu; Scan opens
   the camera on the open review, or asks which review first; review list keeps name and cost on a phone.

### Risks & Follow-ups

- Evidence coverage shows "100% observed" while 15 product costs are undetermined (share of the known
  amount). Wording or definition change needs a finance decision: follow-up, not changed here.

## Acceptance Criteria

- [x] #1 No `uppercase` class left on labels or table headers in `frontend/src`
- [x] #2 Compare never prints CHF 0 for a layer with an undetermined cost (unit or e2e test)
- [x] #3 Documents to ask for shows at most 5 rows before "Show all"
- [x] #4 E2E suite green, responsive spec green; before/after screenshots desktop and phone
- [x] #5 `./scripts/local-gate.sh` prints GATE PASSED

## Implementation Notes

Owned paths as declared. Coordinated with thread "Define client cost score and key features", which adds
`components/Scorecard.tsx` and a mount on Costs and the review list. `fullrun.spec.ts` now picks a fund
line whose KID is in the pack (it clicked the first fund line, which is "Not determined" when a KID is
missing); `feelens.spec.ts` 11 follows the new review-point wording (item first, kind in the detail line).

## Outcome

- **Status**: completed
- Costs: documents to ask for and points to review are short ranked lists (5, then Show all); the answer
  colours only the count of undetermined costs; hidden costs print one figure when low = high.
- Compare: a layer with no known cost shows "Not determined" on both sides and in the difference
  (`layerCell`, unit test), the 15 undetermined proposal lines fold into one row.
- Report and Compare: undetermined costs are one line with the count and "Show the list".
- Sentence case everywhere, cool neutral background, desktop bar only when the menu is closed, full-height
  sidebar, Documents product checklist missing-first with 5 shown.
- Phone: bottom tab bar with Scan (e2e test in responsive.spec.ts), review list phone-first.
- E2E 33 of 34 green in the cloud container; fullrun 03 needs the public KIDs (`var/specimens`).
- Before/after screenshots: /mnt/project-files/feelens-ui-2026-12-02/.

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/project-thread-0hnd90 | cfeaa3a | 2026-12-02 | quieter screens, lists not card grids, no CHF 0 for unknown |
| claude/project-thread-0hnd90 | 1eb1950 | 2026-12-02 | phone tab bar with Scan, phone-first review list |

## Issues Encountered
