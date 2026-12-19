---
id: SC-8.37
title: Client PDF says not estimated instead of CHF 0 to CHF 0, Italian fee labels
status: "In Progress"
assignee: []
owner: "Verify FeeLens works with LLM-judge QA"
model: "claude-opus-5-5"
progress: 100
branch: "claude/sc-8.37-pdf-zero-range-it-labels"
pr: "https://github.com/rossotti-alessandro/PortfolioCostEngine/pull/144"
created_date: "2026-12-16 17:45"
updated_date: "2026-12-16 18:17"
labels:
  - report
dependencies: []
parent_task_id: SC-8
priority: P1
paths_owned:
  - backend/src/pce/report.py
  - backend/tests/test_report_pdf_qa.py
spec_ref: .claude/rules/frontend.md
rule_refs: [".claude/rules/frontend.md", ".claude/rules/finance.md"]
---

> **One-liner**: The client PDF printed "Hidden costs, not in the total: CHF 0 to CHF 0 a year" and kept every fee label in English in the Italian PDF; the client must read "none estimated" (missing is never zero) and Italian labels.

## Description

### Context
QA run 2026-12-16 (SC-9.13) on the two-bank SYNTHETIC pack: the PDF page 1 hidden-cost line reads "CHF 0 to CHF 0 a year (...; 4 other hidden costs not estimated)" in EN and "da CHF 0 a CHF 0" in IT, which frontend.md § 5 forbids ("never a range 0 – 0"). The Italian PDF appendix and "What we could not verify yet" show taxonomy fee labels in English ("Custody fees", "Fund ongoing costs (TER/OCF)") although `data/taxonomy/fee_taxonomy.csv` has `label_it`.

### User Flow Impact
Client PDF only. A zero range becomes "no hidden cost could be estimated from the documents; N not estimated"; a real range is unchanged. Italian PDFs show Italian fee names.

### Performance / Efficiency Impact
No measurable impact (CSV read once).

### Proposed Approach
1. `render_client_report`: when the range high is 0, print the no-estimate sentence (EN + IT); otherwise unchanged.
2. Italian fee labels from `fee_taxonomy.csv` `label_it` by `fee_code`, falling back to the label as read.
3. Tests on the PDF text.

### Risks & Follow-ups
No figure changes. The PDF headline (like-for-like CHF 53'689 vs dashboard CHF 54'526) is a finance decision for Ale, not part of this story.

## Acceptance Criteria

- [x] #1 A report whose hidden range is 0 to 0 never prints "CHF 0 to CHF 0" / "da CHF 0 a CHF 0" and still says how many are not estimated; a non-zero range prints as before.
- [x] #2 The Italian PDF shows `label_it` for taxonomy fee codes; the English PDF is unchanged; existing report tests green.

## Implementation Notes

## Outcome

- **Status**: completed
- Hidden range 0 to 0 now prints "none could be estimated from these documents; N not estimated" (EN/IT); a real range unchanged. Italian PDF fee names from `label_it`.
- Tests: tests/test_report_pdf_qa.py (2 failed on main, 3 pass here); report-related suites 50 passed. QA re-run: no zero range in any PDF.

## Issues Encountered

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/sc-8.37-pdf-zero-range-it-labels | ba438e8 | 2026-12-16 | none-estimated sentence, Italian fee labels, tests |
