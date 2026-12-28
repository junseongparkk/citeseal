"""Guard layer: the faithfulness check a claim must pass before it is published.

The live implementation calls Future AGI's ``fi.evals.evaluate`` (see
``citeseal.futureagi``). The offline implementation below applies the same contract (``score`` in [0, 1], ``passed`` against a threshold, and a short
reason) using the deterministic grounding scorer, so the whole pipeline runs without credentials.
"""

from __future__ import annotations

from .models import GuardResult
from .verifier import DEFAULT_MIN_SUPPORT, grounding_score

DEFAULT_THRESHOLD = 0.60


def offline_faithfulness(
    output: str,
    context: str,
    *,
    threshold: float = DEFAULT_THRESHOLD,
    eval_name: str = "faithfulness",
    min_support: float = DEFAULT_MIN_SUPPORT,
) -> GuardResult:
    """Deterministic offline equivalent of a faithfulness evaluation."""
    score, reason = grounding_score(output, context, min_support=min_support)
    return GuardResult(
        engine="offline.deterministic",
        eval_name=eval_name,
        score=score,
        passed=score >= threshold,
        reason=reason,
        threshold=threshold,
    )
