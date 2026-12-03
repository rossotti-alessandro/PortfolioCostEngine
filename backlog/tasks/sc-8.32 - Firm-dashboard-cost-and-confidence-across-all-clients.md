---
id: SC-8.32
title: "Firm dashboard: cost and confidence across all clients"
status: "In Progress"
assignee: []
owner: "Define client cost score and key features"
model: "claude-opus-5-5"
progress: 5
branch: "claude/project-thread-x9vvsh"
pr: ""
created_date: "2026-12-02 21:05"
updated_date: "2026-12-03 09:27"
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

- [ ] #1 Unknown costs never enter the median as zero; "at least" reviews are flagged in the range
- [ ] #2 One tenant's statistics never include another tenant's prospects (test)
- [ ] #3 Claimed savings sum only reviews where the engine claims a saving

## Implementation Notes

## Outcome

## Issues Encountered
