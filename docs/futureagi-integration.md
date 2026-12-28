# Future AGI integration

CiteSeal uses Future AGI for all three verbs the hackathon asks for: **evaluate**, **guard** and
**observe**. The adapter is `citeseal/futureagi.py` plus `citeseal/tracing.py`; the pipeline calls
it through one seam so the same code runs with or without the Future AGI packages.

## Implementation status (read this first)

| Verb | Code | Executed against Future AGI (2026-12-28) | Tested with injected fakes | Still pending |
|---|---|---|---|---|
| **Evaluate** | `FutureAGIBridge.evaluate_faithfulness` -> `fi.evals.evaluate` | **yes, both:** (a) **Future AGI Cloud hosted Turing guard** (`model="turing_flash"`, Cloud template `groundedness`, `engine: futureagi.turing_flash.groundedness`, 106 benchmark claims, 0 fallbacks; `examples/eval_report_futureagi_cloud.json`, `examples/futureagi_cloud/`); (b) `ai-evaluation` 1.1.0 local engine, word-overlap fallback (`fi.evals.evaluate("faithfulness", output=claim, context=passage)`, no key; `engine: futureagi.local.faithfulness`); plus the built-in offline scorer (`offline.deterministic`) | hosted Turing call arguments, result mapping, threshold, fallback (`tests/test_guard_and_adapter.py`) | an LLM-as-judge with another provider key |
| **Guard** | `CiteSealPipeline.ask` (`verdict.supported and guard.passed`) | yes: offline decision, Future AGI local-engine decision and Future AGI Cloud hosted Turing decision (`examples/eval_report.json`, `eval_report_futureagi_local.json`, `eval_report_futureagi_cloud.json`; hosted: 8/10 residual leaks caught, 0 false blocks) | live pipeline test with fake modules | another judge model |
| **Observe** | `TraceSession` -> `fi_instrumentation.register(..., ProjectType.OBSERVE)` | **yes, both:** `fi-instrumentation-otel` 1.5.2 exported 85 spans over 5 OTLP/HTTP requests to a local collector (`examples/futureagi_local/traceai-otlp-spans.jsonl`) and 6 traces (19 + 85 spans) to Future AGI Cloud Observe project `citeseal` (`examples/futureagi_cloud/traces/`; `docs/screenshots/01`, `01b`, `02`, `03`) | register call, span nesting, flush/shutdown | none |

Offline mode is labelled `offline.deterministic` / `local.jsonl` in every receipt and trace and
never claims a Future AGI call was made. The runbook (self-hosted Docker, Cloud, local engine,
screenshots, comparison table, manifest) is `docs/live-evidence-runbook.md`; status is tracked in
`examples/live_evidence_manifest.json` (`status: captured`).

## What runs when

