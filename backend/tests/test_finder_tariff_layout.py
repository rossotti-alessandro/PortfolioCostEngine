"""Finder labels on price-list layouts: numbered headings, column bands, panels (SYNTHETIC data only)."""

from __future__ import annotations

from test_extraction_strategy import _page

from pce.extraction import finder
from pce.extraction.layout import Cell, Line, PageInfo


def _got(page) -> set[tuple[str, str]]:
    return {(f.value, f.label) for f in finder.find_fees([page])}


def test_section_number_is_not_a_fee_and_its_line_is_the_heading():
    """SYNTHETIC price list: "8.2 Custody conditions:" is a numbered heading. "8.2" is no amount, and the
    line is the section of the rows under it."""
    page = _page(
        [
            [("Account fees", 50)],
            [("Statement", 50), ("CHF 5", 300)],
            [("8.2 Custody conditions:", 50)],
            [("Up to 500'000", 50), ("0.50 %", 300)],
        ]
    )
    got = _got(page)
    assert "8.2" not in {v for v, _ in got}
    assert ("0.50", "8.2 Custody conditions: › Up to 500'000") in got


def test_left_aligned_title_owns_right_aligned_figures_and_stacked_titles_join():
    """SYNTHETIC price list: figures are right-aligned and do not overlap their left-aligned two-line
    column titles; the title whose band holds the figure is its header, both lines of it."""
    page = _page(
        [
            [("Futures commission", 50)],
            [("Contracts", 140), ("Price in GBP", 220), ("Options value", 390)],
            [("number", 140), ("per contract", 220), ("traded", 390)],
            [("up to", 50), ("10", 205), ("38.00", 290)],
        ]
    )
    assert ("38.00", "Futures commission › up to | Price in GBP per contract") in _got(page)


def _bold(page, *texts: str):
    for ln in page.lines:
        for c in ln.cells:
            c.bold = c.text in texts
    return page


def test_value_takes_the_title_of_its_own_panel_not_of_the_panel_beside_it():
    """SYNTHETIC price list with two offers printed side by side under bold panel titles. A fee belongs
    to the panel whose title owns its x-position, and a title inside the left panel is not the section of
    a fee in the right panel."""
    page = _bold(
        _page(
            [
                [("Advisory", 50)],
                [("Offer Solo", 50), ("Offer Duo", 300)],
                [("Custody fees p.a.", 50), ("Rebates", 300)],
                [("up to 500 000", 50), ("0.15 %", 200), ("Paid back yearly", 300)],
                [("Custody fees p.a.", 300)],
                [("Transactions", 50)],
                [("up to 500 000", 300), ("0.60 %", 450)],
            ]
        ),
        "Advisory",
        "Offer Solo",
        "Offer Duo",
        "Custody fees p.a.",
        "Rebates",
        "Transactions",
    )
    got = _got(page)
    assert ("0.15", "Advisory › Offer Solo › Custody fees p.a. › up to 500 000") in got
    assert ("0.60", "Advisory › Offer Duo › Custody fees p.a. › up to 500 000") in got


def test_swiss_whole_franc_dash_and_per_period_amounts_are_money():
    """SYNTHETIC price list: "50.–" and "125 p.Q." carry no currency and no decimals, yet are prices."""
    page = _page(
        [
            [("Custody fees", 50)],
            [("Minimum price", 50), ("50.– p.Q.", 300), ("2750.– p.Q.", 400)],
            [("Tax statement fee (max. 125 p.Q.)", 50), ("0,03 %", 300)],
        ]
    )
    assert {v for v, _ in _got(page)} == {"50", "2750", "125", "0.03"}


def test_amount_charged_per_item_is_a_price_without_a_fee_word():
    """SYNTHETIC price list page that starts mid-table: no heading and no fee word on the row, but the
    amount is charged per item, so it is a price. A quote per share is not."""
    page = _page(
        [
            [("Delivery of physical securities", 50), ("CHF 216.20 pro Titel", 300)],
            [("Closing quote", 50), ("CHF 99.10 per share", 300)],
        ]
    )
    assert _got(page) == {("216.20", "Delivery of physical securities")}


def test_amount_in_a_column_that_prints_free_on_other_rows_is_a_price():
    """SYNTHETIC conditions table: the column says "gratuite" for some services and "300 CHF" for another.
    The row names no fee word, the column is a price column."""
    page = _page(
        [
            [("Tenue de compte", 180), ("gratuite", 370)],
            [("Versement anticipé logement", 180), ("300 CHF", 370)],
            [("Plafond annuel", 180), ("7 258 CHF", 470)],
        ]
    )
    assert _got(page) == {("300", "Versement anticipé logement")}


