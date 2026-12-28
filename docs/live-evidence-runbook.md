# Live evidence runbook: Future AGI evaluate · guard · observe

**Status right now: PARTIAL, and the parts are labelled.**

- **Executed (2026-12-28, this environment):** the Future AGI guard on the **`ai-evaluation` 1.1.0
  local engine** (`fi.evals.evaluate("faithfulness", output=claim, context=passage)`, no key) and
  the **`traceAI` (`fi-instrumentation-otel` 1.5.2) OTLP/HTTP export** to a local collector
  (5 requests, 85 spans, resource `project_name=citeseal`, `project_type=observe`). Evidence:
  `examples/futureagi_local/` and `examples/eval_report_futureagi_local.json`.
- **Pending:** a run against Future AGI's **hosted Turing model** (`CITESEAL_FA_MODEL=turing_flash`;
  needs Future AGI Cloud, whose account is waitlisted, or a self-hosted Enterprise licence) and the
  **Observe UI screenshots** on a self-hosted Future AGI stack (`docs/screenshots/01` ... `06`).
  Everything committed under `examples/demo/` was produced in offline mode (`offline.deterministic`
  / `local.jsonl`); nothing offline is described as a Future AGI call.
- Status file: `examples/live_evidence_manifest.json` (`status: partial`).

This runbook is the shortest path to the remaining live evidence: an Observe trace of one full run,
per-claim evaluation rows in the Future AGI UI, and an offline-vs-Future AGI comparison on the
same question.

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
  (`guard.engine: futureagi.turing_flash.faithfulness`).
- Install the Python side in `repo/` (Python 3.10-3.13; `traceai-openai` needs below 3.14):

```bash
python3 -m pip install -r requirements-live.txt     # ai-evaluation==1.1.0, fi-instrumentation-otel>=1.5.0, traceai-openai, openai
cp .env.example .env                                # fill the four FI_ values above; OPENAI_API_KEY only for --live generation
set -a; . ./.env; set +a
python3 -m citeseal doctor
```

What `doctor` must print on the self-hosted stack: `mode: futureagi`, `guard_engine:
futureagi.local.faithfulness` (or `futureagi.turing_flash.faithfulness` with a licence),
`fi_api_key_set: True`, `fi_secret_key_set: True`, `fi_evals_installed: True`,
`fi_instrumentation_installed: True`, `trace_exporter: futureagi.traceai`, `trace_endpoint:
http://localhost:4318`. It never prints key values. If it prints `mode: offline`, stop: the
package is missing (or `CITESEAL_GUARD=offline` is set) and a run now would silently stay offline.

### Option B: Future AGI Cloud (when the waitlist clears)

```bash
python3 -m pip install -r requirements-live.txt
cp .env.example .env      # FI_API_KEY, FI_SECRET_KEY from app.futureagi.com -> Keys; OPENAI_API_KEY for --live
set -a; . ./.env; set +a
python3 -m citeseal doctor   # mode: futureagi; with CITESEAL_FA_MODEL=turing_flash -> hosted Turing
```

Account note (checked 2026-12-28): the free Future AGI Developer plan needs no credit card and
includes a one-time signup credit. Future AGI Cloud sign-up accepts work e-mail addresses only;
the Cloud account created with a university address completed onboarding but sits on the
early-access waitlist, so there is no Cloud key yet. Cloud keys plus
`CITESEAL_FA_MODEL=turing_flash` give the hosted Turing engine; without that variable the guard
runs on the `ai-evaluation` local engine with Cloud keys set (same code path).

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

| Field | Self-hosted OSS (Option A) or local engine (Option C) | Cloud / Enterprise with `CITESEAL_FA_MODEL=turing_flash` |
|---|---|---|
| `mode` | `futureagi` | `futureagi` |
| `provenance.guard_engine` | `futureagi.local.faithfulness` | `futureagi.turing_flash.faithfulness` |
| `provenance.generator.source` | `replay` (or `openai` with `--live`) | `replay` (or `openai` with `--live`) |
| `answer[].guard.engine` | `futureagi.local.faithfulness`, no `offline.deterministic` | `futureagi.turing_flash.faithfulness` |
| `answer[].guard.fallback_from` | `null` (any non-null value means the call failed and fell back) | `null` |
| trace exporter (`traces/live/*.jsonl` resource) | `futureagi.traceai` (Option A) / `local.jsonl` (Option C) | `futureagi.traceai` |
| spans | `citeseal.ask` -> `retrieve` -> `generate` -> `decompose` -> `verify_claim` xN -> `guard_eval` xN -> `repair` -> `seal` (19 for Q1) | same |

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
`futureagi.turing_flash.faithfulness`) and, in `results[]` for each claim, `guard_engine`,
`guard_score`, `guard_passed` and `guard_fallback_from` (`null` means the call succeeded; a
non-null value means that claim fell back to the offline scorer).

**Already measured with the local engine** (`examples/eval_report_futureagi_local.json`,
`docs/eval-report.md` §7.4, run on the package's local word-overlap fallback, not a semantic
judge): core 32/0/4/17 (accuracy 0.925, false-block 0.190: S05, S06, S07, S20 held), hard
24/8/0/5 (leak 0.250), external 12/2/0/8 (leak 0.143); the local engine caught 0 of the 8 hard
leaks and 0 of the 2 external leaks (0/10). Record for a hosted Turing run:

