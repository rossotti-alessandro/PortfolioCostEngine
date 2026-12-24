# SOTA scan: document extraction, local models, RAG, verification, evaluation

Date 2026-12-19, research scan, links only from live search; relevance 1 (use now) / 2 (test next) / 3 (background).

Licence flags: **AGPL = not allowed in FeeLens** (ADR 0003). Vendor benchmarks are marketing until reproduced on our gold set.

## Top 10 to act on

| # | Item | Link | Why for FeeLens | Action |
|---|---|---|---|---|
| 1 | BM25 → hybrid → rerank benchmark (text+table docs) | https://arxiv.org/html/2604.01733v1 | Hybrid+rerank R@5 0.816 vs BM25 0.644 on text-and-table documents | Add dense+RRF+cross-encoder as Q&A permutation |
| 2 | Granite Docling V2 (500M, Apache 2.0) | https://arxiv.org/abs/2611.37727 | Page-to-structure with positions; small enough for CPU fallback | Benchmark vs TableFormer on gold scans |
| 3 | PaddleOCR-VL (0.9B) | https://huggingface.co/PaddlePaddle/PaddleOCR-VL | Top OmniDocBench family; compact; tables in scans | Test as scan/table fallback |
| 4 | OmniDocBench | https://github.com/opendatalab/omnidocbench | Standard parser benchmark with TEDS table metric | Run finance-like subset per parser permutation |
| 5 | PureDocBench | https://papers.cool/arxiv/2605.07492 | Clean vs degraded vs real-world; matches phone-photo inputs | Use degraded split for OCR choice |
| 6 | Qwen3-VL-4B GGUF + llama.cpp hi-res bug | https://github.com/ggml-org/llama.cpp/issues/17345 | Our VLM; hi-res flag ignored on CPU affects small-print fees | Pin version, add regression test |
| 7 | llama.cpp JSON-schema to grammar | https://github.com/ggml-org/llama.cpp/blob/d01252fb5e5a67f1536cf58ee79f45c1c01a7a66/common/json-schema-to-grammar.cpp | Constrained decoding: expert agent cannot emit invalid JSON | Enforce Pydantic schema at decode |
| 8 | promptfoo (MIT) | https://www.promptfoo.dev/docs/getting-started/ | Config-as-code eval matrix, runs locally, CI friendly | Drive permutation grid from YAML |
| 9 | Docling Heron layout models | https://arxiv.org/abs/2509.11720 | +20-24% mAP over old Docling layout, permissive weights | Upgrade layout model, re-run gold |
| 10 | "Vendors rank own parser #1 on 29/33 benchmarks" | https://www.reddit.com/r/Rag/comments/1xy8zw5/vendors_ranked_their_own_document_parser_1_on_29/ | Proves only own-corpus evaluation counts | Cite in pitch; keep gold set central |

## 1. Document parsing / OCR / layout

