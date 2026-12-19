"""A cost grid's cells name their column: group header, unit header and row (SC-5.12 follow-up).

SYNTHETIC lines in the layout of an ex-post cost overview: one row per cost type, two column groups
("one-off", "ongoing"), each with an amount and a percent column whose unit is printed in the header only.
"""

from __future__ import annotations

from pce.extraction.finder import find_fees
from pce.extraction.layout import Cell, Line, PageInfo

X = (230.0, 295.0, 355.0, 415.0)  # left edges of the four value columns


def _line(y: float, cells: list[tuple[float, str]]) -> Line:
    return Line(1, [Cell(t, (x, y, x + 5.5 * len(t), y + 9)) for x, t in cells], "pdfplumber-text")


def _grid(last_unit: str = "in %") -> list[PageInfo]:
    lines = [
        _line(60, [(70, "SYNTHETIC Kostenübersicht")]),
        _line(90, [(X[0], "Einmalige Kosten"), (X[2], "Laufende Kosten")]),
        _line(101, [(X[0], "in EUR"), (X[1], "in %"), (X[2], "in EUR"), (X[3] + 8, last_unit)]),
        _line(120, [(70, "Dienstleistungskosten"), (X[0], "97,80"), (X[1], "0,01")]),
        _line(
            131, [(70, "Produktkosten"), (X[0], "4.877,26"), (X[1], "0,69"), (X[2], "403,00"), (X[3], "1,72")]
        ),
    ]
    return [PageInfo(1, 595.0, 842.0, "pdfplumber-text", lines)]


def test_grid_cell_label_carries_group_and_unit_header() -> None:
    by_value = {f.value: f for f in find_fees(_grid())}
    assert by_value["403.00"].label.endswith("Produktkosten | Laufende Kosten in EUR")
    assert by_value["97.80"].label.endswith("Dienstleistungskosten | Einmalige Kosten in EUR")
    # the second column of a group has no group title right above it: the title owns the band up to the next
    assert by_value["0.69"].label.endswith("Produktkosten | Einmalige Kosten in %")
    assert by_value["1.72"].label.endswith("Produktkosten | Laufende Kosten in %")
    assert by_value["1.72"].field == "rate_pct" and by_value["403.00"].field == "amount"


def test_single_header_row_is_unchanged() -> None:
    lines = [
        _line(60, [(70, "SYNTHETIC Gebühren")]),
        _line(84, [(70, "Leistung"), (X[0], "Preis in CHF")]),
        _line(101, [(70, "Depotgebühr"), (X[0], "120.00")]),
    ]
    fees = find_fees([PageInfo(1, 595.0, 842.0, "pdfplumber-text", lines)])
    assert [f.label for f in fees] == ["SYNTHETIC Gebühren › Depotgebühr | Preis in CHF"]


def test_invested_amount_row_under_a_cost_header_is_not_a_fee() -> None:
    lines = [
        _line(60, [(70, "SYNTHETIC Kosten im Zeitverlauf")]),
        _line(84, [(X[0], "Hinzu kommen Risikokosten"), (X[2], "Gesamtkosten")]),
        _line(95, [(X[0], "in der Höhe von CHF"), (X[2], "in CHF")]),
        _line(114, [(70, "Einmaleinlage"), (X[0], "CHF 60 000.–")]),
        _line(125, [(70, "Abschlusskosten"), (X[0], "37.00"), (X[2], "412.00")]),
    ]
    fees = find_fees([PageInfo(1, 595.0, 842.0, "pdfplumber-text", lines)])
    assert sorted(f.value for f in fees) == ["37.00", "412.00"]