def test_first_column_printed_once_labels_the_rows_under_it():
    """SYNTHETIC conditions table: the product is printed once in the first column and its services
    follow on the next rows; each fee carries the product it belongs to."""
    page = _page(
        [
            [("Custody conditions", 60)],
            [("Plan Alpha", 60), ("Account opening", 180), ("free", 370)],
            [("Flat commission", 180), ("0.40 %", 370)],
            [("Plan Beta", 60), ("Account opening", 180), ("free", 370)],
            [("Flat commission", 180), ("0.55 %", 370)],
        ]
    )
    got = _got(page)
    assert ("0.40", "Custody conditions › Plan Alpha › Flat commission") in got
    assert ("0.55", "Custody conditions › Plan Beta › Flat commission") in got


def test_title_printed_over_the_column_wins_over_the_band_of_a_title_beside_it():
    """SYNTHETIC cost table: the title of the first figure column starts one line above the row of short
    titles and overlaps its figures. The short title to its left owns the band but is not the header."""
    page = _page(
        [
            [("If the product is called at the first date", 190)],
            [("Scenarios", 80), ("If the product reaches maturity", 420)],
            [("Total costs", 25), ("EUR 221", 200), ("EUR 230", 430)],
        ]
    )
    labels = {v: label for v, label in _got(page)}
    assert labels["221"].endswith("Total costs | If the product is called at the first date")
    assert labels["230"].endswith("Total costs | If the product reaches maturity")


def test_price_column_with_plural_free_word_prices_labels_beside_the_value_line():
    """SYNTHETIC card price list (French): the price column prints "Gratuits" on one row, so the other
    cells of that column are prices, rates included. A row label centred against its price sits on its
    own text lines, half a line above and below the price."""
    from pce.extraction.layout import Cell, Line, PageInfo

    rows = [
        (100, [("Achats en Suisse", 50), ("Gratuits", 200)]),
        (122, [("Carte de remplacement", 50)]),
        (126, [("CHF 20", 200)]),
        (130, [("dans le monde entier", 50)]),
        (150, [("Nouveau code NIP", 50), ("CHF 10", 200)]),
        (172, [("Bancomats", 50)]),
        (176, [("4% du montant", 200)]),
        (180, [("hors de Suisse", 50)]),
    ]
    lines = [
        Line(1, [Cell(t, (x, y, x + 5 * len(t), y + 8)) for t, x in cells], "pdfplumber-text")
        for y, cells in rows
    ]
    got = _got(PageInfo(1, 595, 842, "pdfplumber-text", lines))
    for value, label in (
        ("20", "Carte de remplacement dans le monde entier"),
        ("10", "Nouveau code NIP"),
        ("4", "Bancomats hors de Suisse"),
    ):
        assert any(v == value and lab.endswith(label) for v, lab in got), (value, got)


def test_two_page_columns_are_read_apart_each_under_its_own_title():
    """SYNTHETIC spread: a tier table on the left, a paragraph and another table on the right. Lines that
    share a baseline are joined by the reader; the left rows still belong to the left title only."""
    page = _page(
        [
            [("Issue commission on funds", 30), ("Payments received", 320)],
            [("In the course of business the bank", 320)],
            [("Up to 50'000", 30), ("0.40 %", 200)],
            [("receives payments from other parties", 320)],
            [("Up to 100'000", 30), ("0.30 %", 200), ("for work it does with them.", 320)],
            [("From 100'000", 30), ("0.20 %", 200)],
            [("Product category", 320), ("Retrocession", 450)],
            [("Bond funds", 30)],
            [("Money funds", 320), ("0.50 %", 450)],
            [("Up to 50'000", 30), ("1.00 %", 200)],
            [("Equity funds", 320), ("1.50 %", 450)],
            [("From 50'000", 30), ("0.80 %", 200)],
        ]
    )
    got = _got(page)
    assert ("0.40", "Issue commission on funds › Up to 50'000") in got
    assert ("1.00", "Issue commission on funds › Bond funds › Up to 50'000") in got
    right = next(label for v, label in got if v == "1.50")
    assert right.endswith("Equity funds | Retrocession")
    assert "commission" not in right


def test_value_columns_of_one_table_are_not_page_columns():
    """SYNTHETIC price list: a wide table has a gutter between its value columns; its rows stay whole."""
    rows = [[("Custody fees", 30)], [("Portfolio", 30), ("Rate p.a.", 200), ("Minimum", 400)]]
    rows += [[(f"Up to CHF {k} million", 30), ("0.40 %", 200), ("CHF 250", 400)] for k in range(1, 7)]
    assert ("250", "Custody fees › Portfolio › Up to CHF 3 million | Minimum") in _got(_page(rows))


