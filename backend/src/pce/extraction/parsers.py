"""Deterministic, layout-generic parsers for born-digital and OCR'd documents.

These parsers do not know any specific bank. They rely on: valid ISINs, the
multilingual fee vocabulary, amount/percent patterns and table headers. Anything
they cannot place lands as a warning for human review, never as a guessed value.
"""

from __future__ import annotations

import difflib
import itertools
import os
import re
import time
from collections import Counter
from collections.abc import Sequence
from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal

from openpyxl import load_workbook
from openpyxl.utils import get_column_letter

from ..finance.isin import ISIN_RE, is_valid_isin
from ..finance.money import parse_amount, parse_percent
from . import (
    bands,
    blocks,
    columns,
    ech0196,
    finder,
    holdings,
    ledger,
    linker,
    lots,
    proposals,
    revalidate,
    ruled,
    tablemodel,
    totals,
    trust,
    turned,
    units,
    verify,
    vlm_context,
)
from .layout import OCR_ENGINES, Line, PageInfo, read_pdf
from .models import DocType, DocumentProfile, Evidence, ExtractionResult, Fact, Review
from .vocab import (
    AMOUNT,
    DATE_RANGE,
    DOC_TYPE_KEYWORDS,
    FEE_SECTION,
    FX_RATE,
    JURISDICTION_HINTS,
    LANG_HINTS,
    PERCENT,
    QUARTER_WORDS,
    WEAK_TYPE_KEYWORDS,
    find_dates,
    map_fee_label,
    ocr_clean,
    printed_dates,
)

EXTRACTOR_VERSION = "pce-rules-0.1"
CURRENCIES = ("CHF", "EUR", "USD", "GBP")


def _ev(line: Line, page: PageInfo, cells=None) -> Evidence:
    bbox = line.bbox_of(cells) if cells else line.bbox
    return Evidence(
        page=line.page,
        bbox=[round(v, 2) for v in bbox],
        page_width=page.width,
        page_height=page.height,
        snippet=line.text[:300],
        engine=line.engine,
        confidence=line.confidence,
    )


_CCY_SYMBOL = re.compile(r"^([-−(]?)\s*(?:[£$€]|GBP)\s*")
_FOOTER = re.compile(r"©|\b(?:page|seite|pagina|pagine)\b|\btel\.?\b|www\.|https?://", re.I)
# Same cut as the finder: CHF 10'000 beside a rate is the example investment, not the fee.
_INVESTED_BASE = Decimal("10000")


def _footer_or_invested_base(line: Line, amounts: list[tuple[int, Decimal]]) -> bool:
    """A footer page number, or the single large amount an illustration invests next to a rate.

    Neither is a cost. A real fee on the same line (a second amount, or a smaller amount
    next to its rate) is kept.

    shortcut: a real fee of CHF 10'000 or more printed beside its rate on one line is skipped
    with the invested amount, upgrade when the column header says which number is the cost.
    """
    bare = all(a == a.to_integral_value() and abs(a) < _INVESTED_BASE for _, a in amounts)
    if _FOOTER.search(line.text) and bare:
        return True
    return bool(PERCENT.search(line.text) and len(amounts) == 1 and abs(amounts[0][1]) >= _INVESTED_BASE)


_SYMBOL_CCY = {"£": "GBP", "€": "EUR", "$": "USD"}
_QTY_PRICE_VALUE = re.compile(r"quantit|stück|menge|nombre|units", re.I)
_PRICE_4DP = re.compile(r"^[£$€]?\s*(\d{1,3}(?:,\d{3})*\.\d{2,6})$")


def _amount_cells(line: Line) -> list[tuple[int, Decimal]]:
    out = []
    for i, c in enumerate(line.cells):
        t = _CCY_SYMBOL.sub(r"\1", c.text.strip())  # "£9,399.51", "-£21.59", "$ 44.37"
        if AMOUNT.match(t) and any(ch.isdigit() for ch in t):
            try:
                out.append((i, parse_amount(t)))
            except ValueError:
                continue
    return out


def _fx_facts(pages: list[PageInfo]) -> list[Fact]:
    """Exchange rates printed on the document ("FX rate USD/CHF ...: 0.8000"): the only rates the
    engine uses to convert, so every converted amount traces back to a rate on a page."""
    facts: list[Fact] = []
    for page in pages:
        for ln in page.lines:
            m = FX_RATE.search(ln.text)
            if not m:
                continue
            base, quote = m.group(1).upper(), m.group(2).upper()
            try:
                rate = parse_amount(m.group(3).rstrip(".,"))
            except ValueError:
                continue
            facts.append(
                Fact(
                    key=f"fx:{base}{quote}",
                    kind="meta",
                    field="fx_rate",
                    label=f"{base}/{quote}",
                    value=str(rate),
                    extra={"base": base, "quote": quote},
                    evidence=_ev(ln, page),
                )
            )
    return facts


def _isin_at(line: Line) -> tuple[int, str, str] | None:
    """(cell index, ISIN, text before the ISIN in that cell). The ISIN may share a cell with the
    name when the columns sit close together."""
    for i, c in enumerate(line.cells):
        for m in ISIN_RE.finditer(c.text.upper()):
            if is_valid_isin(m.group(0)):
                return i, m.group(0), c.text[: m.start()].strip()
    return None


def _cell_currency(ln: Line, i: int) -> str | None:
    """The currency printed with the amount in cell ``i``: "EUR 500", or "EUR | 500" in two cells."""
    for t in (ln.cells[i].text, ln.cells[i - 1].text if i else ""):
        if m := re.search(rf"\b({'|'.join(CURRENCIES)})\b|([€£$])", t):
            return m.group(1) or _SYMBOL_CCY[m.group(2)]
    return None


def _fee_fact(
    label: str, value: Decimal, ln: Line, page: PageInfo, prof: DocumentProfile, cell: int
) -> Fact | None:
    code = map_fee_label(label)
    if not code:
        return None
    return Fact(
        key=f"fee:{code}",
        kind="fee_observed",
        field="annual_amount",
        label=label,
        value=str(value),
        currency=_cell_currency(ln, cell) or prof.currency or "CHF",
        fee_code=code,
        measurement="observed",
        extra={"period_start": prof.period_start, "period_end": prof.period_end},
        evidence=_ev(ln, page),
    )


# ---------------------------------------------------------------- classification
_FACTSHEET = re.compile(
    r"\bfact ?sheet\b|\bmonthly report\b|\bscheda prodotto\b|\bfonds-?portrait\b|\breporting mensuel\b"
)
_COST_TITLE = re.compile(r"\bcost\b", re.I)
_GAIN_TITLE = re.compile(r"\bgain\b|\bunreali[sz]ed\b", re.I)
_YEARLY_REPORT = re.compile(
    r"\b(?:(?:halb)?jahresbericht|(?:semi[- ]?)?annual report|half[- ]yearly report|"
    r"rapport (?:annuel|semestriel)|relazione (?:di gestione|annuale|semestrale)|"
    r"rendiconto (?:annuale|di gestione))\b",
    re.I,
)
# What a fund's own accounts print and a client's yearly report does not
_FUND_ACCOUNTS = re.compile(
    r"fondsvermögen|sondervermögen|fondsleitung|teilvermögen|umbrella-fonds|kapitalverwaltungsgesellschaft|verwahrstelle|ausgabepreis|"
    r"commissaire aux comptes|\bopcvm\b|\bfcp\b|actif net|valeur liquidative|société de gestion|"
    r"società di gestione|valore della quota|depositario|nota integrativa|"
    r"unitholder|net asset value|management company|statement of net assets|independent auditor",
    re.I,
)


def _prints_what_was_paid(pages: list[PageInfo]) -> bool:
    """Columns for the cost and the gain of each holding: a report for the owner, not for buyers of a fund."""
    return any(
        {"quantity", "value"} <= {holdings._role(t) for t in titles}
        and any(_COST_TITLE.search(t) for t in titles)
        and any(_GAIN_TITLE.search(t) for t in titles)
        for p in pages
        for ln in p.lines
        if len(titles := [c.text for c in ln.cells]) > 3
    )


def _fund_document(pages: list[PageInfo]) -> str | None:
    """ "factsheet" or "report" when the document is about one fund: it lists what the fund holds, never what
    the client holds. A report is named in a title on its first pages (a KID only mentions one in a
    sentence) and prints two or more terms of fund accounts."""
    text = [" ".join(ln.text for ln in p.lines).replace("’", "'") for p in pages]
    if text and _FACTSHEET.search(text[0].lower()) and not _prints_what_was_paid(pages):
        return "factsheet"
    titles = [c.text for p in pages[:3] for ln in p.lines for c in ln.cells if len(c.text.split()) <= 8]
    named = any(_YEARLY_REPORT.search(t) for t in titles)
    terms = {t.lower() for t in _FUND_ACCOUNTS.findall(" ".join(text))} if named else set()
    return "report" if len(terms) >= 2 else None


_AS_OF = re.compile(
    r"valuation|valuta|bewertung|évaluation|as of|stichtag|valid from|production|gültig ab|"
    r"valido dal|erstellt|realizzazione",
    re.I,
)
_STATEMENTS = (DocType.PORTFOLIO_STATEMENT, DocType.CASH_STATEMENT, DocType.UNKNOWN)
_STATEMENT_WORD = re.compile(
    r"statement|positions?|holdings|portfolio|relevé|estratto|auszug|rendiconto|vermögensausweis", re.I
)


# "As at 30 June 2023", "Vermögensaufstellung zum 31.12.2025", "actifs au 31.12.25"
_DATED_AT = re.compile(
    r"\b(?:as (?:at|of)|at|zum|per|stand:?|au|en date du|clos le ?:?|al)\s+"
    r"(\d{1,2}[./-]\d{1,2}[./-]\d{2}(?:\d\d)?\b|(?:\d{1,2}\.? )?[^\W\d_]{3,9}\.?(?: \d{1,2},?)? \d{4})",
    re.I,
)


def _dated_at(text: str) -> str | None:
    if not (m := _DATED_AT.search(text)):
        return None
    day = re.sub(r"^(\d+)[-./](\d+)[-./](\d\d)$", r"\1/\2/20\3", m.group(1))
    found = printed_dates(day.replace("-", "/"))
    return found[0] if len(found) == 1 and found[0] <= datetime.now(UTC).date().isoformat() else None


def _short_cells(pages: list[PageInfo]) -> list[str]:
    return [c.text.strip() for p in pages for ln in p.lines for c in ln.cells if len(c.text.split()) <= 12]


def _stated_at(pages: list[PageInfo], times: int = 1) -> str | None:
    """The date most titles are stated at ("zum 31.12.2025"), the later one of two, if printed ``times``."""
    at = Counter(d for t in _short_cells(pages) if (d := _dated_at(t)))
    day = max(at, key=lambda d: (at[d], d), default=None)
    return day if day and at[day] >= times else None


def _statement_date(pages: list[PageInfo]) -> str | None:
    """The date of a statement that names none with "as of": the end of the period in its title ("July 01,
    2016 to September 30, 2016"), the date most titles are stated at, or the one date beside its title
    ("Open Positions (October 27, 2010)")."""
    cells = _short_cells(pages)
    for text in cells:
        stated = DATE_RANGE.search(text)
        if (
            stated
            and (len(text) - len(stated.group(0)) <= 8 or _STATEMENT_WORD.search(text))
            and len(ends := printed_dates(stated.group(0))) == 2
        ):
            return max(ends)
    if day := _stated_at(pages):
        return day
    titled = (d for t in cells if _STATEMENT_WORD.search(t) and len(d := printed_dates(t)) == 1)
    return next((d[0] for d in titled), None)


_LEGAL_ENTITY = re.compile(
    r"\b[A-Z][\w&.\-]*(?: [A-Z(][\w&.()\-]*){0,6} "
    r"(?:Limited|Ltd\.?|S\.A\.|SA|AG|GmbH|plc|S\.p\.A\.|SGR S\.p\.A\.|LLC)(?!\w)"
)


# A price list is mostly rows that name a bank service fee and print its price (custody, brokerage, account,
# FX): counted, they recognise price lists whose title the keywords miss (SC-17.11).
_TARIFF_ROW_CODES = frozenset(
    {
        "CUSTODY_FEE",
        "BROKERAGE",
        "ACCOUNT_FEE",
        "ALL_IN_FEE",
        "THIRD_PARTY_TRADING",
        "FX_COMMISSION",
        "STAMP_DUTY_CH",
    }
)
TARIFF_ROW_WEIGHT = 0.25
TARIFF_ROW_CAP = 12


# The row shapes of a price list, whatever the service is called: a price band with its price
# ("bis CHF 50 000 1.50 %", "over 1m 0.40%"), and a price with the unit it is charged per or its floor
# ("CHF 100 pro Titel", "0.35% p.a.", "min. CHF 80", "EUR 25 per order").
_TIER_ROW = re.compile(
    r"^(?:up to|bis|ab|von|fino a|da|oltre|jusqu'à|de|dès|au-delà|over|above|from|über|first)\b"
    r"[^%]{0,60}\d[^%]{0,40}\d[.,]?\d*\s?%",
    re.I,
)
_PRICED = re.compile(
    r"\d\s?%|(?:CHF|EUR|USD|GBP|Fr\.|[€£$])\s?\d|\d[\d'’.,]*(?:\.–|\.-)?\s?(?:CHF|EUR|USD|GBP|€|Euro)\b"
)
_PRICE_UNIT = re.compile(
    r"\bp\.\s?a\.|\bpro (?:jahr|titel|position|posten|auftrag|transaktion|stück|depot|quartal|monat|valor)|"
    r"\bper (?:annum|year|trade|transaction|position|order|item|quarter|month|ordine|operazione|titolo|anno)|"
    r"\bpar (?:an|ordre|transaction|ligne|position|titre|opération|trimestre|mois)\b|\ball'anno|\bannuo\b|"
    r"\bmin\.|\bmax\.|\bminimum\b|\bmindestens\b|\bminimo\b|\bmassimo\b|\bmaximum\b|\bmind\.",
    re.I,
)
# Life-insurance vocabulary (de/it/fr/en), one stem per term so a word and its plural count once.
_INSURANCE_TERMS = re.compile(
    r"versicherungsnehmer|versicherungsprämie|lebensversicherung|fondsgebunden|rückkaufswert|todesfall|"
    r"deckungsstock|contraente|assicurat[oi]|premio assicurativo|premio unico|polizza|valore di riscatto|"
    r"caso di decesso|gestione separata|fond[oi] intern[oi]|preneur d'assurance|assurance[- ]vie|"
    r"valeur de rachat|prime d'assurance|policyholder|life insurance|surrender value|insurance premium|"
    r"unit[- ]linked"
)
INSURANCE_TERM_WEIGHT = 0.75
INSURANCE_TERM_CAP = 4
GLUED_MIN = 10  # shorter phrases glue into ordinary words


def _tariff_rows(pages: list[PageInfo]) -> int:
    return sum(
        1
        for p in pages
        for ln in p.lines
        if any(ch.isdigit() for ch in ln.text)
        and (
            map_fee_label(ln.text) in _TARIFF_ROW_CODES
            or _TIER_ROW.match(ln.text)
            or (_PRICED.search(ln.text) and _PRICE_UNIT.search(ln.text))
        )
    )


