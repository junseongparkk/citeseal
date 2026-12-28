"""The CiteSeal pipeline: retrieve -> generate -> decompose -> verify -> guard -> repair -> seal."""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime, timezone
from typing import Any, Optional

from .claims import decompose
from .corpus import Corpus, sha256_text
from .futureagi import FutureAGIBridge
from .ledger import build_receipt
from .models import Claim, GuardResult, Verdict
from .retriever import BM25Retriever
from .textutil import coverage
from .tracing import TraceSession, traceai_mode
from .verifier import (
    DEFAULT_MIN_SUPPORT,
    NO_CITATION,
    RULE_CODES,
    VERIFIER_RULESET,
    evidence_text_for,
    verify_claim,
)

GUARD_REJECTED = "GUARD_REJECTED"
REPAIR_HELD_OFF_TOPIC = "REPAIR_HELD_OFF_TOPIC"
RECOVERY_MIN_COVERAGE = 0.65
REPAIR_MIN_COVERAGE = 0.60
REPAIR_MIN_QUESTION_COVERAGE = 0.20


@dataclass
class PipelineConfig:
    top_k: int = 4
    min_support: float = DEFAULT_MIN_SUPPORT
    on_fail: str = "quote"  # "quote" repairs a contradicted claim with the source sentence; "block" drops it
    recovery_min_coverage: float = RECOVERY_MIN_COVERAGE
    repair_min_coverage: float = REPAIR_MIN_COVERAGE
    repair_min_question_coverage: float = REPAIR_MIN_QUESTION_COVERAGE

    def __post_init__(self) -> None:
        if self.on_fail not in ("quote", "block"):
            raise ValueError("on_fail must be 'quote' or 'block'")
        if not 0.0 < self.min_support <= 1.0:
            raise ValueError("min_support must be in (0, 1]")
        if self.top_k < 1:
            raise ValueError("top_k must be >= 1")
        if not 0.0 <= self.recovery_min_coverage <= 1.0 or not 0.0 <= self.repair_min_coverage <= 1.0:
            raise ValueError("coverage thresholds must be in [0, 1]")
        if not 0.0 <= self.repair_min_question_coverage <= 1.0:
            raise ValueError("repair_min_question_coverage must be in [0, 1]")


