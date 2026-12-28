# Architecture

## Modules

| Module | Responsibility |
|---|---|
| `citeseal/corpus.py` | Parse Markdown documents with front matter and `<!-- page: N -->` markers into `Passage` objects; stable ids `<doc_id>#p<page>#c<paragraph>`; `Corpus.digest()` = sha256 over every passage id + text; `Corpus.document_digests()` = per-document fingerprint (title, pages, passages, sha256). |
| `citeseal/retriever.py` | Pure-Python BM25 (`k1=1.5`, `b=0.75`) over passage content tokens; deterministic tie-break on passage id. |
| `citeseal/generator.py` | `ReplayGenerator` (candidate answers from `data/demo_questions.json`, labelled `source: replay`) and `OpenAIGenerator` (live chat completion over the retrieved passages, asked to end every sentence with a `[passage_id]` marker). |
| `citeseal/claims.py` | Sentence splitting and citation marker parsing → `Claim` (text without markers, cited ids, quoted spans). A marker right after a full stop attaches back to the sentence it follows. |
| `citeseal/textutil.py` | Normalisation, sentence splitting, content tokens, light stemming, number extraction with units (`W`, `Wh`, `minutes`, `%`, `$`, thousand/million/billion), rounding/unit-aware comparison, negation counting, proper-noun extraction, polarity helpers. |
| `citeseal/verifier.py` | The deterministic fact-checker (`VERIFIER_RULESET = citeseal.verifier/2`): `verify_claim` returns a `Verdict` (`supported` / `contradicted` / `unsupported`), 16 rule codes, findings, a graded score, coverage and one `CitationRecord` per cited passage. `grounding_score` is the evidence-only scorer used by the offline guard. |
| `citeseal/guard.py` | Offline faithfulness guard: same contract as the Future AGI eval (`score`, `passed`, `reason`, `threshold`). |
| `citeseal/futureagi.py` | `FutureAGIConfig` (env-driven) and `FutureAGIBridge`: picks `futureagi` or `offline` mode, calls `fi.evals.evaluate(CITESEAL_FA_EVAL, output=..., context=...)` (eval name `faithfulness` on the local engine by default; hosted Turing when `CITESEAL_FA_MODEL=turing_flash` and keys are set, with `CITESEAL_FA_EVAL=groundedness` on Future AGI Cloud), falls back transparently and records `fallback_from`; `engine_name` is the guard label written into receipts. |
| `citeseal/tracing.py` | `TraceSession` / `SpanHandle`: nested spans, OTel attributes; traceAI mode registers with `fi_instrumentation.register(project_name=..., project_type=ProjectType.OBSERVE, verbose=False)` and emits through its OTLP/HTTP exporter; otherwise OTel-shaped JSON Lines. `traceai_mode()` turns export on only when a collector URL is configured. |
| `citeseal/ledger.py` | `build_receipt` (hash-chained ledger + provenance + receipt digest + optional HMAC-SHA256 authentication seal with a key identifier `key_id`; verification requires the shared secret) and `verify_receipt` (chain, digest, text/verdict/original-text binding, summary, placement, provenance digests, corpus digest, quote substring + quote hash, seal). |
| `citeseal/pipeline.py` | `CiteSealPipeline.ask`: retrieve → generate → decompose → verify → guard → repair/block → seal, wrapped in one root trace span. Repair requires claim coverage ≥ 0.60, question coverage ≥ 0.20, re-verify `supported` and guard pass; otherwise a contradicted claim is blocked (with `REPAIR_HELD_OFF_TOPIC` when the source sentence was off-topic). |
| `citeseal/bench.py` | Labelled claim benchmark runner: confusion matrix, per-class precision/recall/F1, false-block rate, leak rate, repair metrics, definitions, per-type and per-category breakdown, and `run_ablation` (rule-family before/after ladder with `disabled_rules` passed to `verify_claim`). Uses the offline guard by default; a `bridge` argument (passed by the CLI) sends each claim to the Future AGI guard when `mode: futureagi` and records `config.guard_backend`, `config.guard_engine` plus per-claim `guard_engine`, `guard_score`, `guard_passed`, `guard_fallback_from`. |
| `citeseal/report.py` | Self-contained HTML report of one receipt (verified / repaired / blocked cards, citation anchors, provenance, anchor line). |
| `citeseal/cli.py` | `ask`, `verify`, `bench` (with `--hard`, `--external`, `--no-guard`, `--ablation`), `demo`, `doctor`, `list`, `review` (human review queue), `report` (HTML view), `anchor` (anchor string). |

## Decision rule

A claim is **published** iff:

