"""Core data structures for CiteSeal."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional


@dataclass(frozen=True)
class Passage:
    """One paragraph-sized unit of evidence with a stable locator."""

    passage_id: str
    doc_id: str
    title: str
    page: int
    paragraph: int
    text: str

    @property
    def locator(self) -> str:
        return f"{self.title}, p.{self.page}, para.{self.paragraph}"


@dataclass
class Claim:
    """One atomic sentence extracted from a candidate answer."""

    claim_id: str
    index: int
    raw: str
    text: str
    cited_ids: list[str] = field(default_factory=list)
    quoted_spans: list[str] = field(default_factory=list)


@dataclass
class CitationRecord:
    """A verbatim quote from a cited passage, bound into the receipt."""

    passage_id: str
    doc_id: str
    title: str
    page: int
    paragraph: int
    quote: str
    quote_sha256: str


@dataclass
class Finding:
    """One rule violation with a human-readable explanation."""

    code: str
    severity: str  # "contradicted" | "unsupported"
    message: str

    def to_dict(self) -> dict[str, Any]:
        return {"code": self.code, "severity": self.severity, "message": self.message}


@dataclass
class Verdict:
    """Result of deterministic claim verification."""

    claim_id: str
    status: str  # "supported" | "contradicted" | "unsupported"
    codes: list[str]
    findings: list[Finding]
    score: float
    coverage: float
    citations: list[CitationRecord]
    recovered: bool = False

    @property
    def supported(self) -> bool:
        return self.status == "supported"

    def to_dict(self) -> dict[str, Any]:
        return {
            "claim_id": self.claim_id,
            "status": self.status,
            "codes": list(self.codes),
            "findings": [f.to_dict() for f in self.findings],
            "score": self.score,
            "coverage": self.coverage,
            "recovered": self.recovered,
            "citations": [c.__dict__ for c in self.citations],
        }


@dataclass
class GuardResult:
    """Outcome of one faithfulness evaluation (Future AGI or offline replay)."""

    engine: str
    eval_name: str
    score: float
    passed: bool
    reason: str
    threshold: float
    latency_ms: float = 0.0
    fallback_from: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "engine": self.engine,
            "eval_name": self.eval_name,
            "score": self.score,
            "passed": self.passed,
            "reason": self.reason,
            "threshold": self.threshold,
            "latency_ms": self.latency_ms,
            "fallback_from": self.fallback_from,
        }