- of the **8 hard-slice leaks** (H09, H16, H17, H18, H19, H20, H27, H31) and **2 external leaks**
  (ED05, ED11), how many does the hosted eval catch?
- of the **13 supported hard + external claims** (HS01-HS05, E01-E08), how many does it falsely
  block?
- the score distribution and whether 0.60 remains the right threshold (`FutureAGIConfig.threshold`,
  env `CITESEAL_FA_*` in `citeseal/futureagi.py`).

Write measured hosted numbers into `docs/eval-report.md` §7 and into the manifest. Do not pre-fill.

## 3. Screenshots to capture (exact paths)

| # | File | What must be visible |
|---|---|---|
| 1 | `docs/screenshots/01-observe-trace.png` | Future AGI -> Observe -> project `citeseal` -> the `citeseal.ask` trace with the full span tree (retrieve -> generate -> decompose -> verify_claim xN -> guard_eval xN -> repair -> seal) |
| 2 | `docs/screenshots/02-observe-verify-claim.png` | one `citeseal.verify_claim` span's attributes: `citeseal.claim_id`, `citeseal.verdict`, `citeseal.codes`, `citeseal.score`, `citeseal.coverage` |
| 3 | `docs/screenshots/03-guard-eval-attributes.png` | one `citeseal.guard_eval` span with `citeseal.guard.engine` (`futureagi.local.faithfulness` on the free self-hosted stack; `futureagi.turing_flash.faithfulness` on Cloud or with an Enterprise licence), `citeseal.guard.score`, `citeseal.guard.passed` |
| 4 | `docs/screenshots/04-platform-eval-table.png` | the evaluation rows for project `citeseal` on the Future AGI platform |
| 5 | `docs/screenshots/05-live-receipt-mode.png` | terminal: `doctor` showing `mode: futureagi`, `guard_engine: ...`, `trace_exporter: futureagi.traceai`, and a receipt excerpt showing `guard.engine: futureagi.…` and `fallback_from: null` |
| 6 | `docs/screenshots/06-live-vs-offline-comparison.png` | the side-by-side table in §4 for Q1: offline receipt vs Future AGI receipt (`mode`, `guard.engine`, `provenance.generator`, `summary`, and any claim whose decision changed) |

Run `python3 -m citeseal report receipts/Q1-live.json --out docs/screenshots/Q1-live-report.html`
if an HTML view helps the capture.

## 4. Offline vs Future AGI side-by-side (same QID Q1)

Filled from the executed run (`examples/demo/Q1-receipt.json` vs
`examples/futureagi_local/Q1-receipt.json`):

| Item | Offline `examples/demo/Q1-receipt.json` | Future AGI local engine `examples/futureagi_local/Q1-receipt.json` | Hosted Turing (`CITESEAL_FA_MODEL=turing_flash`) |
|---|---|---|---|
| `mode` | `offline` | `futureagi` | (fill) |
| `provenance.guard_engine` | `offline.deterministic` | `futureagi.local.faithfulness` | (fill: `futureagi.turing_flash.faithfulness`) |
| `provenance.generator.source` | `replay` | `replay` | (fill) |
| trace exporter | `local.jsonl` | `futureagi.traceai` | `futureagi.traceai` |
| `summary` | 6 claims · 4 published · 1 repaired · 1 blocked | 6 claims · 4 published · 1 repaired · 1 blocked | (fill) |
| claim 3 (SAIDI) verifier | `contradicted` (`NUMERIC_MISMATCH`, `NUMBER_ATTRIBUTION_MISMATCH`) -> repaired | same | (fill) |
| claim 3 guard score / passed | `1.0` / `true` (offline) | `1.0` / `true` (Future AGI local engine) | (fill) |
| any claim where the guard changes the decision | n/a | none on Q1 (all 5 evaluated claims pass both engines at 1.0; claim 5 has no evidence and is blocked with `NO_CITATION`); on the full core set the local engine holds 4 of 21 supported claims (docs/eval-report.md §7.4) | (fill: claim id, score, offline vs live decision) |

If a hosted guard score falls below threshold on a supported claim, that is a false block to
record in the table above; the guard takes part in the decision, not decoration.

## 5. Manifest

`examples/live_evidence_manifest.json` is the single place a reader checks whether evidence
exists. It currently reads `status: partial`: the executed local-engine and traceAI items are
listed with their file paths and measured numbers; `screenshots` and the hosted-Turing fields are
`null` until captured. After capturing the six screenshots and (optionally) a hosted Turing run,
set `status: captured` and fill the remaining fields.

## 6. Things not to do

- Do not call an offline receipt (or a fallback receipt with `fallback_from`) a Future AGI result.
- Do not paste key values, `.env`, or dashboard URLs with tokens into the repository or chat.
- Do not edit a receipt to change a score; re-run the command.
- Do not upload documents you cannot share: with Cloud or `--live`, claim text, cited passages and
  retrieved passages are sent to Future AGI / OpenAI. Self-hosted Future AGI and the local engine
  keep them on this machine.
