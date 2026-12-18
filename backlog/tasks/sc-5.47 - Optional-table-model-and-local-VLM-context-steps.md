---
id: SC-5.47
title: Optional table-model and local VLM context steps for fee labels
status: "Done"
assignee: []
owner: "Fix fee type and product labelling"
model: "claude-opus-5-5"
progress: 100
branch: "claude/sc-5.47-table-model-vlm-context"
pr: "https://github.com/rossotti-alessandro/PortfolioCostEngine/pull/177"
created_date: "2026-12-18 14:10"
updated_date: "2026-12-18 14:45"
labels:
  - extraction
dependencies: []
parent_task_id: SC-5
priority: P1
paths_owned:
  - backend/src/pce/extraction/parsers.py
  - backend/src/pce/extraction/tablemodel.py
  - backend/src/pce/extraction/vlm_context.py
  - backend/src/pce/evaluation/factory/vlm_context.py
  - backend/tests/**
spec_ref: docs/research/LABELLING.md
rule_refs: [".claude/rules/extraction.md", ".claude/rules/privacy.md"]
---

> **One-liner**: two optional local models read the table around each number (cell grid and headings) so the fee label carries the right column and row header; measured on a third fresh set of 35 public pages.

## Description

### Context
After round 4 (SC-5.46) the app read about 94% of the numbers on fresh pages but gave a quarter of them the
wrong context: two-level headers, currency columns, wrapped rows. Rules alone did not transfer to unseen
layouts. Ale (18 Dec): "we must use and incorporate also vlm and other models, perform more steps".

### User Flow Impact
More fee figures found with the right label on grids and multi-level tables; fewer confident wrong figures.

### Performance / Efficiency Impact
Both steps are off by default (no change). Table model on CPU: about 12 s per page (accurate mode), 506 MB
of weights. VLM (Qwen3-VL 4B, llama.cpp, 4 cores): about 3.5 min per page, about 5 GB RAM; do not run it
beside other heavy jobs on a 15 GB machine.

### Proposed Approach
1. `PCE_TABLE_MODEL=on|cache`: Docling heron layout + TableFormer grids; header words added to labels, grid
   figures the rules left out reported for review. Weights read offline only.
2. `PCE_VLM_CONTEXT=on|cache`: local Qwen3-VL on a loopback llama.cpp server lists headings; geometry assigns
   them to numbers (the model never assigns or computes values).
3. Default rule: a unit printed once per row stub applies to that row's numbers.

### Risks & Follow-ups
- Licence decision needed (rule 9): TableFormer weights are CDLA-Permissive-2.0 (permissive, outside the
  MIT/Apache/BSD list). Docling code MIT, heron Apache-2.0, Qwen3-VL Apache-2.0, llama.cpp MIT.
- Local only; no client content leaves the machine (loopback check shared with SC-17.19).

## Acceptance Criteria

- [x] #1 tuning pages found up and sure-but-wrong down, gold dev half and ocrbench not lower
- [x] #2 a third fresh set (h4, 35 pages, 20 issuers never seen) measured once, before vs after

## Implementation Notes

Stacked on #176 (SC-5.46). Built by two Fable 5.2 engineers (table model; VLM headings) and merged by an
integrator. Engineers never saw h4.

## Outcome

- **Status**: completed

| Set (digital, found / sure-but-wrong) | Round 4 (SC-5.46) | + table model | + table model + VLM |
|---|---|---|---|
| Tuning pages (169, 5,853 figures; VLM answers on 17 pages) | 5,120 (71) | 5,516 (34) | 5,609 (26) |
| Gold dev half (701) | — | — | 676 (3) |
| ocrbench (813) | — | — | 794 (1) |
| Fresh set h4 (35 pages, 1,266 figures) | 82.3% (17) | 92.0% (12) | 93.5% (12) |

h4 before any round (main + open PRs): 57.3% (15). With both models: page mean 92.9%, median 97.5%, 17 of 35
pages at 98% or more; no page lower with the VLM than with the table model alone. VLM alone (no table
model): 87.0% (18). Weakest h4 pages: LLB p10 price grid, Vivibanca, Banca Valsabbina p4-p5, Haspa p10.

## Issues Encountered

Running the VLM server beside the table model on a 15 GB machine triggered the OOM killer; run them one at
a time (or cache the answers first).

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/sc-5.47-table-model-vlm-context | 6c7cb31 | 2026-12-18 | optional table-model and local VLM context steps |
