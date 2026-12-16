---
id: SC-5.40
title: Vision layout model finds page regions locally (heron ONNX)
status: "In Progress"
assignee: []
owner: "Verify FeeLens works with LLM-judge QA"
model: "claude-opus-5-5"
progress: 5
branch: "claude/sc-5.40-vision-layout-regions"
pr: ""
created_date: "2026-12-17 00:05"
updated_date: "2026-12-16 23:50"
labels:
  - extraction
dependencies:
  - SC-5.37
parent_task_id: SC-5
priority: P0
paths_owned:
  - "backend/src/pce/extraction/regions.py"
  - "backend/src/pce/extraction/structure.py"
  - "backend/src/pce/evaluation/layout_bench.py"
  - "backend/tests/test_regions.py"
  - "backend/tests/test_structure.py"
  - "backend/pyproject.toml"
  - "backend/uv.lock"
  - "Dockerfile"
  - "docs/research/DOCUMENT_STRUCTURE.md"
  - "docs/adr/0003-document-extraction-and-ocr.md"
spec_ref: docs/research/DOCUMENT_STRUCTURE.md
rule_refs:
  - ".claude/rules/extraction.md"
  - ".claude/rules/privacy.md"
---

> **One-liner**: A local computer-vision model (Docling's heron, Apache-2.0, ONNX on CPU) draws the
> tables, headings and running heads on each page; the SC-5.37 geometry then reads columns and
> parent-child rows inside those regions.

## Description

### Context
SC-5.37 measured page geometry against human labels (DocLayNet): held-out table lines 73-79% found at
86-88% precision, and only 11-13% on tender documents, whose tables are text grids. On the same 439
held-out pages heron found 91% at 97%. Geometry cannot see ruling lines, shading or a picture of a table;
a vision model does.

### User Flow Impact
None until parsers read the tree (next stories). Reading takes about 0.65 s more per page on CPU.

### Performance / Efficiency Impact
171 MB of weights on disk, about 300 MB RAM while running, 0.65 s per page on 4 threads.

### Proposed Approach
1. `extraction/regions.py`: ONNX session (pre- and post-processing are in the graph), page render with
   pypdfium2 under the shared lock, boxes in PDF points; `available()` false without onnxruntime or weights.
2. `structure.build(pages, regions=None)`: with regions, running heads, headings and tables come from the
   model's boxes; geometry still gives reading order, levels, columns, headers and row parents.
3. Layout bench `--vision`; DOCUMENT_STRUCTURE.md results for financial reports, tenders and laws.
4. Packaging: `layout` extra (onnxruntime, already pinned by the rapidocr extra), weights fetched at image
   build time into `var/models`, never at run time. ADR 0003 note.

### Risks & Follow-ups
- New model weights in the product: needs Ale's per-PR approval (AGENTS.md rule 9, dependency licence).
- The model was trained on DocLayNet train; bank fee schedules are not in it. Check on our own corpus.

## Acceptance Criteria

- [ ] #1 Layout bench with `--vision` beats geometry on held-out tables and headings (95% bounds).
- [ ] #2 Without the model, `build` output is identical to SC-5.37 (tests).
- [ ] #3 No network call at run time; weights only from the build step.

## Implementation Notes

## Outcome

- **Status**: 

## Issues Encountered

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
