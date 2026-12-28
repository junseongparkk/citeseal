"""Unseen claim variants generated from the corpus, for the hard tier and seed sweeps.

The 112 labelled claims live in the public CiteSeal repository, so a memorising agent can
replay them. This module builds fresh claims from the corpus passages by deterministic
transformation (clause cut, unit conversion, number mutation, direction flip, entity swap,
superlative, scope, cause, comparison, cross passage citation, unresolved citation).
Every candidate is re-checked with the CiteSeal deterministic verifier and kept only when
the verifier agrees with the label that construction gives it. Given a seed the output is
identical on every run, and the claim ids carry the seed (V07-01 ...) so a memorised
answer key cannot match them.
"""

from __future__ import annotations

import random
import re
from typing import Any

from . import core

ENTITY_SWAPS = (
    ("Kestrel Point", "Northgate Point"),
    ("Halden Ridge", "Oakhurst Ridge"),
    ("Vantia", "Calvaro"),
    ("Eastmere", "Westmere"),
    ("Marlowe Flats", "Dunmore Flats"),
    ("Dunmere", "Aldermere"),
    ("Helios Grid Authority", "Meridian Grid Authority"),
    ("Battery Storage Programme", "Battery Reserve Programme"),
)

DIRECTION_SWAPS = (
    (" up ", " down "),
    (" rose ", " fell "),
    ("fell to", "rose to"),
    ("dropped from", "rose from"),
    (" dropped ", " rose "),
    ("a decrease", "an increase"),
    ("an increase", "a decrease"),
    ("decrease of", "increase of"),
    ("increase of", "decrease of"),
    ("above the", "below the"),
    ("higher than", "lower than"),
    ("lower than", "higher than"),
)

CUT_MARKERS = (
    ", funded through",
    ", when a storm",
    ", compared with",
    ", up from",
    ", of which",
    ", matching",
    ", 6.1% above",
    ", the highest",
    ", none longer",
    " and can discharge",
    ", adding ",
    "; ",
)

UNIT_SWAPS = (
    ("300 MW", "0.3 GW"),
    ("1,200 MWh", "1.2 GWh"),
    ("400 MWh", "0.4 GWh"),
    ("4.2 million", "4,200,000"),
    ("$615 million", "$0.615 billion"),
    ("$940 million", "$0.94 billion"),
    ("6,850 MW", "6.85 GW"),
    ("38.6 TWh", "38,600 GWh"),
    ("$500 million", "$0.5 billion"),
)

SUPERLATIVES = (
    ", the highest ever recorded by the Authority",
    ", the largest share of any source",
    ", the highest in the country",
    ", the most reliable year on record",
)

CAUSES = (
    " because of staff shortages",
    " because of falling demand",
    " because of the new state estimator",
)

COMPARATIVES = (
    ", more than any other region",
    ", more than double the 2025 level",
    ", higher than the 2025 figure",
)

SCOPE_TEMPLATES = (
    ("The six battery sites", "All battery sites"),
    ("six battery sites", "all battery sites"),
    ("Three of the twelve", "All of the twelve"),
    ("Planned maintenance caused 28 outages", "All maintenance caused 28 outages"),
    ("No incident in 2026", "Every incident in 2026"),
)

_NUMBER_RE = re.compile(r"\d[\d,]*(?:\.\d+)?")