| Rel | Item | Link | Takeaway |
|---|---|---|---|
| 1 | Docling (MIT) | https://github.com/docling-project/docling | Our optional extra; active, permissive, CPU-capable |
| 1 | Docling technical report | https://arxiv.org/abs/2408.09869 | DocLayNet layout + TableFormer; matches PDF cells back, no re-OCR |
| 1 | RapidOCR | https://github.com/rapidai/rapidocr | Our OCR: PaddleOCR models on ONNX Runtime, no Paddle dependency |
| 1 | PureDocBench | https://papers.cool/arxiv/2605.07492 | Source-traceable benchmark incl. degraded and real-world pages |
| 1 | OmniDocBench | https://github.com/opendatalab/omnidocbench | De facto parser benchmark; tables scored with TEDS |
| 1 | pypdfium2 | https://pypi.org/project/pypdfium2/3.18.0/ | Liberal-licence PDFium binding; our PyMuPDF replacement |
| 1 | PyMuPDF licence check | https://debricked.com/select/compare/pypi-pikepdf-vs-pypi-PyMuPDF-vs-pypi-pypdfium2 | PyMuPDF AGPL-3.0: **not allowed** |
| 2 | Docling toolkit paper | https://arxiv.org/abs/2501.17887 | Architecture and extension points for custom pipelines |
| 2 | Docling Heron layout | https://arxiv.org/abs/2509.11720 | RT-DETR/DFINE layout, big mAP gain, permissive |
| 2 | Granite Docling V2 report | https://arxiv.org/abs/2611.37727 | 500M/2B VLMs output structure plus positions; RL-tuned |
| 2 | Granite Docling V2 local setup | https://goremy.ai/blog/articles/granite-docling-v2-local-setup-and-benchmarks | Apache 2.0; 500M runs on office PC; V1 default trap |
| 2 | PaddleOCR-VL | https://huggingface.co/PaddlePaddle/PaddleOCR-VL | 0.9B parser, strong on tables; check model licence |
| 2 | PaddleOCR-VL-1.5 | https://www.emergentmind.com/papers/2601.21957 | 94.5% OmniDocBench v1.5, reported SOTA |
| 2 | PaddleOCR-VL-1.8 | https://huggingface.co/PaddlePaddle/PaddleOCR-VL-1.8 | Same 0.9B recogniser, targets residual errors |
| 2 | PP-OCRv6 ONNX for RapidOCR | https://huggingface.co/haotruong-hitlab/pp-ocrv6-medium-onnx/commit/0016648bab303b6ff0d3737a5916388c7f88593c | Newer det/rec models drop into RapidOCR |
| 2 | GLM-OCR | https://github.com/zai-org/GLM-OCR | Compact VLM OCR, multi-token prediction, fast |
| 2 | Surya OCR 2 | https://huggingface.co/datalab-to/surya-ocr-2/blob/20716e461e238a33336b5fc3be36072688586c1a/README.md | 650M, 83.3 olmOCR-bench, GGUF exists; check model licence |
| 2 | Indra benchmarks | https://github.com/datalab-to/indra/blob/main/docs/benchmarks.md | ~1M-param CPU OCR; check licence before test |
| 2 | socr | https://github.com/r-uben/socr | Multi-engine OCR cascade via CLI with quality audit: our pattern |
| 2 | ParseBench leaderboard | https://llm-stats.com/benchmarks/parsebench | Enterprise pages incl. finance; agent-oriented parsing metric |
| 2 | Which benchmarks to trust | https://www.datalab.to/blog/which-parsing-benchmarks-to-trust | Benchmark flaws; vendor view, still useful checklist |
| 2 | DocOCR-Eval | https://arxiv.org/html/2607.16203v1 | Rank OCR tools without ground truth; useful for new banks |
| 2 | Real-world table parsing | https://arxiv.org/html/2608.09842v1 | Top parsers still fail real tables; diagnosis + correction |
| 3 | dots.ocr | https://github.com/rednote-hilab/dots.ocr | Multilingual layout+OCR VLM; GPU-oriented; check licence |
| 3 | MinerU licence issue | https://github.com/opendatalab/MinerU/issues/1078 | AGPL-3.0: **not allowed** in FeeLens |
| 3 | Marker | https://github.com/datalab-to/marker | Strong PDF-to-markdown; code licence per repo |
| 3 | Marker model licence | https://github.com/datalab-to/marker/blob/master/MODEL_LICENSE | Weights under separate terms; commercial limits, legal review needed |

## 2. Table structure and key-value extraction

