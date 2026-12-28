# Live evidence runbook: Future AGI evaluate · guard · observe

**Status: EXECUTED on Future AGI Cloud (2026-12-28), all six screenshots captured.**

- **Cloud hosted Turing guard (Future AGI Cloud, `https://api.futureagi.com`):** the waitlist
  cleared on 2026-12-28; a free Developer plan key was used (no card). Guard engine
  `futureagi.turing_flash.groundedness` (model `turing_flash`, Cloud template `groundedness`,
  threshold 0.60). Evidence: `examples/futureagi_cloud/` (5 demo receipts + 1 ask receipt, 6
  traces, demo transcript), `examples/eval_report_futureagi_cloud.json` (53 core + 37 hard + 22
  external claims, 106 guard-scored, 0 fallbacks), `examples/bench_futureagi_cloud_stdout.txt`.
- **Cloud Observe traces:** traceAI (`fi-instrumentation-otel` 1.5.2) exported six `citeseal.ask`
  traces to project `citeseal` (type observe) on `https://api.futureagi.com`: 19 spans for `ask`
  plus 85 spans for the five demo questions (19 / 19 / 17 / 14 / 16). All status OK in the UI.
- **Screenshots:** `docs/screenshots/01-observe-trace.png` ... `06-live-vs-offline-comparison.png`
  (plus `01b-observe-traces-list.png`).
- **Earlier local-engine evidence (still valid):** the `ai-evaluation` 1.1.0 local engine guard
  (`fi.evals.evaluate("faithfulness", output=claim, context=passage)`, no key) and the traceAI
  OTLP/HTTP export to a local collector (5 requests, 85 spans): `examples/futureagi_local/` and
  `examples/eval_report_futureagi_local.json`.
- **Still not executed:** `citeseal ask --live` (OpenAI generator, needs an OpenAI key).
- Status file: `examples/live_evidence_manifest.json` (`status: captured`).

## 0. Prerequisites

### Option A: self-hosted Future AGI (free Docker stack; the path that needs no waitlist)

Checked against `github.com/future-agi/future-agi` (`main`, 2026-12-28; its compose file pins a
`futureagi/standalone` release tag):

```bash
git clone https://github.com/future-agi/future-agi.git
cd future-agi
./bin/install            # Windows (PowerShell): .\bin\install.ps1
```

- Requirements: Docker Compose 2.24 or newer, 2 vCPU and 4 GB for Docker (3 GB minimum), about 800 MB of
  images. The first boot runs database migrations and typically takes 10-15 minutes (longer on a
  slow host); `docker compose logs -f app` ends with `Future AGI is ready`.
