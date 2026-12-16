---
id: SC-8.36
title: Fix UI defects found by the first QA judge run
status: "In Progress"
assignee: []
owner: "Verify FeeLens works with LLM-judge QA"
model: "claude-opus-5-5"
progress: 100
branch: "claude/sc-8.36-qa-ui-defects"
pr: "https://github.com/rossotti-alessandro/PortfolioCostEngine/pull/143"
created_date: "2026-12-16 17:45"
updated_date: "2026-12-16 18:17"
labels:
  - ui
dependencies: []
parent_task_id: SC-8
priority: P1
paths_owned:
  - frontend/src/pages/Costs.tsx
  - frontend/src/pages/Compare.tsx
  - frontend/src/components/Trace.tsx
  - frontend/src/pages/review/shared.ts
  - frontend/src/pages/review/ValueRail.tsx
  - frontend/src/lib/it.ts
  - frontend/tests/e2e/responsive.spec.ts
spec_ref: .claude/rules/frontend.md
rule_refs: [".claude/rules/frontend.md"]
---

> **One-liner**: Fix the four screen defects the SC-9.13 QA run proved on the two-bank SYNTHETIC pack: a React duplicate-key error, Italian phone pages that scroll sideways, trace amounts cut off on a phone, and a raw `fee_mention` heading in the review list.

## Description

### Context
QA run 2026-12-16 on main 71344d9 (`artifacts/qa/run`, SC-9.13), four configurations (EN/IT x desktop/phone):
- Costs, trace and compare log "Encountered two children with the same key, `STAMP_DUTY_CH`": comparison exclusions are keyed by fee code, and a prospect with two Swiss banks has stamp duty at both (`Costs.tsx` exclusions list, `Compare.tsx` exclusions list).
- it-phone costs and trace scroll sideways by 44 px: the document-request action row (`Segna come richiesto` + `Rinuncia`) cannot wrap (`shrink-0`), and the trace sum table keeps a 96 px bar column, so amounts are cut ("CHF 10'117.1").
- The review value list shows the raw kind `fee_mention` as a heading (no `KIND_LABEL`), in EN and IT.

### User Flow Impact
Italian phone users see whole pages and whole amounts; the review list says "Fee lines found in the text" / "Commissioni trovate nel testo"; no console error.

### Performance / Efficiency Impact
No measurable impact.

### Proposed Approach
1. Key exclusions by fee code + label.
2. Request action row: `flex-wrap`, `shrink-0` only from `sm`. Trace sum table: bar column `hidden sm:table-cell`, amount `whitespace-nowrap`.
3. `KIND_LABEL.fee_mention` + IT string; unknown kinds fall back to "Other values", never the raw key.
4. Regression: `responsive.spec.ts` checks the Italian phone costs page and the trace panel for sideways scroll.

### Risks & Follow-ups
Other judge findings are filed separately or put to Ale (SC-9.13 QA_JUDGE.md).

## Acceptance Criteria

- [x] #1 QA re-run: no duplicate-key console error, no sideways scroll at 390 px in IT on costs and trace, no `fee_mention` on screen.
- [x] #2 e2e responsive spec covers the Italian phone costs page and trace panel; existing e2e and vitest green.

## Implementation Notes

## Outcome

- **Status**: completed
- QA re-run 2026-12-16 (main + SC-9.13 + this + SC-8.37, same pack): no duplicate-key error, no sideways scroll at 390 px in any configuration, no `fee_mention` on screen.
- New e2e "phone in Italian" fails on main (page 455 px wide at 390) and passes here; responsive spec 8/8, vitest green.

## Issues Encountered

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/sc-8.36-qa-ui-defects | 0600716 | 2026-12-16 | keys, Italian phone overflow, value-kind label, e2e |
