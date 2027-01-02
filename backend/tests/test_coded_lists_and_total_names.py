"""Lists proven by security numbers, companies called Total, lots repeated in a list (SC-5.97). SYNTHETIC."""

from decimal import Decimal as D

import pytest

from pce.extraction import columns, holdings
from pce.extraction.layout import Cell, Line, PageInfo
from pce.extraction.models import DocumentProfile
from pce.extraction.parsers import _add_titled_holdings

NAMES = [
    f"{a}{b} Synthetic" for a in ("Alfa", "Beta", "Gamma", "Delta") for b in ("one", "two", "three", "four")
]


def _cusip(number: int) -> str:
    """A made-up number with a right check digit."""
    return next(c for d in range(10) if holdings.is_cusip(c := f"ZZ{number:06d}{d}"))


def _page(rows: list[list[str]], edges: tuple[int, ...], number: int = 1) -> PageInfo:
    """Lines 12 points apart; texts start at their edge, figures end 50 points right of it."""
    lines = []
    for i, row in enumerate(rows):
        cells, top = [], 30 + 12.0 * i
        for x, text in zip(edges, row, strict=False):
            figure = text.replace(",", "").replace(".", "").isdigit()
            left = x + 50 - 5 * len(text) if figure else x
            cells.append(Cell(text, (left, top, left + 5 * len(text), top + 6)))
        lines.append(Line(number, cells, "pdfplumber-text"))
    return PageInfo(number, 792, 792, "pdfplumber-text", lines)


EDGES = (40, 130, 300, 400, 500)


def _bonds(title: str, misread: int = 0) -> PageInfo:
    rows = [["CUSIP", "Issuer", "Par Value", "Book Value", title]]
    for i, name in enumerate(NAMES[:9]):
        code = _cusip(i) if i >= misread else _cusip(i)[:-1] + "O"
        rows.append([code, name, f"{i + 1},000,000", f"{i + 1},000,100", f"{i + 1},004,{500 + i}"])
    return _page(rows, EDGES)


@pytest.mark.parametrize("misread", [0, 2])
def test_security_numbers_and_the_title_prove_a_list_without_prices(misread: int) -> None:
    read = columns.learned_rows(_bonds("Market Value", misread))
    assert [(r.name, r.value) for r in read] == [
        (n, D(1_000_000 * (i + 1) + 4500 + i)) for i, n in enumerate(NAMES[:9])
    ]
    assert read[-1].code == _cusip(8)


def test_a_sum_without_a_security_number_is_no_holding() -> None:
    page = _bonds("Market Value")
    page.lines += _page([[]] * 10 + [["", "", "45,000,000", "45,000,900", "45,040,536"]], EDGES).lines[-1:]
    assert len(columns.learned_rows(page)) == 9


@pytest.mark.parametrize(
    ("text", "total"),
    [
        ("TOTALENERGIES SE", False),
        ("TotalEnergies SE 25/3/26", False),
        ("TOTAL CAP INTL 25/3/26", False),
        ("TOTAL SA", False),
        ("TOTALE PORTAFOGLIO", True),
        ("Total capital", True),
        ("Total", True),
    ],
)
def test_the_oil_company_is_no_total(text: str, total: bool) -> None:
    assert bool(holdings._TOTAL.match(text)) is total


def _list(names: list[str], values: list[int], number: int, total: int | None = None) -> PageInfo:
    rows = [["Holding", "Cost", "Market Value"]]
    rows += [[n, f"{v + 7:,}", f"{v:,}"] for n, v in zip(names, values, strict=True)]
    rows += [["Total", f"{total + 7 * 20:,}", f"{total:,}"]] if total else []
    return _page(rows, (40, 300, 400), number)


def test_equal_lots_on_two_pages_of_one_list_both_count() -> None:
    names, values = NAMES[:10], [1_000_000 + 1_001 * i for i in range(10)]
    last = [*NAMES[10:], "Omega Synthetic", "Sigma Synthetic", "Kappa Synthetic", NAMES[9]]
    more = [*(2_000_000 + 1_003 * i for i in range(9)), values[9]]
    pages = [_list(names, values, 1), _list(last, more, 2, sum(values) + sum(more))]
    facts = _add_titled_holdings(pages, DocumentProfile(doc_type="portfolio_statement", type_score=1), [])
    assert sum(D(f.value) for f in facts) == sum(values) + sum(more)


def test_asset_classes_in_italian_are_no_holdings() -> None:
    assert all(
        map(columns._NO_HOLDING.match, ("Partecipazioni", "Titoli di debito corporate", "Fondi", "Azioni"))
    )
    assert not any(
        map(columns._NO_HOLDING.match, ("Azioni Intesa", "Fondi Arca RR", "Titoli di Stato BTP 2030"))
    )


@pytest.mark.parametrize(("title", "count"), [("Transaction Type", 0), ("Asset Type", 9)])
def test_purchases_with_security_numbers_are_no_holdings(title: str, count: int) -> None:
    page = _bonds("Market Value")
    page.lines[0] = _page(
        [[title, "Issuer", "Par Value", "Book", "Amount" if count == 0 else "Market Value"]], EDGES
    ).lines[0]
    assert len(columns.learned_rows(page)) == count
