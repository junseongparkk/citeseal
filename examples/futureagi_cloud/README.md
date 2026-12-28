# Future AGI Cloud live evidence (hosted Turing guard + Cloud Observe traces)

Executed 2026-12-28 against Future AGI Cloud (`https://api.futureagi.com`) with a free Developer
plan key (`FI_API_KEY` + `FI_SECRET_KEY`, no card on file). Every number in this folder is a
measured hosted result; nothing here is offline or fallback output.

- **Guard engine:** `futureagi.turing_flash.groundedness` (hosted Turing, `model="turing_flash"`,
  eval template `groundedness`, threshold 0.60).
  `fi.evals.evaluate("groundedness", output=claim, context=cited_passages, model="turing_flash",
  fi_api_key=..., fi_secret_key=..., fi_base_url="https://api.futureagi.com")`.
- **Why `groundedness`:** the Future AGI Cloud eval registry (`/sdk/api/v1/get-evals/`, 178
  templates for this account) has no `faithfulness` template. `faithfulness` is the name of the
  `ai-evaluation` local-engine metric; the Cloud template that scores a claim against its cited
  context with the same output+context inputs is `groundedness` (output type Pass/fail, tags RAG,
  Hallucination, PDF). With the default `CITESEAL_FA_EVAL=faithfulness` the Cloud call returns
  `400 eval_not_found`; CiteSeal records that as a fallback, so the live runs set
  `CITESEAL_FA_EVAL=groundedness`.
- **Trace exporter:** `futureagi.traceai` (`fi-instrumentation-otel` 1.5.2) over OTLP/HTTP to
  `https://api.futureagi.com` (project `citeseal`, type `observe`). The Cloud Observe UI shows
  six `citeseal.ask` traces (one `ask` run + five demo questions), all status OK.
- **Credentials:** never written into this repository. The two keys live in the vault as named
  secrets and were read into the process environment only for the run.

## Files

| File | What it is |
|---|---|
| `demo_transcript.txt` | stdout of `python3 -m citeseal demo --out-dir examples/futureagi_cloud --timestamp 2026-12-28T07:10:00Z` |
| `Q1-receipt.json` ... `Q5-receipt.json` | five demo receipts, `mode: futureagi`, `guard_engine: futureagi.turing_flash.groundedness`, all `fallback_from: null` |
| `traces/Q1-trace.jsonl` ... `Q5-trace.jsonl` | 85 spans (19 / 19 / 17 / 14 / 16), exporter `futureagi.traceai` |
| `ask-Q1-receipt.json`, `traces/ask-Q1-trace.jsonl` | the single end-to-end `citeseal ask --qid Q1` run (19 spans) whose trace is shown in `docs/screenshots/01` to `03` |
| `../eval_report_futureagi_cloud.json` | benchmark report: 53 core + 37 hard + 22 external claims scored by the hosted guard |
| `../bench_futureagi_cloud_stdout.txt` | printed benchmark output for the three slices |

## Measured benchmark results (threshold 0.60, 106 guard-scored claims, 0 fallbacks)

| Set | n (blocked / supported) | TP | FN (leak) | FP (false block) | TN | Accuracy | Leak / false-block | Outcomes |
|---|---|---:|---:|---:|---:|---:|---|---|
| Core labelled claims | 53 (32 / 21) | 32 | 0 | 0 | 21 | 1.000 | 0.000 / 0.000 | 21 published + 15 repaired + 17 blocked/held = 53 |
| Hard adversarial slice | 37 (32 / 5) | 30 | 2 | 0 | 5 | 0.946 | 0.063 / 0.000 | 7 + 9 + 21 = 37 |
| External document (1776 Declaration) | 22 (14 / 8) | 14 | 0 | 0 | 8 | 1.000 | 0.000 / 0.000 | 8 + 4 + 10 = 22 |

- The hosted guard caught **6 of the 8 hard residual leaks** (H09, H16, H17, H18, H27, H31) and
  **both external leaks** (ED05, ED11), where the `ai-evaluation` local engine caught 0 of 10.
  The two remaining leaks are H19 (hedge removed: "will reach 2,000 MWh" without "modelling
  assumes") and H20 (causal strengthening: "caused" vs "attributed"); the guard scored both 1.0.
- **0 false blocks**: all 21 + 5 + 8 supported claims passed the guard (the local engine held 4 of
  the 21 core supported claims).
- Guard-only (no verifier): core leak 0.000 (0/28) / false-block 0.000 (0/21); hard 0.125 (4/32:
  H12, H14, H19, H20) / 0.000 (0/5); external 0.083 (1/12: ED09) / 0.000 (0/8). The verifier still
  blocks H12, H14 and ED09, so they do not leak in the combined pipeline.
- Guard scores are binary (0.0 or 1.0): core 28 zero / 21 one; hard 28 / 9; external 11 / 9. At
  this score scale the threshold has no intermediate operating point between 0.01 and 1.00.

## Reproduce

```bash
export FI_API_KEY=... FI_SECRET_KEY=...        # from the vault; never committed
export CITESEAL_FA_MODEL=turing_flash CITESEAL_FA_EVAL=groundedness
python3 -m citeseal doctor                     # mode: futureagi, guard_engine: futureagi.turing_flash.groundedness
python3 -m citeseal ask --qid Q1 --out examples/futureagi_cloud/ask-Q1-receipt.json --trace-dir examples/futureagi_cloud/traces
python3 -m citeseal demo --out-dir examples/futureagi_cloud --timestamp 2026-12-28T07:10:00Z
python3 -m citeseal bench --json examples/bench_core.json                                   # core 53
python3 -m citeseal bench --bench data/bench/claim_bench_hard.jsonl --json examples/bench_hard.json
python3 -m citeseal bench --bench data/external/claims.jsonl --corpus data/external/corpus --json examples/bench_external.json
```

The benchmark report was produced in three slices (core, hard, external) and merged into the
`{"core": ..., "hard": ..., "external": ...}` structure that `bench --hard --external` writes,
because the full hosted run exceeds the 300 s command limit in this environment. Per-claim
`guard_engine`, `guard_score`, `guard_passed` and `guard_fallback_from` are recorded in
`results[]` of each slice.
