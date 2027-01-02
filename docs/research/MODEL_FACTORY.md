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

Run of **2026-12-11 13:52 UTC**, commit `e5e70f0` + scorer fixes on branch `claude/project-thread-kfmrxt`,
LAB. 54 pages, 813 gold figures per condition, 146 pipelines, 11,178 pipeline-page runs, 4 CPU cores.
Report: `artifacts/factory/20261211T135228Z/report.md` (local). Held-out = the 29 documents never used to
pick a winner. Brackets: 95% document-bootstrap intervals.

### 5.1 Found (right label and value), the app vs the best local pipeline vs a second model

| Condition | App today | Best local: finder on the best reader | Paired gain vs app | App + hosted model must agree | Tesseract instead of RapidOCR |
|---|---|---|---|---|---|
| Clean PDF | 90.7% [86–94] | 94.8% [91–97], held-out 95.2% | +4.2 pts [0.8, 8.6] * | 98.5% [97–99], held-out 98.4% | 69.9% |
| Office scan | 91.1% | 93.8% [90–97], held-out 94.7% | +2.7 [0.9, 4.4] * | n/a (no stored answers) | 66.1% |
| Phone photo | 90.9% | 93.1% [89–96], held-out 93.5% | +2.2 [0.7, 3.5] * | n/a | 65.4% |
| Fax-like scan | 81.4% | 84.5% [78–89], held-out 88.9% | +3.1 [0.5, 6.1] * | n/a | 26.4% |
| Dark, angled photo | 82.8% | 86.0% [79–91], held-out 88.7% | +3.2 [0.7, 6.6] * | n/a | 31.0% |

\* exact McNemar, Holm-corrected over all pipelines of the condition, p < 0.001. Best reader = PDF text layer
on clean copies, RapidOCR on images (RapidOCR on clean renders scores the same, 94.7%).

### 5.2 What each step is worth (why the winner wins)

- **Reader is the biggest lever.** Tesseract loses 21 to 55 points against RapidOCR on the same copies. The
  Docker image and default install have Tesseract only (SC-5.26, P0).
- **Parent/child context is essential.** The finder without column header and section heading finds 47.8%
  on clean pages instead of 94.8% (−47 pts); the plain "fee word + number on a line" rule finds 49.3%.
- **The app's type parsers help on KIDs, fund reports and statements, and cost 2–4 points elsewhere**:
  on custody tariffs, cost disclosures and annual cost reports the app relabels or replaces figures its own
  finder had right ("located mislabelled" 50 vs 24 on clean pages). Route per document type (SC-5.27).
- **Checkers trade automatic for safety.** Wrong accepted is already low with best pairing (0.9% for the
  finder on clean pages); a second reader (RapidOCR) or plausibility rules flag 6–12% for a person. Tesseract
  as second reader or Tesseract crops flag 25–56% on photos (it misreads more than the first reader). The
  app's own checks flag 96% of figures on dark photos (automatic 3%).
- **A second model as reviewer is the strongest single addition**: finder or app + hosted model must agree
  → 98.5% found, accepted precision 97–98%, wrong accepted 0.6–0.7%. As the *primary* reader the hosted model
  finds 97.0% but pins 0.7% of its accepted figures to the wrong spot. Public pages only until Ale and Safe
  Capital decide (ADR 0004).
- **Accepted precision is the real limit on "automatic"**: locally 81–88% of what is accepted is a gold
  figure; the rest are numbers that are not fees (band limits, example amounts). So no local pipeline passes
  the safe-automatic rule (wrong accepted ≤5% at the 95% bound AND accepted precision ≥95%) in any
  condition; with the hosted reviewer one does on clean pages (90.1% automatic held-out). This is why the
  app does not count finder figures without a person, and the lever to change it.
- **Misreads are rare on clean pages**: 0.4–0.6% of accepted figures carry a wrong number at their own spot;
  most "wrong values" are a missed figure paired with a look-alike row.
- **Missing as zero**: 0 on clean, scan, photo and fax-like copies; 2 per pipeline on dark photos.

### 5.3 Why older numbers differ (same facts, three pairing rules)

| App on clean pages | Best pairing (factory) | Protocol greedy (scorecard) | Lenient (Nov lab) |
|---|---|---|---|
| Found | 90.7% | 82.8% | 91.1% |

The greedy rule is order-dependent: on price lists with many "Minimum" rows an earlier gold figure takes the
fact a later one needed, and fund expense tables print fees as debits. Single pages here; the scorecard's
75.9% is on whole documents. SC-17.15 moves the scorecard to best pairing.

### 5.4 Per document family (clean copies, found)

Finder alone wins on custody tariffs (99% vs app 92%, n=161), cost disclosures (97 vs 92%, n=92), annual
cost reports (89 vs 69%, n=71) and price lists (94 vs 92%, n=282). The app wins or ties on KIDs (92%, n=91),
fund reports (96%, n=24), portfolio statements (100%, n=9), mandates and termsheets. On fax-like and dark
copies KIDs fall to 67–71%: the weakest spot after the reader.

### 5.5 Held-out gold pages (SC-17.18, 2026-12-16): the parsers do not generalise yet

Same harness on the 77 held-out gold pages (`--corpus gold`, 1,338 figures, every document family, no
parser was tuned on these documents; run `20261216T203313Z`, branch `claude/project-thread-sptync`). The app's
own pipeline, all documents, 95% document-bootstrap intervals:

| Condition | Found (label + value) | Value seen anywhere | Automatic | Wrong accepted | Misread at the gold spot |
|---|---|---|---|---|---|
| digital | 61.4% [50–73] | 84.8% | 54.0% | 7.7% [6–10] | 0.5% |
| office scan | 64.6% [52–77] | 87.1% | 49.1% | 9.0% | – |
| phone photo | 64.7% [53–78] | 86.8% | 25.0% | 5.1% | – |
| fax-like scan | 51.1% [40–63] | 80.3% | 32.4% | 10.7% | – |
| dark photo | 53.5% [41–67] | 80.5% | 2.4% | 5.9% | – |

