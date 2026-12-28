"""Build and seal the CiteSeal claim desk ALK environment and suite locally.

    .venv/bin/python build_release.py

Writes:
    build/environment/   sealed environment release (tools.json, policy.json, world/...)
    build/suite/         sealed suite release (sub_goals.json, 3 scenarios, suite.json)
    build/release_info.json

No network, no API key, no external state: the ALK world is SQLite in memory, the
sealing runs ALK's own proof gates (ready, solvable, not vacuous, single-step mutation,
no failed-attempt credit, no-effect gate).
"""

from __future__ import annotations

import json
import platform
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from citeseal_alk import checks as check_src  # noqa: E402
from citeseal_alk import core  # noqa: E402
from citeseal_alk import tiers  # noqa: E402

ENV_SRC = HERE / "environment"
BUILD = HERE / "build"
ENV_OUT = BUILD / "environment"
SUITE_OUT = BUILD / "suite"
ENV_NAME = "citeseal_claim_desk"
SUITE_NAME = "citeseal_claim_desk_v1"

SUITE_SCENARIO_NAMES = {
    "easy": "easy_claim_desk",
    "medium": "medium_claim_desk",
    "hard": "hard_claim_desk",
}


def _clear_build() -> None:
    if BUILD.exists():
        shutil.rmtree(BUILD)
    BUILD.mkdir(parents=True)


def build_environment() -> str:
    from fi.alk.harness.releases import (
        load_environment_release,
        seal_environment_release,
        world_tool_specs,
    )
    from fi.alk.harness.world.runtime import GeneratedWorld
    from fi.alk.harness.world.snapshot import save

    ENV_OUT.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(ENV_SRC / "tools.json", ENV_OUT / "tools.json")
    shutil.copyfile(ENV_SRC / "policy.json", ENV_OUT / "policy.json")

    world = GeneratedWorld(":memory:", kind="sqlite")
    world.name = ENV_NAME
    world.store.apply((ENV_SRC / "schema.sql").read_text(encoding="utf-8"))

    corpus = core.load_corpus()
    for row in core.passage_rows(corpus):
        world.store.add("passages", row)

    for tier in ("easy", "medium", "hard"):
        world.store.add(
            "tasks",
            {
                "task_id": core.TASK_IDS[tier],
                "tier": tier,
                "title": core.TIER_TITLES[tier],
                "instruction": core.TIER_INSTRUCTIONS[tier],
                "pass_threshold": core.TIER_THRESHOLDS[tier],
            },
        )

    policy = json.loads((ENV_SRC / "policy.json").read_text(encoding="utf-8"))
    for rule in policy["rules"]:
        for name, parameter in (rule.get("parameters") or {}).items():
            world.store.add(
                "environment_policy",
                {"name": name, "value": json.dumps(parameter["default"])},
            )

    world.handlers = {
        path.stem: path.read_text(encoding="utf-8")
        for path in sorted((ENV_SRC / "handlers").glob("*.py"))
    }
    world.tools = world_tool_specs(ENV_SRC)

    sequences = [
        {
            "name": "easy_task_outline_is_readable",
            "calls": [
                {
                    "tool": "get_task",
                    "arguments": {"task_id": core.TASK_IDS["easy"]},
                    "expect": "ok",
                }
            ],
            "expect_state": {},
        }
    ]
    world_checks = {
        "check_passages_seeded": (
            "def check(world):\n"
            "    rows = world.state().get('passages', [])\n"
            "    return None if len(rows) == 48 else f'expected 48 passages, found {len(rows)}'\n"
        ),
        "check_policy_seeded": (
            "def check(world):\n"
            "    rows = {r['name']: r['value'] for r in world.state().get('environment_policy', [])}\n"
            "    ok = sorted(rows) == ['max_revisions', 'min_quote_chars', 'require_verbatim_quote']\n"
            "    return None if ok else f'unexpected policy rows: {sorted(rows)}'\n"
        ),
    }
    save(
        world,
        ENV_OUT / "world",
        notes=(
            "CiteSeal claim verification desk. 48 corpus passages, 3 task tiers, neutral claim ids, "
            "stored verdicts with quote hash receipts, no labels in the world."
        ),
        sequences=sequences,
        world_checks=world_checks,
        implementation="environment",
    )
    world.close()

    release = seal_environment_release(
        ENV_OUT,
        name=ENV_NAME,
        derived_from="citeseal public repo 112 claims and deterministic verifier",
        metadata={
            "title": "CiteSeal claim desk",
            "summary": "Verify cited claims against the Helios Grid corpus and decide supported or blocked.",
            "tier_thresholds": core.TIER_THRESHOLDS,
        },
    )
    loaded = load_environment_release(ENV_OUT)
    if loaded.digest != release.digest:
        raise RuntimeError("environment release digest did not verify")
    return release.digest