def test_group_label_wrapped_onto_the_next_line_still_labels_the_rows_under_it():
    """SYNTHETIC price list: the first column prints "Custody fees / (charged yearly)" once, over two
    lines; the second row of the group keeps the whole group label."""
    page = _page(
        [
            [("Custody fees", 30), ("Securities held", 160), ("0.40 %", 330)],
            [("(charged yearly)", 30), ("of market value", 330)],
            [("Metals and coins", 160), ("0.35 %", 330)],
        ],
        step=9,
    )
    assert any(v == "0.35" and "Custody fees (charged yearly)" in label for v, label in _got(page))


def test_label_begun_on_the_valued_line_above_names_the_minimum_under_it():
    """SYNTHETIC price list: "Flat fee *" prints its rate; "(self-directed)" under it is the same label
    going on, beside the minimum."""
    page = _page(
        [
            [("Flat fee per year *", 30), ("Up to EUR 2'000'000", 160), ("1.20 %", 330)],
            [("(self-directed)", 30), ("min. EUR 5'000.00", 330)],
        ],
        step=9,
    )
    assert any(v == "5000.00" and label.startswith("Flat fee per year *") for v, label in _got(page))


def test_note_in_the_value_column_is_not_the_title_of_the_rows_below():
    """SYNTHETIC price list: "No minimum" is printed flush right under a price; the next row keeps the
    bold title above the table as its section."""
    page = _page(
        [
            [("Custody price p.a.", 30)],
            [("Own funds", 30), ("Free of charge", 380)],
            [("No minimum", 400)],
            [("Third-party instruments", 30), ("0.45 %", 420)],
        ]
    )
    label = next(label for v, label in _got(page) if v == "0.45")
    assert label.startswith("Custody price p.a. › Third-party instruments")


def test_page_title_above_two_page_columns_is_the_section_of_both():
    """SYNTHETIC price list in two page columns under one page title, printed over the left column. The
    right column's rows name no fee themselves ("Paper statement"): the page title is their section too."""
    page = _page(
        [
            [("13. Other bank fees", 30)],
            [("Coupons", 30), ("Payments", 320)],
            [("Collection of coupons: 1.00 %", 30)],
            [("– Change of a pending order :", 320)],
            [("Minimum per coupon: CHF 2", 30)],
            [("CHF 100", 330)],
            [("Bond redemptions", 30), ("– Card payment : CHF 20", 320)],
            [("Foreign bonds: 0.375 %", 30)],
            [("Statements", 320)],
            [("Treasury bills: none", 30), ("Paper statement : CHF 40", 320)],
            [("Tax vouchers", 30)],
            [("Sent abroad : CHF 60", 320)],
        ]
    )
    got = _got(page)
    for value, section in (
        ("100", "Payments"),
        ("20", "Payments"),
        ("60", "Statements"),
        ("1.00", "Coupons"),
    ):
        assert any(v == value and lab.startswith(f"13. Other bank fees › {section}") for v, lab in got), value


def test_two_tables_set_side_by_side_on_one_baseline_grid_are_two_page_columns():
    """SYNTHETIC price list: two page columns on the same baselines under a page title that runs across
    both, with a footnote across the foot. Each column is a table of its own (label, then figure), and each
    has a row on a line the other leaves empty: the left rows keep the left titles, the right rows theirs."""
    rows = [
        [("Investment and securities business of the bank, all client segments", 30)],
        [("16. Custody fees", 30), ("17. Asset management", 320)],
        [("on the custody value", 30), ("0.30 %", 240), ("Flat fee by strategy", 320)],
        [
            ("Foreign securities extra", 30),
            ("0.10 %", 240),
            ("up to CHF 1 million", 320),
            ("1.15 %", 500),
        ],
        [("Documents", 30), ("CHF 50.00", 225), ("from CHF 1 million", 320), ("1.05 %", 500)],
        [("Minimum CHF", 320), ("3'000.00", 490)],
        [("16.2 Metal account fees", 30)],
        [("on the balance", 30), ("0.40 %", 240), ("17.2 Sustainable mandate", 320)],
        [("Flat fee all-in", 320), ("1.20 %", 500)],
        [("16.3 Delivery fees", 30), ("Minimum CHF", 320), ("600.00", 500)],
        [("Delivery from custody", 30), ("CHF 200.00", 220)],
        [("Transfer to another bank", 30), ("CHF 100.00", 220), ("17.3 Partner mandate", 320)],
        [("Flat fee", 320), ("0.85 %", 500)],
        [("All prices are quoted without value added tax and may change at any time, see terms", 30)],
    ]
    got = _got(_page(rows))
    for value, label in (
        ("1.15", "Flat fee by strategy › up to CHF 1 million"),
        ("600.00", "17.2 Sustainable mandate › Minimum CHF"),
        ("0.10", "16. Custody fees › Foreign securities extra"),
        ("0.40", "16.2 Metal account fees › on the balance"),
        ("100.00", "16.3 Delivery fees › Transfer to another bank"),
    ):
        assert any(v == value and label in lab for v, lab in got), (value, got)
    assert not any("17." in lab and "16." in lab for _, lab in got)


