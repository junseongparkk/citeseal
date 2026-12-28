import copy
import unittest

from tests.support import tiny_corpus  # noqa: F401

from citeseal.corpus import Corpus, parse_document
from citeseal.ledger import (
    ERR_CORPUS_DIGEST,
    ERR_HEAD,
    ERR_LEDGER_COVERAGE,
    ERR_LEDGER_HASH,
    ERR_LEDGER_LINK,
    ERR_PASSAGE_MISSING,
    ERR_PROVENANCE,
    ERR_QUOTE_HASH,
    ERR_QUOTE_NOT_IN_SOURCE,
    ERR_RECEIPT_DIGEST,
    ERR_SCHEMA,
    ERR_SEAL_INVALID,
    ERR_SEAL_KEY,
    ERR_SUMMARY,
    ERR_PLACEMENT,
    ERR_TEXT_TAMPERED,
    ERR_VERDICT_TAMPERED,
    SCHEMA,
    build_receipt,
    entry_hash,
    receipt_digest,
    sha256_hex,
    verify_receipt,
)

QUOTE = "The Orion Bridge opened in May 2024"


def sample_items():
    citation = {
        "passage_id": "tiny#p1#c1",
        "doc_id": "tiny",
        "title": "Tiny Test Document",
        "page": 1,
        "paragraph": 1,
        "quote": QUOTE,
        "quote_sha256": sha256_hex(QUOTE),
    }
    guard = {
        "engine": "offline.deterministic", "eval_name": "faithfulness", "score": 0.9,
        "passed": True, "reason": "ok", "threshold": 0.6, "latency_ms": 0.0, "fallback_from": None,
    }
    return [
        {
            "claim_id": "c1", "index": 1, "action": "published", "text": QUOTE, "status": "supported",
            "codes": [], "findings": [], "score": 0.9, "coverage": 1.0, "recovered": False,
            "guard": guard, "citations": [citation],
        },
        {
            "claim_id": "c2", "index": 2, "action": "blocked", "text": "Something false.", "status": "contradicted",
            "codes": ["NUMERIC_MISMATCH"], "findings": [], "score": 0.45, "coverage": 0.5,
            "recovered": False, "guard": guard, "citations": [],
        },
    ]


def make_receipt(seal_key=None):
    corpus = tiny_corpus()
    return build_receipt(
        question="When did the Orion Bridge open?",
        q_id="T1",
        corpus_digest=corpus.digest(),
        mode="offline",
        generated_at="2026-12-27T00:00:00Z",
        items=sample_items(),
        seal_key=seal_key,
    )


def codes(result):
    return {e["code"] for e in result["errors"]}


def reseal(receipt):
    receipt["receipt_digest"] = receipt_digest(receipt)
    return receipt


