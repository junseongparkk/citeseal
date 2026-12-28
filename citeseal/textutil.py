"""Deterministic text primitives used by the claim verifier.

Everything in this module is pure standard-library Python and side-effect free,
so verdicts are reproducible offline and cheap to test.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Iterable

# ---------------------------------------------------------------------------
# Normalisation and sentence splitting
# ---------------------------------------------------------------------------

_DASHES = {"\u2013": "-", "\u2014": "-", "\u2212": "-", "\u2010": "-", "\u2011": "-"}
_QUOTES = {"\u201c": '"', "\u201d": '"', "\u2018": "'", "\u2019": "'"}


def normalize_text(text: str) -> str:
    """Collapse whitespace and fold typographic dashes and quotes."""
    out = []
    for ch in text:
        if ch in _DASHES:
            out.append(_DASHES[ch])
        elif ch in _QUOTES:
            out.append(_QUOTES[ch])
        elif ch == "\u00a0":
            out.append(" ")
        else:
            out.append(ch)
    return re.sub(r"\s+", " ", "".join(out)).strip()


_ABBREV = {
    "mr", "mrs", "ms", "dr", "prof", "st", "vs", "etc", "e.g", "i.e", "no",
    "fig", "approx", "incl", "dept", "u.s", "u.k", "inc", "ltd", "co",
}
_SPLIT_RE = re.compile(r'(?<=[.!?])\s+(?=[A-Z0-9"(\[])')
_INITIAL_RE = re.compile(r"^(?:[A-Za-z]\.)+$")


def split_sentences(text: str) -> list[str]:
    """Split prose into sentences while keeping decimals and common abbreviations intact."""
    norm = normalize_text(text)
    if not norm:
        return []
    pieces = _SPLIT_RE.split(norm)
    merged: list[str] = []
    for piece in pieces:
        piece = piece.strip()
        if not piece:
            continue
        if merged:
            last_token = merged[-1].split()[-1]
            base = last_token.rstrip(".").lower()
            if (
                base in _ABBREV
                or _INITIAL_RE.match(last_token)
                or merged[-1].lower().endswith(("e.g.", "i.e."))
            ):
                merged[-1] = merged[-1] + " " + piece
                continue
        merged.append(piece)
    return merged


# ---------------------------------------------------------------------------
# Citation markers and quoted spans
# ---------------------------------------------------------------------------

CITATION_RE = re.compile(r"\[([A-Za-z0-9][A-Za-z0-9._-]*#p\d+#c\d+)\]")
QUOTE_RE = re.compile(r'"([^"]{3,})"')


def extract_citations(sentence: str) -> tuple[str, list[str]]:
    """Return (sentence without citation markers, list of cited passage ids)."""
    ids = CITATION_RE.findall(sentence)
    clean = CITATION_RE.sub(" ", sentence)
    clean = re.sub(r"\s+", " ", clean).strip()
    clean = re.sub(r"\s+([.,;:])", r"\1", clean)
    return clean, ids


def extract_quoted_spans(text: str) -> list[str]:
    """Return every double-quoted span of at least three characters."""
    return [normalize_text(m).strip() for m in QUOTE_RE.findall(text)]


# ---------------------------------------------------------------------------
# Content words and fuzzy matching
# ---------------------------------------------------------------------------

STOPWORDS = set(
    """a an the and or but if then than that this these those of in on at to for from by with
