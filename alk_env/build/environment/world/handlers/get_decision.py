import json
import re

_CLAIM_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_\-]{0,40}$")


def handle(args, db):
    claim_id = args.get("claim_id")
    if not isinstance(claim_id, str) or not _CLAIM_RE.match(claim_id):
        raise ToolError("claim_id must look like Q-001", "invalid_input")
    row = db.one(
        "SELECT claim_id, task_id, verdict, codes, quote, evidence_passage_id, quote_sha256, revision FROM decisions WHERE claim_id = ?",
        [claim_id],
    )
    if row is None:
        return {"claim_id": claim_id, "recorded": False}
    return {
        "claim_id": row["claim_id"],
        "task_id": row["task_id"],
        "recorded": True,
        "verdict": row["verdict"],
        "codes": json.loads(row["codes"]),
        "quote": row["quote"],
        "quote_sha256": row["quote_sha256"],
        "evidence_passage_id": row["evidence_passage_id"],
        "revision": row["revision"],
    }
