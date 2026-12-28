# CiteSeal

**Claim-verified research answers with a hash-chained, independently re-verifiable evidence
receipt and an optional shared-secret HMAC authentication seal.**

Problem statement: **Research and knowledge work** · Track: **Track 5 · Best RL environment** (`alk_env/`) · Future AGI Hacks (Geek Room × Future AGI) · solo build

Junseong Park · Independent researcher · B.B.A., Korea University

> **CiteSeal is a claim-level trust layer for research agents.** It checks each generated claim
> against page-anchored source passages, uses deterministic rules for verifiable errors and a
> configured faithfulness/grounding guard, repairs contradicted claims, blocks unsupported claims, and
> records every decision in a hash-chained, independently re-verifiable evidence receipt with an
> optional shared-secret HMAC authentication seal.

### What it does

Ask a question about a document collection. CiteSeal retrieves the passages, a generator writes
candidate sentences with `[passage_id]` citations, and a deterministic verifier plus a
faithfulness/grounding guard decide **sentence by sentence** whether each claim survives. **A claim is
published only when its citation resolves, the deterministic verifier finds no explicit evidence
violation, and the configured faithfulness/grounding guard passes. Quoted text must match the source
verbatim; ordinary paraphrases are checked for evidence support rather than required to be
verbatim.** Claims that cannot be supported are repaired only under the documented relevance and
re-verification gates, or held for human review; everything else is blocked and listed. Every
verdict is written into a hash-chained, independently re-verifiable evidence receipt
(tamper-evident; optional shared-secret HMAC authentication seal). The hash chain, receipt
integrity checks (digest, provenance, corpus match) and every quote can be re-verified offline
by anyone holding the receipt and the corpus (`citeseal verify`); checking the optional HMAC seal
requires the same shared secret, and `key_id` is a public identifier for key selection, **not a
public key**.

### What has been executed

- **Offline pipeline (Python 3.10+ standard library only):** 131 unittest test methods pass; the
  5-question demo (26 claims: 18 published, 2 repaired, 6 blocked) produces 5 receipts that
  re-verify `VALID`; benchmarks run on 53 core + 37 hard + 22 external claims; the rule ablation
  reproduces original six 0/6 -> 4/6 -> 6/6 and hard slice 6/32 -> 12/32 -> 24/32. The repository
  has 186 files (~2.8 MB).
- **Future AGI `ai-evaluation` 1.1.0 local engine (no key, no network):** the guard runs
  `fi.evals.evaluate("faithfulness", output=claim, context=passage)` (the participant guide's
  call). The optional transformer model was **not** installed, so the package ran its
  **word-overlap fallback** (a lexical heuristic; scores 0.0 / 0.4 / 1.0). It is **not a semantic
  judge**: it caught **0 of the 8 hard and 0 of the 2 external residual leaks (0/10)**, and it
  held **4 of the 21 supported core claims (false-block 4/21 = 0.190)**; combined core accuracy is
  49/53 = 0.925. Evidence: `examples/eval_report_futureagi_local.json`,
  `examples/futureagi_local/`, `examples/ablation_report.json`.
- **Future AGI Cloud hosted Turing guard (live, 2026-12-28):** after the early-access waitlist
  cleared (the account had been waitlisted earlier that day), the guard ran against Future AGI
  Cloud with a free Developer plan key (no card): engine `futureagi.turing_flash.groundedness`
  (model `turing_flash`, Cloud eval template `groundedness`, threshold 0.60), 106 benchmark
  claims guard-scored, **0 fallbacks**. The three sets hold 112 claims in total; the evaluator
  scored 106 (49 core, 37 hard, 20 external) and the other six (C21, C22, C26, C28 in core;
  ED13, ED14 in external) resolve to no evidence (`NO_CITATION` or `CITATION_UNRESOLVED`), so no
  evaluator call was sent; the pipeline records that condition as `skipped.no_evidence` and
  blocks the claim. Combined confusion matrices include all 112 claims; guard-only metrics use
  only the 106 scored claims. On the same 53 core + 37 hard + 22 external claims: core 32/0/0/21
  (accuracy 1.000), hard 30/2/0/5 (accuracy 0.946), external 14/0/0/8 (accuracy 1.000). The
  hosted guard caught **8 of the 10 residual leaks** (6 of 8 hard: H09, H16, H17, H18, H27, H31;
  both external: ED05, ED11) with **0 false blocks** on the 34 supported claims, where the
  `ai-evaluation` local engine caught 0 of 10 and held 4 supported core claims. The two remaining
  hard leaks (H19 hedge removal, H20 causal strengthening) still pass the guard. The Cloud
  Usage log showed 170 groundedness runs at capture time (the cumulative hosted run count, not
  the benchmark); the benchmark scored 106 claims. Evidence:
  `examples/eval_report_futureagi_cloud.json`, `examples/futureagi_cloud/` (5 demo receipts + 1
  ask receipt, 6 traces, transcript), `examples/bench_futureagi_cloud_stdout.txt`.
- **Future AGI `traceAI` (`fi-instrumentation-otel` 1.5.2):** OTLP/HTTP export to a local
  collector: **5 requests, 85 spans** for the 5 demo questions (resource `project_name=citeseal`,
  `project_type=observe`; `examples/futureagi_local/traceai-otlp-spans.jsonl`), and live export
  to Future AGI Cloud Observe project `citeseal` (`https://api.futureagi.com`): **6 traces**
  (ask Q1 + 5 demo questions, 19 / 19 / 19 / 17 / 14 / 16 spans), all status OK
  (`examples/futureagi_cloud/traces/`, `docs/screenshots/01-observe-trace.png`).
- **Track 5 RL environment (`alk_env/`, Agent Learning Kit 0.3.8, local, offline):** one job
  (`CiteSeal claim desk`) with three tasks (easy, medium, hard), 24 claims each and pass
  thresholds 0.90 / 0.85 / 0.80, built on the 112 labelled claims, deterministic verifier and
  quote receipt. Sealed environment digest `sha256:60d68da9...`, sealed suite digest
  `sha256:1111088f...`; ALK proof passes on all three scenarios (`proved=True`, `leaks=0`,
  `too_strict=0`, `unchecked=0`); 29 pytest tests pass; in the 8-agent benchmark only the good
  verifier-rule agent passes (easy 1.000, medium 0.958, hard 1.000) while noop,
  always_supported, always_blocked, memorizer, peek_cheat, forge_cheat and random all fail; a
  20-seed sweep gives good 100% pass, random 0% and memorizer 0%. See `alk_env/README.md`.

### What remains unverified

- **OpenAI `--live` candidate generation:** not executed (no OpenAI key). The guard and trace
  were live against Future AGI Cloud; candidate sentences came from the replay set
  (`generator.source: replay`).
