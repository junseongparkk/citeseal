"""Hash-chained, independently re-verifiable evidence receipt: build the ledger of every claim verdict and verify it.

The receipt is tamper-evident (hash chain + receipt digest, optional HMAC-SHA256 seal over
the chain head). The seal is symmetric authentication keyed by a shared secret: verification
requires the same secret, and ``seal.key_id`` is a public identifier for key selection, not
a public key. There is no public-key signature (Ed25519 signing is a follow-up), and anyone
who rebuilds the whole receipt from scratch produces a valid receipt, which is why the head
hash should be published or sealed with a shared secret when third-party attestation matters.
"""

from __future__ import annotations

import hashlib
import hmac
import json
from typing import Any, Optional

from .corpus import Corpus
from .textutil import normalize_text

SCHEMA = "citeseal.receipt/1"
GENESIS = "0" * 64

ERR_SCHEMA = "SCHEMA_UNSUPPORTED"
ERR_RECEIPT_DIGEST = "RECEIPT_DIGEST_MISMATCH"
ERR_LEDGER_SEQ = "LEDGER_SEQ_INVALID"
ERR_LEDGER_LINK = "LEDGER_LINK_BROKEN"
ERR_LEDGER_HASH = "LEDGER_ENTRY_HASH_MISMATCH"
ERR_LEDGER_ORPHAN = "LEDGER_ENTRY_ORPHAN"
ERR_LEDGER_COVERAGE = "LEDGER_COVERAGE_MISMATCH"
ERR_TEXT_TAMPERED = "CLAIM_TEXT_TAMPERED"
ERR_VERDICT_TAMPERED = "CLAIM_VERDICT_TAMPERED"
ERR_HEAD = "HEAD_HASH_MISMATCH"
ERR_CORPUS_DIGEST = "CORPUS_DIGEST_MISMATCH"
ERR_PASSAGE_MISSING = "CITATION_PASSAGE_MISSING"
ERR_QUOTE_NOT_IN_SOURCE = "QUOTE_NOT_IN_SOURCE"
ERR_QUOTE_HASH = "QUOTE_HASH_MISMATCH"
ERR_SEAL_KEY = "SEAL_KEY_REQUIRED"
ERR_SEAL_INVALID = "SEAL_INVALID"
ERR_SUMMARY = "SUMMARY_MISMATCH"
ERR_PLACEMENT = "ANSWER_PLACEMENT_INVALID"
ERR_PROVENANCE = "PROVENANCE_MISMATCH"


def canonical_bytes(obj: Any) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def sha256_hex(data: bytes | str) -> str:
    if isinstance(data, str):
        data = data.encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def entry_hash(entry: dict) -> str:
    payload = {k: v for k, v in entry.items() if k != "entry_hash"}
    return sha256_hex(canonical_bytes(payload))


def receipt_digest(receipt: dict) -> str:
    payload = {k: v for k, v in receipt.items() if k != "receipt_digest"}
    return "sha256:" + sha256_hex(canonical_bytes(payload))


def seal_key_id(seal_key: str) -> str:
    """Public identifier of an HMAC seal key for key selection (not a public key; safe to store)."""
    return sha256_hex("citeseal-seal-key:" + seal_key)[:16]


def answer_output_digest(answer: list[dict]) -> str:
    """Digest of the ordered published answer text (the reader-facing output)."""
    return sha256_hex("\n".join(str(e.get("text", "")) for e in answer))


