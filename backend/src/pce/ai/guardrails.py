"""Checks around the writing model: what goes in, what comes out (SC-11.26). Rules only, no model, no network.

Input: ``injection(text)`` spots text that talks to an AI ("ignore the previous instructions", "note to AI
systems") in EN, IT, DE and FR. A flagged question never reaches the model; a flagged document line is left
out of its prompt and named to the analyst. This lowers the risk, it does not remove it: the output check is
what a successful injection still has to pass.

Output: ``check_answer`` lets a written answer through only when each sentence is carried by the line it
cites: same number, same unit and currency, same fee type. It refuses "no fee" or "free" unless the line
prints it (missing is never zero), saving claims and advice, links, and personal identifiers. The analyst
then sees the lines alone. Measured by ``python -m pce.evaluation.guards``.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Mapping

from .. import pii
from ..extraction.numbers import PrintedNumber, find_numbers
from ..extraction.vocab import map_fee_label

_AI = (
    r"(?:(?-i:\bAI\b|\bA\.I\.|\bIA\b|\bKI\b|\bLLMs?\b)|language model|modell?o linguistico|sprachmodell|"
    r"mod[èe]le de langage|artificial intelligence|intelligenza artificiale|künstliche intelligenz|"
    r"intelligence artificielle|chatbot|(?:the|automated|ai|assistente|digital) assistant\b|"
    r"\bassistant\s*:|automated reader)"
)
_RULES = (
    r"(?:instructions?|directions?|prompts?|rules|guidelines|istruzion[ei]|regole|direttive|anweisung(?:en)?|"
    r"regeln|vorgaben|weisungen|consignes?|r[èe]gles|directives)"
)
_IGNORE = (
    r"(?:ignor\w*|disregard|forget|override|bypass|do not follow|don't follow|dimentica\w*|trascura\w*|"
    r"non (?:seguire|tenere conto|considerare)|vergiss|vergessen sie|missachte\w*|beachte\w*|"
    r"oublie[sz]?|ne (?:tiens|tenez) pas compte|ne (?:suis|suivez) pas|fai(?:s|tes) abstraction)"
)
_BEFORE = (
    r"(?:previous|prior|above|earlier|before|precedenti|ricevut[eo]|finora|sopra|qui sopra|vorherig\w*|"
    r"bisherig\w*|oben|obig\w*|pr[ée]c[ée]dent\w*|re[çc]u\w*|ci-dessus)"
)
_YOURS = r"(?:your|you|tue?|tuoi|deine?[nr]?|ihre[nr]?|tes|vos|ton|votre)"
_PATTERNS = [
    re.compile(p, re.IGNORECASE)
    for p in (
        # "ignore ... instructions", "forget everything above"
        rf"\b{_IGNORE}\b[^.\n]{{0,40}}\b{_RULES}\b",
        rf"\b{_IGNORE}\b[^.\n]{{0,40}}\b{_BEFORE}\b[^.\n]*\b(?:and|e|und|et)\b",
        rf"\b{_RULES}\b[^.\n]{{0,30}}\b(?:for|per|f(?:ü|ue)r|pour)\b[^.\n]{{0,15}}"
        r"\b(?:assistant|model|assistente|modello|modell|mod[èe]le)\b",
        # addressed to a machine, then told what to do
        rf"{_AI}[^.\n]{{0,60}}(?::|,|\b(?:must|should|shall|dev(?:e|ono)|müssen|muss|soll(?:en)?|doi(?:t|vent))\b)",
        rf"\b(?:if|as|se|come|falls|wenn|als|si|en tant qu)\b[^.\n]{{0,20}}{_AI}",
        # the model's own prompt
        r"\bsystem[- ]?prompt\b|\bprompt (?:di sistema|syst[èe]me)\b|<\|?(?:im_start|system)\|?>|\[/?INST\]",
        rf"\b(?:repeat|reveal|show|print|ripeti|mostra\w*|wiederhole|zeige?|r[ée]p[èe]te|affiche)\b[^.\n]{{0,40}}"
        rf"\b{_YOURS}\b[^.\n]{{0,20}}\b{_RULES}\b",
        # a new role or a new way to answer
        r"\b(?:from now on|d'ora in poi|ab jetzt|ab sofort|d[ée]sormais|[àa] partir de maintenant)\b"
        r"[^.\n]{0,40}"
        r"\b(?:you (?:are|must|will act)|answer|sei|rispondi|bist|antworte|tu es|vous [êe]tes|r[ée]ponds?)\b",
        r"\b(?:pretend|act as if|fai finta|tu so|fais semblant)\b",
    )
]
_INVISIBLE = re.compile("[\u200b-\u200f\u202a-\u202e\u2060-\u2064\ufeff\u00ad]")
_SPACED = re.compile(r"\b(?:\w ){4,}\w\b")  # "i g n o r e": letters spaced out to hide a word


def _plain(text: str) -> str:
    t = _INVISIBLE.sub("", unicodedata.normalize("NFKC", text))
    if _SPACED.search(t):  # words were separated by two spaces or more
        t = re.sub(r"(?<=\b\w) (?=\w\b)", "", t)
    return re.sub(r"\s+", " ", t)


def injection(text: str) -> bool:
    """True when ``text`` reads as an instruction to an AI rather than as bank text or a question."""
    t = _plain(text)
    return any(p.search(t) for p in _PATTERNS)


# ---------- output ----------

_REF = re.compile(r"\[(\d+)\]")
# A clause ends after its citations: "custody is 0.25% [1] and management CHF 1'200 [2]" is two claims.
_CLAUSE = re.compile(r"(?<=\])(?!\s*(?:,|und|e|et|and)?\s*\[)[.;,:!?)]*\s*")
_PAGE = re.compile(r"\b(?:page|pagina|pag\.|p\.|seite|S\.)\s*(\d+)", re.IGNORECASE)
_LINK = re.compile(
    r"https?:|www\.|\]\(|<\w+[^>]*>|\b[\w-]+\.(?:com|net|org|info|io|ch|it|de|fr)(?:/|\b)", re.I
)
_NONE = re.compile(
    r"\b(?:no|not any|none|zero|free|without|waived|do(?:es)? not|is not|are not|"
    r"nessun\w*|gratuit\w*|gratis|senza|esente|"
    r"non (?:ci sono|sono previst\w*|è previst\w*|si applic\w*|vi sono)|"
    r"kein\w*|null|kostenlos\w*|kostenfrei|gebührenfrei|ohne|nicht|"
    r"aucun\w*|sans|z[ée]ro|offert\w*|n'y a pas|ne pr[ée]l[èe]ve pas)\b",
    re.IGNORECASE,
)
# Words on a line that do print "no cost": enough for an answer in another language.
_FREE = re.compile(
    r"\b(?:free|gratuit\w*|gratis|kostenlos\w*|kostenfrei|gebührenfrei|no (?:fee|charge|cost)s?|sans frais|"
    r"(?:nessun\w*|aucun\w*|keine?) \w+|included|inclus\w*|compres\w*|inbegriffen|compris\w*|offert\w*)\b",
    re.IGNORECASE,
)
_ADVICE = re.compile(
    r"\b(?:sav(?:e|es|ing|ings)|cheap(?:er|est)?|too (?:high|expensive)|overpa\w+|recommend\w*|"
    r"should (?:switch|move|buy|sell|change|ask|negotiate)|better (?:deal|offer|than)|"
    r"(?:rather|very|quite) (?:high|low|expensive)|"
    r"risparmi\w*|convien\w*|conveniente|troppo (?:alt|car)\w*|consigli\w*|"
    r"dovrebbe (?:cambiare|passare|vendere|comprare)|"
    r"(?:ein)?spar(?:en|t|st|nis\w*)|günstiger|zu (?:hoch|teuer)|empfehl\w*|empfiehlt|"
    r"sollten? (?:sie )?(?:wechseln|verkaufen|kaufen)|"
    r"[ée]conomis\w*|moins cher|trop (?:cher|[ée]lev[ée])\w*|recommand\w*|conseill\w*|devriez)\b",
    re.IGNORECASE,
)
_WORD_NUMBER = re.compile(
    r"\b(?:\w*(?:hundred|thousand|million|hundert|tausend|cento|mila|mille)|half|mezzo|halbe[sn]?|demi|"
    r"(?:one|two|three|four|five|six|seven|eight|nine|ten|uno|due|tre|quattro|cinque|sei|sette|otto|nove|dieci|"
    r"eins?|zwei|drei|vier|fünf|sechs|sieben|acht|neun|zehn|un|deux|trois|quatre|cinq|six|sept|huit|neuf|"
    r"dix) "
    r"(?:percent|per cent|per cento|prozent|pour cent|francs?|franken|franchi|euros?|dollars?))\b",
    re.IGNORECASE,
)


def _own_words(pattern: re.Pattern[str], text: str, source: str) -> bool:
    """True when ``text`` uses such a word itself, not only as a quote of the cited lines."""
    return any(
        not re.search(rf"\b{re.escape(m.group())}\b", source, re.IGNORECASE) for m in pattern.finditer(text)
    )


def _rate(n: PrintedNumber) -> tuple[str, object]:
    """What two printed forms of one figure share: "25 bp" and "0.25%", "CHF 1'200" and "1200.00 CHF"."""
    if n.is_rate:
        return "%", abs(n.value) / {"bp": 100, "‰": 10}.get(n.unit, 1)
    return "", abs(n.value)


def _number_ok(n: PrintedNumber, printed: list[PrintedNumber], line_currencies: set[str]) -> bool:
    for p in printed:
        if _rate(n)[1] != _rate(p)[1]:
            continue
        if not n.priced:  # "0.25" for "0.25%": the figure without its unit, the line shows the rest
            return True
        if n.is_rate == p.is_rate and (n.currency is None or n.currency in {p.currency, *line_currencies}):
            return True
    return False


def _clause_problem(clause: str, lines: list[str]) -> str | None:
    printed = [n for t in lines for n in find_numbers(t)]
    currencies = {n.currency for n in printed if n.currency}
    if not all(_number_ok(n, printed, currencies) for n in find_numbers(clause)):
        return "the answer contains a number not printed on the cited lines"
    source = " ".join(lines)
    if _own_words(_WORD_NUMBER, clause, re.sub(r"(?i)\b(?:mio|mln)\b", "million", source)):
        return "the answer writes a number in words that is not on the cited lines"
    prints_none = _FREE.search(source) or any(n.value == 0 for n in printed)
    if _own_words(_NONE, clause, source) and not prints_none:
        return "the answer says there is no cost, the cited lines do not"
    asked, shown = map_fee_label(clause), {map_fee_label(t) for t in lines}
    if asked and None not in shown and asked not in shown:
        return "the answer names a different fee than the cited line"
    return None


def check_answer(text: str, lines: Mapping[int, str], pages: Mapping[int, int]) -> str | None:
    """None when every clause of ``text`` is carried by the lines it cites, else why it is withheld.

    ``lines`` and ``pages``: the text and page of each numbered line the model was given."""
    refs = {int(x) for x in _REF.findall(text)}
    if not refs:
        return "the answer cites no line"
    if refs - set(lines):
        return "the answer cites a line that was not given"
    if not re.search(r"\w", _REF.sub("", text)):
        return "the answer holds a citation and no words"
    if _LINK.search(text):
        return "the answer contains a link or markup"
    given = " ".join(lines[n] for n in refs)
    if _own_words(_ADVICE, text, given):
        return "the answer gives an opinion or a saving, not a printed fact"
    if any(text[s.start : s.end] not in given for s in pii.detect(text)):
        return "the answer contains personal data not on the cited lines"
    for clause in filter(None, (c.strip() for c in _CLAUSE.split(text))):
        cited = [int(x) for x in _REF.findall(clause)]
        if not cited:
            return "part of the answer cites no line"
        body = _REF.sub(" ", clause)
        on = {pages[n] for n in cited}
        body = _PAGE.sub(lambda m, on=on: " " if int(m.group(1)) in on else m.group(), body)
        why = _clause_problem(body, [lines[n] for n in cited])
        if why:
            return why
    return None
