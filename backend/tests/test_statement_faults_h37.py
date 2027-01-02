"""Faults seen on new public statements (SC-5.104): spaced figures, a report with what was paid taken for a
fund's factsheet, a list that goes on, and lists of interest, trades and endowment funds. SYNTHETIC."""

from pce.extraction import columns
from pce.extraction.layout import Cell, Line, PageInfo, _closed_up
from pce.extraction.parsers import _add_titled_holdings, _fund_document, classify


def _page(rows: list[list[tuple[float, str]]], number: int = 1) -> PageInfo:
    """Cells as (left edge, text); a figure ends 60 points right of it."""
    lines = []
    for n, row in enumerate(rows):
        top = 40 + 12 * n
        cells = [
            Cell(t, (x + 60 - 5 * len(t), top, x + 60, top + 8))
            if t[:1].isdigit()
            else Cell(t, (x, top, x + 5 * len(t), top + 8))
            for x, t in row
        ]
        lines.append(Line(number, cells, "test"))
    return PageInfo(number, 700, 842, "test", lines)


def _spaced(text: str) -> Cell:
    words, at = [], 0
    for word in text.split():
        words.append((at, (5.0 * at, 0.0, 5.0 * (at + len(word)), 8.0)))
        at += len(word) + 1
    return Cell(text, (0.0, 0.0, 5.0 * len(text), 8.0), words)


def test_spaces_inside_figures_and_dates_are_closed() -> None:
    cell = _closed_up(_spaced("05 / 31 / 2021 06 / 03 / 2021 SOLD 1 , 205 , 092 . 734"))
    assert cell.text == "05/31/2021 06/03/2021 SOLD 1,205,092.734"
    assert [at for at, _ in cell.words] == [0, 11, 22, 27]
    assert cell.words[1][1] == (75.0, 0.0, 145.0, 8.0)
    plain = _spaced("Article 3 , page 12 . Next")
    assert _closed_up(plain) is plain


def test_a_monthly_report_with_cost_and_gain_is_no_factsheet() -> None:
    titles = [(40, "Equities"), (200, "Shares"), (280, "Price"), (360, "Market Value")]
    first = _page([[(40, "SYNTHETIC student portfolio, monthly report")]])
    assert _fund_document([first, _page([titles], 2)]) == "factsheet"
    assert _fund_document([first, _page([[*titles, (440, "Cost"), (520, "Gain/Loss")]], 2)]) is None


ISINS = ("DE000BU0E329", "NL0015002N80", "US3696043013", "US5324571083", "US11135F1012", "DE0001102465")


def _list(isins: tuple[str, ...], titles: bool) -> list[list[tuple[float, str]]]:
    head = [[(40, "DENOMINAZIONE"), (250, "CODICE ISIN"), (440, "VALORE €")]] if titles else []
    return head + [
        [(40, f"SYNTHETIC {'ABCDEF'[n]} SPA"), (250, isin), (440, f"1.{527 - int(isin[-1]) - 20 * n}.102")]
        for n, isin in enumerate(isins)
    ]


def _held(second: list[list[tuple[float, str]]]) -> list[int]:
    pages = [_page(_list(ISINS[:4], True)), _page(second, 2)]
    return [f.evidence.page for f in _add_titled_holdings(pages, classify(pages), [])]


def test_a_list_goes_on_under_the_same_titles() -> None:
    hedges = [[(40, "DIVISA"), (250, "TIPO POSIZIONE"), (440, "CONTROVALORE €")]]
    hedges += [[(40, "USD"), (250, "CORTA"), (440, "8.301.758")]]
    assert _held(_list(ISINS[4:], True) + hedges) == [1, 1, 1, 1, 2, 2]


def test_a_list_of_purchases_on_the_next_page_does_not_go_on() -> None:
    bought = [[(40, "Di seguito la movimentazione")], [(40, "Titolo"), (250, "Codice"), (440, "Acquisto")]]
    assert _held(bought + _list(ISINS[4:], False)) == [1, 1, 1, 1]


def test_lists_of_what_was_earned_traded_or_rolled_forward_are_not_held() -> None:
    row = [(40, "SYNTHETIC FUND"), (200, "1,000.00"), (280, "2,000.00"), (360, "3,000.00"), (440, "4,000.00")]
    rolled = [
        (40, "Name"),
        (200, "Additions"),
        (280, "Disbursements"),
        (360, "Earnings"),
        (440, "Market Value"),
    ]
    for titles in ([(40, "Interest Earnings")], [(40, "Schedule Of Purchases")], rolled):
        assert columns.moves_from(_page([titles, row])) == 0
    with_value = [[(40, "Interest Earnings")], [(40, "Name"), (200, "Market Value")], row]
    assert columns.moves_from(_page(with_value)) == 3
    assert columns.NOT_A_HOLDING.match("DIVIDEND ON 1,710,017.79 SHS SYNTHETIC")
    assert not columns.NOT_A_HOLDING.match("LONG DURATION SYNTHETIC FUND")


def test_the_value_of_all_owners_wins_over_the_share_of_one() -> None:
    titles = [(40, "Manager"), (200, "$ Value"), (360, "$ Value"), (440, "Cost")]
    rows = [
        [
            (40, f"SYNTHETIC {c} Equity Fund"),
            (200, f"{37 + i},251,938"),
            (360, "240,648" if i % 3 != 2 else "-"),
            (440, "31,251,938"),
        ]
        for i, c in enumerate("ABCDEFGHI")
    ]
    guessed = columns.guess_columns(_page([titles, *rows]))
    assert next(c for c in guessed if c.role == "value").x1 < 300