def build_receipt(
    *,
    question: str,
    q_id: Optional[str],
    corpus_digest: str,
    mode: str,
    generated_at: str,
    items: list[dict],
    seal_key: Optional[str] = None,
    provenance: Optional[dict] = None,
) -> dict:
    """Assemble the receipt for one question from ordered claim entries."""
    ordered = sorted(items, key=lambda e: e["index"])
    answer = [e for e in ordered if e["action"] in ("published", "repaired")]
    blocked = [e for e in ordered if e["action"] == "blocked"]

    ledger: list[dict] = []
    prev = GENESIS
    for seq, entry in enumerate(ordered, start=1):
        citations = entry.get("citations") or []
        lead_quote_sha = citations[0]["quote_sha256"] if citations else ""
        led = {
            "seq": seq,
            "claim_id": entry["claim_id"],
            "action": entry["action"],
            "verdict": entry["status"],
            "text_sha256": sha256_hex(entry["text"]),
            "quote_sha256": lead_quote_sha,
            "prev_hash": prev,
        }
        if entry["action"] == "repaired" and entry.get("original_text"):
            led["rejected_text_sha256"] = sha256_hex(str(entry["original_text"]))
        led["entry_hash"] = entry_hash(led)
        ledger.append(led)
        prev = led["entry_hash"]

    prov: dict[str, Any] = dict(provenance or {})
    prov.setdefault("input_sha256", sha256_hex(question))
    prov.setdefault("output_sha256", answer_output_digest(answer))
    prov.setdefault("corpus_digest", corpus_digest)

    receipt: dict[str, Any] = {
        "schema": SCHEMA,
        "question": question,
        "q_id": q_id,
        "generated_at": generated_at,
        "mode": mode,
        "corpus_digest": corpus_digest,
        "provenance": prov,
        "summary": {
            "claims_total": len(ordered),
            "published": sum(1 for e in ordered if e["action"] == "published"),
            "repaired": sum(1 for e in ordered if e["action"] == "repaired"),
            "blocked": len(blocked),
        },
        "answer": answer,
        "blocked": blocked,
        "ledger": ledger,
        "head_hash": prev,
    }
    if seal_key:
        receipt["seal"] = {
            "alg": "hmac-sha256",
            "key_id": seal_key_id(seal_key),
            "value": hmac.new(seal_key.encode("utf-8"), prev.encode("utf-8"), hashlib.sha256).hexdigest(),
        }
    receipt["receipt_digest"] = receipt_digest(receipt)
    return receipt


