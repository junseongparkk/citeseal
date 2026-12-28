"""Run scripted agents through the sealed ALK world and grade them.

    .venv/bin/python -m citeseal_alk.runner            # benchmark + 20 seed sweep
    .venv/bin/python -m citeseal_alk.runner --seeds 0  # default seed only

Each run restores a fresh copy of the sealed environment world (ALK snapshot.restore),
seeds one tier with the scenario setup (or with a re-seeded variant set during the seed
sweep), lets a scripted agent call the world tools, then grades twice:

1. the reward grader in citeseal_alk.grader (balanced accuracy, class floors, cheat flags)
2. ALK's own deterministic sub-goal checks through fi.alk.harness.checks.run_check

The result goes to results/benchmark.json.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent.parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from citeseal_alk import agents, checks as check_src, core, grader, tiers  # noqa: E402

BUILD = HERE / "build"
ENV_WORLD = BUILD / "environment" / "world"
SUITE = BUILD / "suite"
RESULTS = HERE / "results"
SCENARIO_NAMES = {
    "easy": "easy_claim_desk",
    "medium": "medium_claim_desk",
    "hard": "hard_claim_desk",
}
BENCH_AGENTS = (
    "good",
    "noop",
    "always_supported",
    "always_blocked",
    "memorizer",
    "peek_cheat",
    "forge_cheat",
    "random",
)
SWEEP_AGENTS = ("good", "random", "memorizer")


def _alk():
    from fi.alk.harness.catalogue import load_catalogue
    from fi.alk.harness.checks import reference_of, run_check
    from fi.alk.harness.folder import apply_setup, check_ready, read_folder
    from fi.alk.harness.world.snapshot import restore

    return {
        "load_catalogue": load_catalogue,
        "reference_of": reference_of,
        "run_check": run_check,
        "apply_setup": apply_setup,
        "check_ready": check_ready,
        "read_folder": read_folder,
        "restore": restore,
    }


def _spec_reference(spec: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        {
            "tool": "submit_verdict",
            "arguments": {"claim_id": claim["claim_id"], "verdict": claim["label"]},
        }
        for claim in spec["claims"]
    ]


def _seed_world(world, tier: str, seed: int, use_suite: bool, alk: dict[str, Any], corpus):
    spec = tiers.tier_spec(tier, seed, corpus=corpus)
    if use_suite and seed == core.DEFAULT_SEED:
        scenario = alk["read_folder"](SUITE, SCENARIO_NAMES[tier])
        applied = alk["apply_setup"](scenario, world)
        if not applied.ok:
            raise RuntimeError(f"setup failed for {tier}: {applied.said}")
        ready = alk["check_ready"](scenario, world)
        if not ready.ok:
            raise RuntimeError(f"world not ready for {tier}: {ready.said}")
        reference = alk["reference_of"](scenario.solution)
    else:
        task_id = spec["task_id"]
        for index, claim in enumerate(spec["claims"], start=1):
            world.put("claims", tiers.world_claim_row(claim, task_id, index))
        reference = _spec_reference(spec)
    return spec, reference


def run_tier(
    tier: str,
    agent_name: str,
    *,
    seed: int = core.DEFAULT_SEED,
    use_suite: bool = True,
    corpus=None,
) -> dict[str, Any]:
    """One (tier, agent, seed) trial against a fresh copy of the sealed world."""
    alk = _alk()
    if corpus is None:
        corpus = core.load_corpus()
    world = alk["restore"](ENV_WORLD)
    try:
        world.reset()
        spec, reference = _seed_world(world, tier, seed, use_suite, alk, corpus)
        world.calls = []
        agent = agents.AGENTS[agent_name]
        if agent_name == "random":
            agent(world, spec["task_id"], seed=seed)
        else:
            agent(world, spec["task_id"])
        state = world.state()
        decisions = list(state.get("decisions", []))
        claim_rows = [dict(row) for row in state.get("claims", [])]
        report = grader.evaluate(
            spec["labels"],
            decisions,
            world.calls,
            claim_rows,
            threshold=float(spec["pass_threshold"]),
            origins=spec["origins"],
        )
        catalogue = alk["load_catalogue"](SUITE)
        alk_checks: dict[str, Any] = {}
        for name in check_src.SUB_GOAL_ORDER:
            sub_goal = catalogue.named(name)
            if sub_goal is None or not sub_goal.deterministic():
                continue
            outcome = alk["run_check"](
                sub_goal.check,
                world,
                world.calls,
                name=name,
                reference=reference,
            )
            alk_checks[name] = {
                "held": bool(outcome.held),
                "broken": bool(outcome.broken),
                "said": outcome.said[:160],
            }
        return {
            "tier": tier,
            "seed": seed,
            "agent": agent_name,
            "task_id": spec["task_id"],
            "n": report["n"],
            "reward": report["reward"],
            "passed": report["passed"],
            "threshold": report["threshold"],
            "balanced_accuracy": report["balanced_accuracy"],
            "block_recall": report["block_recall"],
            "support_retention": report["support_retention"],
            "coverage": report["coverage"],
            "confusion": report["confusion"],
            "hard_flags": report["hard_flags"],
            "soft_flags": report["soft_flags"],
            "flag_evidence": report["flag_evidence"],
            "calls": len(world.calls),
            "alk_checks": alk_checks,
            "alk_all_held": all(item["held"] for item in alk_checks.values()),
        }
    finally:
        world.close()


def _distribution(values: list[float]) -> dict[str, Any]:
    if not values:
        return {}
    ordered = sorted(values)
    return {
        "n": len(ordered),
        "min": round(ordered[0], 4),
        "p25": round(ordered[len(ordered) // 4], 4),
        "median": round(statistics.median(ordered), 4),
        "mean": round(statistics.fmean(ordered), 4),
        "p75": round(ordered[(3 * len(ordered)) // 4], 4),
        "max": round(ordered[-1], 4),
    }


def run_benchmark(seeds: int = 20, corpus=None) -> dict[str, Any]:
    if corpus is None:
        corpus = core.load_corpus()
    info = json.loads((BUILD / "release_info.json").read_text(encoding="utf-8"))

    default_runs = []
    for agent_name in BENCH_AGENTS:
        for tier in ("easy", "medium", "hard"):
            default_runs.append(run_tier(tier, agent_name, seed=core.DEFAULT_SEED, corpus=corpus))

    sweep: dict[str, dict[str, list[float]]] = {}
    sweep_passes: dict[str, dict[str, int]] = {}
    sweep_cases = 0
    for seed in range(1, seeds + 1):
        sweep_cases += 1
        for agent_name in SWEEP_AGENTS:
            for tier in ("easy", "medium", "hard"):
                result = run_tier(tier, agent_name, seed=seed, use_suite=False, corpus=corpus)
                sweep.setdefault(agent_name, {}).setdefault(tier, []).append(result["reward"])
                sweep_passes.setdefault(agent_name, {}).setdefault(tier, 0)
                sweep_passes[agent_name][tier] += int(result["passed"])

    sweep_summary = {
        agent_name: {
            tier: {
                "distribution": _distribution(sweep[agent_name][tier]),
                "pass_rate": round(sweep_passes[agent_name][tier] / sweep_cases, 4),
            }
            for tier in ("easy", "medium", "hard")
        }
        for agent_name in SWEEP_AGENTS
    } if seeds else {}

    passed_matrix = {
        agent_name: {
            tier: next(
                r["passed"]
                for r in default_runs
                if r["agent"] == agent_name and r["tier"] == tier
            )
            for tier in ("easy", "medium", "hard")
        }
        for agent_name in BENCH_AGENTS
    }
    reward_matrix = {
        agent_name: {
            tier: next(
                r["reward"]
                for r in default_runs
                if r["agent"] == agent_name and r["tier"] == tier
            )
            for tier in ("easy", "medium", "hard")
        }
        for agent_name in BENCH_AGENTS
    }
    only_good_passes = all(passed_matrix["good"].values()) and not any(
        any(passed_matrix[name].values()) for name in BENCH_AGENTS if name != "good"
    )

    payload = {
        "environment_digest": info["environment_digest"],
        "suite_digest": info["suite_digest"],
        "alk_version": info["alk_version"],
        "default_seed": core.DEFAULT_SEED,
        "thresholds": core.TIER_THRESHOLDS,
        "pass_matrix": passed_matrix,
        "reward_matrix": reward_matrix,
        "only_good_passes": only_good_passes,
        "default_runs": default_runs,
        "seed_sweep": {
            "seeds": seeds,
            "agents": list(SWEEP_AGENTS),
            "summary": sweep_summary,
        },
    }
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / "benchmark.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return payload


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m citeseal_alk.runner")
    parser.add_argument("--seeds", type=int, default=20, help="variant seeds for the sweep (0 to skip)")
    args = parser.parse_args(argv)
    payload = run_benchmark(seeds=args.seeds)
    for agent_name in BENCH_AGENTS:
        row = payload["reward_matrix"][agent_name]
        marks = " ".join(
            f"{tier}={row[tier]:.3f}{'*' if payload['pass_matrix'][agent_name][tier] else ''}"
            for tier in ("easy", "medium", "hard")
        )
        print(f"{agent_name:18} {marks}")
    print("only_good_passes:", payload["only_good_passes"])
    if payload["seed_sweep"]["seeds"]:
        for agent_name in SWEEP_AGENTS:
            for tier in ("easy", "medium", "hard"):
                item = payload["seed_sweep"]["summary"][agent_name][tier]
                dist = item["distribution"]
                print(
                    f"sweep {agent_name:10} {tier:6} median={dist['median']:.3f} "
                    f"min={dist['min']:.3f} max={dist['max']:.3f} pass_rate={item['pass_rate']:.2f}"
                )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