On the tuned ocrbench pages the same pipeline finds 90.7–93.2% on clean copies (§5.1). The gap of about 30
points is the honest size of the over-fit. Where the clean figures are lost: 821 correct, 278 read and
located but given another label, 112 read but not located, 71 matched to a look-alike cell with another
value, 56 not read. So most losses are labelling, not reading: the value is in the output for 85% of the
figures, and true misreads at the gold figure's own spot are 0.5%. Two caveats lower the numbers a little:
the drafted labels name row and column in full (long labels make the half-the-words rule stricter), and
"wrong accepted" on dense matrices (KB illustration, Morningstar, Allianz RIY tables) is mostly a sibling
cell paired by label, not a wrong reading.

Per family, clean copies, app vs best local pipeline: tariffs CH 72% (finder on RapidOCR 79%), IT 70%
(75%), EU 90% (94%); cost disclosures 69% (73%); SP KIDs 86% (90%); ex-post reports 22% (27%);
insurance KIDs 27%; mandates 23% (13 figures); statements, term sheets and trade advice 100% on 9, 2 and 1
figures. Ex-post reports and insurance KIDs are the weakest families; the finder on RapidOCR is the best
local pipeline in every condition, as on ocrbench, and no local pipeline is safe-automatic.

### 5.6 Re-run after SC-5.27, SC-5.28 and SC-5.29 (2026-12-12, LAB)

Same 54 pages, caches and scorer; only the app's own facts recomputed. The baseline re-run at `d3c951c`
reproduced 11 Dec exactly. App found (best pairing), before -> after, document-bootstrap 95% interval of the
paired difference: clean 90.7 -> 92.5% [+0.1, +4.1], scan 91.1 -> 92.1% [0.0, +2.3], photo 90.9 -> 91.6%
[0.0, +1.6], fax-like 81.4 -> 83.4% [+0.1, +4.1], dark photo 82.8 -> 84.4% [+0.1, +3.5]. Held-out clean
90.1 -> 92.3%. No document got worse in any condition. Greedy (scorecard) clean 82.8 -> 85.7%. Wrong
accepted unchanged (clean 10 figures, 1.5%); on the photo copy of the Vontobel price list one more look-alike
minimum is matched (0 -> 1), on its fax-like copy two fewer (2 -> 0). Clean gains by family: annual cost
reports 49 -> 56 of 71, custody tariffs 148 -> 153 of 161, price lists 259 -> 262 of 282. Finder alone still
leads on clean pages (94.8%): the rest of the gap is cost reports and price-list labels the parsers do not
read.

### 5.7 Re-run after SC-17.17 and SC-5.30 (2026-12-13, LAB)

On top of SC-5.27/28/29 (§5.6, PR #139). SC-17.17 is a definition change (the factory now counts the
app's `reported` ex-post figures and a price list's second rates, like the protocol): clean 92.5 -> 93.2%,
scan 92.1 -> 92.6%, photo 91.6 -> 92.0%, fax-like 83.4%, dark photo 84.4 -> 84.5%. SC-5.30 (a rate whose "%"
the OCR lost or split, fresh OCR in the app pipeline): fax-like 83.4 -> 84.0% [0.0, +1.6], other copies
unchanged, wrong accepted unchanged.

All of 12-13 Dec against the 12 Dec baseline (app found, paired document-bootstrap 95% interval): clean
90.7 -> 93.2% [+0.5, +5.5] (held-out 90.1 -> 92.7%), scan 91.1 -> 92.6% [+0.1, +3.1], photo 90.9 -> 92.0%
[+0.1, +2.2], fax-like 81.4 -> 84.0% [+0.7, +4.8], dark photo 82.8 -> 84.5% [+0.1, +3.9]. No document worse
in any copy type. Wrong accepted: clean 10 (649 -> 665 accepted), fax-like 11 -> 9, photo 2 -> 3.

### 5.8 Local open-weight vision models (SC-17.19, 2026-12-17)

Three Qwen3-VL models (Apache-2.0) run on this machine with llama.cpp (`llama-server` bound to 127.0.0.1,
CPU only, 4 cores, Q4_K_M/Q8_0 GGUF weights): 2B, 4B, and a community "abliterated" 4B (refusals removed).
`pce.evaluation.factory.local_vlm` renders each page at 120 dpi and asks for "label | value" lines; the
prompt's two example lines were tuned on three dev-half gold pages only. The answers are stored per unit and
pinned to printed numbers like the hosted answers (`local:<model>` locator, `local:<model>-agree` reviewer
on the app). Held-out half of the gold pages, digital copies, 637 figures, 37 documents (run
`20261217T062721Z`; app = main `db53d6f`):

| | Found alone | App or model (paired) | App + model as reviewer: found | automatic | wrong accepted | Median / p90 s per page | Peak RAM |
|---|---|---|---|---|---|---|---|
| App alone | 366 (57.5%) | – | – | 50.7% | 7.7% | 1.8 | – |
| Qwen3-VL 4B | 243 | 428 (+62) | 65.9% [52–84] | 31.9% | 2.9% | 119 / 317 | ~13 GB |
| Qwen3-VL 4B abliterated | 218 | 417 (+51) | 64.2%* | 31.4%* | 7.8%* | 123 / 283 | ~13 GB |
| Qwen3-VL 2B | 134 | 391 (+25) | 60.9%* | 22.1%* | 1.4%* | 75 / 142 | ~13 GB |

\* all documents the model was run on (the 4B variants also on 10 dev documents), not held-out only.

What it means:

