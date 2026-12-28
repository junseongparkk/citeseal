import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tests.support import DEFAULT_QUESTIONS, REPO_ROOT, default_corpus  # noqa: F401

from citeseal.futureagi import FutureAGIBridge, FutureAGIConfig
from citeseal.generator import GeneratorError, ReplayGenerator
from citeseal.ledger import verify_receipt
from citeseal.models import GuardResult
from citeseal.pipeline import GUARD_REJECTED, CiteSealPipeline, PipelineConfig

EXPECTED = {
    "Q1": {"claims_total": 6, "published": 4, "repaired": 1, "blocked": 1},
    "Q2": {"claims_total": 6, "published": 4, "repaired": 0, "blocked": 2},
    "Q3": {"claims_total": 5, "published": 3, "repaired": 0, "blocked": 2},
    "Q4": {"claims_total": 4, "published": 3, "repaired": 0, "blocked": 1},
    "Q5": {"claims_total": 5, "published": 4, "repaired": 1, "blocked": 0},
}


def offline_bridge():
    return FutureAGIBridge(FutureAGIConfig.from_env({}), mode="offline")


def make_pipeline(config=None, bridge=None):
    return CiteSealPipeline(
        default_corpus(),
        bridge=bridge or offline_bridge(),
        generator=ReplayGenerator(DEFAULT_QUESTIONS),
        config=config or PipelineConfig(),
    )


class PipelineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.corpus = default_corpus()
        cls.gen = ReplayGenerator(DEFAULT_QUESTIONS)
        cls.results = {}
        pipeline = make_pipeline()
        for item in cls.gen.list_questions():
            cls.results[item["q_id"]] = pipeline.ask(item["question"], q_id=item["q_id"], generated_at="2026-12-27T00:00:00Z")

    def test_expected_summaries(self):
        for qid, expected in EXPECTED.items():
            self.assertEqual(self.results[qid]["receipt"]["summary"], expected, qid)

    def test_every_receipt_verifies_against_corpus(self):
        for qid, res in self.results.items():
            check = verify_receipt(res["receipt"], self.corpus)
            self.assertTrue(check["valid"], (qid, check["errors"]))
            self.assertEqual(res["mode"], "offline")
            self.assertEqual(res["generator"]["source"], "replay")

    def test_q1_repair_and_block(self):
        receipt = self.results["Q1"]["receipt"]
        repaired = [e for e in receipt["answer"] if e["action"] == "repaired"]
        self.assertEqual(len(repaired), 1)
        self.assertIn("41.3 minutes", repaired[0]["text"])
        self.assertIn("37.1", repaired[0]["original_text"])
        self.assertIn("NUMERIC_MISMATCH", repaired[0]["codes"])
        rep = repaired[0]["repair"]
        self.assertEqual(rep["source_passage_id"], "helios-reliability-review-2026#p2#c1")
        self.assertEqual(rep["source_page"], 2)
        self.assertEqual(rep["reverified_status"], "supported")
        self.assertEqual(rep["reverified_codes"], [])
        self.assertTrue(rep["guard_passed"])
        self.assertGreaterEqual(rep["question_relevance"], rep["question_relevance_threshold"])
        from citeseal.corpus import sha256_text
        self.assertEqual(rep["rejected_text_sha256"], sha256_text(repaired[0]["original_text"]))
        self.assertEqual(len(receipt["answer"]), 5)
        blocked = receipt["blocked"]
        self.assertEqual(len(blocked), 1)
        self.assertEqual(blocked[0]["codes"], ["NO_CITATION"])
        self.assertIn("eliminated entirely", blocked[0]["text"])

    def test_q4_recovers_missing_citation(self):
        receipt = self.results["Q4"]["receipt"]
        first = receipt["answer"][0]
        self.assertTrue(first["recovered"])
        self.assertEqual(first["citations"][0]["passage_id"], "helios-tariff-and-funding-notes#p1#c2")

    def test_q4_negation_held_off_topic_instead_of_forced_repair(self):
        receipt = self.results["Q4"]["receipt"]
        self.assertEqual([e for e in receipt["answer"] if e["action"] == "repaired"], [])
        held = receipt["blocked"][0]
        self.assertEqual(held["text"], "The board has approved the borrowing plan for 2027.")
        self.assertIn("NEGATION_MISMATCH", held["codes"])
        self.assertIn("REPAIR_HELD_OFF_TOPIC", held["codes"])

    def test_q4_repair_when_question_gate_is_disabled(self):
        pipeline = make_pipeline(config=PipelineConfig(repair_min_question_coverage=0.0))
        res = pipeline.ask(self.gen.lookup(q_id="Q4")["question"], q_id="Q4")
        self.assertEqual(res["receipt"]["summary"], {"claims_total": 4, "published": 3, "repaired": 1, "blocked": 0})
        repaired = [e for e in res["receipt"]["answer"] if e["action"] == "repaired"][0]
        self.assertEqual(repaired["text"], "The board has not yet approved the borrowing plan for 2027.")
        self.assertIn("NEGATION_MISMATCH", repaired["codes"])
        self.assertEqual(repaired["repair"]["question_relevance"], 0.0)

    def test_repair_ledger_binds_rejected_sentence(self):
        receipt = self.results["Q1"]["receipt"]
        led = [l for l in receipt["ledger"] if l["action"] == "repaired"][0]
        self.assertIn("rejected_text_sha256", led)
        self.assertNotEqual(led["rejected_text_sha256"], led["text_sha256"])
        tampered = json.loads(json.dumps(receipt))
        tampered["answer"][2]["original_text"] = "Another sentence."
        from citeseal.ledger import receipt_digest
        tampered["receipt_digest"] = receipt_digest(tampered)
        check = verify_receipt(tampered, self.corpus)
        self.assertFalse(check["valid"])
        self.assertIn("CLAIM_TEXT_TAMPERED", {e["code"] for e in check["errors"]})

    def test_block_mode_drops_instead_of_repairing(self):
        pipeline = make_pipeline(config=PipelineConfig(on_fail="block"))
        res = pipeline.ask(self.gen.lookup(q_id="Q1")["question"], q_id="Q1")
        self.assertEqual(res["receipt"]["summary"], {"claims_total": 6, "published": 4, "repaired": 0, "blocked": 2})
        self.assertTrue(verify_receipt(res["receipt"], self.corpus)["valid"])

    def test_guard_rejection_blocks_even_supported_claims(self):
        class RejectAllBridge(FutureAGIBridge):
            def evaluate_faithfulness(self, output, context, **kwargs):
                return GuardResult(engine="test.reject", eval_name="faithfulness", score=0.1, passed=False,
                                   reason="forced rejection", threshold=0.6)

        pipeline = make_pipeline(bridge=RejectAllBridge(FutureAGIConfig.from_env({}), mode="offline"))
        res = pipeline.ask(self.gen.lookup(q_id="Q4")["question"], q_id="Q4")
        self.assertEqual(res["receipt"]["summary"], {"claims_total": 4, "published": 0, "repaired": 0, "blocked": 4})
        self.assertEqual(res["receipt"]["blocked"][0]["codes"], [GUARD_REJECTED])
        self.assertTrue(verify_receipt(res["receipt"], self.corpus)["valid"])

    def test_trace_spans_shape(self):
        res = self.results["Q1"]
        trace = res["trace"]
        self.assertEqual(trace["mode"], "offline")
        self.assertEqual(trace["exporter"], "local.jsonl")
        self.assertIn("citeseal.ask", trace["span_names"])
        self.assertIn("citeseal.retrieve", trace["span_names"])
        self.assertIn("citeseal.generate", trace["span_names"])
        self.assertIn("citeseal.decompose", trace["span_names"])
        self.assertIn("citeseal.guard_eval", trace["span_names"])
        self.assertIn("citeseal.seal", trace["span_names"])
        self.assertEqual(trace["span_names"].count("citeseal.verify_claim"), 6)

    def test_trace_export_jsonl(self):
        pipeline = make_pipeline()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "trace.jsonl"
            res = pipeline.ask(self.gen.lookup(q_id="Q2")["question"], q_id="Q2", trace_path=str(path))
            lines = path.read_text(encoding="utf-8").strip().splitlines()
            self.assertEqual(len(lines), res["trace"]["spans"])
            first = json.loads(lines[0])
            self.assertEqual(first["name"], "citeseal.ask")
            self.assertEqual(len(first["trace_id"]), 32)
            self.assertIn("resource", first)
            self.assertEqual(res["trace_path"], str(path))

    def test_seal_key_round_trip(self):
        pipeline = make_pipeline()
        res = pipeline.ask(self.gen.lookup(q_id="Q3")["question"], q_id="Q3", seal_key="k1")
        self.assertIn("seal", res["receipt"])
        self.assertTrue(verify_receipt(res["receipt"], self.corpus, seal_key="k1")["valid"])
        self.assertFalse(verify_receipt(res["receipt"], self.corpus)["valid"])

    def test_unknown_question_raises(self):
        pipeline = make_pipeline()
        with self.assertRaises(GeneratorError):
            pipeline.ask("An unknown question that is not in the replay file", q_id="Q99")

    def test_receipt_metadata_fields(self):
        receipt = self.results["Q2"]["receipt"]
        self.assertEqual(receipt["generated_at"], "2026-12-27T00:00:00Z")
        self.assertEqual(receipt["corpus_digest"], self.corpus.digest())
        self.assertEqual(receipt["schema"], "citeseal.receipt/1")
        self.assertEqual(receipt["q_id"], "Q2")

    def test_receipt_provenance_block(self):
        from citeseal.ledger import answer_output_digest, sha256_hex
        receipt = self.results["Q1"]["receipt"]
        prov = receipt["provenance"]
        self.assertEqual(prov["verifier_ruleset"], "citeseal.verifier/2")
        self.assertIn("UNSUPPORTED_CAUSE", prov["rule_codes"])
        self.assertEqual(prov["min_support"], 0.5)
        self.assertEqual(prov["guard_threshold"], 0.6)
        self.assertEqual(prov["guard_engine"], "offline.deterministic")
        self.assertEqual(prov["generator"], {"source": "replay", "model": None})
        self.assertEqual(prov["input_sha256"], sha256_hex(receipt["question"]))
        self.assertEqual(prov["output_sha256"], answer_output_digest(receipt["answer"]))
        self.assertEqual(prov["corpus_digest"], receipt["corpus_digest"])
        self.assertEqual(prov["documents"], self.corpus.document_digests())
        self.assertEqual(prov["documents"]["helios-reliability-review-2026"]["passages"], 12)
        self.assertTrue(prov["documents"]["helios-reliability-review-2026"]["sha256"].startswith("sha256:"))

    def test_provenance_digest_tampering_detected(self):
        from citeseal.ledger import receipt_digest
        receipt = json.loads(json.dumps(self.results["Q1"]["receipt"]))
        receipt["provenance"]["output_sha256"] = "0" * 64
        receipt["receipt_digest"] = receipt_digest(receipt)
        check = verify_receipt(receipt, self.corpus)
        self.assertFalse(check["valid"])
        self.assertIn("PROVENANCE_MISMATCH", {e["code"] for e in check["errors"]})

    def test_seal_records_key_identifier(self):
        pipeline = make_pipeline()
        res = pipeline.ask(self.gen.lookup(q_id="Q3")["question"], q_id="Q3", seal_key="k1")
        seal = res["receipt"]["seal"]
        self.assertEqual(seal["alg"], "hmac-sha256")
        self.assertEqual(len(seal["key_id"]), 16)
        self.assertNotEqual(seal["key_id"], "k1")
        self.assertNotIn("k1", json.dumps(seal))
        wrong = verify_receipt(res["receipt"], self.corpus, seal_key="other")
        self.assertIn("SEAL_INVALID", {e["code"] for e in wrong["errors"]})