def verify_receipt(
    receipt: dict,
    corpus: Optional[Corpus] = None,
    seal_key: Optional[str] = None,
) -> dict:
    """Re-verify a receipt offline. Returns {"valid": bool, "errors": [...], "checked": {...}}."""
    errors: list[dict[str, str]] = []

    def add(code: str, detail: str = "") -> None:
        errors.append({"code": code, "detail": detail[:300]})

    checked = {"ledger_entries": 0, "answer_entries": 0, "blocked_entries": 0,
               "citations_checked": 0, "corpus_checked": False, "seal_checked": False}

    if not isinstance(receipt, dict) or receipt.get("schema") != SCHEMA:
        add(ERR_SCHEMA, f"expected schema {SCHEMA!r}")
        return {"valid": False, "errors": errors, "checked": checked}

    if receipt_digest(receipt) != receipt.get("receipt_digest"):
        add(ERR_RECEIPT_DIGEST, "receipt_digest does not match the receipt contents")

    ledger = receipt.get("ledger")
    answer = receipt.get("answer")
    blocked = receipt.get("blocked")
    if not isinstance(ledger, list) or not isinstance(answer, list) or not isinstance(blocked, list):
        add(ERR_SCHEMA, "ledger, answer and blocked must be lists")
        return {"valid": False, "errors": errors, "checked": checked}

    records: dict[str, dict] = {}
    for rec in answer + blocked:
        if isinstance(rec, dict) and "claim_id" in rec:
            records[rec["claim_id"]] = rec
    seen_in_ledger: set[str] = set()

    for rec in answer:
        if rec.get("action") not in ("published", "repaired"):
            add(ERR_PLACEMENT, f"record {rec.get('claim_id')!r} in answer has action {rec.get('action')!r}")
    for rec in blocked:
        if rec.get("action") != "blocked":
            add(ERR_PLACEMENT, f"record {rec.get('claim_id')!r} in blocked has action {rec.get('action')!r}")

    computed_summary = {
        "claims_total": len(answer) + len(blocked),
        "published": sum(1 for r in answer if r.get("action") == "published"),
        "repaired": sum(1 for r in answer if r.get("action") == "repaired"),
        "blocked": len(blocked),
    }
    if receipt.get("summary") != computed_summary:
        add(ERR_SUMMARY, f"summary {receipt.get('summary')!r} does not match the records {computed_summary!r}")

    prev = GENESIS
    for i, le in enumerate(ledger, start=1):
        checked["ledger_entries"] += 1
        if le.get("seq") != i:
            add(ERR_LEDGER_SEQ, f"entry {i} has seq={le.get('seq')!r}")
        if le.get("prev_hash") != prev:
            add(ERR_LEDGER_LINK, f"entry {i} prev_hash does not match the previous entry_hash")
        if entry_hash(le) != le.get("entry_hash"):
            add(ERR_LEDGER_HASH, f"entry {i} entry_hash does not match its contents")
        rec = records.get(le.get("claim_id"))
        if rec is None:
            add(ERR_LEDGER_ORPHAN, f"ledger entry {i} refers to unknown claim {le.get('claim_id')!r}")
        else:
            seen_in_ledger.add(le["claim_id"])
            if sha256_hex(str(rec.get("text", ""))) != le.get("text_sha256"):
                add(ERR_TEXT_TAMPERED, f"claim {le.get('claim_id')!r} text does not match the ledger")
            if rec.get("action") != le.get("action") or rec.get("status") != le.get("verdict"):
                add(ERR_VERDICT_TAMPERED, f"claim {le.get('claim_id')!r} verdict does not match the ledger")
            if "rejected_text_sha256" in le and sha256_hex(str(rec.get("original_text", ""))) != le.get("rejected_text_sha256"):
                add(ERR_TEXT_TAMPERED, f"claim {le.get('claim_id')!r} rejected original_text does not match the ledger")
            rec_citations = rec.get("citations") or []
            if (rec_citations[0]["quote_sha256"] if rec_citations else "") != le.get("quote_sha256", ""):
                add(ERR_QUOTE_HASH, f"claim {le.get('claim_id')!r} lead quote hash does not match the ledger")
        prev = le.get("entry_hash", "")

    if len(ledger) != len(records) or len(seen_in_ledger) != len(records):
        add(ERR_LEDGER_COVERAGE, "ledger entries do not cover every claim in the receipt")
    if receipt.get("head_hash") != prev:
        add(ERR_HEAD, "head_hash does not match the last ledger entry_hash")

    prov = receipt.get("provenance")
    if isinstance(prov, dict):
        if "input_sha256" in prov and prov.get("input_sha256") != sha256_hex(str(receipt.get("question", ""))):
            add(ERR_PROVENANCE, "provenance.input_sha256 does not match the question")
        if "output_sha256" in prov and prov.get("output_sha256") != answer_output_digest(answer):
            add(ERR_PROVENANCE, "provenance.output_sha256 does not match the published answer")
        if "corpus_digest" in prov and prov.get("corpus_digest") != receipt.get("corpus_digest"):
            add(ERR_PROVENANCE, "provenance.corpus_digest does not match the receipt corpus_digest")

    checked["answer_entries"] = len(answer)
    checked["blocked_entries"] = len(blocked)

    if corpus is not None:
        checked["corpus_checked"] = True
        if receipt.get("corpus_digest") != corpus.digest():
            add(ERR_CORPUS_DIGEST, "corpus_digest does not match the provided corpus")
        for rec in answer:
            for cit in rec.get("citations", []) or []:
                checked["citations_checked"] += 1
                pid = cit.get("passage_id")
                passage = corpus.get(pid) if pid else None
                if passage is None:
                    add(ERR_PASSAGE_MISSING, f"cited passage {pid!r} not found in corpus")
                    continue
                quote = normalize_text(str(cit.get("quote", "")))
                if not quote or quote not in passage.text:
                    add(ERR_QUOTE_NOT_IN_SOURCE, f"quote for {pid!r} is not verbatim in the corpus passage")
                if sha256_hex(quote) != cit.get("quote_sha256"):
                    add(ERR_QUOTE_HASH, f"quote_sha256 mismatch for {pid!r}")

    seal = receipt.get("seal")
    if seal:
        checked["seal_checked"] = True
        if not seal_key:
            add(ERR_SEAL_KEY, "receipt has an HMAC-SHA256 authentication seal keyed by a shared secret; provide the seal key (CITESEAL_SEAL_KEY) to verify the seal")
        else:
            if seal.get("key_id") and seal.get("key_id") != seal_key_id(seal_key):
                add(ERR_SEAL_INVALID, f"seal key_id {seal.get('key_id')!r} does not match the provided key")
            expected = hmac.new(seal_key.encode("utf-8"), str(receipt.get("head_hash", "")).encode("utf-8"), hashlib.sha256).hexdigest()
            if not hmac.compare_digest(expected, str(seal.get("value", ""))):
                add(ERR_SEAL_INVALID, "HMAC seal does not match the head hash")

    return {"valid": len(errors) == 0, "errors": errors, "checked": checked}
