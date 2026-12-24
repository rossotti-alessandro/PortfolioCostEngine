"""Local detector for structured personal identifiers in extracted document text (SC-11.3).

Rules only, no model and no network: IBAN, Swiss AHV/AVS number and payment card (check digits
via python-stdnum), email, phone, and account/client numbers that sit next to a label. Check
digits are enforced so random digit runs are not flagged. Names, addresses and birth dates come from
the optional local model in ``pce.pii_names`` (SC-11.9); ``redact`` combines both and is the one call to
make before any text leaves the app. ISINs are never flagged: public lookups depend on them (ADR 0004).

A ``Span`` holds offsets, never the matched text, so spans can be logged safely.
"""

from __future__ import annotations

import re
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict
from stdnum import iban, luhn
from stdnum.ch import ssn
from stdnum.it import codicefiscale

from pce.errors import PceError
from pce.finance.isin import is_valid_isin

Kind = Literal["iban", "ahv", "tax_id", "card", "account", "phone", "email", "name", "address", "birth_date"]


class Span(BaseModel):
    """One detected identifier: character offsets into the scanned text and the rule that fired."""

    model_config = ConfigDict(frozen=True)

    kind: Kind
    start: int
    end: int


# A space or one line break between groups: narrow PDF columns wrap an IBAN onto the next line.
_IBAN = re.compile(r"\b[A-Z]{2}\d{2}(?:[ \n]?[A-Z0-9]{4}){2,7}(?:[ \n]?[A-Z0-9]{1,3})?\b")
# After the label, a failed check digit is an OCR misread (0/O, 1/l, 5/S), not a random number: hide it.
_IBAN_LABELLED = re.compile(
    r"\bIBAN(?: [a-zà-ÿ]{2,12}(?: [A-Z]?[a-zà-ÿ]{2,12})?)?\s*:?\s*"
    r"([A-Z]{2}[0-9A-Z]{2}(?:[ \n]?[A-Za-z0-9]{4}){2,7}(?:[ \n]?[A-Za-z0-9]{1,3})?)\b"
)
_AHV = re.compile(r"\b756[.\s]?\d{4}[.\s]?\d{4}[.\s]?\d{2}\b")
_CARD = re.compile(r"\b[2-6]\d{3}(?:[ -]?\d{4}){2,3}(?:[ -]?\d{1,3})?\b")
_YEARS = re.compile(r"(?:(?:19|20)\d\d\s?){3,}(?:\d{1,3})?")  # performance tables: "2017 2018 2019 2020"
_EMAIL = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_PHONE_INTL = re.compile(r"(?<![\w+])(?:\+|00)[1-9]\d{0,2}(?:[\s./-]?\(0\))?(?:[\s./-]?\d{1,4}){2,6}\b")
# Swiss national format without a label ("091 123 45 67"): the 3-3-2-2 grouping is not used for amounts.
_PHONE_CH = re.compile(r"(?<![\d'.,])0[1-9]\d \d{3} \d{2} \d{2}(?![\d'.,])")
_PHONE_LABELLED = re.compile(
    r"\b(?:tel|telefono|telefon|phone|t[ée]l[ée]phone|t[ée]l|fax|mobile|cell|natel|cellulare)"
    r"(?:nummer| ?number| ?no)?\.?\s*:?\s*"
    r"(0\d{1,3}(?:[\s./-]?\d{2,4}){2,4}|\(\d{3}\) ?\d{3}-\d{4})\b",
    re.IGNORECASE,
)
_TAX_IT = re.compile(r"\b[A-Z]{6}\d{2}[A-Z]\d{2}[A-Z]\d{3}[A-Z]\b")  # codice fiscale, check letter verified
_TAX_LABELLED = re.compile(
    r"\b(?:codice fiscale|cod\. fisc\.|steuer-?id(?:entifikationsnummer)?|ssn|social security number|"
    r"num[ée]ro (?:de s[ée]curit[ée] sociale|fiscal))\s*:?\s*([A-Z\d][A-Z\d /-]{6,18}[A-Z\d])\b",
    re.IGNORECASE,
)
# Named as a card: hidden even if the check digit fails (a misread digit, a 15-digit card).
_CARD_LABELLED = re.compile(
    r"\b(?:carta(?: di credito)?|kreditkarte|carte(?: de cr[ée]dit)?|credit card)[^\d\n]{0,20}"
    r"(\d{4}(?:[ -]?\d{3,6}){2,3})\b",
    re.IGNORECASE,
)
# Label words that name an identifier, in IT/DE/FR/EN. The number must follow the label
# directly, so "Portfolio value: 1'234" is not an account; dates, periods and amounts are excluded below.
_BASE = (
    r"(?:dossier|conto|deposito) titoli|"
    r"konto|conto|account|acct|compte|depot|deposito|dossier|rapporto|relazione|relationship|"
    r"portfolio|portafoglio|portefeuille|client|cliente|kunde|kunden|customer|mandat[eo]?|stamm"
)
_NUMWORD = r"(?:-?\s?(?:nr|no|n°|n|num|number|nummer|numero|num[ée]ro|id)\.?)"
_ACCOUNT = re.compile(
    rf"\b(?:(?:{_BASE})(?:{_NUMWORD})?\s*[:#]?|(?:{_BASE}){_NUMWORD}|(?:{_NUMWORD})\s*(?:de\s+)?(?:{_BASE}))"
    r"\s*([A-Z]{0,4}-?\d[\d./-]{3,30}\d)",
    re.IGNORECASE,
)
# Labelled numbers that are really dates, periods or amounts ("Konto 31.12.2025", "Portfolio 2025-2026").
_NOT_ID = re.compile(r"\d{1,2}\.\d{1,2}\.\d{2,4}|(?:19|20)\d\d[-/](?:19|20)?\d\d|\d+[.,]\d{2}")
_COMPOUND_ACCOUNT = re.compile(
    r"\b(?:kontonummer|kontonr|depotnummer|stammnummer|kundennummer|codice\s+cliente)\s*:?\s*"
    r"([A-Z]{0,4}-?\d[\d./-]{3,30}\d)",
    re.IGNORECASE,
)

