"""A list with the purchases and sales under each security, its closing line last (SC-5.103). SYNTHETIC."""

from decimal import Decimal as D

import pytest

from pce.extraction import ledger
from pce.extraction.layout import Cell, Line, PageInfo

WORDS = ("ALPHA", "BETA", "GAMMA", "DELTA", "EPSILON")


def _line(top: float, name: str, *figures: tuple[float, str]) -> Line:
    """``figures``: right edge and text."""
    cells = [Cell(name, (40, top, 40 + 5 * len(name), top + 8))] if name else []
    return Line(1, cells + [Cell(t, (x - 5 * len(t), top, x, top + 8)) for x, t in figures], "test")


def _page(total: str, sales: bool = True) -> PageInfo:
    """Quantity ends at 340, opening at 420, movements at 500, closing at 580."""
    rows: list[tuple] = [("SYNTHETIC TRUST, investments",)]
    for i, word in enumerate(WORDS):
        rows.append((f"{word} SYNTHETIC FUND", (340, "100"), (420, "1,000.00"), (580, "1,000.00")))
        if sales:
            rows += [
                ("(formerly SYNTHETIC)",),
                ("01/02/25 sale", (340, f"({i + 10})"), (500, f"({i + 10}0.00)"), (580, f"({i + 10}0.00)")),
                ("", (340, f"{90 - i}"), (420, "1,000.00"), (500, f"({i + 10}0.00)"), (580, f"{90 - i}0.00")),
            ]
        else:
            rows.append(("", (340, "100"), (420, "1,000.00"), (580, "1,000.00")))
    rows += [  # sold completely
        ("OMEGA SYNTHETIC FUND", (340, "50"), (420, "500.00"), (580, "500.00")),
        ("03/02/25 sale", (340, "(50)"), (500, "(500.00)"), (580, "(500.00)")),
        ("", (340, "0"), (420, "500.00"), (500, "(500.00)"), (580, "0.00")),
        ("SIGMA SYNTHETIC FUND", (340, "70"), (420, "700.00"), (580, "700.00")),
        ("", (340, "70"), (420, "700.00"), (580, "700.00")),
        ("", (580, total)),
    ]
    return PageInfo(1, 595, 842, "test", [_line(40 + 12 * n, *r) for n, r in enumerate(rows)])


@pytest.mark.parametrize(("total", "proven"), [("5,100.00", True), ("5,100.10", False)])
def test_what_is_left_of_each_security_is_held(total: str, proven: bool) -> None:
    accounts = ledger.read([_page(total)])
    held = accounts.rows[0]
    assert accounts.proven is proven
    assert [(h.quantity, h.value) for h in held] == [
        *((D(90 - i), D(90 - i) * 10) for i in range(5)),
        (D(70), D(700)),
    ]
    assert held[0].name == "ALPHA SYNTHETIC FUND (formerly SYNTHETIC)"


def test_without_sales_it_may_be_a_subtotal() -> None:
    assert ledger.read([_page("5,700.00", sales=False)]).rows == {}
