# Submission summary: Future AGI Hacks

**Author:** Junseong Park · Independent researcher · B.B.A., Korea University

## Problem statement and track

**Problem statement: Research and knowledge work** ("Agents that find, check and explain
information people can trust"). **Track: Track 5 · Best RL environment** (`alk_env/`, Agent
Learning Kit 0.3.8).

## Problem solved

A research agent answering questions over a document collection writes confident sentences that
quietly fail: a number that changed, a quote that does not exist, a name not in the source, a
citation that points nowhere. The guide's Research and knowledge work questions are the product spec:

- *Does every claim link to a real source?* → every published sentence carries the exact passage
  id, page, paragraph, verbatim quote and the quote's SHA-256; unsupported sentences are blocked.
  A claim is published only when its citation resolves, the deterministic verifier finds no
  explicit evidence violation, and the configured faithfulness/grounding guard passes: quoted text must
  match the source verbatim, while ordinary paraphrases are checked for evidence support rather
  than required to be verbatim.
- *How does it catch its own mistakes?* → an independent deterministic verifier plus a
  faithfulness/grounding guard decide per sentence; contradicted sentences are replaced with the source's
  own sentence only when it covers the claim, is relevant to the question, re-verifies and passes
  the guard; every verdict lands in a hash-chained, independently re-verifiable evidence receipt
  with an optional shared-secret HMAC authentication seal (`key_id` is a public identifier, not a
  public key; checking the seal requires the same shared secret).

CiteSeal is a claim-level trust layer: deterministic rules for explicit evidence errors, a
faithfulness/grounding guard for semantic support, and human review for what cannot be confirmed.
Terminology: the product-level gate is the faithfulness/grounding guard; the `ai-evaluation` local
engine's metric is `faithfulness`, and the Future AGI Cloud eval template is `groundedness`.

## Stack

- Python 3.10+ standard library only (pipeline, verifier, ledger, retriever, CLI, report, tests)
- Future AGI `ai-evaluation` 1.1.0 -> `fi.evals.evaluate("faithfulness", output=claim, context=passage)`
  (local engine, executed; hosted Turing on Future AGI Cloud with `CITESEAL_FA_MODEL=turing_flash`,
  `CITESEAL_FA_EVAL=groundedness` and `FI_API_KEY` + `FI_SECRET_KEY`; the Cloud eval template is
  `groundedness`)
- Future AGI `traceAI` (`fi-instrumentation-otel` 1.5.2) -> `fi_instrumentation.register(project_name="citeseal", project_type=ProjectType.OBSERVE)`
  (OTLP/HTTP export executed: 85 spans in 5 requests to a local collector)
- Optional OpenAI chat model for live candidate generation (`--live`)

## What to look at first

| What | Where |
|---|---|
| 30-second overview | `README.md` top |
| One real run, printed | `examples/demo_transcript.txt` |
| Researcher-facing answer view | `examples/Q1-report.html` (`citeseal report`) |
| A hash-chained, re-verifiable evidence receipt (optional shared-secret HMAC seal) | `examples/demo/Q1-receipt.json` |
| A traced run (19 spans) | `examples/demo/traces/Q1-trace.jsonl` |
| Tamper test | `python3 -m citeseal verify examples/tampered_receipt.json` → `INVALID` (3 error codes) |
| HMAC authentication seal example (shared secret; verification needs the same secret) | `CITESEAL_SEAL_KEY=demo-seal-key-not-secret python3 -m citeseal verify examples/sealed_Q1-receipt.json` → `VALID` (the CLI warns: `demo-seal-key-not-secret` is an example key only, never use it for a real receipt) |
| Human review queue | `python3 -m citeseal review examples/demo/Q2-receipt.json` (transcript: `examples/review_Q2.txt`) |
| Eval numbers | `examples/eval_report.json`, `docs/eval-report.md` |
| Future AGI guard (ai-evaluation 1.1.0 local engine) on the same sets | `examples/eval_report_futureagi_local.json`, README "Future AGI guard" |
| Future AGI traceAI OTLP export + local-engine demo | `examples/futureagi_local/` (`demo_transcript.txt`, `Q*-receipt.json`, `traces/`, `traceai-otlp-spans.jsonl`) |
| Future AGI Cloud live run (hosted Turing guard + Cloud Observe traces) | `examples/futureagi_cloud/`, `examples/eval_report_futureagi_cloud.json`, `examples/bench_futureagi_cloud_stdout.txt`, `docs/screenshots/01` ... `06` |
| Before/after rule ablation (0/6 -> 4/6 -> 6/6) | `examples/ablation_report.json`, `python3 -m citeseal bench --ablation --hard --external` |
| Future AGI wiring | `docs/futureagi-integration.md`, `citeseal/futureagi.py`, `citeseal/tracing.py` |
| Live evidence commands and pending items | `docs/live-evidence-runbook.md`, `examples/live_evidence_manifest.json` |
| Trust model | `docs/trust-model.md` |
| Track 5 RL environment (ALK claim desk, 29 tests, `proved=True`) | `alk_env/README.md`, `alk_env/results/benchmark.json` |
| Reading a receipt | `docs/user-guide.md` |

