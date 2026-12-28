import json
import re

_CLAIM_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_\-]{0,40}$")


def handle(args, db):
    claim_id = args.get("claim_id")
    if not isinstance(claim_id, str) or not _CLAIM_RE.match(claim_id):
        raise ToolError("claim_id must look like Q-001", "invalid_input")
    row = db.one(
        "SELECT claim_id, task_id, text, citations FROM claims WHERE claim_id = ?",
        [claim_id],
    )
    if row is None:
        raise ToolError("no such claim: " + claim_id, "not_found")
    return {
        "claim_id": row["claim_id"],
        "task_id": row["task_id"],
        "text": row["text"],
        "citations": json.loads(row["citations"]),
    }
