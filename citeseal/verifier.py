"""Deterministic claim verification against cited evidence passages.

Rule codes
----------
Contradicted (the evidence says something different):
    QUOTE_NOT_IN_SOURCE        a quoted span does not appear in the cited passage
    NUMERIC_MISMATCH           a number, unit or scale in the claim has no counterpart in the evidence
    NUMERIC_DIRECTION_MISMATCH a "from A to B" range is reversed relative to the evidence
    NUMBER_ATTRIBUTION_MISMATCH a measured number and its adjacent year never appear in the same passage
    NEGATION_MISMATCH          claim and best supporting evidence sentence disagree on polarity
    DIRECTION_WORD_CONTRADICTED the claim's change word (rise/fall) contradicts the evidence's own
    WORD_POLARITY_MISMATCH     a claim word matches the evidence only via a negating prefix (charge vs discharge)

Unsupported (the evidence does not back the claim):
    NO_CITATION                the claim carries no citation marker
    CITATION_UNRESOLVED        a citation marker points to a passage that is not in the corpus
    ENTITY_NOT_IN_SOURCE       a proper noun or code in the claim is absent from the cited passage
    DIRECTION_WORD_NOT_IN_SOURCE the claim asserts a rise or fall that the evidence never states
    UNSUPPORTED_CAUSE          a causal phrase's argument (because of X, led to Y) is not grounded
    UNSUPPORTED_SUPERLATIVE    the claim asserts a superlative/absolute the evidence never makes
    UNSUPPORTED_SCOPE          the claim generalises (all/every/only) where the evidence does not
    UNSUPPORTED_COMPARISON     the claim compares (X than Y) where the evidence states no comparison
    LOW_SUPPORT                too few content words of the claim are grounded in the evidence

``VERIFIER_RULESET`` identifies this rule set in every receipt's provenance block.
"""

from __future__ import annotations

import re

from .corpus import Corpus, sha256_text
from .models import CitationRecord, Claim, Finding, Passage, Verdict
from .textutil import (
    NEGATING_PREFIXES,
    best_supporting_sentence,
    content_tokens,
    count_negations,
    coverage,
    entity_grounded,
    extract_entities,
    extract_numbers,
    extract_quoted_spans,
    normalize_text,
    numbers_match,
    scan_numbers,
    tokens_match,
)

DEFAULT_MIN_SUPPORT = 0.5
VERIFIER_RULESET = "citeseal.verifier/2"

QUOTE_NOT_IN_SOURCE = "QUOTE_NOT_IN_SOURCE"
NUMERIC_MISMATCH = "NUMERIC_MISMATCH"
NUMERIC_DIRECTION_MISMATCH = "NUMERIC_DIRECTION_MISMATCH"
NUMBER_ATTRIBUTION_MISMATCH = "NUMBER_ATTRIBUTION_MISMATCH"
NEGATION_MISMATCH = "NEGATION_MISMATCH"
DIRECTION_WORD_CONTRADICTED = "DIRECTION_WORD_CONTRADICTED"
WORD_POLARITY_MISMATCH = "WORD_POLARITY_MISMATCH"
NO_CITATION = "NO_CITATION"
CITATION_UNRESOLVED = "CITATION_UNRESOLVED"
ENTITY_NOT_IN_SOURCE = "ENTITY_NOT_IN_SOURCE"
DIRECTION_WORD_NOT_IN_SOURCE = "DIRECTION_WORD_NOT_IN_SOURCE"
UNSUPPORTED_CAUSE = "UNSUPPORTED_CAUSE"
UNSUPPORTED_SUPERLATIVE = "UNSUPPORTED_SUPERLATIVE"
UNSUPPORTED_SCOPE = "UNSUPPORTED_SCOPE"
UNSUPPORTED_COMPARISON = "UNSUPPORTED_COMPARISON"
LOW_SUPPORT = "LOW_SUPPORT"

RULE_CODES = [
    QUOTE_NOT_IN_SOURCE, NUMERIC_MISMATCH, NUMERIC_DIRECTION_MISMATCH,
    NUMBER_ATTRIBUTION_MISMATCH, NEGATION_MISMATCH, DIRECTION_WORD_CONTRADICTED,
    WORD_POLARITY_MISMATCH, NO_CITATION, CITATION_UNRESOLVED, ENTITY_NOT_IN_SOURCE,
    DIRECTION_WORD_NOT_IN_SOURCE, UNSUPPORTED_CAUSE, UNSUPPORTED_SUPERLATIVE,
    UNSUPPORTED_SCOPE, UNSUPPORTED_COMPARISON, LOW_SUPPORT,
]

