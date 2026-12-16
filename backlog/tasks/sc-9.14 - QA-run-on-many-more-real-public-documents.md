---
id: SC-9.14
title: QA run on many more real public documents
status: "Done"
assignee: []
owner: "Verify FeeLens works with LLM-judge QA"
model: "claude-opus-5-5"
progress: 100
branch: "claude/sc-9.14-qa-real-documents"
pr: "https://github.com/rossotti-alessandro/PortfolioCostEngine/pull/147"
created_date: "2026-12-16 19:30"
updated_date: "2026-12-16 20:07"
labels:
  - evaluation
dependencies: [] # stacked on SC-9.13 (extends its tester and judge); merge after it
parent_task_id: SC-9
priority: P1
paths_owned:
  - data/reference/specimen_corpus.csv
  - data/specimens/RESULTS.md
  - frontend/tests/e2e/qa-tester.spec.ts
  - backend/src/pce/evaluation/qa_judge/**
  - backend/tests/test_qa_judge.py
  - docs/research/QA_JUDGE.md
spec_ref: docs/research/QA_JUDGE.md
rule_refs: [".claude/rules/privacy.md", ".claude/rules/extraction.md", ".claude/rules/testing.md"]
---

> **One-liner**: the QA tester and judge run on bundles of real public documents (statements, cost reports, KIDs, CH/IT tariffs, fund reports, term sheets), not only the SYNTHETIC two-bank pack.

## Description

### Context
SC-9.13 judged the app on one SYNTHETIC two-bank pack with 14 public KIDs. Ale (2026-12-16): "Find more and more real documents and test it with more." The public corpus has 399 manifest rows (314 on disk), gold labels for 89 KIDs and 4 statements.

### User Flow Impact
None for users. Analysts get evidence of how the app behaves on many real layouts, and fixes for what breaks.

### Performance / Efficiency Impact
Test-only. The wide browser run takes tens of minutes and runs only when asked.

### Proposed Approach
1. Add new public documents (robots.txt checked, publisher URLs, hashes) to `specimen_corpus.csv`.
2. `evaluate.py` over the whole corpus: crash, document type, review flag, time per file.
3. `qa-tester.spec.ts`: pack folder and configurations from env (`PCE_QA_PACK`, `PCE_QA_CONFIGS`); one detail screen per document; a pack without `expected.json` totals is a real-document bundle.
4. Bundles of real documents per prospect (by country and type); run the tester, the checks and the judge; compare KIDs with `kid_gold` and statements with `statements/gold.json` where labelled.
5. Triage findings into stories; record results in QA_JUDGE.md.

### Risks & Follow-ups
- Only public documents. They contain no client data; sample statements are publishers' fictitious examples.
- Gold labels for the new documents come from the thread "Build complete gold set for benchmarks" (`pce.evaluation.goldset`, planned).

## Acceptance Criteria

- [x] #1 New public documents are in the manifest with URL, hash, robots note.
- [x] #2 The tester runs on real-document bundles without the SYNTHETIC pack's expected totals.
- [x] #3 QA_JUDGE.md records the wide run: per type and per screen, with the findings triaged.

## Implementation Notes

## Outcome

- **Status**: completed
- 19 public documents added (331 on disk). 17 bundles run in EN desktop, 3 in IT phone; judge sub-agents compared 55 documents with their PDFs.
- KIDs: type 155/155, 81 gold KIDs 0 wrong/0 missed. Statements: type 2/10, holdings read on 2 of 7 gold layouts. Cost reports type 13/26, price lists 61/72.
- Judge: 5 blockers (amount parsing, fee currency, insurance wrapper costs on fund ISIN, term-sheet one-off as ongoing, distributor brokerage as KID transaction cost), 58 majors. Ten fix stories proposed in QA_JUDGE.md for the coordinator to order.

## Issues Encountered

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/sc-9.14-qa-real-documents | 5ef73f0 | 2026-12-16 | feat(evaluation): add 19 public documents to the corpus (SC- |
| claude/sc-9.14-qa-real-documents | 62383a7 | 2026-12-16 | feat(evaluation): QA tester and judge run on real bundles (S |
| claude/sc-9.14-qa-real-documents | 187d058 | 2026-12-16 | fix(evaluation): judge reads upload refusals and real prose  |
| claude/sc-9.14-qa-real-documents | 7d0a0c9 | 2026-12-16 | docs(evaluation): wide QA run on 331 real documents (SC-9.14 |
