"""Price lists recognised by their fee rows when the title keywords miss them (SC-17.11). SYNTHETIC pages."""

from __future__ import annotations

import pytest

from pce.extraction.layout import Cell, Line, PageInfo
from pce.extraction.models import DocType
from pce.extraction.parsers import classify


def _page(rows: list[list[str]]) -> list[PageInfo]:
    lines = [
        Line(
            1,
            [
                Cell(t, (50.0 + 200 * i, 100.0 + 14 * n, 240.0 + 200 * i, 110.0 + 14 * n))
                for i, t in enumerate(r)
            ],
            "pdfplumber-text",
        )
        for n, r in enumerate(rows)
    ]
    return [PageInfo(1, 595.0, 842.0, "pdfplumber-text", lines)]


def test_price_list_without_a_title_keyword_is_recognised_by_its_fee_rows() -> None:
    rows = [["SYNTHETIC Bank AG", "Anlegen 2026"]]
    rows += [[f"Depotgebühr Stufe {i}", f"0.{i}0 % p.a."] for i in range(1, 6)]
    rows += [[f"Courtage Schweiz bis CHF {i}0 000", f"CHF {i}5"] for i in range(1, 6)]
    rows += [["Kontoführung", "CHF 60 pro Jahr"], ["Devisen", "0.50 %"]]
    assert classify(_page(rows)).doc_type == DocType.TARIFF


def test_a_title_phrase_of_a_swiss_price_list_is_recognised() -> None:
    assert classify(_page([["SYNTHETIC Bank", "Gebührentarif Anlagegeschäft"]])).doc_type == DocType.TARIFF


def test_a_kid_with_one_custody_sentence_stays_a_kid() -> None:
    rows = [["SYNTHETIC Key Information Document"], ["Composition of costs"], ["Custody fee 0.10%"]]
    assert classify(_page(rows)).doc_type == DocType.KID


def test_inner_page_of_an_insurance_kid_is_recognised_by_its_prescribed_headings() -> None:
    """SYNTHETIC: page 2 of a PRIIPs document carries no title, only the template's section headings."""
    rows = [["SYNTHETIC Leben AG"], ["Welche Kosten entstehen?"], ["Kosten im Zeitverlauf"]]
    rows += [
        ["Zusammensetzung der Kosten"],
        ["Einstiegskosten", "2,0 %"],
        ["Empfohlene Haltedauer: 20 Jahre"],
    ]
    assert classify(_page(rows)).doc_type == DocType.KID


def test_insurance_product_sheet_with_fee_rows_is_not_a_price_list() -> None:
    """SYNTHETIC: a life-insurance sheet prints "Tarif" and cost rows; its own vocabulary decides."""
    rows = [["SYNTHETIC Produktinformationsblatt", "Tarif FLV 2026"]]
    rows += [["Fondsgebundene Lebensversicherung"], ["Versicherungsnehmer", "SYNTHETIC Person"]]
    rows += [["Rückkaufswert nach 5 Jahren", "CHF 9 000"], ["Leistung im Todesfall", "CHF 20 000"]]
    rows += [["Verwaltungskosten", "0.50 % p.a."], ["Depotgebühr", "0.10 % p.a."]]
    assert classify(_page(rows)).doc_type == DocType.KID


def test_ex_ante_cost_sheet_is_a_cost_report() -> None:
    rows = [["SYNTHETIC Bank"], ["Beispielhafte Kosteninformation für den Kauf einer Aktie"]]
    rows += [["Auswirkung der Kosten auf die Rendite"], ["Dienstleistungskosten", "50,00 EUR", "1,00 %"]]
    assert classify(_page(rows)).doc_type == DocType.COST_REPORT


def test_english_price_list_page_without_title_is_recognised_by_its_priced_rows() -> None:
    rows = [["SYNTHETIC Private Bank"], ["Securities trading"]]
    rows += [[f"Up to {i}00,000", f"1.{i}0 %"] for i in range(1, 5)]
    rows += [["Delivery of securities", "CHF 100 per position"], ["Safekeeping", "0.25% p.a., min. CHF 200"]]
    rows += [["Tax statement", "CHF 150 per year"], ["Account closing", "USD 500 per item"]]
    assert classify(_page(rows)).doc_type == DocType.TARIFF


def test_one_word_many_documents_print_does_not_name_the_type() -> None:
    """SYNTHETIC: "transactions" on a mandate page is no account statement."""
    rows = [["SYNTHETIC Asset Management"], ["We review all transactions in the portfolio once a year."]]
    assert classify(_page(rows)).doc_type == DocType.UNKNOWN


@pytest.mark.parametrize(
    "total",
    [
        "Your Portfolio Value: $274,222.20",
        "Ending Account Value $376,640.29",
        "Valeur du portefeuille 25 219",
    ],
)
def test_a_statement_with_fee_disclosures_stays_a_statement(total: str) -> None:
    disclosures = [["Fees and charges are described below"]]
    disclosures += [[f"Your brokerage account: call 800-555-01{i:02d}"] for i in range(5)]
    assert classify(_page([["SYNTHETIC Broker"], [total]]) + _page(disclosures)).doc_type == (
        DocType.PORTFOLIO_STATEMENT
    )