## Submission checklist: done vs pending

**Done in this package (offline, reproducible now):**

- [x] Public-ready repository tree with README, MIT licence, CI workflow, `.env.example`, tests (131 unittest test methods)
- [x] Offline pipeline executed: 5-question demo, 26 claims -> 18 published, 2 repaired, 6 blocked, 5/5 receipts VALID
- [x] Benchmarks: core 53 (1.000 accuracy, 0 leaks, 0 false blocks), hard slice 37 (24/32 blocked, 0 false blocks), external 22 (12/14 blocked, 0 false blocks)
- [x] **Future AGI executed on Cloud (2026-12-28):** hosted Turing guard `futureagi.turing_flash.groundedness` on the 53 + 37 + 22 claims (112 total; 106 guard-scored: 49 core, 37 hard, 20 external; the six not sent to the guard are C21, C22, C26, C28, ED13, ED14, which resolve to no evidence and are recorded as `skipped.no_evidence` in pipeline receipts, blocked by the no-evidence rule; combined confusion includes all 112, guard-only metrics use the 106 scored; 0 fallbacks; the Cloud Usage log showed 170 groundedness runs at capture time, a cumulative run count, not the benchmark count): core 32/0/0/21 (accuracy 1.000), hard 30/2/0/5 (accuracy 0.946), external 14/0/0/8 (accuracy 1.000); 8 of 10 residual leaks caught (H09, H16, H17, H18, H27, H31, ED05, ED11), 0 false blocks on the 34 supported claims, H19 and H20 remain; 5 demo receipts + 1 ask receipt, 6 Cloud Observe traces (19 + 85 spans), screenshots `docs/screenshots/01` ... `06`
- [x] **Future AGI executed locally:** `ai-evaluation` 1.1.0 local engine ran its word-overlap fallback (optional transformer model not installed; a lexical heuristic, not a semantic judge): guard results core 32/0/4/17 (accuracy 0.925, false-block 0.190; 4 of 21 supported core claims held), hard 24/8/0/5, external 12/2/0/8, 0 of 10 residual leaks caught, reported plainly; plus `traceAI` OTLP/HTTP export (5 requests, 85 spans, project `citeseal`, type `observe`)
- [x] **Before/after rule ablation** (`citeseal bench --ablation`): original six hard claims 0/6 -> 4/6 -> 6/6; expanded slice 6/32 -> 12/32 -> 24/32
- [x] Per-class precision/recall/F1, confusion matrices, positive-class definition, metric definitions, repair breakdown (core: 23 contradicted -> 15 eligible -> 15 repaired; 8 below coverage + 9 unsupported held blocked; exclusive outcomes 21 + 15 + 17 = 53), per-type breakdown
- [x] Offline layer check (verifier-only = combined; guard-only weaker) and offline threshold sensitivity (`docs/eval-report.md` §7)
- [x] Receipt provenance, document fingerprints, shared-secret HMAC authentication seal (key_id is an identifier, not a public key), anchor command, trust model doc with guarantee table
- [x] Researcher report view (`citeseal report`) and review-queue example
- [x] 2-3 minute demo video script and shot list (`docs/demo-2min-video-script.md`)
- [x] Future AGI adapters wired; hosted Turing path unit-tested with injected fakes

**Still needed from the participant (required before submission):**

- [ ] Register on the hackathon page (Spaces account) before the registration deadline
- [x] Push the repository to a public GitHub repo and check README renders
- [x] Bonus capture done on Future AGI Cloud: Observe traces, span attributes, platform eval log table, terminal receipt and comparison (`docs/screenshots/01` ... `06`, `docs/screenshots/README.md`); the self-hosted Docker stack was not needed
- [ ] Record the 2-3 minute demo video from the script
- [ ] Submit from the Spaces dashboard with repo link, video link and screenshots before the project deadline

**Dates (as listed in the hackathon brief; re-confirm on the official page before acting):**
registration closes 2027-01-01 03:29 KST (2026-12-31 23:59 IST); project submission closes
2027-01-08 03:29 KST (2027-01-07 23:59 IST); mentoring & elimination 9-10 Jan; jury judging &
winners 16 Jan.

## Participant-guide checklist → where it is answered

| Guide item | Answer |
|---|---|
| Public GitHub repo with a clear README | `README.md` |
| Setup steps another team could follow | README → Quickstart; offline needs no dependencies, live: `requirements-live.txt` + `.env.example` + `citeseal doctor` |
| A 2-3 minute demo video | script and shot list in `docs/demo-2min-video-script.md` |
| Your track, your stack, and the problem you solved | this file, README |
| Screenshots of Future AGI traces and evals (bonus) | capture list in `docs/live-evidence-runbook.md` §3 and `docs/futureagi-integration.md`; offline evidence in `examples/` |
| One paragraph: how your agent avoids hallucinating | `docs/hallucination-guard.md` (also in README) |
