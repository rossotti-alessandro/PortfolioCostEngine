# Document structure: regions, sections, tables, parent-child rows (SC-5.37)

## Why

`layout.read_pdf` returns flat text lines. Before SC-5.37 no part of the app knew which line is a running
head, which heading a figure sits under, where a table starts and ends, what each column means, or which
row is a sub-row of another. Every parser re-guessed this with keywords. The QA judge (SC-9.14) traced most
remaining majors to that: statements read on 2 of 7 layouts, worked examples and "excl. VAT" labels
counted as fees, issuer names taken from the wrong line, sections that run on past their end.

## What `pce.extraction.structure.build(pages)` gives

| Layer | How it is found | API |
|---|---|---|
| Blocks and reading order | Recursive X-Y cut on the cells: full-width horizontal gaps make bands; a vertical gap splits a band only between page columns (both sides prose, rows that do not line up, or prose beside a block that opens with its own labels), never between the columns of a table | `DocStructure.origin`, `segment(page, line, cell)` |
| Running heads and footers | Text repeated in the top or bottom 9% of most pages (digits ignored), page numbers and page labels ("Annual Report 2024 61"), small print at the paper edge, or the small print beyond the widest gap that cuts the band off from the body | `info(...).region` |
| Section tree | Short lines set apart by size, weight, numbering ("3.2", "(a)", "IV.") or capitals, never holding a figure; wrapped bold headings joined; nested by numbering depth, else by type rank (bigger, bold, capitals) | `sections`, `section_path(page, line)` |
| Tables | Runs of multi-cell lines; columns by whitespace vote (a gutter is an x range at most one row in six crosses; leader dots and lone currency signs ignored); a table needs a figure column; prose columns right of the last figure column belong to the page, not the table; header rows = text-only rows on top and aligned text lines just above | `tables`, `column_header(page, line, cell)` |
| Rows | header, data, group (one text cell, opens a group), continuation (wrapped label), total (closes its group); parent = nearest open row that is less indented, or the group above | `Table.rows[k].kind`, `.parent` |
| Across pages | A table that ends a page and one that opens the next with the same column edges are joined; the second inherits the headers | `Table.continues` |

Font size and weight come from the text layer (`layout.Cell.size`, `.bold`, added here); OCR pages fall
back to the box height. No model and no new dependency; about 5 ms per page on top of reading.

## How it is measured

`pce.evaluation.layout_bench` runs the app's own `read_pdf` + `build` on the one-page PDFs embedded in
**DocLayNet v1.2** (IBM, CDLA-Permissive-1.0, test split, human labels) and labels every line segment by the
human box that holds its centre. Line-level recall and precision per class with Clopper-Pearson 95% bounds.
Pages are split by source document: **dev** (looked at while tuning) and **held-out** (never looked at).
One-page PDFs cannot show repetition, so running heads here rest on position and page numbers only: a floor.

### Results, financial reports (1,755 pages, 42 reports), 16 Dec 2026

| Class | Dev recall | Dev precision | Held-out recall | Held-out precision |
|---|---|---|---|---|
| Running head / footer | 79.1% [77-81] | 78.3% [77-80] | 83.6% [81-86] | 66.7% [64-69] |
| Heading | 64.0% [63-65] | 59.4% [58-61] | 70.5% [68-73] | 52.7% [51-55] |
| Table | 76.8% [76-77] | 90.8% [90-91] | 78.5% [78-79] | 85.6% [85-86] |

First cut (no blocks, no figure-column rule), held-out: tables 83.0% / 49.6%, headings 38.9% / 55.7%, running
heads 85.0% / 55.1%.

### Computer-vision comparison (same pages, line level)

On a 439-page sample (every 4th page), the Docling layout model **heron** (RT-DETRv2, Apache-2.0,
`docling-project/docling-layout-heron`, run locally on CPU, 0.65 s per page as ONNX) against this geometry:

| Held-out (5,807 lines) | Table R / P | Heading R / P | Running head R / P |
|---|---|---|---|
| Geometry (this story) | 72.8 / 87.9 | 67.9 / 41.1 | 80.7 / 65.3 |
| heron | 91.0 / 96.6 | 61.6 / 67.6 | 75.7 / 86.9 |
| heron, geometry where heron says text | 97.0 / 88.3 | 82.3 / 45.5 | 92.9 / 67.0 |

heron was trained on DocLayNet's train split (documents disjoint from test), so it knows this annotation
style. Ale approved shipping it (17 Dec 2026); it is wired in by SC-5.40.

### With the vision model (SC-5.40): heron boxes + geometry inside them

`build(pages, regions.detect_pdf(data))`: running heads, headings and tables come from the model's boxes;
geometry gives reading order, heading levels, columns, column headers and row parents. Every 4th page,
held-out documents, line segments, 95% bounds (`layout_bench run --step 4 [--vision]`):

| Set | Class | Geometry R / P | Vision + geometry R / P |
|---|---|---|---|
| Financial reports (439 pages) | Table | 73.0 / 89.4 | **93.4 / 96.8** |
| | Heading | 73.4 / 46.3 | 60.1 / 63.1 |
| | Running head / footer | 80.7 / 65.3 | 75.7 / 83.5 |
| Tenders (69 pages) | Table | 19.4 / 100 | **98.2 / 100** |
| | Heading | 93.9 / 57.5 | 93.9 / 100 |
| | Running head / footer | 82.4 / 62.2 | 100 / 73.9 |
| Laws (196 pages) | Table | 20.3 / 44.8 | **58.4 / 86.0** |
| | Heading | 69.8 / 21.5 | 86.8 / 63.4 |
| | Running head / footer | 52.0 / 68.6 | 79.1 / 85.4 |

Cost: 0.65-1.0 s per page on 4 CPU threads, peak ~590 MB per process (measured 17 Dec), so the model is
used only where the container has at least 1 GB (`regions.available()`); a 512 MB box keeps geometry.

### Known limits

- Text-only tables (an exhibit list, "Action | Rationale" grids) are not tables here: a table needs a
  figure column. Fee tables always have one; the vision model finds the others.
- Bold person names and captions in lists read as headings (heading precision ~50-60%).
- Annotated reading guides (callouts drawn over the statement) stay messy.

## How to run

```bash
cd backend
# once: download test parquet files of docling-project/DocLayNet-v1.2 (about 2.4 GB), then
uv run --with pyarrow python -m pce.evaluation.layout_bench prepare <test-0000*.parquet>
uv run python -m pce.evaluation.layout_bench run --category financial_reports
```

The pages stay in the git-ignored `var/layout-bench`.