# Earlier kinds win when spans overlap.
_PRIORITY: dict[str, int] = {
    "iban": 0,
    "ahv": 1,
    "tax_id": 2,
    "card": 3,
    "account": 4,
    "phone": 5,
    "email": 6,
}
_MODEL_PRIORITY = {"name": 7, "address": 8, "birth_date": 9}


def _ibans(text: str) -> list[Span]:
    spans = []
    for m in _IBAN.finditer(text):
        raw = m.group()
        # The pattern can swallow a following word ("... 5295 7 CHF"); drop trailing groups until valid.
        while raw and not iban.is_valid(raw.replace("\n", " ")):
            raw = re.split(r"\s(?=\S*$)", raw)[0] if re.search(r"\s", raw) else ""
        if raw:
            spans.append(Span(kind="iban", start=m.start(), end=m.start() + len(raw)))
    for m in _IBAN_LABELLED.finditer(text):
        if 15 <= len(re.sub(r"\s", "", m.group(1))) <= 34:
            spans.append(Span(kind="iban", start=m.start(1), end=m.end(1)))
    return spans


def _digits(s: str) -> int:
    return sum(c.isdigit() for c in s)


def _repeats(text: str, found: list[Span]) -> list[Span]:
    """Every other place the same value appears: a statement repeats the account number in page headers
    without its label."""
    out = []
    for value, kind in {text[s.start : s.end]: s.kind for s in found if s.end - s.start >= 6}.items():
        for m in re.finditer(rf"(?<![\w.-]){re.escape(value)}(?![\w-]|\.\w)", text):
            out.append(Span(kind=kind, start=m.start(), end=m.end()))
    return out


