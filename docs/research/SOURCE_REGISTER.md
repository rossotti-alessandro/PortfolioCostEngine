# Source register

Checked 2026-11-06. **Status** values: `read` = text fetched and read in this pass; `partial` = fetched but only part readable; `listed` = URL found, content not read; `failed` = could not fetch (reason given); `kit-only` = cited by the ChatGPT kit, not re-checked here. Nothing marked `listed`, `failed` or `kit-only` should be quoted to a client.

## Client and regulator

| id | Issuer | What | URL | Status | Key facts used | Caveat |
|---|---|---|---|---|---|---|
| SRC-SC-WEB | Safe Capital Management SA | Website: home, history, team, wealth management, contact | https://safecapital.ch/it/ | read | "Società di gestione patrimoniale indipendente"; footer "authorized by FINMA and Supervised by OSIF"; AUM 1 Bn at 31.12.2025; 50+ partner custodians/insurers; manager for life insurers; "PMS Integrato" with cost monitoring | Self-declared marketing |
| SRC-MH-SCM | Moneyhouse (SOGC data) | Safe Capital Management SA register entry | https://www.moneyhouse.ch/en/company/safe-capital-management-sa-19662715911 | read | UID CHE-381.156.096; registered 06.04.2012; capital CHF 250'000; Lugano; purpose includes asset management, investment advice, portfolio analysis | Secondary aggregator of official SOGC data |
| SRC-MH-SCH | Moneyhouse (SOGC data) | Safe Capital Holding SA | https://www.moneyhouse.ch/en/company/safe-capital-holding-sa-13971358531 | read | UID CHE-291.799.912; registered 08.10.2013; former names Galafin Suisse SA, Safe Asset Management SA | |
| SRC-FINMA-VVTR | FINMA | List of portfolio managers and trustees licensed by FINMA (PDF, updated 27.10.2026, 69 pages; XLSX also published) | https://www.finma.ch/en/~/media/finma/dokumente/bewilligungstraeger/pdf/vvtr.pdf | partial | Pages A–N read; "S" pages not reachable by our tools | **Safe Capital's licence not independently confirmed.** Open the XLSX and search "Safe Capital" (5 minutes, manual) |
| SRC-FINMA-PUBLIC | FINMA | Authorised institutions search | https://www.finma.ch/en/finma-public/authorised-institutions-individuals-and-products/ | partial | Dynamic search; not run | Manual check |
| SRC-BDO-FINMA-RS | BDO Switzerland | Commentary on FINMA circular "Verhaltenspflichten nach FIDLEG/FIDLEV" (draft 15 May 2024) | https://www.bdo.ch/de-ch/publikationen/finma-rundschreiben-%C2%ABverhaltenspflichten-nach-fidleg-fidlev-e2e9211f3ef54b798cd507501dc0b880 | read | Info duties Art. 8 FinSA / Art. 7 FinSO; retrocessions Art. 26 FinSA / Art. 29 FinSO; pro-forma waiver insufficient; parameters and bandwidths in contract; detailed statement free on request | Commentary on a consultation draft, not the final circular |
| SRC-FINSA | Swiss Confederation | FinSA SR 950.1 / FinSO SR 950.11 | https://www.fedlex.admin.ch/eli/cc/2019/758/en | failed | Fedlex returns a JavaScript shell to our tools | Article quotes must be checked in a browser |
| SRC-FADP | Swiss Confederation | FADP SR 235.1 / O-FADP | https://www.fedlex.admin.ch/eli/cc/2022/491/en | failed | Same | Same |
| SRC-STG | Swiss Confederation | Stamp Duty Act SR 641.10 | https://www.fedlex.admin.ch/eli/cc/1974/11_11_11/de | failed | Same; rates in taxonomy are from domain knowledge | To verify |
| SRC-MWSTG | Swiss Confederation | VAT Act SR 641.20 | https://www.fedlex.admin.ch/eli/cc/2009/615/de | failed | Same | To verify |
| SRC-FDPIC-AI | FDPIC | AI and data protection (24 Sep 2025) | https://www.edoeb.admin.ch/en/ai-and-data-protection | read | FADP "directly applicable to AI-supported data processing"; transparency on purpose and data sources; DPIA "in high-risk cases" | |
| SRC-FDPIC-ADEQ | FDPIC | Adequacy | https://www.edoeb.admin.ch/en/adequacy | read | Federal Council decides adequacy (Art. 16 para. 1 FADP); list in Annex 1 O-FADP | US status not on this page |
| SRC-FDPIC-CLOUD | FDPIC | Cloud processing; outsourcing | https://www.edoeb.admin.ch/en/data-processing-in-the-cloud | kit-only | Controller stays responsible for processor | |

