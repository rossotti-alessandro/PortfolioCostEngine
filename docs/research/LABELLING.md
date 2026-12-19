# Labelling: what kind of fee is each number, and for which product (SC-17.20)

LAB results, 17 December 2026, on PUBLIC pages only. Nothing here changes the app; the winners are follow-up
stories (SC-5.42, SC-5.43, SC-17.21). Code: `backend/src/pce/evaluation/labelling/`.

## 1. Question

On the 77 held-out gold pages (SC-17.18) the app read the right number most of the time but found only about
63% of fee figures: most misses had the right number with the wrong or no label. Ale asked to read the context
around each number (row, column, section, document), test many methods side by side (rules, classifiers,
local models, hybrids), and then to reach 98% with stronger models if needed.

## 2. Method

- **Candidates**: every number printed on the page, from the text layer, with its context pieces: own cell,
  row, text left on the line, column header(s), column band (a header owns the band from its left edge to the
  next header, so left-aligned titles over right-aligned figures and side-by-side product tables resolve),
  label column title, group row above, section heading, page title, lines above.
- **Deciders** (is it a fee): finder rules and fee vocabulary; L2 logistic regression on hashed context
  features; TF-IDF character kNN; multilingual-e5-small embeddings with linear or kNN; means, votes and
  cascades of these; a local Qwen judge that reads the context and returns P(fee) from the first token's
  log-probabilities, run only on numbers the linear decider is unsure about (score 0.2-0.8).
- **Labels**: 15 ways to compose the label from the context pieces; 3 ways to decide rate or amount.
- **Page readers**: a large vision model reads the page image (blind brief, no gold) and lists every fee
  figure as "section > row > column" with the printed value. Each figure is pinned to a printed number; it
  is "sure" only when it pins to exactly one spot, otherwise it goes to review; a figure not printed on the
  page is never accepted. The app can act as second opinion (the factory reviewer).
- **Scoring**: the factory scorer (best one-to-one pairing; the label must share half the gold words; rate is
  compared with rate). Dev half picks, held-out half reports. 95% document bootstrap; Wilson for wrong
  accepted; McNemar for paired differences. A strict label check (words must overlap both ways, snippet
  ignored) is reported beside "found" so long labels cannot game it.

## 3. Gold audit

Independent agents compared every page-reader miss and 60 random app misses with the page image.

- **Morningstar fee report (p2)**: each per-fund cell was labelled twice under two naming schemes
  (148 gold items for 80 printed cells). Fixed in `data/gold` (commit c7d7cb8): held-out gold 637 -> 569.
- **Moneyfarm ex-post report**: the gold is right, but its 24 figures are PDF form fields. The text layer,
  the one-page copy and renders without forms drop them: the app reads an empty table (SC-5.42).
- Everything else the audit flagged was label wording (the reader named the same cell differently).

Caveat: Claude drafted the gold and Claude agents audited it; this can favour Claude readers. Ale's seeded
10% spot check (SC-17.18) is the independent check and is still open.

## 4. Results: page readers (held-out, 37 pages, 569 figures, digital)

| Reader | Found | 95% CI | Shown as sure and right | Sure but wrong |
|---|---|---|---|---|
| App on main (db53d6f) | 63.6% | 51.8-76.3 | 56.1% | 21 of 405 |
| Opus 5.5, page image | 92.1% | 84.7-97.5 | 59.8% | 0 of 356 |
| Fable 5.2, page image | **98.4%** | 96.6-99.7 | 64.7% | 0 of 374 |
| Fable 5.2 + app second opinion | 98.9% | 97.4-100 | 53.1% | 0 of 303 |

- Fable 5.2 saw every gold value (100% value seen); its misses are label wording on a few rows.
- Only about 60% of found figures are "sure": a repeated value ("0", "0.00%") pins to several spots and goes
  to a person. Matching the model's row and column path to one cell (SC-17.21) is the lever for more
  automatic figures.
- A "%" printed once in the column header makes a model's cell a rate (the app's SC-5.31 rule).
- Cost: about 14k tokens and 5-12 s per page with four readers in parallel.
- Reproduce: `uv run python -m pce.evaluation.labelling.hosted opus=<answers.json> fable=<answers.json>`.
  Answers and the audit verdicts: project files `labelling/2026-12-17/`.