def test_printed_zero_in_a_column_that_prints_amounts_on_other_rows_is_a_figure() -> None:
    """SYNTHETIC grid without unit headers: "0" beside "0%" is the amount of its column, which prints
    "-51.32" on another row. Other bare numbers in such a column (a year index) stay out."""
    lines = [
        _line(60, [(70, "SYNTHETIC Costi relativi al servizio")]),
        _line(90, [(70, "Costi una tantum"), (X[0] + 12, "0"), (X[1], "0%"), (X[2] + 12, "0"), (X[3], "0%")]),
        _line(105, [(70, "Costi di transazione"), (X[0], "-51.32"), (X[1], "-1.01%"), (X[2], "-51.33")]),
        _line(120, [(70, "Anno dei costi"), (X[0] + 10, "12"), (X[2] + 10, "13")]),
    ]
    fees = find_fees([PageInfo(1, 595.0, 842.0, "pdfplumber-text", lines)])
    assert [(f.value, f.field) for f in fees if "tantum" in f.label] == [
        ("0", "amount"),
        ("0", "rate_pct"),
        ("0", "amount"),
        ("0", "rate_pct"),
    ]
    assert not [f for f in fees if f.value in ("12", "13")]


def test_period_titles_share_the_amount_and_percent_columns_under_them() -> None:
    """SYNTHETIC ex-ante grid: two scenarios, each with two holding periods, each period with an amount and
    a percent column and no unit header. Titles are centred, so they overlap only some of their columns."""
    x = (300.0, 335.0, 380.0, 415.0, 460.0, 495.0, 540.0, 575.0)
    lines = [
        _line(60, [(70, "SYNTHETIC Costi del servizio")]),
        _line(80, [(350.0, "Posizione long"), (510.0, "Posizione short")]),
        _line(86, [(120.0, "Periodo")]),
        _line(92, [(312.0, "0 giorni"), (392.0, "30 giorni"), (472.0, "0 giorni"), (552.0, "30 giorni")]),
        _line(
            110,
            [(70, "Costi di transazione")]
            + [(a, t) for a, t in zip(x, ["-51.32", "-1.01%"] * 4, strict=True)],
        ),
        _line(125, [(70, "Costi correnti")] + [(a + 14, t) for a, t in zip(x, ["0", "0%"] * 4, strict=True)]),
    ]
    fees = find_fees([PageInfo(1, 700.0, 842.0, "pdfplumber-text", lines)])
    labels = [f.label.split(" | ")[1] for f in fees]
    periods = ["Posizione long 0 giorni", "Posizione long 30 giorni"]
    periods += ["Posizione short 0 giorni", "Posizione short 30 giorni"]
    assert labels == [p for p in periods for _ in range(2)] * 2


def test_centred_period_title_heads_both_unit_columns_under_it() -> None:
    """SYNTHETIC grid: "1 an | 5 ans" centred over "in EUR | in %" pairs."""
    lines = [
        _line(60, [(70, "SYNTHETIC Effet des coûts et frais par an")]),
        _line(90, [(268.0, "1 an"), (388.0, "5 ans")]),
        _line(101, [(X[0], "in EUR"), (X[1], "in %"), (X[2], "in EUR"), (X[3], "in %")]),
        _line(
            120, [(70, "Total des frais"), (X[0], "348,50"), (X[1], "3,49"), (X[2], "198,50"), (X[3], "1,99")]
        ),
    ]
    by_value = {f.value: f for f in find_fees([PageInfo(1, 595.0, 842.0, "pdfplumber-text", lines)])}
    assert by_value["348.50"].label.endswith("Total des frais | 1 an in EUR")
    assert by_value["3.49"].label.endswith("Total des frais | 1 an in %")
    assert by_value["198.50"].label.endswith("Total des frais | 5 ans in EUR")
    assert by_value["1.99"].label.endswith("Total des frais | 5 ans in %")


