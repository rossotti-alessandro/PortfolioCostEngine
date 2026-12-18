"""The optional local-model context step adds only printed headings and never touches a value. SYNTHETIC."""

from __future__ import annotations

from pce.extraction import vlm_context as vc
from pce.extraction.layout import Cell, Line, PageInfo
from pce.extraction.models import Evidence, Fact


def _line(y: float, *cells: tuple[float, str], size: float = 9.0) -> Line:
    """A text line; each word gets its own box, 5 pt per character (SYNTHETIC geometry)."""
    out = []
    for x, text in cells:
        words, off = [], 0
        for w in text.split(" "):
            words.append((off, (x + 5 * off, y, x + 5 * (off + len(w)), y + 9)))
            off += len(w) + 1
        out.append(Cell(text, (x, y, x + 5 * len(text), y + 9), words, size))
    return Line(1, out, "pdfplumber-text")


def _fact(value: str, x: float, y: float, label: str, field: str = "rate_pct") -> Fact:
    return Fact(
        key=f"{label}:{value}:{x}:{y}",
        kind="fee_mention",
        field=field,
        label=label,
        value=value,
        evidence=Evidence(page=1, bbox=[x, y, x + 25, y + 9], snippet=label),
    )


def _page() -> PageInfo:
    """SYNTHETIC price list: two band tables side by side under one section title, then a grid whose
    column headers have two levels and whose first column prints bare amounts under a currency header."""
    return PageInfo(
        1,
        600,
        800,
        "pdfplumber-text",
        [
            _line(100, (30, "SYNTHETIC mandate all-in fee")),
            _line(120, (30, "Fixed income"), (300, "Growth")),
            _line(135, (30, "Up to 1,000,000"), (150, "1.00 %"), (300, "Up to 1,000,000"), (420, "1.50 %")),
            _line(150, (30, "Over 1,000,000"), (150, "0.95 %"), (300, "Over 1,000,000"), (420, "1.44 %")),
            _line(180, (30, "Income")),
            _line(195, (30, "Up to 1,000,000"), (150, "1.20 %")),
            _line(300, (30, "Brokerage abroad"), size=12.0),  # a new section, set larger than a block title
            _line(320, (200, "Online orders"), (400, "Phone orders")),
            _line(335, (200, "Minimum EUR"), (410, "Rate")),
            _line(350, (30, "Austria"), (210, "15"), (410, "0.30 %")),
            _line(365, (30, "Belgium"), (210, "20"), (410, "0.35 %")),
        ],
    )


HEADINGS = """T | SYNTHETIC mandate all-in fee > Fixed income
T | SYNTHETIC mandate all-in fee > Growth
T | Income
T | Brokerage abroad
C | Online orders > Minimum EUR
C | Phone orders > Rate
C | Invented header > Performance fee
T | Custody fees never printed here
END"""


def _facts() -> list[Fact]:
    return [
        _fact("1.00", 150, 135, "Up to 1,000,000"),
        _fact("1.50", 420, 135, "Up to 1,000,000"),
        _fact("0.95", 150, 150, "Over 1,000,000"),
        _fact("1.44", 420, 150, "Over 1,000,000"),
        _fact("15", 210, 350, "Austria", "amount"),
        _fact("0.30", 410, 350, "Austria"),
        _fact("20", 210, 365, "Belgium", "amount"),
        _fact("1.20", 150, 195, "Up to 1,000,000"),
    ]


def test_titles_cover_the_block_under_them_and_side_by_side_tables_stay_apart() -> None:
    facts = _facts()
    values = [f.value for f in facts]
    vc.merge(facts, vc.parse(HEADINGS), _page())
    assert facts[0].label == "SYNTHETIC mandate all-in fee › Fixed income › Up to 1,000,000"
    assert facts[1].label == "SYNTHETIC mandate all-in fee › Growth › Up to 1,000,000"
    assert facts[3].label == "SYNTHETIC mandate all-in fee › Growth › Over 1,000,000"
    # a later block that looks like its neighbour shares the neighbour's section title
    assert facts[7].label == "SYNTHETIC mandate all-in fee › Income › Up to 1,000,000"
    assert [f.value for f in facts] == values  # a number is never changed, none is added