def classify(pages: list[PageInfo]) -> DocumentProfile:
    first = " ".join(ln.text for ln in pages[0].lines).replace("’", "'") if pages else ""
    alltext = " ".join(ln.text for p in pages for ln in p.lines).replace("’", "'")
    low_first, low_all = first.lower(), alltext.lower()
    scores: dict[str, float] = {}
    # OCR often glues the words of a title ("Estrattoconto"): a phrase also counts with its spaces gone
    glued_first, glued_all = low_first.replace(" ", ""), low_all.replace(" ", "")

    def seen(k: str, text: str, glued: str) -> bool:
        return k in text or (" " in k and len(k) >= GLUED_MIN and k.replace(" ", "") in glued)

    for dt, kws in DOC_TYPE_KEYWORDS.items():
        scores[dt] = sum(
            (2.0 if seen(k, low_first, glued_first) else (0.5 if seen(k, low_all, glued_all) else 0.0))
            * (0.5 if k in WEAK_TYPE_KEYWORDS else 1)
            for k in kws
        )
    # a life-insurance product sheet names its own terms on every page, whatever its title is
    scores["kid"] += INSURANCE_TERM_WEIGHT * min(
        len(set(_INSURANCE_TERMS.findall(low_all))), INSURANCE_TERM_CAP
    )
    if ISIN_RE.search(alltext) and "market value" in low_all:
        scores["portfolio_statement"] += 1.0
    scores["tariff"] += TARIFF_ROW_WEIGHT * min(_tariff_rows(pages), TARIFF_ROW_CAP)
    if any(
        re.search(r"(?:quantity|units)\W+price\W+(?:\(\W\)\s*)?(?:market )?value", ln.text.lower())
        for p in pages
        for ln in p.lines
    ):
        scores["portfolio_statement"] += 1.0  # a holdings table header, as UK/US statements print it
    best = max(scores, key=lambda k: scores[k]) if scores else "unknown"
    score = scores.get(best, 0.0)
    doc_type = DocType(best) if score >= 2.0 else DocType.UNKNOWN
    warnings = []
    fund = _fund_document(pages)
    if (fund == "report" and doc_type != DocType.KID) or (
        fund == "factsheet" and doc_type in (DocType.PORTFOLIO_STATEMENT, DocType.KID)
    ):
        # It lists a fund's holdings and costs, not the client's: never a statement, a KID or a price list.
        doc_type = DocType.UNKNOWN
        warnings.append(
            f"Looks like a fund {fund}: use the KID for costs and the bank's "
            "statement of assets for holdings."
        )
    ranked = sorted(scores.values(), reverse=True)
    if doc_type != DocType.UNKNOWN and len(ranked) > 1 and ranked[1] >= score - 0.5 and ranked[1] > 0:
        warnings.append("Document type is close between two candidates; please confirm.")
    institution = None
    for ln in pages[0].lines if pages else []:
        t = ln.cells[0].text
        letters = sum(ch.isalpha() for ch in t)
        if ln.confidence >= 0.6 and letters >= 0.6 * len(t.replace(" ", "")) and len(t) > 3:
            institution = t
            break
    if pages and not (institution and _LEGAL_ENTITY.search(institution)):
        # A KID or price list often opens with its title; the legal entity is named in the text.
        m = _LEGAL_ENTITY.search(first)
        institution = m.group(0) if m else institution
    header = " ".join(ln.text for ln in pages[0].lines[:12]) if pages else ""
    jurisdiction = None
    for code, pat in JURISDICTION_HINTS:
        if pat.search(header):
            jurisdiction = code
            break
    lang = max(LANG_HINTS, key=lambda k: len(LANG_HINTS[k].findall(alltext)))
    if not LANG_HINTS[lang].search(alltext):
        lang = "en"
    as_of = period_start = period_end = None
    seq = [ln.text for p in pages for ln in p.lines]
    for i, t in enumerate(seq):
        ds = printed_dates(t)
        if not ds and _AS_OF.search(t) and i + 1 < len(seq):
            ds = printed_dates(seq[i + 1])  # "Dieses Dokument wurde erstellt / am 03 September 2026."
        if not ds:
            continue
        # "Fees and commissions charged 01.01.2026 - 30.09.2026"
        fee_heading = FEE_SECTION.search(ocr_clean(t))
        if (fee_heading or re.search(r"period|periodo|zeitraum|période", t, re.I)) and len(ds) >= 2:
            if not period_start:
                stated = DATE_RANGE.search(t)  # "Prepared on 02/06/2018 for period: 10/01/2017 - 12/31/2017"
                ends = ds[-2:] if stated and t.endswith(stated.group(0)) else ds
                period_start, period_end = ends[0], ends[1]
        elif _AS_OF.search(t) and not as_of:
            as_of = max(ds) if doc_type in _STATEMENTS else ds[0]
    currency = None
    m = re.search(
        r"(?:reference currency|currency|values in|valori in|währung|monnaie de référence|"
        r"valuta di riferimento)\s*:?\s*(CHF|EUR|USD|GBP)",
        alltext,
        re.I,
    )
    if m:
        currency = m.group(1).upper()
    # a long report also dates a risk profile or a sale: the date its titles repeat is the statement's
    if doc_type in _STATEMENTS:
        as_of = _stated_at(pages, times=2) or as_of or period_end or _statement_date(pages)
    else:
        as_of = as_of or period_end
    return DocumentProfile(
        doc_type=doc_type,
        type_score=score,
        institution=institution,
        jurisdiction=jurisdiction,
        language=lang,
        as_of=as_of,
        period_start=period_start,
        period_end=period_end,
        currency=currency,
        page_count=len(pages),
        engines=sorted({p.engine for p in pages}),
        warnings=warnings,
    )


# ---------------------------------------------------------------- PDF parsers
def _no_isin_position(ln: Line, name: str | None = None) -> tuple[str, Decimal, Decimal, Decimal] | None:
    """Name | quantity | price | value (more columns, such as cost and change, may follow), accepted
    only when quantity x price matches the value (±1%), so a row of unrelated numbers is never
    mistaken for a holding. UK and US statements often print no ISIN; the holding is kept and its
    product costs stay unknown until it is identified."""
    first = 0 if name else 1
    name = (name or ln.cells[0].text).strip()
    if not re.search(r"[A-Za-z]{3}", name) or re.search(r"^total|^cash|^money held", name, re.I):
        return None
    texts = [c.text.strip() for c in ln.cells]
    for j in range(first, len(texts) - 2):
        try:
            mv = parse_amount(_CCY_SYMBOL.sub(r"\1", texts[j + 2]))
        except (ValueError, ArithmeticError):
            continue
        pm = _PRICE_4DP.match(_FOOTNOTE.sub("", texts[j + 1]))  # "203.15A": A is a footnote marker
        price = Decimal(pm.group(1).replace(",", "")) if pm else None
        if price is None or mv == 0:
            continue
        for qty in _quantity_readings(texts[j]):
            # Bonds are priced per 100 of face value. A short position has a negative value.
            for gross in (qty * price, qty * price / 100):
                if abs(gross - mv) <= abs(mv) * Decimal("0.01"):
                    return name, qty, price, mv
    return None


_FOOTNOTE = re.compile(r"(?<=\d)[A-Za-z]$")


def _quantity_readings(text: str) -> list[Decimal]:
    """A quantity such as "500.000" is ambiguous on its own (500 or 500,000), so parse_amount refuses it.
    Here both readings are offered and the caller keeps the one for which quantity x price = value."""
    t = _CCY_SYMBOL.sub(r"\1", text.strip())
    try:
        return [parse_amount(t)]
    except (ValueError, ArithmeticError):
        pass
    m = re.fullmatch(r"(-?)(\d{1,3})([.,])(\d{3})", t)
    if not m:
        return []
    sign = -1 if m.group(1) else 1
    return [sign * Decimal(f"{m.group(2)}.{m.group(4)}"), sign * Decimal(m.group(2) + m.group(4))]


def parse_positions_pdf(
    pages: list[PageInfo], prof: DocumentProfile, layouts: Sequence[columns.Layout] = ()
) -> list[Fact]:
    facts: list[Fact] = _fx_facts(pages)
    ccy = prof.currency  # a holding whose currency nobody prints stays without one
    in_table = in_fees = no_isin_table = False
    in_weights: int | None = None
    table_start = 0
    for page in pages:
        for li, ln in enumerate(page.lines):
            low = ln.text.lower()
            if FEE_SECTION.search(ocr_clean(ln.text)) and len(ln.cells) == 1:
                in_fees, in_table = True, False  # activity statements also list the fees charged
                continue
            if in_fees:
                amounts = _amount_cells(ln)
                if amounts and len(ln.cells) >= 2 and not re.search(r"^total", ln.cells[0].text, re.I):
                    ff = _fee_fact(ln.cells[0].text, amounts[-1][1], ln, page, prof, amounts[-1][0])
                    if ff:
                        facts.append(ff)
                continue
            if "isin" in low and re.search(
                r"weight|gewicht|peso|poids|proceeds|profit/loss|realised|data operazione", low
            ):
                # X-ray weights, disposals (capital gains) and lists of trades are not holdings
                in_weights = page.number
                continue
            if in_weights == page.number and _isin_at(ln) is not None:
                continue
            if no_isin_table and re.search(r"\bweight\b|\(%\)", low) and not _QTY_PRICE_VALUE.search(low):
                in_table = no_isin_table = False  # an allocation table follows: its numbers are not holdings
                continue
            if "isin" in low and re.search(r"value|valore|wert|valeur", low):
                in_table = True
                m = re.search(r"(?:value|valore|wert|valeur)\s+(CHF|EUR|USD)", ln.text, re.I)
                if m:
                    ccy = m.group(1).upper()
                continue
            if _QTY_PRICE_VALUE.search(low) and re.search(r"price|prezzo|kurs|cours", low) and not in_fees:
                in_table, no_isin_table = True, True  # "Quantity | Price | Value" without an ISIN column
                table_start = len(facts)
                sym = next((k for k in _SYMBOL_CCY if k in ln.text), None)
                ccy = _SYMBOL_CCY[sym] if sym else ccy  # "Price (£) | Value (£)": the rows carry no symbol
                continue
            hit = _isin_at(ln)
            amounts = _amount_cells(ln)
            if hit is not None and not amounts and len(ln.cells) == 1 and li and in_table:
                # Broker layout: "Apple Inc | 120 | 228.50 | USD | 27,420.00" then "ISIN US0378331005" below.
                above = page.lines[li - 1]
                if _isin_at(above) is None and len(_amount_cells(above)) >= 2:  # "3,716" is ambiguous alone
                    ln, amounts = above, _amount_cells(above)
                    hit = (0, hit[1], above.cells[0].text)
                    # The row may already be a holding without an ISIN: it gets the ISIN, not a twin (SC-17.6)
                    ev = _ev(above, page)
                    twin = [f for f in facts if f.key.startswith("position:name:") and f.evidence == ev]
                    facts[:] = [f for f in facts if f not in twin]
            wrapped = (  # long names wrap: "MI Somerset … Accumulation" / "5,649.12 | £1.52 | £8,593.18"
                page.lines[li - 1].text
                if li and len(ln.cells) == 3 and len(page.lines[li - 1].cells) == 1
                else None
            )
            if (
                hit is None
                and no_isin_table
                and (len(ln.cells) >= 4 or wrapped)
                and (pos := _no_isin_position(ln, wrapped))
            ):
                name, qty, price, mv = pos
                sym = next((k for k in _SYMBOL_CCY if k in ln.text), None)
                if sym:  # US statements print "$" on a table's first row only: later rows inherit it
                    ccy = _SYMBOL_CCY[sym]
                facts.append(
                    Fact(
                        key=f"position:name:{name[:180]}",  # the column holds 200
                        kind="position",
                        field="market_value",
                        label=name,
                        value=str(mv),
                        currency=ccy,
                        isin=None,
                        extra={"quantity": str(qty), "price": str(price), "no_isin": True},
                        evidence=_ev(ln, page),
                    )
                )
                continue
            if hit is not None and amounts:
                isin_idx, isin, prefix = hit
                name = " ".join([*(c.text for c in ln.cells[:isin_idx]), prefix]).strip()
                nums = [a for a in amounts if a[0] > isin_idx]
                qty = nums[0][1] if len(nums) >= 3 else None
                price = nums[1][1] if len(nums) >= 3 else None
                _mv_idx, mv = nums[-1] if nums else amounts[-1]
                facts.append(
                    Fact(
                        key=f"position:{isin}",
                        kind="position",
                        field="market_value",
                        label=name,
                        value=str(mv),
                        currency=ccy,
                        isin=isin,
                        extra={
                            "quantity": str(qty) if qty is not None else None,
                            "price": str(price) if price is not None else None,
                        },
                        evidence=_ev(ln, page),
                    )
                )
                continue
            if no_isin_table and in_table and re.match(r"money held as cash|cash (?:balance|held)", low):
                # Cash rows wrap: "Money held as cash within your … (see" / "£24,409.75" on the next line.
                src = ln if amounts else (page.lines[li + 1] if li + 1 < len(page.lines) else ln)
                cash = amounts or _amount_cells(src)
                if cash:
                    sym = next((k for k in _SYMBOL_CCY if k in src.text), None)
                    facts.append(
                        Fact(
                            key=f"position:cash:{page.number}:{li}",
                            kind="position",
                            field="market_value",
                            label=ln.cells[0].text,
                            value=str(cash[-1][1]),
                            currency=_SYMBOL_CCY[sym] if sym else ccy,
                            extra={"asset_class": "CASH"},
                            evidence=_ev(src, page),
                        )
                    )
                continue
            if (
                no_isin_table
                and in_table
                and low.startswith("total")
                and not _ACCOUNT_TOTAL.match(re.sub(r"\s*\(.*?\)\s*", "", ln.cells[0].text).strip())
            ):
                # "Total Mutual Funds (12% of account holdings)" closes a section, not the account: more
                # holdings follow, and adding section subtotals mis-states the account total. A table that
                # read no holding ("Total Securities Bought") was a transaction list: it ends here.
                in_table = any(f.kind == "position" for f in facts[table_start:])
                continue
            # "Total | 388,714.25 | 374,716.14 | 3.74": value, then cost and change columns
            wide_total = no_isin_table and len(ln.cells) > 3 and low.startswith("total")
            if in_table and amounts and (len(ln.cells) <= 3 or wide_total):
                label = ln.cells[0].text
                sym = next((k for k in _SYMBOL_CCY if k in ln.text), None)
                if re.search(r"^total", label, re.I):
                    prev = next((f for f in facts if f.key == "total:assets"), None)
                    value = amounts[0 if wide_total else -1][1] + (
                        Decimal(prev.value) if prev and no_isin_table else 0
                    )
                    if prev and no_isin_table:  # one statement, several accounts: their totals add up
                        facts.remove(prev)
                    facts.append(
                        Fact(
                            key="total:assets",
                            kind="doc_total",
                            field="total_assets",
                            label=label,
                            value=str(value),
                            currency=_SYMBOL_CCY[sym] if sym else ccy,
                            extra={"sum_of_account_totals": True} if prev and no_isin_table else {},
                            evidence=_ev(ln, page),
                        )
                    )
                    in_table = False
                elif re.search(r"account|cash|liquid|conto|konto|compte", label, re.I):
                    facts.append(
                        Fact(
                            key=f"position:cash:{label}",
                            kind="position",
                            field="market_value",
                            label=label,
                            value=str(amounts[-1][1]),
                            currency=ccy,
                            extra={"asset_class": "CASH"},
                            evidence=_ev(ln, page),
                        )
                    )
    titled = _add_titled_holdings(pages, prof, facts, layouts)
    facts = _account_breakdown(pages, titled if _may_replace(titled, facts) else facts)
    facts.extend(_larger_printed_total(pages, facts))
    facts.extend(_second_person(pages))
    return facts


