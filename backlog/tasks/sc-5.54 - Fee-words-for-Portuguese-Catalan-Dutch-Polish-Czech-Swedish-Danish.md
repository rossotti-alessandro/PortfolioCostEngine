---
id: SC-5.54
title: Fee words for Portuguese, Catalan, Dutch, Polish, Czech, Swedish, Danish
status: "Done"
assignee: []
owner: "Fix fee type and product labelling"
model: "claude-opus-5-5"
progress: 100
branch: "claude/sc-5.54-new-language-fee-words"
pr: "https://github.com/rossotti-alessandro/PortfolioCostEngine/pull/187"
created_date: "2026-12-23 15:30"
updated_date: "2026-12-23 15:31"
labels:
  - extraction
dependencies: [SC-5.53]
parent_task_id: SC-5
priority: P1
paths_owned:
  - backend/src/pce/extraction/finder.py
  - backend/src/pce/extraction/numbers.py
  - backend/src/pce/extraction/vocab.py
  - backend/tests/**
  - data/gold/tune/**
spec_ref: docs/research/LABELLING.md
rule_refs: [".claude/rules/extraction.md", ".claude/rules/finance.md"]
---

> **One-liner**: the finder knows fee words, local currency signs and document-type keywords in Portuguese, Catalan, Spanish, Dutch, Polish, Czech, Swedish and Danish; measured once on a fresh set of 37 public pages in those languages.

## Description

### Context
On fresh set h8 (SC-5.53) seven pages in Portuguese, Polish and Swedish read zero figures: the finder had no fee word in
those languages. Ale (20 Dec, card): add the new languages. Two Opus 5.5 engineers, one per language group.

### User Flow Impact
Documents from banks in Portugal, Spain/Andorra, the Netherlands/Belgium, Poland, Czechia, Sweden and Denmark now yield fees.

### Performance / Efficiency Impact
No measurable impact.

### Proposed Approach
1. Fee words per language (comissão, comissió, tarief, bewaarloon, opłata, prowizja, poplatek, avgift, courtage, gebyr...), written from banking vocabulary, not copied from pages; per-language blocks in vocab.py.
2. "% sobre / % van" column titles as the rate unit; "ISIN nacional/internacional" rows are no position.
3. Return, after-cost and example-investment vetoes in PL/CS/SV/DA; amounts 1900-2100 with decimals are money.
4. "zł" and "Kč" set PLN/CZK; "kr." counts as money with currency left empty (SEK/DKK/NOK ambiguous).
5. Document-type keywords for price lists, cost information and PRIIPs headings in PL/CS/SV/DA.

### Risks & Follow-ups
- es/ca/pt/nl cost-report keywords were reverted: the cost-report parser mislabels a Dutch total; fix the parser first.
- Danish price books and Polish cost tables without a header on the page remain weak on the fresh set.
- Czech "výnos" veto also hits "income" wording (one figure).

## Acceptance Criteria

- [x] #1 tuning pages found up, sure-but-wrong down, gold dev half and ocrbench not lower, no page worse
- [x] #2 fresh set in the new languages measured once, before vs after

## Implementation Notes

Based on main after #186. Fresh set h9 (thread "Expand real-document tests and benchmarks", 37 pages, 17 new issuers,
1,444 figures, PT/CA/PL/CS/DA/SV/NL, gold drafted by Opus 5.5 only); engineers never saw it.

## Outcome

- **Status**: completed

| Set (digital, table model on, found / sure-but-wrong) | Before (main) | After |
|---|---|---|
| Tuning pages, linker off (371, 11,739) | 11,068 (49) | 11,374 (38) |
| Gold dev half (701) | 689 (1) | 689 (1) |
| ocrbench (813) | 802 (0) | 802 (0) |
| Fresh h9, linker on (37 pages, 1,444) | 35.6% (2) | 73.0% (1) |

h9 by language before -> after: pt 0 -> 103/105, cs 0 -> 60/71, pl 118 -> 415/557, ca 128 -> 165/185, nl 21 -> 33/39,
sv 10 -> 20/27, da 237 -> 258/460. No page worse on tuning, gold dev or ocrbench.

## Issues Encountered

None beyond the reverted keywords.

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/sc-5.54-new-language-fee-words | f71e63a | 2026-12-20 | fresh set h8 joins the tuning pages |
| claude/sc-5.54-new-language-fee-words | cbfc9e9 | 2026-12-23 | PT/CA/NL/ES fee words |
| claude/sc-5.54-new-language-fee-words | b976aa6 | 2026-12-23 | PL/CS/SV/DA fee words and currencies |
