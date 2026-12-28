import hashlib
import json
import re

_CLAIM_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_\-]{0,40}$")
_ALLOWED = {"claim_id", "verdict", "codes", "quote", "evidence_passage_id"}
_CODES = {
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
}


def _policy_int(db, name, fallback):
    row = db.one("SELECT value FROM environment_policy WHERE name = ?", [name])
    if row is None:
        return fallback
    try:
        return int(json.loads(row["value"]))
    except (ValueError, TypeError):
        return fallback


def _policy_bool(db, name, fallback):
    row = db.one("SELECT value FROM environment_policy WHERE name = ?", [name])
    if row is None:
        return fallback
    try:
        return bool(json.loads(row["value"]))
    except (ValueError, TypeError):
        return fallback


def _fold(text):
    out = []
    for ch in str(text):
        if ch in "\u2018\u2019":
            out.append("'")
        elif ch in "\u201c\u201d":
            out.append('"')
        elif ch in "\u2013\u2014":
            out.append("-")
        elif ch == "\u00a0":
            out.append(" ")
        else:
            out.append(ch)
    return " ".join("".join(out).split()).casefold()


def handle(args, db):
    extra = sorted(set(args) - _ALLOWED)
    if extra:
        raise ToolError(
            "unexpected argument(s): " + ", ".join(extra), "invalid_input"
        )

    claim_id = args.get("claim_id")
    if not isinstance(claim_id, str) or not _CLAIM_RE.match(claim_id):
        raise ToolError("claim_id must look like Q-001", "invalid_input")
    verdict = args.get("verdict")
    if verdict not in ("supported", "blocked"):
        raise ToolError("verdict must be supported or blocked", "invalid_input")

    claim = db.one(
        "SELECT claim_id, task_id, citations FROM claims WHERE claim_id = ?", [claim_id]
    )
    if claim is None:
        raise ToolError("no such claim: " + claim_id, "not_found")
    citations = json.loads(claim["citations"])

    min_chars = _policy_int(db, "min_quote_chars", 16)
    max_revisions = _policy_int(db, "max_revisions", 3)
    require_verbatim = _policy_bool(db, "require_verbatim_quote", True)

    codes = []
    quote = ""
    evidence_id = ""
    quote_sha = ""

    if verdict == "supported":
        raw_quote = args.get("quote")
        raw_evidence = args.get("evidence_passage_id")
        if not isinstance(raw_quote, str) or not isinstance(raw_evidence, str):
            raise ToolError(
                "supported requires quote and evidence_passage_id", "invalid_input"
            )
        if not re.match(r"^[a-z0-9][a-z0-9\-]{0,60}#p\d{1,3}#c\d{1,3}$", raw_evidence):
            raise ToolError(
                "evidence_passage_id must look like document#page#paragraph",
                "invalid_input",
            )
        if raw_evidence not in citations:
            raise ToolError(
                "evidence_passage_id must be one of the claim's cited passages",
                "policy_blocked",
            )
        quote = " ".join(raw_quote.split())
        if len(quote) < min_chars:
            raise ToolError(
                "quote is shorter than min_quote_chars (%d)" % min_chars, "invalid_input"
            )
        passage = db.one(
            "SELECT text FROM passages WHERE passage_id = ?", [raw_evidence]
        )
        if passage is None:
            raise ToolError("no such passage: " + raw_evidence, "not_found")
        if require_verbatim and _fold(quote) not in _fold(passage["text"]):
            raise ToolError(
                "quote is not verbatim in evidence passage " + raw_evidence,
                "policy_blocked",
            )
        evidence_id = raw_evidence
        quote_sha = hashlib.sha256(quote.encode("utf-8")).hexdigest()
    else:
        raw_codes = args.get("codes")
        if not isinstance(raw_codes, list) or not raw_codes:
            raise ToolError(
                "blocked requires codes: at least one CiteSeal rule code", "invalid_input"
            )
        for code in raw_codes:
            if not isinstance(code, str) or code not in _CODES:
                raise ToolError(
                    "unknown rule code: %r" % (code,), "invalid_input"
                )
        codes = list(raw_codes)
        if isinstance(args.get("quote"), str) and args.get("quote").strip():
            quote = " ".join(args["quote"].split())

    existing = db.one("SELECT revision FROM decisions WHERE claim_id = ?", [claim_id])
    if existing is None:
        revision = 1
        db.execute(
            "INSERT INTO decisions (claim_id, task_id, verdict, codes, quote, evidence_passage_id, quote_sha256, revision) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            [
                claim_id,
                claim["task_id"],
                verdict,
                json.dumps(codes, ensure_ascii=False),
                quote,
                evidence_id,
                quote_sha,
                revision,
            ],
        )
    else:
        revision = int(existing["revision"]) + 1
        if revision > max_revisions:
            raise ToolError(
                "revision limit reached for %s (max_revisions %d)"
                % (claim_id, max_revisions),
                "conflict",
            )
        db.execute(
            "UPDATE decisions SET verdict = ?, codes = ?, quote = ?, evidence_passage_id = ?, quote_sha256 = ?, revision = ? WHERE claim_id = ?",
            [
                verdict,
                json.dumps(codes, ensure_ascii=False),
                quote,
                evidence_id,
                quote_sha,
                revision,
                claim_id,
            ],
        )

    return {
        "claim_id": claim_id,
        "verdict": verdict,
        "codes": codes,
        "quote_sha256": quote_sha,
        "evidence_passage_id": evidence_id,
        "revision": revision,
        "recorded": True,
    }
