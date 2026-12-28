# User guide: reading a CiteSeal answer and working the review queue

CiteSeal is a **research-facing trust layer with a command-line interface**. Two people use it:

- a **researcher** who asks a question over a document collection and needs to see what each
  sentence rests on, what was repaired, and what was held back;
- a **developer** who runs the pipeline, checks a receipt, or wires the Future AGI adapters.

## 1. Input: question + page-anchored documents

Documents are Markdown files with a small front matter and `<!-- page: N -->` markers; each
paragraph becomes one addressable passage (`<doc_id>#p<page>#c<paragraph>`). Put them in a folder and
pass `--corpus <dir>`. The bundled demo corpus is `data/corpus/` (5 fictional Helios Grid Authority
documents, 36 passages); a real public-domain document lives in `data/external/corpus/`.

Ask one question:

```bash
python3 -m citeseal ask --qid Q1 --out receipts/Q1.json --trace-dir traces
```

## 2. Output: sentence by sentence

The terminal prints the answer split into three kinds of line, and the receipt stores the same
split (`receipt.answer[]` for published/repaired, `receipt.blocked[]` for blocked):

| Label in the report | Meaning | Where it lives |
|---|---|---|
| **verified** | the verifier found no violation and the guard passed; the claim carries the cited passage, page and verbatim quote | `answer[]`, `action: published` |
| **verified · citation recovered** | the sentence had no citation marker but one retrieved passage clearly grounded it (coverage ≥ 0.65) and every check passed | `answer[]`, `recovered: true` |
| **repaired from source** | the sentence was contradicted; the source's own sentence replaced it (same proposition, relevant to the question, re-verified, guard passed). The rejected model sentence and its reason codes are kept | `answer[]`, `action: repaired`, `repair{}` |
| **blocked** | the evidence does not support the sentence (or the contradiction could not be repaired). Shown with reason codes and findings; held for human review | `blocked[]` |

### The HTML report (citation navigation)

```bash
python3 -m citeseal report receipts/Q1.json --out report.html
```

Open `report.html` (self-contained, no network). For every published or repaired sentence:

- a badge shows **verified / repaired from source / verified · citation recovered**;
- the `source:` line links to the citation card for that claim, which shows the document title,
  page, paragraph, passage id (`helios-reliability-review-2026#p2#c1`), the verbatim quote and the
  first 16 hex characters of the quote's sha256;
- for a repaired sentence, the rejected model sentence is struck through, with its reason codes,
  the re-verification status, the guard result and the question-relevance score;
- blocked sentences list their codes, findings and any cited quote;
- the top of the page shows the offline verification status (`VALID` / `INVALID`), the anchor line,
  the verifier ruleset, thresholds, evaluation engine and source-document fingerprints.

`examples/Q1-report.html` is a rendered example.

### Reading a repair entry

```json
"repair": {
  "policy": "source_sentence",
  "source_passage_id": "helios-reliability-review-2026#p2#c1",
  "source_title": "Helios Grid Authority: 2026 Transmission Reliability Review",
  "source_page": 2, "source_paragraph": 1,
  "source_quote": "System average interruption duration index (SAIDI) fell to 41.3 minutes ...",
  "rejected_text_sha256": "…", "rejected_codes": ["NUMERIC_MISMATCH", "NUMBER_ATTRIBUTION_MISMATCH"],
  "reverified_status": "supported", "reverified_codes": [],
  "guard_passed": true,
  "question_relevance": 0.25, "question_relevance_threshold": 0.2,
  "claim_coverage": 1.0, "claim_coverage_threshold": 0.6
}
```

A contradicted sentence whose source sentence is off-topic is **not** substituted; it is blocked
with `REPAIR_HELD_OFF_TOPIC` (Q4: "The board has approved the borrowing plan for 2027" references a
passage that says "has not yet approved", but the source sentence does not answer the
household-charge question, question relevance 0.00).

## 3. Human review queue

Blocked claims are not silently discarded: they become a review queue with the closest passages:

```bash
python3 -m citeseal review receipts/Q2.json
```

Example (`examples/review_Q2.txt`):

```
Review queue for examples/demo/Q2-receipt.json: 2 blocked claim(s) awaiting a human decision

[c4] The Authority is building a 250 MWh site at Northgate that will open in 2027.
  status: contradicted · codes: NUMERIC_MISMATCH, NUMBER_ATTRIBUTION_MISMATCH, ENTITY_NOT_IN_SOURCE
  - number(s) not in the cited evidence: 250 MWh, 2027
  closest passages a human can check:
    helios-battery-program-factsheet#p2#c3 (score …) p.2: The Authority plans two further sites ...
```

How a reviewer uses it:

1. read the blocked sentence, its codes and findings;
2. open the three closest passages (passage id, page, snippet) and decide: is the sentence
   supported by another passage (re-cite), is it contradicted (reject), or is evidence missing
   (leave blocked)?
3. record the decision in your own issue tracker or review notes; the receipt is an immutable
   record of what the gate decided and must not be edited. If the corpus or generator changes,
   issue a new receipt.

The receipt's `blocked[]` entries keep `codes`, `findings`, `score`, `coverage`, `guard` and any
`citations`, so the review decision can be audited against the same record.

## 4. External verification procedure

A reader who receives `receipt.json` and (optionally) the corpus folder:

1. `python3 -m citeseal verify receipt.json --corpus <dir>` → expect `VALID`.
2. `python3 -m citeseal anchor receipt.json` → compare with the anchor published when the receipt
   was issued (out-of-band anchor; see `docs/trust-model.md`).
3. Check `mode` / `provenance.guard_engine`: `offline.deterministic` and `local.jsonl` on the trace
   mean the built-in scorer and JSONL tracer were used. `futureagi.local.faithfulness` means the
   Future AGI `ai-evaluation` local engine scored the claim; `futureagi.turing_flash.groundedness`
   means the Future AGI Cloud hosted Turing guard did (eval name `CITESEAL_FA_EVAL`);
   `futureagi.traceai` on the trace means traceAI exported it.
4. If `seal` is present, verify with the shared key (the seal is an HMAC-SHA256 authentication code;
   there is no public key and `key_id` is only an identifier for key selection); without the key
   `verify` returns `SEAL_KEY_REQUIRED`. The bundled `demo-seal-key-not-secret` is an example key
   only and must never be used for a real receipt.
5. `python3 -m citeseal report receipt.json --out report.html` to read the answer with its quotes.

Remember the boundary: a receipt is tamper-evident, not tamper-proof. A full rebuild produces a
valid receipt, so the anchor (or shared seal key) is what makes a difference detectable. A receipt
guarantees content tamper detection and provenance match; it does not guarantee creation time,
authorship/non-repudiation, or the truth of the source document (`docs/trust-model.md`).

## 5. Worked example (offline, ~30 seconds)

```bash
python3 -m citeseal ask --qid Q1 --out receipts/Q1.json --trace-dir traces
python3 -m citeseal verify receipts/Q1.json                 # VALID
python3 -m citeseal report receipts/Q1.json --out report.html
python3 -m citeseal ask --qid Q2 --out receipts/Q2.json
python3 -m citeseal review receipts/Q2.json                 # blocked claims + closest passages
python3 -m citeseal verify examples/tampered_receipt.json   # INVALID (3 error codes)
```

The tampered example changes "three regions" to "five regions" in one answer sentence. Verification
reports `CLAIM_TEXT_TAMPERED` (claim text ≠ ledger `text_sha256`), `RECEIPT_DIGEST_MISMATCH`
(receipt body changed) and `PROVENANCE_MISMATCH` (`provenance.output_sha256` ≠ published answer).