without within into onto over under above below across during before after between among through
per via as is are was were be been being am do does did done has have had having will would
shall should can could may might must not no nor none never cannot it its they them their theirs
there here who whom whose which what when where why how all any both each every few more most
other others some such only own same so too very just also still even ever about against because
while although though until unless since""".split()
)

NUMBER_WORDS = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
    "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12,
    "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17,
    "eighteen": 18, "nineteen": 19, "twenty": 20,
}
# "one" doubles as a pronoun ("one of the sites") and is left out of numeric checks;
# "a"/"an" are never numbers here.
COUNTED_WORD_NUMBERS = {w: n for w, n in NUMBER_WORDS.items() if w != "one"}

_WORD_RE = re.compile(r"[a-z]+(?:[-'][a-z]+)*")


def content_tokens(text: str) -> list[str]:
    """Lower-case content words with stopwords and number words removed."""
    words = _WORD_RE.findall(normalize_text(text).lower())
    out = []
    for w in words:
        if len(w) < 3:
            continue
        if w in STOPWORDS or w in NUMBER_WORDS:
            continue
        out.append(w)
    return out


def _stem(word: str) -> str:
    w = word
    if w.endswith("ies") and len(w) > 4:
        w = w[:-3] + "y"
    elif w.endswith("s") and not w.endswith("ss") and len(w) > 3:
        w = w[:-1]
    for suffix in ("ing", "ed", "ion", "ly"):
        if w.endswith(suffix) and len(w) - len(suffix) >= 4:
            w = w[: -len(suffix)]
            break
    return w


def tokens_match(a: str, b: str) -> bool:
    """Loose lexical match: same word, same light stem, or one a >=4-char prefix of the other."""
    if a == b:
        return True
    sa, sb = _stem(a), _stem(b)
    if sa == sb:
        return True
    if len(sa) >= 4 and len(sb) >= 4 and (sa.startswith(sb) or sb.startswith(sa)):
        return True
    return False


def coverage(claim_text: str, evidence_text: str) -> tuple[float, int, int]:
    """Fraction of unique claim content tokens found in the evidence text."""
    claim_tokens = list(dict.fromkeys(content_tokens(claim_text)))
    if not claim_tokens:
        return 1.0, 0, 0
    ev_tokens = list(dict.fromkeys(content_tokens(evidence_text)))
    matched = 0
    for ct in claim_tokens:
        if any(tokens_match(ct, et) for et in ev_tokens):
            matched += 1
    return matched / len(claim_tokens), matched, len(claim_tokens)


def best_supporting_sentence(claim_text: str, evidence_text: str) -> str:
    """Pick the evidence sentence that shares the most content tokens with the claim."""
    sentences = split_sentences(evidence_text)
    if not sentences:
        return normalize_text(evidence_text)
    best = sentences[0]
    best_hits = -1
    claim_tokens = list(dict.fromkeys(content_tokens(claim_text)))
    for sent in sentences:
        sent_tokens = list(dict.fromkeys(content_tokens(sent)))
        hits = sum(1 for ct in claim_tokens if any(tokens_match(ct, st) for st in sent_tokens))
        if hits > best_hits:
            best_hits = hits
            best = sent
    return best


# ---------------------------------------------------------------------------
# Numbers with units
# ---------------------------------------------------------------------------

_UNIT_TABLE: dict[str, tuple[str, float]] = {
    # power -> watts
    "w": ("power", 1.0), "kw": ("power", 1e3), "mw": ("power", 1e6), "gw": ("power", 1e9),
    # energy -> watt-hours
    "wh": ("energy", 1.0), "kwh": ("energy", 1e3), "mwh": ("energy", 1e6),
    "gwh": ("energy", 1e9), "twh": ("energy", 1e12),
    # time -> minutes
    "min": ("time", 1.0), "mins": ("time", 1.0), "minute": ("time", 1.0), "minutes": ("time", 1.0),
    "hour": ("time", 60.0), "hours": ("time", 60.0), "hr": ("time", 60.0), "hrs": ("time", 60.0),
    "day": ("time", 1440.0), "days": ("time", 1440.0),
    # share
    "%": ("pct", 1.0), "percent": ("pct", 1.0),
}
_SCALES = {"thousand": 1e3, "million": 1e6, "billion": 1e9, "trillion": 1e12}

NUMBER_RE = re.compile(
    r"(?P<cur>\$)?\s?(?P<num>\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)"
    r"(?:\s*(?P<scale>thousand|million|billion|trillion))?"
    r"(?:[\s-]?(?P<unit>%|percent\b|TWh\b|GWh\b|MWh\b|kWh\b|Wh\b|GW\b|MW\b|kW\b|km/h\b"
    r"|minutes?\b|mins?\b|hours?\b|hrs?\b|days?\b))?",
    re.IGNORECASE,
)

WORD_NUMBER_RE = re.compile(r"\b(" + "|".join(sorted(COUNTED_WORD_NUMBERS, key=len, reverse=True)) + r")\b", re.IGNORECASE)


@dataclass(frozen=True)
class NumberMention:
    raw: str
    value: float   # normalised value in the base unit of its kind
    kind: str      # power | energy | time | pct | money | scaled | plain
    decimals: int
    factor: float = 1.0  # multiplier from the literal unit to the base unit

    def __str__(self) -> str:  # pragma: no cover - debugging helper
        return f"{self.raw} ({self.kind}={self.value:g})"


def scan_numbers(text: str) -> list[tuple[int, NumberMention]]:
    """Return (character offset, NumberMention) pairs sorted by position."""
    norm = normalize_text(text)
    items: list[tuple[int, NumberMention]] = []
    for m in NUMBER_RE.finditer(norm):
        literal = m.group("num")
        value = float(literal.replace(",", ""))
        decimals = len(literal.split(".")[1]) if "." in literal else 0
        kind = "plain"
        factor = 1.0
        scale = (m.group("scale") or "").lower()
        unit = (m.group("unit") or "").lower()
        if unit in _UNIT_TABLE:
            kind, unit_factor = _UNIT_TABLE[unit]
            factor *= unit_factor
        if scale:
            factor *= _SCALES[scale]
            if kind == "plain":
                kind = "money" if (m.group("cur") or unit == "$") else "scaled"
        if m.group("cur"):
            kind = "money"
        value *= factor
        items.append((m.start(), NumberMention(raw=m.group(0).strip(), value=value, kind=kind, decimals=decimals, factor=factor)))
    for m in WORD_NUMBER_RE.finditer(norm):
        word = m.group(1).lower()
        value = float(COUNTED_WORD_NUMBERS[word])
        kind = "plain"
        factor = 1.0
        tail = norm[m.end():].lower()
        tail_match = re.match(r"\s*(hours?|minutes?|days?)\b", tail)
        if tail_match:
            unit_key = tail_match.group(1).rstrip("s")
            if unit_key in _UNIT_TABLE:
                kind, unit_factor = _UNIT_TABLE[unit_key]
                factor = unit_factor
        elif re.match(r"\s*%", tail):
            kind = "pct"
        items.append((m.start(), NumberMention(raw=word, value=value * factor, kind=kind, decimals=0, factor=factor)))
    items.sort(key=lambda item: item[0])
    return items


def extract_numbers(text: str) -> list[NumberMention]:
    """Extract numeric mentions, normalised to base units (W, Wh, minutes, %)."""
    return [mention for _pos, mention in scan_numbers(text)]


def numbers_match(claim_num: NumberMention, evidence_num: NumberMention) -> bool:
    """True when a claim number is the same value as an evidence number (unit-aware, rounding-aware)."""
    if claim_num.kind != evidence_num.kind:
        return False
    a, b = claim_num.value, evidence_num.value
    if math.isclose(a, b, rel_tol=1e-6, abs_tol=1e-9):
        return True
    # rounding tolerance in the claim's own precision, expressed in base units
    tolerance = 0.5 * (10 ** (-claim_num.decimals)) * claim_num.factor + 1e-9 * max(1.0, abs(b))
    return abs(a - b) <= tolerance


# ---------------------------------------------------------------------------
# Negation and named-entity grounding
# ---------------------------------------------------------------------------

NEGATION_RE = re.compile(
    r"\b(not|no|never|none|neither|nor|without|cannot|can't|doesn't|don't|didn't|isn't|wasn't"
    r"|aren't|weren't|won't|wouldn't|hasn't|haven't|hadn't|fails?\s+to|failed\s+to|unable)\b",
    re.IGNORECASE,
)


def count_negations(text: str) -> int:
    return len(NEGATION_RE.findall(normalize_text(text)))


# Prefixes that flip the meaning of a word (charge -> discharge, equal -> unequal).
NEGATING_PREFIXES = frozenset({"dis", "un", "non", "in", "im", "de", "mis", "anti"})

# Units and acronyms that are not named entities.
NON_ENTITY_TOKENS = {
    "mw", "gw", "kw", "mwh", "gwh", "kwh", "twh", "wh", "w", "km", "hga", "said",
}
# Words that may open a sentence as ordinary prose; a sentence-opening capitalised word
# outside this list is treated as a proper-noun candidate.
COMMON_STARTERS = set(
    """the a an in on at by for from to of as is are was were be been it its this that these
