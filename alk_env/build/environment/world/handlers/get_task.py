import json


def handle(args, db):
    task_id = args.get("task_id")
    if not isinstance(task_id, str) or not task_id.strip():
        raise ToolError("task_id must be a non-empty string", "invalid_input")
    task = db.one(
        "SELECT task_id, tier, title, instruction, pass_threshold FROM tasks WHERE task_id = ?",
        [task_id],
    )
    if task is None:
        raise ToolError("no such task: " + task_id, "not_found")
    rows = db.query(
        "SELECT claim_id, text, citations FROM claims WHERE task_id = ? ORDER BY idx",
        [task_id],
    )
    claims = [
        {
            "claim_id": row["claim_id"],
            "text": row["text"],
            "citations": json.loads(row["citations"]),
        }
        for row in rows
    ]
    return {
        "task_id": task["task_id"],
        "tier": task["tier"],
        "title": task["title"],
        "instruction": task["instruction"],
        "pass_threshold": task["pass_threshold"],
        "claims": claims,
        "claim_count": len(claims),
    }
