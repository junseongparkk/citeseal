"""Span tracing for one CiteSeal run.

``TraceSession(mode="futureagi")`` registers a Future AGI tracer provider through
``fi_instrumentation.register(project_name=..., project_type=ProjectType.OBSERVE)`` and
emits every span through it (traceAI / OpenTelemetry). The caller enables it only when a
collector is configured (``traceai_mode()``), so no span is sent anywhere by default.
In both modes a local copy of each span is kept and can be written as JSON Lines for
offline inspection and tests.
"""

from __future__ import annotations

import importlib.util
import json
import os
import secrets
import sys
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator, Optional


def _has_module(name: str) -> bool:
    if name in sys.modules:
        return True
    try:
        return importlib.util.find_spec(name) is not None
    except (ImportError, ValueError):
        return False


def traceai_available() -> bool:
    """True when Future AGI's traceAI instrumentation package can be imported."""
    return _has_module("fi_instrumentation") and _has_module("fi_instrumentation.fi_types")


def traceai_endpoint(env: Optional[dict] = None) -> Optional[str]:
    """Collector URL traceAI exports to, or None when no collector is configured.

    ``FI_TRACES_URL`` names the trace collector (``http://localhost:4318`` on a self-hosted
    Future AGI install). ``FI_BASE_URL`` is the API endpoint; Cloud keys without either URL
    mean Future AGI Cloud (``https://api.futureagi.com``). With none of these set, no
    collector is configured and spans stay in the local JSON Lines trace only.
    """
    env = os.environ if env is None else env
    traces = (env.get("FI_TRACES_URL") or "").strip()
    if traces:
        return traces
    base = (env.get("FI_BASE_URL") or "").strip()
    if base:
        return base
    if (env.get("FI_API_KEY") or "").strip() and (env.get("FI_SECRET_KEY") or "").strip():
        return "https://api.futureagi.com"
    return None


def traceai_mode(env: Optional[dict] = None) -> str:
    """"futureagi" when traceAI can export to a configured collector, else "offline"."""
    return "futureagi" if (traceai_available() and traceai_endpoint(env)) else "offline"


def _clean_value(value: Any) -> Any:
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    if isinstance(value, (list, tuple, set)):
        return json.dumps(sorted(value) if isinstance(value, set) else list(value), ensure_ascii=False, default=str)[:2000]
    if isinstance(value, dict):
        return json.dumps(value, ensure_ascii=False, sort_keys=True, default=str)[:2000]
    return str(value)[:2000]


class SpanHandle:
    """A span returned by :meth:`TraceSession.span` (usable as a context manager)."""

    def __init__(self, session: "TraceSession", name: str, attributes: Optional[dict] = None):
        self.session = session
        self.name = name
        self.attributes: dict[str, Any] = {k: _clean_value(v) for k, v in (attributes or {}).items()}
        self.span_id = secrets.token_hex(8)
        self.parent_span_id: Optional[str] = None
        self.start_ns = 0
        self.end_ns = 0
        self.status = "OK"
        self.status_message = ""
        self._otel_cm = None
        self._otel_span = None

    def set_attribute(self, key: str, value: Any) -> None:
        cleaned = _clean_value(value)
        self.attributes[key] = cleaned
        if self._otel_span is not None:
            try:
                self._otel_span.set_attribute(key, cleaned)
            except Exception:
                pass

    def fail(self, message: str) -> None:
        self.status = "ERROR"
        self.status_message = message[:500]
        if self._otel_span is not None:
            try:
                from opentelemetry.trace import Status, StatusCode  # type: ignore

                self._otel_span.set_status(Status(StatusCode.ERROR, self.status_message))
            except Exception:
                pass

    def __enter__(self) -> "SpanHandle":
        self.start_ns = time.time_ns()
        self.parent_span_id = self.session._stack[-1] if self.session._stack else None
        self.session._stack.append(self.span_id)
        if self.session._otel_tracer is not None:
            try:
                self._otel_cm = self.session._otel_tracer.start_as_current_span(
                    self.name, attributes=dict(self.attributes)
                )
                self._otel_span = self._otel_cm.__enter__()
            except Exception:
                self._otel_cm = None
                self._otel_span = None
        return self

    def __exit__(self, exc_type, exc, tb) -> bool:
        if exc is not None:
            self.fail(str(exc))
        self.end_ns = time.time_ns()
        if self.span_id in self.session._stack:
            self.session._stack.remove(self.span_id)
        if self._otel_cm is not None:
            try:
                self._otel_cm.__exit__(exc_type, exc, tb)
            except Exception:
                pass
        self.session._record(self)
        return False


class TraceSession:
    """Owns one trace (a tree of spans) and optional Future AGI registration."""

    def __init__(self, mode: str = "offline", project_name: str = "citeseal"):
        self.mode = mode
        self.project_name = project_name
        self.trace_id = secrets.token_hex(16)
        self.records: list[dict] = []
        self._stack: list[str] = []
        self._provider = None
        self._otel_tracer = None
        if mode == "futureagi":
            from fi_instrumentation import register  # type: ignore
            from fi_instrumentation.fi_types import ProjectType  # type: ignore

            self._provider = register(project_name=project_name, project_type=ProjectType.OBSERVE, verbose=False)
            self._otel_tracer = self._provider.get_tracer("citeseal")

    @property
    def exporter(self) -> str:
        return "futureagi.traceai" if self._otel_tracer is not None else "local.jsonl"

    @property
    def provider(self):
        """The Future AGI tracer provider in live mode (None offline).

        Exposed so an OpenAI client can be instrumented with traceai-openai's
        OpenAIInstrumentor(tracer_provider=provider) when the live generator is used.
        """
        return self._provider

    def span(self, name: str, attributes: Optional[dict] = None) -> SpanHandle:
        return SpanHandle(self, name, attributes)

    def _record(self, handle: SpanHandle) -> None:
        self.records.append(
            {
                "trace_id": self.trace_id,
                "span_id": handle.span_id,
                "parent_span_id": handle.parent_span_id,
                "name": handle.name,
                "start_time_unix_nano": handle.start_ns,
                "end_time_unix_nano": handle.end_ns,
                "attributes": dict(handle.attributes),
                "status": {"code": handle.status, "message": handle.status_message},
                "resource": {
                    "service.name": "citeseal",
                    "citeseal.tracer.mode": self.mode,
                    "citeseal.exporter": self.exporter,
                    "citeseal.project": self.project_name,
                },
            }
        )
        # parents always start before their children: keep records in start order
        self.records.sort(key=lambda rec: rec["start_time_unix_nano"])

    def export_jsonl(self, path: str | Path) -> str:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8") as fh:
            for rec in self.records:
                fh.write(json.dumps(rec, ensure_ascii=False, sort_keys=True) + "\n")
        return str(path)

    def summary(self) -> dict:
        return {
            "trace_id": self.trace_id,
            "mode": self.mode,
            "exporter": self.exporter,
            "project_name": self.project_name,
            "spans": len(self.records),
            "span_names": [r["name"] for r in self.records],
        }

    def close(self) -> None:
        if self._provider is not None:
            try:
                self._provider.force_flush()
            except Exception:
                pass
            try:
                self._provider.shutdown()
            except Exception:
                pass
            self._provider = None
            self._otel_tracer = None


@contextmanager
def trace_span(session: TraceSession, name: str, attributes: Optional[dict] = None) -> Iterator[SpanHandle]:
    """Convenience wrapper: ``with trace_span(session, "step", {...}) as span: ...``"""
    with session.span(name, attributes) as span:
        yield span
