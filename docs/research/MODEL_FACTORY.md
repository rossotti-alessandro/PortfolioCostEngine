# Model factory: benchmark every extraction pipeline (SC-17.14)

> Lab tool and lab results. Nothing here changes what the app does. Every number is dated and says which
> pipeline produced it. Current headline numbers live in [GOLD_SET.md](GOLD_SET.md) §4 and this file §5.

## 1. Why one more harness

Before this story, four harnesses measured extraction, each with its own scorer and its own idea of "found":

| Harness | What it compares | Scorer | Gap |
|---|---|---|---|
| `pce.evaluation` (SC-9.1, SC-17) | the app vs gold, synthetic + ocrbench, gates, scorecard | protocol (label first, unit-aware) | one strategy at a time, no permutations |
| `data/specimens/strategies` (SC-5.8) | 15 hand-written strategies on ocrbench pages | lab (magnitude, value first) | fixed list, no CIs, no conditions |
| `data/specimens/arena` (SC-5.10) | 10 workflows incl. local LLM reviewer and two-reader ensembles | lab | stored outputs, page bootstrap only |
| `data/specimens/ocrbench` (SC-5.6) | 17 OCR/layout/VLM engines | text-level | engines, not pipelines |

So the same app scored 87-90% in one place and 75.9% in another (§3). The factory replaces none of them:
it reuses their pieces (finder, verify, degraders, protocol scorer, stored hosted answers) behind one grid.

## 2. How it works

A **pipeline** is one choice per stage. Each stage is a registry in
`backend/src/pce/evaluation/factory/steps.py`; adding a step is one function and one dict entry.

| Stage | Choices today | What it decides |
|---|---|---|
| reader | `text` (PDF text layer), `tesseract`, `rapidocr`; `auto` = the app's own choice | how the page becomes positioned text |
| locator | `line` (fee word + number on a line), `finder` (row label, label above, column header, section heading: the parent context), `finder-nocontext` (ablation: own row only), `hosted` (stored hosted-model answers pinned to printed numbers), `production` (the whole app `extract`) | which numbers are fees and what they are called |
| checker | `none`, `rules` (plausibility), `second:<reader>` (a second reader must read the same value at the same spot), `crops` (Tesseract re-reads each value crop), `builtin` (the app's own checks) | which values a person must confirm |
| reviewer | `none`, `hosted-agree` (a second, independent model must agree; its extra figures go to review) | a second opinion from another model |

Rules every step keeps: it may drop a candidate or flag it, never invent or change a number; missing stays
missing. Invalid combinations are named, not scored (`steps.valid`): no text reader on an image copy, the
app pipeline only with its own checks, a second reader must differ from the first, hosted steps only on
clean public pages that have a stored answer.

**Units**: every hand-checked ocrbench page (54 pages, 813 gold figures, about 50 public documents, 4
languages, 15 document families) in 5 conditions made with the realistic benchmark's degraders: `digital`,
`scan` (300 dpi office scan), `photo` (phone photo), `scan_poor` (fax-like), `photo_hard` (dark, angled).
A page is cut from its source only if the source still has the SHA-256 recorded at labelling time.

**Speed**: each page is read once per reader and cached in `var/factory/reads`; every other stage reuses it.

## 3. What the measures mean

| Measure | Plain meaning |
|---|---|
| **Found** | the figure is among the outputs with the right label and the exact value (protocol matcher; the 11 Dec "candidate recall") |
| Value seen | the exact value is somewhere in the outputs, label ignored: what a perfect labeller could reach |
| Lenient | November lab rule: same magnitude, half the label words, value first, any unit: the old "87-90%" |
| **Automatic** | found AND not flagged: enters the total with no person |
| **Wrong accepted** | of accepted figures matched to a gold label, the share with a wrong value: the dangerous error |
| Precision, review share, missing as zero, s/page | as named; missing as zero must be 0 |
| Where lost | each missed figure gets one cause, in pipeline order: not read (the reader never produced the number), read not located (read, but no output carries it), located mislabelled (output has the value with the wrong label), wrong value |

## 4. Statistics

- Intervals: 95%, **resampling documents**, not figures (2,000 bootstrap draws): figures on one page fail together.
- Wrong accepted: Wilson interval (correct at 0%).
- Every pipeline vs the app on the same figures: exact **McNemar** test, **Holm**-corrected across all
  pipelines of a condition, plus the document-bootstrap interval of the difference in points.
- **Dev / held-out**: documents split by SHA-256 of the file name. Winners are picked on dev only and their
  numbers are quoted on held-out, so picking the best of 146 does not flatter the winner.
- Winner rules: *most found*; *safest automatic* = most automatic with wrong accepted ≤ 2% on dev. Each local
  only, and again with hosted steps allowed.

## 5. Results

RESULTS_PLACEHOLDER

## 6. Reproduce

```bash
python3 data/specimens/tools/fetch.py                          # public sources, hash-checked
cd backend && uv sync --extra rapidocr                          # + apt tesseract-ocr eng/ita/deu/fra
mkdir -p ../var/factory/stored/hosted                           # optional: stored hosted answers (public pages)
uv run python -m pce.evaluation.factory                         # ~2 h on 4 cores the first time (OCR), then minutes
uv run python -m pce.evaluation.factory --conditions digital --limit 6   # smoke run
```

Report: `artifacts/factory/<UTC>/report.md`, all rows in `results.json` (git-ignored: labels printed on
third-party pages). The stored hosted answers of 13 Nov 2026 are in the project files
(`accuracy/fee-detection-100/hosted-model-test/vlm_blind.json` and `out_*.json`).

## 7. Adding an approach

1. Write the step in `factory/steps.py` (a reader returns `PageInfo` pages; a locator returns `Fact`s; a
   checker sets `Fact.review`; a reviewer may add review-only facts).
2. Register it (`READERS`, `LOCATORS`, `CHECKERS` or `REVIEWERS`) and add it to `run.grid()`.
3. If it needs something only some pages have (a model's stored output, a licence, a GPU), say so in
   `steps.valid`, so it is skipped with a reason instead of scored as zero.
4. A hosted or external model: stored answers on public pages only, or a call through `pce.egress` with
   `PCE_ALLOW_EXTERNAL_AI` and the organisation's recorded decision (ADR 0004). Never a client page.

## 8. Limits and what is not in the grid yet

- 54 pages: enough to rank and to see large gaps, not to prove error rates below 1% (≈300 error-free
  figures per condition needed). No real Swiss or Italian client statements yet; Ale's 10% gold check open.
- Scans and photos are simulated; hosted answers exist only for clean copies.
- Not yet as steps: the local LLM expert agent (SC-5.24, measured separately by `pce.evaluation.expert_bench`:
  86% of its answers right on hard items, 6 wrong confirmations in 95; it never sees silent misses), layout
  models and VLMs from SC-5.6 (need their stored outputs in `var/ocrbench/out`), the KID gold (89 docs) and
  the 18 SYNTHETIC realistic statements as factory corpora. Follow-up stories in §9.
- Ledger-level "counted" recall (what reaches the total) stays in `pce.evaluation`.

## 9. Follow-ups

FOLLOWUPS_PLACEHOLDER