def test_two_level_column_header_and_its_unit() -> None:
    facts = _facts()
    vc.merge(facts, vc.parse(HEADINGS), _page())
    assert facts[4].label == "Brokerage abroad › Austria | Online orders Minimum EUR"
    assert (facts[4].field, facts[4].currency) == ("amount", "EUR")  # the header prints the unit
    assert facts[5].label == "Brokerage abroad › Austria | Phone orders Rate"
    assert facts[5].extra["vlm_context"]["label_rules"] == "Austria"  # the rules' label is kept for audit


def test_text_the_page_does_not_print_never_reaches_a_label() -> None:
    facts = _facts()
    vc.merge(facts, vc.parse(HEADINGS), _page())
    assert not any("Invented" in f.label or "Performance" in f.label or "Custody" in f.label for f in facts)


def test_a_word_inside_a_longer_heading_is_not_that_heading() -> None:
    """'Income' is printed inside 'Fixed income'; it must not become a title of its own there."""
    facts = _facts()[:1]
    vc.merge(facts, vc.parse("T | Income\nT | Fixed income\n"), _page())
    assert facts[0].label == "Fixed income › Up to 1,000,000"


def test_off_by_default_and_cache_mode_needs_no_server(monkeypatch, tmp_path) -> None:
    monkeypatch.delenv("PCE_VLM_CONTEXT", raising=False)
    facts = _facts()
    assert vc.apply(b"SYNTHETIC", facts, [_page()]) == 0
    assert facts[0].label == "Up to 1,000,000"
    monkeypatch.setenv("PCE_VLM_CONTEXT", "cache")
    monkeypatch.setenv("PCE_VLM_CONTEXT_DIR", str(tmp_path))
    monkeypatch.setattr(vc, "ask", lambda *a: (_ for _ in ()).throw(AssertionError("no model call")))
    assert vc.apply(b"SYNTHETIC", facts, [_page()]) == 0  # nothing stored: the rules' labels stand
    (tmp_path / f"{vc.page_key(b'SYNTHETIC', 1)}.txt").write_text(HEADINGS, encoding="utf-8")
    assert vc.apply(b"SYNTHETIC", facts, [_page()]) == 8


def test_model_server_must_be_loopback(monkeypatch, tmp_path) -> None:
    import pytest

    from pce.evaluation.factory.local_vlm import NotLoopback

    with pytest.raises(NotLoopback):
        vc.ask("http://example.com:8092", b"")


def test_a_row_label_the_model_listed_is_no_title_for_the_rows_under_it() -> None:
    """SYNTHETIC: 'Transfer in' has 'free' in the value column; it must not become a title of 'Austria'."""
    page = _page()
    page.lines.insert(6, _line(342, (30, "Transfer in"), (205, "free of charge")))
    facts = _facts()
    vc.merge(facts, vc.parse(HEADINGS + "\nG | Transfer in\n"), page)
    assert facts[4].label == "Brokerage abroad › Austria | Online orders Minimum EUR"


def test_heading_that_repeats_a_word_is_found_whole() -> None:
    """SYNTHETIC: 'fees ... fees' in one title: both occurrences belong to its box, so the title starts
    at the table's left edge and is a title, not a column header."""
    page = PageInfo(
        1,
        600,
        800,
        "pdfplumber-text",
        [
            _line(50, (30, "Broker fees and handling fees on shares")),
            _line(70, (30, "Market"), (150, "Minimum"), (300, "Handling")),
            _line(85, (30, "Austria"), (150, "15"), (300, "6,95")),
            _line(100, (30, "Belgium"), (150, "20"), (300, "3,95")),
        ],
    )
    facts = [_fact("15", 150, 85, "Austria", "amount"), _fact("6.95", 300, 85, "Austria", "amount")]
    facts += [_fact("20", 150, 100, "Belgium", "amount"), _fact("3.95", 300, 100, "Belgium", "amount")]
    vc.merge(facts, vc.parse("T | Broker fees and handling fees on shares\nC | Minimum\nC | Handling"), page)
    assert facts[1].label == "Broker fees and handling fees on shares › Austria | Handling"