class LedgerTests(unittest.TestCase):
    def setUp(self):
        self.corpus = tiny_corpus()

    def test_valid_receipt_verifies(self):
        receipt = make_receipt()
        result = verify_receipt(receipt, self.corpus)
        self.assertTrue(result["valid"], result["errors"])
        self.assertEqual(result["checked"]["ledger_entries"], 2)
        self.assertEqual(result["checked"]["answer_entries"], 1)
        self.assertEqual(result["checked"]["blocked_entries"], 1)
        self.assertEqual(result["checked"]["citations_checked"], 1)
        self.assertFalse(result["checked"]["seal_checked"])

    def test_chain_links(self):
        receipt = make_receipt()
        self.assertEqual(receipt["ledger"][1]["prev_hash"], receipt["ledger"][0]["entry_hash"])
        self.assertEqual(receipt["head_hash"], receipt["ledger"][1]["entry_hash"])

    def test_tampered_answer_text_detected(self):
        receipt = make_receipt()
        receipt["answer"][0]["text"] = "The Orion Bridge opened in June 2024."
        result = verify_receipt(receipt, self.corpus)
        self.assertFalse(result["valid"])
        self.assertIn(ERR_TEXT_TAMPERED, codes(result))
        self.assertIn(ERR_RECEIPT_DIGEST, codes(result))

    def test_tampered_verdict_detected_even_after_resealing_digest(self):
        receipt = make_receipt()
        receipt["blocked"][0]["status"] = "supported"
        reseal(receipt)
        result = verify_receipt(receipt, self.corpus)
        self.assertFalse(result["valid"])
        self.assertIn(ERR_VERDICT_TAMPERED, codes(result))

    def test_tampered_ledger_entry_hash_detected(self):
        receipt = make_receipt()
        receipt["ledger"][0]["verdict"] = "blocked"
        reseal(receipt)
        result = verify_receipt(receipt, self.corpus)
        self.assertIn(ERR_LEDGER_HASH, codes(result))

    def test_broken_link_detected(self):
        receipt = make_receipt()
        receipt["ledger"][1]["prev_hash"] = "f" * 64
        reseal(receipt)
        result = verify_receipt(receipt, self.corpus)
        self.assertIn(ERR_LEDGER_LINK, codes(result))

    def test_head_mismatch_detected(self):
        receipt = make_receipt()
        receipt["head_hash"] = "0" * 64
        reseal(receipt)
        result = verify_receipt(receipt, self.corpus)
        self.assertIn(ERR_HEAD, codes(result))

    def test_deleted_ledger_entry_detected(self):
        receipt = make_receipt()
        receipt["ledger"] = receipt["ledger"][:1]
        reseal(receipt)
        result = verify_receipt(receipt, self.corpus)
        self.assertIn(ERR_LEDGER_COVERAGE, codes(result))

    def test_extra_answer_record_detected(self):
        receipt = make_receipt()
        extra = copy.deepcopy(receipt["answer"][0])
        extra["claim_id"] = "c9"
        receipt["answer"].append(extra)
        reseal(receipt)
        result = verify_receipt(receipt, self.corpus)
        self.assertIn(ERR_LEDGER_COVERAGE, codes(result))

    def test_quote_not_in_corpus_detected(self):
        receipt = make_receipt()
        receipt["answer"][0]["citations"][0]["quote"] = "The Orion Bridge opened in June 2024."
        receipt["answer"][0]["citations"][0]["quote_sha256"] = sha256_hex("The Orion Bridge opened in June 2024.")
        reseal(receipt)
        result = verify_receipt(receipt, self.corpus)
        self.assertIn(ERR_QUOTE_NOT_IN_SOURCE, codes(result))
        self.assertIn(ERR_QUOTE_HASH, codes(result))

    def test_wrong_corpus_detected(self):
        other_doc = """---
doc_id: other
title: Other Document
---
<!-- page: 1 -->
A different document entirely.
"""
        other = Corpus(parse_document(other_doc))
        receipt = make_receipt()
        result = verify_receipt(receipt, other)
        self.assertFalse(result["valid"])
        self.assertIn(ERR_CORPUS_DIGEST, codes(result))
        self.assertIn(ERR_PASSAGE_MISSING, codes(result))

    def test_unknown_schema_rejected(self):
        receipt = make_receipt()
        receipt["schema"] = "something-else"
        result = verify_receipt(receipt, self.corpus)
        self.assertFalse(result["valid"])
        self.assertEqual(codes(result), {ERR_SCHEMA})

    def test_seal_with_hmac_requires_correct_key(self):
        receipt = make_receipt(seal_key="seal-key-1")
        self.assertIn("seal", receipt)
        self.assertTrue(verify_receipt(receipt, self.corpus, seal_key="seal-key-1")["valid"])
        missing = verify_receipt(receipt, self.corpus)
        self.assertIn(ERR_SEAL_KEY, codes(missing))
        wrong = verify_receipt(receipt, self.corpus, seal_key="other-key")
        self.assertIn(ERR_SEAL_INVALID, codes(wrong))

    def test_seal_key_id_is_an_identifier_and_checked(self):
        receipt = make_receipt(seal_key="seal-key-1")
        self.assertEqual(len(receipt["seal"]["key_id"]), 16)
        self.assertNotIn("seal-key-1", receipt["seal"]["key_id"])
        self.assertTrue(verify_receipt(receipt, self.corpus, seal_key="seal-key-1")["valid"])
        receipt["seal"]["key_id"] = "0" * 16
        reseal(receipt)
        wrong = verify_receipt(receipt, self.corpus, seal_key="seal-key-1")
        self.assertIn(ERR_SEAL_INVALID, codes(wrong))

    def test_repaired_entry_binds_rejected_text(self):
        items = sample_items()
        items[1] = dict(items[1], action="repaired", status="repaired", original_text="Wrong original.",
                        repaired_from_status="contradicted")
        receipt = build_receipt(question="When did the Orion Bridge open?", q_id="T1",
                                corpus_digest=self.corpus.digest(), mode="offline",
                                generated_at="2026-12-27T00:00:00Z", items=items)
        led = [l for l in receipt["ledger"] if l["claim_id"] == "c2"][0]
        self.assertEqual(led["rejected_text_sha256"], sha256_hex("Wrong original."))
        self.assertTrue(verify_receipt(receipt, self.corpus)["valid"])
        receipt["answer"][1]["original_text"] = "Changed."
        reseal(receipt)
        self.assertIn(ERR_TEXT_TAMPERED, codes(verify_receipt(receipt, self.corpus)))

    def test_reseal_after_tamper_breaks_seal(self):
        receipt = make_receipt(seal_key="seal-key-1")
        receipt["answer"][0]["text"] = "Tampered text."
        receipt["provenance"]["output_sha256"] = sha256_hex("Tampered text.")
        prev = "0" * 64
        for led in receipt["ledger"]:
            if led["claim_id"] == "c1":
                led["text_sha256"] = sha256_hex("Tampered text.")
            led["prev_hash"] = prev
            led["entry_hash"] = entry_hash(led)
            prev = led["entry_hash"]
        receipt["head_hash"] = prev
        reseal(receipt)
        result = verify_receipt(receipt, self.corpus, seal_key="seal-key-1")
        self.assertEqual(codes(result), {ERR_SEAL_INVALID})

    def test_provenance_mismatch_detected(self):
        receipt = make_receipt()
        receipt["provenance"]["output_sha256"] = "0" * 64
        reseal(receipt)
        result = verify_receipt(receipt, self.corpus)
        self.assertIn(ERR_PROVENANCE, codes(result))

    def test_schema_constant(self):
        self.assertEqual(make_receipt()["schema"], SCHEMA)

    def test_summary_mismatch_detected(self):
        receipt = make_receipt()
        receipt["summary"]["published"] = 2
        reseal(receipt)
        result = verify_receipt(receipt, self.corpus)
        self.assertIn(ERR_SUMMARY, codes(result))

    def test_misplaced_blocked_record_detected(self):
        receipt = make_receipt()
        moved = receipt["blocked"].pop(0)
        receipt["answer"].append(moved)
        receipt["summary"] = {"claims_total": 2, "published": 1, "repaired": 0, "blocked": 0}
        reseal(receipt)
        result = verify_receipt(receipt, self.corpus)
        self.assertIn(ERR_PLACEMENT, codes(result))
        self.assertFalse(result["valid"])


if __name__ == "__main__":
    unittest.main()
