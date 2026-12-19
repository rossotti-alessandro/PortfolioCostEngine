"""Insurance cost tables in the layout finder: SYNTHETIC rows built in code, no real document.

Layouts seen on public insurance cost disclosures (dev pages only): the "reduction in yield" row names no
cost word, a row prints its unit once in the label ("... in CHF", "... in %"), one group label spans
several rows, and one cell lists the figures of several cases ("A: 13 | B: 13 | C: 13").
"""

from __future__ import annotations

from pce.extraction.finder import find_fees
from pce.extraction.layout import Cell, Line, PageInfo
from pce.extraction.models import Fact


def _page(rows: list[tuple[float, list[tuple[float, str]]]]) -> PageInfo:
    """A SYNTHETIC page: ``(top, [(left, text), ...])`` per line, 8 pt high, 4.5 pt per character."""
    lines = [
        Line(page=1, cells=[Cell(t, (x, y, x + 4.5 * len(t), y + 8)) for x, t in cells], engine="synthetic")
        for y, cells in rows
    ]
    return PageInfo(number=1, width=595, height=842, engine="synthetic", lines=lines)


def _found(facts: list[Fact]) -> list[tuple[str, str, str]]:
    return [(f.value or "", f.field or "", f.label) for f in facts]


def test_reduction_in_yield_row_is_a_cost_row() -> None:
    page = _page(
        [
            (100, [(40, "SYNTHETIC Beispiel 1")]),
            (120, [(40, "Szenarien"), (200, "Nach 1 Jahr"), (330, "Bis zum Ende")]),
            (140, [(40, "Renditeminderung"), (200, "5,11"), (330, "1,71")]),
            (149, [(40, "(Reduction in Yield,")]),
            (158, [(40, "RIY) pro Jahr in %")]),
        ]
    )
    got = _found(find_fees([page]))
    assert [(v, f) for v, f, _ in got] == [("5.11", "rate_pct"), ("1.71", "rate_pct")]
    assert all("Renditeminderung" in label and "SYNTHETIC Beispiel 1" in label for _, _, label in got)


def test_reduction_in_yield_wording_is_not_vetoed_as_a_return() -> None:
    page = _page([(100, [(40, "SYNTHETIC Minderung der Rendite pro Jahr"), (330, "0,02 %")])])
    assert [(v, f) for v, f, _ in _found(find_fees([page]))] == [("0.02", "rate_pct")]
    page = _page([(100, [(40, "SYNTHETIC Rendite pro Jahr"), (330, "3,31 %")])])
    assert find_fees([page]) == []


def test_group_label_spanning_rows_gives_its_unit_to_every_row() -> None:
    page = _page(
        [
            (100, [(40, "SYNTHETIC Einmalige Kosten"), (200, "Einstiegskosten"), (330, "0,42")]),
            (110, [(40, "ohne Risikokosten in %")]),
            (116, [(200, "Ausstiegskosten"), (330, "0,00")]),
            (131, [(40, "Laufende Kosten in %"), (200, "Transaktionskosten"), (330, "0,97")]),
        ]
    )
    got = _found(find_fees([page]))
    assert [(v, f) for v, f, _ in got] == [("0.42", "rate_pct"), ("0.00", "rate_pct"), ("0.97", "rate_pct")]
    assert "SYNTHETIC Einmalige Kosten ohne Risikokosten in % Ausstiegskosten" in got[1][2]
    assert "Einmalige" not in got[2][2]


def test_bare_amounts_take_the_currency_printed_once_in_the_row_label() -> None:
    page = _page(
        [
            (100, [(40, "SYNTHETIC Risikokosten"), (200, "A: 13 | B: 13 | C: 14"), (330, "37")]),
            (109, [(40, "kumuliert in CHF")]),
            (130, [(40, "Anzahl Kostenarten"), (200, "A: 13 | B: 13 | C: 14"), (330, "37")]),
        ]
    )
    facts = find_fees([page])
    assert [(f.value, f.field, f.currency) for f in facts] == [
        ("13", "amount", "CHF"),
        ("13", "amount", "CHF"),
        ("14", "amount", "CHF"),
        ("37", "amount", "CHF"),
    ]
    assert all("Risikokosten kumuliert in CHF" in f.label for f in facts)


