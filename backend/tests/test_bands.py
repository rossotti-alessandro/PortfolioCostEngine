"""Column-band headers and group rows added to a weak label (SYNTHETIC page built in code)."""

from __future__ import annotations

from pce.extraction import bands
from pce.extraction.layout import Cell, Line, PageInfo
from pce.extraction.models import Evidence, Fact


def _line(y: float, *cells: tuple[str, float, float]) -> Line:
    return Line(1, [Cell(t, (x0, y, x1, y + 8)) for t, x0, x1 in cells], "pdfplumber-text")


def _page() -> PageInfo:
    # SYNTHETIC price list: left-aligned titles over right-aligned figures, a group row over two rows
    lines = [
        _line(100, ("Service", 50, 90), ("Price in GBP", 221, 270), ("Minimum", 330, 370)),
        _line(120, ("Call money", 50, 100)),
        _line(140, ("up to 500,000", 60, 130), ("0.50%", 283, 302), ("150.00", 380, 402)),
        _line(160, ("above 500,000", 60, 130), ("0.25%", 283, 302), ("150.00", 380, 402)),
    ]
    return PageInfo(1, 600, 800, "pdfplumber-text", lines)


def _fact(value: str, bbox: list[float], label: str, field: str = "rate_pct") -> Fact:
    return Fact(
        key=f"t:{value}:{bbox[1]}",
        kind="fee_rule",
        field=field,
        label=label,
        value=value,
        evidence=Evidence(page=1, bbox=bbox, snippet=label),
    )


def test_band_header_and_group_row_are_appended_and_the_rule_label_is_kept():
    f = _fact("0.25", [283, 160, 302, 168], "above 500,000")
    assert bands.enrich([f], [_page()]) == 1
    assert f.label.startswith("above 500,000 | ")
    assert "Price in GBP" in f.label and "Call money" in f.label
    assert f.extra["label_rule"] == "above 500,000"
    assert f.value == "0.25"


def test_a_label_that_already_has_every_word_is_left_alone():
    f = _fact("0.50", [283, 140, 302, 148], "Call money up to 500,000 Service Price in GBP")
    assert bands.enrich([f], [_page()]) == 0
    assert "label_rule" not in f.extra


def test_a_fact_whose_box_holds_no_such_figure_is_left_alone():
    f = _fact("9.99", [283, 160, 302, 168], "above 500,000")
    assert bands.enrich([f], [_page()]) == 0


def _unit_page(row: str) -> PageInfo:
    lines = [
        _line(100, ("Type", 50, 90), ("Value", 221, 270)),
        _line(120, (row, 50, 160), ("0,70", 283, 302)),
    ]
    return PageInfo(1, 600, 800, "pdfplumber-text", lines)


def test_a_bare_figure_in_a_row_that_prints_the_percent_unit_is_a_rate():
    f = _fact("0.70", [283, 120, 302, 128], "Shares Comm. %", field="amount")
    bands.enrich([f], [_unit_page("Shares Comm. %")])
    assert f.field == "rate_pct" and f.extra["unit"] == "%" and f.value == "0.70"


def test_a_row_naming_both_a_currency_and_percent_keeps_the_amount():
    f = _fact("0.70", [283, 120, 302, 128], "Costs in CHF / in %", field="amount")
    bands.enrich([f], [_unit_page("Costs in CHF / in %")])
    assert f.field == "amount"