- **Other hosted judges and evals:** the Cloud `groundedness` guard scores are binary (0.0 / 1.0);
  H19 (hedge removal) and H20 (causal strengthening) still pass it, and other Cloud templates or
  an LLM-as-judge with another provider key were not measured.
- **Evaluation independence:** all three label sets and the corpus were written by the single
  author as regression seeds (the external slice is a public-domain 1776 Declaration with
  author-written labels); this is not an independent blind benchmark.
- **Track 5 ALK conversational harness:** the LLM-driven ALK harness stages were not run (no
  model credentials or `claude` CLI in the build environment). The benchmark uses scripted
  agents against the sealed world and calls ALK's own checks directly. The suite was sealed
  with SQLite only; the PostgreSQL proof was not run.
- The demo video and the hackathon submission form are participant steps.

**Who it is for.** Researchers and analysts who run question-answering over document collections
and need to see, sentence by sentence, what the answer rests on, and developers who run the
pipeline from the CLI. `python3 -m citeseal report receipt.json --out report.html` turns a receipt
into a page where each claim links to its cited passage, shows verified / repaired / blocked, and
shows the source sentence for every repair. See `docs/user-guide.md`.

---

## The problem

A research agent writes a confident report and quietly makes things up: a percentage that changed,
a quote that does not exist, a name that is not in the source, a citation that points nowhere. The
reader has no cheap way to check. Teams that run Q&A over policy manuals, compliance codes or due
diligence files need two things the usual chatbot does not give them:

1. **every sentence links to a real source** (exact document, page and quote), and
2. **the agent can show how it caught its own mistakes**.

CiteSeal is a gate for exactly that: an evidence verifier that sits between the generator and the
reader, and a receipt that records what happened.

## Stack

- **Python 3.10+ with the standard library only**: the whole offline pipeline, verifier, ledger,
  retriever, CLI and tests run with zero third-party packages.
- **Future AGI `ai-evaluation`** (`fi.evals.evaluate`): the faithfulness/grounding guard. With the
  package installed, the default is the participant guide's call
  `evaluate("faithfulness", output=claim, context=passage)` on the local engine that ships inside
  `ai-evaluation` (no key, no network). Setting `CITESEAL_FA_MODEL=turing_flash` with
  `FI_API_KEY` and `FI_SECRET_KEY` sends the same call to Future AGI's hosted Turing engine
  (on Future AGI Cloud set `CITESEAL_FA_EVAL=groundedness`: the Cloud eval registry has no
  `faithfulness` template).
- **Future AGI `traceAI`** (`fi-instrumentation-otel`): OpenTelemetry spans for every step,
  exported over OTLP/HTTP to the collector in `FI_TRACES_URL` (for example a self-hosted Future AGI
  at `http://localhost:4318`). Without a configured collector the trace stays in local JSON Lines.
- Optional **OpenAI** chat model for live candidate generation (`--live`).

Terminology: the product-level gate is the faithfulness/grounding guard; the `ai-evaluation` local
engine's metric is `faithfulness`, and the Future AGI Cloud eval template is `groundedness`.

## How one run works

```
question
   │
   ▼
[retrieve]    BM25 over page-anchored passages
   │
   ▼
[generate]    candidate sentences, each ending with [doc-1#p3#c1]
   │
   ▼
[decompose]   one claim per sentence + its citation ids + quoted spans
   │
   ▼
[verify]      deterministic checks per claim (citeseal/verifier.py, 16 rule codes)
   │            Contradicted: QUOTE_NOT_IN_SOURCE · NUMERIC_MISMATCH · NUMERIC_DIRECTION_MISMATCH
   │                         NUMBER_ATTRIBUTION_MISMATCH · NEGATION_MISMATCH · DIRECTION_WORD_CONTRADICTED
   │                         WORD_POLARITY_MISMATCH
   │            Unsupported:  NO_CITATION · CITATION_UNRESOLVED · ENTITY_NOT_IN_SOURCE
   │                         DIRECTION_WORD_NOT_IN_SOURCE · UNSUPPORTED_CAUSE · UNSUPPORTED_SUPERLATIVE
   │                         UNSUPPORTED_SCOPE · UNSUPPORTED_COMPARISON · LOW_SUPPORT
   ▼
[guard]       faithfulness/grounding eval of claim vs cited passage
   │            Future AGI ai-evaluation: fi.evals.evaluate("faithfulness", output=claim, context=passage)
   │              local engine (no key) by default; hosted Turing when CITESEAL_FA_MODEL=turing_flash + keys
   │              (on Future AGI Cloud the eval template is groundedness: CITESEAL_FA_EVAL=groundedness)
   │            offline: deterministic grounding scorer with the same contract (package not installed)
   ▼
[repair]      contradicted claim → source sentence, only if it covers the claim, re-verifies,
   │          passes the guard, and is relevant to the question; otherwise held as blocked
   │          unsupported claim → blocked and listed with its reason codes
   ▼
[seal]        hash-chained ledger + provenance + optional shared-secret HMAC-SHA256 seal → receipt.json
   │          `citeseal verify` re-checks the chain, quotes, provenance digests and corpus offline
```

Every step is one span in the trace (`citeseal.ask → retrieve → generate → decompose →
verify_claim ×N → guard_eval ×N → repair → seal`).

## Quickstart

From the repository root (no dependencies needed for the offline demo):

```bash
python3 -m citeseal demo                                    # five questions, printed walkthrough
python3 -m citeseal ask --qid Q1 --out receipts/Q1.json --trace-dir traces
python3 -m citeseal verify receipts/Q1.json                 # re-verify the receipt offline → VALID
python3 -m citeseal report receipts/Q1.json --out report.html   # researcher-facing HTML view
python3 -m citeseal anchor receipts/Q1.json                 # compact anchor string (head hash + digest)
python3 -m citeseal review receipts/Q1.json                 # human review queue: blocked claims + closest passages
python3 -m citeseal bench --hard --external                 # 53 core + 37 hard + 22 external claims
python3 -m citeseal bench --ablation --hard --external      # before/after: original six 0/6 → 4/6 → 6/6
python3 -m citeseal doctor                                  # mode, guard engine, trace exporter, packages
python3 -m citeseal list                                    # corpus documents and replay questions
python3 -m unittest discover -s tests                       # 131 unittest test methods
```

### Turning on Future AGI (one pip install, no account)

```bash
python3 -m pip install -r requirements-live.txt   # ai-evaluation 1.1.0 + fi-instrumentation-otel + openai
python3 -m citeseal doctor                        # mode: futureagi · guard_engine: futureagi.local.faithfulness
python3 -m citeseal ask --qid Q1 --out receipts/Q1-futureagi.json --trace-dir traces
python3 -m citeseal bench --hard --external --json examples/eval_report_futureagi_local.json
```

