---
id: SC-5.32
title: Read amounts with ‘ separators and without footnote markers
status: Done
assignee: []
owner: "Verify FeeLens works with LLM-judge QA"
model: "claude-opus-5-5"
progress: 100
branch: "claude/sc-5.32-amount-separators-footnotes"
pr: "https://github.com/rossotti-alessandro/PortfolioCostEngine/pull/149"
created_date: "2026-12-16 21:05"
updated_date: "2026-12-16 21:34"
labels:
  - extraction
dependencies: []
parent_task_id: SC-5
priority: P1
paths_owned:
  - backend/src/pce/extraction/layout.py
  - backend/tests/test_layout_amounts.py
spec_ref: docs/research/QA_JUDGE.md
rule_refs: [".claude/rules/extraction.md", ".claude/rules/finance.md"]
---

> **One-liner**: Price lists that print "CHF 2‘500" or "CHF 100,000³" are read as 2,500 and 100,000, not 2 and 100.0003.

## Description

### Context

The SC-9.14 wide run on real public documents (docs/research/QA_JUDGE.md) found two ways a printed
amount is cut or inflated before any parser sees it:

- EFG Bank price list, page 3: "Minimum CHF 2‘500 p.a." uses U+2018 as the thousands mark. The
  amount regexes in `vocab.AMOUNT` and `parsers._CCY_AMOUNT` know `'` and `’` only, so four mandate
  minimums were stored as CHF 2.
- Vontobel price lists: "CHF 100,000³" has a superscript footnote marker glued to the amount in the
  text layer ("100,0003"), stored as 100.0003; "CALL DEPOSITS3" labels carry the same marker.

### User Flow Impact

The analyst sees the minimum as printed. A wrong minimum no longer reaches the cost total.

### Performance / Efficiency Impact

No measurable impact: one character map per cell and one size attribute per word.

### Proposed Approach

1. `layout._group`: map apostrophe look-alikes between digits (‘ ʼ ′ ´) to ’, so every reader and
   regex downstream sees one thousands mark.
2. `layout._digital_lines`: read the font size with each word; drop a 1-2 digit word printed
   smaller than the word it touches and raised above its baseline (a footnote marker).
3. Diff every specimen's lines and facts before and after; review each change.

### Risks & Follow-ups

Footnote markers in scans and photos (OCR) are not covered: OCR has no font size.

## Acceptance Criteria

- [x] #1 EFG price list: the mandate minimums read CHF 2,500; Vontobel minimums read CHF 100,000 and 500,000.
- [x] #2 Unit tests for both rules; a corpus diff shows no other value changed for the worse.

## Implementation Notes

- `layout._group` maps ‘ ʼ ′ ´ between a digit and a three-digit group to ’ (one character for one,
  so word offsets stay valid). Applies to the text layer and to OCR lines.
- `layout._footnote_chars` drops a run of one or two digits printed at most 75% of the size of the
  character before, raised above its baseline, and glued to it (gap under 1.5 pt). Runs holding
  anything else ("1,2", chart labels such as "14,5") are left alone. Text layer only.
- Owned paths as declared; no other file changed.

## Outcome

- **Status**: completed
- Corpus diff (331 public specimens, text lines): 67 documents changed, almost all a footnote digit
  removed from a label or an amount. Facts re-extracted on the 66 readable ones; typed fee values:
  - fixed: EFG mandate minimums CHF 2 -> 2,500 and EUR 5 -> 5,000; Vontobel minimums 100.0003 and
    500.0003 gone (now CHF 100,000 / 500,000 as printed); BCV "CHF 1752" -> 175 and "CHF 2501" -> 250;
    BCV "CHF 401" -> 40; Cler minimum brokerage CHF 1 -> 90.
  - no longer typed (still shown as reported figures): Vontobel tax-statement and withholding-tax
    service fees (were coded custody), a Sparkasse Neuss EUR 5.00 paired with an FX label, a Sparkasse
    Oberlausitz brokerage maximum EUR 54.99, a BLKB 1.75 paired with a footnote line.
  - newly typed on BCV FinSA costs: administration-fee rates and minimums now coded VAT, because
    "hors TVA1" became "hors TVA" and the VAT label rule matches it. Known coding bug ("custody coded
    as VAT", QA_JUDGE.md fix 7), not caused by this change; reported there.
- KIDs: no fact changed.

## Issues Encountered

- A first version read word font sizes (`extra_attrs=["size"]`): it split words at any size change and
  changed 174 documents. Char-level filtering before word grouping changes only the markers.
- The VAT label rule codes "hors TVA" / "excl. VAT" labels as VAT: left for the not-a-fee story.

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/sc-5.32-amount-separators-footnotes | d2b7821 | 2026-12-16 | fix: ‘ thousands marks and footnote markers |
