"""Labelled claim benchmark: measures how well the gate blocks bad claims and keeps good ones.

Every metric and its denominator is written into the report under ``definitions`` so a reader
does not have to guess what ``leak``, ``false-block`` or ``repair`` mean:

* ``leak``: a claim labelled ``blocked`` that the gate published (fn_leaked).
* ``false-block``: a claim labelled ``supported`` that the gate blocked (fp_overblocked).
* ``repair``: a contradicted claim replaced by the source's own sentence from a cited
                     passage, re-verified and passed through the guard again. The repair
                     denominator is the set of *contradicted* blocked-label claims (not all
                     blocked-label claims); repair is offered only when the cited source
                     sentence covers >= repair_min_coverage (0.60) of the claim's content terms.
* ``outcomes``: mutually exclusive per-claim outcomes (published as written, repaired from
                     source, blocked/held) that sum to n.

The runner also breaks the result down per claim ``type`` (numeric, quote, polarity, direction,
attribution, temporal, entity, citation, support, causal, superlative, comparative, scope, ...)
so failures are visible by kind instead of only in aggregate.

The guard is the deterministic offline scorer by default. Pass a ``bridge`` (a
``citeseal.futureagi.FutureAGIBridge``) to score every claim with the configured guard instead:
in ``futureagi`` mode that calls ``fi.evals.evaluate`` per claim, and the engine is recorded on
each result (``guard_engine``, ``guard_score``, ``guard_passed``).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Iterable, Optional

from .claims import claim_from_parts
from .corpus import Corpus
from .guard import DEFAULT_THRESHOLD, offline_faithfulness
from .textutil import coverage
from .verifier import (
    DEFAULT_MIN_SUPPORT,
    DIRECTION_WORD_CONTRADICTED,
    DIRECTION_WORD_NOT_IN_SOURCE,
    NUMBER_ATTRIBUTION_MISMATCH,
    NUMERIC_DIRECTION_MISMATCH,
    UNSUPPORTED_CAUSE,
    UNSUPPORTED_COMPARISON,
    UNSUPPORTED_SCOPE,
    UNSUPPORTED_SUPERLATIVE,
    WORD_POLARITY_MISMATCH,
    evidence_text_for,
    verify_claim,
)

REPAIR_MIN_COVERAGE = 0.60

# Rule families added after the first verifier (docs/eval-report.md section 5).
ABLATION_ORIGINAL_SIX = ["H01", "H02", "H03", "H04", "H05", "H06"]
DIRECTION_RULES = [
    NUMERIC_DIRECTION_MISMATCH,
    NUMBER_ATTRIBUTION_MISMATCH,
    WORD_POLARITY_MISMATCH,
    DIRECTION_WORD_CONTRADICTED,
    DIRECTION_WORD_NOT_IN_SOURCE,
]
CAUSAL_SCOPE_RULES = [
    UNSUPPORTED_CAUSE,
    UNSUPPORTED_SUPERLATIVE,
    UNSUPPORTED_SCOPE,
    UNSUPPORTED_COMPARISON,
]
ABLATION_STAGES = [
    {
        "stage": "base",
        "label": "first verifier: quote, number, negation, entity, citation, lexical support",
        "added_rules": [],
        "disabled_rules": DIRECTION_RULES + CAUSAL_SCOPE_RULES,
    },
    {
        "stage": "direction",
        "label": "+ direction, year attribution, polarity, change words",
        "added_rules": DIRECTION_RULES,
        "disabled_rules": CAUSAL_SCOPE_RULES,
    },
    {
        "stage": "full",
        "label": "+ cause, superlative, scope, comparison (all 16 rule codes)",
        "added_rules": CAUSAL_SCOPE_RULES,
        "disabled_rules": [],
    },
]

DEFINITIONS = {
    "positive_class": "blocked-label claim: the class the gate is meant to reject; leak = FN/(TP+FN) and false-block = FP/(FP+TN) are measured against it",
    "tp_blocked": "blocked-label claim that the gate blocked (correct rejection); includes claims later repaired from the source sentence",
    "fn_leaked": "blocked-label claim that the gate published as written (leak)",
    "fp_overblocked": "supported-label claim that the gate blocked (false block)",
    "tn_supported": "supported-label claim that the gate published (correct retention)",
    "accuracy": "(tp_blocked + tn_supported) / n",
    "precision_blocked": "tp_blocked / (tp_blocked + fp_overblocked) : of the claims the gate blocked, share that should be blocked",
    "recall_blocked": "tp_blocked / (tp_blocked + fn_leaked) : of the claims that should be blocked, share the gate blocked",
    "f1_blocked": "harmonic mean of precision_blocked and recall_blocked",
    "precision_supported": "tn_supported / (tn_supported + fn_leaked) : of the claims the gate published, share that should be published",
    "recall_supported": "tn_supported / (tn_supported + fp_overblocked) : of the claims that should be published, share the gate published",
    "f1_supported": "harmonic mean of precision_supported and recall_supported",
    "false_block_rate": "fp_overblocked / (fp_overblocked + tn_supported) = FP/(FP+TN): share of supported claims wrongly blocked",
    "leak_rate": "fn_leaked / (tp_blocked + fn_leaked) = FN/(TP+FN): share of blocked claims wrongly published",
    "contradicted_claims": "blocked-label claims whose verifier status is contradicted: the repair denominator (23 of the 32 blocked-label core claims; the other 9 are unsupported and are never repair candidates)",
    "repair_candidates": "contradicted claims whose best cited source quote covers >= repair_min_coverage (0.60) of the claim's content terms; contradicted claims below that coverage are not eligible and stay blocked",
    "repaired_source_sentence": "repair_candidates whose source quote re-verifies as supported and passes the guard (published as repaired)",
    "repair_rate": "repaired_source_sentence / contradicted_claims: share of contradicted claims replaced by the source's own sentence (denominator = contradicted claims, not all blocked-label claims)",
    "repair_reverify_rate": "repaired_source_sentence / repair_candidates: share of eligible source quotes that survive re-verification + guard",
    "outcomes": "mutually exclusive per-claim outcomes under the pipeline policy: published_as_written (accepted as written; includes leaks), repaired_from_source, blocked_held (not accepted and not repaired); the three counts sum to n",
}


def load_bench(path: str | Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with Path(path).open("r", encoding="utf-8") as fh:
        for line_no, line in enumerate(fh, start=1):
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"invalid JSON on line {line_no}: {exc}") from exc
            for key in ("id", "category", "label", "claim", "citations"):
                if key not in row:
                    raise ValueError(f"line {line_no}: missing '{key}'")
            if row["label"] not in ("supported", "blocked"):
                raise ValueError(f"line {line_no}: label must be 'supported' or 'blocked'")
            rows.append(row)
    return rows


def _ratio(numerator: float, denominator: float) -> float:
    # Six decimals keep the exact ratio, so any three-decimal display can be rounded from it
    # without double rounding (for example 49/53 = 0.924528 -> 0.925; 4/21 = 0.190476 -> 0.190).
    return round(numerator / denominator, 6) if denominator else 0.0


def _f1(precision: float, recall: float) -> float:
    return round(2 * precision * recall / (precision + recall), 6) if (precision + recall) else 0.0


def _guard_eval(text: str, evidence: str, bridge: Any, threshold: float, min_support: float):
    """Score one claim with the injected bridge when present, else the offline scorer."""
    if bridge is not None:
        return bridge.evaluate_faithfulness(
            text, evidence, threshold=threshold, min_support=min_support
        )
    return offline_faithfulness(text, evidence, threshold=threshold, min_support=min_support)


def _source_repair_outcome(
    claim,
    verdict,
    corpus: Corpus,
    *,
    threshold: float,
    min_support: float,
    repair_min_coverage: float = REPAIR_MIN_COVERAGE,
    bridge: Any = None,
    disabled_rules: Optional[set[str]] = None,
    guard: bool = True,
) -> tuple[bool, bool]:
    """Mirror of CiteSealPipeline._try_repair: return (candidate, verified_and_guarded)."""
    if verdict.status != "contradicted" or not verdict.citations:
        return False, False
    best_cit = None
    best_cov = -1.0
    for cit in verdict.citations:
        cov, _matched, _total = coverage(claim.text, cit.quote)
        if cov > best_cov:
            best_cov = cov
            best_cit = cit
    if best_cit is None or best_cov < repair_min_coverage:
        return False, False
    quote = best_cit.quote
    repaired = claim_from_parts(claim.claim_id, quote, [best_cit.passage_id], index=claim.index)
    rv = verify_claim(repaired, corpus, min_support=min_support, disabled_rules=disabled_rules)
    if not rv.supported:
        return True, False
    if bridge is None and not guard:
        return True, True
    rg = _guard_eval(quote, evidence_text_for(repaired, corpus), bridge, threshold, min_support)
    return True, bool(rg.passed)


def run_bench(
    rows: Iterable[dict[str, Any]],
    corpus: Corpus,
    *,
    min_support: float = DEFAULT_MIN_SUPPORT,
    threshold: float = DEFAULT_THRESHOLD,
    include_guard: bool = True,
    repair_min_coverage: float = REPAIR_MIN_COVERAGE,
    bridge: Any = None,
    disabled_rules: Optional[set[str]] = None,
) -> dict[str, Any]:
    """Score every labelled claim through verifier (+ guard) and aggregate."""
    frame = "blocked" if include_guard else "unsupported"
    guard_backend = (getattr(bridge, "mode", "offline") if bridge is not None else "offline")
    guard_label = "Future AGI guard" if guard_backend == "futureagi" else "offline guard"
    guard_engine = None
    if include_guard:
        guard_engine = getattr(bridge, "engine_name", None) if bridge is not None else "offline.deterministic"
    tp = fp = tn = fn = 0
    by_category: dict[str, dict[str, int]] = {}
    by_type: dict[str, dict[str, int]] = {}
    errors: list[dict[str, Any]] = []
    results: list[dict[str, Any]] = []
    repair_total = repair_candidates = repair_ok = 0
    repair_failed: list[str] = []

    for row in rows:
        claim = claim_from_parts(row["id"], row["claim"], list(row.get("citations") or []))
        verdict = verify_claim(claim, corpus, min_support=min_support, disabled_rules=disabled_rules)
        evidence = evidence_text_for(claim, corpus) if claim.cited_ids else ""
        guard = None
        if include_guard and evidence:
            guard = _guard_eval(claim.text, evidence, bridge, threshold, min_support)
        allowed = verdict.supported and (guard is None or guard.passed)
        predicted = "supported" if allowed else "blocked"
        truth = row["label"]
        correct = predicted == truth
        claim_type = row.get("type") or row["category"]

        cat = by_category.setdefault(row["category"], {"n": 0, "correct": 0})
        cat["n"] += 1
        cat["correct"] += int(correct)

        typ = by_type.setdefault(
            claim_type,
            {"n": 0, "correct": 0, "tp_blocked": 0, "fn_leaked": 0, "fp_overblocked": 0, "tn_supported": 0},
        )
        typ["n"] += 1
        typ["correct"] += int(correct)

        if truth == "blocked" and predicted == "blocked":
            tp += 1
            typ["tp_blocked"] += 1
        elif truth == "blocked" and predicted == "supported":
            fn += 1
            typ["fn_leaked"] += 1
        elif truth == "supported" and predicted == "blocked":
            fp += 1
            typ["fp_overblocked"] += 1
        else:
            tn += 1
            typ["tn_supported"] += 1

        repaired = False
        if truth == "blocked" and verdict.status == "contradicted":
            repair_total += 1
            candidate, repaired = _source_repair_outcome(
                claim, verdict, corpus, threshold=threshold, min_support=min_support,
                repair_min_coverage=repair_min_coverage, bridge=bridge, disabled_rules=disabled_rules,
                guard=include_guard,
            )
            repair_candidates += int(candidate)
            if repaired:
                repair_ok += 1
            else:
                repair_failed.append(row["id"])

        results.append(
            {
                "id": row["id"],
                "category": row["category"],
                "type": claim_type,
                "label": truth,
                "predicted": predicted,
                "correct": correct,
                "status": verdict.status,
                "codes": verdict.codes,
                "score": verdict.score,
                "coverage": verdict.coverage,
                "guard_engine": guard.engine if guard is not None else None,
                "guard_score": guard.score if guard is not None else None,
                "guard_passed": guard.passed if guard is not None else None,
                "guard_fallback_from": guard.fallback_from if guard is not None else None,
                "repair_possible": repaired if verdict.status == "contradicted" and truth == "blocked" else None,
            }
        )
        if not correct:
            errors.append(
                {
                    "id": row["id"],
                    "category": row["category"],
                    "type": claim_type,
                    "label": truth,
                    "predicted": predicted,
                    "claim": row["claim"],
                    "citations": row.get("citations") or [],
                    "status": verdict.status,
                    "codes": verdict.codes,
                    "score": verdict.score,
                    "coverage": verdict.coverage,
                    "guard_engine": guard.engine if guard is not None else None,
                    "guard_score": guard.score if guard is not None else None,
                    "guard_passed": guard.passed if guard is not None else None,
                    "guard_fallback_from": guard.fallback_from if guard is not None else None,
                }
            )

    total = tp + fp + tn + fn
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0
    accuracy = (tp + tn) / total if total else 0.0
    false_block_rate = fp / (fp + tn) if (fp + tn) else 0.0
    leak_rate = fn / (tp + fn) if (tp + fn) else 0.0
    precision_supported = tn / (tn + fn) if (tn + fn) else 0.0
    recall_supported = tn / (tn + fp) if (tn + fp) else 0.0
    bad_total = tp + fn

    for typ in by_type.values():
        n = typ["n"]
        typ["accuracy"] = _ratio(typ["correct"], n)
        blocked_total = typ["tp_blocked"] + typ["fn_leaked"]
        supported_total = typ["tn_supported"] + typ["fp_overblocked"]
        typ["leak_rate"] = _ratio(typ["fn_leaked"], blocked_total) if blocked_total else None
        typ["false_block_rate"] = _ratio(typ["fp_overblocked"], supported_total) if supported_total else None

    return {
        "config": {
            "n": total,
            "blocked_label": bad_total,
            "supported_label": tn + fp,
            "min_support": min_support,
            "guard_threshold": threshold,
            "guard_backend": guard_backend,
            "guard_engine": guard_engine,
            "disabled_rules": sorted(disabled_rules) if disabled_rules else [],
            "repair_min_coverage": repair_min_coverage,
            "include_guard": include_guard,
            "decision_rule": (
                f"predicted blocked unless verifier status == supported and {guard_label} passes"
                if include_guard
                else "predicted blocked unless verifier status == supported"
            ),
            "frame": frame,
        },
        "definitions": DEFINITIONS,
        "confusion": {"tp_blocked": tp, "fn_leaked": fn, "fp_overblocked": fp, "tn_supported": tn},
        "metrics": {
            "accuracy": round(accuracy, 6),
            "precision": round(precision, 6),
            "recall": round(recall, 6),
            "f1": round(f1, 6),
            "false_block_rate": round(false_block_rate, 6),
            "leak_rate": round(leak_rate, 6),
            "supported_retention": round(tn / (tn + fp), 6) if (tn + fp) else 0.0,
            "blocked_class": {
                "precision": round(precision, 6),
                "recall": round(recall, 6),
                "f1": round(f1, 6),
                "support": bad_total,
            },
            "supported_class": {
                "precision": round(precision_supported, 6),
                "recall": round(recall_supported, 6),
                "f1": _f1(precision_supported, recall_supported),
                "support": tn + fp,
            },
        },
        "repair": {
            "contradicted_claims": repair_total,
            "repair_candidates": repair_candidates,
            "repaired_source_sentence": repair_ok,
            "contradicted_not_eligible": repair_total - repair_candidates,
            "candidate_failed_reverify": repair_candidates - repair_ok,
            "repair_rate": _ratio(repair_ok, repair_total),
            "repair_reverify_rate": _ratio(repair_ok, repair_candidates),
            "not_repaired": sorted(repair_failed),
        },
        "outcomes": {
            "published_as_written": tn + fn,
            "repaired_from_source": repair_ok,
            "blocked_held": total - (tn + fn) - repair_ok,
        },
        "without_guard": {
            "note": "if every claim were published unchecked, this share of the test set would be wrong",
            "hallucinated_share": round(bad_total / total, 6) if total else 0.0,
            "count": bad_total,
        },
        "by_category": dict(sorted(by_category.items())),
        "by_type": dict(sorted(by_type.items())),
        "errors": errors,
        "results": results,
    }


def run_ablation(
    sets: dict[str, tuple[Iterable[dict[str, Any]], Corpus]],
    *,
    min_support: float = DEFAULT_MIN_SUPPORT,
    threshold: float = DEFAULT_THRESHOLD,
) -> dict[str, Any]:
    """Rule-family ablation: what did each rule family add to the verifier?

    Each stage runs the current verifier with the listed rule codes disabled (verifier only,
    guard off). ``sets`` maps a name to ``(rows, corpus)``; the hard slice's original six
    claims (H01-H06) are reported separately so the before/after progression is visible.
    """
    stages: list[dict[str, Any]] = []
    for spec in ABLATION_STAGES:
        disabled = set(spec["disabled_rules"]) or None
        stage_sets: dict[str, Any] = {}
        original_six = None
        for name, (rows, corpus) in sets.items():
            report = run_bench(
                rows, corpus,
                min_support=min_support, threshold=threshold,
                include_guard=False, disabled_rules=disabled,
            )
            conf = report["confusion"]
            stage_sets[name] = {
                "n": report["config"]["n"],
                "confusion": conf,
                "accuracy": report["metrics"]["accuracy"],
                "leak_rate": report["metrics"]["leak_rate"],
                "false_block_rate": report["metrics"]["false_block_rate"],
                "blocked_ids": [r["id"] for r in report["results"] if r["predicted"] == "blocked"],
                "leaked_ids": [r["id"] for r in report["results"] if r["predicted"] == "supported" and r["label"] == "blocked"],
            }
            by_id = {r["id"]: r["predicted"] for r in report["results"]}
            if all(cid in by_id for cid in ABLATION_ORIGINAL_SIX):
                original_six = {
                    "ids": ABLATION_ORIGINAL_SIX,
                    "blocked": sum(1 for cid in ABLATION_ORIGINAL_SIX if by_id[cid] == "blocked"),
                    "of": len(ABLATION_ORIGINAL_SIX),
                    "predicted": {cid: by_id[cid] for cid in ABLATION_ORIGINAL_SIX},
                }
        stages.append(
            {
                "stage": spec["stage"],
                "label": spec["label"],
                "added_rules": list(spec["added_rules"]),
                "disabled_rules": list(spec["disabled_rules"]),
                "sets": stage_sets,
                "original_six": original_six,
            }
        )
    return {
        "note": (
            "Rule-family ablation of the current verifier (guard off): each stage disables the "
            "listed rule codes. Reproduces docs/eval-report.md section 5: the original six hard "
            "claims (H01-H06) go from 0/6 blocked with the first verifier to 4/6 with the "
            "direction, attribution, polarity and change-word rules, to 6/6 with cause, "
            "superlative, scope and comparison; the expanded 37-claim slice moves 6/32 -> 12/32 "
            "-> 24/32 blocked-label claims blocked."
        ),
        "stages": stages,
    }
