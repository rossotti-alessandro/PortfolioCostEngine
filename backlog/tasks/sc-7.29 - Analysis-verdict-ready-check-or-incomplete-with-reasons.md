---
id: SC-7.29
title: Analysis verdict, ready, check or incomplete, with its reasons
status: Done
assignee: []
owner: "Close gaps for production-ready FeeLens"
model: "claude-opus-5-5"
progress: 100
branch: "claude/project-thread-kxlevl"
pr: "https://github.com/rossotti-alessandro/PortfolioCostEngine/pull/125"
created_date: "2026-12-09 20:00"
updated_date: "2026-12-09 20:05"
labels:
  - finance
  - ui
dependencies:
  - SC-7.25
parent_task_id: SC-7
priority: P0
paths_owned:
  - "backend/src/pce/scorecard.py"
  - "backend/src/pce/api.py"
  - "backend/tests/test_scorecard.py"
  - "frontend/src/components/Scorecard.tsx"
  - "frontend/src/components/Scorecard.test.tsx"
  - "frontend/src/pages/Costs.tsx"
  - "frontend/src/pages/Prospects.tsx"
  - "frontend/src/lib/types.ts"
  - "frontend/src/lib/it.ts"
spec_ref: docs/research/COST_PROTOCOL.md
rule_refs:
  - ".claude/rules/finance.md"
  - ".claude/rules/frontend.md"
---

> **One-liner**: Every analysis opens with one plain verdict (Ready, Check N points, Incomplete) and the reasons, so the analyst knows at a glance whether the automatic result can be used.

## Description

### Context

Upload already produces an automatic result, and the scorecard (SC-7.25) gives a confidence score 0-100 with four
parts. Neither says plainly whether the result is usable: an analyst has to read the score, the review points and
the request list to decide. Gap A3 of the 2026-12-09 production gap analysis (thread "Close gaps for
production-ready FeeLens").

### User Flow Impact

- Costs page: a one-line verdict above the answer card, with the reasons and a link to what to do.
- Client list: the verdict next to the confidence line.
- Report page: unchanged; its "Ready to send?" checklist already covers approval (a second line there was
  redundant on the screenshot).
- The client PDF is unchanged (client-facing wording is SC-7.26, rule 9).

### Performance / Efficiency Impact

No measurable impact: a pure function over the payload already computed.

### Proposed Approach

1. `scorecard.verdict(analysis)`: `incomplete` when the cost is an "at least" figure, no position is read, or a
   position has no value; else `check` when a high or medium review point is open; else `ready`. Reasons carry a
   code and a count, never an amount the engine did not compute.
2. Add it to the scorecard payload and to the client list summary.
3. Frontend `VerdictLine` in `Scorecard.tsx`, EN and IT.

### Risks & Follow-ups

The thresholds that decide "check" are today's review-point severities. SC-11.17 makes them a firm setting.

## Acceptance Criteria

- [x] #1 An analysis with an unknown cost, no positions or an unvalued position is `incomplete`, with each reason counted
- [x] #2 A complete analysis with a high or medium review point is `check`, with the number of points
- [x] #3 A complete analysis with only low points is `ready`
- [x] #4 Costs page and client list show the verdict in EN and IT; the client PDF does not change
- [x] #5 The verdict never reads internal economics (test: payload without `internal` gives the same verdict)

## Implementation Notes

- `scorecard.verdict()` is a pure function over the payload; `scorecard()` returns it under `verdict`, and the
  client list summary carries `verdict` (the status only).
- "Check" counts high and medium review points except `not_determined`, which is already counted as an unknown
  cost. Low points (large driver, corrected value) do not block "ready".
- Frontend: `VerdictLine` and `VerdictBadge` in `Scorecard.tsx`. The client list badge replaces "Complete" /
  "N documents requested"; the request count moves to the line below, now singular/plural.

## Outcome

- **Status**: completed
- Synthetic P-1042 shows "Incomplete: the cost shown is a lower bound · 5 costs are not determined. 4 documents
  to ask for. 6 important points to review." Phone layout checked (no sideways scroll).
- Tests: `test_scorecard.py` (4 new), `test_api.py` (list and analysis agree), `Scorecard.test.tsx` (EN/IT).
- Gate: GATE PASSED (582 passed, 6 skipped backend; 34 frontend).

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/project-thread-kxlevl | fb8c9d2 | 2026-12-09 | analysis verdict ready, check or incomplete |

## Issues Encountered
