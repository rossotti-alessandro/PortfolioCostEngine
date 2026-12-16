---
id: SC-5.29
title: Cost report service costs are not read as product costs
status: "Done"
assignee: []
owner: "Raise FeeLens result quality for pilot"
model: "claude-opus-5-5"
progress: 100
branch: "claude/sc-5.29-cost-report-sections"
pr: ""
created_date: "2026-12-12 23:00"
updated_date: "2026-12-12 22:33"
labels:
  - extraction
dependencies: []
parent_task_id: SC-5
priority: P1
paths_owned:
  - backend/src/pce/extraction/parsers.py
  - backend/tests/test_cost_report_sections.py
spec_ref: docs/research/FEE_TAXONOMY.md
rule_refs: [".claude/rules/extraction.md", ".claude/rules/finance.md"]
---

> **One-liner**: Prose above an ex-post cost table ("the product cost includes ... a third party") switched every following row to product costs, so the bank's service costs became the reported product-cost figure.

## Description

### Context
Model factory loss analysis of 12 Dec (SC-17.14 data): on the public HSBC costs-and-charges example the
table rows "Service costs 21,000" and its sub-lines are read as `reported:product_costs`.
`parse_cost_report` keeps a sticky section; any line containing "product cost" or "third-party" opens the
product section, including long explanatory sentences, and nothing reopens the service section.
`analysis.py` uses the first `reported_product_costs` fact of a cost report for the ex-post fallback and
the reconciliation, so the wrong row changes the client result.

### User Flow Impact
The reconciliation against the bank's own ex-post report compares against service costs instead of
product costs.

### Performance / Efficiency Impact
No measurable impact.

### Proposed Approach
1. Only a short heading-like first cell (at most 60 characters, not starting lower-case) switches the section.
2. A "Service costs" / "Costi dei servizi" / "Dienstleistungskosten" / "Coûts des services" row heading
   reopens the service section.
3. Dump every cost report's facts before and after; read each change.

### Risks & Follow-ups
A real section heading longer than 80 characters would no longer open its section: the dump shows it.

## Acceptance Criteria

- [x] #1 SYNTHETIC test with the HSBC layout: the first product-cost fact is the product-cost row.
- [x] #2 Every changed fact across the public cost reports is read and justified (below).

## Implementation Notes

Owned paths: `backend/src/pce/extraction/parsers.py` (parse_cost_report only), `backend/tests/test_cost_report_sections.py`.

Rule: the section switches only on the first cell of a short heading-like line. Product also on "instrument
costs" and "third-party product costs"; service also on "ancillary services", and on "cumulative effect" /
"effect of costs" / "impact of costs" (a return line after the table is no product cost or retrocession).
A first version (prose over 80 characters ignored) left the inducements section open and turned HSBC's
service rows and the KB illustration into retrocessions: rejected.

Dump of `parse_cost_report` on the 20 public cost reports (var/specimens + corpus 01-03), main vs branch,
12 Dec. 3 change, every change read on the page:
- HSBC ex-post example: 19 garbage product-cost facts gone (page numbers, "Section 1", the portfolio number,
  "Service costs 21,000.00" and its sub-lines, the return lines on p4). The first product-cost fact is now
  the "Product costs 20,344.08" row (was "Section" = 1). Third-party payments 600 / (600) are retrocession
  rows. The document total 40,744.08 is now `total:service`. "Service costs 21,000.00" itself is no fact
  any more (it was a wrong one).
- KB CZ illustration: custody costs (1/3/5 years) are custody fees instead of product costs or
  retrocessions; embedded instrument costs are product costs instead of retrocessions; the illustrative
  invested amount 1,000,000 is no product cost.
- Postbank cost information: 7 page-header numbers ("921 001 256" next to 3.26) are no product costs.

## Outcome

- **Status**: completed. Ex-post cost reports no longer report service costs, page numbers or invested amounts as the bank's product-cost figure.

## Issues Encountered

16 Dec, held-out gold set (other thread): on the one-page KB cost illustration the new `reported` product-cost
facts (amount "0") hid the finder's "0.00%" rates on the same rows, because `_cross_check` dropped a finder
value equal to any parser value at the spot, rate or amount. Now only a value of the same kind (rate vs
amount) hides it: the 9 rates are back, plus 9 inducement "0.00%" rates that main also hid (mentions, not
counted). Test `test_a_zero_amount_does_not_hide_the_zero_rate_beside_it`.

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/sc-5.29-cost-report-sections | a3262cc | 2026-12-12 | section switch on short headings only, test |
