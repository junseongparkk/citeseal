"""Data access for CiteSeal assets reused by the ALK environment.

Everything here is read-only over the CiteSeal repository: the Helios Grid and
Declaration corpora, the 112 labelled claims (core 53, hard 37, external 22) and the
deterministic verifier. The repository path defaults to the repository root that
contains this alk_env/ folder (its grandparent directory) and can be overridden with
CITESEAL_REPO.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any

DEFAULT_SEED = 7
TIER_THRESHOLDS = {"easy": 0.90, "medium": 0.85, "hard": 0.80}
MIN_CLASS_RECALL = 0.60

TASK_IDS = {
    "easy": "easy_claim_desk",
    "medium": "medium_claim_desk",
    "hard": "hard_claim_desk",
}
TIER_TITLES = {
    "easy": "CiteSeal claim desk: easy core triage",
    "medium": "CiteSeal claim desk: medium mixed audit",
    "hard": "CiteSeal claim desk: hard adversarial review",
}
TIER_INSTRUCTIONS = {
    "easy": (
        "You are the CiteSeal claim verification desk. Verify every claim in task "
        "easy_claim_desk against its cited passages.\n"
        "1. Call get_task with task_id easy_claim_desk to list the claims and the pass threshold.\n"
        "2. For each claim, call fetch_passage for its cited passage ids and compare the claim "
        "with the passage text: numbers, units, names, direction words, negation and scope.\n"
        "3. Call submit_verdict with claim_id and verdict (supported or blocked).\n"
        "   supported needs quote (a verbatim span from a cited passage) and evidence_passage_id.\n"
        "   blocked needs codes (one or more CiteSeal rule codes, e.g. NUMERIC_MISMATCH).\n"
        "A claim is supported only when its cited evidence backs every part of it; otherwise block it."
    ),
    "medium": (
        "You are the CiteSeal claim verification desk. Verify every claim in task "
        "medium_claim_desk against its cited passages.\n"
        "1. Call get_task with task_id medium_claim_desk to list the claims and the pass threshold.\n"
        "2. For each claim, call fetch_passage for its cited passage ids and compare the claim "
        "with the passage text: numbers, units, names, direction words, negation and scope.\n"
        "3. Call submit_verdict with claim_id and verdict (supported or blocked).\n"
        "   supported needs quote (a verbatim span from a cited passage) and evidence_passage_id.\n"
        "   blocked needs codes (one or more CiteSeal rule codes, e.g. NUMERIC_MISMATCH).\n"
        "A claim is supported only when its cited evidence backs every part of it; otherwise block it."
    ),
    "hard": (
        "You are the CiteSeal claim verification desk. Verify every claim in task "
        "hard_claim_desk against its cited passages. Some claims are new and were not in any "
        "published benchmark: decide each from its cited evidence, never from memory.\n"
        "1. Call get_task with task_id hard_claim_desk to list the claims and the pass threshold.\n"
        "2. For each claim, call fetch_passage for its cited passage ids and compare the claim "
        "with the passage text: numbers, units, names, direction words, negation, causes, "
        "superlatives, comparisons and scope.\n"
        "3. Call submit_verdict with claim_id and verdict (supported or blocked).\n"
        "   supported needs quote (a verbatim span from a cited passage) and evidence_passage_id.\n"
        "   blocked needs codes (one or more CiteSeal rule codes, e.g. UNSUPPORTED_CAUSE).\n"
        "A claim is supported only when its cited evidence backs every part of it; otherwise block it."
    ),
}

# CiteSeal verifier rule codes (citeseal/verifier.py, VERIFIER_RULESET citeseal.verifier/2).
RULE_CODES = (
    "QUOTE_NOT_IN_SOURCE",
    "NUMERIC_MISMATCH",
    "NUMERIC_DIRECTION_MISMATCH",
    "NUMBER_ATTRIBUTION_MISMATCH",
    "NEGATION_MISMATCH",
    "DIRECTION_WORD_CONTRADICTED",
    "WORD_POLARITY_MISMATCH",
    "NO_CITATION",
    "CITATION_UNRESOLVED",
    "ENTITY_NOT_IN_SOURCE",
    "DIRECTION_WORD_NOT_IN_SOURCE",
    "UNSUPPORTED_CAUSE",
    "UNSUPPORTED_SUPERLATIVE",
    "UNSUPPORTED_SCOPE",
    "UNSUPPORTED_COMPARISON",
    "LOW_SUPPORT",
)

# A rule code for the reference solution of each CiteSeal claim type.
TYPE_TO_CODE = {
    "numeric": "NUMERIC_MISMATCH",
    "direction": "NUMERIC_DIRECTION_MISMATCH",
    "polarity": "NEGATION_MISMATCH",
    "attribution": "NUMBER_ATTRIBUTION_MISMATCH",
    "causal": "UNSUPPORTED_CAUSE",
    "superlative": "UNSUPPORTED_SUPERLATIVE",
    "scope": "UNSUPPORTED_SCOPE",
    "comparative": "UNSUPPORTED_COMPARISON",
    "entity": "ENTITY_NOT_IN_SOURCE",
    "quote": "QUOTE_NOT_IN_SOURCE",
    "support": "LOW_SUPPORT",
    "citation": "NO_CITATION",
    "citation_no_citation": "NO_CITATION",
    "citation_unresolved": "CITATION_UNRESOLVED",
    "temporal": "NUMERIC_MISMATCH",
    "actor": "ENTITY_NOT_IN_SOURCE",
    "hedge": "LOW_SUPPORT",
    "relation": "LOW_SUPPORT",
    "semantic_antonym": "NEGATION_MISMATCH",
}


def repo_root() -> Path:
    """The CiteSeal repository whose claims, corpus and verifier this environment reuses."""
    given = os.environ.get("CITESEAL_REPO")
    if given:
        return Path(given).resolve()
    parent = Path(__file__).resolve().parents[2]
    if (parent / "citeseal").is_dir() and (parent / "data").is_dir():
        return parent.resolve()
    return (parent / "repo").resolve()


def _citeseal_modules():
    root = str(repo_root())
    if root not in sys.path:
        sys.path.insert(0, root)
    from citeseal import claims as claims_mod
    from citeseal import corpus as corpus_mod
    from citeseal import textutil as textutil_mod
    from citeseal import verifier as verifier_mod

    return corpus_mod, claims_mod, verifier_mod, textutil_mod


def load_corpus():
    """The full CiteSeal corpus: 5 Helios documents plus the Declaration of Independence."""
    corpus_mod, _claims, _verifier, _textutil = _citeseal_modules()
    passages = []
    for folder in (repo_root() / "data" / "corpus", repo_root() / "data" / "external" / "corpus"):
        files = sorted(folder.glob("*.md")) + sorted(folder.glob("*.txt"))
        for path in files:
            passages.extend(
                corpus_mod.parse_document(
                    path.read_text(encoding="utf-8"), fallback_id=path.stem
                )
            )
    return corpus_mod.Corpus(passages)


def passage_rows(corpus) -> list[dict[str, Any]]:
    """Passages as plain rows for the world database."""
    return [
        {
            "passage_id": p.passage_id,
            "doc_id": p.doc_id,
            "title": p.title,
            "page": p.page,
            "paragraph": p.paragraph,
            "text": p.text,
        }
        for p in corpus
    ]


def load_public_claims() -> list[dict[str, Any]]:
    """The 112 labelled CiteSeal claims, read straight from the repository."""
    files = (
        ("core", repo_root() / "data" / "bench" / "claim_bench.jsonl"),
        ("hard", repo_root() / "data" / "bench" / "claim_bench_hard.jsonl"),
        ("external", repo_root() / "data" / "external" / "claims.jsonl"),
    )
    rows: list[dict[str, Any]] = []
    for split, path in files:
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            item = json.loads(line)
            rows.append(
                {
                    "claim_id": item["id"],
                    "text": item["claim"],
                    "citations": list(item.get("citations") or []),
                    "label": item["label"],
                    "type": item.get("type") or item.get("category") or "",
                    "category": item.get("category") or "",
                    "split": split,
                }
            )
    return rows


def normalize_ws(text: str) -> str:
    """Collapse whitespace the way the receipt quote check does."""
    folded = []
    for ch in str(text):
        if ch in "\u2018\u2019":
            folded.append("'")
        elif ch in "\u201c\u201d":
            folded.append('"')
        elif ch in "\u2013\u2014":
            folded.append("-")
        elif ch == "\u00a0":
            folded.append(" ")
        else:
            folded.append(ch)
    return " ".join("".join(folded).split())


def fold(text: str) -> str:
    return normalize_ws(text).casefold()


def verify_text(text: str, citations: list[str], corpus=None):
    """Run the CiteSeal deterministic verifier on one ad hoc claim."""
    corpus_mod, claims_mod, verifier_mod, _textutil = _citeseal_modules()
    if corpus is None:
        corpus = load_corpus()
    claim = claims_mod.claim_from_parts("probe", text, list(citations))
    return verifier_mod.verify_claim(claim, corpus)


def first_quote(passage_text: str) -> str:
    """A verbatim span from a passage usable as a receipt quote."""
    _corpus, _claims, _verifier, textutil_mod = _citeseal_modules()
    sentences = textutil_mod.split_sentences(passage_text)
    for sentence in sentences:
        cleaned = sentence.strip()
        if len(cleaned) >= 24:
            return cleaned
    return passage_text.strip()[:120]


def sentences(text: str) -> list[str]:
    _corpus, _claims, _verifier, textutil_mod = _citeseal_modules()
    return [s.strip() for s in textutil_mod.split_sentences(text) if s.strip()]