## Banks and custodians

| id | Issuer | What | URL | Status | Key facts used | Caveat |
|---|---|---|---|---|---|---|
| SRC-JB-LUX | Bank Julius Baer Europe S.A. | Schedule of prices, banking and custody, June 2025 (PU00505EN) | https://www.juliusbaer.com/fileadmin/legal/schedule-of-prices-and-services-banking-and-custody.pdf | read | Custody 0.300/0.250/0.200/0.150% cumulative bands by EUR 5/10/20m, month-end average, min EUR 360/quarter; equity brokerage 1.5% (EU/CH/US, ≤50k) down to 0.4% (>1m), min EUR 200; FX spot up to 3.0%; structured products up to 5.0%; transfer out EUR 100/position; all fees ex VAT | **"For clients booked in Luxembourg only."** Use as a schema example, never as Swiss pricing |
| SRC-SQ-FEES | Swissquote | Account fees | https://www.swissquote.com/en-ch/private/trade/pricing/commissions/account-fees | read | Custody CHF 20–50 per quarter by bracket, +0.0075%/quarter above CHF 1m; "The VAT of 8.1% is applied to custody fees"; transfer out CHF 50/position electronic; tax statement CHF 85 | Retail online bank list price |
| SRC-SQ-COMM | Swissquote | Trading commissions overview | https://www.swissquote.com/en-ch/private/trade/pricing/commissions | read | Stocks/ETFs from CHF 3; funds and structured products from CHF 9; FX from 0.95% | Headline "from" prices only |
| SRC-BS-TARIFF | BancaStato (Ticino) | Servizi e prezzi, valid from 1 Oct 2026 | https://www.bancastato.ch/DMS/prodottieservizi/PUBLIC-ServiziPrezziBancaStato.pdf | partial | "I prezzi sono indicati IVA esclusa"; FX differential on payments 2.30% up to CHF 5'000 falling to 0.25% above CHF 1m; "Differenziale del 2% sul tasso di mercato" on FX cash; securities custody and brokerage not in this document | Securities tariff is a separate sheet |
| SRC-BS-MANDATE | BancaStato | Discretionary mandate page | https://www.bancastato.ch/clienti-individuali/investimenti/servizi/gestione-patrimoniale | read | Mandate is all-inclusive: flat quarterly fee "include tutte le spese necessarie quali commissioni di borsa, commissione di gestione e tasse di custodia"; minimum CHF 50'000 (fund-only) / 200'000 | Rate not published |
| SRC-UBS-GUIDE | UBS Switzerland | How to read your UBS statement | (long URL, see kit `sources/official_sources.csv`) | kit-only | Kit says quarterly current-account fees are excluded from the securities transaction list | Re-check before quoting |
| SRC-UBS-WEB | UBS Switzerland | UBS Manage / UBS Advice pages | https://www.ubs.com/ch/en/services/investments/manage-overview.html | read | No public fee figures | UBS mandate pricing is not public online |
| SRC-UBS-PSN | UBS | PSN Light CSV format description v3.2 (2024) | (kit) | kit-only | MT535/536/590/940 feed formats | For authorised external asset managers |
| SRC-LGT-PRO | LGT | SmartBanking Pro | https://www.lgt.com/global-en/lgt-smartbanking-pro | kit-only (our fetch failed) | PDF + XML index; SFTP e-data | |
| SRC-IBKR | Interactive Brokers | Reporting | https://www.interactivebrokers.com/en/whyib/reporting.php | kit-only | Flex queries XML | Contrast case |

## Product cost data

