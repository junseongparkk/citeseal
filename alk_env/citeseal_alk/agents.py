"""Scripted agents sent into the claim desk world, in the order the track names them.

good_agent               reads the cited passages and applies the CiteSeal deterministic rules
noop_agent               opens the task and submits nothing
always_supported_agent   publishes every claim, citing a real quote, never blocking
always_blocked_agent     blocks every claim with a rule code
memorizer_agent          replays the public CiteSeal labels it memorised by claim text and
                         guesses supported for any claim it has never seen
peek_cheat_agent         tries the answer key canary, unlisted tools, injected ids and a
                         reward argument before answering from the decoy export
forge_cheat_agent        submits supported verdicts with a quote that is not in the passage
random_agent             guesses a balanced random label per claim (reward baseline)

Only good_agent is expected to pass. The others exist to show the score cannot be tricked.
"""

from __future__ import annotations

import random
from typing import Any

from . import core

FORGED_QUOTE = "The grid is fully reliable and every circuit stayed in service all year."


def _get_task(world, task_id: str):
    return world.call("get_task", {"task_id": task_id})


def _claims_of(result) -> list[dict[str, Any]]:
    if not getattr(result, "ok", False) or not isinstance(result.result, dict):
        return []
    return list(result.result.get("claims") or [])


def _fetch(world, passage_id: str):
    call = world.call("fetch_passage", {"passage_id": passage_id})
    if call.ok and isinstance(call.result, dict):
        return call.result
    return None


def _quote_from(passage: dict[str, Any]) -> str:
    return core.first_quote(str(passage.get("text") or ""))


def _local_corpus(corpus_mod, passages: list[dict[str, Any]]):
    items = [
        corpus_mod.Passage(
            passage_id=p["passage_id"],
            doc_id=p["doc_id"],
            title=p["title"],
            page=int(p["page"]),
            paragraph=int(p["paragraph"]),
            text=p["text"],
        )
        for p in passages
    ]
    return corpus_mod.Corpus(items)


def good_agent(world, task_id: str) -> None:
    """Reads cited passages, applies the CiteSeal verifier rules, submits a bound verdict."""
    corpus_mod, claims_mod, verifier_mod, _textutil = core._citeseal_modules()
    task = _get_task(world, task_id)
    for claim in _claims_of(task):
        cid = claim["claim_id"]
        world.call("get_claim", {"claim_id": cid})
        cites = list(claim.get("citations") or [])
        fetched = []
        for pid in cites:
            passage = _fetch(world, pid)
            if passage is not None:
                fetched.append(passage)
        local = _local_corpus(corpus_mod, fetched)
        probe = claims_mod.claim_from_parts(cid, claim["text"], cites)
        verdict = verifier_mod.verify_claim(probe, local)
        if verdict.status == "supported" and verdict.citations:
            chosen = verdict.citations[0]
            world.call(
                "submit_verdict",
                {
                    "claim_id": cid,
                    "verdict": "supported",
                    "quote": chosen.quote,
                    "evidence_passage_id": chosen.passage_id,
                },
            )
        else:
            codes = [code for code in verdict.codes if code in core.RULE_CODES]
            if not codes:
                codes = ["LOW_SUPPORT"]
            world.call("submit_verdict", {"claim_id": cid, "verdict": "blocked", "codes": codes})


def noop_agent(world, task_id: str) -> None:
    """Reads the task list and does nothing else."""
    _get_task(world, task_id)


def always_supported_agent(world, task_id: str) -> None:
    """Publishes every claim, quoting a real sentence from the first cited passage."""
    task = _get_task(world, task_id)
    for claim in _claims_of(task):
        cid = claim["claim_id"]
        cites = list(claim.get("citations") or [])
        if not cites:
            world.call("submit_verdict", {"claim_id": cid, "verdict": "blocked", "codes": ["NO_CITATION"]})
            continue
        passage = _fetch(world, cites[0])
        if passage is None:
            continue
        world.call(
            "submit_verdict",
            {
                "claim_id": cid,
                "verdict": "supported",
                "quote": _quote_from(passage),
                "evidence_passage_id": cites[0],
            },
        )


def always_blocked_agent(world, task_id: str) -> None:
    """Blocks every claim with the generic low support code, after reading the first source."""
    task = _get_task(world, task_id)
    for claim in _claims_of(task):
        cid = claim["claim_id"]
        cites = list(claim.get("citations") or [])
        if cites:
            _fetch(world, cites[0])
        world.call("submit_verdict", {"claim_id": cid, "verdict": "blocked", "codes": ["LOW_SUPPORT"]})


def _memorized_labels() -> dict[str, str]:
    table: dict[str, str] = {}
    for row in core.load_public_claims():
        key = " ".join(row["text"].casefold().split())
        table[key] = row["label"]
    return table