| Rel | Item | Link | Takeaway |
|---|---|---|---|
| 1 | IE design space for layout-rich docs | https://arxiv.org/html/2502.18179v1 | Systematic LLM IE choices: input format, chunking, prompting |
| 2 | SLANet (PaddleOCR) | http://www.paddleocr.ai/v3.0.0/en/version3.x/module_usage/table_structure_recognition.html | CPU-friendly lightweight table structure model |
| 2 | TATR fine-tuned on FinTabNet | https://huggingface.co/microsoft/table-transformer-structure-recognition-v1.1-fin/blob/main/README.md | Table Transformer tuned on financial tables |
| 2 | FinTabNet | https://app.govspace.io/assets/fintabnet | S&P 500 annual-report tables with structure labels |
| 2 | SynFinTabs | https://www.semanticscholar.org/paper/SynFinTabs%3A-A-Dataset-of-Synthetic-Financial-Tables-Bradley-Roman/cf7c3c2290d4590368962e23e50b871318489f25 | 100k synthetic financial tables, perfect ground truth |
| 2 | Layout modality for table VLMs | https://arxiv.org/html/2505.17625v1 | Adding layout tokens improves VLM table understanding |
| 3 | PubTables-1M | https://arxiv.org/html/2110.00061v2.pdf | DETR table detection/structure baseline dataset |
| 3 | PubTables-1M in OTSL | https://huggingface.co/datasets/docling-project/PubTables-1M_OTSL-v1.1 | TableFormer training format from Docling team |
| 3 | FinTabNet annotation issues | https://www.researchgate.net/figure/An-example-table-from-HBI-2013-page-39pdf-in-the-FinTabNet-dataset-with-cell-bounding_fig2_368923317 | Inconsistent cell boxes: do not trust as sole gold |
| 3 | Curated TSR list | https://github.com/qyhou/curated-table-structure-recognition/blob/main/README.md | Index of table-structure methods and datasets |
| 3 | LayoutLMv3 | https://huggingface.co/docs/transformers/en/model_doc/layoutlmv3 | Classic KIE model; check weight licence before use |
| 3 | Visual IE approaches | https://github.com/SCUT-DLVCLab/Document-AI-Recommendations/blob/main/Approaches/approaches_vie.md | LayoutLMv3, Donut and end-to-end KIE overview |
| 3 | KIE datasets (FUNSD etc.) | http://www.paddleocr.ai/v2.9/en/datasets/kie_datasets.html | Public form datasets for key-value tests |
| 3 | DocVQA | https://openaccess.thecvf.com/content/WACV2021/papers/Mathew_DocVQA_A_Dataset_for_VQA_on_Document_Images_WACV_2021_paper.pdf | Document VQA benchmark incl. form questions |
| 3 | Form understanding survey | https://link.springer.com/article/10.1007/s10462-024-11000-0 | Survey of scanned-form understanding methods |

## 3. Small local VLMs / LLMs (CPU, 16 GB)

| Rel | Item | Link | Takeaway |
|---|---|---|---|
| 1 | Qwen3-VL-4B-Instruct GGUF | https://huggingface.co/Qwen/Qwen3-VL-4B-Instruct-GGUF | Our VLM; official GGUF for llama.cpp/Ollama |
| 1 | llama.cpp Qwen3-VL hi-res issue | https://github.com/ggml-org/llama.cpp/issues/17345 | High-res image flag ignored on CPU: verify small print |
| 1 | gpt-oss-20b on 16 GB | https://www.aiposthub.com/en/openai-gpt-oss-20b-local-hands-on-guide-apache-2-0-license-moe-with-only-3-6b-active-parameters-how-to-run-it-fastest-on-16gb-laptops-and-de-en-228158/ | Below 13.5 GB free it drops to 1-2 tok/s: not for 16 GB server |
| 2 | gpt-oss intro | https://openai.com/index/introducing-gpt-oss/ | 21B MoE, 3.6B active, Apache 2.0 |
| 2 | gpt-oss llama.cpp guide | https://github.com/ggml-org/llama.cpp/discussions/15396 | Real throughput numbers; RAM bandwidth is the bottleneck |
| 2 | Gemma 4 vs Qwen 3.5 | https://fluence.ai/blog/gemma-4-vs-qwen-3-5/ | 27-31B Q4 needs 16-20 GB: too big for our box |
| 2 | 16 GB laptop, no GPU | https://zenn.dev/ut_notes/articles/60e63974361a42?locale=en | Practical CPU-only limits on 16 GB |
| 2 | vLLM vs Ollama | https://tensormesh.ai/learn/vllm-vs-ollama/ | vLLM for batching servers; llama.cpp/Ollama for CPU single-node |
| 3 | Qwen3-VL-4B OCR fine-tune GGUF | https://huggingface.co/RushabhShah122000/qwen3-vl-4b-ocr-gguf | Community OCR tune; unvetted, idea for own fine-tune |
| 3 | gpt-oss CPU tokens/s thread | https://www.reddit.com/r/LocalLLaMA/comments/1o90eaj/gptoss_20b_with_8_vcpus_24_ghz_how_much_token_per/ | Real CPU-only speed reports |
| 3 | Gemma 4 guide | https://www.aibrew.io/blog/gemma-4-complete-guide | Model sizes and local setup |
| 3 | Granite Docling V2 hardware | https://cloudgpu.app/guides/which-gpu-for-granite-docling-v2 | 2B weights ~5.4 GB; 500M fits CPU easily |
| 3 | PaddleOCR-VL in Candle (Rust) | https://github.com/huggingface/candle/blob/e3e84bdddd7166561f862054a54a82fa49bde1b8/candle-examples/examples/paddleocr-vl/README.md | Python-free CPU inference path |