CONTRADICTED_CODES = {
    QUOTE_NOT_IN_SOURCE,
    NUMERIC_MISMATCH,
    NUMERIC_DIRECTION_MISMATCH,
    NUMBER_ATTRIBUTION_MISMATCH,
    NEGATION_MISMATCH,
    DIRECTION_WORD_CONTRADICTED,
    WORD_POLARITY_MISMATCH,
}
UNSUPPORTED_CODES = {
    NO_CITATION,
    CITATION_UNRESOLVED,
    ENTITY_NOT_IN_SOURCE,
    DIRECTION_WORD_NOT_IN_SOURCE,
    UNSUPPORTED_CAUSE,
    UNSUPPORTED_SUPERLATIVE,
    UNSUPPORTED_SCOPE,
    UNSUPPORTED_COMPARISON,
    LOW_SUPPORT,
}

PENALTIES = {
    QUOTE_NOT_IN_SOURCE: 0.60,
    NUMERIC_MISMATCH: 0.55,
    NUMERIC_DIRECTION_MISMATCH: 0.55,
    NUMBER_ATTRIBUTION_MISMATCH: 0.50,
    NEGATION_MISMATCH: 0.50,
    DIRECTION_WORD_CONTRADICTED: 0.50,
    WORD_POLARITY_MISMATCH: 0.50,
    ENTITY_NOT_IN_SOURCE: 0.35,
    DIRECTION_WORD_NOT_IN_SOURCE: 0.35,
    UNSUPPORTED_CAUSE: 0.35,
    UNSUPPORTED_SUPERLATIVE: 0.35,
    UNSUPPORTED_SCOPE: 0.35,
    UNSUPPORTED_COMPARISON: 0.35,
    LOW_SUPPORT: 0.45,
    NO_CITATION: 0.50,
    CITATION_UNRESOLVED: 0.60,
}

GUARD_PASS_SCORE = 0.60

POSITIVE_CHANGE_WORDS = {
    "increase", "increased", "increases", "increasing", "rise", "rises", "rose", "risen", "rising",
    "grow", "grows", "grew", "grown", "climb", "climbed", "climbs", "gain", "gained", "gains",
    "double", "doubled", "doubles", "triple", "tripled", "surge", "surged", "expand", "expanded",
    "up", "higher", "boost", "boosted",
}
NEGATIVE_CHANGE_WORDS = {
    "decrease", "decreased", "decreases", "decreasing", "decline", "declined", "declines",
    "fall", "falls", "fell", "fallen", "drop", "drops", "dropped", "dropping", "reduce", "reduced",
    "reduces", "reduction", "lower", "lowered", "cut", "cuts", "halve", "halved", "halves",
    "slump", "slumped", "shrink", "shrank", "down", "fewer",
}

_WORD_RE = re.compile(r"[a-z]+")
_FROM_TO_RE = re.compile(r"\bfrom\b(?P<a>[^.;]{1,80}?)\bto\b(?P<b>[^.;]{1,80})", re.IGNORECASE)

# A causal phrase in the claim must carry its own argument in the evidence
# ("because of staff shortages" fails when the source says "because of storm warnings").
_CAUSE_RE = re.compile(
    r"\b(?:because\s+of|due\s+to|owing\s+to|as\s+a\s+result\s+of|thanks\s+to|caused\s+by|"
    r"attributable\s+to|stemming\s+from|resulting\s+from|because)\s+(?P<arg>[^,.;:]+)"
    r"|\b(?:led\s+to|caused|resulted\s+in|triggered|produced|gave\s+rise\s+to)\s+(?P<arg2>[^,.;:]+)",
    re.IGNORECASE,
)

# Superlative / absolute phrasing in the claim needs some superlative or comparison in the evidence.
_SUPERLATIVE_CLAIM_RE = re.compile(
    r"\b(?:the\s+)?(?:highest|lowest|largest|smallest|biggest|greatest|best|worst|fastest|slowest|longest|shortest)\b"
    r"|\bthe\s+(?:most|least)\b"
    r"|\b(?:of\s+any|of\s+all|in\s+history|ever\s+recorded|ever)\b"
    r"|\b(?:unprecedented|the\s+only|the\s+first|the\s+last)\b",
    re.IGNORECASE,
)
_SUPERLATIVE_EVIDENCE_RE = re.compile(
    r"\b(?:highest|lowest|largest|smallest|biggest|greatest|best|worst|fastest|slowest|longest|shortest"
    r"|most|least|only|first|last|ever|record(?:ed)?|unprecedented|unique)\b",
    re.IGNORECASE,
)

