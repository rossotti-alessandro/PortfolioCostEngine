---
id: SC-9.13
title: QA tester and LLM judge for every screen in EN and IT
status: "In Progress"
assignee: []
owner: "Verify FeeLens works with LLM-judge QA"
model: "claude-opus-5-5"
progress: 100
branch: "claude/project-thread-ttwhpn"
pr: "https://github.com/rossotti-alessandro/PortfolioCostEngine/pull/142"
created_date: "2026-12-16 17:20"
updated_date: "2026-12-16 18:08"
labels:
  - evaluation
  - ui
dependencies: []
parent_task_id: SC-9
priority: P1
paths_owned:
  - frontend/tests/e2e/qa-tester.spec.ts
  - backend/src/pce/evaluation/qa_judge/**
  - backend/tests/test_qa_judge.py
  - docs/research/QA_JUDGE.md
spec_ref: docs/research/QA_JUDGE.md
rule_refs: [".claude/rules/frontend.md", ".claude/rules/finance.md", ".claude/rules/privacy.md", ".claude/rules/testing.md"]
---

> **One-liner**: A browser tester that runs the whole analyst flow in English and Italian on a desktop and a phone, plus deterministic checks and a language-model judge that scores every functionality against a written rubric, so "does FeeLens work?" has a repeatable, evidenced answer.

## Description

### Context
Ale (2026-12-16): "can we make sure that it is working properly? do we have proper rules? can we use proper llm judge to judge the functionalities as a human inspecting the uiux and the documents and try to perform analysis?". The Playwright specs assert single facts on the seeded demo, the full run (SC-16.3) covers one English desktop path, and neither the gate nor CI runs any browser test. Nobody looks at every screen in Italian or on a phone, nor at the PDF the client receives, against the product rules.

### User Flow Impact
None in the app. Developers and the coordinator get `artifacts/qa/run/report.md`: a score per functionality and configuration, and a ranked list of findings with the screen they come from.

### Performance / Efficiency Impact
Dev tool only. One run: 4 configurations x 11 screens, about 4-6 minutes on 4 cores (four uploads of the 17-file pack). Judge: one model call per functionality (9), or a Claude Code session reading the packets.

### Proposed Approach
1. `frontend/tests/e2e/qa-tester.spec.ts` (runs only with `PCE_QA=1` and a built SC-16.3 pack): new prospect, upload, document page, review, costs, trace, compare, client report, internal, settings, report PDF; records screenshot, visible text, console errors, 5xx responses, sideways scroll, timing per step. Failures are recorded, not fatal, so later screens are still judged.
2. `pce.evaluation.qa_judge.checks`: failed steps, console/server errors, sideways scroll, raw tokens, zero ranges, English left in Italian, headline vs engine total, planted IBAN/account/AHV and margin words in the client report and its PDF.
3. `pce.evaluation.qa_judge.rubric`: 5 common criteria (works, answer first, plain language, language, layout) + per-functionality criteria quoted from CLAUDE.md, finance, privacy and frontend rules; scored 0-4.
4. `python -m pce.evaluation.qa_judge`: packets per functionality, judge `agent` (Claude Code session writes verdicts) or `anthropic` (Messages API, screenshots only, SYNTHETIC pack, through `pce.egress`), report with pass/fail.
5. `docs/research/QA_JUDGE.md`: how to run, the rubric, first run results.

### Risks & Follow-ups
- A language-model judge can be wrong in both directions: deterministic checks carry the hard rules (total, identifiers, zero ranges); the judge's findings are triaged by a person or the fixing thread before they become stories.
- Only one pack (two banks). More packs (other layouts, a scan-only prospect) are follow-ups.

## Acceptance Criteria

- [x] #1 One command pair records all 4 configurations and writes report.md with a score and verdict per functionality; a run on main is in QA_JUDGE.md with its findings.
- [x] #2 Unit tests prove the checks catch a leaked IBAN, a wrong headline, a zero range, English in the Italian UI and a missing client PDF, and that a clean run has no finding.
- [x] #3 The tester never runs in the normal e2e suite or CI (skips without PCE_QA=1); no client data, only the SYNTHETIC pack and public KIDs.

## Implementation Notes

Owned paths as declared, plus `backlog/tasks/sc-9.13*`. Judge mode used on 2026-12-16: `agent` (Claude Opus 5.5 sub-agents in the session, SYNTHETIC pack only). The `anthropic` mode is unit-tested only for its packet; no API key in the cloud session.

## Outcome

- **Status**: completed
- First run on main 71344d9 (2026-12-16): 3 of 9 functionalities pass (home 81, internal 83, settings 85); upload 54, review 60, costs 72, trace 73, compare 58, client report 63 (4 blockers, all the PDF headline vs dashboard total). Headline = engine total in all 4 configurations; no identifier or margin leak. 14 triaged findings in docs/research/QA_JUDGE.md; fixed in SC-8.36 and SC-8.37 (checks: major or blocker 27 -> 8).
- Artifacts: /mnt/project-files/qa-judge-2026-12-16/ (project files, not git).

## Issues Encountered

- The first trace verdict was a judge blocker caused by the tester (it clicked the first row with "%", VAT). Fixed the tester; re-judged. Judge findings become stories only after confirmation on the screenshot.
- Playwright `click` waits for the test timeout by default: a missing control hung a run for 10 minutes. 20 s action timeout.

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/project-thread-ttwhpn | b4468fb | 2026-12-16 | tester run, checks, rubric, judge, tests |
| claude/project-thread-ttwhpn | 81a6370 | 2026-12-16 | failed requests named, React warnings filled, TER row, PDF pages to the judge |