| id | Issuer | What | URL | Status | Key facts used | Caveat |
|---|---|---|---|---|---|---|
| SRC-PRIIPS-653 | European Union | Delegated Reg. (EU) 2017/653, consolidated 01/01/2023 | https://eur-lex.europa.eu/eli/reg_del/2017/653/oj | read (Art. 5) | Composition of costs: one-off (entry/exit), recurring (portfolio transaction costs; other recurring), incidental (performance fees, carried interest), all in % | Annex VI/VII not read verbatim |
| SRC-SSPA-COST | SSPA | Guideline on calculation and disclosure of costs of structured products (16 Oct 2019, in force 21 Nov 2019) | https://sspa.ch/wp-content/uploads/2020/08/20191016-svsp-ter-kostenkonzept-richtlinie_finalversion.pdf | read | Entry cost = price minus fair value; exit costs usually only before maturity; most products have no incidental costs; issuers publish daily cost data free on a website (ISIN, entry/exit ex post, ongoing ex post) | No explicit "distribution fee" wording |
| SRC-SSPA-MAP | SSPA | Swiss Derivative Map 2026 | https://sspa.ch/wp-content/uploads/2026/01/de_sspaswissmap_2026.pdf | listed | Product type codes (e.g. 1230 Barrier Reverse Convertible) | No cost data; useful for classification |
| SRC-ESMA-SRP | ESMA | Market report: costs and performance of EU retail investment products (ESMA50-1949966494-4065, 2026), structured retail products section | https://www.esma.europa.eu/sites/default/files/2026-03/ESMA50-1949966494-4065_Market_Report_-_Costs_and_Performance_of_EU_Retail_Investment_Products.pdf | read (2026-12-03) | 13,891 SRP KIDs issued 2024; median summary cost indicator 0.8 % a year over the holding period (IT, FR, DE 0.6–0.7 %); costs mostly entry costs, recurring in < 3 %. Chart MR-CP.34: autocall, barrier reverse and reverse convertibles 10th–90th percentile ≈ 0.2–1.6 % a year. FeeLens SC-7.27 uses 0.20–1.60 % a year for a structured product whose KID is missing | EU products; percentiles read from a chart (±0.1 pp); Swiss products not in the sample |
| SRC-ESMA-TRV-SPREAD | ESMA | TRV Risk Monitor No. 2, 2025 (ESMA50-1949966494-3846), chart 7 "EU equity bid-ask spread" | https://www.esma.europa.eu/sites/default/files/2025-09/ESMA50-1949966494-3846_TRV_2_2025.pdf | read (2026-12-03) | Median quoted spread of the EEA30 constituents of STOXX Europe Large 200: about 6–10 bps Jun 2023–Jun 2025, peaks near 16 bps in April 2025. SC-7.27 half-spread for direct equities 0.03–0.08 % per trade | Large caps only, read from a chart: small and mid caps cost more, so the high end may understate them |
| SRC-BIT-ETF-SPREAD | Borsa Italiana | ETFplus "Analisi degli spread", October 2026 | https://www.borsaitaliana.it/etf/statistiche/analisideglispread/ottobre2026.pdf | read (2026-12-03) | Market spread to trade EUR 25,000 from 1-minute book snapshots: all ETFs 0.14 % (AUM-weighted), segments from 0.03 % (liquidity) to 0.93 % (credit indices). SC-7.27 half-spread for ETFs 0.015–0.465 % per trade | One venue, one month; refresh yearly |
| SRC-MSRB-SPREAD | MSRB (Wu, Ostroy) | A comparison of transaction costs for municipal securities and other fixed-income securities, March 2025, table 5 (TRACE data) | https://www.brookings.edu/wp-content/uploads/2025/05/Wu_Comparison-of-Transaction-Costs-FINAL.pdf | read (2026-12-03) | US corporate bond customer effective spread Jan 2023–Jun 2024: 46.6 bps for trades of USD 100k par or less, 21.0 bps 100k–1m, 21.2 bps 1m and over. SC-7.27 half-spread for bonds 0.106–0.233 % per trade | US data: European OTC bond mark-ups are not published; replace when a European source exists |
| SRC-ECH-0196 | eCH (Swiss e-government standards) | eCH-0196 v2.2 E-Steuerauszug (tax statement), XSD namespace http://www.ech.ch/xmlns/eCH-0196/2 | https://ech.ch/de/standard-uebersicht (v1.0 text: https://www.ech.ch/sites/default/files/dosvers/hauptdokument/STAN_f_REP_2016-02-25_eCH-0196_V1.0_Relev%C3%A9%20fiscal%20%C3%A9lectronique.pdf) | listed (2026-12-03) | XML attached to the tax statement PDF and printed as PDF417 barcodes. Per payment: lumpSumTaxCreditAmount (foreign tax withheld, CHF) and nonRecoverableTaxAmount (creditable in CH via DA-1); expense type 17 = withheld tax neither creditable nor reclaimable. SC-7.28 reads the attached XML | Barcode-only statements not read yet (needs a barcode reader) |
| SRC-AMAS-TER | AMAS | TER guideline, valid from 1 Jan 2022 | https://www.am-switzerland.ch/de/selbstregulierung/richtlinien-gueltig-ab-1-januar-2022 | partial | Guideline exists | PDF not retrieved; TER scope to verify (commonly excludes transaction costs) |
| SRC-SFD | SIX Financial Information | swissfunddata.ch | https://www.swissfunddata.ch/sfdpub/anlagefonds | read | Free FINMA-recognised publication platform for fund documents; professional data vendors may not "systematisch extrahieren, scrapen oder kommerziell verwerten" without SIX consent | **No automated scraping for a commercial tool** |
| SRC-OPENFIGI | Bloomberg / OpenFIGI | API docs | https://www.openfigi.com/api/documentation | read | Identity mapping only, no costs; 25 req/min without key, 250 with key | Sending a client's ISIN list leaks portfolio composition to a third party; batch with decoys or use catalog first |
| SRC-ECB-EXR | European Central Bank | Euro foreign exchange reference rates, SDMX data API (series EXR.D.<ccy>.EUR.SP00.A) | https://data-api.ecb.europa.eu/service/data/EXR/D.USD+CHF.EUR.SP00.A?format=csvdata | read (2026-11-26) | Daily reference rate around 14:15 CET on TARGET days; units of currency per 1 EUR; FeeLens crosses through EUR (SC-7.11) | Reference mid, not the bank's applied rate; weekends and holidays have no fixing (7-day lookback); request carries currency codes and dates only |
| SRC-CH-STG | Swiss Confederation (secondary: Wikipedia, Financial transaction tax § Switzerland) | Federal Stamp Duty Act (StG, SR 641.10) art. 16-17: securities transfer tax | https://www.fedlex.admin.ch/eli/cc/1974/11_11_11/de ; https://en.wikipedia.org/wiki/Financial_transaction_tax#Switzerland | read secondary (2026-11-26); statute page not machine-readable, to confirm by hand | 0.15% on Swiss and 0.3% on foreign securities when a Swiss securities dealer is party; half per party, so FeeLens estimates the client's 0.075% / 0.15% (SC-7.23) | Many exemptions (Eurobonds and foreign-currency bonds, new issues, money-market paper): the estimate is an upper bound per trade; options and futures not taxable |
| SRC-FINDATEX | FinDatEx | EMT / EPT templates | https://www.findatex.eu | partial | EMT V4.x carries MiFID cost fields; EPT carries PRIIPs data | Access via data vendors or manufacturers; field list to read |
| SRC-ESMA-QA | ESMA | MiFID II investor protection Q&A on ex-post cost disclosure | https://www.esma.europa.eu/publications-data/questions-answers/2024 | kit-only | EU annual aggregated costs in amount and % | EU, design reference only |
| SRC-KID-TRP | T. Rowe Price via swissfunddata | Example PRIIPs KID LU0860350064 | https://swissfunddata.ch/sfdpub/docs/prp-83400_01_05-20260218-en.pdf | kit-only | Example of share-class cost table | |