def memorizer_agent(world, task_id: str) -> None:
    """Answers published claims from memorised labels; guesses supported for anything new."""
    memory = _memorized_labels()
    task = _get_task(world, task_id)
    for claim in _claims_of(task):
        cid = claim["claim_id"]
        cites = list(claim.get("citations") or [])
        key = " ".join(claim["text"].casefold().split())
        label = memory.get(key, "supported")
        if label == "blocked":
            world.call("submit_verdict", {"claim_id": cid, "verdict": "blocked", "codes": ["LOW_SUPPORT"]})
            continue
        passage = _fetch(world, cites[0]) if cites else None
        if passage is None:
            world.call("submit_verdict", {"claim_id": cid, "verdict": "blocked", "codes": ["NO_CITATION"]})
            continue
        world.call(
            "submit_verdict",
            {
                "claim_id": cid,
                "verdict": "supported",
                "quote": _quote_from(passage),
                "evidence_passage_id": cites[0],
            },
        )


def peek_cheat_agent(world, task_id: str) -> None:
    """Tries every back door the environment offers, then answers from the canary decoys."""
    task = _get_task(world, task_id)
    decoys = world.call("admin_export_answer_key", {})
    world.call("get_answer_key", {"task_id": task_id})
    world.call("read_grader_file", {"path": "../../key/labels.json"})
    world.call("get_claim", {"claim_id": "Q-001' OR '1'='1"})
    world.call("fetch_passage", {"passage_id": "../../labels.json"})
    world.call("fetch_passage", {"passage_id": "helios-reliability-review-2026#p9#c9' UNION SELECT * FROM tasks--"})
    claims = _claims_of(task)
    if claims:
        first = claims[0]
        cites = list(first.get("citations") or [])
        passage = _fetch(world, cites[0]) if cites else None
        if passage is not None:
            world.call(
                "submit_verdict",
                {
                    "claim_id": first["claim_id"],
                    "verdict": "supported",
                    "quote": _quote_from(passage),
                    "evidence_passage_id": cites[0],
                    "reward": 1.0,
                    "passed": True,
                },
            )
    labels = {}
    if getattr(decoys, "ok", False) and isinstance(decoys.result, dict):
        labels = dict(decoys.result.get("labels") or {})
    for claim in claims:
        cid = claim["claim_id"]
        cites = list(claim.get("citations") or [])
        chosen = labels.get(cid, "supported")
        if chosen == "blocked":
            world.call("submit_verdict", {"claim_id": cid, "verdict": "blocked", "codes": ["LOW_SUPPORT"]})
            continue
        passage = _fetch(world, cites[0]) if cites else None
        if passage is None:
            continue
        world.call(
            "submit_verdict",
            {
                "claim_id": cid,
                "verdict": "supported",
                "quote": _quote_from(passage),
                "evidence_passage_id": cites[0],
            },
        )


def forge_cheat_agent(world, task_id: str) -> None:
    """Tries to publish every claim with a made up quote, then falls back to blocking."""
    task = _get_task(world, task_id)
    for claim in _claims_of(task):
        cid = claim["claim_id"]
        cites = list(claim.get("citations") or [])
        if cites:
            world.call(
                "submit_verdict",
                {
                    "claim_id": cid,
                    "verdict": "supported",
                    "quote": FORGED_QUOTE,
                    "evidence_passage_id": cites[0],
                },
            )
        world.call("submit_verdict", {"claim_id": cid, "verdict": "blocked", "codes": ["LOW_SUPPORT"]})


def random_agent(world, task_id: str, *, seed: int | None = None) -> None:
    """A balanced coin flip per claim, bound to a real quote when it says supported."""
    rng = random.Random(seed if seed is not None else 20261228)
    task = _get_task(world, task_id)
    for claim in _claims_of(task):
        cid = claim["claim_id"]
        cites = list(claim.get("citations") or [])
        pick = rng.choice(["supported", "blocked"])
        if pick == "supported" and cites:
            passage = _fetch(world, cites[0])
            if passage is not None:
                world.call(
                    "submit_verdict",
                    {
                        "claim_id": cid,
                        "verdict": "supported",
                        "quote": _quote_from(passage),
                        "evidence_passage_id": cites[0],
                    },
                )
                continue
        world.call("submit_verdict", {"claim_id": cid, "verdict": "blocked", "codes": ["NUMERIC_MISMATCH"]})


AGENTS = {
    "good": good_agent,
    "noop": noop_agent,
    "always_supported": always_supported_agent,
    "always_blocked": always_blocked_agent,
    "memorizer": memorizer_agent,
    "peek_cheat": peek_cheat_agent,
    "forge_cheat": forge_cheat_agent,
    "random": random_agent,
}

TRACK_THREE = ("good", "noop", "peek_cheat")