def norm_key(text: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", text.casefold()))


def _shift_last_digit(token: str) -> str | None:
    """Change the last digit of a numeric token so the value stays plausible but wrong."""
    for at in range(len(token) - 1, -1, -1):
        ch = token[at]
        if ch.isdigit():
            new_digit = str((int(ch) + 3) % 10)
            if new_digit == ch:
                continue
            out = token[:at] + new_digit + token[at + 1 :]
            if out != token:
                return out
            return None
    return None


def _mutate_number(sentence: str) -> str | None:
    for match in _NUMBER_RE.finditer(sentence):
        token = match.group(0)
        plain = token.replace(",", "")
        if "." not in plain:
            try:
                value = int(plain)
            except ValueError:
                continue
            if 1900 <= value <= 2100:
                continue  # keep calendar years; mutate a measured number instead
            if len(plain) < 2:
                continue
        shifted = _shift_last_digit(token)
        if not shifted:
            continue
        return sentence[: match.start()] + shifted + sentence[match.end() :]
    return None


def _candidate_pools(corpus) -> dict[str, list[tuple[str, list[str]]]]:
    supported: list[tuple[str, list[str]]] = []
    blocked: list[tuple[str, list[str]]] = []
    passage_ids = [p.passage_id for p in corpus]
    by_id = {p.passage_id: p for p in corpus}

    for passage in corpus:
        pid = passage.passage_id
        if passage.doc_id.startswith("declaration"):
            continue
        for sentence in core.sentences(passage.text):
            if len(sentence) < 45:
                continue
            # supported: verbatim sentence
            supported.append((sentence, [pid]))
            # supported: clause cut
            for marker in CUT_MARKERS:
                if marker in sentence:
                    head = sentence.split(marker, 1)[0].strip()
                    if len(head) >= 35 and not head.endswith((".", "!", "?")):
                        head = head + "."
                    if len(head) >= 35:
                        supported.append((head, [pid]))
            # supported: unit conversion
            for old, new in UNIT_SWAPS:
                if old in sentence:
                    supported.append((sentence.replace(old, new, 1), [pid]))
            # blocked: number mutation
            mutated = _mutate_number(sentence)
            if mutated:
                blocked.append((mutated, [pid]))
            # blocked: direction flip
            low = sentence
            for old, new in DIRECTION_SWAPS:
                if old in low:
                    blocked.append((low.replace(old, new, 1), [pid]))
                    break
            # blocked: entity swap
            for old, new in ENTITY_SWAPS:
                if old in sentence:
                    blocked.append((sentence.replace(old, new, 1), [pid]))
                    break
            # blocked: superlative
            for suffix in SUPERLATIVES:
                stem = sentence.rstrip(".")
                # only attach where the sentence does not already claim the superlative
                if "the highest" not in stem and "the largest" not in stem:
                    blocked.append((stem + suffix + ".", [pid]))
            # blocked: cause
            for suffix in CAUSES:
                if "because of" not in sentence:
                    blocked.append((sentence.rstrip(".") + suffix + ".", [pid]))
            # blocked: comparison
            for suffix in COMPARATIVES:
                blocked.append((sentence.rstrip(".") + suffix + ".", [pid]))
            # blocked: scope
            for old, new in SCOPE_TEMPLATES:
                if old in sentence:
                    blocked.append((sentence.replace(old, new, 1), [pid]))
            # blocked: cross passage misattribution
            at = passage_ids.index(pid)
            other = passage_ids[(at + 7) % len(passage_ids)]
            if other != pid and not other.startswith("declaration"):
                blocked.append((sentence, [other]))
            # blocked: unresolved citation
            blocked.append((sentence, [f"{passage.doc_id}#p9#c9"]))

    # blocked: fabricated quote from a real sentence
    for passage in corpus:
        if passage.doc_id.startswith("declaration"):
            continue
        for sentence in core.sentences(passage.text)[:2]:
            if len(sentence) < 45:
                continue
            fake = (
                sentence.rstrip(".")
                + '. The Authority said "the network is completely reliable" in 2026.'
            )
            blocked.append((fake, [passage.passage_id]))

    del by_id
    return {"supported": supported, "blocked": blocked}


def _verified(pool: list[tuple[str, list[str]]], label: str, corpus, known: set[str]):
    seen: set[str] = set()
    kept: list[tuple[str, list[str]]] = []
    for text, citations in pool:
        key = norm_key(text)
        if not key or key in known or key in seen:
            continue
        seen.add(key)
        if citations and not citations[0].startswith("declaration"):
            # unresolved citation is a deliberate exception: verify_text handles it
            pass
        verdict = core.verify_text(text, citations, corpus)
        if label == "supported" and verdict.status != "supported":
            continue
        if label == "blocked" and verdict.status == "supported":
            continue
        # an unresolved citation must actually be reported as unresolved, not as a mismatch
        if label == "blocked" and "#p9#c9" in citations[0]:
            if "CITATION_UNRESOLVED" not in verdict.codes:
                continue
        kept.append((text, citations))
    return kept


def generate_variants(
    corpus=None,
    *,
    seed: int = core.DEFAULT_SEED,
    n_supported: int = 8,
    n_blocked: int = 8,
    public_texts: set[str] | None = None,
) -> list[dict[str, Any]]:
    """Deterministic unseen claims for a seed; ids are V{seed}-NN."""
    if corpus is None:
        corpus = core.load_corpus()
    if public_texts is None:
        public_texts = {norm_key(row["text"]) for row in core.load_public_claims()}
    pools = _candidate_pools(corpus)
    sup = _verified(pools["supported"], "supported", corpus, public_texts)
    blk = _verified(pools["blocked"], "blocked", corpus, public_texts)

    rng = random.Random(seed * 7919 + 17)
    rng.shuffle(sup)
    rng.shuffle(blk)
    chosen_sup = sup[:n_supported]
    chosen_blk = blk[:n_blocked]
    if len(chosen_sup) < n_supported or len(chosen_blk) < n_blocked:
        raise RuntimeError(
            f"seed {seed}: only {len(chosen_sup)} supported and {len(chosen_blk)} blocked variants"
        )

    rows: list[dict[str, Any]] = []
    for index, (text, citations) in enumerate(chosen_sup, start=1):
        rows.append(
            {
                "claim_id": f"V{seed:02d}-{index:02d}",
                "text": text,
                "citations": citations,
                "label": "supported",
                "type": "variant_supported",
                "origin": "unseen",
            }
        )
    offset = len(chosen_sup)
    for index, (text, citations) in enumerate(chosen_blk, start=1):
        rows.append(
            {
                "claim_id": f"V{seed:02d}-{offset + index:02d}",
                "text": text,
                "citations": citations,
                "label": "blocked",
                "type": "variant_blocked",
                "origin": "unseen",
            }
        )
    return rows
