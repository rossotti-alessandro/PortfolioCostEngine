"""A unit printed once at the start of a table row ("%", "€") is the unit of its bare numbers. SYNTHETIC."""

from __future__ import annotations

from pce.extraction import parsers
from pce.extraction.layout import Cell, Line, PageInfo
from pce.extraction.models import Evidence, Fact


def _line(y: float, *cells: tuple[float, str]) -> Line:
    return Line(1, [Cell(t, (x, y, x + 5 * len(t), y + 9)) for x, t in cells], "pdfplumber-text")


def _fact(value: str, x: float, y: float, **kw) -> Fact:
    return Fact(
        key=f"SYNTHETIC:{value}:{x}:{y}",
        kind="fee_mention",
        field=kw.pop("field", "amount"),
        label="SYNTHETIC line Balanced",
        value=value,
        evidence=Evidence(page=1, bbox=[x, y, x + 20, y + 9]),
        **kw,
    )


def _page() -> list[PageInfo]:
    lines = [
        _line(100, (30, "Balanced"), (150, "%"), (200, "0,20"), (300, "1,00")),
        _line(112, (150, "€"), (200, "2.000"), (300, "10.000")),
        _line(140, (30, "Custody fee"), (200, "0,30 %"), (300, "45")),  # the % belongs to one cell only
    ]
    return [PageInfo(1, 600, 800, "pdfplumber-text", lines)]


def test_row_stub_percent_makes_bare_numbers_rates_and_euro_gives_the_currency() -> None:
    facts = [
        _fact("0.20", 200, 100),
        _fact("1.00", 300, 100),
        _fact("2000", 200, 112),
        _fact("10000", 300, 112),
    ]
    parsers._row_stub_units(_page(), facts)
    assert [f.field for f in facts] == ["rate_pct", "rate_pct", "amount", "amount"]
    assert [f.currency for f in facts] == [None, None, "EUR", "EUR"]
    assert [f.value for f in facts] == ["0.20", "1.00", "2000", "10000"]  # never the number


def test_a_unit_inside_one_cell_is_not_a_row_unit_and_a_known_unit_stays() -> None:
    facts = [_fact("45", 300, 140), _fact("2000", 200, 112, currency="CHF")]
    parsers._row_stub_units(_page(), facts)
    assert (facts[0].field, facts[0].currency) == ("amount", None)
    assert facts[1].currency == "CHF"