def test_wrapped_titles_centred_over_unit_columns_are_read_whole() -> None:
    """SYNTHETIC grid: each title is wrapped over two centred lines above its "in EUR | in %" pair; a
    title that fits on one line is printed between the two lines of the others."""
    lines = [
        _line(60, [(70, "SYNTHETIC TABLEAU DES FRAIS")]),
        _line(80, [(90.0, "Frais liés"), (215.0, "Paiements de tiers")]),
        _line(85, [(350.0, "Total des frais")]),
        _line(90, [(75.0, "au service fourni"), (220.0, "reçus par la Banque")]),
        _line(
            105,
            [
                (80.0, "in EUR"),
                (150.0, "in %"),
                (210.0, "in EUR"),
                (280.0, "in %"),
                (340.0, "in EUR"),
                (410.0, "in %"),
            ],
        ),
        _line(
            120,
            [
                (80.0, "392,50"),
                (150.0, "3,93"),
                (210.0, "250,00"),
                (280.0, "2,50"),
                (340.0, "992,50"),
                (410.0, "9,93"),
            ],
        ),
    ]
    by_value = {f.value: f for f in find_fees([PageInfo(1, 595.0, 842.0, "pdfplumber-text", lines)])}
    assert by_value["392.50"].label == "SYNTHETIC TABLEAU DES FRAIS › Frais liés au service fourni in EUR"
    assert by_value["3.93"].label == "SYNTHETIC TABLEAU DES FRAIS › Frais liés au service fourni in %"
    assert (
        by_value["2.50"].label == "SYNTHETIC TABLEAU DES FRAIS › Paiements de tiers reçus par la Banque in %"
    )
    assert by_value["992.50"].label == "SYNTHETIC TABLEAU DES FRAIS › Total des frais in EUR"
    assert by_value["9.93"].field == "rate_pct"


def test_part_row_carries_the_row_it_is_a_part_of() -> None:
    """SYNTHETIC cost list: "— Provision" is a part of the row "Im Fall einer Veräußerung" above it, and
    "— Keine" (a part-row without figures) is not a section title."""
    lines = [
        _line(60, [(70, "SYNTHETIC Ausstiegskosten")]),
        _line(75, [(70, "Bei Endfälligkeit des Produkts"), (X[2], "0,00 EUR"), (X[3], "0,00 %")]),
        _line(87, [(70, "— Keine")]),
        _line(105, [(70, "Im Fall einer Veräußerung"), (X[2], "140,80 EUR"), (X[3], "1,41 %")]),
        _line(117, [(70, "— Provision"), (X[2], "25,00 EUR"), (X[3], "0,25 %")]),
        _line(129, [(70, "— Fremdkosten"), (X[2], "11,30 EUR"), (X[3], "0,11 %")]),
    ]
    by_value = {f.value: f for f in find_fees([PageInfo(1, 595.0, 842.0, "pdfplumber-text", lines)])}
    assert by_value["25.00"].label == "SYNTHETIC Ausstiegskosten › Im Fall einer Veräußerung › — Provision"
    assert by_value["0.11"].label == "SYNTHETIC Ausstiegskosten › Im Fall einer Veräußerung › — Fremdkosten"
    assert by_value["140.80"].label == "SYNTHETIC Ausstiegskosten › Im Fall einer Veräußerung"


def test_rate_above_100_percent_counts_on_a_row_of_rates_only() -> None:
    """SYNTHETIC grid of a leveraged product: "-198.01%" stands beside other rates of its row. A lone
    "150%" (a barrier, a participation rate) is still no fee value."""
    lines = [
        _line(60, [(70, "SYNTHETIC Costi totali del servizio")]),
        _line(90, [(70, "Costi di transazione"), (X[0], "-198.01%"), (X[1], "-99.01%"), (X[2], "-6.61%")]),
        _line(105, [(70, "Costi di barriera"), (X[0], "150%")]),
    ]
    fees = find_fees([PageInfo(1, 595.0, 842.0, "pdfplumber-text", lines)])
    assert [f.value for f in fees] == ["-198.01", "-99.01", "-6.61"]


def test_rate_column_runs_past_100_percent_down_a_grid() -> None:
    """SYNTHETIC cost grid whose rate columns grow past 100 %: "125.00%" under "100.00%" is the same
    column of costs. A lone high rate under a rate stays out."""
    lines = [
        _line(60, [(70, "SYNTHETIC Transaction costs")]),
        _line(90, [(70, "1.00"), (X[0], "50,000"), (X[1], "100.00%"), (X[2], "100,000"), (X[3], "100.00%")]),
        _line(101, [(70, "1.25"), (X[0], "62,500"), (X[1], "125.00%"), (X[2], "125,000"), (X[3], "125.00%")]),
        _line(112, [(70, "1.50"), (X[0], "75,000"), (X[1], "150.00%"), (X[2], "150,000"), (X[3], "150.00%")]),
        _line(140, [(70, "Custody fee"), (X[1], "0.20%")]),
        _line(151, [(70, "Barrier"), (X[1], "150%")]),
    ]
    rates = [
        f.value
        for f in find_fees([PageInfo(1, 595.0, 842.0, "pdfplumber-text", lines)])
        if f.field == "rate_pct"
    ]
    assert rates == ["100.00", "100.00", "125.00", "125.00", "150.00", "150.00", "0.20"]


