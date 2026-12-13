---
id: SC-5.28
title: Price-list rows do not inherit a fee heading across sections
status: "Done"
assignee: []
owner: "Raise FeeLens result quality for pilot"
model: "claude-opus-5-5"
progress: 100
branch: "claude/sc-5.28-price-list-section-close"
pr: ""
created_date: "2026-12-12 21:50"
updated_date: "2026-12-12 21:38"
labels:
  - extraction
dependencies: []
parent_task_id: SC-5
priority: P1
paths_owned:
  - backend/src/pce/extraction/parsers.py
  - backend/tests/test_tariff*.py
spec_ref: docs/research/FEE_TAXONOMY.md
rule_refs: [".claude/rules/extraction.md", ".claude/rules/finance.md"]
---

> **One-liner**: A commission row under an unrelated all-caps heading kept the custody section of an earlier page, so BNL's 0.5% "compenso titoli" commission became an accepted custody rate.

## Description

### Context
ocrbench re-check of 12 Dec (SC-17.15): of the 4 wrong figures left among counted fees, one is real.
`parse_tariff` opens a section on a fee heading ("DIRITTI DI CUSTODIA ...") and keeps it until the next fee
heading; headings with no fee word ("COMPENSO TITOLI", "ACCREDITO CEDOLE") do not close it. A row whose
label says "commission" then takes the old section's code: `rule:CUSTODY_FEE:rate 0.500` on BNL page 2.

### User Flow Impact
A wrong custody rate could be applied to the client's holdings when the tariff is used for an estimate.

### Performance / Efficiency Impact
No measurable impact.

### Proposed Approach
1. An all-caps heading without a fee word closes the open section (mixed-case sub-headings still keep it).
2. Dump every price list's rule facts before and after; read each change.

### Risks & Follow-ups
Other tariffs may rely on an all-caps sub-heading keeping the section: the dump shows them.

## Acceptance Criteria

- [x] #1 BNL page 2 commission is no custody rate (test_extraction_correctness, SYNTHETIC page with the same layout).
- [x] #2 Every other changed rule fact across the public price lists is read and justified (below).

## Implementation Notes

Test lives in `backend/tests/test_extraction_correctness.py` (the tariff misread pins), not a new file.

Rule: after a fee heading has had rows, an all-caps heading with no fee word and no digit closes it for
rows that only say "fee/commission" and for minimums (unless a rate row of the section came after it).
Right under the fee heading an all-caps line is a table header ("ASSETS UNDER MANAGEMENT") and changes
nothing. Three narrower versions were tried; the first two also dropped real tier rows (Julius Baer,
GLKB all-in fee, Vontobel tiers) and were rejected.

Dump of every rule fact on 90 public price lists (var/specimens + corpus 05/06), main vs this branch,
12 Dec: 7 lists change, every change read on the page:
- Removed, wrong code (good): BNL p2 "compenso titoli" 0.5% as custody; Sella x2 FX commissions
  ("Commissione valutaria") as custody/management (5 facts); BNPP p18 guarantee commission 1.5% and its
  minimums 5,000/750 as discretionary management; Oddo "Commission de caution" as custody; Vontobel
  options "Fees 1.50%" as custody (x2) and equities/funds minimums 120/200 as custody (x3); Piemonte
  "Conferimento minimo iniziale" 25,000 (a minimum investment) as a management minimum.
- Removed, right code (loss): Vontobel p13 "Minimum per quarter CHF 750" of the qualified-custodian
  custody table (its heading is longer than the heading limit, so it only had the custody code by
  inheritance from page 11).
- Renumbered alternatives only: Oddo.

## Outcome

- **Status**: completed. 16 wrongly typed price-list figures no longer enter the tariff as custody or management rates; one right custody minimum lost (noted).

## Issues Encountered

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/sc-5.28-price-list-section-close | 9c9d9c1 | 2026-12-12 | close fee sections at unrelated all-caps headings, test |