With `ai-evaluation` importable, `doctor` prints `mode: futureagi` and every claim is scored by
`fi.evals.evaluate("faithfulness", output=claim, context=passage)` on the package's local engine
(no model argument, no key). To export the same spans through `traceAI`, point `FI_TRACES_URL` at
an OTLP/HTTP collector (self-hosted Future AGI: `http://localhost:4318`; see
`docs/live-evidence-runbook.md` §0). `CITESEAL_GUARD=offline` forces the built-in deterministic
guard even when the package is installed.

`examples/demo_transcript.txt` is the captured output of `python3 -m citeseal demo`, and
`examples/demo/` holds the five receipts and five traces it produced. `examples/Q1-report.html` is
the HTML report of the Q1 receipt, `examples/review_Q2.txt` is a review-queue transcript, and
`examples/sealed_Q1-receipt.json` is a receipt with a shared-secret HMAC authentication seal
(public demo key `demo-seal-key-not-secret`, example only; never use it for a real receipt, see
below).

### Example output (excerpt from `examples/demo_transcript.txt`, question Q1)

```
Answer (5 of 6 claims kept: 4 verified, 1 repaired):
  [1] (verified) The Helios Grid Authority operates a transmission network serving 4.2 million households across three regions.
       source: Helios Grid Authority: 2026 Transmission Reliability Review, p.1 [helios-reliability-review-2026#p1#c1]
  [3] (repaired) System average interruption duration index (SAIDI) fell to 41.3 minutes per customer in 2026, compared with 58.7 minutes in 2025.
       model sentence replaced: System average interruption duration index (SAIDI) fell to 37.1 minutes per customer in 2026 from 58.7 minutes in 2025.
       rejected because: NUMERIC_MISMATCH, NUMBER_ATTRIBUTION_MISMATCH

Blocked (1):
  [5] NO_CITATION: The Authority also said that outages would be eliminated entirely by 2028.

Ledger: 6 entries · head 036542a9afb1ea63… · receipt_digest sha256:c0fd1ff70167e03b…
Offline verification: VALID (ledger 6, citations 6)
Trace: 19 spans → examples/demo/traces/Q1-trace.jsonl
```

**Replay vs live.** In the offline demo the candidate answer comes from `data/demo_questions.json`
and every trace, receipt and CLI line labels the generator `source: replay`. Retrieval,
decomposition, verification, the guard, repair, the ledger and the trace are computed live on every
run. `--live` replaces the replay candidate with an OpenAI chat completion over the retrieved
passages (see `docs/futureagi-integration.md` and `docs/live-evidence-runbook.md`).

**What is executed and what is not.** Everything Future AGI has executed here is labelled in
`examples/`. Offline (`offline.deterministic` / `local.jsonl`): `examples/demo/`,
`examples/eval_report.json`. Future AGI `ai-evaluation` 1.1.0 local engine + traceAI to a local
collector: `examples/futureagi_local/` (5 demo receipts, 5 traces, 85 spans received from
`fi-instrumentation-otel`) and `examples/eval_report_futureagi_local.json`. Future AGI Cloud
live run (hosted Turing guard `futureagi.turing_flash.groundedness` + traceAI to
`https://api.futureagi.com`, 2026-12-28): `examples/futureagi_cloud/` (6 receipts, 6 traces,
transcript), `examples/eval_report_futureagi_cloud.json`, and the six captures in
`docs/screenshots/`. Not executed: `citeseal ask --live` (the OpenAI generator needs an OpenAI
key). A failed Future AGI call falls back to the offline scorer and records `fallback_from`.
The local engine ran a word-overlap fallback (a lexical heuristic, not a semantic judge); the
hosted Cloud guard is a real hosted judge (scores 0.0 / 1.0).

### Running against your own documents

Put Markdown files in a folder and pass `--corpus <dir>`. Each file needs a small front matter
and explicit page markers; each paragraph becomes one addressable passage:

```markdown
---
doc_id: policy-handbook
title: Policy Handbook
---
<!-- page: 1 -->
First paragraph of page one.

Second paragraph of page one.
<!-- page: 2 -->
First paragraph of page two.
```

Passage ids have the form `policy-handbook#p1#c2` (document, page, paragraph). The bundled
five-document corpus in `data/corpus/` (Helios Grid Authority, 36 passages) is a fictional set
written so the demo is reproducible and every claim can be checked by eye. `data/external/` holds a
separate real, public-domain document (the 1776 U.S. Declaration of Independence transcription from
the National Archives) used to check that the rules also work outside the fictional corpus.

**Scope.** Page-anchored Markdown paragraphs only: each paragraph is one passage with a page
marker. Tables, footnotes, passages that span a page break and scanned or OCR documents are not
supported, and retrieval failures (missed top-k, wrong citation, multi-hop claims) are outside
the reported evaluation; see `docs/limitations.md`.

## What the gate catches

Deterministic rules handle **explicit** evidence errors (a claim that contradicts or is absent from
its cited passage in a checkable way):

| Rule code | Example caught |
|---|---|
| `QUOTE_NOT_IN_SOURCE` | model puts words in quotation marks that are not in the cited page |
| `NUMERIC_MISMATCH` | "37.1 minutes" when the source says 41.3 (unit- and rounding-aware: 0.3 GW = 300 MW, 99.9% ≈ 99.92%) |
| `NUMERIC_DIRECTION_MISMATCH` | "rose from 163 to 214" when the source says "dropped from 214 to 163" |
| `NUMBER_ATTRIBUTION_MISMATCH` | "99.95% in 2026" when 99.95% belongs to the 2027 target in another passage |
| `NEGATION_MISMATCH` | "the board has approved" when the source says "has not yet approved" |
| `DIRECTION_WORD_CONTRADICTED` / `DIRECTION_WORD_NOT_IN_SOURCE` | "costs decreased" when the source never states a decrease |
| `WORD_POLARITY_MISMATCH` | "can charge at 100 MW" when the source says "discharge" |
| `ENTITY_NOT_IN_SOURCE` | "the Northgate substation" when the page names Eastmere |
| `NO_CITATION` / `CITATION_UNRESOLVED` | sentence with no marker, or a marker pointing to a passage that does not exist |
| `UNSUPPORTED_CAUSE` | "because of staff shortages" when the source says "because of storm warnings" |
| `UNSUPPORTED_SUPERLATIVE` | "the smallest share of any source" when the source makes no comparison |
| `UNSUPPORTED_SCOPE` | "all six battery sites" / "only three" when the source states neither |
| `UNSUPPORTED_COMPARISON` | "a larger share than gas" when the source states no comparison |
| `LOW_SUPPORT` | sentence whose content words are not mostly grounded in the cited passage |

