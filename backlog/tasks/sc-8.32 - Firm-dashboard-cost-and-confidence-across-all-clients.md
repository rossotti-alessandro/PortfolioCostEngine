---
id: SC-8.32
title: "Firm dashboard: cost and confidence across all clients"
status: "Done"
assignee: []
owner: "Define client cost score and key features"
model: "claude-opus-5-5"
progress: 100
branch: "claude/project-thread-x9vvsh"
pr: "https://github.com/rossotti-alessandro/PortfolioCostEngine/pull/108"
created_date: "2026-12-02 21:05"
updated_date: "2026-12-03 09:39"
labels:
  - ui
dependencies:
  - SC-7.25
parent_task_id: SC-8
priority: P1
paths_owned:
  - "backend/src/pce/firm_stats.py"
  - "backend/tests/test_firm_stats.py"
  - "frontend/src/pages/FirmStats.tsx"
spec_ref: docs/app/FEATURE_MAP.md
rule_refs:
  - ".claude/rules/frontend.md"
  - ".claude/rules/privacy.md"
---

> **One-liner**: One page for the manager: how many reviews, their cost in bps against each other, average data confidence and the saving pipeline, all from the firm's own analysed clients.

## Description

### Context

The client list shows one row per prospect (cost, confidence since SC-7.25, saving). Nothing sums across them: the
manager cannot see the distribution of client costs, which reviews are stuck on missing documents, or the total
claimed saving in the pipeline.

### User Flow Impact

A "Firm overview" page: count of reviews by stage, median and range of all-in bps (known-cost reviews only, "at
least" ones marked), average confidence by band, sum of claimed savings (only where the engine claims one), reviews
blocked on documents. Each figure links to the client rows behind it.

### Performance / Efficiency Impact

Reuses the per-prospect compute the list already runs; cache by snapshot hash if a firm has more than 50 reviews.

### Proposed Approach

1. `firm_stats(rows)` pure function over list summaries; Decimal only; tenant-scoped query (isolation test).
2. Page with `StatGrid` + one table; no chart without a table twin.
3. A client's percentile within the firm ("costlier than 7 of 10 reviewed clients") on the scorecard once 10+ reviews exist.

### Risks & Follow-ups

Peer figures are the firm's own prospects, not a market benchmark; say so on the page. Market bands: SC-2.6.

## Acceptance Criteria

- [x] #1 Unknown costs never enter the median as zero; "at least" reviews are flagged in the range
- [x] #2 One tenant's statistics never include another tenant's prospects (test)
- [x] #3 Claimed savings sum only reviews where the engine claims a saving

## Implementation Notes

- Owned paths as declared, plus the endpoint in `api.py`, `lib/types.ts`, `lib/api.ts`, `lib/it.ts`, `pages/Prospects.tsx`
  and `tests/e2e/firm-stats.spec.ts`. The overview sits above the client list (a `FirmOverview` component in
  `pages/FirmStats.tsx`) instead of a new route, so the navigation owned by SC-8.31 is untouched.
- `GET /api/firm/stats` = `firm_stats(list_prospects())`: tenant scope comes from the list query. No cost is recomputed.
- Savings with mixed bounds are summed with a "not exact" count, since the sum has no single bound.
- Not done (ponytail): links from each figure to filtered rows, and the client percentile on the scorecard (needs 10+
  reviews, which no firm has yet).

## Outcome

- **Status**: completed
- Synthetic demo (2 reviews): typical cost 141 bps (139 to 143, both "at least"), confidence 56/100, saving pipeline
  CHF 6,520 (1 review, not exact), 2 waiting for documents.

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/project-thread-x9vvsh | fc8c5b7 | 2026-12-03 | Firm statistics endpoint, unit and tenant tests |
| claude/project-thread-x9vvsh | a5255c1 | 2026-12-03 | Firm overview above the client list, EN/IT, e2e |

## Issues Encountered