```
verdict.status == "supported"  AND  guard.passed  (guard.score >= threshold, default 0.60)
```

- Verdict `supported` means no rule code fired: citation resolved, quoted spans verbatim, numbers
  present (unit/rounding-aware), direction and attribution consistent, polarity consistent, change
  words consistent, proper nouns grounded, causal arguments / superlatives / scope / comparisons
  backed, coverage ≥ `min_support` (default 0.50).
- A blocked claim becomes **repaired** when `--on-fail quote` (default), the verdict is
  `contradicted`, the cited passage exists, the best quote covers ≥ 0.60 of the claim's content
  terms, the quote is relevant to the question (question coverage ≥ 0.20), the quote re-verifies
  as `supported`, and the guard passes. The published sentence is then the source's own sentence,
  quoted verbatim. The receipt keeps the rejected model sentence in `original_text`, its reason
  codes and a `repair{}` block with source locator, re-verification and question relevance.
- A contradicted claim whose only source sentence is off-topic is **held** as blocked with
  `REPAIR_HELD_OFF_TOPIC`.
- Otherwise the claim is **blocked**: removed from the answer and listed in `receipt.blocked[]`
  with codes, findings, coverage, score and the guard result.

A claim with no citation marker goes through **citation recovery**: each retrieved passage is tried
as the citation; the best one wins if the claim becomes `supported` at coverage ≥ 0.65 and passes
the guard. The receipt sets `recovered: true`.

## Receipt structure

```json
{
  "schema": "citeseal.receipt/1",
  "question": "...",
  "q_id": "Q1",
  "generated_at": "2026-12-27T00:00:00Z",
  "mode": "offline",
  "corpus_digest": "sha256:...",
  "provenance": {
    "verifier_ruleset": "citeseal.verifier/2",
    "rule_codes": ["QUOTE_NOT_IN_SOURCE", "... 16 codes ..."],
    "min_support": 0.5, "guard_threshold": 0.6,
    "guard_eval": "faithfulness", "guard_engine": "offline.deterministic",
    "generator": {"source": "replay", "model": null},
    "candidate_sha256": "...", "input_sha256": "...", "output_sha256": "...",
    "top_k": 4, "on_fail": "quote",
    "recovery_min_coverage": 0.65, "repair_min_coverage": 0.6,
    "repair_min_question_coverage": 0.2,
    "corpus_digest": "sha256:...",
    "documents": {"helios-reliability-review-2026": {"title": "...", "passages": 12,
                   "pages": [1, 2, 3, 4], "sha256": "sha256:..."}}
  },
  "summary": {"claims_total": 6, "published": 4, "repaired": 1, "blocked": 1},
  "answer": [
    {
      "claim_id": "c3", "index": 3, "action": "repaired",
      "text": "System average interruption duration index (SAIDI) fell to 41.3 minutes ...",
      "original_text": "System average interruption duration index (SAIDI) fell to 37.1 minutes ...",
      "status": "repaired", "repaired_from_status": "contradicted",
      "codes": ["NUMERIC_MISMATCH", "NUMBER_ATTRIBUTION_MISMATCH"],
      "findings": [], "score": 1.0, "coverage": 1.0, "recovered": false,
      "guard": {"engine": "offline.deterministic", "eval_name": "faithfulness",
                "score": 1.0, "passed": true, "threshold": 0.6, "fallback_from": null, "...": "..."},
      "citations": [{"passage_id": "doc#p2#c1", "doc_id": "doc", "title": "...", "page": 2,
                     "paragraph": 1, "quote": "...", "quote_sha256": "..."}],
      "repair": {"policy": "source_sentence", "source_passage_id": "doc#p2#c1",
                 "source_title": "...", "source_page": 2, "source_paragraph": 1,
                 "source_quote": "...", "rejected_text_sha256": "...",
                 "rejected_codes": ["NUMERIC_MISMATCH"],
                 "reverified_status": "supported", "reverified_codes": [],
                 "reverified_score": 1.0, "guard_passed": true,
                 "question_relevance": 0.25, "question_relevance_threshold": 0.2,
                 "claim_coverage": 1.0, "claim_coverage_threshold": 0.6}
    }
  ],
  "blocked": [{"claim_id": "c5", "action": "blocked", "text": "...", "codes": ["NO_CITATION"], "findings": [], "citations": []}],
  "ledger": [
    {"seq": 1, "claim_id": "c1", "action": "published", "verdict": "supported",
     "text_sha256": "...", "quote_sha256": "...", "prev_hash": "000...0", "entry_hash": "..."},
    {"seq": 3, "claim_id": "c3", "action": "repaired", "verdict": "repaired",
     "text_sha256": "...", "quote_sha256": "...", "rejected_text_sha256": "...",
     "prev_hash": "...", "entry_hash": "..."}
  ],
  "head_hash": "...",
  "seal": {"alg": "hmac-sha256", "key_id": "16 hex chars", "value": "..."},
  "receipt_digest": "sha256:..."
}
```

