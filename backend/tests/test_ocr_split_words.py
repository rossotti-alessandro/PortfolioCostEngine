"""OCR on a poor copy splits a word in two ("Invest ment", "Amo unt"); the reader joins it back when the
joined word is known and a half is not. Digital text is never touched. SYNTHETIC lines."""

from pce.extraction.layout import Cell, Line, rejoin_split_words


def _line(texts: list[str], engine: str = "rapidocr", y: float = 100.0) -> Line:
    return Line(
        1, [Cell(t, (60.0 + 150 * i, y, 200.0 + 150 * i, y + 8)) for i, t in enumerate(texts)], engine
    )


def test_split_cost_words_are_joined_on_ocr_lines() -> None:
    lines = [
        _line(["Invest ment Prod uct Costs"]),
        _line(["Charge Type", "Amo unt", "% of investment"], y=120),
        _line(["Ongoing Cos ts", "£2,000", "0.05%"], y=140),
        _line(["Trans action Costs", "£53,000", "1.32%"], y=160),
    ]
    rejoin_split_words(lines)
    assert [ln.text for ln in lines] == [
        "Investment Product Costs",
        "Charge Type Amount % of investment",
        "Ongoing Costs £2,000 0.05%",
        "Transaction Costs £53,000 1.32%",
    ]


def test_real_word_pairs_and_digital_text_stay_as_printed() -> None:
    ocr = _line(["costs of the fund", "per son", "Mandatory Costs", "irwest ment"])
    digital = _line(["Invest ment"], engine="pdfplumber-text", y=120)
    rejoin_split_words([ocr, digital])
    # "per son": both halves are words; "irwest ment": the joined word is unknown; capitals start words
    assert ocr.text == "costs of the fund per son Mandatory Costs irwest ment"
    assert digital.text == "Invest ment"


def test_a_word_printed_whole_elsewhere_on_the_page_counts_as_known() -> None:
    lines = [_line(["Custodian bank details"]), _line(["Custo dian", "0.10%"], y=120)]
    rejoin_split_words(lines)
    assert lines[1].text == "Custodian 0.10%"
