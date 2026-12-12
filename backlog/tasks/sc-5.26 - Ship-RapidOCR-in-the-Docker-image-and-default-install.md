---
id: SC-5.26
title: Ship RapidOCR in the Docker image and default install
status: "In Progress"
assignee: []
owner: "Raise FeeLens result quality for pilot"
model: "claude-opus-5-5"
progress: 5
branch: "claude/project-thread-i4h59v"
pr: ""
created_date: "2026-12-11 14:00"
updated_date: "2026-12-12 20:52"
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

- [ ] #1 Docker image reads a scan with RapidOCR (toolchain says so).
- [ ] #2 Peak RAM within the plan, measured.

## Implementation Notes

## Outcome

- **Status**:

## Issues Encountered