def test_column_header_wrapped_over_lines_is_read_whole() -> None:
    page = _page(
        [
            (
                100,
                [
                    (40, "SYNTHETIC Szenarien"),
                    (200, "Sie lösen den Vertrag nach"),
                    (360, "Sie halten den Vertrag"),
                ],
            ),
            (109, [(200, "1 Jahr auf."), (360, "bis zum Ende der")]),
            (118, [(360, "Vertragslaufzeit.")]),
            (135, [(40, "Kosten in %"), (200, "5,11"), (360, "1,71")]),
        ]
    )
    got = _found(find_fees([page]))
    assert [v for v, _, _ in got] == ["5.11", "1.71"]
    assert got[0][2].endswith("Kosten in % | Sie lösen den Vertrag nach 1 Jahr auf.")
    assert got[1][2].endswith("Kosten in % | Sie halten den Vertrag bis zum Ende der Vertragslaufzeit.")


def test_label_continued_in_lowercase_on_the_next_valued_line_names_the_fee() -> None:
    page = _page(
        [
            (60, [(40, "SYNTHETIC Piattaforma")]),
            (100, [(200, "In alternativa su indicazione del Cliente"), (420, "8,00 Euro")]),
            (109, [(200, "commissione fissa per ordine"), (400, "+ spese 9,00 Euro")]),
            (130, [(200, "Massimo per ordine"), (420, "19,95 Euro")]),
        ]
    )
    got = _found(find_fees([page]))
    assert [v for v, _, _ in got] == ["8.00", "9.00", "19.95"]
    assert "In alternativa su indicazione del Cliente commissione fissa per ordine" in got[0][2]


def test_section_title_is_not_a_wrapped_row_label_and_is_read_whole() -> None:
    page = _page(
        [
            (60, [(40, "SYNTHETIC Zusammensetzung der Gesamtkosten bis Ende der vorgesehenen Laufzeit")]),
            (69, [(40, "umgelegt pro Jahr")]),
            (100, [(40, "Einmalige Kosten"), (200, "Einstiegskosten"), (330, "0,42 %")]),
            (109, [(40, "ohne Risikoanteil")]),
            (125, [(40, "Laufende Kosten"), (200, "Transaktionskosten"), (330, "0,97 %")]),
        ]
    )
    got = _found(find_fees([page]))
    title = "SYNTHETIC Zusammensetzung der Gesamtkosten bis Ende der vorgesehenen Laufzeit umgelegt pro Jahr"
    assert [label.split(" › ")[0] for _, _, label in got] == [title, title]


def test_printed_zero_under_an_amount_header_is_a_figure() -> None:
    page = _page(
        [
            (100, [(40, "SYNTHETIC cost item"), (300, "Amount"), (380, "% of Invest.")]),
            (115, [(40, "Custody costs"), (300, "390"), (380, "0,78%")]),
            (130, [(40, "Embedded costs of the instrument"), (300, "0"), (380, "0,00%")]),
            (145, [(40, "Number of cost items"), (200, "0")]),
        ]
    )
    facts = find_fees([page])
    assert [(f.value, f.field) for f in facts] == [
        ("390", "amount"),
        ("0.78", "rate_pct"),
        ("0", "amount"),
        ("0.00", "rate_pct"),
    ]


def test_inducement_table_is_a_cost_table() -> None:
    page = _page(
        [
            (60, [(40, "SYNTHETIC Retrocessioni relative ai fondi di investimento")]),
            (100, [(40, "Categoria"), (330, "Valori medi")]),
            (115, [(40, "Fondi azionari"), (330, "0.71%")]),
        ]
    )
    got = _found(find_fees([page]))
    assert [(v, f) for v, f, _ in got] == [("0.71", "rate_pct")]
    assert got[0][2].endswith("Fondi azionari | Valori medi")


def test_column_header_with_a_number_in_it_is_still_the_header() -> None:
    page = _page(
        [
            (60, [(40, "SYNTHETIC Andamento dei costi nel tempo")]),
            (80, [(40, "Le tabelle mostrano gli importi prelevati per coprire i costi e variano molto.")]),
            (100, [(300, "In caso di uscita dopo 1 anno"), (450, "In caso di uscita dopo 5 anni")]),
            (115, [(40, "Costi totali"), (300, "€ 152"), (450, "€ 344")]),
        ]
    )
    got = _found(find_fees([page]))
    assert got[0][2].endswith("Costi totali | In caso di uscita dopo 1 anno")
    assert got[1][2].endswith("Costi totali | In caso di uscita dopo 5 anni")


