# Limits, threat model, and what CiteSeal does not do

CiteSeal does not "verify and remove hallucination". Its claim is narrower and testable: it filters
explicit evidence errors deterministically, adds a faithfulness/grounding guard for semantic support, replaces
a contradicted sentence with the source's own sentence only when that is safe, and holds (blocks,
for human review) whatever it cannot confirm. The limits below are part of that claim.

## What the deterministic verifier does not catch

Measured on the hard slice (`data/bench/claim_bench_hard.jsonl`, 32 blocked + 5 supported) and the
external slice (`data/external/claims.jsonl`, 14 blocked + 8 supported). All residuals are listed
by ID in `docs/eval-report.md` §5-§6.

1. **Semantic rewrites that keep the source's vocabulary**: 8 of 32 hard blocked claims leak:
   - superlative scope (H09: "largest battery site in the country") and synthesised superlative
     morphology (H31: "costliest" is outside the superlative word list);
   - temporal shift inside the same passage where the number and both years co-occur (H16:
     "87.4% in 2025");
   - actor swap with a common noun (H17: "the board raised $500 million");
   - relation swap with all content words present (H18: subject and object reversed);
   - hedge removal (H19: "battery capacity will reach 2,000 MWh" drops "modelling assumes");
   - causal strengthening (H20: "caused" where the source says "attributed");
   - comparative direction (H27: "18% more than" where the source states "a decrease of 18%").
