---
id: SC-5.37
title: Document structure tree: regions, sections, tables, row hierarchy
status: Done
assignee: []
owner: "Verify FeeLens works with LLM-judge QA"
model: "claude-opus-5-5"
progress: 100
branch: "claude/sc-5.37-document-structure-tree"
pr: "https://github.com/rossotti-alessandro/PortfolioCostEngine/pull/157"
created_date: "2026-12-16 23:05"
updated_date: "2026-12-17 00:11"
labels:
  - extraction
dependencies: []
parent_task_id: SC-5
priority: P0
paths_owned:
  - "backend/src/pce/extraction/structure.py"
  - "backend/src/pce/extraction/layout.py"
  - "backend/src/pce/evaluation/layout_bench.py"
  - "backend/tests/test_structure.py"
  - "backend/tests/test_layout_bench.py"
  - "docs/research/DOCUMENT_STRUCTURE.md"
  - "docs/research/SOURCE_REGISTER.md"
spec_ref: docs/adr/0003-document-extraction-and-ocr.md
rule_refs:
  - ".claude/rules/extraction.md"
---

> **One-liner**: Read every page as a tree (page header/footer, titled sections, tables with columns and
> parent-child rows) so parsers stop guessing from flat text lines, and measure it on human-labelled pages.

## Description

### Context
`layout.read_pdf` returns flat `Line`s of `Cell`s. Nothing knows which lines are a repeated page header,
which line is a section heading and which section a figure sits in, where a table starts and ends, what
each column means, or which row is a sub-row of another. Every parser re-guesses this with keywords; the
QA judge (SC-9.14) traced most remaining majors to it: statements read on 2 of 7 layouts, worked examples
and "excl. VAT" labels counted as fees, issuer names taken from the wrong line, sections that run on.

### User Flow Impact
None in this story (no parser uses the tree yet; output must be identical). Follow-up stories move the
statement, cost-report, tariff and KID parsers onto it.

### Performance / Efficiency Impact
Pure geometry on lines already read: target < 5 ms per page. No new dependency.

### Proposed Approach
1. `layout.Cell` records font size and bold for born-digital text (pdfplumber chars); OCR cells use the
   box height as size.
2. `extraction/structure.py`: `build(pages) -> DocStructure`:
   - regions: lines repeated in the top or bottom band of most pages (digits normalised) are page header /
     footer;
   - headings: short lines set apart by size, weight, numbering ("3.2") or capitals, not holding a figure;
     level from size rank and numbering depth; a section tree with parent-child links;
   - tables: runs of lines whose cells align on shared column anchors (left, right or centre edges),
     header row = the first text-only rows above the first figure row; each cell mapped to its column
     and column header; rows indented under a less-indented row are its children; total and subtotal
     rows marked; a table that continues on the next page with the same columns is joined.
3. `evaluation/layout_bench.py`: runs `read_pdf` + `build` on DocLayNet v1.2 test pages (IBM, CDLA-
   Permissive-1.0, real PDF page embedded, human labels) and scores line-level precision/recall for
   page header/footer, section heading and table, per document category (financial reports first).
4. `docs/research/DOCUMENT_STRUCTURE.md`: method, scores, failure classes.

### Risks & Follow-ups
- Heuristic geometry has a ceiling; the Docling layout model (SC-5.5) is the computer-vision second opinion
  for scans and photos and is scored on the same bench.
- Follow-ups: statements on the tree, not-a-fee by section/column, issuer from page header, page view.

## Acceptance Criteria

- [x] #1 `structure.build` gives every line a region, a section path and, inside a table, a column header
  and parent row; unit tests on generated PDFs cover each.
- [x] #2 Layout bench on DocLayNet financial-report test pages reports precision and recall with 95% bounds
  for header/footer, section heading and table lines, recorded in DOCUMENT_STRUCTURE.md.
- [x] #3 Regression guard: extraction output on the specimen corpus is unchanged (no parser reads the tree).

## Implementation Notes

- `extraction/structure.py`: `build(pages) -> DocStructure`. Lines are page segments: an X-Y cut splits a
  read line that spans two page columns; `info/section_path/column_header` take the read line and a cell.
- `layout.Cell.size` / `.bold` from pdfplumber chars (`return_chars=True`); OCR cells keep 0.0 / False.
- `evaluation/layout_bench.py` + DocLayNet v1.2 test pages (CDLA-Permissive-1.0) in git-ignored `var/`.
- Paths: as `paths_owned`, plus `docs/research/SOURCE_REGISTER.md` (two source rows).

## Outcome

- **Status**: completed
- Held-out financial reports (DocLayNet, line segments, 95% bounds): tables 78.5% [78-79] found, 85.6%
  [85-86] right; headings 70.5% / 52.7%; running heads 83.6% / 66.7%. First cut was 83.0% / 49.6%,
  38.9% / 55.7%, 85.0% / 55.1%. Tenders: tables 12% (text grids need the vision model, SC-5.40).
- Regression guard: text, boxes and word boxes of every line on all 395 specimens identical to main.
- Docling heron (vision) on 439 of the same pages: tables 91.0% / 96.6% held-out. Recorded in
  docs/research/DOCUMENT_STRUCTURE.md; Ale chose to ship it (SC-5.40).

## Issues Encountered

- Whitespace projection merged every column when one row (title, leader dots) crossed a gutter: columns
  are now voted (a gutter may be crossed by one row in six), leader dots trimmed, lone currency signs ignored.
- Two page columns were read as one line; fixed with block segmentation rather than changing `read_pdf`.
- Text-only tables are not found without a figure column (known limit, vision model covers it).

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/sc-5.37-document-structure-tree | 8caa2bd | 2026-12-16 | structure tree, font on cells, layout bench, tests |
| claude/sc-5.37-document-structure-tree | f07d77e | 2026-12-16 | DOCUMENT_STRUCTURE.md, source register |
