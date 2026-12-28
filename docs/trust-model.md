# Receipt trust model

A CiteSeal receipt answers a narrow question: **"what did the gate decide for each sentence of this
answer against this corpus, and has the record been changed since?"** It does not attest that the
generator is honest, and it is not a signature by an identity authority.

## What a receipt binds

Every receipt (`schema: citeseal.receipt/1`) contains:

| Field | What it fixes |
|---|---|
| `question`, `q_id`, `generated_at`, `mode` | the input question, its replay id, the run time and whether the run was `offline` or `futureagi` |
| `corpus_digest` | sha256 over every passage id and text of the corpus the answer was checked against |
| `provenance.documents` | per-document fingerprint: `doc_id`, title, pages, passage count, sha256 of that document's passages |
| `provenance.verifier_ruleset`, `rule_codes` | `citeseal.verifier/2` and the 16 rule codes that were active |
| `provenance.min_support`, `guard_threshold`, `guard_eval`, `guard_engine` | thresholds and the evaluation engine (`offline.deterministic`, `futureagi.local.<eval>` for the `ai-evaluation` local engine, or `futureagi.<model>.<eval>` for hosted Turing) |
| `provenance.generator`, `candidate_sha256` | candidate source (`replay` / `openai`), model name, sha256 of the raw candidate answer |
| `provenance.input_sha256`, `output_sha256` | sha256 of the question and of the ordered published answer text |
| `provenance.top_k`, `on_fail`, coverage thresholds | retrieval and repair policy parameters |
| `answer[]` / `blocked[]` records | each claim's text, action, verdict status, codes, findings, score, coverage, guard result and citations |
| `citations[]` | passage id, doc id, title, page, paragraph, verbatim quote, `quote_sha256`: the source locator travels with every quote |
| `ledger[]` | one entry per claim: `seq`, `claim_id`, `action`, `verdict`, `text_sha256`, lead `quote_sha256`, `prev_hash`, `entry_hash`; repaired claims also carry `rejected_text_sha256` for the rejected model sentence |
| `head_hash` | the last ledger entry hash |
| `seal` (optional) | `{alg: hmac-sha256, key_id, value}` when `CITESEAL_SEAL_KEY` was set |
| `receipt_digest` | sha256 over the canonical JSON of the whole receipt except this field |

**Not stored in the receipt (stated plainly):** the raw LLM prompt is not kept in the receipt. In
live mode the generator prompt is built inside `citeseal/generator.py` (OpenAIGenerator); the
receipt records the candidate answer's digest (`candidate_sha256`), the generator source/model and
the retrieved passage ids in the trace. Recording the exact prompt text and its digest is a
follow-up, not a claim of this release.

`verify_receipt` re-checks: schema, receipt digest, ledger sequence and chain links, entry hashes,
ledger coverage of every claim, claim text / verdict / quote-hash / rejected-text binding, summary
counts, answer/blocked placement, provenance input/output/corpus digests, `head_hash`, and, when a
corpus is supplied, the corpus digest, passage existence, quote substring and quote hash. When a
seal is present it requires the key and checks the `key_id` and HMAC value.

## What a receipt guarantees and what it does not

| Guaranteed (tamper-evident content and provenance match) | Not guaranteed |
|---|---|
| Any edit to a claim text, action, verdict, quote, summary, provenance or ledger entry breaks `receipt_digest` and/or the entry hash and the chain link after it | **Creation time**: `generated_at` is self-reported; there is no built-in timestamp or timestamping service (an out-of-band anchor can fix a time externally, see "Trust anchors") |
| Deleting, reordering or truncating ledger entries breaks `LEDGER_COVERAGE_MISMATCH`, `LEDGER_LINK_BROKEN`, `LEDGER_SEQ_INVALID` or `HEAD_HASH_MISMATCH` | **Authorship / non-repudiation**: there is no asymmetric signature; anyone who rebuilds the whole receipt from scratch produces a valid one, and anyone holding the shared seal key can produce a seal |
| A quote that no longer appears verbatim in the corpus passage fails `QUOTE_NOT_IN_SOURCE` (when verified with the corpus), and a receipt built over a different corpus edition fails `CORPUS_DIGEST_MISMATCH` | **Truth of the source document or honesty of the generator**: the receipt binds what the gate saw and decided against the corpus fingerprints it was given, not whether the document itself is correct |
| Corpus and document fingerprints, verifier ruleset, thresholds, guard engine, generator, input/output digests and quote hashes travel with the receipt (provenance match) | **Public third-party verification without the secret**: an HMAC seal cannot be checked without the shared key, and the receipt is not a public-key signature |

## HMAC authentication seal (shared secret, not a public key)

