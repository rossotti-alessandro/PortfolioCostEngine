---
id: SC-5.71
title: Optional local fee checker, tried and left out
status: "Done"
assignee: []
owner: "Build configurable agentic pipeline and benchmarks"
model: "claude-opus-5-6"
progress: 100
branch: "claude/project-thread-fdbkla"
pr: ""
created_date: "2026-12-24 22:20"
updated_date: "2026-12-24 22:19"
labels:
  - extraction
dependencies: [SC-17.31]
parent_task_id: SC-5
priority: P1
paths_owned:
  - docs/research/MODEL_FACTORY.md
  - data/bench/agents.toml
  - data/gold/fresh/*/runs.jsonl
spec_ref: docs/research/MODEL_FACTORY.md
rule_refs: [".claude/rules/extraction.md", ".claude/rules/privacy.md"]
---

> **One-liner**: Asked a small local model "is this a fee?" about figures that would pass unchecked; on today's
> reader it costs more checking than it saves, so it stays out of the app.

## Description

### Context
On 72 public pages the check lifts right figures among those left unchecked from 61.1% to 88.3% (SC-17.31). It
exists only in the benchmark.

### User Flow Impact
None: the step was left out.

### Performance / Efficiency Impact
About 27 s a page on 4 CPU cores, capped at 300 s a document.

### Proposed Approach
Move the tested question from the benchmark into `extraction/fee_check.py`, call it after `trust.apply`.

### Risks & Follow-ups
A person still checks every figure on client statements. The gain is confirmed on set h18 when it is ready.

## Acceptance Criteria

- [x] #1 the step is built and tried on whole public documents with a real local model
- [x] #2 it is measured once on a page set nobody has read (h18), against the app's own rule on current main
- [x] #3 it ships only if it saves the analyst work; the published numbers say what was compared with what

## Implementation Notes

## Outcome

- **Status**: complete, not adopted
- On current main the reader's own rules plus `p_right` give 555 / 630 right on h15 to h18; the checker lifts it by
  2.4 points [+0.5, +6.2] but stops 87 good figures to catch 26 wrong ones. Not worth a model server.
- The app code is in commit 28ce1c21 on this branch. Details: MODEL_FACTORY.md §10.6.

## Issues Encountered

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/project-thread-fdbkla | 28ce1c21 | 2026-12-24 | the app step, tried and then removed |