def test_rates_of_a_price_scale_under_a_product_name_are_fees():
    """SYNTHETIC price list: a grid of rates whose rows are bands of money, under a product name that
    says no fee word. The band rows are a price scale; each rate carries group, band and column."""
    page = _page(
        [
            [("Offers for investors", 40)],
            [("Careful", 200), ("Balanced", 280), ("Dynamic", 360)],
            [("Guidance Basic", 40)],
            [("Up to CHF 250 000.00", 40), ("0,35 %", 200), ("0,40 %", 280), ("0,45 %", 360)],
            [("From CHF 1 Mio.", 40), ("0,25 %", 200), ("0,30 %", 280), ("0,35 %", 360)],
            [("Guidance Select", 40)],
            [("Up to CHF 250 000.00", 40), ("0,45 %", 200), ("0,50 %", 280), ("0,55 %", 360)],
        ]
    )
    got = _got(page)
    assert ("0.40", "Guidance Basic › Up to CHF 250 000.00 | Balanced") in got
    assert ("0.35", "Guidance Basic › From CHF 1 Mio. | Dynamic") in got
    assert ("0.55", "Guidance Select › Up to CHF 250 000.00 | Dynamic") in got


def test_interest_tiers_and_plain_rate_rows_without_a_fee_word_are_not_fees():
    """SYNTHETIC: tiers of credit interest are printed like a price scale and are no fee; a rate beside
    a label that is no band (an allocation) is no fee either."""
    page = _page(
        [
            [("Savings account", 40)],
            [("Interest rate", 40)],
            [("Up to CHF 50 000", 40), ("0,50 %", 200)],
            [("From CHF 50 000", 40), ("0,25 %", 200)],
            [("Allocation", 40)],
            [("Equities", 40), ("45,00 %", 200)],
            [("Bonds", 40), ("55,00 %", 200)],
        ]
    )
    assert _got(page) == set()


def test_band_limit_in_a_cell_of_its_own_is_part_of_the_row_label():
    """SYNTHETIC price list: "≤ CHF" and its limit are two cells (the limit is right-aligned); the
    label of the rate carries the limit."""
    page = _page(
        [
            [("Equities and funds", 40)],
            [("Home", 200), ("Abroad", 280)],
            [("≤ CHF", 40), ("50,000", 90), ("1.00%", 200), ("1.25%", 280)],
            [("≤ CHF", 40), ("100,000", 85), ("0.90%", 200), ("1.15%", 280)],
            [("Minimum brokerage fee", 40), ("CHF 120", 190), ("CHF 180", 270)],
        ]
    )
    got = _got(page)
    assert ("1.25", "Equities and funds › ≤ CHF 50,000 | Abroad") in got
    assert ("0.90", "Equities and funds › ≤ CHF 100,000 | Home") in got


def test_column_that_prints_included_or_on_request_is_a_price_column():
    """SYNTHETIC price list: no row and no title says a fee word, but the columns print "included" and
    "on request" on some rows: the amounts of the other rows are prices, under their column titles."""
    page = _page(
        [
            [("Statements for the authorities", 40)],
            [("First copy", 200), ("Further copy", 300)],
            [("Standard report", 40), ("included", 200), ("CHF 50", 300)],
            [("Report for Sweden", 40), ("CHF 500", 200), ("CHF 520", 300)],
            [("Other countries", 40), ("on request", 200), ("on request", 300)],
        ]
    )
    got = _got(page)
    assert ("500", "Statements for the authorities › Report for Sweden | First copy") in got
    assert ("520", "Statements for the authorities › Report for Sweden | Further copy") in got
    assert ("50", "Statements for the authorities › Standard report included | Further copy") in got


def test_group_label_wrapped_alone_under_its_first_row_labels_the_later_rows():
    """SYNTHETIC price list: the first column prints the group once ("Advice commission") and goes on
    alone on the next line; the band rows further down still carry the whole group label."""
    page = _page(
        [
            [("Pricing in detail", 40)],
            [("Advice commission", 40), ("< 1 million", 240), ("0,30%", 450), ("0,70%", 520)],
            [("(on the custody value)", 40)],
            [("1-2 millions", 240), ("0,25%", 450), ("0,60%", 520)],
            [("> 5 millions", 240), ("0,15%", 450), ("0,40%", 520)],
        ],
        step=9,
    )
    got = _got(page)
    assert ("0.15", "Pricing in detail › Advice commission (on the custody value) › > 5 millions") in got
    label = next(lab for v, lab in got if v == "0.60")
    assert "(on the custody value)" in label and label.endswith("1-2 millions")