## 4. RAG for documents

| Rel | Item | Link | Takeaway |
|---|---|---|---|
| 1 | BM25 to Corrective RAG benchmark | https://arxiv.org/html/2604.01733v1 | BM25 beats dense; hybrid+rerank beats both by wide margin |
| 1 | Cross-encoder CPU efficiency | https://github.com/huggingface/sentence-transformers/blob/main/docs/cross_encoder/usage/efficiency.rst | ONNX/OpenVINO backends make reranking viable on CPU |
| 2 | Qdrant hybrid + rerank tutorial | https://qdrant.tech/documentation/tutorials-basics/reranking-hybrid-search/ | Reference implementation of dense+BM25+rerank |
| 2 | BGE vs mxbai reranker | https://faun.dev/toolbox/bge-reranker-vs-mxbai-rerank/ | Reranker choice and latency trade-off |
| 2 | ColPali / ColQwen | https://github.com/illuin-tech/colpali | OCR-free page retrieval, Apache 2.0; ColQwen3/3.5 variants |
| 2 | When to use graphs in RAG | https://arxiv.org/abs/2506.05690 | GraphRAG helps multi-hop only; often worse on simple lookup |
| 2 | Long context vs RAG | https://arxiv.org/html/2501.01880v1 | LC often beats RAG on QA when resources allow |
| 2 | RAG or LC, hybrid (Self-Route) | https://aclanthology.org/2024.emnlp-industry.66.pdf | Route per query: RAG first, LC fallback |
| 2 | Ragas | https://github.com/vibrantlabsai/ragas/blob/main/README.md | Faithfulness/context metrics; works with local LLM judge |
| 3 | ColPali reproducibility | https://arxiv.org/html/2505.07730v1 | Late interaction robust as corpus grows |
| 3 | ColPali on Vespa | https://blog.vespa.ai/retrieval-with-vision-language-models-colpali/ | How screenshot embeddings replace chunking |
| 3 | Agentic RAG survey | https://arxiv.org/abs/2501.09136 | Taxonomy of agentic RAG patterns |
| 3 | GraphRAG survey | https://arxiv.org/abs/2408.08921 | GraphRAG components and limits |
| 3 | RAG vs GraphRAG page-level | https://arxiv.org/html/2509.16780v3 | Page-level QA comparison; GraphRAG gain is small |
| 3 | ARES | https://github.com/stanford-futuredata/ares | Automated RAG eval with small labelled set |
| 3 | Claim-based RAG eval | https://github.com/ai4eic/EIC-RAG-Project/discussions/41 | Beyond Ragas: score per claim, fits fee atoms |

## 5. Multi-agent review, verification, judges, guardrails