- Alone, no local model beats the app: they read the value of 77% (4B) of the figures but give a shorter or
  different label, and the page's own text layer is more exact than a 4-bit vision model.
- As a reviewer the 4B is useful: the app keeps its figures and the model offers the ones it missed for a
  person to confirm, so 62 more held-out figures are found (+8.4 points, paired +9.3 [5–14] on all its
  documents) and wrong accepted falls from 7.7% to 2.9%, because a figure the model does not confirm goes to
  review. The price is review work: automatic falls from 51% to 32%.
- It helps most where the app is weakest: insurance KIDs 46 -> 87%, Italian tariffs 70 -> 93%, ex-post
  reports 22 -> 32% (the flatex table printed as an image, which the app cannot read, gives 6 of 12).
- The abliterated 4B is not better: 25 fewer figures than the official 4B and more wrong accepted. Removing
  refusals does not help reading tables; use the official weights.
- The 2B is about twice as fast and much weaker; the 4B is the smallest useful size.
- Cost: about 2 minutes per page on 4 CPU cores (up to 11 minutes on the densest report), ~13 GB peak
  resident memory with a 6k context. A 20-page prospect takes about 40 minutes per core set, so on a pilot
  host it must run in the background, or on a GPU, or only on pages the app flags.
- Not yet run: degraded copies (scan, photo), the remaining dev pages, larger models (Qwen3-VL 8B needs ~16 GB
  RAM and about twice the time on CPU).

### 5.9 Claude models through the provider layer (SC-21.2, 2026-12-17)

Any model now runs through `pce.ai.providers` (local OpenAI-compatible server, Claude, Gemini) and lands in
the grid as `api:<model>` (hosted) or `local:<model>` steps. First use: the answers Claude Fable 5.2 and Opus
5.5 gave on the 37 held-out public gold pages in the labelling lab (SC-17.20, read from 180 dpi page images by
Claude sessions, blind brief), imported with `model_run --import`. Same pinning to printed numbers as every
model row. Held-out digital, 637 figures, 37 documents (run `20261217T161132Z`, app = this branch on main
`beeb85a`):

| Pipeline | Found | Automatic | Wrong accepted (of accepted) |
|---|---|---|---|
| App alone | 57.5% | 50.7% | 27 of 405 |
| Fable 5.2 as locator (text › api › rules) | 83.2% | 56.2% | 0 of 369 |
| Opus 5.5 as locator | 78.5% | 53.2% | 0 of 354 |
| App + Fable 5.2 as reviewer | 78.2% | 46.8% | 0 of 331 |
| App + Opus 5.5 as reviewer | 77.7% | 45.2% | 0 of 315 |

What it means: on public pages the Claude models find about 20-26 points more than the app, with no wrong
value accepted; about a third of their figures still go to review because a repeated value pins to more than
one printed place. These rows are a ceiling and a teacher signal, not a runtime option: hosted models are
refused for client documents (ADR 0004; Ale, 17 Dec 2026). The lab's 98.4% for Fable uses its own label
metric and corrected gold (SC-17.20), not this factory's pairing; compare rows inside one report only.

### 5.10 Router: a second model only on hard documents (SC-21.3, 2026-12-17)

`pce.ai.router.route()` keeps the app's read (reader) and rules (checker) for every document and adds a
reviewer model only when the document is hard. Factory reviewer `routed:<model>`. Held-out digital, same 37
documents and 637 figures as §5.9 (run `20261217T162433Z`):

| Pipeline | Found | Automatic | Wrong accepted | To review | Documents reviewed |
|---|---|---|---|---|---|
| App alone | 57.5% | 50.7% | 27 of 405 | 57 | 0 |
| App + Fable 5.2 on every document | 78.2% | 46.8% | 0 of 331 | 300 | 37 |
| App + Fable 5.2, routed | 74.9% | 46.8% | 0 of 332 | 276 | 23 |
| App + Opus 5.5, routed | 74.7% | 45.5% | 0 of 322 | 279 | 23 |

What it means:

- The read's own warning signs are not enough. With only those (OCR pages, low OCR confidence, a quarter of
  the values already in review, nothing read, unknown type), the router escalated 5 of 37 documents: found
  62.8%, and all 27 wrongly accepted values stayed. 23 of them sit in two ex-post cost reports the app reads
  with full confidence and wrongly (wide multi-column tables).
- Adding the document type (cost reports and price lists always reviewed) keeps 0 wrong accepted and most of
  the gain with a reviewer on 23 of 37 documents (~40% less model time). Caveat: this type rule was chosen
  after seeing these held-out pages (the earlier §5.8 local-model run pointed at the same types, but on fewer
  pages), so 74.9% is optimistic until it holds on new pages.
- Runtime: the reviewer must be a local model for client documents (Qwen3-VL 4B in §5.8, about 2 minutes per
  page on a CPU); the Claude rows show how much a strong reviewer can add, not what the app does today.

## 6. Reproduce

