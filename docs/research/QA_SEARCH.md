# Document search: how often "Ask the documents" finds the answer (SC-21.4, SC-21.5)

Measured 24 December 2026 on PUBLIC documents. Everything runs on this machine: no hosted model, no network.

## Result

85 held-out questions on 24 documents nobody tuned on, plus 20 questions those documents do not answer:

| | Before | Words only, now | With local models, now |
|---|---|---|---|
| The exact line is among the five shown | 3.5% | 8.2% | **45.9%** (95% 35-59%) |
| ... or within two printed lines of one | 4.7% | 10.6% | **55.3%** |
| The exact line is shown first | 3.5% | 7.1% | 25.9% |
| Wrongly says "not in the documents" | 78.8% | 72.9% | **18.8%** |
| Rightly says "not in the documents" | 90% | 90% | 95% |
| Lines shown per question | - | - | 3.6 |

For about one question in four it still shows lines that do not answer: mostly the right document, wrong line. The
screen says "Check them on the page" for that reason. No cost figure ever comes from this search.

## How it works

0. **A question that only names a fee** ("Depotgebühr?", SC-21.7) skips all of this: the app's fee vocabulary lists the
   lines printing that fee, the same in every language and without a model. None of the 210 questions is that short, so
   their scores do not change; checked on both SYNTHETIC clients in four languages.
1. **Candidates**: the 50 best lines by keyword (BM25) and the 50 nearest by meaning (multilingual-e5-small), each
   read with its neighbours and its document's title, fused by rank.
2. **Order**: a multilingual reranker (mmarco-mMiniLMv2-L12) reads the question with every candidate. A line that
   prints a figure is favoured over its label.
3. **Refusal**: best score under 0.2 means "not in the documents". On the dev half any limit from 0.2 to 0.3 does as well.
   Exception: a line that prints the very fee type asked for ("custody fee", "Diritti di custodia") is still shown.
4. **What is shown** (SC-21.5): lines under 0.3 of the best score are dropped. When the question names a fee type, each
   document's line with that fee type comes first, whatever its language: the reranker prefers the question's own
   language and used to hide the second bank.

SC-21.5 on the same scores: 47.1% to 45.9% held-out (one question of 85, noise), dev unchanged at 55.3%, lines shown 4.1
to 3.6. Only 15 of the 210 questions meet a line with the fee type they name, so the two-bank rule itself is checked on
the SYNTHETIC two-bank pack (five questions in three languages, every bank's line shown) and by a unit test.

Without the model folders, or under 2 GB of memory, the app searches by words only.

| On 4 CPU cores | |
|---|---|
| Models on disk | 270 MB |
| Peak memory, search alone | 1.0 GB |
| Indexing, in the background after upload | about 12 s per 1,000 printed lines |
| One question, 1,200 lines | 2.3 s median |

## What was compared

Dev half only (79 questions, documents up to 1,000 lines). Rows marked * hid neighbouring lines of a better hit, as
the app did before; that rule alone cost about 20 points and is gone.

| Search | Exact in 5 | Near | Right line among candidates | s/question |
|---|---|---|---|---|
| words * | 25% | 35% | 41% | 0.0 |
| words + document title * | 33% | 46% | 61% | 0.0 |
| e5-small alone * | 14% | - | 51% | 0.0 |
| words + e5-small + mMARCO * | 35% | 68% | 72% | 1.6 |
| words + granite-97m + mMARCO * | 44% | 76% | 76% | 0.9 |
| words + e5-small + GTE reranker (342 MB) | 56% | 67% | 72% | 2.4 |
| words + e5-small + mMARCO | 57% | 67% | 72% | 1.3 |
| **words + e5-small + mMARCO, 50 candidates** | **61%** | **70%** | **80%** | 2.2 |

- Embeddings alone are no better than words; they add the lines printed in another language.
- granite-97m finds a little more but indexes four times slower. Next candidate if servers get faster.
- The seconds above were taken while other work ran; compare methods, not machines.
- Not scored: arctic-m, granite-311m, bge-m3 (embeddings), Horizon and bge-m3 rerankers: too slow for a CPU server.

## Question set

`data/gold/qa`: 210 questions (170 answerable, 40 not) in Italian, German, French and English on 48 public documents
in eight packs, each asked like one client's folder. Two in three are in another language than their document.
Four packs choose, four are held out. The other-language share makes the set harder than one bank's own folder.

Re-measure: `cd backend && uv run python -m pce.evaluation.qa_search app` (the models go in `var/models/search`,
see the Dockerfile for files and revisions).

## Limits

- Claude wrote the questions and marked the answers, before any search ran. Ale's spot check of 21 is open.
- 20 unanswerable held-out questions: 95% means 19 of 20.
- The int8 models round per batch: the same search with batches of 32 scored 50.6% instead of 47.1% (SC-21.4). Read differences
  under 5 points as noise.
- **Licence**: model weights are MIT and Apache-2.0, but the reranker learned from MS MARCO, whose own terms name
  non-commercial research. Common in the field; a legal reading is Ale's call. The GTE reranker is as good on dev, but
  twice as slow, and its training data is not public.
- The int8 embedding file is built for recent x86 processors (VNNI). On another processor, re-measure first.
- Scans: the set has digital PDFs only.
- At most five lines are shown: a fee named in more than five documents is cut without a notice.
- After a restart the first question reads the folder again.