def detect(text: str) -> list[Span]:
    """Return non-overlapping identifier spans in ``text``, ordered by position."""
    found = _ibans(text)
    found += [
        Span(kind="ahv", start=m.start(), end=m.end()) for m in _AHV.finditer(text) if ssn.is_valid(m.group())
    ]
    found += [
        Span(kind="card", start=m.start(), end=m.end())
        for m in _CARD.finditer(text)
        if 13 <= _digits(m.group()) <= 19
        and luhn.is_valid(re.sub(r"\D", "", m.group()))
        and not _YEARS.fullmatch(m.group())
    ]
    found += [
        Span(kind="tax_id", start=m.start(), end=m.end())
        for m in _TAX_IT.finditer(text)
        if codicefiscale.is_valid(m.group())
    ]
    found += [
        Span(kind="tax_id", start=m.start(1), end=m.end(1))
        for m in _TAX_LABELLED.finditer(text)
        if _digits(m.group(1)) >= 5
    ]
    found += [
        Span(kind="card", start=m.start(1), end=m.end(1))
        for m in _CARD_LABELLED.finditer(text)
        if not _YEARS.fullmatch(m.group(1))
    ]
    found += [Span(kind="email", start=m.start(), end=m.end()) for m in _EMAIL.finditer(text)]
    found += [
        Span(kind="phone", start=m.start(), end=m.end())
        for m in _PHONE_INTL.finditer(text)
        if 8 <= _digits(m.group()) <= 15
    ]
    found += [Span(kind="phone", start=m.start(1), end=m.end(1)) for m in _PHONE_LABELLED.finditer(text)]
    found += [Span(kind="phone", start=m.start(), end=m.end()) for m in _PHONE_CH.finditer(text)]
    for rx in (_ACCOUNT, _COMPOUND_ACCOUNT):
        found += [
            Span(kind="account", start=m.start(1), end=m.end(1))
            for m in rx.finditer(text)
            if _digits(m.group(1)) >= 5
            and not _NOT_ID.fullmatch(m.group(1))
            and not is_valid_isin(m.group(1).upper())
        ]
    found += _repeats(text, found)
    found.sort(key=lambda s: (s.start, _PRIORITY[s.kind], -(s.end - s.start)))
    kept: list[Span] = []
    for s in found:
        if kept and s.start < kept[-1].end:
            if _PRIORITY[s.kind] < _PRIORITY[kept[-1].kind]:
                kept[-1] = s
            continue
        kept.append(s)
    return kept


def mask(text: str, spans: list[Span]) -> str:
    """Replace each span with a stable token per distinct value: ``[IBAN_1]``, ``[EMAIL_2]``, ..."""
    tokens: dict[tuple[str, str], str] = {}
    counts: dict[str, int] = {}
    out, pos = [], 0
    for s in sorted(spans, key=lambda s: s.start):
        value = re.sub(r"[\s.\-/]", "", text[s.start : s.end]).upper()
        if (s.kind, value) not in tokens:
            counts[s.kind] = counts.get(s.kind, 0) + 1
            tokens[(s.kind, value)] = f"[{s.kind.upper()}_{counts[s.kind]}]"
        out += [text[pos : s.start], tokens[(s.kind, value)]]
        pos = s.end
    out.append(text[pos:])
    return "".join(out)


_BANK_KINDS = ("iban", "account")


def hide_bank_numbers(text: str) -> str:
    """Hide IBANs and account numbers but keep their last four characters ("•••• 2957").

    Used on the client report (Ale, 2026-11-27): the prospect's name stays, bank numbers go. The last four
    let the prospect recognise the account without the report carrying a usable number.
    """
    out, pos = [], 0
    for s in detect(text):
        if s.kind not in _BANK_KINDS:
            continue
        tail = re.sub(r"[^A-Za-z0-9]", "", text[s.start : s.end])[-4:]
        out += [text[pos : s.start], f"•••• {tail}"]
        pos = s.end
    out.append(text[pos:])
    return "".join(out)


class LeakError(PceError):
    """Masked text still holds an identifier the rules find: never send it."""


def names_available() -> bool:
    """True when the local name and address model is installed (extra ``pii`` plus downloaded weights)."""
    from pce import pii_names

    return pii_names.available()


def detect_all(text: str, propose: Any = None) -> list[Span]:
    """Rule identifiers plus, when the local model is available, names, addresses and birth dates.

    A model span overlapping a rule span is merged into it, so the model can widen a mask but never
    narrow or drop one the rules found."""
    spans = detect(text)
    if not propose and not names_available():
        return spans
    from pce import pii_names

    named = pii_names.detect(text, propose).spans
    spans = spans + [Span(kind=f.kind, start=f.start, end=f.end) for f in named]
    spans.sort(key=lambda s: (s.start, -(s.end - s.start)))
    kept: list[Span] = []
    for s in spans:
        if kept and s.start < kept[-1].end:
            last = kept[-1]
            kind = min(last.kind, s.kind, key=lambda k: {**_PRIORITY, **_MODEL_PRIORITY}[k])
            kept[-1] = Span(kind=kind, start=last.start, end=max(last.end, s.end))
            continue
        kept.append(s)
    return kept


def redact(text: str) -> str:
    """Mask every personal identifier this machine can find. Call before any text leaves the app.

    Amounts, rates, ISINs, valor numbers and ordinary dates stay visible. Without the local model only the
    rule identifiers are masked: check ``names_available()`` before sending text to an outside service.
    Raises ``LeakError`` if a rule identifier survives masking (a guard against a masking bug)."""
    out = mask(text, detect_all(text))
    if detect(out):
        raise LeakError("an identifier survived masking")
    return out
