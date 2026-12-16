---
id: SC-5.38
title: Digital text drawn twice for bold is read once
status: "In Progress"
assignee: []
owner: "Raise FeeLens result quality for pilot"
model: "claude-opus-5-5"
progress: 5
branch: "claude/sc-5.38-doubled-bold-text"
pr: ""
created_date: "2026-12-16 23:10"
updated_date: "2026-12-16 23:22"
labels:
  - extraction
dependencies: []
parent_task_id: SC-5
priority: P1
paths_owned:
  - backend/src/pce/extraction/layout.py
  - backend/tests/test_layout_doubled_text.py
spec_ref: docs/research/MODEL_FACTORY.md
rule_refs: [".claude/rules/extraction.md"]
---

> **One-liner**: Some PDFs draw every glyph twice at almost the same spot to fake bold; the text layer then reads "DDeeppoottggeebbüühhrr 00..3300 %%" and the page yields no figure at all.

## Description

### Context
Held-out gold loss analysis of 16 Dec (factory `--corpus gold`, digital): one public Swiss price list
(APPKB "Konditionen Anlagelösungen", p1) gave 0 of 16 figures. pdfplumber returns each character twice,
so every word and number is doubled and nothing parses.

### User Flow Impact
The analyst uploads a born-digital price list and gets no fee at all, with no hint why.

### Performance / Efficiency Impact
No measurable impact (one pass over the page's characters).

### Proposed Approach
1. `layout._digital_lines`: drop duplicate characters (same text, same font and size, position within
   1 pt) before building words, with pdfplumber's `dedupe_chars`.
2. Re-run the factory on the held-out gold set and on ocrbench.

### Risks & Follow-ups
Two identical glyphs printed within 1 pt of each other on purpose do not occur in real text.

## Acceptance Criteria

- [ ] #1 SYNTHETIC test: a PDF line drawn twice with a 0.3 pt offset reads once ("Depotgebühr 0.30 %").
- [ ] #2 Factory: the held-out page gains its figures; no page worse on held-out gold or ocrbench.

## Implementation Notes

## Outcome

## Issues Encountered

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
