"""Price lists recognised by their fee rows when the title keywords miss them (SC-17.11). SYNTHETIC pages."""

from __future__ import annotations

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
