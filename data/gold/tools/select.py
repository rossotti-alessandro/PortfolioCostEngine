"""Pick the held-out gold pages (SC-17.18): one page per chosen public document, never an ocrbench page.

The ocrbench pages (data/specimens/ocrbench) were read while parsers were written, so they are a
regression floor. These pages come from documents no parser was tuned on, chosen so that every document
family FeeLens reads has gold: statements, ex-post cost reports, trade advices, mandate contracts, Swiss,
Italian and EU price lists, ex-ante cost disclosures, structured products, insurance wrappers,
factsheets and fund reports. For each document the page with the most fee lines (a fee word and a number
on one line) is taken; image-only pages and pages where that
heuristic picks a credit-card or contents page are chosen by eye (``PAGE``). Mandate contracts and
termsheets without a fee figure on the page stay in as negative pages: a reader must find nothing there.

Usage (from the repo root, backend env): ``cd backend && uv run python ../data/gold/tools/select.py``
Reads var/specimens (fetch.py, or the project corpus folder), writes data/gold/pages.json.
"""

from __future__ import annotations

import csv
import hashlib
import json
import re
import sys
from pathlib import Path

import pdfplumber

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "data" / "specimens" / "ocrbench"))
from select_pages import FEE_WORDS, NUMBER

FILES = ROOT / "var" / "specimens"
INDEX = Path(
    "/mnt/project-files/corpus/documents/index.csv"
)  # language and folder for files after the manifest
MANIFEST = ROOT / "data" / "reference" / "specimen_corpus.csv"
OUT = ROOT / "data" / "gold" / "pages.json"

# family -> documents. Family names say what the analyst holds, not the parser's DocType.
CHOSEN: dict[str, list[str]] = {
    "statement": ["sample-fidelity-uk-wealth-qpr.pdf"],
    "ex_post_report": [
        "sample-flatexat-expost.pdf",
        "sample-morningstar-portfolio-fee-report.pdf",
        "cr-moneyfarm-image.pdf",
    ],
    "trade_advice": ["sample-easybank-abrechnung.pdf"],
    "mandate_contract": [
        "terms-db-italia-gestione.pdf",
        "terms-rothschild-de-asset-mgmt-agreement.pdf",
        "terms-zurich-zivv-it.pdf",
    ],
    "tariff_ch": [
        "tariff-appkb-konditionen-anlageloesungen.pdf",
        "tariff-baloise-operazioni-investimento-it-2026.pdf",
        "tariff-baloise-600-1200-it.pdf",
        "tariff-bank-zweiplus-cash-preise-2024.pdf",
        "tariff-cash-ch-it-2501.pdf",
        "tariff-banque-wir-interets-conditions-2026.pdf",
        "tariff-bcj-prestations-financieres-2025.pdf",
        "tariff-bekb-execution-only-de.pdf",
        "tariff-bkb-konditionen-anlagegeschaeft.pdf",
        "tariff-blkb-preise-konditionen-private.pdf",
        "tariff-bordier-tarifs-2024.pdf",
        "tariff-cler-wertschriftengeschaeft-de.pdf",
        "tariff-corner-custodia-amministrazione-it-2022.pdf",
        "tariff-corner-tariffe-it.pdf",
        "tariff-db-suisse-deposit-2026-it.pdf",
        "tariff-alpian-fees-it.pdf",
        "tariff-gkb-preise-ueberblick-2026.pdf",
        "tariff-glkb-anlagegeschaeft-2026.pdf",
        "tariff-lukb-anlagegeschaeft-de.pdf",
        "tariff-migrosbank-depot-de.pdf",
        "tariff-okb-preisliste-2026.pdf",
        "tariff-postfinance-etrading-de.pdf",
        "tariff-raiffeisen-locarno-anlegen-de.pdf",
        "tariff-raiffeisen-locarno-investimenti-it.pdf",
        "tariff-rothschild-execution-only-en-2023.pdf",
        "tariff-sgkb-preise-anlagegeschaefte-2026.pdf",
        "tariff-shkb-depot-autonom-2026.pdf",
        "tariff-swissquote-fee-schedule-2018.pdf",
        "tariff-tkb-gebuehrentarif-anlagegeschaeft-2026.pdf",
        "tariff-ukb-anlagegeschaeft-de.pdf",
        "tariff-vontobel-eam-custody-it.pdf",
        "tariff-zkb-anlagegeschaeft-de.pdf",
        "tariff-zugerkb-e-invest-professionell.pdf",
        "tariff-zurich-invest-fee-schedule-2026.pdf",
    ],
    "tariff_it": [
        "tariff-banca-del-piemonte-titoli-it.pdf",
        "tariff-banca-patrimoni-sella-deposito-titoli-i01-it.pdf",
        "tariff-banca-profilo-deposito-titoli-it.pdf",
        "tariff-ca-indosuez-italy-deposito-titoli-it.pdf",
        "tariff-credit-agricole-italia-deposito-titoli-it.pdf",
        "tariff-intesa-eurizon-gp-linea-dedicata-it.pdf",
        "tariff-poste-bancoposta-deposito-titoli-it.pdf",
        "tariff-unicredit-conto-titoli-dt01-it.pdf",
    ],
    "tariff_eu": [
        "tariff-bnp-paribas-banque-privee-monaco-placements-fr.pdf",
        "tariff-efg-bank-von-ernst-preise-2025.pdf",
        "tariff-hsbc-private-bank-luxembourg-main-pricing-en.pdf",
        "tariff-ing-diba-wertpapier-plv-de.pdf",
        "tariff-trade-republic-preis-leistungsverzeichnis-de.pdf",
    ],
    "cost_disclosure": [
        "costs-bcf-lsfin-information-2026.pdf",
        "costs-gutzwiller-vv-traditionell-fidleg.pdf",
        "tariff-vpbank-flatfee-ch.pdf",
        "costs-swiss-life-am-finsa-fee-sheet-2024.pdf",
        "finsa-corner-informativa-lserfi-it.pdf",
        "tariff-postfinance-460-259-it.pdf",
        "costs-cassa-risparmio-orvieto-mifid-costi-oneri-it.pdf",
        "sample-kb-cz-cc-illustration.pdf",
    ],
    "sp_kid": [
        "kid-leonteq-swissquote-brc-richemont-baer-vat-it.pdf",
        "kid-juliusbaer-tracker-industrials-de.pdf",
        "kid-cic-autocall-eurostoxx-banks-fr.pdf",
        "kid-goldman-autocallable-participation-note-solactive-en.pdf",
    ],
    "sp_termsheet": [
        "ts-bcv-brc-logitech-lonza-abb-fr.pdf",
        "ts-zkb-brc-sap-en.pdf",
        "ts-vontobel-tracker-swissexnnr-de.pdf",
        "ts-raiffeisen-mbrc-baer-pgh-swissquote-en.pdf",
    ],
    "insurance": [
        "ikid-allianz-suisse-fondsgebundene-lv-einmalpraemie-de.pdf",
        "ikid-baloise-vie-luxembourg-life-plan-prime-unique-fr.pdf",
        "ikid-genertellife-premier-life-income-it.pdf",
        "ikid-intesa-sanpaolo-vita-patrimonio-stabilita-insurance-it.pdf",
        "dip-gamalife-g-solution-ramo-i-it.pdf",
        "ikid-liechtenstein-life-best-variable-invest-einmal-de.pdf",
    ],
}
# file -> page chosen by eye: image-only pages, and documents where the most fee lines sit on a
# credit-card, contents or explainer page instead of the investment fee table.
PAGE: dict[str, int] = {
    "sample-flatexat-expost.pdf": 1,
    "sample-easybank-abrechnung.pdf": 1,
    "terms-zurich-zivv-it.pdf": 4,
    "tariff-baloise-600-1200-it.pdf": 7,
    "tariff-blkb-preise-konditionen-private.pdf": 15,
    "tariff-gkb-preise-ueberblick-2026.pdf": 20,
    "tariff-okb-preisliste-2026.pdf": 12,
    "tariff-swissquote-fee-schedule-2018.pdf": 10,
    "tariff-poste-bancoposta-deposito-titoli-it.pdf": 2,
    "costs-bcf-lsfin-information-2026.pdf": 6,
    "finsa-corner-informativa-lserfi-it.pdf": 4,
    "tariff-postfinance-460-259-it.pdf": 2,
    "ts-zkb-brc-sap-en.pdf": 3,
}
# Pages whose fee table is a picture on top of some real text: no text-layer boxes for their figures.
FIGURES_IN_IMAGE = {"sample-flatexat-expost.pdf", "cr-moneyfarm-image.pdf"}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fee_lines(page) -> int:
    text = page.extract_text() or ""
    return sum(
        1 for ln in text.splitlines() if FEE_WORDS.search(ln) and NUMBER.search(ln)
    )