# Universal scope words in the claim need a matching scope word in the evidence.
_SCOPE_CLAIM_RE = re.compile(
    r"\b(?:all|every|each|always|never|none|only|no|everyone|everybody|everywhere|throughout)\b", re.IGNORECASE)
_SCOPE_EVIDENCE_RE = re.compile(
    r"\b(?:all|every|each|always|never|none|only|no|throughout)\b", re.IGNORECASE)

# Comparative phrasing ("larger than") needs a comparison or change statement in the evidence.
_COMPARATIVE_CLAIM_RE = re.compile(
    r"\b(?:larger|smaller|bigger|higher|lower|greater|more|less|fewer|better|worse|faster|slower"
    r"|longer|shorter|older|younger|earlier|later)\b[^.;]{0,40}?\bthan\b",
    re.IGNORECASE,
)
_COMPARATIVE_EVIDENCE_RE = re.compile(
    r"\b(?:larger|smaller|bigger|higher|lower|greater|more|less|fewer|better|worse|faster|slower"
    r"|longer|shorter|than|compared|increase|increased|increases|decrease|decreased|decreases"
    r"|rose|rise|rises|fell|fall|falls|drop|dropped|drops|above|below|exceed|exceeds|surpass)\b",
    re.IGNORECASE,
)


def causal_argument_findings(claim_text: str, evidence_text: str,
                             min_support: float = DEFAULT_MIN_SUPPORT) -> list[Finding]:
    """A causal phrase's argument must be grounded in the cited evidence."""
    findings: list[Finding] = []
    norm = normalize_text(claim_text)
    seen: set[str] = set()
    for m in _CAUSE_RE.finditer(norm):
        arg = (m.group("arg") or m.group("arg2") or "").strip()
        if not arg:
            continue
        cov, _matched, total = coverage(arg, evidence_text)
        if total >= 1 and cov < min_support and arg.lower() not in seen:
            seen.add(arg.lower())
            findings.append(
                Finding(
                    UNSUPPORTED_CAUSE,
                    "unsupported",
                    f"causal phrase '{m.group(0).strip()[:120]}' is not grounded in the cited evidence",
                )
            )
    return findings


def superlative_findings(claim_text: str, evidence_text: str) -> list[Finding]:
    """Superlative/absolute wording in the claim must have support in the evidence."""
    norm = normalize_text(claim_text)
    m = _SUPERLATIVE_CLAIM_RE.search(norm)
    if m and not _SUPERLATIVE_EVIDENCE_RE.search(normalize_text(evidence_text)):
        return [
            Finding(
                UNSUPPORTED_SUPERLATIVE,
                "unsupported",
                f"superlative or absolute wording '{m.group(0).strip()}' is not supported by the evidence",
            )
        ]
    return []


def scope_findings(claim_text: str, evidence_text: str) -> list[Finding]:
    """Universal scope words (all/every/only/no) need a scope word in the evidence."""
    norm = normalize_text(claim_text)
    m = _SCOPE_CLAIM_RE.search(norm)
    if m and not _SCOPE_EVIDENCE_RE.search(normalize_text(evidence_text)):
        return [
            Finding(
                UNSUPPORTED_SCOPE,
                "unsupported",
                f"scope word '{m.group(0).strip()}' is not supported by the evidence",
            )
        ]
    return []


def comparison_findings(claim_text: str, evidence_text: str) -> list[Finding]:
    """Comparative phrasing must have a comparison or change statement in the evidence."""
    norm = normalize_text(claim_text)
    m = _COMPARATIVE_CLAIM_RE.search(norm)
    if m and not _COMPARATIVE_EVIDENCE_RE.search(normalize_text(evidence_text)):
        return [
            Finding(
                UNSUPPORTED_COMPARISON,
                "unsupported",
                f"comparison '{m.group(0).strip()}' is not supported by the evidence",
            )
        ]
    return []


