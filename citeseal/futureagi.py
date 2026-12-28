"""Future AGI adapter: traceAI (observe) + ai-evaluation (evaluate) + guard policy.

Two modes, same contract:

``futureagi``
    The Future AGI ``ai-evaluation`` package is importable. The guard calls
    ``fi.evals.evaluate("faithfulness", output=claim, context=passage)`` -- the exact call
    in the participant guide. Without a ``model=`` argument the evaluation runs in the
    Future AGI local engine that ships inside ``ai-evaluation`` (no account, no key, no
    network call). Setting ``CITESEAL_FA_MODEL=turing_flash`` (or another Turing model)
    together with ``FI_API_KEY`` and ``FI_SECRET_KEY`` sends the same call to Future AGI's
    hosted Turing engine instead (Future AGI Cloud, or a self-hosted Enterprise licence).

    Tracing is separate: when ``fi-instrumentation-otel`` is importable and a collector is
    configured (``FI_TRACES_URL``, e.g. ``http://localhost:4318`` on a self-hosted Future
    AGI install, or ``FI_BASE_URL`` / Cloud keys), ``TraceSession`` registers a traceAI
    tracer (``fi_instrumentation.register(project_name=..., project_type=ProjectType.OBSERVE)``)
    and every span is exported with it. Without a configured collector the trace stays in
    the local JSON Lines file and nothing is sent over the network.

``offline``
    Either ``CITESEAL_GUARD=offline`` or the Future AGI package is not installed: the
    deterministic offline faithfulness scorer stands in for the hosted evaluation and a
    local JSONL span recorder stands in for traceAI. Results are labelled with
    ``engine`` / ``exporter`` so offline runs are never presented as Future AGI calls.
"""

from __future__ import annotations

import importlib.metadata
import importlib.util
import os
import sys
import warnings
from dataclasses import dataclass
from typing import Optional

from .guard import DEFAULT_THRESHOLD, offline_faithfulness
from .models import GuardResult
from .tracing import _has_module, traceai_endpoint, traceai_available
from .verifier import DEFAULT_MIN_SUPPORT

OFFLINE_GUARD_ENGINE = "offline.deterministic"


def _package_version(name: str) -> Optional[str]:
    try:
        return importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:
        return None


def fi_evals_available() -> bool:
    """True when the Future AGI ``ai-evaluation`` package (``fi.evals``) can be imported."""
    return _has_module("fi.evals")


@dataclass
class FutureAGIConfig:
    api_key: Optional[str] = None
    secret_key: Optional[str] = None
    base_url: Optional[str] = None
    project_name: str = "citeseal"
    eval_name: str = "faithfulness"
    # Empty = Future AGI local engine (ai-evaluation, the participant guide's call).
    # "turing_flash" / "turing_small" / "turing_large" = hosted Turing engine
    # (Future AGI Cloud, or a self-hosted install with an Enterprise licence).
    model: str = ""
    threshold: float = DEFAULT_THRESHOLD
    min_support: float = DEFAULT_MIN_SUPPORT
    # "auto" (default): Future AGI when ai-evaluation is importable, else offline.
    # "offline": always use the built-in deterministic guard (reproducible stdlib runs).
    guard_preference: str = "auto"

    @classmethod
    def from_env(cls, env: Optional[dict] = None) -> "FutureAGIConfig":
        env = os.environ if env is None else env
        return cls(
            api_key=(env.get("FI_API_KEY") or "").strip() or None,
            secret_key=(env.get("FI_SECRET_KEY") or "").strip() or None,
            base_url=(env.get("FI_BASE_URL") or "").strip() or None,
            project_name=(env.get("CITESEAL_FA_PROJECT") or "citeseal").strip(),
            eval_name=(env.get("CITESEAL_FA_EVAL") or "faithfulness").strip(),
            model=(env.get("CITESEAL_FA_MODEL") or "").strip(),
            guard_preference=((env.get("CITESEAL_GUARD") or "auto").strip().lower() or "auto"),
        )


