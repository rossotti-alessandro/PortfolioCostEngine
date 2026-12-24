"""Printed numbers to ``Decimal``: one parser for every reader (text layer, OCR, VLM) (SC-5.8).

Swiss, German, Italian, French and English documents print the same amount as
``1'250.50``, ``1.250,50``, ``1 250,50`` or ``1,250.50``; rates as ``0,85 %``, ``25 bp``;
negatives as ``(3.28)``, ``-3.28`` or ``3.28-``. Getting this wrong silently changes a fee by
a factor of 1000, so the rules are explicit and unit-tested, and the parser refuses (returns
``None``) rather than guesses when a token is ambiguous.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

CURRENCY_WORDS = {
    "CHF": "CHF", "EUR": "EUR", "USD": "USD", "GBP": "GBP", "JPY": "JPY", "SGD": "SGD",
    "EURO": "EUR", "EUROS": "EUR", "€": "EUR", "$": "USD", "£": "GBP", "FR.": "CHF", "SFR.": "CHF",
    # local signs printed after the amount: Polish złoty, Czech koruna
    "ZŁ": "PLN", "KČ": "CZK",
}  # fmt: skip
# ISO codes a price list quotes per market. Read in capitals only: "try", "cad" and "all" are words.
ISO_CODES = (
    "CAD", "AUD", "NZD", "HKD", "DKK", "SEK", "NOK", "PLN", "CZK", "HUF", "RON", "ZAR", "TRY", "ILS",
    "MXN", "BRL", "CNY", "CNH", "INR", "KRW", "THB", "AED", "SAR",
)  # fmt: skip
_CCY = rf"(?:Euros?|CHF|EUR|USD|GBP|JPY|SGD|€|\$|£|S?Fr\.|zł|Kč\b|(?-i:{'|'.join(ISO_CODES)})\b|kr\.|\bkr\b)"
CCY = _CCY  # for readers that look for a unit printed apart from its number
_DIGITS = (
    r"\d{1,3}(?:\.\d{3})+,\d+"  # 1.250,50
    r"|\d{1,3}(?:,\d{3})+\.\d+"  # 1,250.50
    r"|\d{1,3}(?:['’‘ʼ   ]\d{3})+(?!\d)(?:[.,]\d+)?"  # 1'250.50  1 250,50, not "31 2016"
    r"|\d{1,3}(?:[.,]\d{3})+(?![.,]?\d)"  # 1.250 or 1,250 (thousands, ambiguous: see _to_decimal)
    r"|\d+(?:[.,]\d+)?"  # 0.85  0,85  220
)
# The basis point written out: "12 basis points", "25 Basispunkte", "10 points de base", "15 punti base".
_BP_WORDS = r"(?:basis\s?points?|Basispunkte?n?|points?\s?de\s?base|punt[oi]\s?base)\b"
# The per mille written out ("2 per mille", "1,5 Promille") and money counted in cents ("3 centesimi ogni
# 100 Euro", "5 cents", "50 Rappen"): units like "‰" and a currency, in words.
_PM_WORDS = r"(?:per\s?mille|pro\s?mille|promille|pour\s?mille)\b"
_CENT_WORDS = r"(?:cent(?:s|esimi|imes)?|rappen)\b"
TOKEN = re.compile(
    rf"(?P<pre>{_CCY}\s?)?(?P<neg>[-−–]\s?|\()?(?P<num>{_DIGITS})(?P<close>\))?"
    rf"(?P<post>\s?(?:%|‰|bps?\b|bp\b|pb\b|Bp\b|{_BP_WORDS}|{_PM_WORDS}|{_CCY})|\s{_CENT_WORDS}"
    rf"|\.[-–]|,[-–]|-(?!\s*\d))?",
    re.I,
)


# "400/750 kr.", "2.000/3.000 EUR": two amounts whose one currency is printed after the second. A date's day
# and month ("31/12 EUR 100") or a currency that belongs to a next number is no such pair.
_PAIR_AFTER = re.compile(
    r"(?<![\w./])(?!\d{1,2}/\d{1,2}\s?(?!\d))(?!\d{1,4}/(?:19|20)\d\d\b)"
    rf"(?P<a>{_DIGITS})/(?P<b>{_DIGITS})\s?(?P<ccy>{_CCY})(?!\s?\d)",
    re.I,
)
# "5 zł/1 EUR": the slash between two amounts that print a currency each
_PRICED_BEFORE = re.compile(rf"\d\s?{_CCY}\s?/$", re.I)
_PRICED_AFTER = re.compile(rf"/\s?(?:{_DIGITS})\s?{_CCY}", re.I)
# "(min.57,90 USD)": the point ends the short word, the number starts after it
_LIMIT_WORD = re.compile(r"(?<![^\W\d_])(?:min|max|mind|maks|mín|máx)\.$", re.I)


_KRONE = re.compile(r"\bkr\b", re.I)


@dataclass(frozen=True)
class PrintedNumber:
    text: str  # as printed, including currency and unit
    value: Decimal  # signed; a rate keeps its printed scale (0.85 for "0.85 %")
    unit: str  # "%" | "‰" | "bp" | "ct" (cents of the currency) | "" (plain number or amount)
    currency: str | None
    start: int  # span inside the source string
    end: int

    @property
    def is_rate(self) -> bool:
        return self.unit in ("%", "‰", "bp")

    @property
    def formatted(self) -> bool:
        """Printed with a decimal or thousands separator, or with a currency: looks like money."""
        return bool(re.search(r"[.,'’‘ʼ   ]\d", self.text)) or self.priced

    @property
    def priced(self) -> bool:
        """Printed with a unit or a currency. "kr. 554" is money whose currency (DKK, SEK or NOK) the
        number alone does not say: ``currency`` stays None."""
        return bool(self.unit) or self.currency is not None or bool(_KRONE.search(self.text))


def _to_decimal(num: str, is_rate: bool) -> Decimal | None:
    s = re.sub(r"['’‘ʼ   ]", "", num)
    if "," in s and "." in s:  # the last separator is the decimal one
        dec = "," if s.rfind(",") > s.rfind(".") else "."
        s = s.replace("." if dec == "," else ",", "").replace(",", ".")
    elif "," in s or "." in s:
        sep = "," if "," in s else "."
        parts = s.split(sep)
        if len(parts) > 2:  # 1.250.000 / 1,250,000: thousands only
            if any(len(p) != 3 for p in parts[1:]):
                return None
            s = "".join(parts)
        elif len(parts[1]) == 3 and not is_rate and parts[0] != "0":
            # "1,250" / "1.250": thousands in most documents here; a 3-decimal amount is rare.
            # Rates keep the decimal reading (0.125 %, 1,250 %).
            s = "".join(parts)
        else:
            s = s.replace(",", ".")
    try:
        return Decimal(s)
    except InvalidOperation:
        return None


def in_percent(value: Decimal, unit: str) -> Decimal:
    """A printed rate in percent: 0.45 per mille is 0.045, 25 bp are 0.25. Other figures stay as they are."""
    if unit not in ("‰", "bp"):
        return value
    return Decimal(format((value / (10 if unit == "‰" else 100)).normalize(), "f"))


def find_numbers(text: str) -> list[PrintedNumber]:
    """Every number printed in ``text`` with its unit and currency. Dates, ISIN digits and
    numbers glued to letters (``2a``, ``A1``) are not returned."""
    out: list[PrintedNumber] = []
    iso = [x.span() for x in re.finditer(r"\b\d{4}-\d\d-\d\d\b", text or "")]
    after_pair = {m.start(k): m for m in _PAIR_AFTER.finditer(text or "") for k in ("a", "b")}
    paired = False  # the number before was "CHF 120" of "CHF 120/180"
    for m in TOKEN.finditer(text or ""):
        start, end = m.start(), m.end()
        before = text[max(0, start - 1) : start]
        after = text[end : end + 1]
        if any(a <= m.start("num") < b for a, b in iso):
            continue  # part of an ISO date 2026-09-30
        # "CHF 120/180": two amounts of one currency (home/abroad, online/desk), no date and no fraction
        other = out[-1].currency if out and before == "/" and out[-1].end == start - 1 and paired else None
        paired = False
        pair_of = after_pair.get(m.start("num"))
        money = (m.group("post") or "").strip()[:1] not in ("", "%", "‰", ".", ",", "-", "–")
        own = money and (
            (before == "/" and _PRICED_BEFORE.search(text[:start])) or _LIMIT_WORD.search(text[:start])
        )
        if (
            before
            and (before.isalnum() or before in "./")
            and not (m.group("pre") or other or pair_of or own)
        ):
            # "100,00 EUR /1,00 %": the slash parts an amount from its rate, it is no date or fraction
            pair = before == "/" and (m.group("post") or "").strip() == "%"
            if not pair or text[max(0, start - 2) : start - 1].isdigit():
                continue  # inside a word, an ISIN, a date or a fraction
        if after and after.isalpha() and not m.group("post"):
            continue  # 3a, 10x, 2nd
        if re.match(r"[./]\d", text[end : end + 2]) and not (
            pair_of or (money and _PRICED_AFTER.match(text[end:]))
        ):
            if not (
                m.group("pre") and after == "/" and re.match(r"/(?!(?:19|20)\d\d\b)\d+(?![\d./])", text[end:])
            ):
                continue  # first part of a date: 31.12.2025, 31/12, 2026-09-30
            paired = True
        post = (m.group("post") or "").strip()
        unit = (
            "%"
            if post == "%"
            else "‰"
            if post == "‰" or re.fullmatch(_PM_WORDS, post, re.I)
            else "ct"
            if re.fullmatch(_CENT_WORDS, post, re.I)
            else "bp"
            if post.lower() in ("bp", "bps", "pb") or re.fullmatch(_BP_WORDS, post, re.I)
            else ""
        )
        ccy_raw = (m.group("pre") or "").strip() or (
            post if unit == "" and not re.fullmatch(r"[.,]?[-–]", post) else ""
        )
        currency = CURRENCY_WORDS.get(ccy_raw.upper()) if ccy_raw else None
        if ccy_raw in ISO_CODES:
            currency = ccy_raw
        currency = currency or other
        if pair_of and not ccy_raw:
            shared = pair_of.group("ccy")
            currency = CURRENCY_WORDS.get(shared.upper()) or (shared if shared in ISO_CODES else None)
        if ccy_raw and currency is None and ccy_raw in ("€", "$", "£"):
            currency = CURRENCY_WORDS[ccy_raw]
        value = _to_decimal(m.group("num"), bool(unit))
        if value is None:
            continue
        neg = m.group("neg") or ""
        if neg and neg != "(" and re.search(r"\d\s*$", text[max(0, start - 3) : start]):
            neg = ""  # the dash of a range "0.5 – 1.0", not a minus sign
            start = m.start("num")
        if (neg.strip() in ("-", "−", "–")) or (neg == "(" and m.group("close")) or post == "-":
            value = -value
        elif neg == "(" and not m.group("close"):
            start += 1  # an opening bracket of a phrase, not a negative
        shown = text[start:end].strip()
        if pair_of and not ccy_raw:
            shown = f"{shown} {pair_of.group('ccy')}"  # both amounts are money, also in kroner
        out.append(PrintedNumber(shown, value, unit, currency, start, end))
    return out