def test_cost_quoted_in_volatility_points_is_no_risk_figure() -> None:
    """SYNTHETIC option cost grid: "Transaction Costs (Volatility Percentage Points)" names the unit of the
    cost. A factsheet's "Volatility 12.50%" stays out."""
    lines = [
        _line(60, [(70, "SYNTHETIC Transaction costs")]),
        _line(90, [(70, "Costs (Volatility Percentage Points)"), (X[2], "18,750"), (X[3], "37.50%")]),
        _line(101, [(70, "Transaction costs (Volatility"), (X[2], "25,000"), (X[3], "50.00%")]),
        _line(130, [(70, "Volatility"), (X[3], "12.50%")]),
    ]
    fees = find_fees([PageInfo(1, 595.0, 842.0, "pdfplumber-text", lines)])
    assert [f.value for f in fees] == ["18750", "37.50", "25000", "50.00"]


def test_amount_that_looks_like_a_year_counts_on_a_row_of_amounts() -> None:
    """SYNTHETIC cost grid row "2.000 | 8.000 | 2.500 | 1.980": the amounts between 1,900 and 2,100 are
    amounts like their neighbours. A lone "2,025" beside a label stays out."""
    lines = [
        _line(60, [(70, "SYNTHETIC Costi e oneri annui stimati")]),
        _line(
            90, [(70, "Linea prudente"), (X[0], "2.000"), (X[1], "8.000"), (X[2], "2.500"), (X[3], "1.980")]
        ),
        _line(120, [(70, "Costi aggiornati al"), (X[0], "2,025")]),
    ]
    fees = find_fees([PageInfo(1, 595.0, 842.0, "pdfplumber-text", lines)])
    assert [f.value for f in fees] == ["2000", "8000", "2500", "1980"]


def test_sentence_on_the_effect_of_costs_on_the_return_does_not_veto_its_rows() -> None:
    """SYNTHETIC list under "Die Kosten reduzieren die Rendite ... wie folgt:": the rows are costs. Rows
    under a plain return header ("Rendite pro Jahr") stay out."""
    lines = [
        _line(60, [(70, "SYNTHETIC Auswirkungen der Kosten auf die Rendite")]),
        _line(
            80,
            [
                (
                    70,
                    "Die Kosten reduzieren die jährliche Rendite der Anlage wie folgt:",
                )
            ],
        ),
        _line(
            95, [(70, "-"), (85, "im ersten Jahr einmalig um bis zu 100,00 EUR (1,00 % vom Anlagebetrag)")]
        ),
        _line(140, [(70, "Szenario"), (X[2], "Rendite pro Jahr")]),
        _line(155, [(70, "Mittleres Ergebnis"), (X[2], "3,10 %")]),
    ]
    fees = find_fees([PageInfo(1, 595.0, 842.0, "pdfplumber-text", lines)])
    assert [(f.value, f.field) for f in fees] == [("100.00", "amount"), ("1.00", "rate_pct")]


def test_slash_between_an_amount_and_its_rate_is_no_date() -> None:
    """SYNTHETIC sentence "100,00 EUR /1,00 %": both figures are read; "31/12" stays a date."""
    from pce.extraction.numbers import find_numbers

    got = find_numbers("SYNTHETIC einmalig um bis zu 100,00 EUR /1,00 % vom Anlagebetrag")
    assert [(n.text, n.unit) for n in got] == [("100,00 EUR", ""), ("1,00 %", "%")]
    assert find_numbers("SYNTHETIC Stand 31/12 %") == []