```bash
python3 data/specimens/tools/fetch.py                          # public sources, hash-checked
cd backend && uv sync --extra rapidocr                          # + apt tesseract-ocr eng/ita/deu/fra
mkdir -p ../var/factory/stored/hosted                           # optional: stored hosted answers (public pages)
uv run python -m pce.evaluation.factory                         # ~2 h on 4 cores the first time (OCR), then minutes
uv run python -m pce.evaluation.factory --conditions digital --limit 6   # smoke run
uv run python -m pce.evaluation.factory --corpus gold           # held-out gold pages (SC-17.18); all = both sets
# local vision model (SC-17.19): llama-server -m <model>.gguf --mmproj <mmproj>.gguf --host 127.0.0.1 --port 8091
uv run python -m pce.evaluation.factory.local_vlm --model qwen3-vl-4b --corpus gold --split heldout
# any provider (SC-21.2), public pages only: answers go to stored/api/<model> (hosted) or stored/local/<model>
uv run python -m pce.evaluation.factory.model_run --provider anthropic:claude-fable-5-2 --corpus gold --split heldout
uv run python -m pce.evaluation.factory.model_run --import fable52_answers.json --model claude-fable-5-2 --corpus gold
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
- Local vision models (§5.8) run on clean copies only so far, and their seconds per page are not in the
  report's s/page column (the answers are stored).
- Not yet as steps: the local LLM expert agent (SC-5.24, measured separately by `pce.evaluation.expert_bench`:
  86% of its answers right on hard items, 6 wrong confirmations in 95; it never sees silent misses), layout
  models and VLMs from SC-5.6 (need their stored outputs in `var/ocrbench/out`), the KID gold (89 docs) and
  the 18 SYNTHETIC realistic statements as factory corpora. Follow-up stories in §9.
- Ledger-level "counted" recall (what reaches the total) stays in `pce.evaluation`.

## 9. Follow-ups

- SC-5.26 (P0) Ship RapidOCR in the Docker image and default install.
- SC-5.27 (P1) Route fee finding by document type; the finder's labels on price lists and cost reports.
- SC-17.15 (P1) Scorecard pairs gold by best matching and compares fee sizes.
- SC-17.16 (P2) Factory: local LLM reviewer step, KID gold and SYNTHETIC statements as corpora, stored
  SC-5.6 layout/VLM outputs as steps.
- Open decisions for Ale (unchanged): hosted model as second reviewer on client pages (privacy, ADR 0004);
  the 10% gold spot check; real Swiss/Italian client statements for the gold set.

## 10. Method factory and fresh sets (SC-17.22)

`pce.evaluation.factory.methods` scores twenty whole recipes ("methods") on one frozen page set:
`--list` explains each in plain words. Twelve base methods read the page (geometry finder, finder with
heron table boxes, the app, the app with a strict crop re-reading, the app with TableFormer context, with
local-VLM headings, with both, the local VLM reading the whole page, the app on a simulated scan with
RapidOCR or Tesseract, and two lab readers: learned header linker and grid reader). Eight hybrids combine the
stored outputs at no extra reading cost: union (VLM fills the app's gaps, for review), agreement (accept only
what a second reader confirms), majority votes of three and four readers, a gate (VLM step only on pages
where the table method is unsure), a router by document family (fixed before the set was read) and the best
context method plus the VLM gap filler. The report adds a strict-label column (half of the predicted label's
words must also be in the gold label, so long labels cannot inflate the score), a per-family table and the
per-page ceiling (best method per page, an upper bound for any router).

Fresh held-out sets live in `data/gold/fresh/<name>` (pages.json, fees.txt, fees.json, sources.tsv with the
publisher URL of each PDF and its robots.txt note). PDFs are not in git: put them in
`data/gold/fresh/<name>/pdf/` (git-ignored) or point `PCE_FRESH_PDFS` at them. Each scoring run is appended to
the set's `runs.jsonl`: a set is scored once, then it may join the tuning pages and a new fresh set is drawn.

```bash
cd backend
uv run python -m pce.evaluation.factory.methods --list
PCE_FRESH_PDFS=<pdf dir> PCE_LAB_METHODS=<lab dir> PCE_TABLE_MODEL_DIR=<docling models> \
  uv run python -m pce.evaluation.factory.methods --set h5        # VLM server on 127.0.0.1:8092 for VLM methods