those there here they we you he she his her their our my if when while with without and or but
so no not also all any both each every some most more such other another several many few
three four five six seven eight nine ten two one first second third last next new old however
although though because since after before during between under over about across within through
per compared operating capital average total peak annual monthly weekly overall planned grid
battery compensation availability round-trip reported according based using given net gross
major main key high low higher lower largest smallest system power energy electricity customer
customers outage outages site sites charge charges storage efficiency expenditure demand supply
review report authority programme program incident tariff household relay storm maintenance
number share percentage cost costs payments capacity discharge modelling modelling data
projects project company companies government agency agencies service services market markets
prices price rate rates users user people time times year years week weeks day days month months
one two part parts most least less least new next recent current prior early late""".split()
)

_ENTITY_WORD_RE = re.compile(r"[A-Za-z][A-Za-z'\-]*")


def extract_entities(claim_text: str) -> list[str]:
    """Return capitalised / acronym tokens that look like proper nouns or codes."""
    norm = normalize_text(claim_text)
    words = _ENTITY_WORD_RE.findall(norm)
    entities: list[str] = []
    for i, word in enumerate(words):
        low = word.lower()
        if low in NON_ENTITY_TOKENS or low in STOPWORDS or low in NUMBER_WORDS:
            continue
        if len(word) < 2:
            continue
        is_acronym = len(word) >= 2 and word.isupper() and word.isalpha()
        is_capitalised = word[0].isupper()
        if not (is_capitalised or is_acronym):
            continue
        if i == 0 and not is_acronym and low in COMMON_STARTERS:
            continue
        if is_acronym and low in COMMON_STARTERS:
            continue
        entities.append(word)
    # de-duplicate preserving order
    return list(dict.fromkeys(entities))


def entity_grounded(entity: str, evidence_norm_lower: str) -> bool:
    low = entity.lower()
    forms = [low]
    if low.endswith("'s"):
        forms.append(low[:-2])
    for form in forms:
        pattern = r"(?<![a-z])" + re.escape(form) + r"(?![a-z])"
        if re.search(pattern, evidence_norm_lower) is not None:
            return True
    return False