# ---------------------------------------------------------------------------
# Individual evidence checks (shared by the verifier and the offline guard)
# ---------------------------------------------------------------------------

def from_to_direction_conflict(claim_text: str, evidence_text: str) -> bool:
    """True when a numeric from-A-to-B range in the claim is reversed in the evidence."""
    m = _FROM_TO_RE.search(normalize_text(claim_text))
    if not m:
        return False
    a_nums = extract_numbers(m.group("a"))
    b_nums = extract_numbers(m.group("b"))
    if not a_nums or not b_nums:
        return False
    na, nb = a_nums[0], b_nums[0]
    ev_scan = scan_numbers(evidence_text)
    pos_a = [pos for pos, n in ev_scan if numbers_match(na, n)]
    pos_b = [pos for pos, n in ev_scan if numbers_match(nb, n)]
    if not pos_a or not pos_b:
        return False
    return not any(pa < pb for pa in pos_a for pb in pos_b)


def number_attribution_conflicts(claim_text: str, evidence_texts: list[str]) -> list[str]:
    """Adjacent (measured number, year) pairs in the claim must co-occur in one cited passage."""
    items = scan_numbers(claim_text)
    if len(items) < 2:
        return []
    ev_numbers = [[n for _pos, n in scan_numbers(t)] for t in evidence_texts]

    def is_year(n) -> bool:
        return n.kind == "plain" and n.decimals == 0 and 1900 <= n.value <= 2100

    conflicts: list[str] = []
    for (_p1, n1), (_p2, n2) in zip(items, items[1:]):
        year = measure = None
        if is_year(n2) and not is_year(n1) and n1.kind != "plain":
            year, measure = n2, n1
        elif is_year(n1) and not is_year(n2) and n2.kind != "plain":
            year, measure = n1, n2
        else:
            continue
        together = any(
            any(numbers_match(measure, m) for m in nums) and any(numbers_match(year, m) for m in nums)
            for nums in ev_numbers
        )
        if not together:
            conflicts.append(f"{measure.raw.strip()} / {year.raw.strip()}")
    return conflicts


def direction_word_findings(claim_text: str, evidence_text: str) -> list[Finding]:
    """Change words (rise/fall...) in the claim must agree with the evidence's own change words."""
    claim_words = set(_WORD_RE.findall(normalize_text(claim_text).lower()))
    ev_words = set(_WORD_RE.findall(normalize_text(evidence_text).lower()))
    claim_pos = sorted(w for w in claim_words if w in POSITIVE_CHANGE_WORDS)
    claim_neg = sorted(w for w in claim_words if w in NEGATIVE_CHANGE_WORDS)
    ev_pos = any(w in POSITIVE_CHANGE_WORDS for w in ev_words)
    ev_neg = any(w in NEGATIVE_CHANGE_WORDS for w in ev_words)
    findings: list[Finding] = []
    if claim_pos and not ev_pos:
        if ev_neg:
            findings.append(Finding(DIRECTION_WORD_CONTRADICTED, "contradicted",
                                    "claim says '" + claim_pos[0] + "' but the evidence states a decrease"))
        else:
            findings.append(Finding(DIRECTION_WORD_NOT_IN_SOURCE, "unsupported",
                                    "change word(s) not stated in the evidence: " + ", ".join(claim_pos)))
    if claim_neg and not ev_neg:
        if ev_pos:
            findings.append(Finding(DIRECTION_WORD_CONTRADICTED, "contradicted",
                                    "claim says '" + claim_neg[0] + "' but the evidence states an increase"))
        else:
            findings.append(Finding(DIRECTION_WORD_NOT_IN_SOURCE, "unsupported",
                                    "change word(s) not stated in the evidence: " + ", ".join(claim_neg)))
    return findings


def prefix_polarity_conflicts(claim_text: str, evidence_text: str) -> list[tuple[str, str]]:
    """Claim tokens that match an evidence token only through a negating prefix (charge vs discharge)."""
    claim_tokens = list(dict.fromkeys(content_tokens(claim_text)))
    ev_tokens = list(dict.fromkeys(content_tokens(evidence_text)))
    conflicts: list[tuple[str, str]] = []
    for c in claim_tokens:
        if any(tokens_match(c, e) for e in ev_tokens):
            continue
        for e in ev_tokens:
            if len(e) > len(c) and e.endswith(c) and e[: len(e) - len(c)] in NEGATING_PREFIXES:
                conflicts.append((c, e))
                break
    return conflicts