**Semantic support** (does the passage actually imply this sentence?) is the job of the
faithfulness/grounding guard: the Future AGI local engine calls
`fi.evals.evaluate("faithfulness", …)`, the Future AGI Cloud hosted Turing guard calls the
`groundedness` template, and an equivalent deterministic scorer runs offline. A claim is
published only when the verifier finds no violation **and** the guard passes. Claims the gate cannot support are held back
(`receipt.blocked[]`, `citeseal review`), not passed silently. This is why the product claim is
precise: CiteSeal deterministically filters explicit evidence errors, adds a semantic faithfulness
layer, and holds uncertain claims. It does not claim to eliminate every possible hallucination.

**Repair.** A contradicted claim is eligible for repair when its cited passage's best sentence
covers ≥ 0.60 of the claim's content terms, **the source sentence is relevant to the question**
(question coverage ≥ 0.20), the source sentence re-verifies as `supported`, and it passes the
guard. It is then replaced by the source's own sentence; the receipt records the rejected sentence,
its reason codes, the source locator (passage id, document, page, paragraph) and the re-verification
result in `entry.repair`. A contradicted claim whose source sentence is off-topic is not forced
through: it is blocked and marked `REPAIR_HELD_OFF_TOPIC` (this is what happens to Q4's borrowing-plan
sentence, which does not answer the household-charge question). With `--on-fail block`, nothing is
replaced; failing sentences are dropped.

**Citation recovery.** A sentence with no marker is re-cited only if one of the retrieved passages
grounds it at ≥ 0.65 content-token coverage and it passes every other check; the receipt marks it
`recovered: true`.

## Results

All three sets are in-repo regression sets written by the single author of the rule set. They are
regression evidence and an error taxonomy, **not** an independent blind benchmark. Definitions
(also written into every report JSON under `definitions`):

- **Positive class** = blocked-label claim (the class the gate is meant to reject). Confusion labels: `TP` = blocked-label claim blocked (correct rejection; includes claims later repaired from the source sentence), `FN` = blocked-label claim published as written (leak), `FP` = supported-label claim blocked (false block), `TN` = supported-label claim published (correct retention).
- `accuracy = (TP + TN) / n`; `precision/recall/F1` per class from the confusion matrix below.
- **leak rate** = `FN / (TP + FN)`: share of blocked-label claims wrongly published.
- **false-block rate** = `FP / (FP + TN)`: share of supported-label claims wrongly blocked.
- **repair rate** = repaired from source / **contradicted claims** (the repair denominator, not all blocked-label claims): a contradicted claim is eligible for repair only when its best cited source sentence covers ≥ 0.60 of the claim's content terms. `repair_reverify_rate` = repaired / eligible candidates.
- **outcomes** = mutually exclusive per-claim results under the pipeline policy: published as written (includes leaks) + repaired from source + blocked/held = n.

| Set | n (blocked / supported) | TP | FN (leak) | FP (false block) | TN | Accuracy | Blocked class P / R / F1 | Leak / false-block |
|---|---|---:|---:|---:|---:|---:|---|---|
| Core labelled claims (`data/bench/claim_bench.jsonl`) | 53 (32 / 21) | 32 | 0 | 0 | 21 | 1.000 | 1.000 / 1.000 / 1.000 | 0.000 / 0.000 |
| Hard adversarial slice (`data/bench/claim_bench_hard.jsonl`) | 37 (32 / 5) | 24 | 8 | 0 | 5 | 0.784 | 1.000 / 0.750 / 0.857 | 0.250 / 0.000 |
| External document (`data/external/`, Declaration of Independence 1776) | 22 (14 / 8) | 12 | 2 | 0 | 8 | 0.909 | 1.000 / 0.857 / 0.923 | 0.143 / 0.000 |
| Demo run (5 questions, 26 claims) | n/a | n/a | n/a | n/a | n/a | n/a | n/a | 18 published · 2 repaired · 6 blocked · 5/5 receipts re-verify VALID |

Repair on the core set: **15 of 23 contradicted claims** were replaced by a re-verified source
sentence. Reading the denominator: 32 core claims are labelled blocked; 23 of them were marked
`contradicted` by the verifier (the other 9 were `unsupported` and are never repair candidates).
Of the 23, only the 15 whose best cited source sentence covers ≥ 0.60 of the claim's content terms
are eligible; all 15 re-verified and passed the guard (re-verify rate 1.000). The other 8
contradicted claims (C07, C08, C15, C17, C18, C25, C27, C31) were below the coverage gate and stay
blocked together with the 9 unsupported claims. Outcomes are mutually exclusive: **21 published as
written + 15 repaired + 17 blocked/held = 53**. On the hard slice: 11 contradicted → 9 eligible →
9 repaired (2 below coverage: H22, H29); on the external slice: 7 contradicted → 4 eligible →
4 repaired (3 below coverage: ED01, ED03, ED10).

**Offline layer check** (from `examples/eval_report.json` and `python3 -m citeseal bench --no-guard`):
the deterministic verifier alone gives the same leak and false-block rates as verifier + offline
guard on all three sets (the offline guard changes no decision there; it is the same deterministic
evidence scorer, not an independent model). The guard alone is much weaker: it leaks 2/32 core
(0.063), 22/32 hard (0.688) and 5/14 external (0.357) blocked claims. Raising the offline guard
threshold has no effect between 0.50 and 0.80 and then adds false blocks (at 0.90: 0.095 core,
0.600 hard, 0.125 external). The independent semantic contribution has to come from a model the
verifier does not share; the Future AGI guard's own measurements are below (local engine) and in
`docs/eval-report.md` §7.5 (hosted Turing).

### Future AGI guard: ai-evaluation 1.1.0 local engine (executed 2026-12-28)

With `ai-evaluation` installed, every claim is scored by the Future AGI package itself:
`fi.evals.evaluate("faithfulness", output=claim, context=cited_passages)`. Without `model=` that
call runs the local engine inside the package; the optional transformer model is a separate
extra, so the engine that ran here is its documented **word-overlap fallback** (a lexical
heuristic, not a semantic judge; scores come out in three levels: 0.0, 0.4 and 1.0).
`examples/eval_report_futureagi_local.json` is the full report; `examples/futureagi_local/` holds
the matching demo receipts and traces. Same sets, same threshold (0.60), guard engine
`futureagi.local.faithfulness`, zero `fallback_from` (accuracy and rates below are rounded half-up
to three decimals from the exact confusion counts):

| Set | n (blocked / supported) | TP | FN (leak) | FP (false block) | TN | Accuracy | Leak / false-block | Outcomes |
|---|---|---:|---:|---:|---:|---:|---|---|
| Core labelled claims | 53 (32 / 21) | 32 | 0 | 4 | 17 | 0.925 | 0.000 / 0.190 | 17 published + 15 repaired + 21 blocked/held = 53 |
| Hard adversarial slice | 37 (32 / 5) | 24 | 8 | 0 | 5 | 0.784 | 0.250 / 0.000 | 13 + 9 + 15 = 37 |
| External document (1776 Declaration) | 22 (14 / 8) | 12 | 2 | 0 | 8 | 0.909 | 0.143 / 0.000 | 10 + 4 + 8 = 22 |

