---
id: SC-5.50
title: Learned linker extras and table model on by default
status: "In Progress"
assignee: []
owner: "Expand real-document tests and benchmarks"
model: "claude-opus-5-5"
progress: 5
branch: "claude/project-thread-0uh7x1"
pr: ""
created_date: "2026-12-19 16:55"
updated_date: "2026-12-19 16:51"
labels:
  - extraction
dependencies: [SC-17.22]
parent_task_id: SC-5
priority: P1
paths_owned:
  - backend/src/pce/extraction/grid.py
  - backend/src/pce/extraction/linker.py
  - backend/src/pce/extraction/data/**
  - backend/src/pce/extraction/tablemodel.py
  - backend/src/pce/extraction/parsers.py
  - backend/src/pce/evaluation/train_linker.py
  - backend/tests/test_linker.py
  - backend/pyproject.toml
  - backend/uv.lock
  - Dockerfile
spec_ref: docs/research/MODEL_FACTORY.md
rule_refs: [".claude/rules/extraction.md", ".claude/rules/privacy.md"]
---

> **One-liner**: The app reads fee labels with the table model and adds the learned header linker's extra
> figures for review, the combination that found 91% of fees on three fresh sets against 77% today.

## Description

### Context
SC-17.22 scored 32 methods on fresh public sets h5, h5b, h6. "App + table model + linker extras" found
95.7 / 92.6 / 85.5% (app 83.1 / 68.4 / 78.6%) with fewer figures wrongly accepted. The linker and grid reader
were lab code; the table model (SC-5.47) is off by default. Ale chose (card, 19 Dec 16:48Z) to add
scikit-learn (BSD) and the TableFormer weights (CDLA-Permissive-2.0).

### User Flow Impact
More fee figures appear after upload. Figures only the linker found are marked for review, never accepted.

### Performance / Efficiency Impact
Linker + grid: ~0.5 s per text page, ~50 MB. Table model: 7-23 s per page, ~2 GB; on only where Docling and
its weights are installed and the host has at least 3 GB of memory.

### Proposed Approach
1. `extraction/grid.py`, `extraction/linker.py`: lab readers ported; linker model shipped in
   `extraction/data/linker.pkl`, loaded only if its SHA-256 matches the pinned hash.
2. `parsers.extract`: after the table model, add linker figures no other step reported at that spot, for review.
3. `tablemodel.mode()`: default `auto` = on when Docling, weights and memory are present.
4. Dependencies: scikit-learn pinned; Dockerfile installs the docling extra and downloads its weights at build.
5. `evaluation/train_linker.py`: retrain the model from the gold and tune pages.

### Risks & Follow-ups
Image grows by PyTorch (~1-2 GB); `--build-arg TABLE_MODEL=0` keeps the small image for 512 MB hosts.

## Acceptance Criteria

- [ ] #1 extract() returns linker-only figures as needs_review; re-measured on a fresh set, found >= before
- [ ] #2 tampered linker model is refused; no linker or table model = same output as before (tests)

## Implementation Notes

## Outcome

- **Status**: completed

## Issues Encountered

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