def test_title_naming_the_investment_and_its_holding_period_is_still_the_section() -> None:
    """SYNTHETIC title "... DE CET INVESTISSEMENT DÉTENU SUR 5 ANS": the number is a period, not the money
    put in, so the line stays the section title of the table under it."""
    title = "SYNTHETIC TABLEAU DES FRAIS DE CET INVESTISSEMENT DÉTENU SUR 5 ANS"
    lines = [
        _line(40, [(70, "SYNTHETIC HYPOTHÈSES")]),
        _line(60, [(70, title)]),
        _line(90, [(70, "Frais de garde"), (X[0], "392,50 EUR")]),
    ]
    fees = find_fees([PageInfo(1, 595.0, 842.0, "pdfplumber-text", lines)])
    assert [f.label.split(" | ")[0] for f in fees] == [f"{title} › Frais de garde"]


def test_row_label_wrapped_with_wide_line_spacing_is_read_whole_with_its_unit() -> None:
    """SYNTHETIC table with 26 pt rows: the last label wraps over lines 15 pt apart ("Erwartete /
    Minderung der / Rendite in %"), closer than the rows, so the lines are one label and name the unit."""
    lines = [
        _line(60, [(70, "SYNTHETIC Kosten über einen Zeitraum von 2 Jahren")]),
        _line(90, [(70, "Jahr"), (X[0], "1"), (X[1], "2")]),
        _line(116, [(70, "Kosten in €"), (X[0], "25,00"), (X[1], "25,00")]),
        _line(142, [(70, "Erwartete"), (X[0], "0,25"), (X[1], "0,25")]),
        _line(157, [(70, "Minderung der")]),
        _line(172, [(70, "Rendite in %")]),
    ]
    fees = find_fees([PageInfo(1, 595.0, 842.0, "pdfplumber-text", lines)])
    assert [(f.value, f.field) for f in fees] == [("25.00", "amount")] * 2 + [("0.25", "rate_pct")] * 2
    assert "Erwartete Minderung der Rendite in %" in fees[-1].label


def test_key_value_row_with_a_number_is_no_column_title_and_caption_heads_the_table() -> None:
    """SYNTHETIC: "Anlagehorizont | 10 Jahre" above a table is a key and its value, not the header of the
    column under it; the sentence ending in a colon right above "Year 1 | Year 2" is the table's caption."""
    lines = [
        _line(60, [(70, "SYNTHETIC Kosten des Depots")]),
        _line(75, [(70, "Depot-Modell"), (X[0], "Klassik")]),
        _line(87, [(70, "Anlagehorizont"), (X[0], "10 Jahre")]),
        _line(105, [(70, "Depotgebühr p.a."), (X[0], "0,72%")]),
        _line(
            140,
            [(70, "SYNTHETIC The effect of costs and charges at the end of each year will be as follows:")],
        ),
        _line(152, [(X[0], "Year 1"), (X[2], "Year 2")]),
        _line(164, [(70, "Custody Fee:"), (X[0], "EUR (500)"), (X[2], "EUR (500)")]),
    ]
    fees = find_fees([PageInfo(1, 595.0, 842.0, "pdfplumber-text", lines)])
    assert fees[0].label.endswith("Depotgebühr p.a. | Klassik 10 Jahre")  # the stacked cells of one header
    assert fees[1].label.endswith("each year will be as follows: Year 1")
    assert fees[2].label.endswith("each year will be as follows: Year 2")


def test_row_label_wrapped_around_its_figures_is_one_label_and_no_section_title() -> None:
    """SYNTHETIC grid: each row label is centred and wrapped over two lines, the figures sit between
    them. Both lines are the label, and no line of it becomes the section of the rows below."""
    lines = [
        _line(60, [(70, "SYNTHETIC EFFET DES FRAIS PAR AN")]),
        _line(90, [(76.0, "Frais liés au(x)")]),
        _line(95, [(X[0], "228,50 EUR"), (X[2], "28,50 EUR")]),
        _line(100, [(70.5, "service(s) fournis")]),
        _line(120, [(87.0, "Paiements de")]),
        _line(125, [(X[0], "50,00 EUR"), (X[2], "50,00 EUR")]),
        _line(130, [(73.25, "tiers à la Banque")]),
    ]
    fees = find_fees([PageInfo(1, 595.0, 842.0, "pdfplumber-text", lines)])
    title = "SYNTHETIC EFFET DES FRAIS PAR AN"
    rows = ["Frais liés au(x) service(s) fournis", "Paiements de tiers à la Banque"]
    assert [f.label.split(" | ")[0] for f in fees] == [f"{title} › {r}" for r in rows for _ in range(2)]


