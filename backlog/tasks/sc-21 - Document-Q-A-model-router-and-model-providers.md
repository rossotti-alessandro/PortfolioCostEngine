---
id: SC-21
title: Document Q&A, model router and model providers
status: To Do
assignee: []
created_date: "2026-12-17 16:40"
updated_date: "2026-12-17 16:40"
labels:
  - epic
  - ai
dependencies: []
priority: P1
---

> **One-liner**: Ask questions about a prospect's documents with cited answers, route each document to the right reader or model, and compare local and hosted models on the gold set, all under the privacy rules of ADR 0004.

Status and progress are computed from the stories by `scripts/backlog-board.mjs`.
Asked by Ale on 2026-12-17 (project thread "Harden FeeLens and add document Q&A"). Design: ADR 0006.
Question answering itself is SC-16.5.

## Stories

- SC-21.1 Decide agent framework and tracing (ADR 0006)
- SC-21.2 Pluggable model providers, local traces and factory runs for any model
- SC-21.3 Router by document type and difficulty, with reader, checker and reviewer roles
