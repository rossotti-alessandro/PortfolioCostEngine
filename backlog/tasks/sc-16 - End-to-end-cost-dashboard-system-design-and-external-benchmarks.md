---
id: SC-16
title: End-to-end cost dashboard, system design and external benchmarks
status: To Do
assignee: []
created_date: "2026-12-02 17:37"
updated_date: "2026-12-02 17:37"
labels:
  - epic
  - platform
dependencies: []
priority: P0
---

> **One-liner**: One reference system design, outside benchmarks for the reader, and an automated run from upload to a traceable cost dashboard, with the gaps found on the way.

Status and progress are computed from the stories by `scripts/backlog-board.mjs`.
Asked by Ale on 2026-12-02 (project thread "Deliver end-to-end cost dashboard with full traceability").

## Stories

- SC-16.1 System design document: architecture, cost cascade, grounding, ML, agents, RAG, latency, requirements
- SC-16.2 Public-dataset benchmark of the number reader (FinTabNet, CORD)
- SC-16.3 Automated end-to-end run from upload to the traceable cost dashboard
- SC-16.4 Bid/ask spread and bond mark-up estimate in the implicit range
- SC-16.5 Local retrieval for analyst questions and long prospectus sections, behind an adoption gate
- SC-16.6 Per-stage timings in the pipeline view and a latency gate
- SC-16.7 Screenshots and cropped scans keep their shape (no A4 warp)