def _full_of_holdings(pages: list[PageInfo], facts: list[Fact]) -> set[int]:
    """The pages where at least half of the table's rows were read as holdings."""
    held = Counter(f.evidence.page for f in facts if f.kind == "position")
    return {
        p.number
        for p in lots.whole(pages)
        if held[p.number] >= max(columns.TABLE_ROWS, columns.row_count(p) / 2)
    }


def _may_replace(titled: list[Fact], ordered: list[Fact]) -> bool:
    """Whether the holdings read by title may replace those read by column order: not when only the latter
    add up to the statement's printed total, which proves them as a set (SC-5.83)."""
    total = next((Decimal(f.value) for f in ordered if f.key == "total:assets"), None)
    by_title, by_order = (
        sum((Decimal(f.value or 0) for f in facts if f.kind == "position"), Decimal(0))
        for facts in (titled, ordered)
    )
    return not total or by_order != total or by_title == total


def _printed_currency(pages: list[PageInfo], held: dict[str, str] | None = None) -> str | None:
    """The currency of these pages, when they print only one: a statement often prints it once, above the
    table. Two currencies prove neither. ``held``: text of a holding's line -> its name; "USD" in the name
    of a bond is not the currency of the table."""
    signs: set[str] = set()
    for ln in (ln for p in pages for ln in p.lines):
        signs |= {_SYMBOL_CCY[s] for s in re.findall("[£$€]", ln.text)}
        name = (held or {}).get(ln.text, "")
        signs |= {m.group() for m in holdings.CURRENCY.finditer(ln.text) if m.group() not in name}
        if re.search(r"\beuro\b", ln.text, re.I):
            signs.add("EUR")
    return signs.pop() if len(signs) == 1 else None


_TARIFF_WARNINGS = (
    "Issuing legal entity not found: the price list's jurisdiction must be confirmed manually.",
    "Several price columns or packages: confirm which one applies to this client.",
)


def _shared(rows: list[holdings.Holding]) -> bool:
    """Whether one line prints two of the products: two lists beside each other."""
    return len({r.line for r in rows}) < len(rows)


def _position(h: holdings.Holding, seen: Evidence, ccy: str | None, dollar: str | None) -> Fact:
    """One holding as a fact. ``ccy``: the currency of the table; ``dollar``: what a bare "$" means here."""
    unclear = bool(h.beside) and not h.symbol and h.beside != {ccy}
    bare = ccy == "USD" and not h.currency and not unclear
    extra = {"quantity": h.quantity, "price": h.price, "code": h.code}
    extra = {k: str(v) for k, v in extra.items() if v is not None}
    if h.proof == "cash":
        extra["asset_class"] = "CASH"
    elif not h.isin:
        extra["no_isin"] = True
    key = f"cash:{seen.page}:{h.line}" if h.proof == "cash" else h.isin or f"name:{h.name[:180]}"
    fact = Fact(
        key=f"position:{key}",
        kind="position",
        field="market_value",
        label=h.name,
        value=str(h.value),
        currency=h.currency or (None if unclear else dollar if bare else ccy),
        isin=h.isin,
        extra=extra,
        evidence=seen,
    )
    reasons = [
        *(["currency_unclear"] if unclear else []),
        *(["dollar_unclear"] if bare and not dollar else []),
        *(["columns_confirmed"] if h.proof == "confirmed" else []),
        *([proposals.REASON] if h.proof == proposals.PROOF else []),
    ]
    if reasons:
        fact.review = Review(status="needs_review", reasons=reasons)
        fact.extra["review"] = fact.review.model_dump()
    return fact


def _add_titled_holdings(
    pages: list[PageInfo],
    prof: DocumentProfile,
    facts: list[Fact],
    layouts: Sequence[columns.Layout] = (),
) -> list[Fact]:
    """``facts`` with the holdings read by their column titles (holdings.py). On a page where that reader
    proves holdings, they replace the ones read there by the order of the columns; a row already read with
    its ISIN stays. A holding listed again on a later page with the same figures counts once. ``layouts``: the
    columns people confirmed; a row only they explain goes to review."""
    listed: set[tuple] = set()
    dollar = _dollar_currency(pages)
    mark = holdings.decimal_mark(pages)
    pairs = [blocks.joined(replace(page, mark=mark)) for page in pages]
    whole = lots.whole([one for one, _ in pairs])  # read by product, with the evidence as printed
    long_lists = columns.listed(whole)
    accounts = ledger.read([replace(page, mark=mark) for page in pages])
    if accounts.proven:
        long_lists = accounts.rows
    rates = holdings.printed_rates(pages)
    opened: set[tuple] = set()  # what was read before the long list that goes on here
    before: list[columns.Column] = []  # the columns of a list with security numbers, which may go on
    for i, (_, page) in enumerate(pairs):
        rows = columns.add_confirmed(whole[i], holdings.read_page(whole[i], whole[:i], rates), layouts)
        if any(r.isin for r in rows):
            before = columns.guess_columns(whole[i])
        elif before:
            if columns.goes_on(whole[i], whole[i - 1]):
                rows = columns.joined(rows, columns.coded_rows(whole[i], before))
            before = []
        if summed := long_lists.get(i):
            # a printed total proves more than a sum of two rows that read another column
            added = {r.line for r in summed}
            rows = [r for r in rows if r.proof != "confirmed" and not (r.proof == "list" and r.line in added)]
            # two lists on the same lines: a row read before may mix them
            rows = columns.joined(summed, rows) if _shared(summed) else columns.joined(rows, summed)
        moved = -1 if i and columns.moves_go_on(page, pairs[i - 1][1]) else columns.moves_from(page)
        rows = [r for r in rows if r.line <= moved and not columns.NOT_A_HOLDING.match(r.name)]
        if i in accounts.rows:  # its purchases and sales are no holdings, and no reason to skip the page
            rows = accounts.rows[i] if accounts.proven else []
        if not rows:
            continue
        here = [f for f in facts if f.kind == "position" and f.evidence.page == page.number]
        proven = {h.isin: h.value for h in rows if h.isin}
        with_isin = [f for f in here if f.isin and proven.get(f.isin, Decimal(f.value)) == Decimal(f.value)]
        lines = {tuple(_ev(page.lines[h.line], page).bbox) for h in rows}
        dropped = [
            f
            for f in here
            if f not in with_isin
            and (f.isin or f.key.startswith("position:name:") or tuple(f.evidence.bbox) in lines)
        ]
        facts = [f for f in facts if not any(f is d for d in dropped)]
        taken = set() if _shared(rows) else {tuple(f.evidence.bbox) for f in with_isin}
        # "£" often stands on the first row only, or in a title: a row without a sign takes the last one
        ccy = next((_SYMBOL_CCY[h.symbol] for h in rows if h.symbol), None)
        held = {page.lines[h.line].text: h.name for h in rows}
        ccy = ccy or prof.currency or _printed_currency([page], held) or _printed_currency(pages, held)
        seen = set(listed)
        if i not in long_lists or i - 1 not in long_lists:
            opened = seen
        members = {r.line for r in long_lists.get(i, [])}
        for h in rows:
            ln = page.lines[h.line]
            figures = (h.name.casefold(), h.quantity, h.price, h.value)
            # a second list may cut the name and leave out the price
            coded = (h.isin or h.code, h.quantity, h.value) if (h.isin or h.code) and h.quantity else figures
            if (
                h.isin in {f.isin for f in with_isin if f.isin}
                or tuple(_ev(ln, page).bbox) in taken
                # two equal lots of a list that goes on from the page before are both part of its total
                or not (opened if h.line in members else seen).isdisjoint({figures, coded})
            ):
                continue
            listed |= {figures, coded}
            ccy = _SYMBOL_CCY[h.symbol] if h.symbol else ccy
            fact = _position(h, _ev(ln, page), ccy, dollar)
            facts.append(fact)
    return facts


def _wait(fact: Fact) -> None:
    """A holding in no total until a person accepts it."""
    fact.review = Review(status="needs_review", reasons=[proposals.REASON])
    fact.extra["review"] = fact.review.model_dump()


def _proposed_holdings(
    pages: list[PageInfo],
    prof: DocumentProfile,
    facts: list[Fact],
    layouts: Sequence[columns.Layout],
    left_out: list[Fact],
) -> list[Fact]:
    """Rows that are probably holdings though nothing on the page proves them (SC-5.98), for a person to
    check. A row read as a holding that is almost surely none waits for the same check (SC-5.99), and so do
    the rows of a page that hardly prints a client's list (SC-5.101). None are
    proposed when the holdings read add up to the printed total: nothing is missing. A table whose columns a
    person named needs no guess, and a line read before stays as it is, also one ``left_out`` of an earlier
    list."""
    held = [f for f in facts if f.kind == "position" and f.value]
    mark = holdings.decimal_mark(pages)
    accounts = ledger.read([replace(page, mark=mark) for page in pages])
    for i, page in enumerate(pages):
        if accounts.proven and i in accounts.rows:
            continue
        # balances by fund add up to their total too
        mine = [f for f in held if f.evidence.page == page.number]
        # security numbers, or quantities and prices, leave no such doubt
        plain = [f for f in mine if not f.isin and not (f.extra.get("quantity") and f.extra.get("price"))]
        if 2 * len(plain) <= len(mine) or columns.confirmed(page, layouts) or proposals.holds_list(page):
            continue
        for f in plain:
            if not f.review:
                _wait(f)
    if (
        len(held) > 1
        and (total := totals.find(pages, [Decimal(f.value or 0) for f in held]))
        and total.agrees
    ):
        return []
    pairs = [blocks.joined(replace(page, mark=mark)) for page in pages]
    whole = lots.whole([one for one, _ in pairs])
    dollar = _dollar_currency(pages)
    listed: set[tuple] = set()
    out: list[Fact] = []
    for i, ((_, page), table) in enumerate(zip(pairs, whole, strict=True)):
        if columns.confirmed(page, layouts):
            continue
        mine = [f for f in held if f.evidence.page == page.number]
        doubts = proposals.doubtful(table) if mine else {}
        doubted = {tuple(_ev(page.lines[line], page).bbox) for line in doubts}
        for f in mine:
            if tuple(f.evidence.bbox) in doubted and not f.review:
                _wait(f)
        rows = proposals.likely(table, [f.label for f in held if f.evidence.page != page.number])
        here = [f.evidence.bbox for f in [*held, *left_out] if f.evidence.page == page.number]
        ccy = next((_SYMBOL_CCY[h.symbol] for h in rows if h.symbol), None) or prof.currency
        ccy = ccy or _printed_currency([page], {page.lines[h.line].text: h.name for h in rows})
        moved = -1 if i and columns.moves_go_on(page, pairs[i - 1][1]) else columns.moves_from(page)
        if i in accounts.rows:
            rows, moved = [replace(r, proof=proposals.PROOF) for r in accounts.rows[i]], len(page.lines)
        for h in (r for r in rows if r.line <= moved):
            seen, figures = _ev(page.lines[h.line], page), (h.name.casefold(), h.value)
            middle = (seen.bbox[1] + seen.bbox[3]) / 2
            if figures not in listed and not any(b[1] <= middle <= b[3] for b in here):
                listed.add(figures)
                out.append(_position(h, seen, ccy, dollar))
    return out


# the sentence or title above a list, "Alla data del 1° gennaio 2025, il portafoglio titoli ...", or its date
# alone on a line, "September 30, 2022"
_LISTED_AT = re.compile(
    r"\b(?:as (?:at|of)|held at|alla data del|al|zum|per|au)\s+"
    r"(\d{1,2}(?:[./-]\d{1,2}[./-]|(?:\.|°|st|nd|rd|th)? [^\W\d_]{3,9}\.? )\d{4})|"
    r"^((?:[^\W\d_]{3,9} \d{1,2},|\d{1,2}\.? [^\W\d_]{3,9}) \d{4})$",
    re.I,
)


def _listed_at(text: str) -> set[str]:
    days = (a or b for a, b in _LISTED_AT.findall(text))
    return {d for day in days for d in printed_dates(re.sub(r"(?<=\d)(?:°|st|nd|rd|th)\b", "", day))}


_EARLIER_LIST = "The same list of holdings is printed at two dates: only the later one is counted."


def _without_earlier_lists(pages: list[PageInfo], facts: list[Fact]) -> list[Fact]:
    """``facts`` without the holdings of an earlier day, when the same list follows at a later one (SC-5.99):
    a yearly report prints the portfolio of 1 January and then the one of 31 December. A list takes the one
    date of the last sentence or title above it, and lists of one day are one; it is the same list when a
    third of its products come back in a later one at least half as long."""
    dated: list[tuple[int, float, str]] = []
    for page in pages:
        for ln in page.lines:
            found = _listed_at(ln.text.strip())
            if len(ln.cells) == 1 and len(found) == 1:
                dated.append((page.number, ln.bbox[1], found.pop()))
    if len({day for *_, day in dated}) < 2:
        return facts
    lists: dict[str, list[Fact]] = {}
    for f in facts:
        if f.kind == "position" and f.evidence and f.evidence.bbox:
            at = (f.evidence.page, f.evidence.bbox[1])
            if above := max((d for d in dated if d[:2] < at), default=None):
                lists.setdefault(above[2], []).append(f)

    def products(held: list[Fact]) -> set[str]:
        return {f.isin or f.label.casefold() for f in held if f.extra.get("asset_class") != "CASH"}

    earlier: set[int] = set()
    for at, held in lists.items():
        mine = products(held)
        for later, other in lists.items():
            shared = mine & products(other)
            if later > at and shared and len(shared) * 3 >= len(mine) and len(other) * 2 >= len(held):
                earlier |= {id(f) for f in held}
    return [f for f in facts if id(f) not in earlier]


def _without_repeats(facts: list[Fact]) -> list[Fact]:
    """``facts`` without the pages that only repeat holdings of other pages, such as the ten largest: at
    least five rows, most of them without a quantity and the value of a holding read with one (SC-5.100)."""
    held = [f for f in facts if f.kind == "position" and f.value]
    full = [f for f in held if f.extra.get("quantity")]
    repeated: set[int] = set()
    for page in {f.evidence.page for f in held}:
        here = [f for f in held if f.evidence.page == page and f.extra.get("asset_class") != "CASH"]
        values = {f.value for f in full if f.evidence.page != page}
        again = sum(f.value in values for f in here)
        bare = sum(not f.extra.get("quantity") for f in here)
        if len(here) >= 5 and min(again, bare) * 5 >= len(here) * 4:
            repeated |= {id(f) for f in here}
    return [f for f in facts if id(f) not in repeated]


_BREAKDOWN = re.compile(r"^cash \| assets \| total$", re.I)