uv run python -m pce.evaluation.perf --corpus gold                # seconds per page, peak memory
../scripts/bench-pipeline.sh all                                  # every test and benchmark, no hosted model
```

### 10.1 Learned and wider ensembles (19 Dec, `fusion.py`)

Ten more methods (30 in all) came out of a review of 2026 work on document extraction: calibrated
straight-through processing for financial documents (a shallow gradient-boosted model over agreement,
layout and value signals, with a Learn-then-Test threshold for the auto-accept error budget), ensembles of
VLMs for information extraction (plain majority vote with a medoid tie-break beats confidence weighting),
per-field selective risk control (fit and threshold on separate halves, split by document) and multi-stage
OCR + VLM pipelines. All ten combine stored outputs of six readers (app + table model, app, linker, grid,
finder, finder + heron), so they add no reading time:

| Method | Idea |
|---|---|
| medoid-vote | two of six readers agree; keep the label most like the others' labels |
| weighted-vote | noisy-or of reader weights learned per document family |
| fusion | gradient-boosted P(label right) per candidate; keep the best label of each cluster |
| fusion-gated | as fusion; auto-accept only above a Learn-then-Test threshold (at most 3% wrong, 95% bound) |
| learned-router | per family, the reader that found most on the training set |
| knn-router | the reader that did best on the three training pages with the most similar word layout |
| cascade | linker; app + table model only where the linker is unsure |
| vote-indep | two of three readers that share no code |
| table+linker-gated | app + table model, plus linker extras the grid reader confirms (for review) |
| table+ocr-check | app + table model, accepted only where an OCR reading of the image agrees |

The learned ones are fitted on one frozen set (`uv run python -m pce.evaluation.factory.fusion --train h4`,
model in `var/factory/fusion/`, needs scikit-learn, lab only) and scored on other sets. The accept threshold
uses out-of-fold probabilities with folds by document; figures of one document are correlated, so the 3%
bound is an average guarantee, not a per-deployment one.

### 10.2 One config for all permutations, multi-agent review

`data/bench/factory.toml` lists the page sets, named methods, a grid of base permutations (page reader x
context step) and combiners. `uv run python -m pce.evaluation.factory.bench --config ../data/bench/factory.toml`
(or `scripts/bench-pipeline.sh bench`) runs only the missing (method, page) pairs, writes each set's report and
one leaderboard (`artifacts/methods/leaderboard/`). `agent-review` / `agent-review-rag` are multi-agent methods:
six readers propose, the learned fusion ranks, and the local Qwen3-VL (text only, loopback) picks the label
of each unsure figure among the readers' candidates or none; the RAG variant also shows it the most similar
labelled figures of the training set. The judge never writes a number; its picks go to review unless it
agrees with the scorer.

### 10.3 In the app: table model + linker extras (19 Dec, SC-5.50)

The best simple combination of §10.1 now runs in `parsers.extract`: the table model (`PCE_TABLE_MODEL=auto`, on
where Docling, its weights in `PCE_TABLE_MODEL_DIR` and at least 4 GB of memory are present; peak 2.8 GB on a
25-table document) and the learned header linker (`extraction/linker.py`, pinned scikit-learn model). A linker
figure is added only where no other step reported that number at that spot, and only in a row or column of a
table the app already read: on the three fresh sets that gate removed ~90% of the linker-only figures (scenario
grids, dates, prose) and kept ~90% of the gain. Every linker figure is `needs_review`, never accepted. About one
in four of them is a gold fee figure, so they cost a reviewer time; on whole documents there are more (one
17-page KID had 67 before the gate).

Since SC-5.87 the table model does not run on a document read as a KID: it took four fifths of the reading time and
changed no figure, only the headings in front of a label.

The factory's `app` on main + SC-5.50 (Docker setup: table model on, linker on), digital pages:

| Set | App before (no table model) | App + table model | App now | Sure-but-wrong now |
|---|---|---|---|---|
| h5 (41 pages, 1,206 figures) | 83.1% | 88.9% | 94.9% [90.9-98.6] | 1 |
| h5b (35 pages, 1,304) | 68.4% | 86.5% | 92.3% [85.5-97.1] | 14 |
| h6 (20 pages, 359) | 78.6% | 81.9% | 83.8% [70.4-93.6] | 2 |

Caveat: the three sets were also used to choose the gate, so they are no longer fresh for this step; the next
fresh set confirms it. Seconds per page 9-14 with the table model (2 workers, 4 cores).

### 10.4 Hundreds of combinations, fresh set h7 (19 Dec, SC-17.23)

`[enumerate]` in the bench config scores every vote over two or three stored readers, every ordered pair for
agree and union and every ordered triple for confirmed extras: 672 combinations of 8 readers, plus the readers
and 4 learned combiners (684 in all), from stored readings only (~25 min for four sets after caching label words in the scorer). Chosen on
h5/h5b/h6, confirmed once on the new fresh set h7 (`data/gold/fresh/h7`: 38 public pages, 20 documents, 930
figures, issuers in no other set, gold drafted by Opus 5.5 subagents):

| Combination | Mean h5/h5b/h6 | h7 found | h7 sure-but-wrong | h7 automatic |
|---|---|---|---|---|
| app + table model, plus grid (or linker) figures it missed | 91.4% | 92.7% | 2 | 79.7% |
| weighted vote of six readers | 91.3% | 92.9% | 4 | 92.6% |
| learned fusion, gated | 89.6% | 90.2% | 3 | 53.2% |
| app + table model alone | 85.8% | 90.6% | 3 | |
| app alone | 76.7% | 80.1% | 9 | |
| app on main after SC-5.50 and round 7 (table model + linker extras) | | 93.2% [88.6-97.0] | 2 | 79.6% |

No combination beats the app now on main on h7 (its readers predate round 7, which main has); 217 of the 684 give
distinct results. More combining of the same
readers has stopped paying; better readers and the review queue are the levers.

### 10.5 How likely is each figure to be right? (24 Dec, SC-17.24)

`pce.evaluation.trust` pools every labelled page (gold, tune, h9: 485 pages, of which 469 give a fee figure; 298
documents, 18,059 figures) and judges every fee figure the app reports, not only the ones the gold expects. That
shows an error the "sure but wrong" count hides: **about one accepted figure in ten is not a correct fee**. It is
an example investment, a threshold, a return, a VAT rate, or a fee under the wrong heading.

`pce.extraction.trust` gives each figure `review.p_right` from how it was read, its size and unit, its place among
the page's figures and the words next to it. Fresh set h10 (41 pages, 24 issuers in no other set, 1,491 figures
reported) was scored once, after the model was frozen:

| Figures left unchecked | h10: share | h10: right | Training pages, other documents: share | right |
|---|---|---|---|---|
| app status "accepted" (before) | 71.2% | 88.3% [81.9, 93.5] | 74.4% | 89.6% |
| `p_right` >= 0.8 | 67.1% | 97.8% [96.2, 99.2] | 71.9% | 95.2% |
| **`p_right` >= 0.9 (recommended)** | 60.8% | **99.2% [98.1, 100]** | 62.5% | **96.7% [95.5, 97.9]** |
| `p_right` >= 0.95 | 50.5% | 99.9% [99.5, 100] | 48.8% | 98.2% |

Quote 97% for the 0.9 rule; h10 was kinder than the pooled pages. Wrong figures left unchecked on h10: 124 with
the old status, 7 with the rule, for ten points more figures to check.

Limits:
- `p_right` is about figures that were read. It says nothing about fees missed. `profile.unread_pages` names pages
  that print five or more rates and gave no figure; it catches a page the readers could not follow, not one
  missing row. On 70 whole public documents it named 5 of 516 pages, in 2 documents (rule-based finder only).
- `profile.expected_accuracy` is a mean: on a single page it is off by about 10 points. Show it as a band.
- In the middle (0.2 to 0.8) the model was too pessimistic on h10: it sends some right figures to a person.
- The labels were drafted by Claude; a few "wrong" figures are gaps in the gold.
- The figures are of two kinds: rates and amounts found in the text (`fee_mention`) and price-list rows (`fee_rule`).
  Billed fees on a client's cost report (`fee_observed`) and fund costs (`product_cost`) were never among the labelled
  pages, so they get **no score** (SC-17.25). Do not quote the 97% for them.
- Holdings statements are few: see the h11 table below.
- Scans are weaker. On 36 pages printed and scanned by the benchmark (20 from h10, 16 from gold, whose digital
  copies were used in training) `p_right` >= 0.9 left 73% unchecked, 94.2% [87.9, 98.6] right, against 84.6% for the
  old status. Do not quote the 97% for scans. Photos were not tested.
- Retrain after big reader changes: collect, train, then test on a new fresh set.

**Fresh set h11** (SC-17.26, 45 pages, 22 documents, 576 fees; weighted to client statements and yearly cost
reports, five pages with no fee on purpose). Scored once with main at bc171c5 and the shipped model:

| Document type | Fees found | Reported | "Accepted": wrong / shown | `p_right` >= 0.9: wrong / shown |
|---|---|---|---|---|
| Price lists | 331 / 368 | 416 | 27 / 307 | 3 / 280 |
| Insurance | 71 / 75 | 125 | 2 / 50 | 0 / 46 |
| Cost disclosures | 20 / 20 | 32 | 9 / 25 | 0 / 12 |
| Yearly cost reports | 36 / 40 | 60 | 6 / 37 | 3 / 15 |
| Client statements | 62 / 73 | 244 | **132 / 187** | 2 / 11 |
| **All** | **520 / 576 (90.3%)** | 877 | 176 / 606 (71.0% right) | **8 / 364 (97.8% right [94.5, 99.2])** |

- The 0.9 rule holds on unseen pages, at a lower share left unchecked (41.5%, against 60.8% on h10).
- On client statements the app takes balances and prices for fees: 132 of 187 "accepted" figures are not a right
  fee. The probability sends nearly all of them to a person, so it protects, but it saves no work there. With 11 and
  15 figures above 0.9, statements and yearly reports are still too few to quote a rate: a person checks them all.
- Most missed fees sit in "rate/minimum" pair cells ("0,90/25,00") of one German savings-bank list (30 of 56).
- By type on the training pages (cross-validated, 0.9 rule): price lists 96.7% right, cost disclosures 96.3%, KIDs
  and insurance 95.1%, statements and yearly reports 82.3% [48, 100] on 9 documents.

**Fresh set h13** (SC-17.29, 38 pages, 23 documents, 714 fees). Read once with main (bc171c5) and once with the open
reader fixes (329e17e): 696 (97.5%) and 699 (97.9%) fees found, none wrong and given as sure. On 329e17e the app
reports 855 figures:

| Figures left unchecked | Share | Right | Wrong left in |
|---|---|---|---|
| app status "accepted" | 80.2% | 85.4% [79.2, 90.9] | 100 |
| shipped `p_right` >= 0.9 | 69.2% | 96.6% [94.0, 98.5] | 20 |
| retrained `p_right` >= 0.9 | 70.1% | 96.8% [94.7, 98.4] | 19 |

- The second model was retrained on gold, tune, h10, h11 and h12 (585 pages) as read by 329e17e. It gains nothing
  that can be told from chance, so the shipped model stays. It also works unchanged on the improved reader.
- h13 has only a handful of statement figures, so it says nothing new about client statements.
- Do not quote 98% found alone: h12 gave 683 of 873 (78.2%), mostly lost on two pages that print rates without
  "%". h11, h12 and h13 together, each read once with the open fixes: 1,903 of 2,163 (88.0%).

**Fresh set h14** (SC-17.32, 35 pages, 21 documents, 492 fees, 111 of them on client statements and ex-post
reports). Main (80def29) found 465 (94.5%), 9 wrong and given as sure. h11 to h14 together, each read once:
2,368 of 2,655 (89.2%). The app reports 761 figures:

| Figures left unchecked | Share | Right | Wrong left in |
|---|---|---|---|
| app status "accepted" | 74.0% | 73.4% [54.1, 87.1] | 150 |
| shipped `p_right` >= 0.9 | 54.4% | 93.0% [83.0, 98.7] | 29 |

| `p_right` >= 0.9 by page type | Right |
|---|---|
| Cost illustrations and price lists | 323 / 327 (98.8% [95.5, 100]) |
| Client statements and ex-post reports | **62 / 87 (71.3% [48.8, 91.1])** |

- The 0.9 rule holds on price lists and cost illustrations. **It does not hold on client statements and ex-post
  reports: a person checks every fee figure there**, whatever the score says. This replaces the hope raised by h11,
  where only 2 of 11 statement figures above 0.9 were wrong.
- On the statement pages the app reports 239 figures and 31 are a real fee. The reader must stop reporting balances
  and prices first; retraining the score comes after that, with h11 to h14 included and a new set to test it.
- The document type cannot carry the rule alone: `classify` misses about half of these pages when it sees one page.

**Four statement sets** (SC-17.33, SC-17.34, SC-17.36, public sample client statements and cost reports):

| Set | Use | Pages | Documents | Fees | On statements | On ex-post reports | On cost illustrations |
|---|---|---|---|---|---|---|---|
| s1 | practice: read it and tune on it | 22 | 9 | 184 | 58 | 86 | 40 |
| h15 | used 24 Dec, see below | 22 | 8 | 162 | 82 | 43 | 37 |
| h16 | used 24 Dec, see below | 23 | 12 | 164 | 151 | 0 | 13 |
| h17 | used 24 Dec, see below | 27 | 11 | 118 | 32 | 54 | 32 |

**Fresh set h18** (SC-17.39, used 24 Dec, one run of the fee checker still to come): 33 pages of 18 documents never labelled before, 553 fees. 18
statement pages (36 fees, 12 pages without any, from 5 documents), 8 cost sheet pages (380 fees), 7 price list pages
(137 fees), in English, German, Dutch, French and Italian. The same statement pages carry holdings for
`python -m pce.evaluation.holdings --part h18`. One run per frozen version, totals only. Give the result per page type:
two savings bank cost sheets hold a third of the fees. No yearly cost report from a new issuer was found.

**h18 result** (24 Dec, read once, table model on): main and PR 265 (a8931ce) read the same fees, 458 of 487 (94.0%);
403 of 532 accepted figures are right (75.8%), 4 are wrong and given as sure. h11 to h18 together, version of the day:
3,206 of 3,586 (89.4%).

**h18 corrected** (25 Dec). One cost sheet prints its table as filled form fields. The page picture used for labelling did
not draw them, so 66 fees were missing from the gold and the reader's right answers counted as wrong. The set now has 553
fees, not 487. Read again with main eb54923, so not a fresh number: 523 of 553 found (94.6%), 456 of 521 accepted figures
right (87.5%), 4 wrong and given as sure. The result above is the first run on the old labels.

s1 takes issuers that appear in earlier sets with other documents; h15 takes only new ones, h16 only issuers that are
not in h11 to h15 or s1, and h17 only issuers that are not in h11 to h16 or s1. Twenty-four pages have no fee, to count balances and prices wrongly read as fees. In h16, 42
fees sit in pictures without a text layer. In h17, 19 of the 27 pages are client statements, and the four pages of one of
them have a text layer with unreadable codes instead of letters.

**h15 result** (24 Dec, each version read once, table model on):

| Reader | Fees found | Accepted figures right | On statement pages |
|---|---|---|---|
| main (1f364d5) | 154 / 162 (95.1% [92.2, 98.4]) | 145 / 332 (43.7%) | 77 / 239 |
| PR 207 (ba1f5b1) | 154 / 162 (95.1% [92.2, 98.4]) | 145 / 256 (56.6%) | 77 / 163 |

| `p_right` >= 0.9 on h15 (PR 207, 611 figures) | Share left unchecked | Right |
|---|---|---|
| shipped model | 22.3% | 70.6% (40 wrong) |
| retrained on h11 to h14 and s1 too (671 pages) | 22.7% | 71.2% (40 wrong) |

- PR 207 drops 76 wrong accepted figures and no right one: the first gain on statements confirmed on unseen pages.
- **The retrained model is not shipped**: the difference is +0.4 points [-2.2, +3.7]. In cross-validation it gave
  95.0% on statements and ex-post reports, so that number does not carry over to a new issuer.
- 36 of its 40 wrong figures come from one German report whose portfolio-weight column looks like a rate. By type
  (retrained): statements 31 / 70, ex-post reports 36 / 36, cost illustrations 32 / 33.
- An accepted figure on a statement or ex-post page whose label has no cost word is almost never a fee (3 of 73).
  On price lists the same kind of figure is usually right (1,792 of 2,011), so the rule must stay on client reports.
- The advice does not change: a person checks every fee figure on client statements.

**h16 result** (SC-17.35, 24 Dec, table model on):

| Reader | Fees found | Accepted figures right |
|---|---|---|
| PR 207 (ba1f5b1) | 129 / 164 (78.7% [44.6, 99.1]) | 109 / 248 (44.0%) |
| PR 211 (456fb7e) | 129 / 164 (78.7% [44.6, 99.1]) | 109 / 245 (44.5%) |

| `p_right` >= 0.9, PR 211 | h16: share unchecked | h16: right | h15 and h16 together: right |
|---|---|---|---|
| shipped model | 25.3% | 53.8% [37.5, 92.6] (79 wrong) | 188 / 307 (61.2%) |
| retrained model | 11.1% | 85.3% [68.0, 98.0] (11 wrong) | 163 / 214 (76.2%) |

- PR 211 adds almost nothing on new pages: three wrong accepted figures fewer. h11 to h16 together, each read once:
  2,651 of 2,981 fees found (88.9%).
- The wrong figures are concentrated: 109 of the 136 left by PR 211 are on two pages without any fee, an income
  table and a holdings table.
- **The retrained model is still not shipped.** It lets far fewer wrong figures through, but over the 20 documents of
  h15 and h16 the difference is +13 points [-0.3, +35], and it also leaves fewer right figures unchecked. Retrain once
  more, with h15 and h16 added, when the statement work is merged, then test on a new unseen set.
- Neither model is good enough to skip a check on client statements.
- Main (dfa9279) was also read by mistake: 111 of 255 accepted figures right. Only counts were looked at.

**h17 result** (24 Dec, each version read once, table model on): PR 211 (cedb296) and PR 222 (a404343) read every page
alike. Fees found 97 / 118 (82.2% [63.0, 96.7]), accepted figures right 87 / 122 (71.3% [44.6, 86.0]).

| Document type | Accepted figures right |
|---|---|
| client statements | 21 / 41 |
| Italian yearly cost tables | 37 / 40 |
| cost sheets | 29 / 41 |

- The gain of PR 222 on h16 (from 109 of 245 to 109 of 133), which was used to build it, does not show on new pages.
- h11 to h17 together, each read once: 2,748 of 3,099 fees found (88.7%).

| `p_right` >= 0.9, reader a404343 | h17: share unchecked | h17: right | Client reports of h10 to h17 and s1: right |
|---|---|---|---|
| shipped model | 15.4% | 52 / 57 (91.2%) | 549 / 625 (87.8% [75.4, 95.8]) |
| retrained on gold, tune, h10 to h16 and s1 (711 pages) | 16.4% | 57 / 61 (93.4%) | 554 / 595 (93.1% [87.6, 96.6]) |

- The rule was fixed before h17 was read: ship only if h17 is no worse and the pooled difference is above zero. The
  difference is +4.7 points [-0.6, +15.4], so **the retrained model is not shipped** (SC-17.38). The pooled column is
  out of fold for the sets it was trained on. It lets 41 wrong figures through instead of 76.
- A second variant with cost words as input gave no gain over the plain one in cross-validation and was dropped.
- On h17 only a tenth of the client statement and yearly report figures pass 0.9: the score protects, it saves
  little work there.

### 10.6 Agent teams chosen in the config (24 Dec, SC-17.31)

`data/bench/agents.toml` chooses reader x team x model x accept rule and writes one table:
`cd backend && uv run python -m pce.evaluation.factory.bench --config ../data/bench/agents.toml`.

| Setting | Choices |
|---|---|
| `reader` | any base method: text, OCR engine, table model, context steps |
| `team` | `none`; `checker` (is this number a fee?); `single` (+ heading, + missed fees, one call); `multi` (one call each) |
| `model` | any `pce.ai.providers` spec, local or hosted; a team may mix models |
| `only` | the checker is asked only about figures that already meet a rule |
| `accept` | what a figure needs to pass without a person: `app`, `trust` (`p_right` >= 0.9), `fee`, `heading`, joined with `+` |
| `trials` | repeat a team to see whether its answers are stable |

An agent never changes a number, and no answer sends the figure to a person. All runs below: local models on 4 CPU
cores, public pages, app as on main that day, 95% intervals over documents.

**Which team?** Qwen3.5 4B on 19 pages of h11 and h12 (used for tuning before, not fresh):

| Accept rule | Left unchecked | Right | Wrong left in | s/page |
|---|---|---|---|---|
| no agent, app status | 73.2% | 92.4% | 26 | 10 |
| no agent, `trust` | 63.8% | 98.0% | 6 | 10 |
| single agent, `trust+fee` | 60.5% | 98.9% | 3 | 215 |
| multi-agent, `trust+fee` | 58.0% | 98.5% | 4 | 154 |

- Multi-agent is no better than one agent. Its search for missed fees added 0.3 points.
- The heading question stops up to 45% of the good figures, so it is not used.
- The model matters more than the team: on 10 pages of h11 Granite 4 Tiny stopped 52 of 128 good figures.
  gpt-oss 20B spent its answer budget thinking, about 5 minutes a page, and was dropped.

**The smallest team, on client statements.** `checker`, `only = "trust"`, same model and question, frozen before
these three sets. h15 and h16 were used by others before; h17 was new to the checker.

| Set | Pages | `trust`: right (wrong left in) | `trust+fee`: right (wrong left in) | Difference | Left unchecked | s/page, both steps |
|---|---|---|---|---|---|---|
| h16 | 23 | 53.5% (80) | 90.2% (8) | +36.8 [-0.2, +56.6] | 25.4 to 12.1% | 60 |
| h15 | 22 | 58.5% (68) | 82.1% (20) | +23.6 [+0.0, +60.7] | 25.6 to 17.5% | 47 |
| h17 | 27 | 91.2% (5) | 100% (0 of 46) | +8.8 [+3.4, +23.8] | 17.1 to 13.8% | 21 |
| **All** | 72 | **61.1% (153)** | **88.3% (28)** | **+27.3 [+6.5, +45.7]** | 23.8 to 14.5% | 41 |

- As a judge against the gold labels it stops 124 of 152 wrong figures (82%) and 29 of 241 good ones (12%).
- Two h16 pages without any fee hold 71 of its 80 wrong figures. Without them h15 and h16 give 70.9 to 86.5%,
  +15.5 [+1.0, +37.2]; h16 alone shows no clear gain (91.1 to 92.5%).
- 88% is not enough to skip the check on client statements. The rule there stays: a person checks every figure.
- It finds no missed fee: the share of fees found does not move.

**Not in the app** (SC-5.71). The table above measures earlier readers of 24 Dec against `trust` alone. The
check plan asks for more: the figure must also be accepted by the reader's own rules (`app+trust`), and those rules
improved the same day (main at 1417f688). Read again with that main, and with h18 (33 pages, 18 documents, 487 fees,
new to everyone, run once):

| Set | `app+trust`: right / unchecked | with the checker |
|---|---|---|
| h15 | 93 / 97 | 90 / 94 |
| h16 | 86 / 88 | 68 / 70 |
| h17 | 50 / 55 | 44 / 44 |
| **h18, new** | 326 / 390 (83.6%) | 266 / 309 (86.1%), +2.5 points [-0.2, +9.3] |
| All | 555 / 630 (88.1%) | 468 / 517 (90.5%), +2.4 points [+0.5, +6.2] |

- The checker now stops 26 wrong figures and 87 good ones, for about 75 s more per page on h18. It would give the
  analyst more work than it saves, so the app step was built, tried and left out.
- The new reader rules, not the model, fixed most of the statement problem: 18 h18 statement pages leave one figure
  unchecked. h15 and h16 were used to write those rules, so their rows are not fresh.
- **The h18 row above is too low.** 53 of its 64 wrong figures were right: the gold missed a table (see "h18 corrected").
  With the corrected gold and main eb54923, `app+trust` leaves 389 figures unchecked and 377 are right (96.9%): cost sheets
  294 / 305, price lists 83 / 84, statements none unchecked. Not a fresh number. The checker was not run again.
- h15 to h17 reuse the checker's earlier answers, matched by value and place; four figures had none and pass.
- Compare any new agent with `app > app+trust`, now the reference in `data/bench/agents.toml`.

Method, after Anthropic's [Demystifying evals](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents)
and [Building effective agents](https://www.anthropic.com/research/building-effective-agents): start with no agent and
add one only where it helps; grade the outcome by code against gold labels; include pages with no fee; grade the
judge itself; read the transcripts (`var/factory/agents`).

Not done: hosted models (no key here; a config line runs them on public pages), repeated trials, scans.