def test_line_stating_the_invested_amount_is_not_a_section_title() -> None:
    """SYNTHETIC example block: "Einmaleinlage CHF 60 000.–" is the money put in, so it is no fee value;
    it is no title either, and does not make the section path longer than the label can hold."""
    page = _page(
        [
            (30, [(40, "SYNTHETIC Beispiel 1")]),
            (58, [(40, "Einmaleinlage CHF 60 000.–")]),
            (80, [(40, "Szenarien"), (300, "Sie lösen den Vertrag nach")]),
            (89, [(300, "1 Jahr auf.")]),
            (110, [(40, "Renditeminderung pro Jahr"), (300, "6,34 %")]),
        ]
    )
    assert _found(find_fees([page])) == [
        (
            "6.34",
            "rate_pct",
            "SYNTHETIC Beispiel 1 › Renditeminderung pro Jahr | Sie lösen den Vertrag nach 1 Jahr auf.",
        )
    ]


def test_death_cover_premium_in_a_scenario_block_is_a_cost() -> None:
    """SYNTHETIC insurance KID: the death scenario prints the premium for the death cover. It is taken
    from the investment, so it is a cost; the benefit paid out in the same block is not."""
    page = _page(
        [
            (30, [(40, "SYNTHETIC Szenario im Todesfall")]),
            (50, [(40, "Todesfall"), (300, "1 Jahr"), (420, "8 Jahre")]),
            (66, [(40, "Was die Begünstigten bekommen könnten"), (300, "10.625 EUR"), (420, "12.304 EUR")]),
            (82, [(40, "Versicherungsprämie im Zeitverlauf"), (300, "4 EUR"), (420, "47 EUR")]),
        ]
    )
    got = _found(find_fees([page]))
    assert [(v, lab.split(" › ")[-1]) for v, _, lab in got] == [
        ("4", "Versicherungsprämie im Zeitverlauf | 1 Jahr"),
        ("47", "Versicherungsprämie im Zeitverlauf | 8 Jahre"),
    ]


def test_range_written_with_a_word_gives_its_unit_to_both_ends() -> None:
    """SYNTHETIC cost-over-time rows of an insurance KID: "0,2 bis 3,0%" is a range of rates and
    "€ 22 bis 270" a range of amounts. The unit printed once belongs to both ends."""
    page = _page(
        [
            (30, [(40, "SYNTHETIC Kosten im Zeitverlauf")]),
            (50, [(300, "Wenn Sie nach 1 Jahr aussteigen")]),
            (66, [(40, "Gesamtkosten Anlageoption"), (300, "€ 22 bis 270")]),
            (82, [(40, "Jährliche Auswirkungen der Kosten"), (300, "0,2 bis 3,0%")]),
        ]
    )
    got = {(v, f, c) for v, f, c in ((f.value, f.field, f.currency) for f in find_fees([page]))}
    assert got == {
        ("22", "amount", "EUR"),
        ("270", "amount", "EUR"),
        ("0.2", "rate_pct", None),
        ("3.0", "rate_pct", None),
    }


def test_annual_reduction_in_yield_wordings_are_cost_rows() -> None:
    """SYNTHETIC Swiss insurance sheets name the reduction in yield with the period inside the phrase
    ("riduzione annua del rendimento", "diminuzione del rendimento annuo", "diminution du rendement"),
    also under a "scenarios" heading, where a row that names no cost is a return."""
    for wording in (
        "Riduzione annua del rendimento",
        "Riduzione annuale del rendimento (%)",
        "Ne consegue una diminuzione del rendimento annuo",
        "Il en découle la diminution du rendement",
        "Réduction annuelle du rendement",
    ):
        page = _page(
            [
                (100, [(40, "SYNTHETIC Scenari"), (300, "dopo 1 anno"), (420, "alla scadenza")]),
                (116, [(40, wording), (300, "6,13 %"), (420, "1,73 %")]),
            ]
        )
        got = _found(find_fees([page]))
        assert [(v, f) for v, f, _ in got] == [("6.13", "rate_pct"), ("1.73", "rate_pct")], wording


def test_supplementary_insurance_premium_in_a_scenario_block_is_a_cost() -> None:
    """SYNTHETIC: "Prime au titre de l'assurance complémentaire" is the premium for the cover, a cost."""
    page = _page(
        [
            (100, [(40, "SYNTHETIC Scénarios de résiliation"), (300, "Après un an"), (420, "A l'échéance")]),
            (
                116,
                [
                    (40, "Prime au titre de l’assurance complémentaire"),
                    (300, "CHF 88.00"),
                    (420, "CHF 88.00"),
                ],
            ),
        ]
    )
    assert [(v, f) for v, f, _ in _found(find_fees([page]))] == [("88.00", "amount"), ("88.00", "amount")]