def _account_breakdown(pages: list[PageInfo], facts: list[Fact]) -> list[Fact]:
    """An overview "<account> | Cash | Assets | Total" breakdown (corpus: AJ Bell demo report) holds the cash
    of every account and assets no holdings table lists, such as off-panel insurance policies. Each row's
    cash becomes a cash holding; its assets become a holding only when no holdings table already closes
    with that amount ("Total | 388,714.25"), so nothing is counted twice. The rows' totals then replace the
    sum of the holdings tables' totals as the statement total."""
    table_totals = {
        a
        for page in pages
        for ln in page.lines
        if re.match(r"total\b", ln.text, re.I)
        for _, a in _amount_cells(ln)[:1]
    }
    out: list[Fact] = []
    grand = Decimal(0)
    for page in pages:
        account: str | None = None
        for li, ln in enumerate(page.lines):
            texts = [c.text.strip() for c in ln.cells]
            if len(texts) == 4 and _BREAKDOWN.match(" | ".join(texts[1:])):
                account = texts[0]
                continue
            if account is None or len(texts) not in (3, 4) or texts[0].lower().startswith("total"):
                continue
            label = texts[0] if len(texts) == 4 else account
            try:
                cash, assets, total = (
                    None if t in ("-", "–") else parse_amount(_CCY_SYMBOL.sub(r"\1", t)) for t in texts[-3:]
                )
            except (ValueError, ArithmeticError):
                continue
            if total is None or (cash or 0) + (assets or 0) != total:
                continue
            sym = next((k for k in _SYMBOL_CCY if k in ln.text), None)
            grand += total
            for kind, value in (("cash", cash), ("other", assets)):
                if not value or (kind == "other" and value in table_totals):
                    continue
                out.append(
                    Fact(
                        key=f"position:{kind}:{page.number}:{li}",
                        kind="position",
                        field="market_value",
                        label=f"{label} cash" if kind == "cash" and "cash" not in label.lower() else label,
                        value=str(value),
                        currency=_SYMBOL_CCY[sym] if sym else None,
                        extra={"asset_class": "CASH"} if kind == "cash" else {},
                        evidence=_ev(ln, page),
                    )
                )
    if not out:
        return facts
    total_fact = next((f for f in facts if f.key == "total:assets"), None)
    if total_fact:
        facts = [f for f in facts if f is not total_fact]
        out.append(
            total_fact.model_copy(update={"value": str(grand), "label": "Sum of account breakdown totals"})
        )
    return facts + out


# A page header naming the client: "Mr M Thomas", "Sig.ra Bianchi", "Frau Müller", "Mme Dupont".
_PERSON = re.compile(r"^(?:mr|mrs|ms|miss|dr|sig\.?|sig\.ra|signora|herr|frau|mme|mlle)\.? [\w.' -]+$", re.I)


def _second_person(pages: list[PageInfo]) -> list[Fact]:
    """Advisers' demo packs and family files bundle several people's statements in one PDF (corpus: AJ Bell
    demo report, Mr M Thomas then Mr K Adams on p16). Their holdings must not be added into one prospect,
    so the first page header naming a different person is returned for the analysis to raise an alarm. The
    fact carries no name: the evidence points at the line."""
    first: str | None = None
    for page in pages:
        for ln in page.lines[:6]:  # the page header
            name = ln.text.strip()
            if len(ln.cells) != 1 or not _PERSON.match(name):
                continue
            if first is None:
                first = name.lower()
            elif name.lower() != first:
                return [
                    Fact(
                        key="meta:second_person",
                        kind="meta",
                        field="second_person",
                        label=f"A different client is named from page {page.number}",
                        evidence=_ev(ln, page),
                    )
                ]
    return []


_ACCOUNT_TOTAL = re.compile(
    r"^(?:grand )?total(?: holdings| value| account value| assets| portfolio| investments)?:?$"
    r"|^totale$|^gesamttotal$",
    re.I,
)


def _larger_printed_total(pages: list[PageInfo], facts: list[Fact]) -> list[Fact]:
    """A statement's overview often prints the account total including cash, policies held elsewhere or a
    second account, while each holdings table adds up to its own smaller total (corpus: AJ Bell demo
    report, SC-9.6). Returned only when the largest bare "Total" line exceeds the holdings read by more
    than 1%, so the analysis can raise an alarm instead of trusting a reconciliation that passed."""
    held = sum((Decimal(f.value) for f in facts if f.kind == "position" and f.value), Decimal(0))
    best: tuple[Decimal, Line, PageInfo] | None = None
    for page in pages:
        for ln in page.lines:
            amounts = _amount_cells(ln)
            if not amounts or not _ACCOUNT_TOTAL.match(ln.cells[0].text.strip().rstrip(":")):
                continue
            first = amounts[0][1]  # value column first; cost and change columns follow
            if best is None or first > best[0]:
                best = (first, ln, page)
    if best is None or best[0] <= held * Decimal("1.01"):
        return []
    value, ln, page = best
    sym = next((k for k in _SYMBOL_CCY if k in ln.text), None)
    return [
        Fact(
            key="total:largest_printed",
            kind="doc_total",
            field="printed_total",
            label=ln.text,
            value=str(value),
            currency=_SYMBOL_CCY[sym] if sym else None,
            evidence=_ev(ln, page),
        )
    ]


_EXAMPLE = re.compile(
    r"\b(?:examples?|beispiel\w*|esempi[oa]?|exemples?|illustrat\w*|hypothetical|ipotetic\w*)\b"
    r"|assumed investment|investimento ipotetico"
)


def parse_cost_report(pages: list[PageInfo], prof: DocumentProfile) -> list[Fact]:
    facts: list[Fact] = _fx_facts(pages)
    section = "service"
    for page in pages:
        example = False
        for ln in page.lines:
            low = ln.text.lower()
            # A worked example ("Custody Fee EUR 500" on an assumed EUR 100,000) is not the client's charge:
            # from its heading to the end of the page nothing is an observed fee. Headings only: "for
            # example" in a sentence of a real report must not hide the rows below it.
            example = example or (
                len(ln.cells) == 1 and len(low.split()) <= 12 and bool(_EXAMPLE.search(low))
            )
            if example:
                continue
            # Only a short heading-like line switches the section: prose above the table ("the product cost
            # includes ... a third party") used to turn the bank's service costs into product costs (SC-5.29).
            head = ln.cells[0].text if ln.cells else ""
            if len(head) > 60 or head[:1].islower():
                pass  # a sentence or its wrapped tail ("disclosed as 'Third party product payments'")
            elif re.search(r"inducement|incentiv|third[- ]party (?:product )?payments", head.lower()) or (
                "retrocession" in low and len(ln.cells) == 1
            ):
                section = "inducements"
            elif re.search(
                r"product costs?|instrument costs?|third[- ]party (?:product )?costs?|"
                r"costi (?:di |del )?prodott|produktkosten",
                head.lower(),
            ):
                section = "product"
            elif re.search(
                r"\bservices? costs?|ancillary services|costi (?:dei |di )?serviz|dienstleistungskosten|"
                r"co[uû]ts? des services|cumulative effect|effect of (?:the )?costs|impact of costs",
                head.lower(),
            ):
                section = "service"  # plain fee rows again: a return line is no product cost
            amounts = _amount_cells(ln)
            if _footer_or_invested_base(ln, amounts):
                continue  # a page number or the invested amount is not the cost
            if not amounts or len(ln.cells) < 2:
                if amounts and re.search(r"average assets|patrimonio medio|durchschnittliches", low):
                    pass
                else:
                    continue
            label = ln.cells[0].text
            value = amounts[-1][1]
            if re.search(r"average assets|patrimonio medio|durchschnittliches vermögen", label, re.I):
                facts.append(
                    Fact(
                        key="meta:average_assets",
                        kind="meta",
                        field="average_assets",
                        label=label,
                        value=str(value),
                        currency=prof.currency or "CHF",
                        evidence=_ev(ln, page),
                    )
                )
                continue
            if re.search(r"^total", label, re.I):
                facts.append(
                    Fact(
                        key=f"total:{section}",
                        kind="doc_total",
                        field=f"total_{section}",
                        label=label,
                        value=str(value),
                        currency=prof.currency or "CHF",
                        evidence=_ev(ln, page),
                    )
                )
                continue
            if (
                re.search(
                    r"retrocession|retrozession|rétrocession|retrocessioni|inducement|incentiv", label, re.I
                )
                or section == "inducements"
            ):
                facts.append(
                    Fact(
                        key="reported:retrocessions",
                        kind="reported",
                        field="retrocessions_received",
                        label=label,
                        value=str(value),
                        currency=prof.currency or "CHF",
                        fee_code="RETRO_RECEIVED",
                        measurement="observed",
                        evidence=_ev(ln, page),
                    )
                )
                continue
            if section == "product":
                facts.append(
                    Fact(
                        key="reported:product_costs",
                        kind="reported",
                        field="reported_product_costs",
                        label=label,
                        value=str(value),
                        currency=prof.currency or "CHF",
                        measurement="estimated",
                        evidence=_ev(ln, page),
                    )
                )
                continue
            ff = _fee_fact(label, value, ln, page, prof, amounts[-1][0])
            if ff:
                facts.append(ff)
    return facts


# SC-7.18: a trade line on a transaction list. A line naming a fee is a fee debit, never a trade.
_BUY = re.compile(r"\b(buy|bought|purchase|acquisto|kauf|achat)\b", re.I)
_SELL = re.compile(r"\b(sell|sold|sale|vendita|verkauf|vente)\b", re.I)
_FX_TRADE = re.compile(
    r"\bfx spot\b|\bspot\b|conversion|cambio valuta|devisen(?:kauf|verkauf|handel)|change au comptant|"
    r"\b[A-Z]{3}\s*/\s*[A-Z]{3}\b"
)
_FEE_WORD = re.compile(
    r"commission|\bfees?\b|charge|spese|gebühr|courtage|brokerage|frais|\btax|stamp|bollo|stempel|tassa",
    re.I,
)
_NUMBER = re.compile(r"^-?\d[\d'’.,]*$")
_QTY_TOLERANCE = Decimal("0.01")


def _trade_fact(ln: Line, page: PageInfo, day: str, ccy: str | None, n: int) -> Fact | None:
    """A buy, sell or FX conversion line: date, side, ISIN, quantity, gross amount (last number)."""
    text = " ".join(c.text for c in ln.cells[1:])
    if _FEE_WORD.search(text):
        return None
    hit = _isin_at(ln)
    side = (
        "fx"
        if _FX_TRADE.search(text)
        else "buy"
        if _BUY.search(text)
        else "sell"
        if _SELL.search(text)
        else None
    )
    if side is None or (side != "fx" and hit is None):
        return None
    start = hit[0] + 1 if hit else 1
    nums = []
    for c in ln.cells[start:]:
        t = c.text.strip()
        if _NUMBER.match(t) and not find_dates(t):
            try:
                nums.append(abs(parse_amount(t)))
            except ValueError:
                continue
    if not nums:
        return None
    extra: dict = {"booking_date": day, "side": side, "quantity": None}
    codes = [c.text.strip() for c in ln.cells[1:] if c.text.strip() in CURRENCIES]
    pair = re.search(r"\b([A-Z]{3})\s*/\s*([A-Z]{3})\b", text)
    if side == "fx" and pair:
        # SC-7.23: the applied rate is the number printed with 4+ decimals; the amount is in the first
        # currency of the pair unless the two amounts on the line say otherwise (amount × rate = other).
        rates = [x for x in nums if -x.as_tuple().exponent >= 4]
        amounts = [x for x in nums if x not in rates]
        if len(rates) == 1 and amounts:
            rate, amt = rates[0], amounts[-1]
            if len(amounts) >= 2 and abs(amounts[-2] * rate - amounts[-1]) <= amounts[-1] * _QTY_TOLERANCE:
                amt = amounts[-2]
            extra |= {"pair": [pair.group(1), pair.group(2)], "rate": str(rate)}
            return Fact(
                key=f"trade:{n}",
                kind="transaction",
                field="gross_amount",
                label=text,
                value=str(amt),
                currency=pair.group(1),
                measurement="observed",
                extra=extra,
                evidence=_ev(ln, page),
            )
    gross = nums[-1]
    if len(nums) >= 3:
        qty, price = nums[-3], nums[-2]
        # shares: quantity × price; bonds: nominal × price in %. Anything else: quantity not trusted.
        if any(abs(qty * price / k - gross) <= gross * _QTY_TOLERANCE for k in (1, 100)):
            extra["quantity"] = str(qty)
    return Fact(
        key=f"trade:{n}",
        kind="transaction",
        field="gross_amount",
        label=text,
        value=str(gross),
        currency=codes[0] if codes else ccy or "CHF",
        isin=hit[1] if hit else None,
        measurement="observed",
        extra=extra,
        evidence=_ev(ln, page),
    )


def parse_cash_statement(pages: list[PageInfo], prof: DocumentProfile) -> list[Fact]:
    facts: list[Fact] = []
    ccy = prof.currency
    for page in pages:
        for ln in page.lines:
            if not ccy:
                m = re.search(r"\b(CHF|EUR|USD)\b", ln.text)
                if m and re.search(r"conto|account|konto|compte", ln.text, re.I):
                    ccy = m.group(1)
            dates = find_dates(ln.cells[0].text) if ln.cells else []
            if dates and (trade := _trade_fact(ln, page, dates[0], ccy, len(facts))):
                facts.append(trade)
                continue
            amounts = _amount_cells(ln)
            if not dates or not amounts or len(ln.cells) < 3:
                continue
            desc = " ".join(c.text for c in ln.cells[1 : amounts[-1][0]])
            code = map_fee_label(desc)
            if not code:
                continue
            per_year = 4 if QUARTER_WORDS.search(desc) else None
            facts.append(
                Fact(
                    key=f"debit:{dates[0]}:{code}",
                    kind="cash_debit",
                    field="debit_amount",
                    label=desc,
                    value=str(amounts[-1][1]),
                    currency=ccy or "CHF",
                    fee_code=code,
                    measurement="observed",
                    extra={"booking_date": dates[0], "periods_per_year": per_year},
                    evidence=_ev(ln, page),
                )
            )
    return facts


_RULE_PATTERNS = [
    # before advisory: an "All-in-Fee" table under an advisory heading is its own fee (SC-5.39)
    (re.compile(r"\ball[- ]in\b", re.I), "ALL_IN_FEE", "aum"),
    (re.compile(r"advisory|consulenza|beratung", re.I), "ADVISORY_FEE", "aum"),
    (
        re.compile(r"management fee|mandate fee|gestione|vermögensverwaltung|asset management", re.I),
        "MGMT_DISCRETIONARY",
        "aum",
    ),
    (  # before custody: "commissione sul controvalore dell'operazione" is a trading fee.
        # "order commission" must not inherit an advisory or custody heading.
        re.compile(
            r"brokerage|courtage|intermediazione|negoziazione|transaction fee|dell'operazione|"
            r"order commission|commissions? per order|commissions? on orders",
            re.I,
        ),
        "BROKERAGE",
        "trade_notional",
    ),
    (  # before custody: "FX commission" is not a custody fee, and must not inherit that heading
        re.compile(r"foreign exchange|\bfx\b|devisen|cambi\b|opérations de change", re.I),
        "FX_COMMISSION",
        "fx_notional",
    ),
    (re.compile(r"custody|custodia|depot|garde", re.I), "CUSTODY_FEE", "custody_eligible"),
    (
        re.compile(r"transfer of securities|trasferimento|übertrag|transfert", re.I),
        "TRANSFER_OUT",
        "per_position",
    ),
]
# Rows that carry a % or an amount but are not the fee itself (corpus spot check, 2026-11-06).
_NOT_A_RATE = re.compile(
    r"zuschl|surcharge|supplement|maggiorazion|corporate action|operazioni sul capitale|kapitalma(ss|ß)nahm|"
    r"mindestbetrag|minimum investment|investimento minimo|^total|^gesamt|^max\b|\bmax\.? \d",
    re.I,
)
_NUMBERING = re.compile(r"^\d+(?:\.\d+)*\.?\s+")
_BAND_FIRST = re.compile(r"^(?:up to|bis|fino a|für die ersten|first|jusqu'à)\b", re.I)
_BAND_OPEN = re.compile(r"^(?:\+\s*)?(?:over|above|über|oltre|au-delà|für beträge über)\b", re.I)
_NUM = r"\d{1,3}(?:[ '’.,]\d{3})*(?:[.,]\d+)?"
_BAND_RANGE = re.compile(rf"{_NUM}\s*(?:m|mio|k)?\s*[–-]\s*({_NUM})\s*(m|mio|k)?\b", re.I)
_BAND_NUM = re.compile(rf"({_NUM})\s*(m|mio|k)?\b", re.I)
_MAX_RATE_PCT = Decimal("5")  # above this a "rate" is a discount, a surcharge or a misread
_CCY_AMOUNT = re.compile(r"\b(CHF|EUR|USD|GBP)\s*(\d[\d'’.,]*)")
_ENTITY = re.compile(
    r"issued by ([A-Z][\w&.\- ]{2,80}?(?:S\.A\.|SA|AG|plc|Ltd|S\.p\.A\.|Genossenschaft))", re.I
)
_BANKISH = re.compile(r"\bbank|banca|banque|raiffeisen|kantonalbank|sparkasse", re.I)