class FutureAGIBridge:
    """Single seam between CiteSeal and Future AGI."""

    def __init__(self, config: Optional[FutureAGIConfig] = None, mode: Optional[str] = None):
        self.config = config or FutureAGIConfig.from_env()
        self._mode = mode or self.detect_mode()

    def detect_mode(self) -> str:
        if self.config.guard_preference == "offline":
            return "offline"
        if fi_evals_available():
            return "futureagi"
        return "offline"

    @property
    def mode(self) -> str:
        return self._mode

    @property
    def hosted_ready(self) -> bool:
        """True when the hosted Turing engine is selected and its credentials are present."""
        return bool(
            self.config.model
            and self.config.model.lower().startswith("turing")
            and self.config.api_key
            and self.config.secret_key
        )

    @property
    def engine_name(self) -> str:
        """Guard engine label written into receipts and bench reports."""
        if self.mode != "futureagi":
            return OFFLINE_GUARD_ENGINE
        if self.hosted_ready:
            return f"futureagi.{self.config.model}.{self.config.eval_name}"
        return f"futureagi.local.{self.config.eval_name}"

    def status(self) -> dict:
        """Safe status summary; never includes credential values."""
        endpoint = traceai_endpoint()
        trace_exporter = "futureagi.traceai" if (traceai_available() and endpoint) else "local.jsonl"
        return {
            "mode": self.mode,
            "guard_engine": self.engine_name,
            "guard_setting": self.config.guard_preference,
            "fi_api_key_set": bool(self.config.api_key),
            "fi_secret_key_set": bool(self.config.secret_key),
            "fi_base_url": self.config.base_url or "https://api.futureagi.com",
            "fi_evals_installed": fi_evals_available(),
            "ai_evaluation_version": _package_version("ai-evaluation"),
            "fi_instrumentation_installed": _has_module("fi_instrumentation"),
            "fi_instrumentation_version": _package_version("fi-instrumentation-otel"),
            "traceai_openai_installed": _has_module("traceai_openai"),
            "openai_installed": _has_module("openai"),
            "trace_exporter": trace_exporter,
            "trace_endpoint": endpoint or "",
            "project_name": self.config.project_name,
            "eval_name": self.config.eval_name,
            "eval_model": self.config.model or "local",
            "hosted_turing_ready": self.hosted_ready,
            "threshold": self.config.threshold,
        }

    def _evaluate_hosted(self, evaluate, output: str, context: str):
        return evaluate(
            self.config.eval_name,
            output=output,
            context=context,
            model=self.config.model,
            fi_api_key=self.config.api_key,
            fi_secret_key=self.config.secret_key,
            fi_base_url=self.config.base_url,
        )

    def _evaluate_local(self, evaluate, output: str, context: str):
        # The participant guide's call: no model=, so ai-evaluation runs the metric in
        # its own local engine. No key, account or network call is involved.
        return evaluate(self.config.eval_name, output=output, context=context)

    def evaluate_faithfulness(
        self,
        output: str,
        context: str,
        *,
        threshold: Optional[float] = None,
        min_support: Optional[float] = None,
    ) -> GuardResult:
        """Score how well ``output`` is grounded in ``context`` (Future AGI or offline)."""
        threshold = self.config.threshold if threshold is None else threshold
        min_support = self.config.min_support if min_support is None else min_support

        if self.mode == "futureagi":
            hosted = self.hosted_ready
            engine = (
                f"futureagi.{self.config.model}.{self.config.eval_name}"
                if hosted
                else f"futureagi.local.{self.config.eval_name}"
            )
            try:
                from fi.evals import evaluate  # type: ignore

                with warnings.catch_warnings():
                    # ai-evaluation's local engine warns on every call when its optional NLI
                    # model (the nli extra: torch + transformers) is not installed and it
                    # falls back to its word-overlap heuristic. The fallback is documented
                    # in docs/eval-report.md section 7.4; suppress the per-claim repeat.
                    warnings.filterwarnings("ignore", message="NLI model not available.*")
                    if hosted:
                        res = self._evaluate_hosted(evaluate, output, context)
                    else:
                        res = self._evaluate_local(evaluate, output, context)
                raw_score = getattr(res, "score", None)
                score = float(raw_score) if raw_score is not None else 0.0
                score = max(0.0, min(1.0, score))
                sdk_passed = getattr(res, "passed", None)
                status = getattr(res, "status", None)
                completed = status in (None, "completed", "success")
                passed = score >= threshold and (sdk_passed is not False) and completed
                reason = (getattr(res, "reason", "") or "")
                error = getattr(res, "error", None)
                if error:
                    reason = (reason + " | " + str(error)).strip(" |")
                return GuardResult(
                    engine=engine,
                    eval_name=self.config.eval_name,
                    score=round(score, 4),
                    passed=bool(passed),
                    reason=reason[:300],
                    threshold=threshold,
                    latency_ms=float(getattr(res, "latency_ms", 0.0) or 0.0),
                )
            except Exception as exc:  # network, auth or response error -> transparent fallback
                offline = offline_faithfulness(
                    output,
                    context,
                    threshold=threshold,
                    eval_name=self.config.eval_name,
                    min_support=min_support,
                )
                offline.fallback_from = f"futureagi:{type(exc).__name__}"
                offline.reason = (offline.reason + " | futureagi error: " + str(exc)[:140]).strip()
                return offline

        return offline_faithfulness(
            output,
            context,
            threshold=threshold,
            eval_name=self.config.eval_name,
            min_support=min_support,
        )