- **What it is:** `seal.value = HMAC-SHA256(key, head_hash)` (hex), a message authentication code
  keyed by a shared secret (`CITESEAL_SEAL_KEY`). It shows that the head hash was sealed by someone
  holding the same secret.
- **`seal.key_id`** is `sha256("citeseal-seal-key:" + key)[:16]`: a public identifier that lets a
  verifier pick the right key from a key ring without storing the key itself. It is **not a public
  key** and does not enable public verification.
- **What it does not give:** HMAC is symmetric authentication. Verification requires access to the
  shared secret (without it, `verify` returns `SEAL_KEY_REQUIRED`); any holder of the secret can
  also create a seal; there is no third-party public verification. A public-key signature such as
  Ed25519 is a follow-up feature, not implemented in this release.
- **Generation:** `python3 -c "import secrets; print(secrets.token_hex(32))"` (256-bit random key).
- **Storage:** environment variable `CITESEAL_SEAL_KEY` (or your secret manager); never commit it.
  `.env` is git-ignored; `citeseal doctor` prints only whether keys are set.
- **Rotation:** issue a new key, keep the old key available for verifying receipts sealed with the
  old `key_id`, and record which key sealed which receipt. A receipt verified with the wrong key
  fails `SEAL_INVALID` (with the `key_id` named in the message). Re-sealing an old receipt changes
  its `receipt_digest`; do not re-seal, keep the original.
- **Demo only (never in production):** `examples/sealed_Q1-receipt.json` is sealed with the public
  demo key `demo-seal-key-not-secret`. It shows the path only; it is not a secret and proves
  nothing about authorship or integrity. The CLI prints a warning whenever this key is used, and
  the README repeats the warning. Verify with:
  `CITESEAL_SEAL_KEY=demo-seal-key-not-secret python3 -m citeseal verify examples/sealed_Q1-receipt.json`
  → VALID; without the variable → `SEAL_KEY_REQUIRED`. Never use `demo-seal-key-not-secret` to
  seal a real receipt.

## Trust anchors

A hash chain only helps if the verifier has something to compare it to. CiteSeal offers three
practical anchors. There is **no built-in public-key infrastructure, transparency log or external
timestamp**: asymmetric signing (Ed25519), a timestamping service and transparency-log anchoring
are follow-up features, not claims of this release.

1. **Out-of-band anchor string**: `python3 -m citeseal anchor receipt.json` prints
   `citeseal-anchor/1 | q_id=… | head_hash=… | receipt_digest=… | generated_at=…`. Publish that
   line (ticket, email, git commit message, lab notebook) when the receipt is issued; a verifier
   compares it with the receipt later. Any rebuild of the receipt changes the anchor. Committing
   the anchor line to a public repository or sending it to an independent timestamping service you
   trust is the operational procedure for fixing the submission time; CiteSeal does not call such
   a service itself.
2. **Shared HMAC key**: the verifier holds `CITESEAL_SEAL_KEY`; only someone with the key can
   produce a matching `seal.value` (and a key holder could also produce one).
3. **External system**: commit the receipt or its anchor into an append-only store, or send the
   anchor to a timestamping service you already trust.

## When the source document changes later

The receipt pins the corpus by `corpus_digest` and each document by
`provenance.documents[doc_id].sha256`, and every citation pins a passage id, page, paragraph,
verbatim quote and quote hash. If a document is edited, `citeseal verify receipt.json --corpus
<dir>` reports `CORPUS_DIGEST_MISMATCH` (and possibly `QUOTE_NOT_IN_SOURCE`); the old receipt stays
valid as a record of what the gate saw at the time it was issued, but it no longer matches the new
source. Issue a new receipt for the new edition; keep the old one and its anchor. Multiple editions
of a document are distinguishable by their document fingerprints even though the schema has one
receipt per question and corpus state.

## Verifier checklist for a third party

1. `python3 -m citeseal verify receipt.json --corpus <dir>` → expect `VALID`.
2. Compare `citeseal anchor receipt.json` with the anchor published when the receipt was issued.
3. Confirm `provenance.verifier_ruleset`, `guard_engine` and `mode` match what you expect
   (`offline.deterministic` and `local.jsonl` mean the built-in scorer was used; `futureagi.local.<eval>`,
   `futureagi.<model>.<eval>` and `futureagi.traceai` mean Future AGI packages scored the claim or
   carried the trace).
4. If a seal is present, verify with the shared key (obtained from the issuer out of band) and
   check `seal.key_id`; without the key the seal cannot be verified (`SEAL_KEY_REQUIRED`). The
   seal is an HMAC authentication code, not a public-key signature.
5. Read `receipt.answer[]` / `receipt.blocked[]` (or `citeseal report`) and check the quoted
   passages against your own copy of the corpus.