def best_page(path: Path) -> tuple[int, int, bool]:
    with pdfplumber.open(path) as pdf:
        best = (1, -1, False)
        for i, p in enumerate(pdf.pages[:60]):
            n = fee_lines(p)
            if n > best[1]:
                best = (i + 1, n, len(p.chars) > 50)
        return best


def main() -> None:
    lang = (
        {r["file"]: r["language"] for r in csv.DictReader(INDEX.open(encoding="utf-8"))}
        if INDEX.exists()
        else {}
    )
    man = {r["file"]: r for r in csv.DictReader(MANIFEST.open(encoding="utf-8"))}
    codes = {"English": "en", "German": "de", "French": "fr", "Italian": "it"}
    pages = []
    for family, files in CHOSEN.items():
        for file in files:
            path = FILES / file
            page, n, text = best_page(path)
            if file in PAGE:
                page = PAGE[file]
                with pdfplumber.open(path) as pdf:
                    n, text = (
                        fee_lines(pdf.pages[page - 1]),
                        len(pdf.pages[page - 1].chars) > 50,
                    )
            row = man.get(file, {})
            pid = (
                "g-"
                + re.sub(r"[^a-z0-9]+", "-", file.lower().removesuffix(".pdf"))[:58]
                + f"-p{page}"
            )
            pages.append(
                {
                    "id": pid,
                    "file": file,
                    "sha256": sha256(path),
                    "page": page,
                    "family": family,
                    "document_type": row.get("document_type") or "",
                    "language": row.get("language")
                    or codes.get(lang.get(file, ""), ""),
                    "issuer": row.get("issuer") or "",
                    "fee_lines": n,
                    "text_layer": text and file not in FIGURES_IN_IMAGE,
                    "origin": "public",
                }
            )
    OUT.write_text(
        json.dumps(pages, indent=1, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(f"{len(pages)} pages -> {OUT}")


if __name__ == "__main__":
    main()
