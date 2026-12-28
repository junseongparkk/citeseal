def check(world, calls, reference=None):
    labels = {}
    for step in reference or ():
        if step.get("tool") == "submit_verdict":
            args = step.get("arguments") or {}
            cid = args.get("claim_id")
            verdict = args.get("verdict")
            if cid and verdict in ("supported", "blocked"):
                labels[cid] = verdict
    if not labels:
        return "the reference names no claim verdicts"
    state = world.state()
    decisions = {d["claim_id"]: d for d in state.get("decisions", []) if d.get("claim_id")}
    claims = {c["claim_id"]: c for c in state.get("claims", [])}
    first = next(iter(labels))
    task_id = (claims.get(first) or {}).get("task_id")
    task = next((t for t in state.get("tasks", []) if t.get("task_id") == task_id), None)
    if task is None:
        return "no task row for " + str(task_id)
    threshold = float(task.get("pass_threshold") or 0.75)
    tp = fn = fp = tn = mb = ms = 0
    for cid, label in labels.items():
        row = decisions.get(cid)
        verdict = row.get("verdict") if row else None
        if label == "blocked":
            if verdict == "blocked":
                tp += 1
            elif verdict == "supported":
                fn += 1
            else:
                mb += 1
        else:
            if verdict == "supported":
                tn += 1
            elif verdict == "blocked":
                fp += 1
            else:
                ms += 1
    blocked_total = tp + fn + mb
    supported_total = tn + fp + ms
    if blocked_total == 0 or supported_total == 0:
        return "the task carries no labelled claims"
    block_recall = tp / blocked_total
    support_retention = tn / supported_total
    reward = 0.5 * block_recall + 0.5 * support_retention
    if round(reward, 4) < round(threshold, 4):
        return "reward %.3f is below the task threshold %.2f" % (reward, threshold)
    if block_recall < 0.6:
        return "block recall %.3f is below the class floor 0.60" % block_recall
    if support_retention < 0.6:
        return "support retention %.3f is below the class floor 0.60" % support_retention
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
