import json
import tempfile
import unittest
from pathlib import Path

from tests.support import DEFAULT_BENCH, DEFAULT_BENCH_HARD, REPO_ROOT, default_corpus  # noqa: F401

from citeseal.bench import DEFINITIONS, load_bench, run_ablation, run_bench
from citeseal.corpus import Corpus
from citeseal.models import GuardResult


class _FakeBridge:
    """Stand-in for FutureAGIBridge that records the guard calls it receives."""

    engine_name = "futureagi.turing_flash.faithfulness"

    def __init__(self, score=0.95, passed=True, mode="futureagi"):
        self.mode = mode
        self.score = score
        self.passed = passed
        self.calls = []

    def evaluate_faithfulness(self, output, context, *, threshold=None, min_support=None):
        self.calls.append((output, context, threshold))
        return GuardResult(
            engine="futureagi.turing_flash.faithfulness",
            eval_name="faithfulness",
            score=self.score,
            passed=self.passed,
            reason="fake bridge",
            threshold=0.6 if threshold is None else threshold,
            latency_ms=1.0,
        )


class BenchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.corpus = default_corpus()
        cls.rows = load_bench(DEFAULT_BENCH)
        cls.hard_rows = load_bench(DEFAULT_BENCH_HARD)
        cls.report = run_bench(cls.rows, cls.corpus)
        cls.hard_report = run_bench(cls.hard_rows, cls.corpus)
        cls.external_corpus = Corpus.from_dir(REPO_ROOT / "data" / "external" / "corpus")
        cls.external_rows = load_bench(REPO_ROOT / "data" / "external" / "claims.jsonl")
        cls.external_report = run_bench(cls.external_rows, cls.external_corpus)

    def test_bench_files_load(self):
        self.assertEqual(len(self.rows), 53)
        self.assertEqual(len(self.hard_rows), 37)
        labels = [r["label"] for r in self.rows]
        self.assertEqual(labels.count("supported"), 21)
        self.assertEqual(labels.count("blocked"), 32)
        hard_labels = [r["label"] for r in self.hard_rows]
        self.assertEqual(hard_labels.count("blocked"), 32)
        self.assertEqual(hard_labels.count("supported"), 5)
        self.assertEqual(len(self.external_rows), 22)

    def test_core_bench_metrics(self):
        self.assertEqual(self.report["confusion"], {"tp_blocked": 32, "fn_leaked": 0, "fp_overblocked": 0, "tn_supported": 21})
        self.assertEqual(self.report["metrics"]["accuracy"], 1.0)
        self.assertEqual(self.report["metrics"]["leak_rate"], 0.0)
        self.assertEqual(self.report["metrics"]["false_block_rate"], 0.0)
        self.assertEqual(self.report["errors"], [])
        self.assertAlmostEqual(self.report["without_guard"]["hallucinated_share"], round(32 / 53, 6))

    def test_per_class_metrics_and_definitions(self):
        m = self.report["metrics"]
        self.assertEqual(m["blocked_class"], {"precision": 1.0, "recall": 1.0, "f1": 1.0, "support": 32})
        self.assertEqual(m["supported_class"], {"precision": 1.0, "recall": 1.0, "f1": 1.0, "support": 21})
        for key in ("leak_rate", "false_block_rate", "repair_rate", "repair_reverify_rate", "accuracy"):
            self.assertIn(key, DEFINITIONS)
        self.assertIn("FN/(TP+FN)", DEFINITIONS["leak_rate"])
        self.assertIn("FP/(FP+TN)", DEFINITIONS["false_block_rate"])
        self.assertEqual(DEFINITIONS, self.report["definitions"])

    def test_core_repair_metrics(self):
        rp = self.report["repair"]
        self.assertEqual(rp["contradicted_claims"], 23)
        self.assertEqual(rp["repair_candidates"], 15)
        self.assertEqual(rp["repaired_source_sentence"], 15)
        self.assertEqual(rp["repair_rate"], round(15 / 23, 6))
        self.assertEqual(rp["repair_reverify_rate"], 1.0)

    def test_repair_breakdown_and_outcomes_sum_to_n(self):
        rp = self.report["repair"]
        self.assertEqual(rp["contradicted_not_eligible"], 8)
        self.assertEqual(rp["candidate_failed_reverify"], 0)
        self.assertEqual(rp["contradicted_claims"], rp["repair_candidates"] + rp["contradicted_not_eligible"])
        self.assertEqual(rp["repair_candidates"], rp["repaired_source_sentence"] + rp["candidate_failed_reverify"])
        outcomes = self.report["outcomes"]
        self.assertEqual(outcomes, {"published_as_written": 21, "repaired_from_source": 15, "blocked_held": 17})
        self.assertEqual(sum(outcomes.values()), 53)
        hard = self.hard_report["repair"]
        self.assertEqual((hard["contradicted_claims"], hard["repair_candidates"], hard["repaired_source_sentence"]),
                         (11, 9, 9))
        self.assertEqual(sum(self.hard_report["outcomes"].values()), 37)
        ext = self.external_report["repair"]
        self.assertEqual((ext["contradicted_claims"], ext["repair_candidates"], ext["repaired_source_sentence"]),
                         (7, 4, 4))
        self.assertEqual(sum(self.external_report["outcomes"].values()), 22)

    def test_by_type_breakdown(self):
        types = self.report["by_type"]
        self.assertEqual(types["numeric"]["n"], 13)
        self.assertEqual(types["numeric"]["leak_rate"], 0.0)
        self.assertEqual(types["supported_paraphrase"]["false_block_rate"], 0.0)
        self.assertEqual(sum(v["n"] for v in types.values()), 53)

    def test_hard_slice_known_limits(self):
        conf = self.hard_report["confusion"]
        self.assertEqual(conf, {"tp_blocked": 24, "fn_leaked": 8, "fp_overblocked": 0, "tn_supported": 5})
        self.assertEqual(
            {e["id"] for e in self.hard_report["errors"]},
            {"H09", "H16", "H17", "H18", "H19", "H20", "H27", "H31"},
        )
        self.assertEqual(self.hard_report["metrics"]["false_block_rate"], 0.0)
        self.assertEqual(self.hard_report["metrics"]["leak_rate"], 0.25)
        self.assertEqual(self.hard_report["by_type"]["scope"]["leak_rate"], 0.0)
        self.assertEqual(self.hard_report["by_type"]["causal"]["leak_rate"], 0.25)
        self.assertEqual(self.hard_report["by_type"]["superlative"]["leak_rate"], 0.4)

    def test_external_document_slice(self):
        ext = self.external_report
        self.assertEqual(ext["confusion"], {"tp_blocked": 12, "fn_leaked": 2, "fp_overblocked": 0, "tn_supported": 8})
        self.assertEqual({e["id"] for e in ext["errors"]}, {"ED05", "ED11"})
        self.assertEqual(ext["metrics"]["accuracy"], round(20 / 22, 6))
        self.assertEqual(ext["metrics"]["false_block_rate"], 0.0)

    def test_verifier_only_mode_runs(self):
        report = run_bench(self.rows, self.corpus, include_guard=False)
        self.assertEqual(report["confusion"]["tn_supported"], 21)
        self.assertFalse(report["config"]["include_guard"])

    def test_load_bench_rejects_bad_rows(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "bad.jsonl"
            bad.write_text(json.dumps({"id": "X", "category": "c", "label": "maybe", "claim": "x", "citations": []}) + "\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                load_bench(bad)
            bad2 = Path(tmp) / "bad2.jsonl"
            bad2.write_text("{not json}\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                load_bench(bad2)

    def test_injected_bridge_guard_is_used_and_recorded(self):
        bridge = _FakeBridge(score=0.95, passed=True)
        report = run_bench(self.rows, self.corpus, bridge=bridge)
        self.assertEqual(report["config"]["guard_backend"], "futureagi")
        self.assertIn("Future AGI guard", report["config"]["decision_rule"])
        guarded = [r for r in report["results"] if r["guard_engine"]]
        self.assertGreater(len(guarded), 40)
        self.assertTrue(all(r["guard_engine"] == "futureagi.turing_flash.faithfulness" for r in guarded))
        self.assertTrue(all(r["guard_score"] == 0.95 for r in guarded))
        # one guard call per claim that cites at least one resolvable passage (plus re-verified repairs)
        self.assertGreaterEqual(len(bridge.calls), 53)
        self.assertEqual(report["metrics"]["accuracy"], 1.0)

    def test_injected_bridge_rejection_blocks_supported_claim(self):
        bridge = _FakeBridge(score=0.10, passed=False)
        supported = [r for r in self.rows if r["label"] == "supported"][:1]
        report = run_bench(supported, self.corpus, bridge=bridge)
        self.assertEqual(report["confusion"]["fp_overblocked"], 1)
        self.assertEqual(report["metrics"]["false_block_rate"], 1.0)
        self.assertEqual(report["results"][0]["guard_score"], 0.10)
        self.assertFalse(report["results"][0]["guard_passed"])

    def test_category_totals_match(self):
        total = sum(v["n"] for v in self.report["by_category"].values())
        self.assertEqual(total, 53)
        self.assertTrue(all(v["correct"] == v["n"] for v in self.report["by_category"].values()))

    def test_ablation_ladder(self):
        ablation = run_ablation({
            "core": (self.rows, self.corpus),
            "hard": (self.hard_rows, self.corpus),
            "external": (self.external_rows, self.external_corpus),
        })
        stages = {s["stage"]: s for s in ablation["stages"]}
        self.assertEqual(list(stages), ["base", "direction", "full"])
        self.assertEqual([stages[k]["original_six"]["blocked"] for k in ("base", "direction", "full")], [0, 4, 6])
        self.assertEqual([stages[k]["sets"]["hard"]["confusion"]["tp_blocked"] for k in ("base", "direction", "full")],
                         [6, 12, 24])
        self.assertEqual([stages[k]["sets"]["hard"]["confusion"]["fn_leaked"] for k in ("base", "direction", "full")],
                         [26, 20, 8])
        self.assertEqual(stages["base"]["sets"]["core"]["confusion"]["tp_blocked"], 32)
        self.assertEqual(stages["full"]["sets"]["external"]["leak_rate"], round(2 / 14, 6))
        self.assertEqual(stages["full"]["disabled_rules"], [])
        self.assertEqual(len(stages["base"]["disabled_rules"]), 9)

    def test_bench_config_records_guard_engine(self):
        self.assertEqual(self.report["config"]["guard_engine"], "offline.deterministic")
        bridge = _FakeBridge(score=0.95, passed=True)
        report = run_bench(self.rows, self.corpus, bridge=bridge)
        self.assertEqual(report["config"]["guard_engine"], "futureagi.turing_flash.faithfulness")


if __name__ == "__main__":
    unittest.main()