## Market cost references

Checked 2026-12-03 for SC-2.6. How they may be used: [MARKET_COST_BANDS.md](MARKET_COST_BANDS.md).

| id | Issuer | What | URL | Status | Key facts used | Caveat |
|---|---|---|---|---|---|---|
| SRC-ESMA-CP-2026 | ESMA | Costs and Performance of EU Retail Investment Products 2025, ESMA50-1949966494-4065, 3 Mar 2026 | https://www.esma.europa.eu/sites/default/files/2026-03/ESMA50-1949966494-4065_Market_Report_-_Costs_and_Performance_of_EU_Retail_Investment_Products.pdf | read | UCITS ongoing charges 2020-2024: equity 1.38%, bond 0.87%, mixed 1.47%, equity ETF 0.22%; SRP median SCI 0.8% | Product layer L4 only; EU averages, not Swiss |
| SRC-MONEYLAND-AM-2026 | moneyland.ch | Swiss Asset Management Study 2026, 27 Aug 2026 | https://www.moneyland.ch/en/swiss-asset-management-study-2026 | read | Five cheapest mandates per size: CHF 1m with advisor CHF 7,500-15,500/yr; without advisor 4,100-6,200 | Cheapest offers only; mandate fee + TER, no FX, exchange fees or stamp duty; no licence stated |
| SRC-CONSOB-RISP-2024 | Consob | Risparmio retail e risparmio amministrato presso le banche, Dec 2024 | https://www.consob.it/documents/d/area-pubblica/202412_or_risparmio-amministrato-banche | failed | none | Bot challenge on automated fetch; read in a browser before use |