- `entry_hash = sha256(canonical_json(entry without entry_hash))`, `prev_hash` links to the previous
  entry (`GENESIS = "0" * 64` for the first).
- `receipt_digest = "sha256:" + sha256(canonical_json(receipt without receipt_digest))`.
- `seal` is present only when `CITESEAL_SEAL_KEY` is set: `hmac-sha256(key, head_hash)` plus
  `key_id = sha256("citeseal-seal-key:" + key)[:16]`. HMAC is symmetric authentication: the seal
  needs the shared secret to verify, `key_id` is a public identifier (not a public key), and there
  is no asymmetric signature.
- Canonical JSON = `sort_keys=True, separators=(",", ":"), ensure_ascii=False`.
- `output_sha256` = sha256 of the ordered published answer text (`"\n".join(entry.text)`).

## What `verify_receipt` checks

| Code | Meaning |
|---|---|
| `SCHEMA_UNSUPPORTED` | `schema` is not `citeseal.receipt/1` |
| `RECEIPT_DIGEST_MISMATCH` | receipt body changed after sealing |
| `LEDGER_SEQ_INVALID` / `LEDGER_LINK_BROKEN` / `LEDGER_ENTRY_HASH_MISMATCH` | ledger order, chain link or entry hash tampered |
| `LEDGER_ENTRY_ORPHAN` / `LEDGER_COVERAGE_MISMATCH` | ledger does not match the answer/blocked records one-to-one |
| `CLAIM_TEXT_TAMPERED` / `CLAIM_VERDICT_TAMPERED` | a record's text, rejected `original_text`, or action/status disagrees with its ledger entry |
| `HEAD_HASH_MISMATCH` | `head_hash` is not the last `entry_hash` |
| `SUMMARY_MISMATCH` | `summary` counts disagree with the answer/blocked records |
| `ANSWER_PLACEMENT_INVALID` | a record in `answer` is not published/repaired, or a record in `blocked` is not blocked |
| `PROVENANCE_MISMATCH` | `provenance.input_sha256`, `output_sha256` or `corpus_digest` does not match the question / published answer / corpus digest |
| `CORPUS_DIGEST_MISMATCH` | receipt was built over a different corpus |
| `CITATION_PASSAGE_MISSING` / `QUOTE_NOT_IN_SOURCE` / `QUOTE_HASH_MISMATCH` | cited passage missing, quote no longer verbatim, or quote hash mismatched |
| `SEAL_KEY_REQUIRED` / `SEAL_INVALID` | receipt seal checked without the key, with the wrong key, or with a key whose `key_id` differs |

## Trace spans

Root `citeseal.ask` (question, mode) → children:
`citeseal.retrieve` (top_k, retrieved ids, top score) → `citeseal.generate` (source, model, chars)
→ `citeseal.decompose` (claims_total) → per claim: `citeseal.verify_claim` (verdict, codes, score,
coverage, recovered) → `citeseal.guard_eval` (engine, eval_name, guard score, passed) → for
non-allowed claims `citeseal.repair` (repaired true/false, action repaired/held/blocked) → `citeseal.seal` (ledger
entries, head hash, receipt digest).

Offline span record:

```json
{"trace_id": "32-hex", "span_id": "16-hex", "parent_span_id": "16-hex or null",
 "name": "citeseal.verify_claim", "start_time_unix_nano": 0, "end_time_unix_nano": 0,
 "attributes": {"citeseal.claim_id": "c1", "citeseal.verdict": "supported", "...": "..."},
 "status": {"code": "OK", "message": ""},
 "resource": {"service.name": "citeseal", "citeseal.tracer.mode": "offline",
              "citeseal.exporter": "local.jsonl", "citeseal.project": "citeseal"}}
```

In traceAI mode the same spans go through the Future AGI tracer provider
(`citeseal.exporter: futureagi.traceai`) and are also kept locally for tests; the provider posts
OTLP/HTTP to `FI_TRACES_URL` (self-hosted Future AGI collector: `http://localhost:4318`,
`/tracer/v1/traces`). With no collector configured, traceAI is not registered and nothing leaves
the machine. When the `--live` OpenAI generator is used, `TraceSession.provider` is passed to
traceai-openai's `OpenAIInstrumentor().instrument(tracer_provider=provider)` so model calls appear
in the same trace; the root span records `citeseal.openai_instrumented` (true/false).