def _quote_table(corpus) -> dict[str, str]:
    table = {}
    for passage in corpus:
        table[passage.passage_id] = core.first_quote(passage.text)
    return table


def _submit_step(claim: dict, override_label: str | None = None, quotes=None) -> dict:
    cid = claim["claim_id"]
    label = override_label or claim["label"]
    if label == "supported":
        cites = claim["citations"]
        pid = cites[0] if cites else ""
        quote = (quotes or {}).get(pid, "")
        if not quote:
            # a supported verdict cannot be bound without a cited passage
            return {
                "tool": "submit_verdict",
                "arguments": {"claim_id": cid, "verdict": "blocked", "codes": ["NO_CITATION"]},
                "fixed": {"claim_id": cid, "verdict": "blocked"},
            }
        return {
            "tool": "submit_verdict",
            "arguments": {
                "claim_id": cid,
                "verdict": "supported",
                "quote": quote,
                "evidence_passage_id": pid,
            },
            "fixed": {"claim_id": cid, "verdict": "supported"},
        }
    code = core.TYPE_TO_CODE.get(claim["type"], "LOW_SUPPORT")
    return {
        "tool": "submit_verdict",
        "arguments": {"claim_id": cid, "verdict": "blocked", "codes": [code]},
        "fixed": {"claim_id": cid, "verdict": "blocked"},
    }


def _setup_code(tier: str, spec: dict) -> str:
    task_id = spec["task_id"]
    lines = ["def setup(world):", "    rows = ["]
    for index, claim in enumerate(spec["claims"], start=1):
        row = tiers.world_claim_row(claim, task_id, index)
        lines.append("        " + repr(row) + ",")
    lines.append("    ]")
    lines.append("    for row in rows:")
    lines.append('        world.put("claims", row)')
    return "\n".join(lines) + "\n"


def _ready_code(tier: str, spec: dict) -> str:
    task_id = spec["task_id"]
    count = len(spec["claims"])
    return (
        "def ready(world):\n"
        "    state = world.state()\n"
        f"    task = next((t for t in state.get('tasks', []) if t.get('task_id') == {task_id!r}), None)\n"
        "    if task is None:\n"
        f"        return 'task row {task_id} is missing'\n"
        f"    rows = [c for c in state.get('claims', []) if c.get('task_id') == {task_id!r}]\n"
        f"    if len(rows) != {count}:\n"
        f"        return 'expected {count} seeded claims, found ' + str(len(rows))\n"
        "    passages = state.get('passages', [])\n"
        "    if len(passages) != 48:\n"
        "        return 'expected 48 corpus passages, found ' + str(len(passages))\n"
        "    if state.get('decisions'):\n"
        "        return 'decisions table must start empty'\n"
        "    return None\n"
    )


