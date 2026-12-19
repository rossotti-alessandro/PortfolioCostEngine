# Servers, models and cost per analysis

Date 2026-12-19 (SC-16.10). Prices excl. VAT, from the vendor pages linked. Times: **measured** = our lab or
app; **est.** = arithmetic, not measured. Client data stays local or on a Swiss host (ADR 0004); US
serverless and hosted LLMs are for public lab pages only.

## 1. Answers

| Question | Answer |
|---|---|
| Biggest model on a 16 GB server | ~12 GB left for the model after OS + app + OCR. Fits: Gemma 4 12B (7-8 GB Q4, vision), Qwen3-VL 8B (~6 GB Q4 incl. vision), Qwen3 14B text (~9 GB). gpt-oss-20b (~13 GB) loads but slows to 1-2 tok/s next to the app. Gemma 4 26B-A4B / 31B (16-20 GB) and Qwen3.6 35B-A3B need 32 GB. |
| Best local model for accuracy | Not a big LLM: geometry reader + table model + small VLM as reviewer. Ensemble of fast readers (app + table model + learned linker): 85-96% found on three fresh sets at 11-30 s/page, fits 16 GB (PR #179, 19 Dec). Qwen3-VL 4B alone 52% at ~4.5 min/page: a bigger local model is not the lever. |
| Best model overall (lab, public pages) | Claude Fable 5.2 reading page images 98.4% [96.6-99.7], 0 sure-but-wrong; Fable + app 98.9% (held-out, 17 Dec). Opus 5.5 92.1%. |
| Rent RAM/GPU for seconds? | Yes. Exoscale (Geneva) bills VMs and GPUs per second. Modal bills per second too (CPU, RAM, GPU) but is US: lab only. |
| Recommended server | Pilot: one Swiss VM, 4 vCPU / 16 GB, no GPU. Upgrade to 8 vCPU / 32 GB when the 26-35B MoE models prove better on our gold (MoE runs fast on CPU: 3-4B active). GPU only per second, on demand. |

## 2. Server prices (Swiss first)

| Host | Spec | Price | Note |
|---|---|---|---|
| Infomaniak Public Cloud (CH) | 4 CPU / 16 GB | EUR 18.66/mo → **48.14 from 1 Jan 2027** | [price change](https://webhosting.today/2026/11/30/infomaniak-will-triple-prices-for-some-public-cloud-instances-in-january/) |
| Infomaniak Public Cloud (CH) | 8 CPU / 32 GB | EUR 33.40 → 92.36 from Jan 2027 | same |
| Exoscale (CH-GVA/ZRH) | Standard 4 c / 16 GB | EUR 0.187/h (≈ 136/mo always on), per second | [pricing](https://www.exoscale.com/pricing/) |
| Exoscale | Standard 8 c / 32 GB | EUR 0.373/h | same |
| Hetzner (DE/FI, not CH) | CX43 shared / CCX23 dedicated | EUR 15.99 / 85.99 per month (since 15 Jun 2026) | [prices](https://docs.hetzner.com/general/infrastructure-and-availability/price-adjustment/) |
| Oracle Always Free (Zurich) | 2 OCPU / 12 GB arm | 0 | capacity scarce; Ale's demo choice 17 Dec |

GPU, Swiss: Infomaniak L4 24 GB CHF 0.29/h, T4 CHF 0.24/h, L40S CHF 0.76/h ([gpu](https://www.infomaniak.com/en/hosting/gpu), up to +50% Jan 2027);
Exoscale A30 24 GB EUR 1.23/h, A40 48 GB EUR 1.05/h, per second, business validation needed.
US serverless (lab only): Modal L4 USD 0.000206/s (0.74/h), H100 0.001192/s, RAM 0.008/GiB-h ([pricing](https://modal.com/pricing)).

## 3. Time per analysis

Typical prospect pack (est.): 40 pages = 30 digital + 10 scanned/photographed, 4 vCPU.

| Pipeline | Per page (measured) | Pack (est.) |
|---|---|---|
| A. App default (text layer / RapidOCR, finder, verify) | digital ~1 s, scan 5-10 s | ~2 min |
| B. A + table model on ~15 fee pages | +12-23 s/page | ~7 min |
| C. B + local VLM on ~8 routed pages, CPU | +2.5-3.5 min/page | ~30 min |
| C on a per-second GPU (L4) | ~5-10 s/page (est.) | ~3 min + 2-4 min boot |
| Analyst review | – | dominates: 15-45 min (est., pilot will measure) |

## 4. Cost per analysis and per client

| Item | Cost (est.) |
|---|---|
| Always-on Swiss VM 16 GB (Infomaniak, 2027) | ~CHF 45/mo → CHF 2.30 per analysis at 20/mo |
| Burst 32 GB VM for one run C (Exoscale, 30 min) | EUR 0.19 |
| Burst GPU A30 for 10 min (Exoscale) | EUR 0.20 |
| Hosted Fable reading 40 pages (lab, public only) | ~USD 5-6 (≈ 2.5k image + 3k output tokens/page at USD 8/40 per M) |
| Hosted Opus 5.5, same | ~USD 2.5-3 |

Compute per client is a few francs. Cost is people (review) and support, which the offer prices
(Ale's minimum offer, 17 Dec: CHF 65k one-off + 18k/yr). Local compute is ~100x cheaper than a hosted
reader per analysis and keeps data in Switzerland.

## 5. What to test next (benchmark thread)

1. Gemma 4 12B and Qwen3-VL 8B (Q4, llama.cpp) as reviewer vs Qwen3-VL 4B, same h5 pages.
2. 32 GB tier: Gemma 4 26B-A4B and Qwen3.6 35B-A3B as reviewer; measure s/page on 8 vCPU.
3. PaddleOCR-VL 1.5 / granite-docling as table engine vs TableFormer (SOTA_SCAN.md).
4. Hybrid BM25 + local embeddings + cross-encoder rerank for Q&A (SOTA_SCAN.md: recall@5 0.64 → 0.82).