2. **Single-word semantic antonyms** on a real document: 2 of 14 external blocked claims leak:
   ED05 "in times of war" (source: "in times of peace") and ED11 "for supporting" (source: "for
   opposing").
3. **Wrong relations between correct numbers** that are not adjacent in the claim, and numbers in
   tables or charts that were not turned into passages.
4. **Synonym-level wording errors** that do not touch numbers, polarity, change words, proper
   nouns, quotes, scope, comparison, causal phrases or content-token overlap (e.g. "may" vs
   "must").
5. **Multi-hop claims** whose support is spread over two passages but where no single passage
   contains the number-year pair the attribution check asks for.

A semantic faithfulness judge and the human review queue are the layers aimed at (1)-(4). The
Future AGI `ai-evaluation` 1.1.0 local engine was measured (`docs/eval-report.md` §7.4): the run
used its word-overlap fallback (a lexical heuristic, not a semantic judge; its optional
transformer model was not installed), it catches 0 of the 8 hard and 0 of the 2 external leaks
(0/10), and it holds 4 of the 21 supported core claims (false-block 4/21 = 0.190; numeric
rounding and unit conversions). The Future AGI Cloud hosted Turing guard was measured too
(`docs/eval-report.md` §7.5): it catches 6 of the 8 hard leaks (H09, H16, H17, H18, H27, H31) and
both external leaks (ED05, ED11), with 0 false blocks; **H19** (hedge removal) and **H20** (causal
strengthening) still pass it, and its scores are binary (0.0 / 1.0). A stricter template or an
LLM-as-judge with another provider key was not measured.

## Retrieval and source-coverage failure paths (not yet evaluated)

The reported benchmarks score a claim against the passage it cites; they do not test retrieval or
source coverage. These paths are named but not measured in this release:

1. the correct passage is not in the top-k retrieval results;
2. a relevant passage is retrieved but the generator cites the wrong passage;
3. a claim is supported only by combining two passages;
4. the corpus contains conflicting passages or facts from different dates;
5. a table, footnote, page-break span or scanned document does not resolve to a paragraph anchor.

Document scope is page-anchored Markdown paragraphs (`<!-- page: N -->` markers, one passage per
paragraph); tables, footnotes, page-spanning passages and scanned/OCR documents are out of scope.
A follow-up evaluation would freeze a retrieval-failure set per path and report how many failures
the gate can still detect from the cited passage alone.

## Evaluation independence follow-up

All labels in the three sets were written by one author with no blinding. The follow-up plan is
two independent blind labellers per claim with published disagreements, a holdout set frozen
before rule changes, an independent re-check of the external labels (a public-domain text does not
make its labels independent), and per-type reporting of the residual leaks listed above.

## False-block sources (precision side)

No false block was observed on 21 core + 5 hard + 8 external supported claims, which bounds the
rate only weakly (n = 34; rule of three ≈ 9% upper 95% bound). Known risks:

- a legitimate paraphrase that introduces a new content word can drop coverage below 0.50 (the
  lowest supported case in the core set is 0.60);
- a claim that mentions a rise or fall the source expresses without a change word can trigger
  `DIRECTION_WORD_NOT_IN_SOURCE`;
- the new wording rules are lexical too: a legitimate causal phrase ("because of") whose argument
  is paraphrased, a superlative expressed differently, a scope word paraphrased ("all" vs "every"),
  or a comparative whose evidence uses a synonym can be flagged; the hard-slice supported
  paraphrases (HS01-HS05) were written to probe this and all pass, but that is a 5-case check;
- sentence-initial capitalised words outside `COMMON_STARTERS` are treated as named entities; a
  sentence-initial ordinary word unknown to that list would be flagged.

## Receipt trust model (summary; full text in `docs/trust-model.md`)

- The receipt is **tamper-evident**, not tamper-proof. The hash chain, `receipt_digest` and
  provenance digests detect edits, reordering, deletions and truncations of the ledger. **Without a
  seal**, an attacker who rebuilds the whole receipt (ledger, head, digests, provenance) produces
  a valid receipt; there is no authorship signature and `generated_at` is self-reported.
- With `CITESEAL_SEAL_KEY` set, `seal = HMAC-SHA256(key, head_hash)` and `seal.key_id =
  sha256("citeseal-seal-key:" + key)[:16]`. The seal is **symmetric HMAC authentication** keyed by a
  shared secret: verification requires the same secret, `key_id` is a public identifier for key
  selection (not a public key), and any key holder can also produce a seal. Recomputing without
  the key fails `SEAL_INVALID`; verifying without the key fails `SEAL_KEY_REQUIRED`. Generate the
  key with `python3 -c "import secrets; print(secrets.token_hex(32))"`, store it in an environment
  variable or secret manager (never in the repo), and rotate by keeping old keys for old
  `key_id`s. The committed `examples/sealed_Q1-receipt.json` uses the public demo key
  `demo-seal-key-not-secret`: it is an example only, proves nothing about authorship, and must
  never be used to seal a real receipt. There is no public-key signature; asymmetric signing
  (Ed25519) is a follow-up.
- **Trust anchors**: there is no built-in asymmetric signature, transparency log or timestamp
  service. A verifier needs (a) the anchor string published out of band
  (`python3 -m citeseal anchor receipt.json`: `head_hash` + `receipt_digest` + `generated_at`),
  (b) the shared HMAC key, or (c) an external append-only store / timestamping service you trust.
  Publishing the anchor line (for example in a public repository commit) is the operational way to
  fix time; creation time is not guaranteed by the receipt itself (see the guarantee table in
  `docs/trust-model.md`).
- **What the receipt binds**: corpus digest, per-document fingerprints (title, pages, passages,
  sha256), passage ids with page/paragraph, verbatim quotes and quote hashes, verifier ruleset and
  rule codes, thresholds, evaluation engine, generator source/model and candidate digest, input
  and output digests, run time, mode. If the source document changes later, `verify --corpus`
  reports `CORPUS_DIGEST_MISMATCH` (and possibly `QUOTE_NOT_IN_SOURCE`); the old receipt remains a
  record of what the gate saw, and a new receipt is needed for the new edition.
- The receipt records what the gate decided; it does not attest that the generator is honest.

## Repair policy limits

- Repair substitutes a source sentence; it is accepted only if the sentence covers the claim
  (≥ 0.60), is relevant to the question (≥ 0.20), re-verifies as `supported` and passes the guard.
  A contradicted claim whose source sentence is off-topic is held (`REPAIR_HELD_OFF_TOPIC`), not
  forced (e.g. Q4's borrowing-plan sentence).
- Question relevance is a content-term overlap, not semantic relevance: a source sentence that
  answers the question with synonyms only could still be held. That failure is conservative
  (blocked, visible in the review queue) rather than a silent substitution.
- The repaired sentence is the source's sentence, so a reader sees the source's wording, with the
  source locator attached; the rejected model sentence and codes stay in the receipt.

## Operational scope

- One question, one answer, one receipt per `ask`. No queueing, no multi-tenant accounts.
- BM25 retrieval only; no embeddings, no web search. Documents must be Markdown with explicit
  `<!-- page: N -->` markers; tables, footnotes, page-spanning passages and scanned/OCR documents
  are out of scope.
- English corpus and English rule vocabulary (negation, change-word, superlative, scope and
  comparative lists are English).
- Live mode (OpenAI generation, Future AGI hosted Turing eval, traceAI export to a remote
  collector) requires credentials and network; failure falls back and is recorded explicitly in
  the receipt (`fallback_from`). Executed live on Future AGI Cloud (2026-12-28): the hosted Turing
  guard `futureagi.turing_flash.groundedness` and the `traceAI` OTLP/HTTP export to Cloud Observe
  project `citeseal` (`examples/futureagi_cloud/`, `examples/eval_report_futureagi_cloud.json`).
  Also executed: the Future AGI `ai-evaluation` 1.1.0 local-engine guard (no key, no network) and
  the `traceAI` OTLP/HTTP export to a local collector (`examples/futureagi_local/`). Not executed:
  `citeseal ask --live` (OpenAI generator, no OpenAI key).
- The default corpus and labelled benchmarks are fictional and in-repo; they are a regression seed.
  The external slice is a real public-domain document but its labels were written by the same
  author.

## Privacy

- The corpus, questions and receipts stay local. Offline mode makes no network calls.
- In live mode the claim text and its cited passage are sent to Future AGI for evaluation and the
  traces to the configured project; the OpenAI generator also receives the retrieved passages.
  Do not run live mode on documents you cannot share with those providers.
- `.env` is ignored by git; `doctor` prints only whether keys are set, never their values.