def test_price_table_beside_running_text_on_the_same_baselines_is_its_own_column():
    """SYNTHETIC spread: notes in running text on the left, a price table on the right, on one baseline
    grid. The table rows keep their own title; the words of the notes are not part of their labels."""
    rows = [
        [("Notes that apply to every price on this sheet", 20), ("Custody prices per year", 440)],
        [
            ("Prices are quoted for clients who live in the country", 20),
            ("Direct offer", 440),
            ("0.25 %", 640),
        ],
        [
            ("and are subject to change at any time without notice", 20),
            ("Basic mandate", 440),
            ("0.40 %", 640),
        ],
        [("Individual mandate", 440), ("0.50 %", 640)],
        [("Third parties bill their work in full to the client", 20), ("Item price", 440), ("CHF 8.00", 640)],
        [
            ("The bank charges the prices once per quarter in arrears", 20),
            ("Metals", 440),
            ("CHF 10.00", 640),
        ],
        [("Closed accounts are charged for the time they were open", 20)],
        [("Bond handling", 440), ("0.075 %", 640)],
    ]
    page = _page(rows)
    page.width, page.height = 842, 595
    got = _got(page)
    assert ("0.40", "Custody prices per year › Basic mandate") in got
    assert ("10.00", "Custody prices per year › Metals") in got


def test_superscript_footnote_mark_is_no_figure_and_no_cell():
    """SYNTHETIC price list: the section title and a row label carry small raised footnote marks. The
    marks are no fees, the title stays a title and the row label stays the first cell of its row."""
    page = _page(
        [
            [("Custody prices per year", 40), ("1,2", 157)],
            [("Basic mandate", 40), ("0.40 %", 300)],
            [("Yearly charge", 40), ("1", 106), ("up to 1 million", 170), ("0.75 %", 300)],
        ]
    )
    for ln in page.lines:
        for c in ln.cells:
            if c.text in ("1,2", "1"):
                c.bbox = (c.bbox[0], c.bbox[1], c.bbox[2], c.bbox[1] + 4.5)
    got = _got(page)
    assert {v for v, _ in got} == {"0.40", "0.75"}
    assert ("0.40", "Custody prices per year › Basic mandate") in got


def test_strategy_named_kapitalgewinn_does_not_veto_its_fee_row():
    """SYNTHETIC price list (German): "Kapitalgewinn" is the name of an investment strategy on the row,
    not a gain; the all-in fee of the row is a fee."""
    page = _page(
        [
            [("Verwaltungsmandat - All-in-Fee nach Anlagestrategie", 40)],
            [("Wachstum, Kapitalgewinn", 40), ("1.30 %", 300)],
            [("Realisierter Gewinn", 40), ("4.00 %", 300)],
        ]
    )
    assert {v for v, _ in _got(page)} == {"1.30"}


def _at(rows: list[tuple[float, list[tuple[str, float]]]], size: float = 8) -> PageInfo:
    """A synthetic page: each row is (y, [(text, x), ...])."""
    lines = [
        Line(1, [Cell(t, (x, y, x + 5 * len(t), y + size)) for t, x in cells], "pdfplumber-text")
        for y, cells in rows
    ]
    return PageInfo(1, 595, 842, "pdfplumber-text", lines)


def test_every_figure_of_a_wrapped_price_cell_that_states_a_limit_is_a_price():
    """SYNTHETIC Italian information sheet: the price cell wraps over three text lines ("0,700 % ... /
    (minimo 11,93 Euro massimo / 999,99 Euro)") beside a row label that names no fee word. The limit on
    the middle line makes the whole cell a price: the rate above and the maximum below are kept, with the
    row label, also where the label wraps over two lines printed between the lines of the cell."""
    page = _at(
        [
            (60, [("Sezione ordini", 60)]),
            (100, [("0,700 % calcolato sul controvalore di", 356)]),
            (107, [("Raccolta ordini titoli esteri e", 60)]),
            (114, [("mercato (minimo 11,93 Euro massimo", 356)]),
            (121, [("altri titoli", 60)]),
            (128, [("999,99 Euro)", 356)]),
            (150, [("0,100 % calcolato sul controvalore di", 356)]),
            (164, [("Raccolta ordini titoli italiani", 60), ("mercato (minimo 5,16 Euro massimo", 356)]),
            (178, [("888,88 Euro)", 356)]),
        ],
        size=10,
    )
    got = {(f.value, f.field, f.label) for f in finder.find_fees([page])}
    assert ("0.700", "rate_pct", "Sezione ordini › Raccolta ordini titoli esteri e altri titoli") in got
    assert ("999.99", "amount", "Sezione ordini › Raccolta ordini titoli esteri e altri titoli") in got
    rows = {(v, f, label.split(" › ")[-1]) for v, f, label in got}
    assert ("0.100", "rate_pct", "Raccolta ordini titoli italiani") in rows
    assert ("888.88", "amount", "Raccolta ordini titoli italiani") in rows


