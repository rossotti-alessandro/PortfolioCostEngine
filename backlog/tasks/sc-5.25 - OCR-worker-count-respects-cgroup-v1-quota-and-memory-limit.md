---
id: SC-5.25
title: OCR worker count respects cgroup v1 quota and the memory limit
status: "Done"
assignee: []
owner: "Finalize FeeLens and deploy for use"
model: "claude-opus-5-5"
progress: 100
branch: "claude/sc-5.25-ocr-workers-cgroup"
pr: "https://github.com/rossotti-alessandro/PortfolioCostEngine/pull/121"
created_date: "2026-12-06 15:40"
updated_date: "2026-12-06 15:31"
labels:
  - extraction
  - deploy
dependencies: []
parent_task_id: SC-5
priority: P1
paths_owned:
  - "backend/src/pce/extraction/layout.py"
  - "backend/tests/test_parallel_read.py"
spec_ref: docs/app/PILOT_INSTALL.md
rule_refs:
  - ".claude/rules/extraction.md"
---

> **One-liner**: A small container no longer runs out of memory on a scanned upload because FeeLens started one OCR worker per host CPU.

## Description

### Context

`layout.ocr_workers()` read the CPU quota only from cgroup v2 `cpu.max`. On a cgroup v1 host (older Docker,
some VMs, this cloud container) the file is missing, so a container limited to 0.15 CPU and 512 MB started
4 document workers. Measured 2026-12-06 with the production Docker image at 512 MB: uploading two
SYNTHETIC scans killed the container (OOMKilled=true). The memory limit was never considered either, so a
pilot laptop with Docker Desktop's 2 GB default and 8 CPUs would hit the same wall.

### User Flow Impact

Scans on a small box are read one at a time instead of crashing the app (and, on Render free, wiping
every upload).

### Performance / Efficiency Impact

Measured in the Docker image, 512 MB, 0.15 CPU, two SYNTHETIC scans in one upload: before, out of memory;
after, 197 s and a 386 MB peak. Machines with no limits keep up to 4 workers.

### Proposed Approach

1. `_cpu_quota()`: cgroup v2 `cpu.max`, else v1 `cpu.cfs_quota_us / cpu.cfs_period_us`.
2. `_memory_limit_mb()`: v2 `memory.max` or v1 `memory.limit_in_bytes` (huge value means none).
3. Workers = min(CPUs, quota, (memory - 250 MB) // 300 MB, 4), at least 1. `PCE_OCR_WORKERS` still wins.

### Risks & Follow-ups

The 250/300 MB figures are measured on the Tesseract image; the RapidOCR extra uses more per worker.

## Acceptance Criteria

- [x] #1 v1 quota 0.15 CPU, or a 512 MB limit, gives one worker; 1 GB gives two (test_parallel_read)
- [x] #2 No limit (v1 huge number or v2 "max") keeps the old behaviour, and the host's cgroup files never leak into tests

## Implementation Notes

## Outcome

- **Status**: completed

## Issues Encountered

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/sc-5.25-ocr-workers-cgroup | 0c1b310 | 2026-12-06 | v1 quota + memory cap, tests |
| claude/sc-5.25-ocr-workers-cgroup |  | 2026-12-06 | v1 quota + memory cap, tests |
