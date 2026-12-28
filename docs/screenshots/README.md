# Screenshots: Future AGI Cloud UI captures (2026-12-28)

Captured in the Future AGI Cloud account (`app.futureagi.com`) after the waitlist cleared on
2026-12-28, with the hosted Turing guard (`CITESEAL_FA_MODEL=turing_flash`,
`CITESEAL_FA_EVAL=groundedness`) and the traceAI exporter sending spans to
`https://api.futureagi.com` (Observe project `citeseal`). No API key or credential value appears
in any capture (the account key pages were not captured with values).

| File | What is visible |
|---|---|
| `01-observe-trace.png` | Future AGI -> Observe -> project `citeseal` -> the `citeseal.ask` trace (Q1) with the full span tree: retrieve -> generate -> decompose -> verify_claim x6 -> guard_eval x6 -> repair x2 -> seal (19 spans, 9.6 s) |
| `01b-observe-traces-list.png` | Observe -> `citeseal` trace list: six `citeseal.ask` traces (one `ask` run + five demo questions), all status OK |
| `02-observe-verify-claim.png` | one `citeseal.verify_claim` span's attributes: `citeseal.claim_id`, `citeseal.verdict`, `citeseal.codes`, `citeseal.score`, `citeseal.coverage`, `citeseal.recovered` |
| `03-guard-eval-attributes.png` | one `citeseal.guard_eval` span: `citeseal.guard.engine = futureagi.turing_flash.groundedness`, `citeseal.guard.eval_name = groundedness`, `citeseal.guard.score = 1`, `citeseal.guard.passed = true` |
| `04-platform-eval-table.png` | Evals -> `groundedness` -> Usage: Runs 170 and the Evaluation Logs table (Score, Result, Input, Reason, Source, Ran at) for the live guard calls |
| `05-live-receipt-mode.png` | terminal render: `citeseal doctor` output (`mode: futureagi`, `guard_engine: futureagi.turing_flash.groundedness`, `trace_exporter: futureagi.traceai`, `trace_endpoint: https://api.futureagi.com`) and the Q1 receipt excerpt with `guard.engine` and `fallback_from: null` |
| `06-live-vs-offline-comparison.png` | Q1 side-by-side table: offline receipt vs Future AGI local-engine receipt vs Future AGI Cloud hosted Turing receipt (mode, guard engine, generator source, trace exporter, summary, claim 3, guard score) |

Backing files: `examples/futureagi_cloud/` (5 demo receipts + 1 ask receipt, 6 traces, demo
transcript), `examples/eval_report_futureagi_cloud.json` (53 core + 37 hard + 22 external
claims), `examples/bench_futureagi_cloud_stdout.txt`, and the earlier local-engine artifacts in
`examples/futureagi_local/` and `examples/eval_report_futureagi_local.json`.