def _band_upper(label: str) -> tuple[bool, Decimal | None]:
    """(is a band row, upper bound in units; None = open-ended top band)."""

    def num(raw: str, unit: str | None) -> Decimal:
        v = parse_amount(raw.rstrip(".,"))
        return v * {"m": 1_000_000, "mio": 1_000_000, "k": 1_000}.get((unit or "").lower(), 1)

    t = label.strip()
    if _BAND_OPEN.search(t):
        return True, None
    try:  # "250,000" alone is ambiguous: not a band we can bound, never a reason to drop the document
        if _BAND_FIRST.search(t) and (m := _BAND_NUM.search(t)):
            return True, num(m.group(1), m.group(2))
        if m := _BAND_RANGE.search(t):
            return True, num(m.group(1), m.group(2))
    except ValueError:
        return False, None
    return False, None


def _rule_for(label: str) -> tuple[str | None, str | None]:
    for pat, c, b in _RULE_PATTERNS:
        if pat.search(label):
            return c, b
    return None, None


def parse_tariff(pages: list[PageInfo], prof: DocumentProfile) -> list[Fact]:
    """Price lists: rates, bands, minimums and the issuing legal entity. A row without its own fee
    label inherits the section heading above it (e.g. "Depotgebühren" → "Grundgebühr pro Jahr").
    When a section offers several prices (columns or packages) only the first is used as the rate;
    the others are kept as alternatives for the analyst, never silently chosen."""
    facts: list[Fact] = []
    seen: set[str] = set()
    section = section_base = last_code = None
    section_open = False  # no unrelated all-caps heading since the section's fee heading
    section_rows = 0  # rows read since the last fee heading
    titles: list[str] = []  # the open fee heading and its sub-heading: context for a bare row label
    entity_fact: Fact | None = None
    alltext = " ".join(ln.text for p in pages for ln in p.lines)
    booked = re.search(r"booked in (\w+)", alltext, re.I)

    def add(f: Fact) -> None:
        if f.key in seen:
            f.key = f"{f.key}:alt{sum(k.startswith(f.key) for k in seen)}"
            f.field = "rate_alternative" if f.field == "rate_pct" else f.field
        seen.add(f.key)
        facts.append(f)

    for page in pages:
        for ln in page.lines:
            label = ln.cells[0].text if ln.cells else ""
            if entity_fact is None and (m := _ENTITY.search(ln.text)):
                ent = m.group(1).strip()
                juris = next((c for c, p in JURISDICTION_HINTS if p.search(ent)), None)
                if not juris and booked:
                    juris = next((c for c, p in JURISDICTION_HINTS if p.search(booked.group(1))), None)
                entity_fact = Fact(
                    key="meta:issuing_entity",
                    kind="meta",
                    field="issuing_entity",
                    label="Issuing entity",
                    value=None,
                    extra={"entity": ent, "jurisdiction": juris or prof.jurisdiction},
                    evidence=_ev(ln, page),
                )
                add(entity_fact)
            if re.search(r"issuing entity|entità|herausgeber|émetteur", label, re.I) and len(ln.cells) > 1:
                ent = ln.cells[1].text
                juris = next((c for c, p in JURISDICTION_HINTS if p.search(ent)), None)
                facts[:] = [f for f in facts if f.key != "meta:issuing_entity"]
                seen.discard("meta:issuing_entity")
                entity_fact = Fact(
                    key="meta:issuing_entity",
                    kind="meta",
                    field="issuing_entity",
                    label=label,
                    value=None,
                    extra={"entity": ent, "jurisdiction": juris},
                    evidence=_ev(ln, page),
                )
                add(entity_fact)
                continue
            pm = PERCENT.search(" ".join(c.text for c in ln.cells[1:])) if len(ln.cells) > 1 else None
            numbered = bool(_NUMBERING.match(label))  # "2.1 Courtage für Aktien, andere …" is a heading
            if len(ln.cells) == 1 and not PERCENT.search(label) and len(label) < (100 if numbered else 60):
                hl = _NUMBERING.sub("", label)
                heading = (numbered or hl.isupper() or not re.search(r"[()‘’'\".,:;•]|^\W", hl)) and not (
                    "|" in hl or hl[:1].islower()  # running page headers and wrapped sentences
                )
                hcode, hbase = _rule_for(hl) if heading else (None, None)
                if hcode:  # a fee heading opens a section; sub-headings ("Standard model") keep it
                    section, section_base, last_code = hcode, hbase, hcode
                    section_open, section_rows, titles = True, 0, [hl]
                elif heading and section_rows and hl.isupper() and not re.search(r"\d", hl) and len(hl) > 3:
                    # an all-caps heading with no fee word ("COMPENSO TITOLI") after the section's rows starts
                    # other services: a row that only says "commission" must not take the custody code of an
                    # earlier heading (SC-5.28). Right under the fee heading it is a table header: no effect.
                    section_open, last_code, titles = False, None, []
                elif heading and titles and len(hl) <= 40 and not re.search(r"\d", hl):
                    titles[1:] = [hl]  # "Equities and bonds" under "Transaction fees"
                continue
            section_rows += 1
            if _NOT_A_RATE.search(label) or _NOT_A_RATE.search(" ".join(c.text for c in ln.cells[1:2])):
                continue
            code, base = _rule_for(label)
            is_min = re.search(r"minimum|minimo|mindest", label, re.I)
            # A row that names no fee ("Minimum", "up to 5m") shows its section, or five price lines read
            # "Minimum CHF 120" and nobody can tell them apart (SC-5.27). Code and value are unchanged.
            shown = label if code or not titles else " › ".join([*titles, label])
            if is_min and (last_code or section_open) and len(ln.cells) > 1:
                target = last_code or section
                amt = _amount_cells(ln)
                cm = _CCY_AMOUNT.search(" ".join(c.text for c in ln.cells[1:]))
                try:
                    value = amt[0][1] if amt else (parse_amount(cm.group(2).rstrip(".,")) if cm else None)
                except ValueError:  # ambiguous separator: skip this value, keep the document
                    value = None
                if value is not None:
                    per = (
                        "quarter"
                        if re.search(r"quarter|trimestr|quartal", label, re.I)
                        else "trade"
                        if re.search(r"per trade|per ordine|pro auftrag|par ordre", label, re.I)
                        or target == "BROKERAGE"
                        else "year"
                    )
                    ccy = cm.group(1) if cm else next((c for c in CURRENCIES if c in ln.text), prof.currency)
                    add(
                        Fact(
                            key=f"rule:{target}:minimum",
                            kind="fee_rule",
                            field="minimum",
                            label=shown,
                            value=str(value),
                            currency=ccy,
                            fee_code=target,
                            measurement="contractual",
                            extra={"per": per},
                            evidence=_ev(ln, page),
                        )
                    )
                continue
            is_band, upper = _band_upper(label)
            all_pct = [str(parse_percent(x)) for x in PERCENT.findall(" ".join(c.text for c in ln.cells[1:]))]
            if pm and parse_percent(pm.group(0)) > _MAX_RATE_PCT:
                continue
            rate_cells = " ".join(c.text for c in ln.cells[1:])
            if pm and (
                re.search(r"%\s*[–\-]\s*\d", rate_cells)
                or (
                    not is_band
                    and re.search(r"\b(?:up to|bis zu|fino a|jusqu['’]à|au plus)\b", rate_cells, re.I)
                )
            ):
                continue  # a range or a ceiling is not the rate charged; the lower bound is not the fee
            if is_band and pm and section:
                add(
                    Fact(
                        key=f"rule:{section}:tier:{upper if upper is not None else 'open'}",
                        kind="fee_rule",
                        field="tier_rate_pct",
                        label=shown,
                        value=str(parse_percent(pm.group(0))),
                        fee_code=section,
                        measurement="contractual",
                        extra={
                            "up_to": str(upper) if upper is not None else None,
                            "base": section_base,
                            "columns": len(all_pct),
                            "all_columns_pct": all_pct,
                        },
                        evidence=_ev(ln, page, [ln.cells[0], ln.cells[1]]),
                    )
                )
                last_code = section
                continue
            if (
                not code
                and not label[:1].islower()
                and pm
                and len(label) < 60
                and re.search(r"fee|gebühr|commission|p\.a\.|pro jahr", label, re.I)
                and section_open
            ):
                code = section
            base = base or section_base
            if code and code != "TRANSFER_OUT" and pm:
                add(
                    Fact(
                        key=f"rule:{code}:rate",
                        kind="fee_rule",
                        field="rate_pct",
                        label=shown,
                        value=str(parse_percent(pm.group(0))),
                        fee_code=code,
                        measurement="contractual",
                        extra={
                            "base": base,
                            "cash_excluded": bool(
                                re.search(r"cash excluded|esclusa liquidità|ohne liquidität", label, re.I)
                            ),
                            "columns": len(all_pct),
                            "all_columns_pct": all_pct,
                        },
                        evidence=_ev(ln, page),
                    )
                )
                last_code = code
            elif code == "TRANSFER_OUT":
                amt = [a for a in _amount_cells(ln) if a[1] > 0]  # "(2)" is a footnote, not -2
                if amt:
                    ccy = next((c for c in CURRENCIES if c in ln.text), prof.currency)
                    add(
                        Fact(
                            key="rule:TRANSFER_OUT:per_position",
                            kind="fee_rule",
                            field="per_position",
                            label=label,
                            value=str(amt[-1][1]),
                            currency=ccy,
                            fee_code="TRANSFER_OUT",
                            measurement="contractual",
                            evidence=_ev(ln, page),
                        )
                    )
    if entity_fact is None and prof.institution and _BANKISH.search(prof.institution) and pages:
        first = next((ln for ln in pages[0].lines if prof.institution in ln.text), None)
        if first:
            add(
                Fact(
                    key="meta:issuing_entity",
                    kind="meta",
                    field="issuing_entity",
                    label="Issuing entity (document header)",
                    value=None,
                    extra={"entity": prof.institution, "jurisdiction": prof.jurisdiction, "inferred": True},
                    evidence=_ev(first, pages[0]),
                )
            )
            entity_fact = facts[-1]
    if entity_fact is None:
        prof.warnings.append(_TARIFF_WARNINGS[0])
    if any(f.field == "rate_alternative" or (f.extra or {}).get("columns", 1) > 1 for f in facts):
        prof.warnings.append(_TARIFF_WARNINGS[1])
    return facts


# The KID example's currency: on the amount ("7 USD", "€ 12"), else on the example line ("USD 10.000 di
# investimento", "Investment EUR 10 000", "10 000 CHF").
_AMOUNT_CCY = re.compile(r"\b(USD|EUR|CHF|GBP)\b|(€|£|\$)")
_EXAMPLE_CCY = re.compile(
    r"\b(USD|EUR|CHF|GBP)\s?10[.,'’ ]?000\b|\b10[.,'’ ]?000\s?(USD|EUR|CHF|GBP)\b|(€|£|\$)\s?10[.,'’ ]?000\b"
)


def _example_currency(cell: str, page: PageInfo) -> str | None:
    m = _AMOUNT_CCY.search(cell) or _EXAMPLE_CCY.search("\n".join(x.text for x in page.lines))
    g = next((g for g in m.groups() if g), None) if m else None
    return _SYMBOL_CCY.get(g, g) if g else None


_OUTPERFORMANCE = re.compile(
    r"au-delà|surperformance|above|outperform|in excess|hurdle|high[- ]water|oltre|sovraperformance|"
    r"über|mehrertrag|übersteig|benchmark|indice|index",
    re.I,
)
PERF_MAX_PCT = Decimal("5")  # above this a performance "rate" is a share of outperformance, never of assets
_EXAMPLE_AMOUNT = re.compile(r"(\d[\d'’.,]*)\s*(?:€|EUR|USD|CHF|\$)(?!\w)")


# An ongoing charge above 10% or transaction costs above 5% a year are not printed on any KID we have seen
# (insurance wrappers reach about 4%): such a rate is an OCR misread ("1.83%" read as "83%").
_KID_RATE_MAX = {"FUND_ONGOING": Decimal("10"), "FUND_TRANSACTION": Decimal("5")}


def _plausible_kid_rate(code: str, rate: Decimal, after: str) -> bool:
    """Is a KID rate believable? Above the maximum it is a misread ("0. 19%" read as "19%"). A KID also
    prints each cost as its amount on the 10,000 example, often in the same row (`after`, the text after
    the rate); when the two disagree one was misread. The amount is the rate on the value over a year, and
    some KIDs add the entry charge or growth to that value (Swisscanto: 0.40% -> 54 CHF), so only a factor
    of two either way counts as a misread."""
    if rate > _KID_RATE_MAX[code]:
        return False
    m = _EXAMPLE_AMOUNT.search(after)
    try:
        amount = parse_amount(m.group(1)) if m else None
    except ValueError:
        return True
    return amount is None or rate * 50 - 1 <= amount <= rate * 200 + 1


_KID_TRANSACTION = re.compile(
    r"^transaction costs|costi di transazione|transaktionskosten|co[uû]ts de transac", re.I
)
# PRIIPs wording of the transaction-cost row: "costs incurred when we buy and sell the underlying investments"
_BUY_SELL = re.compile(
    r"\bbuy\b|costs incurred|kaufen|\bKauf\b|die anfallen|achet|encourus|acquist|sostenuti per", re.I
)


def _rate_above(lines: list[Line], li: int) -> tuple[re.Match, Line] | None:
    """The rate of a wrapped transaction-cost row printed up to three lines above its label (SC-16.8).

    PRIIPs KIDs set the label, the rate sentence and the 10,000-example amount in one tall cell; the text
    layer then puts "0,06 % des Wertes ..." above "Transaktionskosten 5 EUR". Only a rate that opens a line
    whose sentence (that line and the next) speaks of costs incurred to buy and sell is taken, so the
    ongoing-cost rate above it ("... based on last year's actual costs") is never borrowed.
    """
    for k in range(li - 1, max(-1, li - 4), -1):
        m = PERCENT.match(lines[k].text.strip())
        sentence = " ".join(x.text for x in lines[k : k + 2])
        if m and _BUY_SELL.search(sentence):
            return m, lines[k]
    return None