- Services and ports the installer prints: **UI `http://localhost:3000`**, **API
  `http://localhost:8000`**, **OTLP/HTTP trace collector `http://localhost:4318`** (bound to
  127.0.0.1; this is the SDK's `FI_TRACES_URL`), LLM gateway `http://localhost:8090`.
- Deployment telemetry is on by default (admin account e-mail and usage counts; never traces,
  prompts, datasets or keys). To opt out: `./bin/install --no-telemetry` or
  `FUTURE_AGI_TELEMETRY_DISABLED=true` in the future-agi `.env`.
- After install: sign in at `http://localhost:3000`, open **Keys** in the sidebar, **Add API Key**,
  and copy the API key and secret key while the dialog is open. Then in `repo/.env`:

```bash
FI_API_KEY=<api key>
FI_SECRET_KEY=<secret key>
FI_BASE_URL=http://localhost:8000
FI_TRACES_URL=http://localhost:4318
# CITESEAL_FA_MODEL stays empty: see the licence note below
```

- **Licence note (important).** On a self-hosted open-source install the **Turing models
  (`turing_flash`, `turing_small`, `turing_large`) are an Enterprise-licence feature**
  (`turing_models`); the compose file ships the open-source image with no Turing model. The Future
  AGI docs say it plainly: without `EE_LICENSE_KEY`, "use Code Evals and LLM-as-Judge with your own
  provider model instead". So on the free stack leave `CITESEAL_FA_MODEL` empty: `citeseal doctor`
  shows `guard_engine: futureagi.local.faithfulness` (the `ai-evaluation` local engine) and
  `trace_exporter: futureagi.traceai`, and the spans land in the self-hosted Observe project
  `citeseal`. With an Enterprise licence set `EE_LICENSE_KEY` in the future-agi `.env` and
  `CITESEAL_FA_MODEL=turing_flash` in `repo/.env` to run the guard on hosted Turing
  (`guard.engine: futureagi.turing_flash.<eval>`, where `<eval>` is `CITESEAL_FA_EVAL`; the
  Future AGI Cloud template for this guard is `groundedness`).
- Install the Python side in `repo/` (Python 3.10-3.13; `traceai-openai` needs below 3.14):

```bash
python3 -m pip install -r requirements-live.txt     # ai-evaluation==1.1.0, fi-instrumentation-otel>=1.5.0, traceai-openai, openai
cp .env.example .env                                # fill the four FI_ values above; OPENAI_API_KEY only for --live generation
set -a; . ./.env; set +a
python3 -m citeseal doctor
```

What `doctor` must print on the self-hosted stack: `mode: futureagi`, `guard_engine:
futureagi.local.faithfulness` (or `futureagi.turing_flash.<eval>` with a licence; set
`CITESEAL_FA_EVAL` to the eval name the install exposes),
`fi_api_key_set: True`, `fi_secret_key_set: True`, `fi_evals_installed: True`,
`fi_instrumentation_installed: True`, `trace_exporter: futureagi.traceai`, `trace_endpoint:
http://localhost:4318`. It never prints key values. If it prints `mode: offline`, stop: the
package is missing (or `CITESEAL_GUARD=offline` is set) and a run now would silently stay offline.

### Option B: Future AGI Cloud (executed 2026-12-28)

```bash
python3 -m pip install -r requirements-live.txt
# FI_API_KEY and FI_SECRET_KEY from app.futureagi.com -> Keys (stored in the vault, never in a file)
export FI_API_KEY=... FI_SECRET_KEY=...
export CITESEAL_FA_MODEL=turing_flash CITESEAL_FA_EVAL=groundedness
python3 -m citeseal doctor   # mode: futureagi; guard_engine: futureagi.turing_flash.groundedness; trace_exporter: futureagi.traceai
```

**The Cloud eval template is `groundedness`, not `faithfulness`.** The Cloud eval registry
(`GET https://api.futureagi.com/sdk/api/v1/get-evals/`, 178 templates for this account) has no
`faithfulness` template: with `CITESEAL_FA_EVAL=faithfulness` the hosted call returns
`400 eval_not_found` and CiteSeal records a fallback. `groundedness` (output type Pass/fail, tags
RAG, Hallucination, PDF; inputs `output` + `context`) is the Cloud template that scores a claim
against its cited context. CiteSeal sets `CITESEAL_FA_EVAL=groundedness` for Cloud runs; the
local engine keeps the participant-guide call `evaluate("faithfulness", output=claim,
context=passage)` with no model and no key.

Account note (2026-12-28): the free Future AGI Developer plan needs no credit card and includes a
one-time signup credit. Future AGI Cloud sign-up accepts work e-mail addresses only; the account
created with a university address cleared the early-access waitlist on 2026-12-28. Cloud keys plus
`CITESEAL_FA_MODEL=turing_flash` + `CITESEAL_FA_EVAL=groundedness` give the hosted Turing engine.

### Option C: no server at all (what was executed here)

```bash
python3 -m pip install -r requirements-live.txt
python3 -m citeseal doctor                 # mode: futureagi, guard_engine: futureagi.local.faithfulness, trace_exporter: local.jsonl
python3 -m citeseal ask --qid Q1 --out receipts/Q1-futureagi.json --trace-dir traces
python3 -m citeseal bench --hard --external --json examples/eval_report_futureagi_local.json
```

With no `FI_TRACES_URL` configured, `traceAI` is not registered and nothing is sent over the
network; the guard still runs the real Future AGI `ai-evaluation` code. To see the traceAI export
without Docker, point `FI_TRACES_URL` at any OTLP/HTTP receiver. The committed capture was made
with a local receiver on `127.0.0.1:4318`:

```bash
FI_TRACES_URL=http://127.0.0.1:4318 python3 -m citeseal demo --out-dir examples/futureagi_local --timestamp 2026-12-28T00:00:00Z
```

The exporter posts OTLP protobuf to `/tracer/v1/traces`; each request carried the resource
attributes `project_name=citeseal`, `project_type=observe`. Output: `examples/futureagi_local/`
(5 receipts, 5 traces, `demo_transcript.txt`, `traceai-otlp-spans.jsonl` with 85 decoded spans,
`traceai-capture.txt`).

`OPENAI_API_KEY` is only needed for `--live` candidate generation: without it, run `ask` without
`--live` and the replay candidate is used while the guard and tracer still run against Future AGI
(`provenance.generator.source: replay`).

## 1. One end-to-end run (same QID as the offline demo)

```bash
python3 -m citeseal ask --qid Q1 --out receipts/Q1-live.json --trace-dir traces/live
python3 -m citeseal verify receipts/Q1-live.json
```

Add `--live` only when `OPENAI_API_KEY` is set (the OpenAI generator). What a successful receipt
must contain, by setup:

| Field | Self-hosted OSS (Option A) or local engine (Option C) | Cloud with `CITESEAL_FA_MODEL=turing_flash` + `CITESEAL_FA_EVAL=groundedness` |
|---|---|---|
| `mode` | `futureagi` | `futureagi` |
| `provenance.guard_engine` | `futureagi.local.faithfulness` | `futureagi.turing_flash.groundedness` |
| `provenance.guard_eval` | `faithfulness` | `groundedness` |
| `provenance.generator.source` | `replay` (or `openai` with `--live`) | `replay` (or `openai` with `--live`) |
| `answer[].guard.engine` | `futureagi.local.faithfulness`, no `offline.deterministic` | `futureagi.turing_flash.groundedness` |
| `answer[].guard.fallback_from` | `null` (any non-null value means the call failed and fell back) | `null` |
| trace exporter (`traces/*.jsonl` resource) | `futureagi.traceai` (Option A) / `local.jsonl` (Option C) | `futureagi.traceai` to `https://api.futureagi.com` |
| spans | `citeseal.ask` -> `retrieve` -> `generate` -> `decompose` -> `verify_claim` xN -> `guard_eval` xN -> `repair` -> `seal` (19 for Q1) | same (19 for Q1) |

If `fallback_from` appears, the receipt is an offline receipt with a recorded error; fix the
package/endpoint and run again. Do not present a fallback receipt as a Future AGI one.

## 2. Evaluation on the labelled sets

```bash
python3 -m citeseal bench --hard --external --json examples/eval_report_live.json
```

The benchmark passes the Future AGI bridge into `run_bench`: in `futureagi` mode every claim with
cited evidence is scored by `fi.evals.evaluate` instead of the built-in offline scorer (112 claims:
core 53 + hard 37 + external 22, plus re-verified repair candidates). The report records
`config.guard_backend: futureagi`, `config.guard_engine` (`futureagi.local.faithfulness` or
`futureagi.turing_flash.<eval>`; `futureagi.turing_flash.groundedness` on Future AGI Cloud) and,
in `results[]` for each claim, `guard_engine`,
`guard_score`, `guard_passed` and `guard_fallback_from` (`null` means the call succeeded; a
non-null value means that claim fell back to the offline scorer).

**Measured on Future AGI Cloud with the hosted Turing guard** (`examples/eval_report_futureagi_cloud.json`,
`docs/eval-report.md` §7.5; engine `futureagi.turing_flash.groundedness`, 106 claims guard-scored,
0 fallbacks): core 32/0/0/21 (accuracy 1.000, false-block 0.000), hard 30/2/0/5 (accuracy 0.946,
leak 0.063), external 14/0/0/8 (accuracy 1.000, leak 0.000). The hosted guard caught **6 of the 8
hard leaks** (H09, H16, H17, H18, H27, H31) and **both external leaks** (ED05, ED11); the two it
missed are **H19** (hedge removal) and **H20** (causal strengthening). It falsely blocked **0** of
the 13 supported hard + external claims (and 0 of 21 core). Scores are binary (0.0 / 1.0), so 0.60
is a valid cut with no intermediate operating point.

**Measured with the local engine** (`examples/eval_report_futureagi_local.json`,
`docs/eval-report.md` §7.4, run on the package's local word-overlap fallback, not a semantic
judge): core 32/0/4/17 (accuracy 0.925, false-block 0.190: S05, S06, S07, S20 held), hard
24/8/0/5 (leak 0.250), external 12/2/0/8 (leak 0.143); the local engine caught 0 of the 8 hard
leaks and 0 of the 2 external leaks (0/10).

The full hosted `bench --hard --external` run exceeds the 300 s command limit in this environment,
so it was run in three slices (`bench`, `bench --bench data/bench/claim_bench_hard.jsonl`,
`bench --bench data/external/claims.jsonl --corpus data/external/corpus`) and the three JSON
reports were merged into the `{"core": ..., "hard": ..., "external": ...}` structure.

## 3. Screenshots to capture (exact paths)

| # | File | What must be visible |
|---|---|---|
| 1 | `docs/screenshots/01-observe-trace.png` | Future AGI -> Observe -> project `citeseal` -> the `citeseal.ask` trace with the full span tree (retrieve -> generate -> decompose -> verify_claim xN -> guard_eval xN -> repair -> seal) |
| 2 | `docs/screenshots/02-observe-verify-claim.png` | one `citeseal.verify_claim` span's attributes: `citeseal.claim_id`, `citeseal.verdict`, `citeseal.codes`, `citeseal.score`, `citeseal.coverage` |
| 3 | `docs/screenshots/03-guard-eval-attributes.png` | one `citeseal.guard_eval` span with `citeseal.guard.engine` (`futureagi.turing_flash.groundedness` on Future AGI Cloud; `futureagi.local.faithfulness` on the free self-hosted stack), `citeseal.guard.score`, `citeseal.guard.passed` |
| 4 | `docs/screenshots/04-platform-eval-table.png` | the evaluation rows for project `citeseal` on the Future AGI platform |
| 5 | `docs/screenshots/05-live-receipt-mode.png` | terminal: `doctor` showing `mode: futureagi`, `guard_engine: ...`, `trace_exporter: futureagi.traceai`, and a receipt excerpt showing `guard.engine: futureagi.…` and `fallback_from: null` |
| 6 | `docs/screenshots/06-live-vs-offline-comparison.png` | the side-by-side table in §4 for Q1: offline receipt vs Future AGI receipt (`mode`, `guard.engine`, `provenance.generator`, `summary`, and any claim whose decision changed) |

Run `python3 -m citeseal report receipts/Q1-live.json --out docs/screenshots/Q1-live-report.html`
if an HTML view helps the capture.

## 4. Offline vs Future AGI side-by-side (same QID Q1)

Filled from the executed runs (`examples/demo/Q1-receipt.json`,
`examples/futureagi_local/Q1-receipt.json`, `examples/futureagi_cloud/Q1-receipt.json`):

| Item | Offline `examples/demo/Q1-receipt.json` | Future AGI local engine `examples/futureagi_local/Q1-receipt.json` | Future AGI Cloud hosted Turing `examples/futureagi_cloud/Q1-receipt.json` |
|---|---|---|---|
| `mode` | `offline` | `futureagi` | `futureagi` |
| `provenance.guard_engine` | `offline.deterministic` | `futureagi.local.faithfulness` | `futureagi.turing_flash.groundedness` |
| `provenance.guard_eval` | `faithfulness` | `faithfulness` | `groundedness` |
| `provenance.generator.source` | `replay` | `replay` | `replay` |
| trace exporter | `local.jsonl` | `futureagi.traceai` | `futureagi.traceai` (to `https://api.futureagi.com`) |
| `summary` | 6 claims · 4 published · 1 repaired · 1 blocked | 6 claims · 4 published · 1 repaired · 1 blocked | 6 claims · 4 published · 1 repaired · 1 blocked |
| claim 3 (SAIDI) verifier | `contradicted` (`NUMERIC_MISMATCH`, `NUMBER_ATTRIBUTION_MISMATCH`) -> repaired | same | same |
| claim 3 guard score / passed | `1.0` / `true` (offline) | `1.0` / `true` (Future AGI local engine) | `1.0` / `true` (hosted Turing `groundedness`) |
| any claim where the guard changes the decision | n/a | none on Q1 (all 5 evaluated claims pass both engines at 1.0; claim 5 has no evidence and is blocked with `NO_CITATION`); on the full core set the local engine holds 4 of 21 supported claims (docs/eval-report.md §7.4) | none on Q1; on the three sets the hosted guard holds 0 supported claims and catches 8 of 10 residual leaks (docs/eval-report.md §7.5) |

No hosted guard score fell below threshold on a supported claim: false-block rate 0.000 on all
three sets.

## 5. Manifest

`examples/live_evidence_manifest.json` is the single place a reader checks whether evidence
exists. It reads `status: captured`: the local-engine items, the traceAI capture, the hosted
Turing writes (`hosted_turing.measured: true`), the Cloud Observe traces and the screenshot paths
are all filled with measured numbers (`screenshots_captured: true`).

## 6. Things not to do

- Do not call an offline receipt (or a fallback receipt with `fallback_from`) a Future AGI result.
- Do not paste key values, `.env`, or dashboard URLs with tokens into the repository or chat.
- Do not edit a receipt to change a score; re-run the command.
- Do not upload documents you cannot share: with Cloud or `--live`, claim text, cited passages and
  retrieved passages are sent to Future AGI / OpenAI. Self-hosted Future AGI and the local engine
  keep them on this machine.
