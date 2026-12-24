---
description: Testing tiers and the change loop.
paths:
  - "backend/**"
  - "frontend/**"
---

# Testing

## Change loop (every bug fix and feature)

PINPOINT (reproduce, exact file + line) → TEST FIRST (it must fail) → FIX (minimal) → RETEST (passes) →
REGRESSION (module suite green) → COMMIT (conventional, "why" in the body) → update the story.

## Tiers

| Tier | Where | Runs | Rule |
|---|---|---|---|
| Unit and integration | `backend/tests/test_*.py` (flat), `frontend/src/**/*.test.ts` | changed files on push, all in CI | pure logic or real parsers on synthetic fixtures; no network; mark `@pytest.mark.ocr` / `docling` when they need those engines |
| Evaluation | `backend/tests/evaluation`, `python -m pce.evaluation.*` | on demand + before release | golden corpus, per-field exact match, bbox correctness, abstention; writes `artifacts/eval/<ISO-ts>/report.md` |
| E2E | `frontend/tests/e2e` (Playwright) | CI (full gate) | upload → review → costs → report on the seeded synthetic prospect; specs needing a local pack skip themselves |
| QA judge | `frontend/tests/e2e/qa-tester.spec.ts` + `python -m pce.evaluation.qa_judge` | see below | every screen in EN and IT, desktop and phone, and the client PDF, judged against the product rules ([QA_JUDGE.md](../../docs/research/QA_JUDGE.md)) |

## QA judge (SC-9.13)

- **Checks** (`--judge none`, 3 min): on every PR that changes a page, a client output (report, PDF,
  letters) or the cost engine. Paste the count of major/blocker findings before and after in the PR; a new
  one blocks the merge.
- **Judge** (`--judge agent` or `anthropic`): before a release, a pilot build or a demo, and after a
  redesign. Paste the score table. SYNTHETIC pack and public documents only (ADR 0004).
- A judge finding is an opinion: it becomes a story only after a person or the fixing thread confirms it
  on the screenshot. Checks are proof.

## Accuracy claims (SC-17.37)

- **An accuracy number counts only on pages the reader was never changed for.** Quote the first read of a fresh
  set; label anything else "tuning pages".
- **A fresh set is run once per frozen version, totals only.** Nobody opens its misses before the last frozen
  version has run. Then it joins the tuning pages and the next claim needs a new set.
- Give the count and the 95% interval over **documents**, not figures: one table can hold a third of a set.
- Report found, wrong and the share of accepted figures that are right, per document type. Client statements
  always get their own line. Never average holdings and fees into one score.
- Compare a change with the older version on the same pages and labels, and say how many documents got worse.
- Lab results, SYNTHETIC documents and hosted models are named as such next to the number.
- Labels drafted by a model stay "not checked by a person" until someone has reviewed them.


## Writing tests

- The suite runs in parallel, whole files per worker (`pytest -n auto --dist loadfile`). A test may rely on
  earlier tests in its own file, never on another file; use a firm and a client code of your own.
- Keep one test under 10 s: seed the demo once per file.
- Fixtures are synthetic, generated in code where possible (see `backend/tests/conftest.py`), and marked SYNTHETIC.
- Property tests (Hypothesis) for invariants: totals reconcile, no double counting, re-import is idempotent,
  missing never becomes zero.
- Never skip or delete a failing test to get green. File a story with the failure instead.