def utc_now_string() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class CiteSealPipeline:
    """End-to-end claim-verified question answering over one corpus."""

    def __init__(
        self,
        corpus: Corpus,
        bridge: Optional[FutureAGIBridge] = None,
        generator: Any = None,
        retriever: Optional[BM25Retriever] = None,
        config: Optional[PipelineConfig] = None,
    ):
        self.corpus = corpus
        self.bridge = bridge or FutureAGIBridge()
        self.generator = generator
        self.retriever = retriever or BM25Retriever(corpus)
        self.config = config or PipelineConfig()
        self.last_session: Optional[TraceSession] = None

    # ------------------------------------------------------------------ helpers
    def _recover(self, claim: Claim, hits: list) -> Optional[tuple[Claim, Verdict]]:
        """A claim with no citation can be re-cited if a retrieved passage clearly grounds it."""
        best: Optional[tuple[float, Claim, Verdict]] = None
        for passage, _score in hits:
            candidate = replace(claim, cited_ids=[passage.passage_id])
            v = verify_claim(candidate, self.corpus, min_support=self.config.min_support)
            if v.supported and v.coverage >= self.config.recovery_min_coverage:
                if best is None or v.coverage > best[0]:
                    best = (v.coverage, candidate, v)
        if best is None:
            return None
        return best[1], best[2]

    def _try_repair(
        self, claim: Claim, verdict: Verdict, threshold: float, question: Optional[str] = None
    ) -> tuple[Optional[dict[str, Any]], Optional[str]]:
        """Replace a contradicted claim with the source sentence that best covers it.

        Returns ``(entry, None)`` on repair, ``(None, REPAIR_HELD_OFF_TOPIC)`` when the source
        sentence is off-topic for the question, and ``(None, None)`` when no repair applies.
        The repaired sentence is re-verified and re-guarded before it is accepted.
        """
        if verdict.status != "contradicted" or not verdict.citations:
            return None, None
        best_cit = None
        best_cov = -1.0
        for cit in verdict.citations:
            cov, _m, _t = coverage(claim.text, cit.quote)
            if cov > best_cov:
                best_cov = cov
                best_cit = cit
        if best_cit is None or best_cov < self.config.repair_min_coverage:
            return None, None
        passage = self.corpus.get(best_cit.passage_id)
        if passage is None:
            return None, None
        quote = best_cit.quote
        q_cov = 1.0
        if question:
            q_cov, _qm, _qt = coverage(question, quote)
        if question and q_cov < self.config.repair_min_question_coverage:
            return None, REPAIR_HELD_OFF_TOPIC
        repaired_claim = Claim(
            claim_id=claim.claim_id,
            index=claim.index,
            raw=quote,
            text=quote,
            cited_ids=[best_cit.passage_id],
            quoted_spans=[],
        )
        rv = verify_claim(repaired_claim, self.corpus, min_support=self.config.min_support)
        if not rv.supported:
            return None, None
        rg = self.bridge.evaluate_faithfulness(
            quote, passage.text, threshold=threshold, min_support=self.config.min_support
        )
        if not rg.passed:
            return None, None
        return {
            "claim_id": claim.claim_id,
            "index": claim.index,
            "action": "repaired",
            "text": quote,
            "original_text": claim.text,
            "status": "repaired",
            "repaired_from_status": verdict.status,
            "codes": list(verdict.codes),
            "findings": [f.to_dict() for f in verdict.findings],
            "score": rv.score,
            "coverage": rv.coverage,
            "recovered": False,
            "guard": rg.to_dict(),
            "citations": [c.__dict__ for c in rv.citations],
            "repair": {
                "policy": "source_sentence",
                "source_passage_id": best_cit.passage_id,
                "source_doc_id": best_cit.doc_id,
                "source_title": best_cit.title,
                "source_page": best_cit.page,
                "source_paragraph": best_cit.paragraph,
                "source_quote": quote,
                "rejected_text_sha256": sha256_text(claim.text),
                "rejected_codes": list(verdict.codes),
                "reverified_status": rv.status,
                "reverified_codes": list(rv.codes),
                "reverified_score": rv.score,
                "guard_passed": rg.passed,
                "question_relevance": round(q_cov, 4),
                "question_relevance_threshold": self.config.repair_min_question_coverage,
                "claim_coverage": round(best_cov, 4),
                "claim_coverage_threshold": self.config.repair_min_coverage,
            },
        }, None

    # --------------------------------------------------------------------- main
    def ask(
        self,
        question: str,
        *,
        q_id: Optional[str] = None,
        generated_at: Optional[str] = None,
        seal_key: Optional[str] = None,
        trace_path: Optional[str] = None,
        instrument_openai: bool = False,
    ) -> dict[str, Any]:
        if self.generator is None:
            raise ValueError("a generator is required (ReplayGenerator or OpenAIGenerator)")
        cfg = self.config
        mode = "futureagi" if self.bridge.mode == "futureagi" else "offline"
        trace_mode = traceai_mode()
        session = TraceSession(mode=trace_mode, project_name=self.bridge.config.project_name)
        self.last_session = session
        threshold = self.bridge.config.threshold

        openai_instrumented = False
        if instrument_openai and session.provider is not None:
            try:  # traceAI's OpenAI instrumentor, as in the participant guide
                from traceai_openai import OpenAIInstrumentor  # type: ignore

                OpenAIInstrumentor().instrument(tracer_provider=session.provider)
                openai_instrumented = True
            except Exception:
                openai_instrumented = False

        try:
            with session.span("citeseal.ask", {"citeseal.question": question, "citeseal.mode": self.bridge.mode}) as root:
                root.set_attribute("citeseal.trace.mode", trace_mode)
                root.set_attribute("citeseal.openai_instrumented", openai_instrumented)
                with session.span("citeseal.retrieve", {"citeseal.top_k": cfg.top_k}) as sp:
                    hits = self.retriever.search(question, top_k=cfg.top_k)
                    sp.set_attribute("citeseal.retrieved", [p.passage_id for p, _ in hits])
                    sp.set_attribute("citeseal.top_score", round(hits[0][1], 4) if hits else 0.0)
                    sp.set_attribute("citeseal.retrieved_count", len(hits))

                with session.span("citeseal.generate") as sp:
                    gen = self.generator.generate(question, q_id, hits)
                    sp.set_attribute("citeseal.generator.source", gen.get("source"))
                    sp.set_attribute("citeseal.generator.model", gen.get("model") or "")
                    sp.set_attribute("citeseal.candidate_chars", len(gen.get("candidate", "")))
                    resolved_qid = gen.get("q_id") or q_id

                with session.span("citeseal.decompose") as sp:
                    claims = decompose(gen.get("candidate", ""))
                    sp.set_attribute("citeseal.claims_total", len(claims))
                if not claims:
                    raise ValueError("the candidate answer produced no claims")

                entries: list[dict[str, Any]] = []
                for claim in claims:
                    with session.span("citeseal.verify_claim", {"citeseal.claim_id": claim.claim_id}) as vsp:
                        used_claim = claim
                        verdict = verify_claim(claim, self.corpus, min_support=cfg.min_support)
                        if NO_CITATION in verdict.codes and hits:
                            rec = self._recover(claim, hits)
                            if rec is not None:
                                used_claim, verdict = rec
                                verdict.recovered = True
                        vsp.set_attribute("citeseal.verdict", verdict.status)
                        vsp.set_attribute("citeseal.codes", verdict.codes)
                        vsp.set_attribute("citeseal.score", verdict.score)
                        vsp.set_attribute("citeseal.coverage", verdict.coverage)
                        vsp.set_attribute("citeseal.recovered", verdict.recovered)

                    evidence = evidence_text_for(used_claim, self.corpus)
                    with session.span("citeseal.guard_eval", {"citeseal.claim_id": claim.claim_id}) as gsp:
                        if evidence:
                            guard = self.bridge.evaluate_faithfulness(
                                used_claim.text, evidence, min_support=cfg.min_support
                            )
                        else:
                            guard = GuardResult(
                                engine="skipped.no_evidence",
                                eval_name=self.bridge.config.eval_name,
                                score=0.0,
                                passed=False,
                                reason="no resolved evidence to evaluate",
                                threshold=threshold,
                            )
                        gsp.set_attribute("citeseal.guard.engine", guard.engine)
                        gsp.set_attribute("citeseal.guard.eval_name", guard.eval_name)
                        gsp.set_attribute("citeseal.guard.score", guard.score)
                        gsp.set_attribute("citeseal.guard.passed", guard.passed)

                    allowed = verdict.supported and guard.passed
                    if allowed:
                        entries.append(
                            {
                                "claim_id": claim.claim_id,
                                "index": claim.index,
                                "action": "published",
                                "text": used_claim.text,
                                "status": verdict.status,
                                "codes": list(verdict.codes),
                                "findings": [f.to_dict() for f in verdict.findings],
                                "score": verdict.score,
                                "coverage": verdict.coverage,
                                "recovered": verdict.recovered,
                                "guard": guard.to_dict(),
                                "citations": [c.__dict__ for c in verdict.citations],
                            }
                        )
                        continue

                    repaired = None
                    hold_code = None
                    if cfg.on_fail == "quote":
                        with session.span("citeseal.repair", {"citeseal.claim_id": claim.claim_id}) as rsp:
                            repaired, hold_code = self._try_repair(used_claim, verdict, threshold, question)
                            rsp.set_attribute("citeseal.repaired", repaired is not None)
                            rsp.set_attribute(
                                "citeseal.action",
                                "repaired" if repaired else ("held" if hold_code else "blocked"),
                            )
                    if repaired is not None:
                        entries.append(repaired)
                    else:
                        codes = list(verdict.codes) or [GUARD_REJECTED]
                        if hold_code and hold_code not in codes:
                            codes = codes + [hold_code]
                        entries.append(
                            {
                                "claim_id": claim.claim_id,
                                "index": claim.index,
                                "action": "blocked",
                                "text": used_claim.text,
                                "status": verdict.status if verdict.codes else "unsupported",
                                "codes": codes,
                                "findings": [f.to_dict() for f in verdict.findings],
                                "score": verdict.score,
                                "coverage": verdict.coverage,
                                "recovered": False,
                                "guard": guard.to_dict(),
                                "citations": [c.__dict__ for c in verdict.citations],
                            }
                        )

                with session.span("citeseal.seal") as ssp:
                    guard_engine = self.bridge.engine_name
                    provenance = {
                        "verifier_ruleset": VERIFIER_RULESET,
                        "rule_codes": list(RULE_CODES),
                        "min_support": cfg.min_support,
                        "guard_threshold": threshold,
                        "guard_eval": self.bridge.config.eval_name,
                        "guard_engine": guard_engine,
                        "generator": {"source": gen.get("source"), "model": gen.get("model")},
                        "candidate_sha256": sha256_text(str(gen.get("candidate", ""))),
                        "top_k": cfg.top_k,
                        "on_fail": cfg.on_fail,
                        "recovery_min_coverage": cfg.recovery_min_coverage,
                        "repair_min_coverage": cfg.repair_min_coverage,
                        "repair_min_question_coverage": cfg.repair_min_question_coverage,
                        "documents": self.corpus.document_digests(),
                    }
                    receipt = build_receipt(
                        question=question,
                        q_id=resolved_qid,
                        corpus_digest=self.corpus.digest(),
                        mode=self.bridge.mode,
                        generated_at=generated_at or utc_now_string(),
                        items=entries,
                        seal_key=seal_key,
                        provenance=provenance,
                    )
                    ssp.set_attribute("citeseal.ledger_entries", len(receipt["ledger"]))
                    ssp.set_attribute("citeseal.head_hash", receipt["head_hash"])
                    ssp.set_attribute("citeseal.receipt_digest", receipt["receipt_digest"])

                root.set_attribute("citeseal.summary", receipt["summary"])

            trace_summary = session.summary()
            exported = session.export_jsonl(trace_path) if trace_path else None
        finally:
            session.close()

        return {
            "receipt": receipt,
            "trace": trace_summary,
            "trace_path": exported,
            "mode": self.bridge.mode,
            "openai_instrumented": openai_instrumented,
            "generator": {"source": gen.get("source"), "model": gen.get("model"), "q_id": resolved_qid},
            "retrieved": [p.passage_id for p, _ in hits],
        }