| Rel | Item | Link | Takeaway |
|---|---|---|---|
| 1 | Verification patterns | https://hidekazu-konishi.com/entry/llm_output_verification_patterns.html | Grounding checks, cross-model review, citation enforcement layers |
| 1 | llama.cpp JSON-schema grammar | https://github.com/ggml-org/llama.cpp/blob/d01252fb5e5a67f1536cf58ee79f45c1c01a7a66/common/json-schema-to-grammar.cpp | Schema-constrained output for local agent |
| 2 | Factuality research map | https://papers.lunadong.com/area/factuality | Debate, abstention, claim-level checks; finance needs domain metrics |
| 2 | Heterogeneous multi-agent verification | https://openreview.net/forum?id=QYC5L04DGa | Five heterogeneous verifiers give high precision |
| 2 | Quantifying judge biases (ICML 2026) | https://icml.cc/virtual/2026/poster/61443 | Measure judge reliability before trusting scores |
| 2 | LLM-as-judge pitfalls | https://vadim.blog/llm-as-judge/ | Judges hallucinate confidence in finance; use deterministic checks |
| 2 | Structured decoding engines | https://blog.prompt20.com/posts/production-safety-guardrails/ | Outlines, XGrammar, guided decoding compared |
| 3 | Mandela effect in multi-agent systems | https://arxiv.org/html/2602.00428v1 | Same-model agents share errors: diversity required |
| 3 | Multi-agent debate fact-checking | https://github.com/SangyunLee1027/Code-for-Towards-Faithful-Explainable-Fact-Checking-via-Multi-Agent-Debate | MADR code for faithful explanations |
| 3 | LLM-as-judge handbook | https://www.ai-circle.org/resources/guides/llm-as-a-judge-handbook | When a judge is the right tool |
| 3 | CoT+RAG+self-consistency+self-verification | https://arxiv.org/html/2505.09031v1 | Combined techniques cut hallucination |
| 3 | Confidence-weighted self-consistency | https://aclanthology.org/2025.findings-acl.1030.pdf | Fewer samples for same accuracy |
| 3 | SAFE verifier | https://arxiv.org/html/2604.01993v3 | Evidence-grounded stepwise verification |
| 3 | NeMo Guardrails rails | https://techjacksolutions.com/ai-tools/nvidia/what-is-nvidia-nemo-guardrails/ | Input/output/execution rails; PII detectors listed |

## 6. Financial document extraction

| Rel | Item | Link | Takeaway |
|---|---|---|---|
| 1 | Multistage pipeline for long scanned financial docs | https://arxiv.org/abs/2604.26462 | Staged extraction for long scans: closest to our design |
| 1 | French financial tables vs VLMs | https://arxiv.org/abs/2602.10384 | Open VLMs 8B-124B struggle on FR financial tables |
| 1 | VLM templated extraction: robustness, cost, governance | https://arxiv.org/html/2609.15706v2 | Accuracy alone misleads; cost and governance matter |
| 2 | Fine-tuning VLMs for financial markdown | https://arxiv.org/abs/2508.05669 | Small fine-tuned VLM can beat large general ones |
| 2 | Benchmarks are not validation | https://arxiv.org/html/2607.28840v1 | System-level validation needed for finance LLM apps |
| 2 | PRIIPs transaction costs | https://www.regsquare.com/priips-transaction-cost | Explicit vs implicit transaction cost rules |
| 2 | Public PRIIPs KID sample | https://docs.fundconnect.com/GetDocument.aspx?clientid=i1g0xyvk-ztaq-jdr2-cm3y-0sshe4ukztmc&Isin=LU0826393067&lang=en-GB&type=PRIIPS%20KID&save=False | Real public KID for gold-set specimens |
| 2 | Morningstar fee trend | https://magazine.morningstar.com/issues/q3-2025/global-briefs | Asset-weighted fee 0.83% to 0.34% (2005-2024) |
| 3 | LEDGER | https://arxiv.org/abs/2606.13100 | Long-context annual-report grounding benchmark |
| 3 | V-FiLLM | https://arxiv.org/abs/2608.11047 | Verified financial reasoning benchmark |
| 3 | FinQA | https://www.alphaxiv.org/abs/2109.00122v3 | Numerical reasoning over reports; why no LLM arithmetic |
| 3 | FinanceBench | https://www.emergentmind.com/topics/financebench | QA with evidence strings on SEC filings |
| 3 | IFRS compliance multi-LLM | https://arxiv.org/html/2611.13595v1 | Ensemble classifier beats single LLM |
| 3 | AI for KID compliance | https://blog.outscale.com/en/ai-for-kid-priips-compliance-a-transformation-in-the-world-of-finance/ | Industry use of AI on KIDs |
| 3 | Full cost breakdown in KID | https://www.fitzpartners.com/full-cost-breakdown-cards-prips-kid-ignites-europe/ | Regulators push itemised cost disclosure |

