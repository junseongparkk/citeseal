# Screenshots: Future AGI UI capture pending

No screenshot exists yet. What is already executed and committed as files (not UI captures):
the Future AGI `ai-evaluation` 1.1.0 local-engine guard (`examples/eval_report_futureagi_local.json`,
`examples/futureagi_local/Q*-receipt.json`) and the `traceAI` OTLP/HTTP export to a local collector
(`examples/futureagi_local/traceai-otlp-spans.jsonl`: 85 spans, resource `project_name=citeseal`,
`project_type=observe`). The six UI screenshots below need a Future AGI backend: the free
self-hosted Docker stack in `docs/live-evidence-runbook.md` §0 Option A (or Cloud when the waitlist
clears). Capture them per `docs/live-evidence-runbook.md` §3, then update
`examples/live_evidence_manifest.json` (`status: captured`).

| File | What must be visible |
|---|---|
| `01-observe-trace.png` | Future AGI -> Observe -> project `citeseal` -> full `citeseal.ask` span tree (19 spans for Q1) |
| `02-observe-verify-claim.png` | one `citeseal.verify_claim` span's attributes (verdict, codes, score, coverage) |
| `03-guard-eval-attributes.png` | one `citeseal.guard_eval` span (`citeseal.guard.engine = futureagi.local.faithfulness` on the free self-hosted stack; `futureagi.turing_flash.faithfulness` on Cloud or with an Enterprise licence; score, passed) |
| `04-platform-eval-table.png` | evaluation rows for project `citeseal` on the Future AGI platform |
| `05-live-receipt-mode.png` | `doctor` showing `mode: futureagi`, `guard_engine: ...`, `trace_exporter: futureagi.traceai` + receipt excerpt with `fallback_from: null` |
| `06-live-vs-offline-comparison.png` | Q1 offline vs Future AGI receipt side-by-side table (`docs/live-evidence-runbook.md` §4) |

Evidence that already exists: `examples/demo/traces/Q1-trace.jsonl` (19 spans, exporter
`local.jsonl`), `examples/futureagi_local/traces/Q1-trace.jsonl` (19 spans, exporter
`futureagi.traceai`), `examples/futureagi_local/traceai-otlp-spans.jsonl`,
`examples/eval_report.json`, `examples/eval_report_futureagi_local.json`,
`examples/ablation_report.json`, `examples/demo/Q*-receipt.json`,
`examples/futureagi_local/Q*-receipt.json`.
