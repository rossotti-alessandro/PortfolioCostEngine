# Public-dataset benchmark of the number reader

Story: SC-16.2. Date: 2026-12-02. App on `main` plus SC-16.7. Code: `backend/src/pce/evaluation/public_bench.py`.
Raw scores: `artifacts/public-bench/<timestamp>/scores.json` (git-ignored).

## Why

Every other benchmark of FeeLens uses documents we chose: public bank PDFs (specimen corpus), real public
fee pages (ocrbench) and SYNTHETIC statements we generated. Two public datasets with independent ground
truth check that the reader is not tuned to our own layouts. They are not bank documents: they measure
reading of printed numbers on tables and photos, not fee detection.

## Datasets and licences

| Dataset | What | Licence | Source | Used |
|---|---|---|---|---|
| FinTabNet (IBM) | table images cut from S&P 500 annual reports, every cell's text | CDLA-Permissive-1.0 | Hugging Face `docling-project/FinTabNet_OTSL`, test split | 150 tables prepared (5,313 numbers), first 100 scored |
| CORD v2 (NAVER Clova) | phone photos of Indonesian receipts, item prices, subtotal, tax, total | CC-BY-4.0 | Hugging Face `naver-clova-ix/cord-v2`, test split | 99 receipts (531 amounts, 94 totals) |

Both licences allow evaluation use with attribution. The images are third-party data: they stay in the
git-ignored `var/public-bench/`, never in git, screenshots or prompts. No Kaggle dataset was used: Kaggle
downloads need an account API key, and the two sets above are the canonical public versions of the
financial-table and receipt tasks.

## Method

Each image goes through the app's own path for an uploaded picture: `scan_upload.photos_to_pdf` (photo
cleanup), `layout.read_pdf` (OCR) and `numbers.find_numbers` (the one number parser every reader uses).
The gold text is parsed by the same `find_numbers`, so the score is about reading, not number conventions.

- **Recall**: share of gold numbers read with the exact value (multiset: a number printed twice must be read twice).
- **Precision**: share of numbers read that are in the gold set. On CORD it is low by construction: receipts
  print quantities, dates, phone and table numbers that are not gold amounts.
- **All numbers read**: share of images with no gold number missed.
- **Total read**: CORD only, the receipt total read exactly.
- Conditions: `as_published` (the image as in the dataset) and `upscaled_x3` (Lanczos ×3, as a 200 dpi scan
  of a 72 dpi image would be). Engines: RapidOCR (app default) and Tesseract 5 (fallback).
- No tuning to either dataset. CPU only, 4 cores, shared with another benchmark during part of the run, so
  seconds per image are an upper bound.

## Results (100 FinTabNet tables, 99 CORD receipts)

| Dataset | Engine | Condition | Recall | Precision | All numbers read | Total read | s/image |
|---|---|---|---|---|---|---|---|
| FinTabNet | RapidOCR | as published | **71.3%** | 87.9% | 24% | | 6.3 |
| FinTabNet | RapidOCR | upscaled ×3 | **75.7%** | 92.0% | 22% | | 9.1 |
| FinTabNet | Tesseract | as published | 35.7% | 56.1% | 0% | | 2.7 |
| FinTabNet | Tesseract | upscaled ×3 | 71.9% | 85.4% | 13% | | 2.4 |
| CORD | RapidOCR | as published | **81.0%** | 49.3% | 60.6% | 84.0% | 7.3 |
| CORD | Tesseract | as published | 35.8% | 9.9% | 13.1% | 38.3% | 7.6 |

Before and after SC-16.7 (screenshots and cropped scans keep their shape), same images:

| Dataset | Engine | Condition | Recall before | Recall after |
|---|---|---|---|---|
| FinTabNet | RapidOCR | as published | 54.6% | 71.3% |
| FinTabNet | RapidOCR | upscaled ×3 | 61.5% | 75.7% |
| FinTabNet | Tesseract | as published | 37.1% | 35.7% |
| FinTabNet | Tesseract | upscaled ×3 | 42.1% | 71.9% |
| CORD | RapidOCR | as published | 80.0% | 81.0% |
| CORD | Tesseract | as published | 32.2% | 35.8% |

Receipt photos (paper on a table) still get flattened: CORD did not drop. Tesseract on raw 72 dpi tables lost
1.4 points because the old warp had also enlarged the image; at 3× scale it gains 30 points.

## What it tells us

1. **The benchmark found a real defect.** Clean table images were taken for photos of paper and warped to
   A4, which cut their edges. Fixed in SC-16.7; FinTabNet recall rose by 14 to 17 points with RapidOCR, CORD receipt photos
   did not drop (80.0 → 81.0%), and our realistic phone photos keep the same outline decision (36/36).
2. **RapidOCR is the right default.** It beats Tesseract on both outside datasets (71 vs 36% on tables as
   published, 81 vs 36% on receipt photos), the same ranking as on our own pages (line F1 0.86 vs 0.69).
3. **Low resolution is the main loss on tables.** FinTabNet images are about 72 dpi with 6 to 7 pixel
   digits; upscaling ×3 helps Tesseract most (36 → 72%). Uploaded bank PDFs and phone photos are 200 to
   300 dpi equivalent, which is why our own pages score higher (fees on phone photos 100%, office scans
   100%, realistic benchmark 2026-11-26). An upscale for small images is a cheap candidate (new story if
   wanted; it costs about 50% more time per image).
4. **Not comparable to published leaderboards.** FinTabNet papers score table structure (TEDS) from the
   PDF, and CORD papers score key-value parsing with trained models. This benchmark scores exact numbers
   from pixels with an untuned general reader, so the figures are lower bounds for reading only.
5. **Where we stand against our own targets.** The targets (NFR-2, NFR-3: ≥ 98% fees digital, ≥ 95% on
   scans and photos) are on bank documents and are met on the realistic benchmark; these outside sets show
   the reader degrades on 72 dpi images and crumpled thermal receipts, which the upload screen should flag
   as "picture too small or blurred" rather than silently read.

## Reproduce

```bash
cd backend
# download the two test-split parquet files from Hugging Face into var/public-bench/raw, then:
uv run --with pyarrow python -m pce.evaluation.public_bench prepare --fintabnet <ftn.parquet> --cord <cord.parquet> --n 150
uv run python -m pce.evaluation.public_bench run --limit 100
```
