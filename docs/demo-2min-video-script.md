# 2-3 minute demo video script

Target length: **2:45-3:00**. Record the real terminal (font size large, window 110 columns), no
slides needed. Every command below is real and every output line quoted is what the tool prints.
Run from the repository root with a clean terminal.

Two ways to record the Future AGI segment (1:50-2:25):

- **With `requirements-live.txt` installed** (`pip install -r requirements-live.txt`, no account):
  `doctor` prints `mode: futureagi`, the guard prints `guard: futureagi.local.faithfulness` and the
  trace exporter prints `futureagi.traceai` when `FI_TRACES_URL` points at a collector. This is the
  Future AGI `ai-evaluation` 1.1.0 local engine and the `fi-instrumentation-otel` exporter actually
  running. Show that terminal output. With Future AGI Cloud keys set (hosted Turing,
  `CITESEAL_FA_MODEL=turing_flash CITESEAL_FA_EVAL=groundedness`) the same lines show
  `guard: futureagi.turing_flash.groundedness`; the Cloud captures are in `docs/screenshots/`.
- Without the package installed, record the offline form and label it offline (never present
  offline output as a Future AGI call).

## Pre-roll (before recording)

```bash
python3 -m pip install -r requirements-live.txt       # optional: turns on the Future AGI guard + traceAI
python3 -m unittest discover -s tests | tail -3      # expect: Ran 131 tests ... OK
python3 -m citeseal doctor                            # expect: mode: futureagi · guard_engine: futureagi.local.faithfulness
```

## Shot list and narration

### 0:00-0:20: Problem and product

> "A research agent answering questions over your documents writes confident sentences. One has a
> wrong number, one quotes a sentence that does not exist, one adds a cause the source never
> stated. You would not catch that by reading. CiteSeal is a claim-level trust layer: it verifies
> each sentence against its cited page, repairs or blocks what the evidence does not support, and
> seals a receipt you can re-verify offline."

### 0:20-0:55: Normal run: question, retrieval, claims, verdicts

```bash
python3 -m citeseal list
python3 -m citeseal ask --qid Q1 --out receipts/Q1.json --trace-dir traces
```

Show: `5 documents, 36 passages`; the Q1 output: 6 claims, 5 kept (4 verified, 1 repaired),
1 blocked; `Mode: futureagi · guard: futureagi.local.faithfulness · generator: replay · trace
exporter: ...` on the Mode line; every kept sentence shows its source document/page, passage id
and verbatim quote.

> "Each claim gets a verifier verdict and a Future AGI faithfulness/grounding score. Only claims
> that pass both are published."

### 0:55-1:25: Error caught, repaired or blocked

Point at claim 3 and claim 5:

> "The replayed candidate answer says SAIDI fell to **37.1 minutes**; the source says **41.3**. The gate rejects it with
> `NUMERIC_MISMATCH` and `NUMBER_ATTRIBUTION_MISMATCH`, replaces it with the source's own sentence,
> and keeps the rejected sentence and its codes in the receipt. The uncited 2028 claim is blocked.
> When a source sentence does not answer the question, the gate holds the claim instead of forcing
> it. That is why Q4's borrowing-plan sentence is blocked with `REPAIR_HELD_OFF_TOPIC`."

Optionally show the review queue:

```bash
python3 -m citeseal review examples/demo/Q2-receipt.json
```

### 1:25-1:50: Receipt verification, tamper test, seal

```bash
python3 -m citeseal verify receipts/Q1.json                    # VALID
python3 -m citeseal verify examples/tampered_receipt.json      # INVALID (3 error codes)
CITESEAL_SEAL_KEY=demo-seal-key-not-secret python3 -m citeseal verify examples/sealed_Q1-receipt.json   # VALID
python3 -m citeseal anchor receipts/Q1.json
```

> "Anyone can re-verify offline: ledger chain, receipt digest, provenance digests, corpus digest,
> and every quote against the source. Change one word, 'three regions' to 'five regions', and
> verification fails with `CLAIM_TEXT_TAMPERED`, `RECEIPT_DIGEST_MISMATCH` and
> `PROVENANCE_MISMATCH`. That is tamper-**evident**, not tamper-proof: an out-of-band published
> anchor lets others detect a rebuilt receipt, and HMAC verification requires the shared secret.
> The seal is not a public-key signature: it needs the same shared key to verify. The receipt is not
> a signature; it is a record you can check."