def test_a_sentence_of_running_text_is_no_heading() -> None:
    text = "T | Please also refer to the notes below the table for further guidance and examples.\nT | Fees"
    assert vc.parse(text) == ["Fees"]


def test_block_title_comes_from_the_numbers_own_text_column() -> None:
    """SYNTHETIC: two text columns; the left one has a heading lower down than the right column's title.
    The right column's numbers keep their own title."""
    page = PageInfo(
        1,
        900,
        800,
        "pdfplumber-text",
        [
            _line(100, (30, "Bond trades"), (500, "Net trades")),
            _line(115, (500, "Up to 50,000"), (640, "0.75 %")),
            _line(130, (30, "Order size"), (500, "Over 50,000"), (640, "0.70 %")),
            _line(145, (30, "Up to 50,000"), (170, "0.55 %"), (500, "Over 100,000"), (640, "0.60 %")),
        ],
    )
    facts = [_fact("0.60", 640, 145, "Over 100,000"), _fact("0.55", 170, 145, "Up to 50,000")]
    vc.merge(facts, vc.parse("T | Bond trades\nT | Net trades\nC | Order size"), page)
    assert facts[0].label == "Net trades › Over 100,000"
    assert facts[1].label == "Bond trades › Order size › Up to 50,000"


def test_percent_header_split_over_two_lines_makes_bare_numbers_rates() -> None:
    """SYNTHETIC: the header prints '% of' above 'Investment'; the numbers under it are bare."""
    page = PageInfo(
        1,
        600,
        800,
        "pdfplumber-text",
        [
            _line(50, (30, "Breakdown of costs")),
            _line(70, (205, "% of"), (300, "Amount")),
            _line(80, (200, "Investment"), (300, "(GBP)")),
            _line(95, (30, "One-off costs"), (210, "5.50"), (300, "165.00")),
            _line(110, (30, "Ongoing costs"), (210, "0.53"), (300, "15.96")),
        ],
    )
    facts = [
        _fact("5.50", 210, 95, "One-off costs", "amount"),
        _fact("0.53", 210, 110, "Ongoing costs", "amount"),
    ]
    vc.merge(facts, vc.parse("T | Breakdown of costs\nC | % of Investment\nC | Amount (GBP)"), page)
    assert [f.field for f in facts] == ["rate_pct", "rate_pct"]
    assert facts[0].value == "5.50"


def test_a_footnote_in_small_print_is_no_title() -> None:
    """SYNTHETIC: the model listed a footnote that stands between two tables."""
    page = _page()
    page.lines.insert(5, _line(280, (30, "Free with the SYNTHETIC package"), size=6.0))
    facts = _facts()
    vc.merge(facts, vc.parse(HEADINGS + "\nT | Free with the SYNTHETIC package"), page)
    assert not any("Free with" in f.label for f in facts)


def test_a_percent_sign_in_a_cell_of_its_own_is_the_next_column_not_this_headers_unit() -> None:
    """SYNTHETIC: sub-columns 'amount' and '%' under 'Bonds'; the model wrote them as one header."""
    page = PageInfo(
        1,
        600,
        800,
        "pdfplumber-text",
        [
            _line(70, (200, "Bonds")),
            _line(82, (200, "amount"), (245, "%")),
            _line(95, (30, "One-off charges"), (200, "500"), (245, "0.50")),
            _line(110, (30, "Ongoing charges"), (200, "100"), (245, "0.10")),
        ],
    )
    facts = [
        _fact("500", 200, 95, "One-off charges", "amount"),
        _fact("100", 200, 110, "Ongoing charges", "amount"),
    ]
    vc.merge(facts, vc.parse("C | Bonds amount %"), page)
    assert [f.field for f in facts] == ["amount", "amount"]
