RULE_CODES = (
    "QUOTE_NOT_IN_SOURCE",
    "NUMERIC_MISMATCH",
    "NUMERIC_DIRECTION_MISMATCH",
    "NUMBER_ATTRIBUTION_MISMATCH",
    "NEGATION_MISMATCH",
    "DIRECTION_WORD_CONTRADICTED",
    "WORD_POLARITY_MISMATCH",
    "NO_CITATION",
    "CITATION_UNRESOLVED",
    "ENTITY_NOT_IN_SOURCE",
    "DIRECTION_WORD_NOT_IN_SOURCE",
    "UNSUPPORTED_CAUSE",
    "UNSUPPORTED_SUPERLATIVE",
    "UNSUPPORTED_SCOPE",
    "UNSUPPORTED_COMPARISON",
    "LOW_SUPPORT",
)


def check(world, calls, reference=None):
    import json

    state = world.state()
    decisions = [d for d in state.get("decisions", []) if d.get("verdict") == "blocked"]
    if not decisions:
        return "not done: no blocked decision carries a rule code"
    for d in decisions:
        cid = str(d.get("claim_id"))
        try:
            codes = json.loads(d.get("codes") or "[]")
        except ValueError:
            codes = []
        if not isinstance(codes, list) or not codes:
            return "blocked decision without a rule code: " + cid
        for code in codes:
            if str(code) not in RULE_CODES:
                return "unknown rule code on " + cid
    return None


if __name__ == "__main__":
    # Run this check by hand against what a run left behind. The first argument is anything
    # inside the saved world's folder, because not every world has a database to name:
    #     python <this file> <world folder>/manifest.json [calls.json]
    import json as _json
    import sys as _sys
    from pathlib import Path as _Path

    from fi.alk.harness.world.runtime import Call as _Call
    from fi.alk.harness.world.snapshot import restore as _restore

    _world = _restore(_Path(_sys.argv[1]).parent) if len(_sys.argv) > 1 else None
    _calls = []
    if len(_sys.argv) > 2:
        _calls = [_Call(**_one) for _one in _json.loads(_Path(_sys.argv[2]).read_text())]
    _said = check(_world, _calls)
    _held = _said is None or _said is True or (isinstance(_said, str) and not _said.strip())
    # Only the verdict: a failure names the records it read, so it is not written to the console.
    print("held" if _held else "FAILED")
    raise SystemExit(0 if _held else 1)