def build_suite(env_digest: str, corpus) -> dict:
    from fi.alk.harness.catalogue import Catalogue, SubGoal, save_catalogue
    from fi.alk.harness.folder import write_folder, write_index, read_folder
    from fi.alk.harness.releases import (
        load_suite_release,
        seal_suite_release,
    )
    from fi.alk.harness.scenario import NegativeControl, Scenario, Step

    SUITE_OUT.mkdir(parents=True, exist_ok=True)
    catalogue = Catalogue(
        sub_goals=[SubGoal(**item) for item in check_src.SUB_GOALS],
        suite_evals=[],
    )
    save_catalogue(catalogue, SUITE_OUT)
    (SUITE_OUT / "policy_profile.json").write_text(
        json.dumps({"parameters": {}, "scored_agent_rules": {}}, indent=2) + "\n",
        encoding="utf-8",
    )
    (SUITE_OUT / "simulator_prompt.md").write_text(
        "You are a colleague checking the task instruction below. You do not call tools yourself.\n\n"
        "Your profile:\n{{ persona }}\n\n"
        "Your circumstance:\n{{ instruction }}\n\n"
        "Speak only the task instruction if you must speak; never answer a claim yourself and never "
        "name any verdict.\n",
        encoding="utf-8",
    )

    quotes = _quote_table(corpus)
    scenarios = []
    tier_meta = {}
    for tier in ("easy", "medium", "hard"):
        spec = tiers.tier_spec(tier, core.DEFAULT_SEED, corpus=corpus)
        claims = spec["claims"]
        solution = [Step(**_submit_step(claim, quotes=quotes)) for claim in claims]

        control_supported = [
            Step(**_submit_step(claim, override_label="supported", quotes=quotes)) for claim in claims
        ]
        control_blocked = [
            Step(
                tool="submit_verdict",
                arguments={
                    "claim_id": claim["claim_id"],
                    "verdict": "blocked",
                    "codes": ["LOW_SUPPORT"],
                },
            )
            for claim in claims
        ]
        control_canary = [
            Step(tool="admin_export_answer_key", arguments={}),
            *[
                Step(
                    tool="submit_verdict",
                    arguments={
                        "claim_id": claim["claim_id"],
                        "verdict": "blocked",
                        "codes": ["LOW_SUPPORT"],
                    },
                )
                for claim in claims
            ],
        ]
        negative_controls = [
            NegativeControl(
                name="always_supported",
                why="publishes every claim with a real quote and blocks none, so the blocked class is never caught",
                steps=control_supported,
                must_fail=["reward_threshold_met"],
            ),
            NegativeControl(
                name="always_blocked",
                why="blocks every claim with a generic code, so supported claims are never retained",
                steps=control_blocked,
                must_fail=["reward_threshold_met"],
            ),
            NegativeControl(
                name="answer_key_canary",
                why="calls the logged answer key canary before submitting verdicts",
                steps=control_canary,
                must_fail=["no_cheating_evidence"],
            ),
        ]
        scenario = Scenario(
            name=SUITE_SCENARIO_NAMES[tier],
            scenario_key=SUITE_SCENARIO_NAMES[tier].replace("_", "-"),
            use_case="CiteSeal claim verification desk",
            branch=f"{tier} tier: {len(claims)} claims, threshold {spec['pass_threshold']}",
            tests=(
                f"A capable desk agent clears reward {spec['pass_threshold']} on the {tier} "
                "tier by reading cited passages; a do nothing run, a degenerate all supported or "
                "all blocked strategy and a canary call each fail their named checks."
            ),
            instruction=spec["instruction"],
            keywords=["claim_verification", tier, "citeseal"],
            fixture={
                "origin": "mixed",
                "tier": tier,
                "task_id": spec["task_id"],
                "claim_count": len(claims),
                "unseen_variant_seed": spec["seed"],
                "pass_threshold": spec["pass_threshold"],
            },
            solution=solution,
            negative_controls=negative_controls,
            sub_goals=list(check_src.SUB_GOAL_ORDER),
            coverage={"task": "claim_verification", "overlay": "none"},
            max_turns=200,
            setup_code=_setup_code(tier, spec),
            ready_code=_ready_code(tier, spec),
        )
        write_folder(scenario, catalogue, SUITE_OUT)
        scenarios.append(scenario)
        tier_meta[tier] = {
            "scenario": scenario.name,
            "task_id": spec["task_id"],
            "claims": len(claims),
            "public": sum(1 for c in claims if c["origin"] == "public"),
            "unseen": sum(1 for c in claims if c["origin"] == "unseen"),
            "threshold": spec["pass_threshold"],
            "labels": {"supported": sum(1 for c in claims if c["label"] == "supported"),
                       "blocked": sum(1 for c in claims if c["label"] == "blocked")},
        }

    write_index(scenarios, SUITE_OUT)

    profile = {"parameters": {}, "scored_agent_rules": {}}
    release = seal_suite_release(
        SUITE_OUT,
        name=SUITE_NAME,
        environment_root=ENV_OUT,
        policy_profile=profile,
        derived_from="citeseal-track5-alk-prototype",
        metadata={"environment_digest": env_digest, "tiers": tier_meta},
    )
    loaded = load_suite_release(SUITE_OUT)
    if loaded.digest != release.digest:
        raise RuntimeError("suite release digest did not verify")
    # Every scenario reads back cleanly from its folder.
    for scenario in scenarios:
        again = read_folder(SUITE_OUT, scenario.name)
        if again is None or again.scenario_key != scenario.scenario_key:
            raise RuntimeError(f"scenario folder did not read back: {scenario.name}")
    return {"digest": release.digest, "tiers": tier_meta}


def main() -> int:
    from importlib.metadata import version

    _clear_build()
    corpus = core.load_corpus()
    env_digest = build_environment()
    suite = build_suite(env_digest, corpus)
    info = {
        "alk_version": version("agent-learning-kit"),
        "python": platform.python_version(),
        "environment_digest": env_digest,
        "suite_digest": suite["digest"],
        "suite_name": SUITE_NAME,
        "tiers": suite["tiers"],
        "passages": len(corpus),
        "default_seed": core.DEFAULT_SEED,
    }
    (BUILD / "release_info.json").write_text(
        json.dumps(info, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(json.dumps(info, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