def test_wrapped_text_without_a_limit_beside_a_plain_row_is_no_price():
    """SYNTHETIC: a figure in a wrapped cell that states no limit, on a row that names no fee, stays out."""
    page = _at(
        [
            (60, [("Sezione ordini", 60)]),
            (100, [("0,700 % calcolato sul controvalore di", 356)]),
            (114, [("Raccolta ordini titoli esteri", 60), ("mercato alla data di regolamento", 356)]),
        ],
        size=10,
    )
    assert not finder.find_fees([page])


def test_charge_for_handling_dividends_is_a_fee_and_a_dividend_is_not():
    """SYNTHETIC price list and statement: "Spese per stacco dividendi" names the charge before the
    dividend, and "Accredito dividendi" under a column titled "Spese" is the charge for crediting one;
    both are fees. A dividend credited in a list of movements is none."""
    page = _page(
        [
            [("Spese amministrazione", 50)],
            [("Spese per stacco dividendi azioni estere", 50), ("€ 2,00", 400)],
        ]
    )
    assert ("2.00", "Spese amministrazione › Spese per stacco dividendi azioni estere") in _got(page)
    page = _page(
        [
            [("Servizio di amministrazione titoli", 50)],
            [("Operazione", 50), ("Spese €", 400)],
            [("Accredito dividendi", 50), ("1,29", 400)],
        ]
    )
    assert "1.29" in {v for v, _ in _got(page)}
    page = _page(
        [
            [("Costi e movimenti del deposito", 50)],
            [("Operazione", 50), ("Importo", 400)],
            [("Accredito dividendi", 50), ("125,40", 400)],
        ]
    )
    assert not _got(page)


def _grouped_sheet() -> PageInfo:
    """SYNTHETIC information sheet: a group label printed once at mid-height in a column of its own,
    beside rows whose labels name no fee; one row holds three stacked lines of prices."""
    return _at(
        [
            (100, [("Azionario Italia", 205), ("0,50% del valore dell'operazione", 400)]),
            (120, [("Azionario Estero", 205), ("0,70% del valore dell'operazione", 400)]),
            (140, [("Obbligazionario Italia", 205), ("0,30% del valore dell'operazione", 400)]),
            (150, [("Commissioni di", 116)]),
            (160, [("Obbligazionario Estero", 205), ("0,40% del valore dell'operazione", 400)]),
            (161, [("raccolta ordini", 116)]),
            (180, [("0,05% per BOT fino a 80 giorni", 400)]),
            (190, [("0,10% per BOT tra 81 e 170 giorni", 400)]),
            (191, [("Asta BOT", 205)]),
            (200, [("0,20% per BOT tra 171 e 330 giorni", 400)]),
            (210, [("0,30% per BOT oltre 330 giorni", 400)]),
            (260, [("ALTRE CONDIZIONI", 190)]),
            (290, [("Conferimento titoli", 43), ("Esente", 520)]),
            (310, [("Trasferimento titoli", 43), ("Euro 9,00", 505)]),
        ]
    )


def test_group_label_centred_beside_its_rows_heads_all_of_them():
    """SYNTHETIC: the rows above and below the centred group label are its rows; the title line ends the
    table, so the rows under the title are not."""
    got = {(f.value, f.label) for f in finder.find_fees([_grouped_sheet()])}
    for value, row in (("0.50", "Azionario Italia"), ("0.30", "Obbligazionario Italia")):
        assert (value, f"Commissioni di raccolta ordini › {row}") in got
    assert any(v == "0.40" and "Commissioni di raccolta ordini" in label for v, label in got)
    assert not any("raccolta ordini" in label for v, label in got if v == "9.00")


def test_label_at_mid_height_of_a_stack_of_price_lines_labels_each_line():
    """SYNTHETIC: four price lines stacked beside one label line share that label, also the lines more
    than a line away from it."""
    got = {(f.value, f.label) for f in finder.find_fees([_grouped_sheet()])}
    for value in ("0.05", "0.10", "0.20", "0.30"):
        assert any(
            v == value and label.endswith("Commissioni di raccolta ordini › Asta BOT") for v, label in got
        )