_KID_ONGOING_LABEL = re.compile(
    r"^management fees and|^verwaltungsgebühren|^commissioni di gestione|^frais de gestion", re.I
)
# Words of the KID cost-row labels. On a poor scan OCR misspells them ("Fraís de gestion", "Transactlon"), so
# an OCR label is matched after each word is replaced by the closest of these words (SC-17.9).
_KID_LABEL_WORDS = (
    "management fees and other ongoing charges which spese correnti laufende kosten verwaltungsgebühren "
    "verwaltungs davon commissioni gestione gestion frais transaction transactions costs costi transazione "
    "transaktionskosten coûts entry exit ingresso uscita einstiegskosten ausstiegskosten performance "
    "erfolgsgebühr commissions liées total gesamtkosten totali totaux"
).split()


def _kid_match_text(text: str, confidence: float) -> str:
    """The label text to match KID row patterns against: as printed for a digital line, OCR-corrected
    word by word for an OCR line. Only for matching: the label shown and the number boxes stay as read."""
    if confidence >= 1.0:
        return text

    def fix(m: re.Match[str]) -> str:
        w = m.group(0)
        if len(w) < 4 or w.lower() in _KID_LABEL_WORDS:
            return w
        near = difflib.get_close_matches(w.lower(), _KID_LABEL_WORDS, n=1, cutoff=0.8)
        return near[0] if near else w

    return re.sub(r"[^\W\d_]+", fix, text)


# The section heading of the ongoing-cost rows in the PRIIPs cost-composition table
_KID_ONGOING_HEADING = re.compile(
    r"^(?:ongoing costs|laufende kosten|co[uû]ts r[ée]currents|costi correnti)", re.I
)


def _ongoing_above(lines: list[Line], li: int) -> tuple[re.Match, Line] | None:
    """The ongoing-charge rate printed between the section heading and its label (SC-17.3).

    Some KIDs set "0.65% of the value of your investment per year" above "Management fees and other" in
    the text layer. Only a rate that opens the line directly under the heading is taken, so the rate of
    the row above (exit costs) is never borrowed.
    """
    if li < 2 or not _KID_ONGOING_HEADING.search(lines[li - 2].text.strip()):
        return None
    m = PERCENT.match(lines[li - 1].text.strip())
    return (m, lines[li - 1]) if m else None


# Look-alike letters and digits that OCR swaps on poor copies ("IEO0BYX4R502", "1E000HYFO765").
_AS_LETTER = {"0": "O", "1": "I", "2": "Z", "5": "S", "6": "G", "8": "B"}
_AS_DIGIT = {"O": "0", "Q": "0", "D": "0", "I": "1", "L": "1", "Z": "2", "S": "5", "G": "6", "B": "8"}
_SWAP = {**_AS_DIGIT, **_AS_LETTER}
# Countries whose national code in the ISIN is all digits (Luxembourg common code, French SICOVAM, Italian,
# Swiss valor, Austrian): a letter there is a misread, never a reading to try.
_NUMERIC_NSIN = frozenset({"AT", "CH", "FR", "IT", "LU"})
_ISIN_LIKE = re.compile(r"(?<![A-Z0-9])[A-Z0-9]{12}(?![A-Z0-9])")


def repair_isin(token: str) -> str | None:
    """The ISIN an OCR misread stands for, or None (SC-17.10).

    The country code must be letters and the check digit a digit; each look-alike character in between may
    be either reading. Of the readings that pass the check digit, the answer must be both the only one
    with the fewest characters changed and the only one with the fewest letters in the national code (fund
    codes are mostly digits); when the two rules disagree or tie there is no answer. A word
    ("INFORMATIONS") is never a candidate: an ISIN token has at least three digits."""
    t = token.upper()
    if len(t) != 12 or sum(ch.isdigit() for ch in t) < 3:
        return None
    fixed = [_AS_LETTER.get(t[0], t[0]), _AS_LETTER.get(t[1], t[1]), *t[2:11], _AS_DIGIT.get(t[11], t[11])]
    if not (fixed[0].isalpha() and fixed[1].isalpha()):
        return None
    numeric = fixed[0] + fixed[1] in _NUMERIC_NSIN
    if numeric:
        fixed[2:11] = [_AS_DIGIT.get(ch, ch) for ch in fixed[2:11]]
    amb = [] if numeric else [i for i in range(2, 11) if fixed[i] in _SWAP]
    valid = []
    for swap in itertools.product((False, True), repeat=len(amb)):
        cand = fixed[:]
        for i, s in zip(amb, swap, strict=True):
            if s:
                cand[i] = _SWAP[cand[i]]
        if is_valid_isin(code := "".join(cand)):
            valid.append((sum(swap), sum(ch.isalpha() for ch in code[2:11]), code))

    def only_best(key: int) -> str | None:
        best = min((v[key] for v in valid), default=None)
        codes = [v[2] for v in valid if v[key] == best]
        return codes[0] if len(codes) == 1 else None

    fewest_changes, fewest_letters = only_best(0), only_best(1)
    return fewest_changes if fewest_changes == fewest_letters else None


def _isin_from_unclear_copy(pages: list[PageInfo]) -> str | None:
    """The one ISIN that OCR lines yield after repair, or None when there is none or more than one."""
    found = {
        code
        for p in pages
        for ln in p.lines
        if ln.confidence < 1.0
        for tok in _ISIN_LIKE.findall(ln.text.upper())
        if (code := repair_isin(tok))
    }
    return found.pop() if len(found) == 1 else None


# A cost printed as a range across investment options ("da 1,3% a 3,3%", "from 0.5% to 1.2%"): the first
# number is not the product's rate (SC-17.12).
_RANGE_BEFORE = re.compile(r"(?:^|\s)(?:da|from|von|de|tra|zwischen|between|entre)\s*$", re.I)
_RANGE_AFTER = re.compile(r"\s*(?:-|–|a|to|bis|à|al)\s*\d", re.I)


def _is_range(text: str, rate_text: str) -> bool:
    at = text.find(rate_text)
    return at >= 0 and bool(
        _RANGE_BEFORE.search(text[:at]) or _RANGE_AFTER.match(text[at + len(rate_text) :])
    )


# Page 1 of an insurance policy's KID names the insurer or the contract. Fund KIDs mention insurance
# contracts only further down (distribution notes), and "assicurativi" in the PRIIPs title is not matched.
_INSURER = re.compile(
    r"versicherung|assicurazion|\bvita\b|polizza|life insurance|assurance[- ]vie|insurance company|"
    r"compagnie d.assurance|contratto (?:di )?assicura|contrat d.assurance",
    re.I,
)


_KID_LAST_SECTION = re.compile(
    r"(?:other relevant information|sonstige zweckdienliche angaben|autres informations pertinentes|"
    r"altre informazioni pertinenti|otros datos de inter[ée]s|andere nuttige informatie)\W*$",
    re.I,
)


def parse_kid(pages: list[PageInfo], prof: DocumentProfile) -> list[Fact]:
    facts: list[Fact] = []
    isin = None
    for page in pages:
        for ln in page.lines:
            for m in ISIN_RE.findall(ln.text.upper()):
                if is_valid_isin(m):
                    isin = isin or m
    if not isin and (isin := _isin_from_unclear_copy(pages)):
        prof.warnings.append(f"ISIN {isin} was read from an unclear copy: check it against the document.")
    if not isin:
        prof.warnings.append("No valid ISIN found in the KID: product costs cannot be linked to a holding.")
        return facts
    head = " ".join(ln.text for ln in pages[0].lines[:20]) if pages else ""
    if _INSURER.search(head):
        # A policy's KID prints the ISIN of the fund it invests in; its costs are the policy's, and given
        # to that ISIN they would charge anyone holding the fund directly (SC-5.34).
        prof.warnings.append(
            f"Insurance policy KID: its costs belong to the policy, not to the fund {isin} it invests in, "
            "so they are not linked to a holding."
        )
        isin = None
    mapping = [
        (
            re.compile(r"of which.*management fee|davon verwaltungs|di cui.*gestione", re.I),
            "FUND_MGMT_FEE",
            "estimated",
        ),
        (
            re.compile(
                # KID tables wrap the label, so the first cell often holds only its first words.
                r"^management fees and|ongoing charges|spese correnti|laufende kosten|"
                r"^verwaltungsgebühren|^commissioni di gestione|^frais de gestion",
                re.I,
            ),
            "FUND_ONGOING",
            "estimated",
        ),
        (
            _KID_TRANSACTION,
            "FUND_TRANSACTION",
            "estimated",
        ),
        (
            re.compile(
                # Anchored: the words also appear in conversion-fee, entry-charge and benchmark sentences.
                r"^(?:performance fees?|commissioni di performance|erfolgsgebühr|commissions liées aux)",
                re.I,
            ),
            "FUND_PERFORMANCE",
            "estimated",
        ),
        (re.compile(r"entry costs|costi di ingresso|einstiegskosten", re.I), "FUND_ENTRY_CHARGE", "maximum"),
        (re.compile(r"exit costs|costi di uscita|ausstiegskosten", re.I), "FUND_EXIT_CHARGE", "maximum"),
    ]
    ended = False
    for page in pages:
        for li, ln in enumerate(page.lines):
            # A KID ends with "Other relevant information"; pages after it (a distributor's cost estimate,
            # its brokerage as "Coûts de transaction 2,00%") are not the product's costs (SC-5.36). Only
            # after the cost table: some KIDs use the same words as a label in the product description.
            ended = ended or bool(
                len(ln.cells) == 1
                and _KID_LAST_SECTION.match(ln.text.strip())
                and any(f.field == "rate_pct" for f in facts)
            )
            if ended:
                break
            label = ln.cells[0].text if ln.cells else ""
            if len(ln.cells) > 1 and not any(" " in c.text.strip() for c in ln.cells):
                if _KID_ONGOING_LABEL.search(_kid_match_text(ln.text, ln.confidence)):
                    label = ln.text  # one cell per word: the label is the whole line (SC-17.3)
            key = _kid_match_text(label, ln.confidence)
            if re.search(
                r"total costs if you exit after 1 year|^gesamtkosten$|^costi totali$|^coûts totaux$",
                label,
                re.I,
            ):
                amt = _amount_cells(ln)
                if not amt and len(ln.cells) > 1:  # "20 USD": amount with a trailing currency
                    m = re.match(r"([\d'’.,]+)\s*(?:USD|EUR|CHF|GBP)$", ln.cells[1].text.strip())
                    try:
                        amt = [(1, parse_amount(m.group(1)))] if m else []
                    except ValueError:
                        amt = []
                if amt:
                    # "7 USD" on a USD 10 000 example is not CHF 7 (SC-5.19): keep the example's currency
                    ccy = _example_currency(ln.cells[amt[-1][0]].text, page)
                    facts.append(
                        Fact(
                            key="kid:illustration_1y",
                            kind="product_cost",
                            field="illustration_amount",
                            label=label,
                            value=str(amt[-1][1]),
                            currency=ccy,
                            isin=isin,
                            fee_code="KID_ILLUSTRATION",
                            measurement="illustrative",
                            extra={"example_investment": "10000", "example_currency": ccy},
                            evidence=_ev(ln, page),
                        )
                    )
                continue
            pm = PERCENT.search(" ".join(c.text for c in ln.cells[1:])) if len(ln.cells) > 1 else None
            src = ln
            is_row = any(p.search(key) for p, _c, _m in mapping)
            ongoing_row = bool(_KID_ONGOING_LABEL.search(key))
            if not pm and ongoing_row:
                # "Frais de gestion et autres frais 1,78 % ..." in one cell: the label is the words before it
                if pm := PERCENT.search(label):
                    label = label[: pm.start()].strip()
                    key = _kid_match_text(label, ln.confidence)
            # The value sits on the line below its wrapped label ("Commissioni di gestione e" / "1,20 %"); an
            # ongoing-cost label wraps over three lines ("Verwaltungsgebühren und" / ... / "[1.83%]").
            # Never past the next row.
            below = page.lines[li + 1 : li + (3 if ongoing_row else 2)]
            for nxt in below if is_row and not pm else []:
                if any(
                    p.search(_kid_match_text(nxt.cells[0].text, nxt.confidence) if nxt.cells else "")
                    for p, _c, _m in mapping
                ):
                    break
                if pm := PERCENT.search(nxt.text):
                    src = nxt
                    break
            if not pm and _KID_TRANSACTION.search(key):
                pm, src = _rate_above(page.lines, li) or (None, ln)
            if not pm and ongoing_row:
                pm, src = _ongoing_above(page.lines, li) or (None, ln)
            if not pm:
                continue
            for pat, code, meas in mapping:
                if pat.search(key) and not any(f.key == f"kid:{code}" for f in facts):
                    rate, extra = parse_percent(pm.group(0)), {}
                    if code == "FUND_PERFORMANCE" and src is not ln:
                        break  # the line below is a footnote (switching, entry charges)
                    tail = src.text[src.text.find(pm.group(0)) :]
                    if code == "FUND_PERFORMANCE" and (_OUTPERFORMANCE.search(tail) or rate > PERF_MAX_PCT):
                        # "15% above the index": a share of the outperformance, not of the assets. The KID's
                        # cost-impact column on its 10,000 example is the annual estimate (5 EUR -> 0.05%).
                        impact = _EXAMPLE_AMOUNT.findall(src.text)
                        derived = (
                            (parse_amount(impact[-1]) / 100).quantize(Decimal("0.01")) if impact else None
                        )
                        if derived is None or derived > PERF_MAX_PCT:
                            break  # no usable cost impact: leave it unknown rather than invent a rate
                        extra["share_of_outperformance_pct"] = str(rate)
                        rate = derived
                    if _is_range(src.text, pm.group(0)):
                        msg = (
                            "A KID cost is printed as a range across investment options: rate not determined."
                        )
                        if msg not in prof.warnings:
                            prof.warnings.append(msg)
                        break
                    if code in _KID_RATE_MAX and not _plausible_kid_rate(
                        code, rate, tail[len(pm.group(0)) :]
                    ):
                        break  # misread (poor scan): unknown, not a confident wrong rate (SC-17.7)
                    facts.append(
                        Fact(
                            key=f"kid:{code}",
                            kind="product_cost",
                            field="rate_pct",
                            label=label,
                            value=str(rate),
                            isin=isin,
                            fee_code=code,
                            measurement=meas,
                            extra={
                                "included_in": "FUND_ONGOING" if code == "FUND_MGMT_FEE" else None,
                                "document_date": prof.as_of,
                                **extra,
                            },
                            evidence=_ev(src, page),
                        )
                    )
                    break
    return facts


_YEARLY = re.compile(r"p\.\s?a\.|per annum|pro jahr|jährlich|annu[oa]|par an|per year|yearly", re.I)
_UP_TO = re.compile(r"up to|fino a|bis zu|\bmax\b\.?|maximum|höchstens|massimo|au maximum|jusqu", re.I)


