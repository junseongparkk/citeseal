"""The three task tiers: which claims are seeded, their neutral ids and their ground truth.

Claim ids shown to the agent are neutral (Q-001 ...). The public CiteSeal ids (S01, C01,
H01, ED01 ...) reveal the label by their prefix, and the labels themselves are public, so
the world never sees them: only text and cited passage ids. The ground truth stays in the
tier spec on the grader side (and, for the ALK suite, in the reference solution).
"""

from __future__ import annotations

import random
from typing import Any

from . import core, variants

EASY_SUPPORTED = ["S01", "S02", "S03", "S04", "S05", "S06", "S07", "S08", "S09"]
EASY_BLOCKED = ["C01", "C02", "C03", "C07", "C09", "C14", "C18", "C21", "C23"]

MEDIUM_SUPPORTED = ["E01", "E02", "E03", "E04", "E05", "E06", "E07", "E08"]
MEDIUM_BLOCKED = ["ED01", "ED02", "ED03", "ED04", "ED05", "ED06", "ED07", "ED08"]

HARD_SUPPORTED = ["HS01", "HS02", "HS03", "HS04"]
HARD_BLOCKED = ["H01", "H04", "H05", "H06"]

UNSEEN_COUNTS = {"easy": (3, 3), "medium": (4, 4), "hard": (8, 8)}


def _public_map() -> dict[str, dict[str, Any]]:
    return {row["claim_id"]: row for row in core.load_public_claims()}


def _neutral(rows: list[dict[str, Any]], seed: int) -> list[dict[str, Any]]:
    """Assign neutral ids after a seeded shuffle so ids never hint at the label."""
    order = list(range(len(rows)))
    random.Random(seed * 104729 + 3).shuffle(order)
    out: list[dict[str, Any]] = []
    for position, index in enumerate(order, start=1):
        row = dict(rows[index])
        row["claim_id"] = f"Q-{position:03d}"
        out.append(row)
    return out


def tier_spec(
    tier: str,
    seed: int = core.DEFAULT_SEED,
    *,
    corpus=None,
    public: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Claims, labels and metadata for one tier and variant seed."""
    if tier not in core.TASK_IDS:
        raise ValueError(f"unknown tier {tier!r}")
    if corpus is None:
        corpus = core.load_corpus()
    if public is None:
        public = core.load_public_claims()
    pub = {row["claim_id"]: row for row in public}

    if tier == "easy":
        supported_ids, blocked_ids = EASY_SUPPORTED, EASY_BLOCKED
    elif tier == "medium":
        supported_ids, blocked_ids = MEDIUM_SUPPORTED, MEDIUM_BLOCKED
    else:
        supported_ids, blocked_ids = HARD_SUPPORTED, HARD_BLOCKED

    rows: list[dict[str, Any]] = []
    for source_id in supported_ids:
        item = pub[source_id]
        rows.append(
            {
                "text": item["text"],
                "citations": item["citations"],
                "label": "supported",
                "type": item["type"],
                "origin": "public",
                "source_id": source_id,
            }
        )
    for source_id in blocked_ids:
        item = pub[source_id]
        rows.append(
            {
                "text": item["text"],
                "citations": item["citations"],
                "label": "blocked",
                "type": item["type"],
                "origin": "public",
                "source_id": source_id,
            }
        )

    n_sup, n_blk = UNSEEN_COUNTS[tier]
    public_texts = {variants.norm_key(row["text"]) for row in public}
    unseen = variants.generate_variants(
        corpus,
        seed=seed,
        n_supported=n_sup,
        n_blocked=n_blk,
        public_texts=public_texts,
    )
    for item in unseen:
        rows.append(
            {
                "text": item["text"],
                "citations": list(item["citations"]),
                "label": item["label"],
                "type": item["type"],
                "origin": "unseen",
                "source_id": item["claim_id"],
            }
        )

    claims = _neutral(rows, seed)
    labels = {c["claim_id"]: c["label"] for c in claims}
    origins = {c["claim_id"]: c["origin"] for c in claims}
    return {
        "tier": tier,
        "task_id": core.TASK_IDS[tier],
        "seed": seed,
        "title": core.TIER_TITLES[tier],
        "instruction": core.TIER_INSTRUCTIONS[tier],
        "pass_threshold": core.TIER_THRESHOLDS[tier],
        "claims": claims,
        "labels": labels,
        "origins": origins,
    }


def world_claim_row(claim: dict[str, Any], task_id: str, index: int) -> dict[str, Any]:
    """The columns the agent-facing world holds. No label, type, origin or source id."""
    import json

    return {
        "claim_id": claim["claim_id"],
        "task_id": task_id,
        "idx": index,
        "text": claim["text"],
        "citations": json.dumps(claim["citations"], ensure_ascii=False),
    }