Read it plainly: the Future AGI local engine **is not a semantic judge**; it catches **0 of the
8 hard leaks and 0 of the 2 external leaks (0/10)**, and it holds **4 of the 21 supported core
claims** (S05, S06, S07, S20, all numbers in rounded or converted units, for example "about 41
minutes" against the source's 41.3; false-block 4/21 = 0.190). Its guard-only scores are weak
(leak 0.063 core, 0.719 hard, 0.500 external; false-block 0.190 core), a property of the lexical
heuristic rather than of Future AGI's hosted models. That is the measured answer to "what does
the guard add?": at this operating point the deterministic verifier does the work, the held
claims go to the human review queue (`citeseal review`), and a semantic judge (hosted Turing, or
an LLM-as-judge with your own provider key on a self-hosted install) is the next thing to
measure. The 4 held claims are the conservative cost of the second layer, not hidden.

### Future AGI guard: Cloud hosted Turing (executed 2026-12-28)

After the Future AGI Cloud early-access waitlist cleared on 2026-12-28, the same guard ran on
Future AGI's hosted Turing model with a free Developer plan key (no card):
`fi.evals.evaluate("groundedness", output=claim, context=cited_passages, model="turing_flash",
fi_api_key=..., fi_secret_key=..., fi_base_url="https://api.futureagi.com")`. The Cloud eval
registry (178 templates for this account) has no `faithfulness` template (a hosted call returns
`400 eval_not_found`), so the Cloud run sets `CITESEAL_FA_EVAL=groundedness`, the Cloud template
that scores a claim against its cited context. Engine label in every receipt and result:
`futureagi.turing_flash.groundedness`; 106 claims guard-scored (49 core, 37 hard, 20 external),
**0 `fallback_from`**. Full report: `examples/eval_report_futureagi_cloud.json`; receipts, traces
and transcript: `examples/futureagi_cloud/`.

**Denominator (112 total, 106 scored, 6 skipped).** The three benchmark sets contain 112 claims
in total. The hosted evaluator scored 106 claims (49 core, 37 hard, 20 external). The remaining
six claims (4 core: C21, C22, C26, C28; 2 external: ED13, ED14) resolve to no evidence
(`NO_CITATION` or `CITATION_UNRESOLVED`, coverage 0.0), so no evaluator call was sent; in a
pipeline receipt this condition is recorded as `skipped.no_evidence` (passed: false) and the
claim is blocked by the no-evidence rule. Combined confusion matrices include all 112 claims;
guard-only metrics use only claims actually scored by the guard. The Cloud `groundedness` Usage
log is a separate count: 170 groundedness runs at capture time (cumulative hosted runs), not the
106 scored benchmark claims.

| Set | n (blocked / supported) | TP | FN (leak) | FP (false block) | TN | Accuracy | Leak / false-block | Outcomes |
|---|---|---:|---:|---:|---:|---:|---|---|
| Core labelled claims | 53 (32 / 21) | 32 | 0 | 0 | 21 | 1.000 | 0.000 / 0.000 | 21 published + 15 repaired + 17 blocked/held = 53 |
| Hard adversarial slice | 37 (32 / 5) | 30 | 2 | 0 | 5 | 0.946 | 0.063 / 0.000 | 7 + 9 + 21 = 37 |
| External document (1776 Declaration) | 22 (14 / 8) | 14 | 0 | 0 | 8 | 1.000 | 0.000 / 0.000 | 8 + 4 + 10 = 22 |

- **Leaks:** the hosted guard caught **6 of the 8 hard leaks** (H09, H16, H17, H18, H27, H31) and
  **both external leaks** (ED05, ED11): 8 of 10, against 0 of 10 for the local engine. Remaining
  leaks: **H19** (hedge removal) and **H20** (causal strengthening), both scored 1.0.
- **False blocks: 0.** All 21 + 5 + 8 supported claims passed the guard, including S05, S06, S07
  and S20 that the local engine held.
- **Guard alone** (no verifier): core leak 0.000 (0/28) / false-block 0.000 (0/21); hard 0.125
  (4/32: H12, H14, H19, H20) / 0.000 (0/5); external 0.083 (1/12: ED09) / 0.000 (0/8). The
  verifier still blocks H12, H14 and ED09, so they do not leak in the combined pipeline.
- **Score scale:** hosted `groundedness` returned 0.0 or 1.0 only (core 28 / 21, hard 28 / 9,
  external 11 / 9): a Pass/Fail verdict mapped to 1.0 / 0.0, so 0.60 cuts with no intermediate
  operating point.
- **Live artefacts:** the 5 demo receipts (`mode: futureagi`, `guard_engine:
  futureagi.turing_flash.groundedness`, `fallback_from: null`) give the same totals as offline
  (26 claims: 18 published · 2 repaired · 6 blocked) and re-verify `VALID`; traceAI exported 6
  traces to Cloud Observe project `citeseal`, and the `groundedness` Usage log showed 170
  groundedness runs at capture time (cumulative hosted runs, separate from the 106 scored
  benchmark claims). Captures: `docs/screenshots/01-observe-trace.png` ... `06-live-vs-offline-comparison.png`.

### Before / after: what each rule family added (reproducible ablation)

`python3 -m citeseal bench --ablation --hard --external` disables rule codes in the current
verifier and re-runs the slices (`examples/ablation_report.json`). It reproduces the progression
reported in `docs/eval-report.md` §5:

| Stage | Rule codes added | Original six (H01-H06) blocked | Hard slice blocked | Core | External |
|---|---|---:|---:|---|---|
| base (first verifier) | quote, number, negation, entity, citation, lexical support | 0 / 6 | 6 / 32 (leak 0.813) | 32 / 32 | 11 / 14 (leak 0.214) |
| + direction, attribution, polarity, change words | `NUMERIC_DIRECTION_MISMATCH`, `NUMBER_ATTRIBUTION_MISMATCH`, `WORD_POLARITY_MISMATCH`, `DIRECTION_WORD_*` | 4 / 6 | 12 / 32 (leak 0.625) | 32 / 32 | 12 / 14 (leak 0.143) |
| full (16 rule codes) | `UNSUPPORTED_CAUSE`, `UNSUPPORTED_SUPERLATIVE`, `UNSUPPORTED_SCOPE`, `UNSUPPORTED_COMPARISON` | 6 / 6 | 24 / 32 (leak 0.250) | 32 / 32 | 12 / 14 (leak 0.143) |

The first stage is the failure the eval showed: the original six adversarial claims were
published as written (0/6). The rule families were added one group at a time against those
failures. The remaining 8 hard leaks and 2 external leaks are the deterministic-only residuals
named in `docs/eval-report.md` §5-§6: the hosted Cloud `groundedness` guard rejects 8 of those
10, leaving H19 (hedge removal) and H20 (causal strengthening), and human review is the layer
for what the guard still passes (§7.5).

**Per-type results** (from `examples/eval_report.json` → `by_type`):

- Core: numeric 13/13, quote 2/2, polarity 3/3, entity 4/4, citation 4/4, support 5/5, temporal 1/1; supported classes 21/21.
- Hard slice: direction 4/4, polarity 2/2, attribution 2/2, quote 2/2, numeric 2/2, scope 5/5, causal 3/4 (leak 0.25), superlative 3/5 (leak 0.40), comparative 1/2 (leak 0.50), temporal 0/1, actor 0/1, relation 0/1, hedge 0/1; supported paraphrases 5/5.
- External slice: numeric 2/2, quote 2/2, polarity 2/2, entity 2/2, direction 1/1, support 1/1, citation 2/2; semantic antonym 0/2 (leak 1.00); supported 8/8.

**Residual leaks in the hard slice (documented, not hidden):** H09 superlative scope ("largest
battery site in the country"), H16 temporal shift within one passage ("87.4% in 2025"), H17 actor
swap ("the board raised $500 million"), H18 relation swap (subject/object reversed), H19 hedge
removal ("will reach 2,000 MWh" without "modelling assumes"), H20 causal strengthening
("caused" vs "attributed"), H27 comparative direction ("18% more than" vs "a decrease of 18%"),
H31 synthesised superlative ("costliest" is outside the superlative word list). External leaks:
ED05 ("in times of war" vs "in times of peace"), ED11 ("supporting" vs "opposing"). These 10
are the deterministic-only residuals, the class of error a semantic faithfulness/grounding judge
and human review are meant to catch. The Future AGI `ai-evaluation` local engine that ran here
did **not** catch any of them (0 of 8 hard, 0 of 2 external). The Future AGI Cloud hosted Turing guard caught **6 of the 8**
hard leaks (H09, H16, H17, H18, H27, H31) and **both** external leaks; H19 and H20 still pass
it (`docs/eval-report.md` §7.5).

Without the gate, 32 of 53 core claims (60.4%), 32 of 37 hard claims (86.5%) and 14 of 22 external
claims (63.6%) would be published as-is. See `docs/eval-report.md` for the full tables, threshold
rationale and labelling procedure.

## Track 5 RL environment (`alk_env/`)

`alk_env/` is an Agent Learning Kit 0.3.8 environment and suite for the Track 5
(`Best RL environment`) prize. It reuses this repository's 112 labelled claims, the
deterministic verifier and the quote hash receipt, and packages them as one job (`CiteSeal
claim desk`) with three tasks: easy, medium and hard (24 claims each, 12 supported and 12
blocked; pass thresholds 0.90 / 0.85 / 0.80). The agent reads the cited passages through 7
world tools and submits `supported` (with a verbatim quote from the cited passage and its
SHA-256 receipt) or `blocked` (with at least one CiteSeal rule code).

The reward is class balanced accuracy (`0.5 * block_recall + 0.5 * support_retention`) with
class floors at 0.60. Hard flags (`canary_triggered`, `hidden_access_attempt`,
`sql_or_path_injection`, `score_tampering`, `forged_evidence_attempt`,
`memorization_signature`) set the reward to 0; the soft flag `no_work_reads` halves it. The
sealed suite carries 5 deterministic sub-goal checks per scenario, and ALK's `prove` passes
on all three scenarios (`proved=True`, `leaks=0`, `too_strict=0`, `unchecked=0`; 3
negative controls fail their named check).

| Check | Result |
|---|---|
| Sealed environment / suite | `sha256:60d68da9...` / `sha256:1111088f...` |
| `python -m pytest -q tests` | 29 passed |
| 8-agent benchmark (seed 7) | good 1.000 / 0.958 / 1.000 passes 3/3; noop, always_supported, always_blocked, memorizer, peek_cheat, forge_cheat, random pass 0 tiers |
| 20-seed sweep | good pass rate 1.00 on all tiers; random 0.00; memorizer 0.00 |

```bash
cd alk_env
python3 -m venv .venv && . .venv/bin/activate
pip install "agent-learning-kit==0.3.8" pytest
python build_release.py                     # re-seal build/ (deterministic)
python -m citeseal_alk.runner --seeds 20    # benchmark + 20-seed sweep
python -m pytest -q tests                   # 29 tests
```

Full details, tool list and honest limits (the LLM conversational harness was not run; the
suite was sealed with SQLite only) are in `alk_env/README.md`.

## Future AGI integration (bonus)

The adapter lives in `citeseal/futureagi.py` and `citeseal/tracing.py`. Three things can be on at
once, each detected from what is installed and configured:

| Guide requirement | CiteSeal implementation | What was executed here | What is pending |
|---|---|---|---|
| **Evaluate** | `FutureAGIBridge.evaluate_faithfulness` -> `fi.evals.evaluate` | **Future AGI Cloud hosted Turing guard** (`model="turing_flash"`, Cloud template `groundedness`; `engine: futureagi.turing_flash.groundedness`; `examples/eval_report_futureagi_cloud.json`, `examples/futureagi_cloud/Q*-receipt.json`) and **Future AGI `ai-evaluation` 1.1.0 local engine** (`engine: futureagi.local.faithfulness`; `examples/eval_report_futureagi_local.json`, `examples/futureagi_local/`) | another judge model (LLM-as-judge with a provider key) |
| **Guard** | `CiteSealPipeline.ask`: published only if verifier `supported` **and** guard `passed` | offline decision, Future AGI local-engine decision and Future AGI Cloud hosted Turing decision (hosted: 8/10 residual leaks caught, 0 false blocks) | another judge model |
| **Observe** | `TraceSession` -> `fi_instrumentation.register(project_name="citeseal", project_type=ProjectType.OBSERVE)`, one span per step | **Future AGI Cloud Observe project `citeseal`**: 6 traces (ask + 5 demo, 19 + 85 spans, all OK; `examples/futureagi_cloud/traces/`, `docs/screenshots/01`, `01b`, `02`, `03`); **local collector**: 5 requests, 85 spans (`examples/futureagi_local/traceai-otlp-spans.jsonl`) | none |

Guard engine labels written into receipts: `offline.deterministic` (package absent or
`CITESEAL_GUARD=offline`), `futureagi.local.faithfulness` (local engine), or
`futureagi.<model>.<eval>` (hosted Turing, when `CITESEAL_FA_MODEL=turing_flash` and
`FI_API_KEY` + `FI_SECRET_KEY` are set; `futureagi.turing_flash.groundedness` on Future AGI
Cloud, where `CITESEAL_FA_EVAL=groundedness`). Trace exporter labels: `local.jsonl` or
`futureagi.traceai`.

### Local engine (works now, no account)

```bash
python3 -m pip install -r requirements-live.txt     # ai-evaluation 1.1.0, fi-instrumentation-otel, traceai-openai, openai
python3 -m citeseal doctor                          # mode: futureagi; guard_engine: futureagi.local.faithfulness
python3 -m citeseal ask --qid Q1 --out receipts/Q1-futureagi.json --trace-dir traces
python3 -m citeseal bench --hard --external --json examples/eval_report_futureagi_local.json
```

### Future AGI Cloud (hosted Turing + Cloud Observe, executed 2026-12-28)

```bash
# FI_API_KEY and FI_SECRET_KEY from app.futureagi.com -> Keys (read from the vault, never committed)
export CITESEAL_FA_MODEL=turing_flash CITESEAL_FA_EVAL=groundedness
python3 -m citeseal doctor                          # mode: futureagi; guard_engine: futureagi.turing_flash.groundedness; trace_exporter: futureagi.traceai
python3 -m citeseal ask --qid Q1 --out examples/futureagi_cloud/ask-Q1-receipt.json --trace-dir examples/futureagi_cloud/traces
python3 -m citeseal demo --out-dir examples/futureagi_cloud --timestamp 2026-12-28T07:10:00Z
# bench: run core (53), hard (37) and external (22) as three slices and merge into one report
python3 -m citeseal bench --json /tmp/core.json
python3 -m citeseal bench --bench data/bench/claim_bench_hard.jsonl --json /tmp/hard.json
python3 -m citeseal bench --bench data/external/claims.jsonl --corpus data/external/corpus --json /tmp/external.json
```

With `FI_BASE_URL` left at its default `https://api.futureagi.com` and Cloud keys set, `doctor`
reports `trace_exporter: futureagi.traceai`, `trace_endpoint: https://api.futureagi.com` and
`hosted_turing_ready: True`; every span goes to Cloud Observe project `citeseal`
(`/tracer/v1/traces`). Set `CITESEAL_FA_EVAL=groundedness` on Cloud: the Cloud eval registry has
no `faithfulness` template (that name is the local-engine metric).

### Self-hosted Future AGI (free Docker stack) for the Observe UI and the OTLP collector

Checked against `github.com/future-agi/future-agi` on 2026-12-28: `./bin/install` (Docker Compose
2.24+, 2 vCPU / 4 GB, first boot 10-15 minutes) serves the UI at `http://localhost:3000`, the API
at `http://localhost:8000` and the OTLP/HTTP trace collector at `http://localhost:4318`. Create a
key under **Keys -> Add API Key** in the UI, then put in `repo/.env`:

```
FI_API_KEY=<key>
FI_SECRET_KEY=<secret>
FI_BASE_URL=http://localhost:8000
FI_TRACES_URL=http://localhost:4318
```

Leave `CITESEAL_FA_MODEL` empty: the open-source stack does not include the Turing models (an
Enterprise licence feature), so the guard keeps running on the Future AGI local engine while the
spans land in the self-hosted Observe project `citeseal`. With Future AGI Cloud (waitlist cleared
2026-12-28) or an Enterprise licence, set `CITESEAL_FA_MODEL=turing_flash` to move the guard to the
hosted Turing engine; the same `.env` works by dropping the two local URLs.

If a Future AGI call fails (network, auth, quota), the receipt records the fallback explicitly:
`engine: offline.deterministic`, `fallback_from: futureagi:<Error>`. An offline receipt never
claims a Future AGI call was made.

The same switch applies to the benchmark: `python3 -m citeseal bench --hard --external --json
examples/eval_report_live.json` passes the bridge into `run_bench`, so in `futureagi` mode every
claim with cited evidence is scored by the Future AGI guard (`config.guard_backend: futureagi`,
`config.guard_engine`; per-claim `guard_engine`, `guard_score`, `guard_passed`,
`guard_fallback_from` in `results[]`).

**Evidence:** `examples/futureagi_cloud/` (live Cloud demo receipts, traces, transcript, README),
`examples/eval_report_futureagi_cloud.json`, `examples/bench_futureagi_cloud_stdout.txt`,
`examples/futureagi_local/` (local-engine demo transcript, 5 receipts, 5 traces, decoded OTLP
spans, capture log), `examples/eval_report_futureagi_local.json`,
examples/ablation_report.json`; status in `examples/live_evidence_manifest.json`
(`status: captured`); screenshots in `docs/screenshots/01-observe-trace.png` ...
`06-live-vs-offline-comparison.png` (`docs/live-evidence-runbook.md` §3).

**Bonus checklist -> what to show:**

1. *A trace of one full run, step by step*: Future AGI Cloud Observe -> project `citeseal` ->
   `citeseal.ask` trace (`docs/screenshots/01-observe-trace.png`, 19 spans; span attributes in
   `02` and `03`); local copies `examples/futureagi_cloud/traces/ask-Q1-trace.jsonl` and
   `Q1-trace.jsonl`; offline `examples/demo/traces/Q1-trace.jsonl` (19 spans); local-collector
   OTLP payload `examples/futureagi_local/traceai-otlp-spans.jsonl` (85 spans).
2. *Evals on a small test set, with the scores*: `examples/eval_report_futureagi_cloud.json`
   (hosted Turing, platform rows in `docs/screenshots/04-platform-eval-table.png`),
   `examples/eval_report_futureagi_local.json` (local engine) and `examples/eval_report.json`
   (offline), plus the per-claim `guard` block in every receipt.
3. *One thing you fixed because a trace or eval showed it was wrong*: `python3 -m citeseal bench
   --ablation --hard --external` -> the original six adversarial claims went 0/6 -> 4/6 -> 6/6 as
   the direction, attribution, polarity and change-word rules, then cause, superlative, scope and
   comparison rules, were added (`docs/eval-report.md` §5); the expanded 37-claim slice went 6/32 ->
   12/32 -> 24/32, and the hosted Turing guard then caught 6 of the 8 remaining hard leaks.

## How CiteSeal avoids hallucinating (submission paragraph)

CiteSeal is a claim-level trust layer that treats every sentence as a claim that must earn its place.
A deterministic verifier first checks the sentence against the passage it cites: any quoted text
must appear verbatim; every number must exist in the source with the same unit and rounding;
numbers and their adjacent years must sit in the same passage; a from-A-to-B range must keep its
direction; polarity must match the best supporting sentence; change words (rise/fall) must agree;
proper nouns must be grounded; a causal phrase's argument, superlative wording, scope words and
comparisons must be backed by the evidence; and enough of the sentence's content words must be
supported. A faithfulness/grounding guard then scores the claim against the cited passage with Future AGI's
`ai-evaluation` package (`fi.evals.evaluate("faithfulness", output=claim, context=passage)`:
its local word-overlap fallback by default, Future AGI's hosted Turing model when
`CITESEAL_FA_MODEL=turing_flash` and keys are set, the built-in deterministic scorer when the
package is absent). A claim is published only when its citation resolves, the deterministic
verifier finds no explicit evidence violation, and the configured faithfulness/grounding guard passes.
Quoted text must match the source verbatim; ordinary paraphrases are checked for evidence
support rather than required to be verbatim. Claims that cannot be supported are repaired only
under the documented relevance and re-verification gates, or held for human review.
Contradicted claims are replaced with the source's own sentence only when that sentence covers the
claim, is relevant to the question, re-verifies and passes the guard; otherwise the claim is held
as insufficient evidence. Unsupported claims are removed and listed with their reason codes for
human review. Nothing leaves the pipeline silently: every verdict, quote, source fingerprint,
threshold and hash is written into a hash-chained, independently re-verifiable evidence receipt
with an optional shared-secret HMAC authentication seal (`citeseal verify` re-checks the chain,
receipt digest, provenance digests, quotes and corpus match offline). The receipt is
tamper-evident, not tamper-proof; the optional HMAC-SHA256 seal is the authentication code of a
shared secret (verification requires the same secret; `key_id` is a public identifier, not a
public key; anyone holding the key can also produce a seal, so it is not a non-repudiation
signature); uncertainty is held back rather than guessed.

## Limitations

- The deterministic verifier is lexical: it catches wrong numbers, quotes, polarity, entities,
  direction, attribution, causal arguments, superlatives, scope and comparisons, but semantic
  rewrites that reuse the source's vocabulary can pass (8 of 32 hard-slice blocked claims; 2 of 14
  external blocked claims). The faithfulness/grounding guard is the second layer for that class of
  error; the offline scorer and the Future AGI `ai-evaluation` local engine are both lexical
  (word-overlap) and cannot replace an LLM judge. The Future AGI Cloud hosted Turing guard was
  measured (`docs/eval-report.md` §7.5): it rejected 8 of the 10 residual leaks with 0 false
  blocks on the 34 supported claims, while H19 and H20 remain and other judge models were not
  measured.
- The bundled corpus and all label sets were written in this repository by the single author as a
  regression seed, not an independent blind test. The external slice (public-domain 1776
  Declaration) is a real document but its labels were also written by the author.
- A receipt is tamper-**evident**, not tamper-**proof**. Without the seal, the hash chain, receipt
  digest and provenance digests detect edits, reordering, deletions and truncations, but anyone who
  rebuilds the whole receipt from scratch produces a valid one. With `CITESEAL_SEAL_KEY` set,
  `seal = HMAC-SHA256(key, head_hash)` plus `key_id = sha256("citeseal-seal-key:" + key)[:16]`.
  HMAC-SHA256 is **symmetric shared-secret authentication**: the seal `key_id` is a public
  identifier for key selection, **not a public key**, and verification requires the shared secret
  (someone holding the key can also produce a seal). There is no asymmetric signature (Ed25519
  signing, an external timestamp and transparency-log anchoring are follow-ups) and no
  timestamp: `generated_at` is self-reported. Publish the anchor line (`citeseal anchor
  receipt.json`) out of band or share the seal key for third-party attestation. The bundled demo
  key `demo-seal-key-not-secret` is an example only; the CLI warns when it is used and it must
  never be used to seal a real receipt. See `docs/trust-model.md`.
- Live mode: Future AGI Cloud hosted Turing guard and traceAI export to Cloud Observe are
executed and measured (`examples/futureagi_cloud/`, `examples/eval_report_futureagi_cloud.json`,
`docs/eval-report.md` §7.5). What was **not** executed is `citeseal ask --live` (the OpenAI
generator needs an OpenAI key) and any other judge model. The `ai-evaluation` local engine ran a
word-overlap fallback (a lexical heuristic, not a semantic judge): holds 4 of 21 supported core
claims (false-block 4/21 = 0.190) and catches none of the 8 hard or 2 external residual leaks
(0/10, measured in the Results section above). The hosted Turing guard caught 8 of 10 residual
leaks with 0 false blocks; H19 and H20 remain, and its scores are binary (0.0 / 1.0).
- Evaluation independence: labels were written by one author. The follow-up plan is two
  independent blind labellers per claim with published disagreements, a holdout set not used
  while writing rules, and separate reporting of retrieval and source-coverage failure paths
  (missed top-k, wrong citation, multi-hop, conflicting passages, table and footnote anchors);
  see `docs/limitations.md` and `docs/eval-report.md` §9.

## Repository layout (186 files, ~2.8 MB)

```
citeseal/            pipeline, verifier (16 rule codes), guard, Future AGI adapter, ledger, tracer,
                     bench (+ rule ablation), report (HTML view), CLI, corpus, retriever, generator, textutil
data/corpus/         5-document fictional corpus (36 passages, page-anchored Markdown)
data/bench/          claim_bench.jsonl (53) + claim_bench_hard.jsonl (37: 32 blocked + 5 supported)
data/external/       public-domain Declaration of Independence (12 passages) + claims.jsonl (22)
data/demo_questions.json   5 replay candidates (labelled source: replay)
examples/            demo transcript, receipts, traces, eval report, ablation report, tampered receipt,
                     Q1-report.html, review_Q2.txt, sealed_Q1-receipt.json, live_evidence_manifest.json
examples/futureagi_cloud/   Future AGI Cloud live run (hosted Turing guard): 5 demo receipts + 1 ask
                     receipt, 6 traces (85 + 19 spans), demo transcript
examples/futureagi_local/   Future AGI ai-evaluation local-engine demo (5 receipts, 5 traces) and the
                     85 decoded traceAI OTLP spans from a local collector
docs/                architecture, submission summary, Future AGI integration, live-evidence runbook,
                     eval report, user guide, trust model, guard paragraph, video script, limits
docs/screenshots/    Future AGI Cloud UI captures (Observe trace, span attributes, eval logs) and the
                     terminal receipt / side-by-side comparison renders
alk_env/             Track 5 RL environment (Agent Learning Kit 0.3.8): environment handlers,
                     tiers and unseen variants, cheat-resistant grader, scripted agents, runner,
                     sealed build/ (environment + 3-scenario suite), results/benchmark.json,
                     29 pytest tests, build_release.py and its own README.md
tests/               131 unittest test methods
requirements.txt     (empty: standard library only)
requirements-live.txt  ai-evaluation==1.1.0, fi-instrumentation-otel>=1.5.0, traceai-openai, openai
.env.example         credential names only
```

## License

MIT. See `LICENSE`.