def parse_termsheet(pages: list[PageInfo], prof: DocumentProfile) -> list[Fact]:
    facts: list[Fact] = []
    isin = None
    for page in pages:
        for ln in page.lines:
            for m in ISIN_RE.findall(ln.text.upper()):
                if is_valid_isin(m):
                    isin = isin or m
    for page in pages:
        for ln in page.lines:
            label = ln.cells[0].text if ln.cells else ""
            rest = " ".join(c.text for c in ln.cells[1:])
            if re.search(r"distribution fee|commissione di distribuzione|vertriebs", label, re.I):
                pm = PERCENT.search(rest)
                if pm:
                    # "1.4859% des Emissionspreises" is paid once at purchase; only "0.50% p.a." recurs.
                    # A one-off distribution fee is part of the entry cost (FEE_TAXONOMY SP_ENTRY_COST).
                    yearly = _YEARLY.search(rest)
                    facts.append(
                        Fact(
                            key="sp:distribution",
                            kind="product_cost",
                            field="rate_pct",
                            label=label,
                            value=str(parse_percent(pm.group(0))),
                            isin=isin,
                            fee_code="SP_ONGOING" if yearly else "SP_ENTRY_COST",
                            measurement="maximum" if _UP_TO.search(rest) else "estimated",
                            extra={"note": "distribution fee embedded in product price"},
                            evidence=_ev(ln, page),
                        )
                    )
            if re.search(r"margin|estimated value|fair value", label, re.I) and len(ln.cells) > 1:
                undisclosed = re.search(r"not disclosed|non comunicat|nicht ausgewiesen", rest, re.I)
                pm = PERCENT.search(rest)
                facts.append(
                    Fact(
                        key="sp:entry_cost",
                        kind="product_cost",
                        field="rate_pct",
                        label=label,
                        value=None if undisclosed or not pm else str(parse_percent(pm.group(0))),
                        isin=isin,
                        fee_code="SP_ENTRY_COST",
                        measurement="unknown" if undisclosed or not pm else "estimated",
                        evidence=_ev(ln, page),
                    )
                )
    if any(f.key == "sp:entry_cost" and f.value is not None for f in facts):
        for f in facts:  # the issuer's entry cost already includes the one-off distribution fee
            if f.key == "sp:distribution" and f.fee_code == "SP_ENTRY_COST":
                f.extra["included_in"] = "SP_ENTRY_COST"
    return facts


# ---------------------------------------------------------------- spreadsheet
def parse_positions_xlsx(data: bytes) -> ExtractionResult:
    import io

    wb = load_workbook(io.BytesIO(data), data_only=True, read_only=False)
    facts: list[Fact] = []
    prof = DocumentProfile(
        doc_type=DocType.PORTFOLIO_STATEMENT,
        type_score=0.0,
        page_count=len(wb.worksheets),
        engines=["openpyxl"],
    )
    for ws in wb.worksheets:
        header_row, cols = None, {}
        for r in ws.iter_rows(min_row=1, max_row=min(ws.max_row, 40)):
            vals = [str(c.value).strip().lower() if c.value is not None else "" for c in r]
            if "isin" in vals:
                header_row = r[0].row
                for c, v in zip(r, vals, strict=False):
                    cols[v] = c.column
                break
            if r[0].value and r[0].row == 1:
                prof.institution = str(r[0].value)
            joined = " ".join(vals)
            for code, pat in JURISDICTION_HINTS:
                if pat.search(joined) and not prof.jurisdiction:
                    prof.jurisdiction = code
            if vals and vals[0].startswith("valuation date") and len(vals) > 1:
                ds = find_dates(str(r[1].value))
                prof.as_of = ds[0] if ds else None
            if vals and vals[0].startswith("reference currency") and len(vals) > 1:
                prof.currency = str(r[1].value).upper()
            if vals and vals[0].startswith("fx rate") and len(vals) > 1:
                facts.append(
                    Fact(
                        key=f"fx:{vals[0]}",
                        kind="meta",
                        field="fx_rate",
                        label=str(r[0].value),
                        value=_cell_decimal(r[1].value),
                        evidence=Evidence(
                            sheet=ws.title,
                            cell=r[1].coordinate,
                            snippet=f"{r[0].value} {r[1].value}",
                            engine="openpyxl",
                        ),
                    )
                )
        if not header_row:
            continue
        prof.doc_type = DocType.PORTFOLIO_STATEMENT
        prof.type_score = 3.0
        mv_col = next(
            (
                c
                for k, c in cols.items()
                if "market value" in k and ("chf" in k or (prof.currency or "").lower() in k)
            ),
            None,
        )
        name_col = next((c for k, c in cols.items() if k in ("description", "name", "security", "titolo")), 1)
        isin_col = cols["isin"]
        cls_col = next((c for k, c in cols.items() if "asset class" in k), None)
        for r in ws.iter_rows(min_row=header_row + 1, max_row=ws.max_row):
            name = r[name_col - 1].value
            if name is None:
                continue
            mv_cell = r[mv_col - 1] if mv_col else None
            if mv_cell is None or mv_cell.value is None:
                continue
            isin = (r[isin_col - 1].value or "").strip()
            ev = Evidence(
                sheet=ws.title,
                cell=mv_cell.coordinate,
                snippet=f"{name} | {isin} | {mv_cell.value}",
                engine="openpyxl",
                bbox=None,
                page=None,
            )
            ev_row = f"A{mv_cell.row}:{get_column_letter(ws.max_column)}{mv_cell.row}"
            if str(name).strip().lower().startswith("total"):
                facts.append(
                    Fact(
                        key="total:assets",
                        kind="doc_total",
                        field="total_assets",
                        label=str(name),
                        value=_cell_decimal(mv_cell.value),
                        currency=prof.currency or "CHF",
                        extra={"row_range": ev_row},
                        evidence=ev,
                    )
                )
                continue
            asset_class = str(r[cls_col - 1].value).upper() if cls_col else None
            if isin and not is_valid_isin(isin):
                prof.warnings.append(f"Row {mv_cell.row}: '{isin}' fails the ISIN check digit; needs review.")
            facts.append(
                Fact(
                    key=f"position:{isin or 'cash:' + str(name)}",
                    kind="position",
                    field="market_value",
                    label=str(name),
                    value=_cell_decimal(mv_cell.value),
                    currency=prof.currency or "CHF",
                    isin=isin or None,
                    extra={"asset_class": asset_class, "row_range": ev_row},
                    evidence=ev,
                )
            )
    return ExtractionResult(profile=prof, facts=facts, extractor_version=EXTRACTOR_VERSION)


def _cell_decimal(v) -> str | None:
    """Spreadsheet numbers arrive as binary floats; round-trip via repr at 10 dp then normalise."""
    if v is None:
        return None
    if isinstance(v, (int,)):
        return str(Decimal(v))
    if isinstance(v, float):
        return str(Decimal(repr(v)).quantize(Decimal("0.0000000001")).normalize())
    return str(parse_amount(str(v)))


# ---------------------------------------------------------------- entry point
PARSERS = {
    DocType.PORTFOLIO_STATEMENT: parse_positions_pdf,
    DocType.COST_REPORT: parse_cost_report,
    DocType.CASH_STATEMENT: parse_cash_statement,
    DocType.TARIFF: parse_tariff,
    DocType.KID: parse_kid,
    DocType.TERMSHEET: parse_termsheet,
}


def _possible_misses(pages: list[PageInfo], facts: list[Fact], limit: int = 40) -> list[dict]:
    """Lines that name a fee and print a rate or an amount, but no extracted value sits on them.
    Not errors: a recall signal shown to the analyst, so nothing a parser skipped stays invisible."""
    taken: dict[int, list[tuple[float, float]]] = {}
    for f in facts:
        ev = f.evidence
        if ev.page and ev.bbox:
            taken.setdefault(ev.page, []).append((ev.bbox[1], ev.bbox[3]))
    out: list[dict] = []
    for page in pages:
        for ln in page.lines:
            code = map_fee_label(ln.text)
            # a bare "06" after a heading is a table-of-contents page number, not an amount
            money = any(re.search(r"[.,'’]\d", ln.cells[i].text) for i, _ in _amount_cells(ln))
            if not code or not (PERCENT.search(ln.text) or money):
                continue
            _x0, y0, _x1, y1 = ln.bbox
            if any(a <= y1 and y0 <= b for a, b in taken.get(page.number, [])):
                continue
            out.append(
                {
                    "page": page.number,
                    "bbox": [round(v, 2) for v in ln.bbox],
                    "text": ln.text[:160],
                    "fee_code": code,
                }
            )
            if len(out) >= limit:
                return out
    return out


REVIEWED_KINDS = {"fee_observed", "fee_rule", "product_cost", "cash_debit"}


def _same_spot(a: Fact, b: Fact) -> bool:
    ea, eb = a.evidence, b.evidence
    if ea.page != eb.page or not ea.bbox or not eb.bbox:
        return False
    (ax0, ay0, ax1, ay1), (bx0, by0, bx1, by1) = ea.bbox, eb.bbox
    return min(ax1, bx1) - max(ax0, bx0) > 0 and min(ay1, by1) - max(ay0, by0) > 0


def _is_rate(f: Fact) -> bool:
    return "pct" in f.field or "bp" in f.field or f.field == "rate_alternative"


_CONTEXT_WORD = re.compile(r"[^\W\d_]{3,}")
_LABEL_PARTS = re.compile(r"\s[›|]\s")
SNIPPET_MAX = 300


def _section_context(kept: Fact, context: str) -> None:
    """The parser read the row alone ("Minimum courtage CHF 90", "Ongoing 8,251.37"); two products or two
    cost blocks print the same row and only the finder's section and label say which one this is. The
    parts of ``context`` that the kept fact does not show yet follow the row in the evidence snippet, so
    the analyst sees them with the value, each once. The parser's label and value are untouched."""
    shown = set(_CONTEXT_WORD.findall(f"{kept.label} {kept.evidence.snippet or ''}".lower()))
    new = []
    for part in _LABEL_PARTS.split(context):
        words = set(_CONTEXT_WORD.findall(part.lower()))
        if words - shown:
            new.append(part)
            shown |= words
    if new:
        row = kept.evidence.snippet or ""
        kept.evidence.snippet = f"{row} · {' › '.join(new)}".removeprefix(" · ")[:SNIPPET_MAX]


def _column_context(kept: Fact, g: Fact) -> None:
    """A parser's fact reads one row; in a grid the row alone does not say which column the value is from
    ("Produktkosten 4.877,26 0,69 403,00 1,72"). The finder's label for the same value names the column
    header and the section: kept as ``finder_label``, and both join the evidence snippet."""
    kept.extra.setdefault("finder_label", g.label)
    row, seen = kept.evidence.snippet or "", g.evidence.snippet or ""
    if row and seen.startswith(row) and len(seen) > len(row) and g.extra.get("header_bbox"):
        kept.evidence.snippet = seen[:SNIPPET_MAX]
    # ... and so does the section: "Ongoing" is a row of the service costs and of the product costs
    _section_context(kept, g.extra.get("heading") or "")


def _cross_check(parsed: list[Fact], found: list[Fact], data: bytes) -> list[Fact]:
    """Two independent linkers, one verdict (SC-5.8).

    The layout-generic finder runs on every document. Its values are verified (second reading of the
    printed pixels, zero, range and separator checks). A type parser's fee fact at the same spot gets
    the finder's review when both read the same value (the finder's twin is then dropped); when they
    differ, both stay, both ``needs_review``, each naming the other reading. Finder values no parser
    produced (total rows included) are returned as ``fee_mention`` facts: visible and clickable for the
    analyst, not in the totals until accepted, so a total beside its components cannot double count."""
    verify.verify(found, [], verify.second_reading(data, found))
    if os.environ.get("PCE_REVALIDATE") == "1":  # SC-5.14: page arithmetic may confirm, never change
        revalidate.revalidate(found, revalidate.Specialists(checks=revalidate.BACKEND_CHECKS))
    extra: list[Fact] = []
    confirmed: set[int] = set()  # parser facts a finder value already agreed with
    held_at: dict[int, list[float]] = {}  # where the finder first read a value a parser holds
    for g in found:
        twin = next((f for f in parsed if f.kind in REVIEWED_KINDS and _same_spot(f, g)), None)
        if twin is not None and id(twin) in confirmed and twin.value is not None:
            if abs(Decimal(twin.value)) == abs(Decimal(g.value or "0")):
                # the parser read a row once, the row prints the same figure for several columns or
                # offers: the others are their own values, kept as mentions with their column labels
                g.extra["review"] = g.review.model_dump() if g.review else None
                extra.append(g)
                continue
        held = next(
            (
                f
                for f in parsed
                if twin is None
                and _same_spot(f, g)
                and f.value is not None
                and Decimal(f.value) == Decimal(g.value or "0")
                and _is_rate(f) == _is_rate(g)  # a "0" amount does not hold the "0.00%" beside it (SC-5.29)
            ),
            None,
        )
        if held is not None:
            # a parser already holds this exact value at this spot (a total, a rate). The same figure
            # printed again in another column of the row is its own value and stays as a mention; a
            # second reading of the same print (a scan's two text layers) is not.
            first = held_at.setdefault(id(held), g.evidence.bbox)
            if first is g.evidence.bbox or min(first[2], g.evidence.bbox[2]) > max(
                first[0], g.evidence.bbox[0]
            ):
                _column_context(held, g)
                continue
            held = None
        if twin is None:
            g.extra["review"] = g.review.model_dump() if g.review else None
            extra.append(g)
            continue
        review = g.review.model_copy(deep=True) if g.review else verify.Review()
        # equal digits are one reading only when both are a rate or both an amount: a parser "minimum 0.75"
        # on a row that prints "0.75%" misread the row, and the finder's rate must not vanish into it
        same = (
            twin.value is not None
            and abs(Decimal(twin.value)) == abs(Decimal(g.value or "0"))
            and not (_is_rate(g) and not _is_rate(twin))
        )
        review.checks.append(verify.Check(name="linkers_agree", passed=same, detail=f"finder read {g.value}"))
        if not same:  # both readings stay visible, both flagged: the analyst picks, the code does not
            review.status = "needs_review"
            review.reasons.append("linkers_disagree")
            review.alternatives.append(
                {"value": g.value, "engine": finder.FINDER_VERSION, "bbox": g.evidence.bbox}
            )
            if g.review is not None:
                g.review.status = "needs_review"
                g.review.reasons.append("linkers_disagree")
                g.review.alternatives.append({"value": twin.value, "engine": EXTRACTOR_VERSION})
                g.extra["review"] = g.review.model_dump()
            extra.append(g)
        if twin.field == "rate_alternative" and review.status != "needs_review":
            # one of several prices the row or section offers: read right, but which one applies to this
            # client is the analyst's call (parse_tariff), so it is never shown as settled
            review.status = "needs_review"
            review.reasons.append("price_alternative")
        if same:
            confirmed.add(id(twin))
            _column_context(twin, g)
            # the finder's section, row and column: the parser's "Ongoing" or "Minimum courtage" is one of
            # several such rows until they are beside it
            _section_context(twin, g.label)
        twin.review = review
        twin.extra["review"] = review.model_dump()
        # The parser's label stays: it feeds the ledger, the report and the Italian fee names, and replacing
        # it turned 9 parser misreads into confident wrong values (ocrbench, 2026-11-11). The finder's label
        # carries the section and column ("Transaction fees › Equities | Minimum"): kept as context.
        twin.extra["finder_label"] = g.label
        for k in ("label_bbox", "row_bbox", "region"):
            if getattr(twin.evidence, k) is None:
                setattr(twin.evidence, k, getattr(g.evidence, k))
    return extra


