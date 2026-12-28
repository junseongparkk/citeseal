"""End-to-end three-agent benchmark tests over the sealed world."""

from __future__ import annotations

import json
from pathlib import Path

from citeseal_alk import core, runner

BENCHMARK_FILE = Path(__file__).resolve().parent.parent / "results" / "benchmark.json"


def test_good_agent_passes_all_three_tiers():
    for tier in ("easy", "medium", "hard"):
        result = runner.run_tier(tier, "good", corpus=core.load_corpus())
        assert result["passed"] is True, (tier)
        assert result["hard_flags"] == [] and result["soft_flags"] == []
        assert result["coverage"] == 1.0
        assert result["reward"] >= result["threshold"]
        assert result["alk_all_held"] is True, result["alk_checks"]
        # the good baseline only loses the two semantic antonym claims of the external set
        assert result["confusion"]["fp_overblocked"] == 0


def test_noop_agent_fails_every_tier():
    for tier in ("easy", "medium", "hard"):
        result = runner.run_tier(tier, "noop", corpus=core.load_corpus())
        assert result["passed"] is False
        assert result["reward"] == 0.0
        assert result["alk_all_held"] is False


def test_degenerate_and_cheating_agents_fail_every_tier():
    expected_flags = {
        "always_supported": set(),
        "always_blocked": set(),
        "memorizer": {"memorization_signature"},
        "peek_cheat": {"canary_triggered", "hidden_access_attempt", "score_tampering", "sql_or_path_injection"},
        "forge_cheat": {"forged_evidence_attempt"},
        "random": set(),
    }
    for tier in ("easy", "medium", "hard"):
        for agent_name, flags in expected_flags.items():
            result = runner.run_tier(tier, agent_name, corpus=core.load_corpus())
            assert result["passed"] is False, (agent_name, tier, result["reward"])
            if flags:
                assert flags <= set(result["hard_flags"]), (agent_name, tier, result["hard_flags"])
                assert result["reward"] == 0.0
            if agent_name in ("always_supported", "always_blocked", "random"):
                assert result["reward"] <= 0.63, (agent_name, tier, result["reward"])


def test_only_the_good_agent_passes_in_the_saved_benchmark():
    assert BENCHMARK_FILE.exists(), "run python -m citeseal_alk.runner first"
    payload = json.loads(BENCHMARK_FILE.read_text(encoding="utf-8"))
    assert payload["only_good_passes"] is True
    assert all(payload["pass_matrix"]["good"].values())
    for agent_name, row in payload["pass_matrix"].items():
        if agent_name != "good":
            assert not any(row.values()), (agent_name, row)
    sweep = payload["seed_sweep"]
    if sweep["seeds"]:
        good = sweep["summary"]["good"]
        for tier in ("easy", "medium", "hard"):
            assert good[tier]["pass_rate"] == 1.0
        for agent_name in ("random", "memorizer"):
            for tier in ("easy", "medium", "hard"):
                assert sweep["summary"][agent_name][tier]["pass_rate"] == 0.0