Show `python3 -m citeseal report receipts/Q1.json --out report.html` for 5 seconds (the
researcher-facing view: verified / repaired / blocked cards with links to each citation).

### 1:50-2:25: Future AGI evidence (real, recorded in this environment)

Show the terminal with the Future AGI packages installed:

```bash
python3 -m citeseal doctor
#   mode: futureagi
#   guard_engine: futureagi.local.faithfulness
#   fi_evals_installed: True          ai_evaluation_version: 1.1.0
#   fi_instrumentation_installed: True
#   trace_exporter: futureagi.traceai   trace_endpoint: http://localhost:4318
python3 -m citeseal bench --hard --external --json examples/eval_report_futureagi_local.json | head -12
```

Show: the per-claim guard in a receipt (`futureagi.local.faithfulness`, score, `fallback_from:
null`), the exported span count (`Trace: 19 spans`, `trace exporter: futureagi.traceai`), and from
the committed artifacts `examples/futureagi_local/traceai-otlp-spans.jsonl` (85 spans, project
`citeseal`, type `observe`). The Future AGI Cloud run is in `examples/futureagi_cloud/`
(`guard: futureagi.turing_flash.groundedness`) with UI captures in `docs/screenshots/`
(`01-observe-trace.png` ... `06-live-vs-offline-comparison.png`).

> "The guard is Future AGI's `ai-evaluation` package: `fi.evals.evaluate('faithfulness',
> output=claim, context=passage)`. With no model argument it runs the local engine inside the
> package, no key needed; with a Turing model and keys it goes to the hosted judge. Every step is
> a span exported by Future AGI's traceAI. We measured the local engine honestly: it is a
> word-overlap check, it catches none of the residual semantic leaks and holds 4 rounded-number
> claims, so the verifier stays the working layer and the hosted judge is next."

### 2:25-2:45: Evaluation, limits and close

```bash
python3 -m citeseal bench --ablation --hard --external | sed -n '/Rule-family ablation/,$p'
```

> "The eval drove the rules. The original six adversarial claims were all published at first:
> 0 of 6. Direction, attribution, polarity and change-word rules took that to 4 of 6; cause,
> superlative, scope and comparison rules to 6 of 6. The expanded 37-claim slice: 24 of 32 blocked,
> 5 supported paraphrases kept, zero false blocks, 8 leaks left and named. A real public-domain
> document, the 1776 Declaration, gives 20 of 22. Uncertain claims stay blocked rather than being
> guessed. CiteSeal: every sentence needs proof. Track 05. Thank you."

## Recording checklist

- [ ] Clean terminal at repo root, `doctor` output visible (`mode: futureagi`, guard engine, trace exporter)
- [ ] `ask --qid Q1` output includes the Mode line, the repaired sentence, the blocked claim, `VALID`, `19 spans`
- [ ] `verify` valid → `VALID`; tampered → `INVALID` with the 3 error codes; sealed → VALID with demo key; anchor line printed
- [ ] `report` HTML shown (verified / repaired / blocked, citation links)
- [ ] Future AGI segment: `doctor`, Future AGI guard bench (offline core 32/0/0/21 or local-engine 32/0/4/17, hosted Cloud 32/0/0/21; hard 30/2/0/5 hosted; external 14/0/0/8 hosted), traceAI export; Cloud UI screenshots in `docs/screenshots/`
- [ ] `bench --ablation --hard --external` shows 0/6 → 4/6 → 6/6 and 6/32 → 12/32 → 24/32
- [ ] Total ≤ 3:00; upload as an unlisted or public link in the submission dashboard

## Fallback

- If a terminal font is too small, zoom to 16-18 pt.
- If `bench` scrolls too fast: `python3 -m citeseal bench --hard --external | sed -n '1,22p'` for
  the core block, then the hard and external summary blocks.
- Never edit a receipt on camera except the scripted tamper file (`examples/tampered_receipt.json`).