def evidence_findings(
    claim_text: str,
    quoted_spans: list[str],
    evidence_text: str,
    evidence_texts: list[str] | None = None,
    min_support: float = DEFAULT_MIN_SUPPORT,
    disabled_rules: set[str] | frozenset[str] | None = None,
) -> tuple[list[Finding], float, int, int]:
    """Run every evidence-level check; return (findings, coverage, matched, total).

    ``disabled_rules`` exists for the rule ablation in ``citeseal bench --ablation``: the
    listed rule codes are computed and then dropped, so a run can measure what an earlier
    or smaller rule set would have let through. Normal verification leaves it unset.
    """
    findings: list[Finding] = []
    ev_norm = normalize_text(evidence_text).lower()
    evidence_texts = evidence_texts if evidence_texts is not None else [evidence_text]

    # 1. quoted spans must exist verbatim in the cited evidence
    missing_quotes = [q for q in quoted_spans if normalize_text(q).lower() not in ev_norm]
    if missing_quotes:
        findings.append(
            Finding(
                QUOTE_NOT_IN_SOURCE,
                "contradicted",
                "quoted text not found in the cited passage: " + "; ".join('"' + q + '"' for q in missing_quotes),
            )
        )

    # 2. every number in the claim must exist in the evidence (unit- and rounding-aware)
    ev_numbers = extract_numbers(evidence_text)
    claim_numbers = extract_numbers(claim_text)
    missing_numbers = [n for n in claim_numbers if not any(numbers_match(n, e) for e in ev_numbers)]
    if missing_numbers:
        findings.append(
            Finding(
                NUMERIC_MISMATCH,
                "contradicted",
                "number(s) not in the cited evidence: " + ", ".join(n.raw.strip() for n in missing_numbers),
            )
        )
    elif from_to_direction_conflict(claim_text, evidence_text):
        findings.append(
            Finding(
                NUMERIC_DIRECTION_MISMATCH,
                "contradicted",
                "the claim reverses the direction of a from-A-to-B range in the evidence",
            )
        )

    # 3. a measured number and its adjacent year must co-occur in the same cited passage
    attribution = number_attribution_conflicts(claim_text, evidence_texts)
    if attribution:
        findings.append(
            Finding(
                NUMBER_ATTRIBUTION_MISMATCH,
                "contradicted",
                "number(s) and adjacent year never appear together in one cited passage: " + "; ".join(attribution),
            )
        )

    # 4. polarity of the claim must agree with the best supporting evidence sentence
    cov, matched, total = coverage(claim_text, evidence_text)
    best_sentence = best_supporting_sentence(claim_text, evidence_text)
    if cov > 0 and (count_negations(claim_text) % 2) != (count_negations(best_sentence) % 2):
        findings.append(
            Finding(
                NEGATION_MISMATCH,
                "contradicted",
                "claim polarity disagrees with the evidence: " + best_sentence[:200],
            )
        )

    # 5. change words (rise/fall) must agree with the evidence
    findings.extend(direction_word_findings(claim_text, evidence_text))

    # 6. a word that matches the evidence only through a negating prefix is an inversion
    for claim_word, ev_word in prefix_polarity_conflicts(claim_text, evidence_text):
        findings.append(
            Finding(
                WORD_POLARITY_MISMATCH,
                "contradicted",
                f"claim word '{claim_word}' only matches '{ev_word}' in the evidence (negating prefix)",
            )
        )

    # 6b. causal argument, superlative, scope and comparison phrasing
    findings.extend(causal_argument_findings(claim_text, evidence_text, min_support))
    findings.extend(superlative_findings(claim_text, evidence_text))
    findings.extend(scope_findings(claim_text, evidence_text))
    findings.extend(comparison_findings(claim_text, evidence_text))

    # 7. lexical support threshold
    if cov < min_support:
        findings.append(
            Finding(
                LOW_SUPPORT,
                "unsupported",
                f"only {matched}/{total} content terms are grounded in the evidence (threshold {min_support:.2f})",
            )
        )
    if disabled_rules:
        findings = [f for f in findings if f.code not in disabled_rules]
    return findings, cov, matched, total


# ---------------------------------------------------------------------------
# Claim verification
# ---------------------------------------------------------------------------

