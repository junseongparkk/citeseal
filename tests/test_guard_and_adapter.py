import os
import sys
import types
import unittest
from types import SimpleNamespace
from unittest import mock

from tests.support import tiny_corpus  # noqa: F401

import citeseal.futureagi as futureagi_module
import citeseal.tracing as tracing_module
from citeseal.futureagi import FutureAGIBridge, FutureAGIConfig
from citeseal.guard import offline_faithfulness
from citeseal.tracing import TraceSession, traceai_endpoint, traceai_mode


class FakeOtelSpan:
    def __init__(self):
        self.attrs = {}
        self.status = None

    def set_attribute(self, key, value):
        self.attrs[key] = value

    def set_status(self, status):
        self.status = status


class FakeOtelContextManager:
    def __init__(self, span):
        self.span = span

    def __enter__(self):
        return self.span

    def __exit__(self, exc_type, exc, tb):
        return False


class FakeOtelTracer:
    def __init__(self):
        self.spans = []

    def start_as_current_span(self, name, attributes=None):
        span = FakeOtelSpan()
        span.name = name
        span.initial_attributes = dict(attributes or {})
        self.spans.append(span)
        return FakeOtelContextManager(span)


class FakeProvider:
    def __init__(self):
        self.tracer = FakeOtelTracer()
        self.flushed = 0
        self.shutdown_called = 0

    def get_tracer(self, name):
        self.tracer.tracer_name = name
        return self.tracer

    def force_flush(self):
        self.flushed += 1

    def shutdown(self):
        self.shutdown_called += 1


class GuardTests(unittest.TestCase):
    def test_offline_guard_grounded_and_ungrounded(self):
        ctx = "The Orion Bridge carries 12,000 vehicles per day."
        ok = offline_faithfulness("The Orion Bridge carries 12,000 vehicles per day", ctx)
        self.assertTrue(ok.passed)
        self.assertEqual(ok.engine, "offline.deterministic")
        self.assertGreaterEqual(ok.score, 0.75)
        bad = offline_faithfulness("The Orion Bridge carries 21,000 vehicles per day", ctx)
        self.assertFalse(bad.passed)
        self.assertLess(bad.score, 0.6)

    def test_threshold_is_configurable(self):
        ctx = "The Orion Bridge carries 12,000 vehicles per day."
        strict = offline_faithfulness("The Orion Bridge carries 12,000 vehicles per day", ctx, threshold=1.01)
        self.assertFalse(strict.passed)

    def test_bridge_offline_without_credentials(self):
        # Explicit offline preference keeps the built-in deterministic guard even when the
        # Future AGI package happens to be installed in the same environment.
        bridge = FutureAGIBridge(FutureAGIConfig.from_env({"CITESEAL_GUARD": "offline"}))
        self.assertEqual(bridge.mode, "offline")
        res = bridge.evaluate_faithfulness("The Orion Bridge carries 12,000 vehicles per day",
                                           "The Orion Bridge carries 12,000 vehicles per day.")
        self.assertEqual(res.engine, "offline.deterministic")
        self.assertTrue(res.passed)

    def test_bridge_offline_when_package_missing(self):
        with mock.patch.object(futureagi_module, "fi_evals_available", return_value=False):
            bridge = FutureAGIBridge(FutureAGIConfig.from_env({}))
        self.assertEqual(bridge.mode, "offline")
        self.assertEqual(bridge.engine_name, "offline.deterministic")

    def test_traceai_endpoint_and_mode(self):
        self.assertIsNone(traceai_endpoint({}))
        self.assertEqual(traceai_endpoint({"FI_TRACES_URL": "http://localhost:4318"}), "http://localhost:4318")
        self.assertEqual(traceai_endpoint({"FI_BASE_URL": "http://localhost:8000"}), "http://localhost:8000")
        self.assertEqual(traceai_endpoint({"FI_API_KEY": "k", "FI_SECRET_KEY": "s"}), "https://api.futureagi.com")
        self.assertEqual(traceai_endpoint({"FI_API_KEY": "k"}), None)
        # No traceAI export when fi-instrumentation-otel is not importable, or when no collector is set.
        with mock.patch.object(tracing_module, "_has_module", return_value=False):
            self.assertEqual(traceai_mode({"FI_TRACES_URL": "http://localhost:4318"}), "offline")
        with mock.patch.object(tracing_module, "_has_module", return_value=True):
            self.assertEqual(traceai_mode({"FI_TRACES_URL": "http://localhost:4318"}), "futureagi")
            self.assertEqual(traceai_mode({}), "offline")

    def test_status_never_contains_secret_values(self):
        cfg = FutureAGIConfig(api_key="fi-secret-key-value", secret_key="fi-secret-secret-value")
        status = FutureAGIBridge(cfg, mode="offline").status()
        blob = repr(status)
        self.assertNotIn("fi-secret-key-value", blob)
        self.assertNotIn("fi-secret-secret-value", blob)
        self.assertTrue(status["fi_api_key_set"])

    def test_config_from_env(self):
        cfg = FutureAGIConfig.from_env({"FI_API_KEY": " a ", "FI_SECRET_KEY": " b ", "CITESEAL_FA_EVAL": "hallucination_score"})
        self.assertEqual((cfg.api_key, cfg.secret_key, cfg.eval_name), ("a", "b", "hallucination_score"))
        empty = FutureAGIConfig.from_env({})
        self.assertIsNone(empty.api_key)


