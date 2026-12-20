"""Rows of a price list that name a service but say no fee word. SYNTHETIC lines.

A bank's price list prints "ACCREDITO CEDOLE ... 2,98 Euro" or "Raccomandata € 6,50": the label names what
is done, the amount is the price. In a document typed as a price list such a row is kept when its amount
stands in the column of a row that does name a fee, and it always goes to review.
"""

from __future__ import annotations

from pce.extraction import verify
from pce.extraction.finder import find_fees
from pce.extraction.layout import Cell, Line, PageInfo


def _row(y: float, label: str, value: str = "", x: float = 311.0) -> Line:
    cells = [Cell(label, (42.0, y, 42.0 + 4.5 * len(label), y + 7))]
    if value:
        cells.append(Cell(value, (x, y, x + 4.5 * len(value), y + 7)))
    return Line(1, cells, "pdfplumber-text")


def _list(x: float = 311.0) -> list[PageInfo]:
    lines = [
        _row(60, "SYNTHETIC PAGAMENTO CEDOLE E DIVIDENDI E RIMBORSO TITOLI SCADUTI"),
        _row(76, "- ACCREDITO CEDOLE SU TITOLI ITALIANI", "2,98 Euro", x),
        _row(92, "- RIMBORSO TITOLI ESTERI", "3,10 Euro", x),
        _row(108, "- ACCREDITO DIVIDENDI SU TITOLI ESTERI", "3,20 Euro", x),
        _row(130, "SPESE PER OPERAZIONI VARIE SUL CAPITALE (PER OGNI OPERAZIONE)"),
        _row(146, "- CONVERSIONE TITOLI ITALIANI", "8,91 Euro"),
    ]
    return [PageInfo(1, 595.0, 842.0, "pdfplumber-text", lines)]


def test_priced_row_in_a_fee_column_of_a_price_list_is_kept_for_review() -> None:
    facts = find_fees(_list(), price_list=True)
    got = {f.value: f for f in facts}
    assert {"2.98", "3.10", "3.20", "8.91"} <= set(got)  # crediting a dividend is a service with a price
    assert "ACCREDITO CEDOLE SU TITOLI ITALIANI" in got["2.98"].label
    assert got["2.98"].extra["fee_context"] == "column"
    verify.verify(facts, [], None)
    assert got["2.98"].review.status == "needs_review"
    assert "fee_named_by_column_only" in got["2.98"].review.reasons
    assert got["8.91"].review.status == "accepted"


def test_same_rows_outside_a_price_list_stay_out() -> None:
    assert {f.value for f in find_fees(_list())} == {"8.91"}


def test_priced_row_in_another_column_stays_out() -> None:
    assert {f.value for f in find_fees(_list(x=420.0), price_list=True)} == {"8.91"}


def test_dividend_paid_in_a_price_list_column_stays_out() -> None:
    lines = [
        _row(60, "SYNTHETIC Dividendo lordo", "3,20 Euro"),
        _row(76, "Spese di custodia", "8,91 Euro"),
    ]
    got = find_fees([PageInfo(1, 595.0, 842.0, "pdfplumber-text", lines)], price_list=True)
    assert {f.value for f in got} == {"8.91"}


def test_amount_per_contract_is_a_price() -> None:
    lines = [
        _row(60, "SYNTHETIC Opzioni su indice", "2,5€ a contratto"),
        _row(76, "Futures su indice", "USD 3 per contract"),
    ]
    got = find_fees([PageInfo(1, 595.0, 842.0, "pdfplumber-text", lines)])
    assert {f.value for f in got} == {"2.5", "3"}