def test_exempt_cell_marks_its_column_as_a_price_column():
    """SYNTHETIC: "Esente" (exempt) is a price stated in words; the amount under it in the same column is
    a price although neither the row nor the title names a fee."""
    got = {(f.value, f.label) for f in finder.find_fees([_grouped_sheet()])}
    assert any(v == "9.00" and label.endswith("ALTRE CONDIZIONI › Trasferimento titoli") for v, label in got)


def test_tax_or_third_party_costs_added_on_top_mark_a_price():
    """SYNTHETIC price list: rows name no fee word, but each price says what is added on top of it, VAT in
    the cell stacked under the value or third-party costs after the amount. Only a price has that. A row
    beside them that adds nothing stays out."""
    page = _page(
        [
            [("3.2 Physical delivery of securities", 50)],
            [("Domestic bonds", 50), ("0,125 % v. Nominale", 240), ("EUR 61,75", 330)],
            [("+ 20 % MwSt.", 240), ("+ 20 % MwSt.", 330)],
            [("3.4 Declaration of invalidity", 50)],
            [("per security", 50), ("EUR 115,14 + fremde Spesen", 240)],
            [("Reference value", 50), ("EUR 500,00", 240)],
        ]
    )
    values = {v for v, _ in _got(page)}
    assert {"0.125", "61.75", "115.14"} <= values
    assert "500.00" not in values


def _spread(rows: list[list[tuple[str, float]]]) -> PageInfo:
    page = _page(rows)
    return PageInfo(1, 840, 595, page.engine, page.lines)


def test_landscape_spread_is_cut_at_its_inner_margins_and_each_page_in_its_twin_tables():
    """SYNTHETIC landscape spread: the left page prints two tier tables side by side whose rows open with
    the same words on one baseline grid, the right page notes beside a third table. The gutter over the
    middle is as wide as the outer margins together, so the page is two pages; the twin tables are two
    columns. Each rate keeps the title of its own table, and the title over both heads both."""
    rows: list[list[tuple[str, float]]] = [
        [("Management all-in fee", 28)],
        [("Fixed income", 28), ("Growth", 207), ("Our fee schedule already includes", 471)],
        [
            *[("Up to", 28), ("1,000,000.00", 75), ("1.00 %", 163)],
            *[("Up to", 207), ("1,000,000.00", 253), ("1.50 %", 342)],
            *[("a reduction for the volume", 471), ("From", 649), ("1,000,000.00", 695), ("0.64 %", 784)],
        ],
    ]
    rates = [("0.95", "1.44", "0.61"), ("0.90", "1.38", "0.54"), ("0.85", "1.25", "0.52")]
    for k, (a, b, c) in enumerate(rates):
        size = f"{k + 2},000,000.00"
        rows.append(
            [
                *[("Over", 28), (size, 75), (f"{a} %", 163), ("Over", 207), (size, 253), (f"{b} %", 342)],
                *[("of the investment made", 471), ("Over", 649), (size, 695), (f"{c} %", 784)],
            ]
        )
    rows += [[("In CHF, p. a.", 28), ("In CHF, p. a.", 207), ("in that period", 471), ("In CHF, p. a.", 649)]]
    rows += [[("Fees are charged per quarter", 471)], [("on the average value", 471)]]
    rows += [[("14", 28), ("15", 803)]]
    got = _got(_spread(rows))
    assert ("1.00", "Management all-in fee › Fixed income › Up to 1,000,000.00") in got
    assert ("1.50", "Management all-in fee › Growth › Up to 1,000,000.00") in got
    assert ("1.38", "Management all-in fee › Growth › Over 3,000,000.00") in got
    assert not any("Fixed income" in label for value, label in got if value in {"1.50", "1.44", "0.61"})


def test_landscape_page_of_panels_with_a_narrow_middle_gap_is_no_spread():
    """SYNTHETIC landscape price list: four offers side by side, the gap over the middle no wider than
    the gaps between the others and narrower than the page margins together. It stays one page."""
    rows: list[list[tuple[str, float]]] = [[("Custody fees", 28)]]
    scale = (
        ("Up to", "0.15 0.40 0.60 1.00"),
        ("Over", "0.14 0.35 0.55 0.95"),
        ("Above", "0.12 0.30 0.50 0.90"),
    )
    for band, rates in scale:
        cells: list[tuple[str, float]] = []
        for k, r in enumerate(rates.split()):
            x = 28 + 200 * k
            cells += [(band, x), ("1,000,000.00", x + 40), (f"{r} %", x + 135)]
        rows.append(cells)
    rows += [[("Minimum fee per year", 28), ("CHF 100", 150)]] * 4
    page = _spread(rows)
    ordered = sorted(page.lines, key=lambda ln: (ln.bbox[1], ln.bbox[0]))
    assert len(finder._page_columns(page, ordered)) == 1


