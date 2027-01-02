"""Names above their figures, and lists of names and amounts in two halves (SC-5.93). SYNTHETIC pages."""

from decimal import Decimal as D

from pce.extraction import columns, holdings
from pce.extraction.layout import Cell, Line, PageInfo


def _page(rows: list[list[tuple[float, str]]], number: int = 1) -> PageInfo:
    """Cells as (left edge, text); figures end 50 points right of their edge."""
    lines = []
    for i, row in enumerate(rows):
        top = 50 + 11.0 * i
        cells = []
        for x, text in row:
            figure = text[:1].isdigit() or text[:1] in "$-"
            box = (x + 50 - 5 * len(text), top, x + 50, top + 9) if figure else (x, top, x + 100, top + 9)
            cells.append(Cell(text, box))
        lines.append(Line(number, cells, "pdfplumber-text"))
    return PageInfo(number, 792, 612, "pdfplumber-text", lines)


def _bond(name: str, rate: str, code: str, figures: tuple[str, str, str]) -> list[list[tuple[float, str]]]:
    return [
        [(54, name)],
        [(54, f"RATE {rate}% MAT 02/26/2034")],
        [(54, "FIXED RATE CD")],
        [(54, "ACCRUED INTEREST $30.71")],
        [(54, f"CUSIP {code}")],
        [(54, "EAI: $623 Current yield: 3.26%"), *zip((276, 400, 591), figures, strict=True)],
    ]


def test_the_name_is_the_first_line_of_a_holding_whose_figures_stand_on_the_last() -> None:
    page = _page(
        [
            [(54, "Holding"), (276, "Quantity"), (400, "Price"), (591, "Value")],
            *_bond("ALPHA SYNTHETIC BANK", "03.2500", "177517AB5", ("115,000.000", "99.000", "113,850.00")),
            *_bond("BETA SYNTHETIC BANK", "02.7500", "949763A48", ("200,000.000", "98.000", "196,000.00")),
            *_bond("GAMMA SYNTHETIC BANK", "01.2500", "05580AZW7", ("100,000.000", "97.000", "97,000.00")),
        ]
    )
    read = holdings.read_page(page)
    assert [h.name.split(" SYNTHETIC")[0] for h in read] == ["ALPHA", "BETA", "GAMMA"]
    assert all("EAI" not in h.name and "ACCRUED" not in h.name for h in read)


def _halves(start: int, count: int) -> list[list[tuple[float, str]]]:
    names = [f"{chr(65 + k // 26)}{chr(65 + k % 26)}X SYNTHETIC" for k in range(start, start + 2 * count)]
    return [
        [(48, names[i]), (284, f"{1001 + i},250,107"), (356, names[count + i]), (530, f"{2001 + i},600,311")]
        for i in range(count)
    ]


def _sum(rows: list[list[tuple[float, str]]]) -> int:
    return sum(int(text.replace(",", "")) for row in rows for _, text in row if text[:1].isdigit())


def _list(total_off: int = 0) -> list[PageInfo]:
    first, second = _halves(0, 16), _halves(40, 6)
    short = [[(48, f"FUND {c * 3}"), (284, f"{5 + i},000,000")] for i, c in enumerate("PQRSTU")]
    total = _sum(first) + _sum(second) + total_off
    return [
        _page([[(48, "Held directly"), (284, "£"), (530, "£")], *first]),
        _page(
            [
                *second,
                [(48, "Total direct"), (284, f"{total:,}")],
                [(48, "Held through funds")],
                *short,
                [(48, "Total through funds"), (284, f"{_sum(short):,}")],
            ],
            2,
        ),
    ]


def test_a_list_in_two_halves_over_two_pages_is_proven_by_its_total() -> None:
    read = columns.listed(_list())
    assert {page: len(rows) for page, rows in read.items()} == {0: 32, 1: 12 + 6}
    assert read[0][0].value == D(1001250107)


def test_a_list_that_misses_its_total_gives_nothing() -> None:
    assert columns.listed(_list(total_off=5000)) == {}
