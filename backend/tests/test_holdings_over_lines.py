"""Holdings over several lines, market beside cost, movements and totals (SC-5.94). SYNTHETIC pages."""

from decimal import Decimal as D

from pce.extraction import blocks, columns, holdings, totals
from pce.extraction.layout import Cell, Line, PageInfo


def _page(rows: list[tuple[float, list[tuple[float, str]]]], number: int = 1) -> PageInfo:
    """Lines as (top, cells), cells as (left edge, text); figures end 50 points right of their edge."""
    lines = []
    for top, row in rows:
        cells = []
        for x, text in row:
            figure = text[:1].isdigit() or text[:1] in "£-("
            box = (x + 50 - 5 * len(text), top, x + 50, top + 5) if figure else (x, top, x + 90, top + 5)
            cells.append(Cell(text, box))
        lines.append(Line(number, cells, "pdfplumber-text"))
    return PageInfo(number, 792, 792, "pdfplumber-text", lines)


CODES = ("177517AB5", "949763A48", "05580AZW7", "254673E77", "38148PJ81", "3133EMRX6")


def _three_lines() -> PageInfo:
    """The code stands left, the name over and under the quantity, price over nothing, value over book."""
    rows: list[tuple[float, list[tuple[float, str]]]] = [
        (20, [(40, "Cusip"), (120, "Security Description"), (260, "Par Value"), (400, "Price")]),
        (26, [(500, "Market Value")]),
        (32, [(500, "Book Value")]),
    ]
    for i, code in enumerate(CODES):
        top = 50 + 20.0 * i
        quantity = 100_000 + 10_000 * i
        rows += [
            (
                top,
                [
                    (120, f"ALPHA{'BCDEFG'[i]} SYNTHETIC"),
                    (400, "99.50"),
                    (500, f"{quantity * 995 // 1000:,}.00"),
                ],
            ),
            (top + 5, [(40, code), (260, f"{quantity:,}.00")]),
            (top + 10, [(120, "FUNDING CORP"), (500, f"{quantity + 17:,}.00")]),
        ]
    return _page(rows)


def test_a_holding_over_three_lines_is_read_as_one() -> None:
    page = _three_lines()
    assert len(holdings.read_page(page)) < len(CODES)
    one, printed = blocks.joined(page)
    read = holdings.read_page(one)
    assert [r.value for r in read] == [D(100_000 + 10_000 * i) * D("0.995") for i in range(len(CODES))]
    assert read[0].name.startswith("ALPHAB SYNTHETIC FUNDING CORP")
    evidence = printed.lines[read[0].line].text
    assert "99,500.00" in evidence and "177517AB5" in evidence  # all that is printed of it


def test_a_page_with_one_line_per_holding_stays_as_it_is() -> None:
    rows = [(20.0, [(40, "Name"), (260, "Quantity"), (400, "Price"), (500, "Market Value")])]
    rows += [
        (40 + 12.0 * i, [(40, f"BETA{c} SYNTHETIC"), (260, "100"), (400, "10.00"), (500, "1,000.00")])
        for i, c in enumerate("ABCDEF")
    ]
    page = _page(rows)
    assert blocks.joined(page) == (page, page)


def _amounts(titles: list[tuple[float, str]], count: int = 16) -> tuple[PageInfo, int]:
    rows: list[tuple[float, list[tuple[float, str]]]] = [(20, titles)]
    for i in range(count):
        cells = [
            (40, f"GAMMA{chr(65 + i)} SYNTHETIC"),
            (300, f"£{200 + i},311.00"),
            (450, f"£{300 + 2 * i},107.00"),
        ]
        rows.append((40 + 12.0 * i, cells))
    cost = sum((200 + i) * 1000 + 311 for i in range(count))
    market = sum((300 + 2 * i) * 1000 + 107 for i in range(count))
    rows.append((60 + 12.0 * count, [(40, "Total"), (300, f"£{cost:,}.00"), (450, f"£{market:,}.00")]))
    return _page(rows), market


def test_the_market_value_is_taken_when_the_cost_stands_beside_it() -> None:
    page, market = _amounts([(40, "Holding"), (300, "Cost"), (450, "Market Value")])
    (rows,) = columns.listed([page]).values()
    assert len(rows) == 16 and sum(r.value for r in rows) == market


def test_a_value_taken_from_the_cost_moves_to_the_market_value() -> None:
    page, _ = _amounts([(40, "Holding"), (300, "Cost"), (450, "Market Value")])
    cols = columns.find_columns(page)
    for c, role in zip(cols, ("name", "value", "ignore"), strict=True):
        c.role = role
    assert [c.role for c in columns._market_value(page, cols)] == ["name", "ignore", "value"]


def test_two_market_values_decide_nothing() -> None:
    page, _ = _amounts([(40, "Holding"), (300, "Market Value"), (450, "Market Value")])
    cols = columns.find_columns(page)
    before = [c.role for c in cols]
    assert [c.role for c in columns._market_value(page, cols)] == before


def test_payments_to_come_are_no_holdings() -> None:
    page, _ = _amounts(
        [(40, "Transaction Type"), (200, "Payment Date"), (300, "Principal"), (450, "Balance")]
    )
    assert columns.listed([page]) == {}


def _total(label: list[tuple[float, str]], amount: str) -> PageInfo:
    return _page([(20.0, [(40, "DELTA SYNTHETIC"), (450, "1,000.00")]), (40.0, [*label, (450, amount)])])


def test_total_and_average_is_a_total() -> None:
    found = totals.find([_total([(40, "Total / Average")], "3,000.00")], [D(1000), D(2000)])
    assert found and found.agrees


def test_a_sum_without_a_word_counts_only_when_it_agrees() -> None:
    page = _total([], "3,000.00")
    found = totals.find([page], [D(1000), D(2000)])
    assert found and found.agrees and found.value == 3000
    assert totals.find([page], [D(1000), D(1500)]) is None


def test_a_total_followed_by_its_date_is_compared() -> None:
    page = _total([(40, "Total Ending Value (August 31, 2020)")], "3,500.00")
    found = totals.find([page], [D(1000), D(2000)])
    assert found and not found.agrees and found.value == 3500


def test_the_code_closes_the_first_line_of_a_name_over_two_lines() -> None:
    rows: list[tuple[float, list[tuple[float, str]]]] = [
        (20, [(40, "Shares"), (200, "Price"), (320, "Market Value")]),
    ]
    for i, name in enumerate(("Epsilon", "Zeta", "Eta")):
        top = 40 + 40.0 * i
        rows += [
            (top, [(40, f"{name} Synthetic Spon Adr - SY{'ABC'[i]}")]),
            (top + 9, [(40, "Repstg 1 Ord Sh")]),
            (top + 20, [(40, f"{100 + i}.000"), (200, "10.0000"), (320, f"{1000 + 10 * i:,}.00")]),
        ]
    read = holdings.read_page(_page(rows))
    assert [r.name for r in read] == [
        f"{n} Synthetic Spon Adr Repstg 1 Ord Sh" for n in ("Epsilon", "Zeta", "Eta")
    ]