class FutureAGIAdapterTests(unittest.TestCase):
    def setUp(self):
        self._saved = {k: sys.modules.get(k) for k in (
            "fi", "fi.evals", "fi_instrumentation", "fi_instrumentation.fi_types", "traceai_openai")}
        self.calls = []
        self.provider = FakeProvider()
        self.instrument_calls = []

        traceai_openai = types.ModuleType("traceai_openai")
        instrument_calls = self.instrument_calls

        class OpenAIInstrumentor:
            def instrument(self, tracer_provider=None):
                instrument_calls.append(tracer_provider)
                return self

        traceai_openai.OpenAIInstrumentor = OpenAIInstrumentor
        sys.modules["traceai_openai"] = traceai_openai

        fi = types.ModuleType("fi")
        evals = types.ModuleType("fi.evals")
        calls = self.calls

        def evaluate(eval_name, **kwargs):
            calls.append({"eval_name": eval_name, **kwargs})
            return SimpleNamespace(score=0.83, passed=True, reason="grounded", latency_ms=12.5)

        evals.evaluate = evaluate
        evals._evaluate_impl = evaluate
        fi.evals = evals
        sys.modules["fi"] = fi
        sys.modules["fi.evals"] = evals

        inst = types.ModuleType("fi_instrumentation")
        fi_types = types.ModuleType("fi_instrumentation.fi_types")

        class ProjectType:
            EXPERIMENT = "experiment"
            OBSERVE = "observe"

        fi_types.ProjectType = ProjectType
        self.register_calls = []

        def register(*, project_name=None, project_type=None, **kwargs):
            self.register_calls.append((project_name, project_type))
            return self.provider

        inst.register = register
        inst.fi_types = fi_types
        sys.modules["fi_instrumentation"] = inst
        sys.modules["fi_instrumentation.fi_types"] = fi_types

        self.cfg = FutureAGIConfig(api_key="key", secret_key="secret", model="turing_flash")

    def tearDown(self):
        for name, mod in self._saved.items():
            if mod is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = mod

    def test_live_mode_evaluate_call_and_mapping(self):
        bridge = FutureAGIBridge(self.cfg)
        self.assertEqual(bridge.mode, "futureagi")
        res = bridge.evaluate_faithfulness("claim text", "context text")
        self.assertEqual(len(self.calls), 1)
        call = self.calls[0]
        self.assertEqual(call["eval_name"], "faithfulness")
        self.assertEqual(call["output"], "claim text")
        self.assertEqual(call["context"], "context text")
        self.assertEqual(call["model"], "turing_flash")
        self.assertEqual(call["fi_api_key"], "key")
        self.assertEqual(call["fi_secret_key"], "secret")
        self.assertEqual(res.engine, "futureagi.turing_flash.faithfulness")
        self.assertEqual(res.score, 0.83)
        self.assertTrue(res.passed)
        self.assertEqual(res.reason, "grounded")

    def test_local_engine_is_the_default_futureagi_call(self):
        # No keys, no model: the participant guide's call evaluate("faithfulness", output, context).
        bridge = FutureAGIBridge(FutureAGIConfig())
        self.assertEqual(bridge.mode, "futureagi")
        self.assertEqual(bridge.engine_name, "futureagi.local.faithfulness")
        res = bridge.evaluate_faithfulness("claim text", "context text")
        self.assertEqual(len(self.calls), 1)
        call = self.calls[0]
        self.assertEqual(call, {"eval_name": "faithfulness", "output": "claim text", "context": "context text"})
        self.assertEqual(res.engine, "futureagi.local.faithfulness")
        self.assertEqual(res.score, 0.83)
        self.assertTrue(res.passed)

    def test_turing_model_without_keys_stays_on_local_engine(self):
        cfg = FutureAGIConfig(model="turing_flash")
        bridge = FutureAGIBridge(cfg)
        self.assertEqual(bridge.mode, "futureagi")
        self.assertFalse(bridge.hosted_ready)
        self.assertEqual(bridge.engine_name, "futureagi.local.faithfulness")
        bridge.evaluate_faithfulness("claim text", "context text")
        self.assertNotIn("model", self.calls[0])

    def test_failed_eval_status_is_not_passed(self):
        import fi.evals as evals

        evals.evaluate = lambda eval_name, **kw: SimpleNamespace(score=0.9, passed=True, reason="",
                                                                  status="failed", error="Local metric not found")
        bridge = FutureAGIBridge(FutureAGIConfig())
        res = bridge.evaluate_faithfulness("claim text", "context text")
        self.assertFalse(res.passed)
        self.assertIn("Local metric not found", res.reason)

    def test_guard_preference_offline_forces_offline(self):
        bridge = FutureAGIBridge(FutureAGIConfig(guard_preference="offline"))
        self.assertEqual(bridge.mode, "offline")
        self.assertEqual(bridge.engine_name, "offline.deterministic")

    def test_status_reports_engine_and_trace_exporter(self):
        bridge = FutureAGIBridge(FutureAGIConfig())
        with mock.patch.dict(os.environ, {}, clear=True):
            status = bridge.status()
        self.assertEqual(status["mode"], "futureagi")
        self.assertEqual(status["guard_engine"], "futureagi.local.faithfulness")
        self.assertEqual(status["trace_exporter"], "local.jsonl")
        with mock.patch.dict(os.environ, {"FI_TRACES_URL": "http://localhost:4318"}, clear=True):
            status = bridge.status()
        self.assertEqual(status["trace_exporter"], "futureagi.traceai")
        self.assertEqual(status["trace_endpoint"], "http://localhost:4318")

    def test_live_mode_failing_score_is_blocked(self):
        import fi.evals as evals

        evals.evaluate = lambda eval_name, **kw: SimpleNamespace(score=0.2, passed=False, reason="not grounded", latency_ms=5.0)
        bridge = FutureAGIBridge(self.cfg)
        res = bridge.evaluate_faithfulness("claim text", "context text")
        self.assertFalse(res.passed)
        self.assertEqual(res.score, 0.2)

    def test_live_mode_falls_back_transparently_on_error(self):
        import fi.evals as evals

        def boom(eval_name, **kw):
            raise RuntimeError("network down")

        evals.evaluate = boom
        bridge = FutureAGIBridge(self.cfg)
        res = bridge.evaluate_faithfulness("The Orion Bridge carries 12,000 vehicles per day",
                                           "The Orion Bridge carries 12,000 vehicles per day.")
        self.assertEqual(res.engine, "offline.deterministic")
        self.assertEqual(res.fallback_from, "futureagi:RuntimeError")
        self.assertTrue(res.passed)

    def test_live_trace_session_uses_register_and_exports(self):
        session = TraceSession(mode="futureagi", project_name="citeseal-test")
        self.assertEqual(self.register_calls, [("citeseal-test", "observe")])
        self.assertEqual(session.exporter, "futureagi.traceai")
        with session.span("citeseal.ask", {"citeseal.mode": "futureagi"}) as span:
            with session.span("citeseal.verify_claim", {"citeseal.claim_id": "c1"}) as child:
                child.set_attribute("citeseal.verdict", "supported")
        session.close()
        self.assertEqual(len(session.records), 2)
        self.assertEqual(session.records[0]["parent_span_id"], None)
        self.assertEqual(session.records[1]["parent_span_id"], session.records[0]["span_id"])
        self.assertEqual(session.records[1]["resource"]["citeseal.exporter"], "futureagi.traceai")
        self.assertEqual(len(self.provider.tracer.spans), 2)
        self.assertEqual(self.provider.tracer.spans[1].attrs.get("citeseal.verdict"), "supported")
        self.assertEqual((self.provider.flushed, self.provider.shutdown_called), (1, 1))

    def test_offline_trace_session_records_spans(self):
        session = TraceSession(mode="offline")
        with session.span("citeseal.ask") as root:
            with session.span("citeseal.seal") as child:
                child.set_attribute("citeseal.ledger_entries", 3)
                child.fail("test failure path")
        self.assertEqual(session.exporter, "local.jsonl")
        self.assertEqual(len(session.records), 2)
        self.assertEqual(session.records[1]["status"]["code"], "ERROR")
        self.assertEqual(session.records[1]["attributes"]["citeseal.ledger_entries"], 3)
        self.assertEqual(session.records[0]["resource"]["citeseal.tracer.mode"], "offline")
        self.assertIsNone(session.provider)

    def test_live_pipeline_uses_futureagi_guard_tracer_and_openai_instrumentor(self):
        from citeseal.generator import ReplayGenerator
        from citeseal.ledger import verify_receipt
        from citeseal.pipeline import CiteSealPipeline, PipelineConfig
        from tests.support import DEFAULT_QUESTIONS, default_corpus

        corpus = default_corpus()
        bridge = FutureAGIBridge(self.cfg)
        pipeline = CiteSealPipeline(corpus, bridge=bridge, generator=ReplayGenerator(DEFAULT_QUESTIONS),
                                   config=PipelineConfig())
        with mock.patch.dict(os.environ, {"FI_TRACES_URL": "http://localhost:4318", "FI_BASE_URL": "http://localhost:8000"}, clear=True):
            res = pipeline.ask("What was the 2026 household network charge and how did it change?", q_id="Q4",
                               instrument_openai=True, generated_at="2026-12-27T00:00:00Z")
        self.assertEqual(res["mode"], "futureagi")
        self.assertTrue(res["openai_instrumented"])
        self.assertEqual(len(self.instrument_calls), 1)
        self.assertIs(self.instrument_calls[0], self.provider)
        self.assertEqual(res["trace"]["exporter"], "futureagi.traceai")
        self.assertEqual(res["receipt"]["mode"], "futureagi")
        self.assertEqual(res["receipt"]["summary"], {"claims_total": 4, "published": 3, "repaired": 0, "blocked": 1})
        self.assertEqual(res["receipt"]["provenance"]["guard_engine"], "futureagi.turing_flash.faithfulness")
        engines = [e["guard"]["engine"] for e in res["receipt"]["answer"]]
        self.assertTrue(all(e.startswith("futureagi.turing_flash.faithfulness") for e in engines), engines)
        self.assertTrue(verify_receipt(res["receipt"], corpus)["valid"])
        self.assertTrue(all(r["resource"]["citeseal.exporter"] == "futureagi.traceai" for r in pipeline.last_session.records))

    def test_local_engine_pipeline_records_local_engine_and_keeps_trace_local(self):
        from citeseal.generator import ReplayGenerator
        from citeseal.ledger import verify_receipt
        from citeseal.pipeline import CiteSealPipeline, PipelineConfig
        from tests.support import DEFAULT_QUESTIONS, default_corpus

        corpus = default_corpus()
        bridge = FutureAGIBridge(FutureAGIConfig())
        pipeline = CiteSealPipeline(corpus, bridge=bridge, generator=ReplayGenerator(DEFAULT_QUESTIONS),
                                   config=PipelineConfig())
        with mock.patch.dict(os.environ, {}, clear=True):
            res = pipeline.ask("What was the 2026 household network charge and how did it change?", q_id="Q4",
                               generated_at="2026-12-27T00:00:00Z")
        self.assertEqual(res["mode"], "futureagi")
        self.assertEqual(res["receipt"]["provenance"]["guard_engine"], "futureagi.local.faithfulness")
        self.assertTrue(res["receipt"]["answer"])
        engines = {e["guard"]["engine"] for e in res["receipt"]["answer"]}
        self.assertEqual(engines, {"futureagi.local.faithfulness"})
        self.assertEqual(res["trace"]["exporter"], "local.jsonl")
        self.assertEqual(self.register_calls, [])
        self.assertTrue(verify_receipt(res["receipt"], corpus)["valid"])


if __name__ == "__main__":
    unittest.main()