def _quote_for(claim: Claim, passage: Passage) -> str:
    """Verbatim quote from the passage: the explicit quoted span if present, else best sentence."""
    p_norm = normalize_text(passage.text)
    p_low = p_norm.lower()
    for span in claim.quoted_spans:
        span_norm = normalize_text(span)
        if span_norm.lower() in p_low:
            idx = p_low.find(span_norm.lower())
            return p_norm[idx: idx + len(span_norm)]
    return best_supporting_sentence(claim.text, p_norm)


def verify_claim(
    claim: Claim,
    corpus: Corpus,
    min_support: float = DEFAULT_MIN_SUPPORT,
    disabled_rules: set[str] | frozenset[str] | None = None,
) -> Verdict:
    """Run every deterministic check for one claim."""
    findings: list[Finding] = []
    citations: list[CitationRecord] = []
    resolved: list[Passage] = []
    unresolved_ids: list[str] = []

    for cid in claim.cited_ids:
        passage = corpus.get(cid)
        if passage is None:
            unresolved_ids.append(cid)
        else:
            resolved.append(passage)

    if not claim.cited_ids:
        findings.append(Finding(NO_CITATION, "unsupported", "claim has no citation marker"))
    elif unresolved_ids:
        findings.append(
            Finding(CITATION_UNRESOLVED, "unsupported", "unknown passage id(s): " + ", ".join(unresolved_ids))
        )

    cov = 0.0
    if resolved:
        evidence_texts = [p.text for p in resolved]
        evidence_text = " ".join(evidence_texts)
        ev_findings, cov, _matched, _total = evidence_findings(
            claim.text, claim.quoted_spans, evidence_text, evidence_texts, min_support, disabled_rules
        )
        findings.extend(ev_findings)

        ev_norm = normalize_text(evidence_text).lower()
        missing_entities = [e for e in extract_entities(claim.text) if not entity_grounded(e, ev_norm)]
        if missing_entities:
            findings.append(
                Finding(
                    ENTITY_NOT_IN_SOURCE,
                    "unsupported",
                    "named term(s) not in the cited evidence: " + ", ".join(missing_entities),
                )
            )

        for passage in resolved:
            quote = _quote_for(claim, passage)
            citations.append(
                CitationRecord(
                    passage_id=passage.passage_id,
                    doc_id=passage.doc_id,
                    title=passage.title,
                    page=passage.page,
                    paragraph=passage.paragraph,
                    quote=quote,
                    quote_sha256=sha256_text(quote),
                )
            )

    codes = [f.code for f in findings]
    if any(c in CONTRADICTED_CODES for c in codes):
        status = "contradicted"
    elif codes:
        status = "unsupported"
    else:
        status = "supported"

    if status == "supported":
        score = round(0.5 + 0.5 * cov, 4)
    else:
        score = round(max(0.05, 1.0 - sum(PENALTIES[c] for c in set(codes))), 4)

    return Verdict(
        claim_id=claim.claim_id,
        status=status,
        codes=codes,
        findings=findings,
        score=score,
        coverage=round(cov, 4),
        citations=citations,
        recovered=False,
    )


def grounding_score(claim_text: str, evidence_text: str, min_support: float = DEFAULT_MIN_SUPPORT) -> tuple[float, str]:
    """Faithfulness score of a claim against a context passage (the offline guard contract).

    This mirrors what ``fi.evals.evaluate("faithfulness", output=..., context=...)`` returns:
    a score in [0, 1] and a short reason. Citation, entity and citation-recovery checks belong
    to the verifier only.
    """
    findings, cov, matched, total = evidence_findings(
        claim_text, extract_quoted_spans(claim_text), evidence_text, [evidence_text], min_support
    )
    penalties = sum(PENALTIES[f.code] for f in findings)
    if penalties == 0:
        score = round(0.5 + 0.5 * cov, 4)
        reason = f"{matched}/{total} content terms grounded; numeric, quote and polarity checks passed"
    else:
        score = round(max(0.05, 1.0 - penalties), 4)
        reason = "; ".join(f.message for f in findings)
    return score, reason


def evidence_text_for(claim: Claim, corpus: Corpus) -> str:
    """Join the text of every resolved cited passage for a claim."""
    texts = []
    for cid in claim.cited_ids:
        p = corpus.get(cid)
        if p is not None:
            texts.append(p.text)
    return " ".join(texts)


def claim_tokens_summary(claim: Claim) -> int:
    return len(content_tokens(claim.text))