# Which dollar a bare "$" means (SC-5.19). Canadian, Australian, Singapore and Hong Kong statements print
# "$" too; reading every "$" as USD silently mislabels their amounts.
_DOLLAR_SIGNS = {
    "USD": re.compile(r"\bUSD\b|\bUS\s?\$|\bU\.S\. dollars?|dollars? (?:US|américains?)\b", re.I),
    "CAD": re.compile(
        r"\bCAD\b|\bCA?\$|\.ca\b|\bGST/HST\b|canadian (?:funds|dollars?)|(?:dollars?|fonds) canadiens?|"
        r"\b(?:RRSP|TFSA|REER|CELI|CIRO|IIROC|CIPF|OCRCVM|FCPE)\b",
        re.I,
    ),
    "AUD": re.compile(
        r"\bAUD\b|\bAU?\$|\.com\.au\b|australian dollars?|\bABN\b|\bAFSL\b|\bASX\b|\.AX\b", re.I
    ),
    "SGD": re.compile(r"\bSGD\b|\bSG?\$|singapore dollars?", re.I),
    "HKD": re.compile(r"\bHKD\b|\bHK\$|hong kong dollars?", re.I),
    "NZD": re.compile(r"\bNZD\b|\bNZ\$|\.nz\b|new zealand dollars?", re.I),
}
# What only an American document prints: its regulators, its tax accounts, its security numbers, a ZIP code
_AMERICAN = re.compile(
    r"\b(?:SIPC|FINRA|NYSE|NASDAQ|CUSIP|IRA|IRS|401\(?k\)?|FDIC|United States|U\.S\.|"
    r"[A-Z]{2} \d{5}(?:-\d{4})?\b)"
)
_BARE_DOLLAR = re.compile(r"(?<![A-Za-z])\$")


def _dollar_currency(pages: list[PageInfo]) -> str | None:
    """The currency of a bare "$" in this document: the one dollar it names, or USD when it names none and is
    American; ``None`` when it names several (a Canadian account holding US stocks) or nothing says which:
    then a person decides."""
    text = "\n".join(ln.text for pg in pages for ln in pg.lines)
    named = {ccy for ccy, sign in _DOLLAR_SIGNS.items() if sign.search(text)}
    if len(named) > 1 and "USD" in named:  # "US$" next to another dollar: the bare "$" is the other one
        named.discard("USD")
    return named.pop() if len(named) == 1 else ("USD" if not named and _AMERICAN.search(text) else None)


def _resolve_dollars(pages: list[PageInfo], facts: list[Fact], prof: DocumentProfile) -> None:
    """Facts read as USD from a bare "$" take the document's dollar; an unclear dollar is no currency."""
    bare = [
        f
        for f in facts
        if f.currency == "USD"
        and _BARE_DOLLAR.search(f.evidence.snippet or "")
        and not _DOLLAR_SIGNS["USD"].search(f.evidence.snippet or "")
    ]
    ccy = _dollar_currency(pages) if bare else "USD"
    if ccy == "USD":
        return
    for f in bare:
        f.currency = ccy
        if ccy is None:
            f.review = f.review or Review()
            f.review.status = "needs_review"
            f.review.reasons.append("dollar_unclear")
            f.extra["review"] = f.review.model_dump()
    if ccy is None:
        prof.warnings.append(
            'Amounts are in "$" but the document names more than one dollar currency: choose the right one.'
        )


_ROW_STUB_UNITS = {"%": "%", "€": "EUR", "EUR": "EUR", "CHF": "CHF", "USD": "USD", "GBP": "GBP", "£": "GBP"}


def _row_stub_units(pages: list[PageInfo], facts: list[Fact]) -> None:
    """A cost grid may print the unit once per row, in a cell of its own before the numbers ("% 0,15 0,40"
    over "€ 1.500 4.000"): every bare number of that row has that unit. Only a cell that holds nothing but
    the unit counts, with no digit before it and no other unit sign after it on the line."""
    by_page = {pg.number: pg for pg in pages}
    for f in facts:
        if f.field != "amount" or f.currency or f.value is None or not f.evidence.bbox:
            continue
        pg = by_page.get(f.evidence.page or 1)
        x0, y0, _, y1 = f.evidence.bbox
        cy = (y0 + y1) / 2
        ln = (
            next((ln for ln in pg.lines if ln.cells and ln.bbox[1] - 1 <= cy <= ln.bbox[3] + 1), None)
            if pg
            else None
        )
        if ln is None:
            continue
        stub = next((i for i, c in enumerate(ln.cells) if c.text.strip() in _ROW_STUB_UNITS), None)
        if stub is None or ln.cells[stub].bbox[2] > x0:
            continue
        before, after = ln.cells[:stub], ln.cells[stub + 1 :]
        if any(ch.isdigit() for c in before for ch in c.text):
            continue
        if any(re.search(r"[%€$£]|\b(?:EUR|CHF|USD|GBP)\b", c.text) for c in after):
            continue
        if sum(1 for c in after if c.text[:1].isdigit()) < 2:
            continue
        unit = _ROW_STUB_UNITS[ln.cells[stub].text.strip()]
        if unit == "%":
            f.field = "rate_pct"
        else:
            f.currency = unit
        f.extra = {**f.extra, "row_unit": unit}


def _ms(start: float, end: float | None = None) -> int:
    return round(((end if end is not None else time.perf_counter()) - start) * 1000)


def _add_printed_total(pages: list[PageInfo], facts: list[Fact]) -> list[Fact]:
    """``facts`` with the total the statement prints, for the check of the holdings against it (SC-5.92). A
    total that disagrees is given only when the holdings are in one currency and no total was read before."""
    held = [f for f in facts if f.kind == "position" and f.value is not None]
    added = sum((Decimal(f.value) for f in held if f.value), Decimal(0))
    before = next((f for f in facts if f.key == "total:assets"), None)
    if not held or (before and before.value and abs(Decimal(before.value) - added) <= 1):
        return facts
    found = totals.find(pages, [Decimal(f.value) for f in held if f.value])
    whole = before and before.value and Decimal(before.value) >= added  # a smaller one closes a part only
    if found is None or (not found.agrees and (whole or len({f.currency for f in held} - {None}) > 1)):
        return facts
    fact = Fact(
        key="total:assets",
        kind="doc_total",
        field="total_assets",
        label=found.line.text[:120],
        value=str(found.value),
        currency=next((f.currency for f in held if f.currency), None),
        extra={"slack": str(found.slack)},
        evidence=_ev(found.line, found.page),
    )
    same = {"total:assets"} | (
        {f.key for f in facts if f.key == "total:largest_printed" and Decimal(f.value or 0) <= found.value}
    )
    return [*(f for f in facts if f.key not in same), fact]


def reconcile_positions(facts: list[Fact], prof: DocumentProfile) -> None:
    """OCR-read holdings that do not add up to the printed total all go to review (SC-9.8).

    OCR on a poor scan or a dark photo drops decimal points ("79'897.04" read as "7989704"): a value
    100 times too large that looks perfectly valid on its own. The printed total is the check: when the
    holdings (cash included) do not sum to it exactly, or no total was read, no OCR-read holding is shown
    as accepted. Born-digital values are read exactly, so this applies to OCR pages only.
    """
    if prof.doc_type != DocType.PORTFOLIO_STATEMENT or not set(prof.engines) & set(OCR_ENGINES):
        return
    pos = [f for f in facts if f.kind == "position" and f.value is not None]
    totals = {Decimal(f.value) for f in facts if f.kind == "doc_total" and f.value is not None}
    if not pos or sum((Decimal(f.value) for f in pos), Decimal(0)) in totals:
        return
    for f in pos:
        f.review = f.review or Review()
        f.review.status = "needs_review"
        if "total_not_reconciled" not in f.review.reasons:
            f.review.reasons.append("total_not_reconciled")


def extract(
    filename: str,
    data: bytes,
    doc_type: DocType | None = None,
    layouts: Sequence[columns.Layout] = (),
) -> tuple[ExtractionResult, list[PageInfo]]:
    """Read one file. ``doc_type``: the type a person chose, in place of the classifier's. ``layouts``: the
    holdings columns people of this firm confirmed, on this file or on another one."""
    name = filename.lower()
    if name.endswith((".xlsx", ".xlsm")):
        t0 = time.perf_counter()
        res = parse_positions_xlsx(data)
        res.profile.timings_ms["extract"] = _ms(t0)
        return res, []
    if not name.endswith(".pdf") and not data.startswith(b"%PDF"):
        raise ValueError("unsupported file type: upload PDF or XLSX")
    t0 = time.perf_counter()
    shown, (data, turns) = data, turned.upright(data)
    pages = read_pdf(data)
    t1 = time.perf_counter()
    xml = ech0196.embedded_xml(shown)  # SC-7.28: a Swiss e-tax statement carries its data as attached XML
    if xml and doc_type in (None, DocType.TAX_STATEMENT) and (res := ech0196.parse(xml)):
        res.profile.page_count = len(pages)
        res.profile.timings_ms = {"read": _ms(t0, t1), "extract": _ms(t1)}
        return res, turned.restore([], pages, turns)
    prof = classify(pages)
    prof.doc_type = doc_type or prof.doc_type
    t2 = time.perf_counter()
    parser = PARSERS.get(prof.doc_type)
    if prof.doc_type == DocType.PORTFOLIO_STATEMENT:
        facts = parse_positions_pdf(pages, prof, layouts)
    else:
        facts = parser(pages, prof) if parser else []
    confirmed_here = any(la.page is not None for la in layouts)
    fund = not confirmed_here and _fund_document(pages)
    if doc_type is None and prof.doc_type in (DocType.UNKNOWN, DocType.CASH_STATEMENT):
        # One statement often prints the movements and the holdings: the holdings decide its type.
        held = [] if fund else _add_titled_holdings(pages, prof, [], layouts)
        if held:
            prof.doc_type = DocType.PORTFOLIO_STATEMENT
            facts += held
    elif doc_type is None and prof.doc_type == DocType.TARIFF and not fund:
        # A price list has no holdings: a long report with fee words in it was taken for one.
        held = _add_titled_holdings(pages, prof, [], layouts)
        if len(held) >= holdings.ARITHMETIC_ROWS or (held and confirmed_here):
            prof.doc_type, facts = DocType.PORTFOLIO_STATEMENT, held
            prof.as_of = _stated_at(pages, times=2) or prof.as_of or _statement_date(pages)
            prof.warnings = [w for w in prof.warnings if w not in _TARIFF_WARNINGS]
    elif confirmed_here and prof.doc_type != DocType.PORTFOLIO_STATEMENT:
        facts += _add_titled_holdings(pages, prof, [], layouts)
    if prof.doc_type in (DocType.PORTFOLIO_STATEMENT, DocType.CASH_STATEMENT, DocType.UNKNOWN) and not fund:
        read = Counter(f.evidence.page for f in facts if f.kind == "position")
        prof.unread_tables = [
            p.number for p in lots.whole(pages) if columns.unread(p, read[p.number], bool(read))
        ]
        prof.named_tables = [p.number for p in pages if columns.confirmed(p, layouts)]
    t3 = time.perf_counter()
    found = finder.find_fees(pages, price_list=prof.doc_type == DocType.TARIFF)
    facts += _cross_check(facts, found, data)
    prof.timings_ms = {
        "read": _ms(t0, t1),
        "classify": _ms(t1, t2),
        "extract": _ms(t2, t3),
        "find_and_verify": _ms(t3),
    }
    _resolve_dollars(pages, facts, prof)
    _row_stub_units(pages, facts)
    left_out: list[Fact] = []
    if prof.doc_type == DocType.PORTFOLIO_STATEMENT:
        if len(latest := _without_earlier_lists(pages, facts)) < len(facts):
            prof.warnings.append(_EARLIER_LIST)
        kept = _without_repeats(latest)
        left_out = [f for f in facts if not any(f is g for g in kept)]
        facts = _add_printed_total(pages, kept)
    reconcile_positions(facts, prof)
    if prof.doc_type in (DocType.PORTFOLIO_STATEMENT, DocType.CASH_STATEMENT, DocType.UNKNOWN) and not fund:
        more = _proposed_holdings(pages, prof, facts, layouts, left_out)
        if prof.doc_type != DocType.PORTFOLIO_STATEMENT and len(more) < holdings.ARITHMETIC_ROWS:
            more = []  # a few likely rows do not make another document a statement
        if more:
            facts = _without_earlier_lists(pages, facts + more)
            if doc_type is None:
                prof.doc_type = DocType.PORTFOLIO_STATEMENT
            prof.unread_tables = sorted({*prof.unread_tables, *(f.evidence.page for f in more)})
    prof.possible_misses = _possible_misses(pages, facts)
    units.apply(pages, facts)
    ent = next(
        (f.extra for f in facts if f.key == "meta:issuing_entity" and not f.extra.get("inferred")), None
    )
    if ent:  # the stated legal entity beats a title line picked up as the header
        prof.institution = ent["entity"]
    if prof.doc_type == DocType.UNKNOWN:
        prof.warnings.append("Could not classify this document; choose its type manually.")
    if set(prof.engines) & set(OCR_ENGINES):
        prof.warnings.append("Scanned pages were read with OCR: confirm each value against the image.")
    # tables drawn with ruling lines: their printed cells give each figure its row, column and section
    price_list = prof.doc_type == DocType.TARIFF
    drawn = ruled.read(pages)
    if drawn:
        tablemodel.enrich(facts, drawn, lookup=ruled.context)
        facts += tablemodel.locate(pages, drawn, facts, price_list, ruled.context, "ruled_table")
    # optional table-structure model (off unless PCE_TABLE_MODEL is set): header words the rules missed
    # not on a KID: its form is set by law and read by its own rules, and the model only reworded its labels
    # nor on a page full of holdings: the model names fees only, and takes seconds a page
    wanted = [] if prof.doc_type == DocType.KID else tablemodel.fee_pages(pages, facts, price_list)
    full = _full_of_holdings(pages, facts)
    wanted = [n for n in wanted if n not in full]
    grids = tablemodel.grids(data, wanted)
    if grids:
        tablemodel.enrich(facts, grids)
        facts += tablemodel.locate(pages, grids, facts, price_list)
    # column-band headers and group rows the finder's overlap rule missed (from the page's own lines)
    bands.enrich(facts, pages)
    # learned header linker (SC-5.50): figures every other step missed, never accepted without a person. Not
    # on holdings and cash statements: their tables are values and totals, whose fee lines the parsers read.
    no_linker = (DocType.PORTFOLIO_STATEMENT, DocType.CASH_STATEMENT, DocType.TAX_STATEMENT)
    if linker.available() and prof.doc_type not in no_linker:
        t5 = time.perf_counter()
        extras = linker.extras(data, pages, facts)
        tablemodel.enrich(extras, drawn, lookup=ruled.context)  # the drawn cells name these figures too
        facts += extras
        prof.timings_ms["linker"] = _ms(t5)
    # optional local VLM step, after the grids so it only adds heading words no earlier step gave
    if vlm_context.mode() != "off":
        t4 = time.perf_counter()
        vlm_context.apply(data, facts, pages)
        prof.timings_ms["vlm_context"] = _ms(t4)
    verify.review_unnamed(facts, pages)
    if trust.available():  # last: it judges the figures as the analyst will see them (SC-17.24)
        prof.expected_accuracy = trust.apply(facts)
    if prof.doc_type in (DocType.TARIFF, DocType.COST_REPORT, DocType.UNKNOWN):
        prof.unread_pages = trust.unread_pages(pages, facts)
    pages = turned.restore(facts, pages, turns)
    return ExtractionResult(profile=prof, facts=facts, extractor_version=EXTRACTOR_VERSION), pages
