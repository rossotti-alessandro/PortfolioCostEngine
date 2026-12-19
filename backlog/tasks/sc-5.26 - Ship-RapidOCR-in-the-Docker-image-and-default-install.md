---
id: SC-5.26
title: Ship RapidOCR in the Docker image and default install
status: "Done"
assignee: []
owner: "Raise FeeLens result quality for pilot"
model: "claude-opus-5-5"
progress: 100
branch: "claude/project-thread-i4h59v"
pr: "https://github.com/rossotti-alessandro/PortfolioCostEngine/pull/134"
created_date: "2026-12-11 14:00"
updated_date: "2026-12-12 22:56"
labels:
  - evaluation
dependencies: []
parent_task_id: SC-5
priority: P0
paths_owned:
  - Dockerfile
  - backend/pyproject.toml
  - render.yaml
spec_ref: docs/research/MODEL_FACTORY.md
rule_refs: [".claude/rules/extraction.md"]
---

> **One-liner**: The default install reads scans with Tesseract, which finds 21-55 points fewer fee figures than RapidOCR on the same copies.

## Description

### Context
Model factory 2026-12-11: finder on Tesseract vs RapidOCR, found: clean 70 vs 95%, scan 66 vs 94%, phone photo 65 vs 93%, fax-like 26 vs 85%, dark photo 31 vs 86% (54 public pages, 813 figures each). The Dockerfile and `uv sync` without `--extra rapidocr` give Tesseract only (found on 11 Dec, walkthrough thread).

### User Flow Impact
See one-liner.

### Performance / Efficiency Impact
See approach.

### Proposed Approach
1. Install the rapidocr extra in the image. 2. Check image size and peak RAM against the 512 MB Render plan (SC-5.25). 3. toolchain health check reports the engine.

### Risks & Follow-ups
Re-run `python -m pce.evaluation.factory` before and after; quote held-out numbers.

## Acceptance Criteria

- [x] #1 Docker image reads a scan with RapidOCR (toolchain says so) when the container has 1 GB or more.
- [x] #2 Peak RAM within the plan, measured: 512 MB keeps Tesseract (server peak 354 MB, no OOM); 1 GB uses RapidOCR (peak 776 MB, no OOM).

## Implementation Notes

Paths touched beyond `paths_owned`: `backend/uv.lock`, `backend/src/pce/extraction/layout.py`
(engine choice), `backend/src/pce/extraction/toolchain.py`, `backend/tests/test_parallel_read.py`,
`docs/GO_LIVE.md`. The Dockerfile needs no change: it installs the default dependencies.

- `rapidocr` + `onnxruntime` are default dependencies now (same pins and licences as the extra, which stays).
- Measured 2026-12-12, one A4 SYNTHETIC scan in one process: Tesseract peak 238 MB, RapidOCR 655 MB. The
  text detector runs on the whole page (1414 x 2000 after RapidOCR's own resize); arena and mem-pattern
  settings, one thread, change nothing; a smaller detector size (max side 1600: 441 MB) still does not fit.
- So `layout.ocr_engine()` picks RapidOCR only when the memory limit is unknown or at least
  250 + 300 + 450 MB; `PCE_OCR_ENGINE` overrides. `ocr_workers()` counts the extra 450 MB per worker.
- Docker image (python stage, `--memory`, autoseed OCRs the SYNTHETIC scanned statement): 512 MB ->
  Tesseract, server VmHWM 354 MB, no OOM (before this change, with RapidOCR installed: OOM-killed at start);
  1 GB -> RapidOCR, VmHWM 776 MB, no OOM. Image 1.32 GB.

## Outcome

- **Status**: completed. Default install and Docker read scans with RapidOCR wherever the container has
  at least 1 GB. The Render free plan (512 MB) keeps Tesseract: a plan or host with 1 GB+ is needed for the
  better reader (docs/GO_LIVE.md, B1). Factory numbers per reader: docs/research/MODEL_FACTORY.md.

## Issues Encountered

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/project-thread-i4h59v | d3c951c | 2026-12-12 | RapidOCR default, memory-aware engine choice, docs |