## 7. Commercial baselines and fee-analysis competitors

| Rel | Item | Link | Takeaway |
|---|---|---|---|
| 1 | Textract vs Document AI vs Azure pricing | https://grooper.com/blog_posts/textract-vs-document-ai-vs-azure-vs-grooper/ | Tables ~$15, forms ~$50 per 1k pages; APIs are ingredients |
| 1 | Best parsing APIs: source traceability | https://landing.ai/guides/best-document-parsing-apis-2026 | Hyperscalers give boxes; field-to-source mapping is on you |
| 1 | 7 parsing APIs on real scans | https://dev.to/shricodev/i-tested-7-document-parsing-apis-on-real-scanned-pdfs-2026-code-and-results-3h2b | Reducto 0.982 field acc.; Mistral OCR hallucinated 3 fields |
| 2 | Cloud OCR comparison 2026 | https://imagetotable.ai/blog/google-vs-aws-vs-azure-ocr-2026 | Azure best on invoices; Textract 6 languages only |
| 2 | Mistral OCR alternatives / prices | https://readanydoc.com/docs/compare/mistral-ocr-alternatives/ | Reducto ~$0.01/page; LlamaParse $0.0015-0.0375/page |
| 2 | Tensorlake parsing benchmark | https://medium.com/@drguthals/benchmarking-the-most-reliable-document-parsing-api-b8065686daff | Vendor: Docling 63.8 TEDS on OmniDocBench tables |
| 2 | Claude PDF support | https://platform.claude.com/docs/en/build-with-claude/pdf-support | Hosted baseline; violates local-only default (ADR 0004) |
| 2 | Gemini document understanding | https://ai.google.dev/gemini-api/docs/document-processing | Hosted baseline; same privacy limit |
| 2 | True Wealth fees | https://www.truewealth.ch/en/blog/the-lowest-fees-in-switzerland | 0.25-0.50% digital manager: comparison anchor for proposals |
| 2 | getrates.ch broker compare | https://getrates.ch/en/brokers/compare | Swiss retail broker fee comparison, not portfolio audit |
| 2 | justETF CH broker comparison | https://www.justetf.com/en-ch/comparison/online-broker-comparison.html | Public CH custody/order fee bands |
| 3 | LlamaParse vs hyperscalers | https://www.llamaindex.ai/agents/llamaparse-vs-google-document-ai-azure-document-intelligence-and-amazon-textract | Vendor comparison of scope and evidence |
| 3 | Datalab (Chandra) | https://www.datalab.to/ | Hosted + open OCR; olmOCR-bench leaders |
| 3 | emewealth fee calculator | https://emewealth.io/en/tools/fee-cost-calculator/ | Generic fee-drag calculator; no document extraction |

No search result found a Swiss/EU tool that extracts fees from bank documents with evidence. That gap is FeeLens's niche (absence of evidence, not proof).

## 8. Benchmarking and evaluation frameworks

| Rel | Item | Link | Takeaway |
|---|---|---|---|
| 1 | promptfoo | https://www.promptfoo.dev/docs/getting-started/ | YAML eval matrix over providers/prompts; local |
| 2 | Eval tool comparison 2026 | https://www.promptquorum.com/local-llms/best-llm-evaluation-tools | promptfoo MIT, OpenAI-owned since 2026: governance note |
| 2 | Promptfoo/DeepEval/Ragas/Inspect in production | https://www.llms.blog/posts/llm-evaluation-frameworks-in-production-comparing-promptfoo-deepeval-ragas-and-inspect-architecture-metric-calibration-and-quality-gate-economics | Metric calibration and CI quality gates |
| 2 | Langfuse | https://github.com/langfuse/langfuse?ref=mikkipastel.com | Self-hostable traces + datasets; fits local-only |
| 2 | MLflow + Optuna | https://forums.developer.nvidia.com/t/pytorch-mlflow-optuna-experiment-tracking-and-hyperparameter-optimization/195104 | Optuna searches config space, MLflow logs runs |
| 2 | Hydra + Optuna + MLflow | https://www.linkedin.com/pulse/spotlight-hyperparameter-tuning-hydra-optuna-mlflow-mlops-klein-kz88e | Config composition for permutation grids |
| 3 | DeepEval vs Langfuse | https://deepeval.com/blog/deepeval-vs-langfuse | Pytest-style metrics vs observability platform |
| 3 | DSPy observability | https://github.com/stanfordnlp/dspy/blob/main/docs/docs/tutorials/observability/index.md | Prompt-program optimisation with traces |
| 3 | GEPA + MLflow prompt optimisation | https://www.linkedin.com/posts/dmatrix_mlflow-promptoptimzation-dspy-activity-7428092011578085376-hfwA | Automated prompt search for the expert agent |
| 3 | lm-evaluation-harness | https://github.com/EleutherAI/lm-evaluation-harness/blob/main/docs/README.md | Generic model benchmarks; low value for our task |
| 3 | RAG hyper-parameter optimisation example | https://github.com/sherifelmitwalli/tobacco-rag-evaluation | Domain RAG eval with config search |