**Privacy**: a hosted reader sends page images out. Allowed for public pages only; for client documents it
needs the organisation's recorded decision under ADR 0004 (SC-5.43 is blocked on it).

## 5. Results: local-only route (CPU, 4 cores, 15 GB, no GPU)

Two local routes were measured.

**Local models as judges** (lab grid of 5,897 labeller variants, held-out): the finder alone labels 29.8% of
figures strictly right, the best learned context labeller (embeddings + linear model over row label and
column-band headers) 43.5%, and the average of a linear and a nearest-neighbour labeller 70.8% found with
0 wrong accepted. A Qwen3.5 4B judge on the numbers the labeller is unsure of is right 75% of the time
(linear model 53%). Qwen3-VL as a page reader: see SC-17.19 (4B finds 243/637, well below the app).

**The app itself, engineered by Fable 5.2** (Ale, 17 Dec: no model at runtime; use Fable and Opus as
engineers). Fable subagents read the app's misses on pages it may tune on, wrote generic fixes with a
synthetic test each, and kept a fix only when the tuning score rose with no loss on ocrbench and no new
sure-but-wrong figure. Held-out pages were measured by the coordinator only. Base = main + the open fix PRs.

| Round | Tuned on | Held-out found (569) | Sure-but-wrong | Tune set | Dev half | ocrbench |
|---|---|---|---|---|---|---|
| start | | 387 (68.0%) | 23 | | 504/701 | 764/813 |
| 1 (21 fixes) | gold dev half | 466 (81.9%) | 5 | 76.6% | 654 | 777 |
| 2 (11 fixes) | + tune set, 73 pages | 487 (85.6%) | 3 | 90.2% | 658 | 784 |
| 3 (10 fixes) | + 28 tune pages | 492 (86.5%) | 3 | ~94% | 659 | 786 |

- The tune set (`data/gold/tune/`, 101 public pages, 2,649 figures, drafted by Fable from the page image and
  checked against the text layer) holds issuers that are not in the held-out half; it was built because round
  1 over-fitted the dev half (93% there, 82% held-out). Sources: `data/gold/tune/SOURCES.md`.
- Round 3 also produced a fix set (section titles by font size) that raised the tune set but lowered held-out
  to 82.6%; it was dropped. Choosing between fix sets by their held-out score uses the held-out pages once,
  so the final figure is confirmed on a fresh held-out set (follow-up).
- Gains on tuning pages transfer less each round: half of the remaining held-out misses sit on three pages
  (a per-fund cost grid, a PostFinance cost sheet, a BCF disclosure).
- Gold convention fixes found on the way: a value under an "in %"/"en %" column is a rate ("0,50%"); a space or
  a left quote between digit groups is a thousands mark (`metrics.gold_decimal`).

## 6. Answers to Ale's questions

- **Read the context of each number?** Yes, it is the main lever: column-band headers plus row labels drive the
  best local labellers, and the page readers that win read the whole page image with its sections.
- **Iterate, multi-step, hybrid?** The best route is a cascade: a reader for every figure, pinning to the
  printed number, a second opinion, and a person only for disagreements and ambiguous spots.
- **How was Qwen run?** On this machine only: llama.cpp `llama-server` built from source, GGUF weights from
  Hugging Face, on 127.0.0.1 (no network exposure), 4 CPU threads. Official Qwen3.5 / Qwen3-VL weights;
  abliterated variants only for comparison, as Ale asked. 27B/35B do not fit in 15 GB and stay unmeasured
  (Ale chose not to rent a GPU).
- **Is the model good enough?** See section 5: the local models help as judges on unsure numbers but do not
  reach the page readers. Engineering the app with Fable took it from 68.0% to 86.5% on held-out pages with no
  model at runtime; 98% so far is reached only by a large hosted vision model reading the page (98.4%).

## 7. Follow-ups

| Story | What |
|---|---|
| SC-5.42 | Read values printed in PDF form fields (app reads an empty table today) |
| SC-5.43 | Optional page-image reader with the app as second opinion; blocked on the privacy decision |
| SC-17.21 | Pin model figures to one printed cell so repeated values stop going to review |
| SC-5.44 | The app fixes of rounds 1-3 (extraction), stacked on the open fix PRs |
