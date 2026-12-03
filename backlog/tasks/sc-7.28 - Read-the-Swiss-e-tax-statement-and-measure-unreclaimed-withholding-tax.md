---
id: SC-7.28
title: Read the Swiss e-tax statement and measure unreclaimed withholding tax
status: "Done"
assignee: []
owner: "Add missing cost types to engine"
model: "claude-opus-5-5"
progress: 100
branch: "claude/project-thread-jg4t8z"
pr: "https://github.com/rossotti-alessandro/PortfolioCostEngine/pull/115"
created_date: "2026-12-03 12:20"
updated_date: "2026-12-03 12:28"
labels:
  - extraction
dependencies: [SC-7.27]
parent_task_id: SC-7
priority: P2
paths_owned:
  - backend/src/pce/extraction/ech0196.py
  - backend/src/pce/extraction/parsers.py
  - backend/src/pce/extraction/models.py
  - backend/src/pce/finance/checklist.py
  - backend/src/pce/analysis.py
  - backend/tests/test_ech0196.py
  - frontend/src/lib/it.ts
  - frontend/src/lib/i18n.test.ts
  - docs/research/SOURCE_REGISTER.md
  - docs/research/DOCUMENT_TAXONOMY.md
spec_ref: docs/research/COST_PROTOCOL.md
rule_refs: [".claude/rules/extraction.md", ".claude/rules/finance.md"]
---

> **One-liner**: Read the XML that Swiss banks attach to their e-tax statement (eCH-0196) so the foreign withholding tax a client loses gets a measured figure instead of "not estimated".

## Description

### Context
SC-7.27 lists unreclaimed foreign withholding tax as "not estimated": the documents FeeLens reads carry no
dividends or tax withheld. Swiss banks issue the yearly tax statement under the eCH-0196 standard: a PDF
whose full data is an XML, attached to the PDF (recommended by the standard) and printed as PDF417
barcodes. Per payment the XML gives the foreign tax credit split into the part reclaimable abroad and the
part creditable in Switzerland (DA-1); the expense list has type 17 "Abgezogene Quellensteuer", tax that
is neither creditable nor reclaimable. Ale said yes on 2026-12-03.

### User Flow Impact
Uploading a bank's e-tax statement PDF turns the withholding-tax row for that bank into a range: from the
tax already lost (type 17) to that plus the tax still reclaimable abroad (lost if nobody files the claim).

### Performance / Efficiency Impact
One XML parse per tax statement; no OCR, no network.

### Proposed Approach
1. `extraction/ech0196.py`: find the eCH-0196 XML among the PDF's embedded files (pypdf), parse it with
   defusedxml, emit `tax` facts with sheet/cell evidence pointing into the XML.
2. `extract()` tries it first; a PDF with the XML becomes doc type `tax_statement`.
3. `hidden_costs` takes the per-bank sums and fills the WHT_UNRECLAIMED range; still never in a total.

### Risks & Follow-ups
- Statements printed only as PDF417 barcodes need a barcode reader (new dependency, rule 9): follow-up.
- Italian "certificazione" and other non-eCH formats are not read.
- Swiss withholding tax (35 %) is reclaimable through the tax return: not a cost, not counted.

## Acceptance Criteria

- [x] #1 A PDF with an attached eCH-0196 XML gives institution, period and per-payment foreign tax facts with evidence into the XML; a PDF without one is read as before.
- [x] #2 The withholding-tax row becomes a range: low = type-17 tax lost, high = low + reclaimable abroad; headline totals unchanged.
- [x] #3 Malformed or hostile XML (entities) is rejected without crashing the upload.

## Implementation Notes

- `extraction/ech0196.py`: `embedded_xml()` finds the eCH-0196 XML among the PDF attachments (pypdf, 20 MB cap); `parse()` reads it with defusedxml (`forbid_dtd=True`) and emits `tax` facts (`wht_reclaimable_abroad` per payment = lumpSumTaxCreditAmount - nonRecoverableTaxAmount; `wht_lost` per expense type 17) with sheet/cell evidence into the XML.
- `parsers.extract()` tries it first; `DocType.TAX_STATEMENT` added. `analysis.py` sums per bank and passes `wht` to `hidden_costs()`, which turns the WHT_UNRECLAIMED row into a range.
- `frontend/src/lib/format.ts` DOC_TYPES is not in this story's paths: the API label "Tax statement (e-Steuerauszug)" is shown and translated in `it.ts`.

## Outcome

- **Status**: Done
- A PDF with the attached eCH-0196 XML gives the per-bank withholding-tax range (lost to lost + reclaimable abroad), outside the totals, with evidence into the XML. Swiss 35 % withholding tax is not counted (refunded through the tax return).
- Not done: barcode-only statements (PDF417 reader is a new dependency, rule 9) and non-Swiss tax certificates.

## Issues Encountered

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/project-thread-jg4t8z | ba4f774 | 2026-12-03 | e-tax statement reader and withholding-tax range |