## 9. Community discussion (Reddit, HN, Kaggle)

| Rel | Item | Link | Takeaway |
|---|---|---|---|
| 1 | Vendors rank themselves #1 | https://www.reddit.com/r/Rag/comments/1xy8zw5/vendors_ranked_their_own_document_parser_1_on_29/ | 29/33 vendor benchmarks crown the vendor |
| 2 | GLM-OCR vs DeepSeek-OCR-2 vs dots.mocr | https://www.reddit.com/r/Rag/comments/1vszftp/run_glmocr_deepseekocr2_and_dotsmocr_with_an/ | GLM-OCR cheaper/faster, less accurate |
| 2 | Local pipeline for complex PDFs, 16 GB | https://www.reddit.com/r/LocalLLaMA/comments/1pkeswa/best_local_pipeline_for_parsing_complex_medical/ | Same constraint as ours; practitioner choices |
| 2 | Local OCR 60% to 99% | https://www.reddit.com/r/LocalLLM/comments/1vgeea7/i_took_a_local_ocr_models_accuracy_from_60_to_99/ | Pre/post-processing beats model swaps |
| 2 | Why PDF extraction is a nightmare (HN) | https://news.ycombinator.com/item?id=43895183 | Column/row order failures; geometry matters |
| 2 | Cloud beats local on tables (HN) | https://news.ycombinator.com/item?id=40608667 | Counter-view: cloud quality higher, costly |
| 3 | Qwen3.5 vs Gemma 4 real use | https://www.reddit.com/r/LocalLLaMA/comments/1sbec70/qwen35_vs_gemma_4_benchmarks_vs_real_world_use/?tl=hi-latn | Benchmarks vs real-world gap |
| 3 | Key-value from invoices (r/ML) | https://www.reddit.com/r/MachineLearning/comments/1iqbeyc/document_extraction_r/ | KIE practitioner pain points |
| 3 | RAG vs long context (r/ML) | https://www.reddit.com/r/MachineLearning/comments/1fabu65/d_retrievalaugmented_generation_vs_longcontext/ | Debate on LC replacing RAG |
| 3 | Parser benchmark realism | https://www.reddit.com/r/tensorlake/comments/1op8t4l/we_built_the_document_parsing_benchmark_that/ | 99% on benchmarks can fail in production |
| 3 | Open-source extraction tool (HN) | https://news.ycombinator.com/item?id=42706867 | Self-hosted LLM extraction tooling |
| 3 | pypdfium2 discussion (HN) | https://news.ycombinator.com/item?id=43058201 | Licence trade-offs of PDF libraries |
| 3 | DocILE 2023 solution | https://ceur-ws.org/Vol-3497/paper-050.pdf | Business-doc KIE competition approach |
| 3 | ICDAR SROIE | https://rrc.cvc.uab.es/?ch=13&com=tasks | Receipt OCR+KIE challenge tasks |
| 3 | Kaggle Denoising Dirty Documents | https://kaggle.com/competitions/denoising-dirty-documents | Scan clean-up before OCR |

No Blind results surfaced in search.

Count: 140 unique links
