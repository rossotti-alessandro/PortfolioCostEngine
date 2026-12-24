"""Figures in running text: labelled by their sentence, not by the line they happen to sit on. SYNTHETIC."""

from __future__ import annotations

from pce.extraction import finder
from pce.extraction.layout import Cell, Line, PageInfo


def _at(rows: list[tuple[float, list[tuple[str, float]]]], size: float = 8) -> PageInfo:
    """A page from (y, [(text, x)]) rows; a cell is as wide as its text."""
    lines = [
        Line(1, [Cell(t, (x, y, x + 4 * len(t), y + size), size=size) for t, x in cells], "pdfplumber-text")
        for y, cells in rows
    ]
    return PageInfo(1, 600, 800, "pdfplumber-text", lines)


def _facts(page: PageInfo) -> dict[str, tuple[str, str]]:
    return {f.value: (f.label, f.evidence.snippet or "") for f in finder.find_fees([page])}


def test_figure_in_a_wrapped_sentence_is_labelled_by_the_sentence_and_the_column_title():
    # SYNTHETIC: a cost table with an explanatory text column; the sentence wraps and hyphenates
    page = _at(
        [
            (100, [("Description", 40), ("Example", 200), ("Explanatory text", 300)]),
            (
                120,
                [("Entry costs", 40), ("4,50 %", 200), ("The entry costs of the sample order come to", 300)],
            ),
            (129, [("about EUR 4’500 and are charged once at pur-", 300)]),
            (138, [("chase. The yearly custody charge is then", 300)]),
            (147, [("nearly EUR 250 for the whole sample portfolio.", 300)]),
        ]
    )
    got = _facts(page)
    label, snippet = got["4500"]
    assert "Explanatory text" in label and "Entry costs" in label
    assert "entry costs of the sample order come to" in label
    assert "charged once at purchase." in snippet
    label, snippet = got["250"]
    assert "yearly custody charge is then" in label
    # the table's own figure keeps its row label and column title
    assert got["4.50"][0].endswith("Entry costs | Example")


def test_a_line_of_a_paragraph_is_not_the_title_of_the_table_under_it():
    # SYNTHETIC
    page = _at(
        [
            (60, [("Securities account", 40)]),
            (80, [("The prices below apply to every account that is kept", 40)]),
            (89, [("with the bank and are booked at the end", 40)]),
            (98, [("of each quarter.", 40)]),
            (120, [("Custody fee", 40), ("0,25 %", 300)]),
        ]
    )
    assert _facts(page)["0.25"][0] == "Securities account › Custody fee"


def test_stacked_row_labels_of_a_table_are_not_a_paragraph():
    # SYNTHETIC: short labels of different widths, each with its own figure
    page = _at(
        [
            (100, [("Brokerage fee Switzerland 0,80 %", 40)]),
            (109, [("Brokerage fee Europe and North America 1,20 %", 40)]),
            (118, [("Brokerage fee Asia 1,50 %", 40)]),
            (127, [("Brokerage fee other markets worldwide 1,90 %", 40)]),
        ]
    )
    got = _facts(page)
    assert got["1.20"][0] == "Brokerage fee Europe and North America"
    assert got["1.50"][0] == "Brokerage fee Asia"


def test_numbering_in_its_own_cell_and_the_title_beside_it_are_one_section_title():
    # SYNTHETIC: "4.2." is printed in a narrow cell left of the title; the rows are indented under it
    page = _at(
        [
            (60, [("4.1.", 40), ("Cash deposit prices", 70)]),
            (80, [("at the counter", 70), ("1,99", 400)]),
            (110, [("4.2.", 40), ("Cash withdrawal prices", 70)]),
            (130, [("at the counter", 70), ("2,50", 400)]),
        ]
    )
    got = _facts(page)
    assert got["2.50"][0] == "4.2. Cash withdrawal prices › at the counter"
    assert got["1.99"][0] == "4.1. Cash deposit prices › at the counter"
    assert "4.2" not in got and "4.1" not in got


def test_numbered_title_in_the_text_face_heads_its_paragraph():
    # SYNTHETIC: the section title is set like the text under it; only its number and length tell it apart
    page = _at(
        [
            (80, [("II. Costs and charges that apply", 40)]),
            (100, [("Custody fee", 40), ("0.20%", 300)]),
            (130, [("III. Effect of costs on the investment", 40)]),
            (139, [("Over a typical horizon and with an unchanged market value, the total", 40)]),
            (148, [("estimated costs come to 3.30% a year, of which bank charges are", 40)]),
            (157, [("about 2.09% a year and third-party costs the rest of the sum.", 40)]),
        ]
    )
    label, _ = _facts(page)["3.30"]
    assert label.startswith("III. Effect of costs on the investment")


def test_sum_stated_after_amounts_to_is_no_band_limit():
    # SYNTHETIC: "ammontano a 16’500 CHF" states the cost; "fino a CHF 50’000" stays a band limit
    page = _at(
        [
            (130, [("Effetto dei costi", 40)]),
            (150, [("Per un tipico orizzonte temporale e a valore di mercato invariato, i costi", 40)]),
            (159, [("totali stimati ammontano a 16’500 CHF, ovvero in media il 3.30% annuo,", 40)]),
            (168, [("per importi fino a CHF 50’000 investiti nel portafoglio di riferimento.", 40)]),
        ]
    )
    got = _facts(page)
    assert "16500" in got and "50000" not in got


def test_question_over_a_section_of_an_information_sheet_joins_the_heading():
    # SYNTHETIC: a KID-style question in a larger bold face over a bold sub-title and its paragraph
    def cell(t: str, y: float, size: float, bold: bool) -> Line:
        return Line(1, [Cell(t, (40, y, 40 + 4 * len(t), y + size), size=size, bold=bold)], "pdfplumber-text")

    lines = [
        cell("Per quanto tempo devo detenerlo?", 100, 12, True),
        cell("Periodo di detenzione minimo richiesto: 30 giorni", 116, 10, True),
        cell("Il valore di riscatto totale e parziale è pari al controvalore delle quote,", 128, 10, False),
        cell("ridotto di una percentuale pari al 2,00% il primo anno e poi diminuito", 138, 10, False),
        cell("di una commissione di € 5,00 per ogni operazione di riscatto richiesta.", 148, 10, False),
    ]
    facts = finder.find_fees([PageInfo(1, 600, 800, "pdfplumber-text", lines)])
    assert facts and all(f.label.startswith("Per quanto tempo devo detenerlo? › Periodo") for f in facts)
