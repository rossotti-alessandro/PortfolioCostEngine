"""Document types named in Polish, Czech, Swedish and Danish (title or KID heading). SYNTHETIC pages."""

from __future__ import annotations

import pytest

from pce.extraction.layout import Cell, Line, PageInfo
from pce.extraction.models import DocType
from pce.extraction.parsers import classify


def _page(rows: list[str]) -> list[PageInfo]:
    lines = [
        Line(1, [Cell(t, (50.0, 100.0 + 14 * n, 400.0, 110.0 + 14 * n))], "pdfplumber-text")
        for n, t in enumerate(rows)
    ]
    return [PageInfo(1, 595.0, 842.0, "pdfplumber-text", lines)]


@pytest.mark.parametrize(
    ("title", "want"),
    [
        ("SYNTHETIC Příloha ceníku základních služeb", DocType.TARIFF),
        ("SYNTHETIC Tabela opłat i prowizji", DocType.TARIFF),
        ("SYNTHETIC Prislista för depåtjänster", DocType.TARIFF),
        ("SYNTHETIC Prisblad for formueforvaltning", DocType.TARIFF),
        ("SYNTHETIC Informacja o kosztach i opłatach ex ante", DocType.COST_REPORT),
        ("SYNTHETIC Vad är kostnaderna?", DocType.KID),
        ("SYNTHETIC Hvad er omkostningerne?", DocType.KID),
        ("SYNTHETIC Jaké jsou náklady?", DocType.KID),
        ("SYNTHETIC Jakie są koszty?", DocType.KID),
    ],
)
def test_title_names_the_type(title: str, want: DocType) -> None:
    assert classify(_page([title, "Opis usługi"])).doc_type == want