def test_title_over_the_nearest_title_is_kept_when_no_title_names_a_fee():
    """SYNTHETIC price scale: "Order size" heads the rows and "Net transactions" heads that; neither
    names a fee. The block title is part of the label, and so the two scales are told apart."""
    page = _page(
        [
            [("Net transactions", 50)],
            [("Order size", 50)],
            [("Up to", 50), ("50,000.00", 110), ("0.75 %", 300)],
            [("Over", 50), ("50,000.00", 110), ("0.70 %", 300)],
        ]
    )
    assert ("0.70", "Net transactions › Order size › Over 50,000.00") in _got(page)


def test_note_in_brackets_over_several_lines_is_no_title():
    """SYNTHETIC price scale: under its title a note in brackets runs over three lines. The title of the
    rows is the line above the note, not the last line of the note."""
    page = _page(
        [
            [("Equities traded in Switzerland", 50)],
            [("(as well as similar securities, listed", 50)],
            [("collective investment schemes, warrants,", 50)],
            [("option certificates and structured products)", 50)],
            [("Order size", 50)],
            [("Up to", 50), ("50,000.00", 110), ("0.75 %", 300)],
            [("Over", 50), ("50,000.00", 110), ("0.70 %", 300)],
        ]
    )
    assert ("0.70", "Equities traded in Switzerland › Order size › Over 50,000.00") in _got(page)


def test_wrapped_row_label_split_in_words_is_no_row_of_column_titles():
    """SYNTHETIC price list: a justified row label wraps and its second line is split into words. Those
    words all sit in the label column, left of every figure: they head no column, and the rows under them
    keep the product titles printed over the grid."""
    page = _page(
        [
            [("Trading commission by account", 50)],
            [("Market", 50), ("Basic account", 200), ("Plus account", 300), ("Top account", 400)],
            [("Portugal (Lisbon), Belgium (Brussels),", 50), ("0,70%", 210), ("0,50%", 310), ("0,30%", 410)],
            [("Ireland", 50), ("(Dublin),", 85), ("Luxembourg", 125)],
            [("Australia (Sydney)", 50), ("0,70%", 210), ("0,50%", 310), ("0,30%", 410)],
        ]
    )
    got = _got(page)
    assert ("0.70", "Trading commission by account › Australia (Sydney) | Basic account") in got
    assert ("0.30", "Trading commission by account › Australia (Sydney) | Top account") in got


def test_column_title_reaches_rows_far_below_when_lines_between_are_rows_of_the_grid():
    """SYNTHETIC price list: two price columns under one row of titles, repeated for several markets.
    Each band prints the second column's rate and limits on lines of their own, so many lines between
    the titles and a late row hold no figure of the first column. They are rows of the same grid: the
    late row still gets its column title."""
    rows = [[("Trading commission", 50), ("Fixed profile", 250), ("Variable profile", 400)]]
    for market in ("Shares Italy", "Bonds", "Shares Europe"):
        rows.append([(market, 50)])
        for band, fixed, rate in (("Up to 500 EUR", "12 EUR", "0,19%"), ("From 501 EUR", "8 EUR", "0,17%")):
            rows.append([(rate, 440)])
            rows.append([(band, 50), (fixed, 280)])
            rows.append([("(min. 2,75 EUR; max 18,90 EUR)", 400)])
            rows.append([(rate, 440)])
            rows.append([(band + " online", 50), (fixed, 280)])
            rows.append([("(min. 2,75 EUR; max 18,90 EUR)", 400)])
    late = [lab for v, lab in _got(_page(rows)) if v in ("12", "8") and lab.startswith("Shares Europe")]
    assert late and all(lab.endswith("| Fixed profile") for lab in late)


def test_minimum_row_of_a_price_grid_keeps_amounts_of_ten_thousand_and_more():
    """SYNTHETIC mandate price list: the row "Minimum" under the rate bands prints the minimum fee of
    every strategy column. Its amounts are fees also from 10'000 up; "Minimum investment" stays a base."""
    page = _page(
        [
            [("All-in fee p.a.", 50), ("Income", 200), ("Balanced", 300), ("Growth", 400)],
            [("Up to CHF 2.5 m", 50), ("1.20 %", 200), ("1.50 %", 300), ("1.70 %", 400)],
            [("Minimum", 50), ("CHF 9'000", 200), ("CHF 11'000", 300), ("CHF 12'500", 400)],
            [("Minimum investment", 50), ("CHF 750'000", 200)],
        ]
    )
    got = _got(page)
    assert {"9000", "11000", "12500"} <= {v for v, _ in got}
    assert any(v == "12500" and lab.endswith("Growth") for v, lab in got)
    assert "750000" not in {v for v, _ in got}