def test_unit_sub_header_in_another_language_makes_the_bare_number_a_rate() -> None:
    """SYNTHETIC grid whose sub-headers read "en EUR | en %": the bare number under "en %" is a rate."""
    lines = [
        _line(60, [(70, "SYNTHETIC Tableau des coûts et frais")]),
        _line(90, [(X[0], "en EUR"), (X[1], "en %")]),
        _line(105, [(70, "Total des coûts et frais"), (X[0], "392,50"), (X[1], "3,93")]),
    ]
    fees = find_fees([PageInfo(1, 595.0, 842.0, "pdfplumber-text", lines)])
    assert [(f.value, f.field) for f in fees] == [("392.50", "amount"), ("3.93", "rate_pct")]


def test_header_that_opens_with_the_percent_sign_makes_bare_figures_rates() -> None:
    """SYNTHETIC ex-ante grid: "% of / Investment" over one column, "Amount / (GBP)" over the next; the
    figures print no unit of their own."""
    lines = [
        _line(60, [(70, "SYNTHETIC Aggregated costs and charges")]),
        _line(90, [(X[0], "% of"), (X[1], "Amount")]),
        _line(100, [(X[0] - 8, "Investment"), (X[1], "(GBP)")]),
        _line(115, [(70, "Ongoing costs"), (X[0], "0.53"), (X[1], "15.96")]),
    ]
    by_value = {f.value: f for f in find_fees([PageInfo(1, 595.0, 842.0, "pdfplumber-text", lines)])}
    assert by_value["0.53"].field == "rate_pct"
    assert by_value["15.96"].field == "amount"


def _example_table() -> list[PageInfo]:
    """SYNTHETIC cost example: the caption sits in the header cell over the row labels, one group title is
    centred over a series of period titles, and the figures are right-aligned past their titles."""
    lines = [
        _line(60, [(70, "SYNTHETIC COMMISSIONI DI NEGOZIAZIONE")]),
        _line(90, [(70, "ESEMPIO 2: operazione avente ad oggetto obbligazioni"), (369, "HOLDING PERIOD")]),
        _line(
            99, [(70, "Italia quotate"), (277, "3 mesi"), (349, "1 anno"), (422, "2 anni"), (493, "3 anni")]
        ),
        _line(
            112,
            [
                (70, "Controvalore"),
                (290, "€ 50.625"),
                (362, "€ 52.500"),
                (434, "€ 55.000"),
                (506, "€ 57.500"),
            ],
        ),
        _line(
            123,
            [
                (70, "Commissioni di negoziazione"),
                (305, "€ 100"),
                (377, "€ 100"),
                (449, "€ 100"),
                (521, "€ 100"),
            ],
        ),
    ]
    return [PageInfo(1, 595.0, 842.0, "pdfplumber-text", lines)]


def test_period_series_titles_own_their_bands_under_one_group_title() -> None:
    fees = [f for f in find_fees(_example_table()) if f.value == "100"]
    ends = ("3 mesi", "1 anno", "2 anni", "3 anni")
    assert len(fees) == 4 and all(f.label.endswith(e) for f, e in zip(fees, ends, strict=True))


def test_caption_in_the_label_column_header_cell_heads_the_rows() -> None:
    fees = [f for f in find_fees(_example_table()) if f.value == "100"]
    assert len(fees) == 4
    caption = "ESEMPIO 2: operazione avente ad oggetto obbligazioni Italia quotate"
    assert all(f"{caption} › Commissioni di negoziazione" in f.label for f in fees[1:])
    assert all(caption.split()[0] in f.label for f in fees)


def test_short_label_column_title_is_no_caption() -> None:
    lines = [
        _line(60, [(70, "SYNTHETIC Gebühren")]),
        _line(84, [(70, "Voci di costo"), (X[0], "Preis in CHF")]),
        _line(101, [(70, "Depotgebühr"), (X[0], "120.00")]),
    ]
    fees = find_fees([PageInfo(1, 595.0, 842.0, "pdfplumber-text", lines)])
    assert [f.label for f in fees] == ["SYNTHETIC Gebühren › Depotgebühr | Preis in CHF"]
