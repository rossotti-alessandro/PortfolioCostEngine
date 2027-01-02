# Servers and models

Date 2026-12-19 (SC-16.10). Prices and running costs are kept outside this repository. Times: **measured** = our lab or
app; **est.** = arithmetic, not measured. Client data stays local or on a Swiss host (ADR 0004); US
serverless and hosted LLMs are for public lab pages only.

## 1. Answers

| Question | Answer |
|---|---|
| Biggest model on a 16 GB server | ~12 GB left for the model after OS + app + OCR. Fits: Gemma 4 12B (7-8 GB Q4, vision), Qwen3-VL 8B (~6 GB Q4 incl. vision), Qwen3 14B text (~9 GB). gpt-oss-20b (~13 GB) loads but slows to 1-2 tok/s next to the app. Gemma 4 26B-A4B / 31B (16-20 GB) and Qwen3.6 35B-A3B need 32 GB. |
| Best local model for accuracy | Not a big LLM: geometry reader + table model + small VLM as reviewer. Table model and learned linker are in the app since PR #183: 89% found over eight new sets (24 Dec, [ACCURACY](../ACCURACY.md)), fits 16 GB. Qwen3-VL 4B alone 52% at ~4.5 min/page: a bigger local model is not the lever. |
| Best model overall (lab, public pages) | Claude Fable 5.2 reading page images 98.4% [96.6-99.7], 0 sure-but-wrong; Fable + app 98.9% (held-out, 17 Dec). Opus 5.5 92.1%. |
| Rent RAM/GPU for seconds? | Yes. Exoscale (Geneva) bills VMs and GPUs per second. Modal bills per second too (CPU, RAM, GPU) but is US: lab only. |
| Recommended server | Pilot: one Swiss VM, 4 vCPU / 16 GB, no GPU. Upgrade to 8 vCPU / 32 GB when the 26-35B MoE models prove better on our gold (MoE runs fast on CPU: 3-4B active). GPU only per second, on demand. |

## 2. Time per analysis

Typical prospect pack (est.): 40 pages = 30 digital + 10 scanned/photographed, 4 vCPU.

Measured on 2 Jan 2027 (4 cores): 16 files, 46 pages (14 fund sheets, one digital and one photographed
statement) in 92 s with the table model and 67 s without it.

| Pipeline | Per page (measured) | Pack (est.) |
|---|---|---|
| A. App default (text layer / RapidOCR, finder, verify) | digital ~1 s, scan 5-10 s | ~2 min |
| B. A + table model on ~15 fee pages | +12-23 s/page | ~7 min |
| C. B + local VLM on ~8 routed pages, CPU | +2.5-3.5 min/page | ~30 min |
| C on a per-second GPU (L4) | ~5-10 s/page (est.) | ~3 min + 2-4 min boot |
| Analyst review | – | dominates: 15-45 min (est., pilot will measure) |

## 3. What to test next (benchmark thread)

1. Gemma 4 12B and Qwen3-VL 8B (Q4, llama.cpp) as reviewer vs Qwen3-VL 4B, same h5 pages.
2. 32 GB tier: Gemma 4 26B-A4B and Qwen3.6 35B-A3B as reviewer; measure s/page on 8 vCPU.
3. PaddleOCR-VL 1.5 / granite-docling as table engine vs TableFormer (SOTA_SCAN.md).
4. Hybrid BM25 + local embeddings + cross-encoder rerank for Q&A (SOTA_SCAN.md: recall@5 0.64 → 0.82).