Guard engine (written to `provenance.guard_engine` and to each claim's `guard.engine`):

| Condition | `mode` | Guard engine |
|---|---|---|
| `fi.evals` importable, `CITESEAL_FA_MODEL` empty (default) | `futureagi` | `futureagi.local.faithfulness` |
| `fi.evals` importable, `CITESEAL_FA_MODEL=turing_flash` (or `turing_small` / `turing_large`), `FI_API_KEY` and `FI_SECRET_KEY` set | `futureagi` | `futureagi.turing_flash.<eval>` (hosted Turing; the eval name is `CITESEAL_FA_EVAL`: `groundedness` on Future AGI Cloud, `faithfulness` on the local engine) |
| `fi.evals` importable, `CITESEAL_FA_MODEL` is a Turing model but keys are missing | `futureagi` | `futureagi.local.faithfulness` (stays local; `doctor` shows `hosted_turing_ready: False`) |
| `CITESEAL_GUARD=offline`, or `fi.evals` not installed | `offline` | `offline.deterministic` |

Trace exporter (written to the trace resource as `citeseal.exporter`):

| Condition | Exporter |
|---|---|
| `fi_instrumentation` importable and a collector is configured (`FI_TRACES_URL`, or `FI_BASE_URL`, or both Cloud keys) | `futureagi.traceai` (`fi_instrumentation.register(project_name=..., project_type=ProjectType.OBSERVE)`; OTLP/HTTP to `FI_TRACES_URL` or `FI_BASE_URL`) |
| otherwise | `local.jsonl` (no network; spans stay in the local trace file) |

The two switches are independent: with only `ai-evaluation` installed, the guard runs on the
Future AGI local engine while the trace stays local. Point `FI_TRACES_URL` at a collector (self-hosted
Future AGI: `http://localhost:4318`) to add traceAI export. `python3 -m citeseal doctor` prints
both values and every installed package, never a credential.

### Guard environments at a glance

Terminology: faithfulness/grounding guard is the product-level gate; `faithfulness` is the
local-engine metric name and `groundedness` is the Future AGI Cloud eval template.

| Environment | Engine label | Eval / template | Score scale |
|---|---|---|---|
| Built-in offline | `offline.deterministic` | n/a (deterministic grounding scorer) | 0 to 1 (continuous) |
| Future AGI `ai-evaluation` 1.1.0 local engine | `futureagi.local.faithfulness` | `faithfulness` | 0.0 / 0.4 / 1.0 (word-overlap fallback) |
| Future AGI Cloud hosted Turing | `futureagi.turing_flash.groundedness` | `groundedness` (`CITESEAL_FA_EVAL=groundedness`) | 0.0 / 1.0 (Pass/Fail) |

## Evaluate: `ai-evaluation`

The participant guide's call, and the default when the package is installed:

```python
# citeseal/futureagi.py (FutureAGIBridge._evaluate_local, futureagi mode, no model, no key)
from fi.evals import evaluate

res = evaluate("faithfulness", output=claim_text, context=evidence_text)
score  = float(res.score)             # mapped to GuardResult.score
passed = score >= threshold           # threshold default 0.60 (config.threshold)
reason = res.reason
latency_ms = res.latency_ms
```

What the local engine is: the metric ships inside `ai-evaluation`. Its precise entailment path
needs the optional `nli` extra (torch + transformers + a model download); when that is not
installed the package falls back to its word-overlap heuristic and emits
`RuntimeWarning: NLI model not available`. That fallback is the engine measured in
`examples/eval_report_futureagi_local.json`: a lexical heuristic, **not a semantic judge**; scores
come out in three levels (0.0, 0.4, 1.0); it holds 4 of 21 supported core claims (false-block
4/21 = 0.190) and catches none of the 8 hard or 2 external leaks (0/10; see
`docs/eval-report.md` §7.4). It is Future AGI's real code executed locally, not an LLM judge.

Hosted Turing (Future AGI Cloud, executed 2026-12-28: `CITESEAL_FA_MODEL=turing_flash`,
`CITESEAL_FA_EVAL=groundedness`, `FI_API_KEY` and `FI_SECRET_KEY` set):

```python
# citeseal/futureagi.py (FutureAGIBridge._evaluate_hosted)
res = evaluate(
    self.config.eval_name,            # "groundedness" on Cloud (CITESEAL_FA_EVAL); "faithfulness" local
    output=claim_text,
    context=evidence_text,
    model=self.config.model,          # "turing_flash" (CITESEAL_FA_MODEL)
    fi_api_key=self.config.api_key,
    fi_secret_key=self.config.secret_key,
    fi_base_url=self.config.base_url,
)
```

**Cloud eval name.** The Future AGI Cloud eval registry (`GET /sdk/api/v1/get-evals/`, 178
templates for this account) does not include `faithfulness`: a hosted call with
`CITESEAL_FA_EVAL=faithfulness` returns `400 eval_not_found` and CiteSeal records a fallback
(`fallback_from`).
The Cloud template that scores a claim against its cited context is `groundedness` (output type
Pass/fail, tags RAG, Hallucination, PDF, inputs `output` + `context`). The hosted search returned
scores of 0.0 or 1.0 only. Measured results: `docs/eval-report.md` §7.5.

- One evaluation per claim. For a claim with several cited passages the context is the cited
  passages joined; for a claim with no resolved citation no evaluation is sent and the guard record
  is `engine: skipped.no_evidence`, `passed: false`.
- The `Result` fields match `ai-evaluation` 1.1.0 (`EvalResult`: `eval_name, score, passed,
  reason, latency_ms, status, error, metadata`); `passed` is derived from `score >= threshold`,
  the SDK's own `passed` flag is respected when it is `False`, and a result whose `status` is not
  `completed` is never passed (fail-closed).
- On any exception the bridge falls back to the deterministic scorer and records
  `fallback_from: "futureagi:<ErrorName>"` in the receipt; it never silently pretends the remote
  call happened. A missing/None `score` maps to 0.0, so the claim is blocked (fail-closed).
  Network timeout, auth/quota errors and malformed scores all take the exception path; the
  fallback and failing-score paths are covered in `tests/test_guard_and_adapter.py`.
- Self-hosted Future AGI (`FI_BASE_URL=http://localhost:8000`, `FI_TRACES_URL=http://localhost:4318`)
  uses the same code. On the open-source stack the Turing models are an Enterprise feature, so
  leave `CITESEAL_FA_MODEL` empty there: the guard runs on the local engine and the spans go to
  the self-hosted Observe UI. Future AGI Cloud (waitlist cleared 2026-12-28) or an Enterprise
  licence enables `CITESEAL_FA_MODEL=turing_flash` (with `CITESEAL_FA_EVAL=groundedness` on Cloud).
- The receipt records which engine scored each claim (`guard.engine`) and the configured engine in
  `provenance.guard_engine`.

Offline equivalent (`citeseal/guard.py`): `offline_faithfulness(output, context, threshold,
min_support)` computes `grounding_score` from the same evidence checks (quoted spans, numbers,
polarity, change words, attribution, causal/superlative/scope/comparison, coverage) and returns the
same `GuardResult` contract: `score` in [0, 1], `passed = score >= threshold`, `reason`.

## Guard: decision rule

```python
# citeseal/pipeline.py
allowed = verdict.supported and guard.passed
```

A claim reaches the answer only when the deterministic verifier finds no rule violation **and** the
faithfulness/grounding guard passes. Otherwise the claim is repaired (source sentence, only if it covers the
claim, is relevant to the question, re-verifies and passes the guard) or blocked, and the guard
result is stored with it. With the Future AGI local engine this is why 4 supported core claims are
held as `GUARD_REJECTED` (`docs/eval-report.md` §7.4): the conservative side of "uncertain claims
are held".

## Observe: traceAI

```python
# citeseal/tracing.py (TraceSession, traceAI on)
from fi_instrumentation import register
from fi_instrumentation.fi_types import ProjectType

provider = register(project_name="citeseal", project_type=ProjectType.OBSERVE, verbose=False)
tracer = provider.get_tracer("citeseal")
# one span per pipeline step, nested by parent span id
span = tracer.start_as_current_span(name, attributes=attributes)
```

- Project name: `CITESEAL_FA_PROJECT` (default `citeseal`); project type `OBSERVE`.
- Spans: `citeseal.ask` -> `citeseal.retrieve` -> `citeseal.generate` -> `citeseal.decompose` ->
  `citeseal.verify_claim` (one per claim) -> `citeseal.guard_eval` (one per claim) -> `citeseal.repair`
  (failing claims) -> `citeseal.seal`.
- Attributes are namespaced `citeseal.*`: `citeseal.question`, `citeseal.mode`, `citeseal.trace.mode`,
  `citeseal.retrieved`, `citeseal.verdict`, `citeseal.codes`, `citeseal.score`, `citeseal.coverage`,
  `citeseal.recovered`, `citeseal.guard.engine`, `citeseal.guard.score`, `citeseal.guard.passed`,
  `citeseal.repaired`, `citeseal.action`, `citeseal.ledger_entries`, `citeseal.head_hash`,
  `citeseal.receipt_digest`.
- `provider.force_flush()` and `provider.shutdown()` run when the ask completes.
- The exporter is OTLP/HTTP to `FI_TRACES_URL` (self-hosted Future AGI collector, port 4318; the
  SDK posts to `/tracer/v1/traces`). `fi-instrumentation-otel` 1.5.0 or newer is needed for the
  separate `FI_TRACES_URL`; `requirements-live.txt` asks for `>=1.5.0`.
- When `--live` uses the OpenAI generator, traceai-openai's
  `OpenAIInstrumentor().instrument(tracer_provider=provider)` is attached; the root span records
  `citeseal.openai_instrumented` (true/false).

## Environment variables (.env, never committed)

| Name | Purpose |
|---|---|
| `FI_API_KEY` | Future AGI API key (hosted Turing evals; Cloud or self-hosted) |
| `FI_SECRET_KEY` | Future AGI secret key |
| `FI_BASE_URL` | optional; default `https://api.futureagi.com`; self-hosted: `http://localhost:8000` |
| `FI_TRACES_URL` | optional; trace collector for traceAI; self-hosted: `http://localhost:4318` |
| `CITESEAL_FA_MODEL` | empty (default) = Future AGI local engine inside `ai-evaluation`; `turing_flash` = hosted Turing (needs `FI_API_KEY` + `FI_SECRET_KEY`) |
| `CITESEAL_GUARD` | `auto` (default) or `offline` (force the built-in deterministic guard) |
| `CITESEAL_FA_EVAL` | eval name, default `faithfulness`; set `groundedness` for the Future AGI Cloud hosted Turing guard |
| `CITESEAL_FA_PROJECT` | trace project name, default `citeseal` |
| `OPENAI_API_KEY`, `OPENAI_MODEL` | live candidate generator (`--live`) |
| `CITESEAL_SEAL_KEY` | optional HMAC key for the receipt seal |

## Bonus checklist -> evidence

The participant guide says: to earn the bonus show (1) a trace of one full run of your agent step
by step, (2) evals on a small test set with the scores, (3) one thing you fixed because a trace or
eval showed it was wrong.

| Item | Offline evidence (executed) | Future AGI evidence (executed here) | Still to capture |
|---|---|---|---|
| Trace of one full run | `examples/demo/traces/Q1-trace.jsonl`: 19 spans, `exporter: local.jsonl` | **Cloud:** `examples/futureagi_cloud/traces/ask-Q1-trace.jsonl` and `Q1-trace.jsonl` (exporter `futureagi.traceai`, sent to `https://api.futureagi.com`; `docs/screenshots/01-observe-trace.png`, `01b-observe-traces-list.png`, `02-observe-verify-claim.png`); **local collector:** `examples/futureagi_local/traces/Q1-trace.jsonl` and `examples/futureagi_local/traceai-otlp-spans.jsonl` (5 requests, 85 spans) | none |
| Evals on a small test set, with scores | `examples/eval_report.json`, per-claim `guard` blocks in `examples/demo/Q*-receipt.json` | **Cloud hosted Turing:** `examples/eval_report_futureagi_cloud.json` (`config.guard_engine: futureagi.turing_flash.groundedness`, per-claim `guard_score`, `guard_passed`, `guard_fallback_from: null`), `examples/futureagi_cloud/Q*-receipt.json`, `docs/screenshots/03-guard-eval-attributes.png`, `04-platform-eval-table.png`; **local engine:** `examples/eval_report_futureagi_local.json` | none |
| One thing fixed because trace or eval showed it was wrong | `docs/eval-report.md` §5: original hard slice 0/6 -> 4/6 -> 6/6, expanded 24/32 | `python3 -m citeseal bench --ablation --hard --external` -> `examples/ablation_report.json` (0/6 -> 4/6 -> 6/6; 6/32 -> 12/32 -> 24/32); the hosted guard then caught 6 of the 8 remaining hard leaks (`docs/eval-report.md` §7.5) | none |

Commands:

```bash
python3 -m pip install -r requirements-live.txt
python3 -m citeseal doctor
python3 -m citeseal ask --qid Q1 --out receipts/Q1-futureagi.json --trace-dir traces/futureagi
python3 -m citeseal bench --hard --external --json examples/eval_report_futureagi_local.json
python3 -m citeseal bench --ablation --hard --external --json examples/ablation_report.json
# with a self-hosted Future AGI collector (or any OTLP/HTTP receiver) at FI_TRACES_URL:
FI_TRACES_URL=http://localhost:4318 python3 -m citeseal demo --out-dir examples/futureagi_local
```

## What runs offline vs live (honest scope)

- The offline path is what was executed to produce every artifact committed in `examples/demo/`,
  `examples/eval_report.json` and `examples/Q1-report.html`: `offline.deterministic` guard,
  `local.jsonl` trace.
- The Future AGI path executed here is (a) the **`ai-evaluation` 1.1.0 local engine** (guard)
  and `fi-instrumentation-otel` 1.5.2 OTLP export to a local collector (`examples/futureagi_local/`,
  `examples/eval_report_futureagi_local.json`) and (b) the **Future AGI Cloud hosted Turing guard**
  (`futureagi.turing_flash.groundedness`, `examples/eval_report_futureagi_cloud.json`,
  `examples/futureagi_cloud/`) with traceAI export to `https://api.futureagi.com` (Observe project
  `citeseal`, 6 traces).
- Hosted call details are still covered by unit tests that inject fake `fi` / `fi_instrumentation`
  modules inside a temporary `sys.modules` patch (`tests/test_guard_and_adapter.py`), asserting the
  call arguments, result mapping, fallback, span nesting and shutdown.
- Not executed: `citeseal ask --live` (OpenAI generator, needs an OpenAI key), other Cloud eval
  templates, an LLM-as-judge with another provider key.
- `requirements-live.txt`: `ai-evaluation==1.1.0`, `fi-instrumentation-otel>=1.5.0`,
  `traceai-openai`, `openai`.
