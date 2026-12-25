---
id: SC-1.14
title: Remove packages the app never uses
status: "Done"
assignee: []
owner: "Clean up FeeLens code base"
model: "claude-opus-5-6"
progress: 100
branch: "claude/project-thread-vaop01"
pr: ""
created_date: "2026-12-24 21:36"
updated_date: "2026-12-24 22:13"
labels:
  - infra
dependencies: ["SC-1.11"]
parent_task_id: SC-1
priority: P3
paths_owned:
  - backend/pyproject.toml
  - backend/uv.lock
  - backend/src/pce/extraction/toolchain.py
  - frontend/package.json
  - frontend/pnpm-lock.yaml
spec_ref: docs/adr/0003-document-extraction-and-ocr.md
rule_refs: [".claude/rules/extraction.md"]
---

> **One-liner**: Seven installed packages were never imported; removing them means a smaller install and fewer packages to patch.

## Description

### Context
structlog, beautifulsoup4, lxml, pandas, xlrd, pytest-cov (backend) and @radix-ui/react-tabs (frontend) appear in no
import. Upload accepts PDF, XLSX, JPEG and PNG, so xlrd and pandas have no input to read.

### User Flow Impact
None.

### Performance / Efficiency Impact
Smaller image and faster install.

### Proposed Approach
Drop them from both manifests and lock files, from the toolchain check and from the docs that list them.

### Risks & Follow-ups
lxml stays installed because other packages need it; it is only no longer listed as ours.

## Acceptance Criteria

- [x] #1 The full gate passes on a clean install without them.
- [x] #2 The synthetic workbooks give the same facts.

## Implementation Notes

## Outcome

- **Status**: completed
- structlog, beautifulsoup4, lxml, pandas, xlrd, pytest-cov and @radix-ui/react-tabs are no longer listed as ours.

## Issues Encountered

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/project-thread-vaop01 | 5fdc5542 | 2026-12-24 | Seven packages nothing imports removed |
