# Future AGI local-engine run (executed 2026-12-28)

These files were produced with the real Future AGI packages installed
(`pip install -r requirements-live.txt`: `ai-evaluation` 1.1.0, `fi-instrumentation-otel` 1.5.2)
and **no Future AGI account or key**:

```bash
# guard = fi.evals.evaluate("faithfulness", output=claim, context=cited_passages)  (local engine, no model=)
# trace = fi_instrumentation.register(project_name="citeseal", project_type=ProjectType.OBSERVE)
FI_TRACES_URL=http://127.0.0.1:4318 python3 -m citeseal demo --out-dir examples/futureagi_local --timestamp 2026-12-28T00:00:00Z
```

`FI_TRACES_URL` pointed at a plain local OTLP/HTTP receiver on port 4318 (the same path a
self-hosted Future AGI collector listens on); the receiver decoded each `ExportTraceServiceRequest`
into `traceai-otlp-spans.jsonl`.

| File | What it is |
|---|---|
| `demo_transcript.txt` | the 5-question demo printed by `citeseal demo` in `mode: futureagi` (`guard: futureagi.local.faithfulness`, `trace exporter: futureagi.traceai`); totals 26 claims, 18 published, 2 repaired, 6 blocked, same as the offline demo |
| `Q1-receipt.json` ... `Q5-receipt.json` | the five receipts; `mode: futureagi`, `provenance.guard_engine: futureagi.local.faithfulness`, `guard.fallback_from: null` on every claim |
| `traces/Q*-trace.jsonl` | the local copy of the spans (85 in total; Q1 has 19), resource `citeseal.tracer.mode: futureagi`, `citeseal.exporter: futureagi.traceai` |
| `traceai-otlp-spans.jsonl` | the 85 spans decoded from the OTLP/HTTP requests that `fi-instrumentation-otel` actually sent: resource `project_name=citeseal`, `project_type=observe`; spans `citeseal.ask` 5, `retrieve` 5, `generate` 5, `decompose` 5, `verify_claim` 26, `guard_eval` 26, `repair` 8, `seal` 5 |
| `traceai-capture.txt` | the receiver log (5 POSTs to `/tracer/v1/traces`) |

Notes:

- Guard scores come from the `ai-evaluation` local engine. Its optional transformer model (the
  `nli` extra: torch + transformers) was not installed, so it ran the package's word-overlap
  fallback, a lexical heuristic that is not a semantic judge: scores are 0.0, 0.4 or 1.0.
  `examples/eval_report_futureagi_local.json` is the full benchmark; the 5 demo questions score
  the same totals as offline, while the 53-claim core set shows 4 of 21 supported claims held
  (S05, S06, S07, S20; false-block 4/21 = 0.190, accuracy 49/53 = 0.925) and 0 of the 10 residual
  leaks caught (`docs/eval-report.md` §7.4).
- `Q5-receipt.json`'s `guard.latency_ms` is wall-clock time from the package, so the receipts are
  real run artifacts, not byte-reproducible fixtures (the offline `examples/demo/` receipts stay
  deterministic).
- Regenerate with the command above plus any OTLP/HTTP receiver; with a self-hosted Future AGI
  stack (`docs/live-evidence-runbook.md` §0 Option A) the same spans appear in its Observe UI under
  project `citeseal`.