class CliTests(unittest.TestCase):
    def run_cli(self, *args):
        env = dict(os.environ)
        env["CITESEAL_GUARD"] = "offline"
        for key in ("FI_API_KEY", "FI_SECRET_KEY", "FI_BASE_URL", "FI_TRACES_URL", "CITESEAL_FA_MODEL"):
            env.pop(key, None)
        return subprocess.run([sys.executable, "-m", "citeseal", *args], cwd=str(REPO_ROOT),
                              capture_output=True, text=True, timeout=120, env=env)

    def test_list_and_doctor(self):
        p = self.run_cli("list")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("5 documents, 36 passages", p.stdout)
        self.assertIn("Q1:", p.stdout)
        d = self.run_cli("doctor")
        self.assertEqual(d.returncode, 0, d.stderr)
        self.assertIn("mode: offline", d.stdout)

    def test_ask_then_verify_ok_and_tampered(self):
        with tempfile.TemporaryDirectory() as tmp:
            receipt_path = Path(tmp) / "q1.json"
            trace_dir = Path(tmp) / "traces"
            p = self.run_cli("ask", "--qid", "Q1", "--timestamp", "2026-12-27T00:00:00Z",
                             "--out", str(receipt_path), "--trace-dir", str(trace_dir))
            self.assertEqual(p.returncode, 0, p.stderr + p.stdout)
            self.assertIn("Offline verification: VALID", p.stdout)
            self.assertTrue(receipt_path.exists())
            self.assertEqual(len(list(trace_dir.glob("*.jsonl"))), 1)

            v = self.run_cli("verify", str(receipt_path), "--json")
            self.assertEqual(v.returncode, 0, v.stderr + v.stdout)
            payload = json.loads(v.stdout)
            self.assertTrue(payload["valid"])

            receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
            receipt["answer"][0]["text"] = "Tampered sentence."
            tampered_path = Path(tmp) / "tampered.json"
            tampered_path.write_text(json.dumps(receipt), encoding="utf-8")
            t = self.run_cli("verify", str(tampered_path))
            self.assertEqual(t.returncode, 1)
            self.assertIn("INVALID", t.stdout)
            self.assertIn("CLAIM_TEXT_TAMPERED", t.stdout)

    def test_bench_json_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "bench.json"
            p = self.run_cli("bench", "--json", str(out))
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertIn("accuracy", p.stdout)
            report = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(report["config"]["n"], 53)
            self.assertEqual(report["metrics"]["accuracy"], 1.0)
            self.assertEqual(report["config"]["guard_backend"], "offline")
            self.assertEqual(report["config"]["guard_engine"], "offline.deterministic")

    def test_bench_ablation_ladder(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "ablation.json"
            p = self.run_cli("bench", "--ablation", "--hard", "--external", "--json", str(out))
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertIn("Rule-family ablation", p.stdout)
            self.assertIn("original six 0/6 blocked", p.stdout)
            self.assertIn("original six 6/6 blocked", p.stdout)
            payload = json.loads(out.read_text(encoding="utf-8"))
            stages = {s["stage"]: s for s in payload["ablation"]["stages"]}
            self.assertEqual([stages[k]["original_six"]["blocked"] for k in ("base", "direction", "full")], [0, 4, 6])
            self.assertEqual([stages[k]["sets"]["hard"]["confusion"]["tp_blocked"] for k in ("base", "direction", "full")], [6, 12, 24])

    def test_review_lists_blocked_claims_with_candidate_passages(self):
        p = self.run_cli("review", "examples/demo/Q2-receipt.json")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("Review queue for examples/demo/Q2-receipt.json: 2 blocked claim(s)", p.stdout)
        self.assertIn("closest passages a human can check", p.stdout)
        self.assertIn("[c4]", p.stdout)
        self.assertIn("[c6]", p.stdout)
        clean = self.run_cli("review", "examples/demo/Q5-receipt.json")
        self.assertEqual(clean.returncode, 0, clean.stderr)
        self.assertIn("0 blocked claim(s)", clean.stdout)
        held = self.run_cli("review", "examples/demo/Q4-receipt.json")
        self.assertIn("REPAIR_HELD_OFF_TOPIC", held.stdout)

    def test_report_html_and_anchor(self):
        with tempfile.TemporaryDirectory() as tmp:
            receipt_path = Path(tmp) / "q1.json"
            self.run_cli("ask", "--qid", "Q1", "--timestamp", "2026-12-27T00:00:00Z", "--out", str(receipt_path))
            out = Path(tmp) / "q1.html"
            p = self.run_cli("report", str(receipt_path), "--out", str(out))
            self.assertEqual(p.returncode, 0, p.stderr + p.stdout)
            html_text = out.read_text(encoding="utf-8")
            self.assertIn("CiteSeal evidence report", html_text)
            self.assertIn("verified", html_text)
            self.assertIn("repaired from source", html_text)
            self.assertIn("helios-reliability-review-2026#p2#c1", html_text)
            self.assertIn("model sentence rejected", html_text)
            self.assertIn("citeseal-anchor/1", html_text)
            self.assertIn("Offline verification: <span class=\"badge valid\">VALID", html_text)
            a = self.run_cli("anchor", str(receipt_path))
            self.assertEqual(a.returncode, 0)
            self.assertTrue(a.stdout.startswith("citeseal-anchor/1 | q_id=Q1 | head_hash="))
            tampered = json.loads(receipt_path.read_text(encoding="utf-8"))
            tampered["answer"][0]["text"] = "Tampered sentence."
            tp = Path(tmp) / "tampered.json"
            tp.write_text(json.dumps(tampered), encoding="utf-8")
            t = self.run_cli("report", str(tp), "--out", str(Path(tmp) / "t.html"))
            self.assertEqual(t.returncode, 1)
            self.assertIn("INVALID", t.stdout)

    def test_cli_error_exit_codes(self):
        p = self.run_cli("verify", "does-not-exist.json")
        self.assertEqual(p.returncode, 2)
        self.assertNotIn("Traceback", p.stderr)
        self.assertIn("file not found", p.stderr)
        b = self.run_cli("bench", "--bench", "does-not-exist.jsonl")
        self.assertEqual(b.returncode, 2)
        self.assertNotIn("Traceback", b.stderr)
        a = self.run_cli("ask", "--qid", "Q1", "--min-support", "2.5")
        self.assertEqual(a.returncode, 2)
        self.assertIn("min_support", a.stderr)
        q = self.run_cli("ask", "--question", "a question that is not in the replay file")
        self.assertEqual(q.returncode, 2)
        self.assertIn("no replay candidate", q.stderr)

    def test_demo_writes_receipts_and_traces(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = self.run_cli("demo", "--out-dir", tmp)
            self.assertEqual(p.returncode, 0, p.stderr + p.stdout)
            self.assertIn("Demo totals: claims=26 published=18 repaired=2 blocked=6", p.stdout)
            receipts = sorted(Path(tmp).glob("*-receipt.json"))
            self.assertEqual(len(receipts), 5)
            self.assertEqual(len(list((Path(tmp) / "traces").glob("*-trace.jsonl"))), 5)


if __name__ == "__main__":
    unittest.main()