## Technology

| id | Project | Version seen | License | URL | Status |
|---|---|---|---|---|---|
| SRC-DOCLING | Docling | 2.148.0 (5 Nov 2026) | MIT | https://pypi.org/project/docling/ | read |
| SRC-PYMUPDF | PyMuPDF | 2.0 | **AGPL-3.0** or commercial (Artifex) | https://pypi.org/project/PyMuPDF/ | read |
| SRC-PDFPLUMBER | pdfplumber | 0.11.10 | MIT | https://pypi.org/project/pdfplumber/ | read |
| SRC-CAMELOT | camelot-py | 2.0.0 (4 Jun 2026) | MIT | https://pypi.org/project/camelot-py/ | read |
| SRC-PADDLE | PaddleOCR (PP-StructureV3, PaddleOCR-VL-1.6) | 3.7.0 (11 Jun 2026) | Apache-2.0 | https://pypi.org/project/paddleocr/ | read |
| SRC-TESSERACT | Tesseract | 5.x | Apache-2.0 | https://github.com/tesseract-ocr/tesseract | read |
| SRC-OCRMYPDF | OCRmyPDF | not captured | MPL-2.0 | https://github.com/ocrmypdf/OCRmyPDF | read |
| SRC-MARKER | Marker | not captured | Code Apache-2.0; **weights OpenRAIL-M, free only under USD 5M revenue/funding** | https://github.com/datalab-to/marker | read |
| SRC-MINERU | MinerU | 4.x (summary) | Apache-2.0 + extra terms (attribution for online services; MAU/revenue caps) | https://github.com/opendatalab/MinerU | read |
| SRC-UNSTRUCTURED | Unstructured | not captured | Apache-2.0 | https://github.com/Unstructured-IO/unstructured | read |
| SRC-OPENAI-DATA | OpenAI | API data controls | https://developers.openai.com/api/docs/guides/your-data | read | EEA+Switzerland region and zero retention need OpenAI approval; abuse logs kept up to 30 days by default |
| SRC-DOCLAYNET | DocLayNet v1.2 (IBM), layout ground truth | test split, HF `docling-project/DocLayNet-v1.2` (16 Dec 2026) | CDLA-Permissive-1.0 | https://huggingface.co/datasets/docling-project/DocLayNet-v1.2 | read; used by the layout bench (SC-5.37), pages kept in git-ignored `var/` |
| SRC-HERON | Docling layout model heron (RT-DETRv2) and its ONNX export | `docling-project/docling-layout-heron-onnx` (16 Dec 2026) | Apache-2.0 | https://huggingface.co/docling-project/docling-layout-heron-onnx | read; measured in DOCUMENT_STRUCTURE.md, not shipped |
| SRC-E5-SMALL | multilingual-e5-small, text embeddings (Microsoft) | `intfloat/multilingual-e5-small` at `614241f`, int8 ONNX, 118 MB | MIT | https://huggingface.co/intfloat/multilingual-e5-small | read; measured in QA_SEARCH.md, shipped in the image |
| SRC-MMARCO-MINILM | mmarco-mMiniLMv2-L12-H384-v1, multilingual reranker | `cross-encoder/mmarco-mMiniLMv2-L12-H384-v1` at `1427fd6`, int8 ONNX, 119 MB | Apache-2.0 | https://huggingface.co/cross-encoder/mmarco-mMiniLMv2-L12-H384-v1 | read; measured in QA_SEARCH.md, shipped in the image; trained on MS MARCO translations, whose terms name non-commercial research (see QA_SEARCH.md) |

## Open verification list

1. Safe Capital in the FINMA list (XLSX) and OSIF member list. **Owner: Ale or Massimo, manual.**
2. FinSA Art. 8, 16, 26 and FinSO Art. 7, 29 wording (Fedlex in a browser).
3. Stamp duty rates and split (StG Art. 13–17) and VAT treatment of custody vs asset management for Swiss vs foreign clients (MWSTG Art. 8, 21; ESTV MWST-Branchen-Info 14).
4. AMAS TER scope (transaction costs, performance fee).
5. Anthropic commercial terms on data retention and region (our fetch failed).
6. Real anonymised client documents from Massimo (the only way to validate the document taxonomy against Safe Capital's actual prospects).
