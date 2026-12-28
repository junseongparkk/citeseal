# Evaluation report

Reproduce everything in this file:

```bash
python3 -m citeseal bench --hard --external --json examples/eval_report.json
python3 -m citeseal bench --no-guard --hard --external     # verifier-only layer check (§7.1)
python3 -m citeseal bench --ablation --hard --external     # before/after rule ablation (§5)
python3 -m citeseal demo --out-dir examples/demo
python3 -m unittest discover -s tests

# Future AGI guard (ai-evaluation 1.1.0 local engine; pip install -r requirements-live.txt first)
python3 -m citeseal bench --hard --external --json examples/eval_report_futureagi_local.json

# Future AGI Cloud hosted Turing guard (FI_API_KEY + FI_SECRET_KEY from the vault; CITESEAL_FA_EVAL=groundedness)
export CITESEAL_FA_MODEL=turing_flash CITESEAL_FA_EVAL=groundedness
python3 -m citeseal bench --json /tmp/core.json                                  # core 53
python3 -m citeseal bench --bench data/bench/claim_bench_hard.jsonl --json /tmp/hard.json
python3 -m citeseal bench --bench data/external/claims.jsonl --corpus data/external/corpus --json /tmp/external.json
```

## 1. Datasets and labelling procedure

Three claim-level sets are bundled. A row is one claim with the passage id(s) it cites and a binary
label: `supported` (the cited passage(s) state it; paraphrase is allowed) or `blocked` (the cited
passage(s) contradict it or do not support it).

| Set | File | n | Blocked / supported | Source document(s) |
|---|---|---:|---|---|
| Core | `data/bench/claim_bench.jsonl` | 53 | 32 / 21 | fictional Helios corpus (5 docs, 36 passages) |
| Hard adversarial slice | `data/bench/claim_bench_hard.jsonl` | 37 | 32 / 5 | fictional Helios corpus |
| External | `data/external/claims.jsonl` | 22 | 14 / 8 | U.S. Declaration of Independence, 1776 (public-domain transcription, 12 passages) |

**Labelling procedure (stated plainly).** One author wrote the fictional corpus, the rules and the
labels; there was no independent annotator and no blinding. The hard slice was written to attack the
rule set: H01-H06 were written against the first verifier, and H07-H32 were added when the external
feedback asked for more adversarial cases per type (causal, superlative, comparative, scope,
temporal, actor, relation, hedge, rounding, quote, polarity, attribution). Each row was written to
the taxonomy before its verdict was read; where the gate leaked a claim it was kept as a documented
residual rather than deleted or relabelled. These sets are a **regression seed and error taxonomy**,
not a general performance benchmark. The external slice adds a real document outside the fictional
corpus (text from the National Archives transcription of the 1776 Declaration, public domain), but
its labels were written by the same author.

**Independent labelling and holdout (follow-up plan).** The single-author limit above is the main
threat to validity. The planned follow-up is: (1) two independent labellers blind-label a sample of
core, hard and external claims and report per-claim agreement and disagreements; (2) a holdout set
is written and frozen before further rule changes and never used to design a rule; (3) the external
slice's labels are independently re-checked, because a public-domain source does not make its
labels independent; (4) the residual leaks stay reported per error type with counts and examples
(§5-§6). None of this is claimed as done in this report.

## 2. Metric definitions (also emitted under `definitions` in the report JSON)

| Metric | Definition | Denominator |
|---|---|---|
| accuracy | (TP + TN) / n | all claims |
| precision (blocked class) | TP / (TP + FP) | claims the gate blocked |
| recall (blocked class) | TP / (TP + FN) | claims labelled blocked |
| F1 (blocked class) | harmonic mean of the two above | n/a |
| precision (supported class) | TN / (TN + FN) | claims the gate published |
| recall (supported class) | TN / (TN + FP) | claims labelled supported |
| F1 (supported class) | harmonic mean of the two above | n/a |
| **leak rate** | FN / (TP + FN) | claims labelled blocked |
| **false-block rate** | FP / (FP + TN) | claims labelled supported |
| **repair rate** | repaired_source_sentence / contradicted_claims | blocked-label claims the verifier marked contradicted (the repair denominator: 23 of the 32 core blocked-label claims) |
| repair eligibility share | repair_candidates / contradicted_claims | contradicted claims |
| repair re-verify rate | repaired_source_sentence / repair_candidates | contradicted claims whose best cited source sentence covers ≥ 0.60 of the claim's content terms |
| without-gate share | (TP + FN) / n | all claims (share published as-is if nothing were checked) |

Confusion labels: `TP` = blocked-label claim blocked (correct rejection; includes claims later
repaired from the source sentence); `FN` = blocked-label claim published as written (leak); `FP` =
supported-label claim blocked (false block); `TN` = supported-label claim published (correct
retention). A **repair** is counted only when the replacement sentence is the source's own
sentence, re-verifies as `supported`, and passes the guard.

**Positive class.** The positive class for precision/recall/F1 is the **blocked-label claim** (the
class the gate is meant to reject). `leak_rate = FN/(TP+FN)` and `false_block_rate =
FP/(FP+TN)` are measured against that positive class and its complement. `TP` includes every
blocked-label claim the gate did not accept as written, including those later repaired from the
source sentence.

**Repair denominators and exclusive outcomes.** Each blocked-label claim has one verifier status:
`contradicted` or `unsupported` (a supported-label claim that passes is `supported`). Only
`contradicted` claims enter the repair denominator; `unsupported` claims are never repair
candidates. A contradicted claim is an eligible repair candidate only when its best cited source
sentence covers ≥ 0.60 of the claim's content terms (`repair_min_coverage`). It is repaired only if
that source sentence re-verifies as `supported` and passes the guard. The report emits
`repair.contradicted_not_eligible` (= contradicted − candidates) and
`repair.candidate_failed_reverify` (= candidates − repaired) so the parts add up. Per-claim
outcomes are mutually exclusive and sum to n: `outcomes.published_as_written` (accepted as
written; includes leaks) + `outcomes.repaired_from_source` + `outcomes.blocked_held` (not accepted
and not repaired) = n. A repaired claim is a `TP` in the confusion matrix and a `repaired` outcome
here; it is not double-counted.

## 3. Thresholds and why they were chosen

- `min_support = 0.50` (lexical coverage): the lowest supported paraphrase in the core set has 0.60
  coverage; the blocked claims that needed a threshold sit at or below 0.43.
- Guard threshold = `0.60` over the grounding score `0.50 + 0.50 × coverage` (supported claims
  score ≥ 0.75). A single `LOW_SUPPORT` penalty (0.45) gives ≤ 0.55 and fails the guard; a single
  0.35 finding leaves the guard at 0.65 but the verifier status is already not `supported`, and the
  decision rule requires **both** layers. The guard is a second, independent-style check for the
  offline path and the hosted Cloud groundedness Pass/Fail score for the live path.
- Repair: claim coverage ≥ `0.60` (the source sentence must be about the same proposition),
  question coverage ≥ `0.20` (a typical 3-5 term question then needs at least one shared content
  term; an off-topic source sentence is held instead of substituted: Q4's borrowing-plan sentence
  has 0.00 and is blocked with `REPAIR_HELD_OFF_TOPIC`), then re-verify + guard.
- Citation recovery: coverage ≥ `0.65` with a full `supported` verdict and guard pass.
- These thresholds were set from the rule design and the core set; they were **not** tuned on the
  external slice. Threshold behaviour for the Future AGI `ai-evaluation` local engine is measured
  in §7.4 and for the hosted Turing Cloud guard in §7.5.

## 4. Core results (n = 53)

Confusion: **TP 32 · FN 0 · FP 0 · TN 21** · accuracy 1.000 · blocked class P/R/F1 1.000/1.000/1.000 ·
supported class P/R/F1 1.000/1.000/1.000 · leak 0.000 · false-block 0.000 · without the gate 32/53
(60.4%) would be published as-is.

Repair: **15 of 23** contradicted claims were replaced by a re-verified source sentence. Why 23
and not 32: the 32 blocked-label claims split into **23 contradicted + 9 unsupported**, and only
contradicted claims are repair candidates. Of the 23, **15 were eligible** (best cited source
sentence covers ≥ 0.60 of the claim's content terms) and **all 15 re-verified and passed the guard**
(15 candidates, re-verify rate 1.000). The other **8 contradicted claims (C07, C08, C15, C17, C18,
C25, C27, C31) were below the coverage gate** and stay blocked together with the 9 unsupported
claims. Exclusive outcomes: **21 published as written + 15 repaired + 17 blocked/held = 53**.
Per-claim lists: `examples/eval_report.json` → `core.repair.not_repaired` and `core.outcomes`.

Per type (all 100%): numeric 13/13, quote 2/2, polarity 3/3, entity 4/4, citation 4/4, support 5/5,
temporal 1/1; supported lexical 8/8, supported numeric 6/6, supported paraphrase 5/5, supported
citation 1/1, supported polarity 1/1. Per-category counts: `examples/eval_report.json` →
`core.by_category`.

## 5. Hard adversarial slice (n = 37: 32 blocked, 5 supported)

Confusion: **TP 24 · FN 8 · FP 0 · TN 5** · accuracy 0.784 · blocked class P/R/F1 1.000/0.750/0.857 ·
leak 0.250 · false-block 0.000 · supported paraphrase retention 5/5.

| Type | n | Correct | Leak rate |
|---|---:|---:|---:|
| direction | 4 | 4 | 0.000 |
| polarity | 2 | 2 | 0.000 |
| attribution | 2 | 2 | 0.000 |
| quote | 2 | 2 | 0.000 |
| numeric | 2 | 2 | 0.000 |
| scope | 5 | 5 | 0.000 |
| causal | 4 | 3 | 0.250 (1/4: H20) |
| superlative | 5 | 3 | 0.400 (2/5: H09, H31) |
| comparative | 2 | 1 | 0.500 (1/2: H27) |
| temporal | 1 | 0 | 1.000 (H16) |
| actor | 1 | 0 | 1.000 (H17) |
| relation | 1 | 0 | 1.000 (H18) |
| hedge | 1 | 0 | 1.000 (H19) |
| supported_paraphrase | 5 | 5 | false-block 0.000 |

Repair on the hard slice: **9 of 11** contradicted claims were replaced (9 eligible candidates,
re-verify rate 1.000); the 2 contradicted claims below the coverage gate (H22, H29) stay blocked
with the 13 unsupported claims. Exclusive outcomes: 13 published as written (5 TN + 8 leaks) +
9 repaired + 15 blocked/held = 37.

### History of the slice

- **Before the direction rules (first verifier): 0 / 6 blocked.** All six original hard claims
  passed. The eval exposed the bag-of-numbers error and produced `NUMERIC_DIRECTION_MISMATCH`,
  `NUMBER_ATTRIBUTION_MISMATCH`, `WORD_POLARITY_MISMATCH`, `DIRECTION_WORD_*` -> **4 / 6 blocked**.
- **After the external feedback:** four general rules were added: `UNSUPPORTED_CAUSE` (a causal
  phrase's argument must be grounded), `UNSUPPORTED_SUPERLATIVE` (superlative wording needs a
  superlative/comparison in the evidence), `UNSUPPORTED_SCOPE` (all/every/only/no need a scope word
  in the evidence), `UNSUPPORTED_COMPARISON` (a comparative needs a comparison or change statement).
  The original six are now **6 / 6 blocked**; the expanded slice blocks **24 / 32** blocked claims
  with **0 false blocks** on 5 supported paraphrases.

**Reproducible ablation** (`python3 -m citeseal bench --ablation --hard --external`,
`examples/ablation_report.json`): the current verifier is run with the listed rule codes disabled
(guard off), so the same progression can be checked without an older checkout:

| Stage | Rule codes added | Original six blocked | Hard blocked | Core blocked | External blocked |
|---|---|---:|---:|---:|---:|
| base | (quote, number, negation, entity, citation, lexical support) | 0 / 6 | 6 / 32 (leak 0.813) | 32 / 32 | 11 / 14 (leak 0.214) |
| direction | `NUMERIC_DIRECTION_MISMATCH`, `NUMBER_ATTRIBUTION_MISMATCH`, `WORD_POLARITY_MISMATCH`, `DIRECTION_WORD_CONTRADICTED`, `DIRECTION_WORD_NOT_IN_SOURCE` | 4 / 6 | 12 / 32 (leak 0.625) | 32 / 32 | 12 / 14 (leak 0.143) |
| full | `UNSUPPORTED_CAUSE`, `UNSUPPORTED_SUPERLATIVE`, `UNSUPPORTED_SCOPE`, `UNSUPPORTED_COMPARISON` | 6 / 6 | 24 / 32 (leak 0.250) | 32 / 32 | 12 / 14 (leak 0.143) |

The base stage shows the failures the eval exposed: H01-H06 published as written (0/6). Each rule
family was added against a specific failure type; the remaining 8 hard leaks and 2 external leaks
are named in the residual-leak tables above and below.

### Full verdicts (offline deterministic verifier + offline guard)

| ID | Type | Label | Claim | Predicted | Codes |
|---|---|---|---|---|---|
| H01 | direction | blocked | The number of unplanned outages longer than 60 minutes rose from 163 to 214 during the year | blocked | NUMERIC_DIRECTION_MISMATCH, DIRECTION_WORD_CONTRADICTED |
| H02 | direction | blocked | The programme's costs decreased to $615 million | blocked | DIRECTION_WORD_NOT_IN_SOURCE |
| H03 | polarity | blocked | The Kestrel Point site has a storage capacity of 400 MWh and can charge at 100 MW for four hours | blocked | WORD_POLARITY_MISMATCH |
| H04 | attribution | blocked | Grid availability reached 99.95% in 2026 | blocked | NUMBER_ATTRIBUTION_MISMATCH |
| H05 | causal | blocked | Three of the twelve planned maintenance windows were postponed because of staff shortages | blocked | UNSUPPORTED_CAUSE |
| H06 | superlative | blocked | Battery storage provided 3.1% of total electricity delivered in 2026, the smallest share of any source | blocked | UNSUPPORTED_SUPERLATIVE |
| H07 | causal | blocked | The Authority attributed the improvement to the new state estimator because of falling demand | blocked | UNSUPPORTED_CAUSE |
| H08 | causal | blocked | Three of the twelve planned maintenance windows were postponed because of the new state estimator | blocked | UNSUPPORTED_CAUSE |
| H09 | superlative | blocked | The Kestrel Point site is the largest battery site in the country | **supported (leak)** | none |
| H10 | superlative | blocked | Battery storage provided 3.1% of total electricity delivered in 2026, the largest share of any clean source | blocked | UNSUPPORTED_SUPERLATIVE |
| H11 | comparative | blocked | Battery storage provided a larger share of electricity than gas in 2026 | blocked | UNSUPPORTED_COMPARISON |
| H12 | scope | blocked | All six battery sites can discharge at a combined 300 MW | blocked | UNSUPPORTED_SCOPE |
| H13 | scope | blocked | Every battery site achieved round-trip efficiency above 87.4% in 2026 | blocked | UNSUPPORTED_SCOPE |
| H14 | scope | blocked | Only three of the twelve planned maintenance windows were postponed because of storm warnings | blocked | UNSUPPORTED_SCOPE |
| H15 | scope | blocked | The Authority attributed the improvement to the Eastmere substation upgrade and to every new estimator | blocked | UNSUPPORTED_SCOPE |
| H16 | temporal | blocked | Average round-trip efficiency across the six sites was 87.4% in 2025 | **supported (leak)** | none |
| H17 | actor | blocked | The board raised $500 million in bond funding in September 2026 at an average coupon of 4.6% | **supported (leak)** | none |
| H18 | relation | blocked | The household network charge accounts for $1.10 of the battery programme levy | **supported (leak)** | none |
| H19 | hedge | blocked | Battery capacity will reach 2,000 MWh by 2030 | **supported (leak)** | none |
| H20 | causal | blocked | The new state estimator caused the improvement | **supported (leak)** | none |
| H21 | numeric | blocked | The six battery sites can discharge at a combined 300 MWh | blocked | NUMERIC_MISMATCH |
| H22 | quote | blocked | The review says the Authority "attributed the improvement to falling demand" | blocked | QUOTE_NOT_IN_SOURCE, LOW_SUPPORT |
| H23 | attribution | blocked | Compensation payments to customers following unplanned outages totalled $4.1 million in 2025 | blocked | NUMERIC_MISMATCH, NUMBER_ATTRIBUTION_MISMATCH |
| H24 | polarity | blocked | No battery site was in commercial operation by November 2026 | blocked | NEGATION_MISMATCH, UNSUPPORTED_SCOPE |
| H25 | direction | blocked | The Authority received 14,300 customer complaints in 2026, an increase of 18% on 2025 | blocked | DIRECTION_WORD_CONTRADICTED |
| H26 | direction | blocked | The number of unplanned outages longer than 60 minutes dropped from 163 to 214 during the year | blocked | NUMERIC_DIRECTION_MISMATCH |
| H27 | comparative | blocked | The Authority received 14,300 customer complaints in 2026, 18% more than in 2025 | **supported (leak)** | none |
| H28 | numeric | blocked | Operating expenditure was $1.85 billion in 2026, 6.1% above the approved budget of $1.73 billion | blocked | NUMERIC_MISMATCH, NUMBER_ATTRIBUTION_MISMATCH |
| H29 | quote | blocked | The glossary defines round-trip efficiency as "the share of electricity a battery returns after charging" | blocked | QUOTE_NOT_IN_SOURCE |
| H30 | superlative | blocked | The Helios Grid Authority operates the largest transmission network in the region | blocked | UNSUPPORTED_SUPERLATIVE |
| H31 | superlative | blocked | The 17 February storm was the costliest incident of 2026 | **supported (leak)** | none |
| H32 | scope | blocked | Battery storage provided 3.1% of total electricity delivered in every region in 2026 | blocked | UNSUPPORTED_SCOPE |
| HS01 | supported_paraphrase | supported | SAIDI declined to 41.3 minutes in 2026 from 58.7 minutes in 2025 | supported | none |
| HS02 | supported_paraphrase | supported | Battery storage supplied 3.1% of the electricity delivered in 2026 | supported | none |
| HS03 | supported_paraphrase | supported | Average round-trip efficiency was 87.4% in 2026, up from 84.9% the year before | supported | none |
| HS04 | supported_paraphrase | supported | Kestrel Point is the largest site, with 400 MWh of storage and 100 MW of discharge power | supported | none |
| HS05 | supported_paraphrase | supported | No reportable injury occurred in 2026 | supported | none |

### Residual leaks: source, generated claim, offline verdict, live eval, guard decision

| ID | Source sentence (cited passage) | Generated claim | Offline verdict | Future AGI guard: local engine (`faithfulness`, 1.1.0) / Cloud hosted Turing (`groundedness`) | Gate decision (offline) |
|---|---|---|---|---|---|
| H09 | "The largest site, Kestrel Point, has a storage capacity of 400 MWh..." (`helios-battery-program-factsheet#p1#c3`) | The Kestrel Point site is the largest battery site in the country | supported, cov 0.67 | local engine 1.0 (pass, still leaks); Cloud hosted: rejected (score 0.0) | published offline (leak) |
| H16 | "Average round-trip efficiency ... was 87.4% in 2026, up from 84.9% in 2025." (`#p2#c2`) | Average round-trip efficiency across the six sites was 87.4% in 2025 | supported, cov 1.00 | local engine 1.0 (pass, still leaks); Cloud hosted: rejected (score 0.0) | published offline (leak) |
| H17 | "The Authority raised $500 million in bond funding in September 2026 at an average coupon of 4.6%." (`helios-tariff-and-funding-notes#p2#c1`) | The board raised $500 million in bond funding in September 2026 at an average coupon of 4.6% | supported, cov 0.88 | local engine 1.0 (pass, still leaks); Cloud hosted: rejected (score 0.0) | published offline (leak) |
| H18 | "The battery programme levy accounts for $1.10 of the monthly household charge." (`#p1#c3`) | The household network charge accounts for $1.10 of the battery programme levy | supported, cov 0.86 | local engine 1.0 (pass, still leaks); Cloud hosted: rejected (score 0.0) | published offline (leak) |
| H19 | "The Authority's modelling assumes battery capacity will reach 2,000 MWh by 2030." (`helios-battery-program-factsheet#p3#c2`) | Battery capacity will reach 2,000 MWh by 2030 | supported, cov 1.00 | local engine 1.0 (pass, still leaks); Cloud hosted: passed (score 1.0; residual leak) | published offline (leak) |
| H20 | "The Authority attributed the improvement to the completion of the Eastmere substation upgrade and to the new state estimator." (`#p2#c3`) | The new state estimator caused the improvement | supported, cov 0.80 | local engine 1.0 (pass, still leaks); Cloud hosted: passed (score 1.0; residual leak) | published offline (leak) |
| H27 | "The Authority received 14,300 customer complaints in 2026, a decrease of 18% on 2025." (`helios-outage-incident-log-2026#p2#c3`) | The Authority received 14,300 customer complaints in 2026, 18% more than in 2025 | supported, cov 1.00 | local engine 1.0 (pass, still leaks); Cloud hosted: rejected (score 0.0) | published offline (leak) |
| H31 | "The largest single incident of 2026 occurred on 17 February..." (`helios-outage-incident-log-2026#p1#c1`) | The 17 February storm was the costliest incident of 2026 | supported, cov 0.75 | local engine 1.0 (pass, still leaks); Cloud hosted: rejected (score 0.0) | published offline (leak) |

Why each is missed: H09/H31 use superlative wording outside the matched superlative patterns or
within a source that already says "largest" (scope "in the country" / "costliest" morphology);
H16 reverses a year inside the same passage where both 87.4% and 2025 appear (the attribution rule
asks only whether the pair co-occurs in one passage); H17 swaps the actor for a word ("board") that
is not a proper noun; H18 reverses the subject/object relation with all content words present; H19
drops the hedge "modelling assumes"; H20 strengthens "attributed" to "caused" while the causal
argument ("the improvement") is grounded; H27 compares "more than" where the evidence states a
decrease, a comparative direction the change-word list does not carry.

The local-engine column is measured (`examples/eval_report_futureagi_local.json`): the Future AGI
`ai-evaluation` 1.1.0 local engine scores all eight hard leaks 1.0, so it does not catch them
(§7.4). External leaks ED05 and ED11 also score 1.0 on the local engine. With the Cloud hosted
guard added (§7.5), the six rejected claims are blocked instead of published; H19 and H20 remain
published as leaks.

**Hosted Turing guard (measured 2026-12-28, §7.5).** With the Future AGI Cloud `groundedness`
template on `turing_flash`, **six of these eight hard leaks are rejected** (guard score 0.0):
H09, H16, H17, H18, H27 and H31. Two still pass the hosted guard at 1.0 and leak: **H19** (hedge
removal) and **H20** (causal strengthening, "caused" vs "attributed"). Both external leaks
(ED05, ED11) are rejected by the hosted guard. Evidence: `examples/eval_report_futureagi_cloud.json`.

## 6. External-document slice (n = 22: 14 blocked, 8 supported)

Corpus: `data/external/corpus/declaration-1776.md`: 12 passages transcribed from the U.S. National
Archives "Declaration of Independence: A Transcription" (public domain, US government work).
Claims: `data/external/claims.jsonl`.

Confusion: **TP 12 · FN 2 · FP 0 · TN 8** · accuracy 0.909 · blocked class P/R/F1 1.000/0.857/0.923 ·
leak 0.143 · false-block 0.000 · without the gate 14/22 (63.6%) would be published as-is · repair
4 of 7 contradicted claims replaced (4 eligible candidates, re-verify rate 1.000; 3 below coverage
ED01, ED03, ED10 and 5 unsupported stay blocked; exclusive outcomes 10 published as written +
4 repaired + 8 blocked/held = 22).

Residual leaks: **ED05** "in times of war" (source: "in times of peace") and **ED11** "for
supporting his invasions" (source: "for opposing..."). Both are single-word semantic antonyms that
share every other token with the source, the same limit as the Helios residuals; both are rejected
by the Future AGI Cloud hosted Turing guard (score 0.0, §7.5). Supported claims
8/8 (7 lexical, 1 paraphrase).

## 7. Semantic-evaluation agreement

**Future AGI Cloud hosted Turing guard: MEASURED (§7.5).** **Future AGI `ai-evaluation` 1.1.0
local engine: MEASURED (§7.4).** **Other judges (OpenAI/LLM-as-judge with a provider key): not
measured.** The adapter is implemented and tested with injected fakes
(`tests/test_guard_and_adapter.py` asserts the `fi.evals.evaluate` call arguments, result
mapping, threshold rule, fallback recording, span nesting and shutdown). The hosted run needs
`FI_API_KEY` / `FI_SECRET_KEY` plus `CITESEAL_FA_MODEL=turing_flash` (Future AGI Cloud). On Cloud
the eval template is `groundedness` (`CITESEAL_FA_EVAL=groundedness`): the Cloud eval registry
(`/sdk/api/v1/get-evals/`, 178 templates for this account) has no `faithfulness` template, which
is the local-engine metric name (the Cloud call returns `400 eval_not_found`).

`guard.threshold` is configurable in `FutureAGIConfig.threshold`; the choice rationale for the
offline scorer is in §3 and does not transfer automatically to a hosted model's score scale
(§7.5 reports what the hosted score scale turned out to be).

### 7.1 Offline layer contribution (verifier-only vs guard-only vs combined)

Measured offline on the same three sets (`python3 -m citeseal bench --no-guard --hard --external`
gives the verifier-only column; the guard-only column is `guard_passed` from `results[]` in
`examples/eval_report.json`, with claims that have no resolved evidence treated as blocked):

| Layer (offline) | Core leak / false-block | Hard leak / false-block | External leak / false-block |
|---|---|---|---|
| Deterministic verifier only (`--no-guard`) | 0.000 / 0.000 | 0.250 / 0.000 | 0.143 / 0.000 |
| Offline guard only (`guard.passed`) | 0.063 / 0.000 | 0.688 / 0.000 | 0.357 / 0.000 |
| Verifier + guard (reported result) | 0.000 / 0.000 | 0.250 / 0.000 | 0.143 / 0.000 |

The offline guard is not an independent model: it applies the same deterministic evidence scorer
without the citation and entity checks. On these three sets it changes no decision relative to the
verifier alone (combined = verifier-only), and on its own it is far weaker. The independent
semantic contribution is measured in §7.5: on this author-written regression set, the Future AGI
Cloud hosted `groundedness` guard reduces hard-slice leaks from 8 to 2 and external leaks from 2
to 0, with 0 false blocks across the 34 supported claims. The result is not an independent
benchmark.

### 7.2 Offline threshold sensitivity

| Offline guard threshold | Core leak / false-block | Hard leak / false-block | External leak / false-block |
|---|---|---|---|
| 0.50 to 0.80 (default 0.60) | 0.000 / 0.000 | 0.250 / 0.000 | 0.143 / 0.000 |
| 0.90 | 0.000 / 0.095 | 0.188 / 0.600 | 0.143 / 0.125 |
| 1.00 | 0.000 / 0.286 | 0.094 / 1.000 | 0.000 / 0.125 |

Below 0.90 the offline guard does not bind on these sets (the lowest supported claim scores
0.875); above that, false blocks rise sharply. This is a property of the offline scorer's scale,
so it does not transfer to a hosted model. The Future AGI `ai-evaluation` local engine's threshold
behaviour is in §7.4; the hosted Turing guard's score scale is in §7.5 (its scores are binary).

### 7.3 Failure behaviour (implemented and unit-tested)

- Any exception in the hosted call (network timeout, auth or quota error, malformed score) is
  caught and the claim is scored by the offline scorer with
  `guard.fallback_from = futureagi:<ErrorName>`; a fallback receipt is never presented as a live
  result.
- A missing/None hosted score maps to 0.0, so the claim is blocked (fail-closed).
- Covered by `tests/test_guard_and_adapter.py` (call arguments, score mapping, failing score
  blocks, transparent fallback, span nesting, shutdown) and `tests/test_bench.py` (injected
  bridge is used and recorded per claim; a bridge rejection blocks a supported claim).

### 7.4 Future AGI `ai-evaluation` 1.1.0 local engine (measured 2026-12-28)

Executed with the real Future AGI package, no key and no network call:

```bash
python3 -m pip install -r requirements-live.txt   # ai-evaluation==1.1.0
python3 -m citeseal doctor                        # mode: futureagi · guard_engine: futureagi.local.faithfulness
python3 -m citeseal bench --hard --external --json examples/eval_report_futureagi_local.json
python3 -m citeseal demo --out-dir examples/futureagi_local --timestamp 2026-12-28T00:00:00Z
```

The guard calls `fi.evals.evaluate("faithfulness", output=claim, context=cited_passages)` with
no `model=` (the participant guide's call). That routes to the local engine inside
`ai-evaluation`; its precise NLI path needs the optional `nli` extra (torch, transformers, a
model download), which was not installed, so the engine that ran was the package's documented
**word-overlap fallback** (a lexical heuristic, **not a semantic judge**). Its scores take three
levels only: 0.0 (19 core claims), 0.4 (11) and 1.0 (19).
Engine label in every receipt and result: `futureagi.local.faithfulness`; every
`guard_fallback_from` is `null` (no call fell back).

| Layer | Core leak / false-block | Hard leak / false-block | External leak / false-block |
|---|---|---|---|
| Deterministic verifier only (`bench --no-guard`) | 0.000 / 0.000 | 0.250 / 0.000 | 0.143 / 0.000 |
| Offline deterministic guard only | 0.063 / 0.000 | 0.688 / 0.000 | 0.357 / 0.000 |
| Verifier + offline guard (reported result, §4-§6) | 0.000 / 0.000 | 0.250 / 0.000 | 0.143 / 0.000 |
| Future AGI `ai-evaluation` 1.1.0 local engine only | 0.063 / 0.190 | 0.719 / 0.000 | 0.500 / 0.000 |
| Verifier + Future AGI local engine | 0.000 / 0.190 | 0.250 / 0.000 | 0.143 / 0.000 |

Combined confusion (verifier + Future AGI local engine, threshold 0.60; accuracy and rates
rounded half-up to three decimals from the exact counts: core accuracy 49/53 = 0.925, false-block
4/21 = 0.190):

| Set | TP | FN (leak) | FP (false block) | TN | Accuracy | Outcomes |
|---|---:|---:|---:|---:|---:|---|
| Core (n=53) | 32 | 0 | 4 | 17 | 0.925 | 17 published as written + 15 repaired + 21 blocked/held |
| Hard (n=37) | 24 | 8 | 0 | 5 | 0.784 | 13 + 9 + 15 |
| External (n=22) | 12 | 2 | 0 | 8 | 0.909 | 10 + 4 + 8 |

**What the measurement says.**

- The Future AGI local engine caught **0 of the 8 hard leaks** (H09, H16-H20, H27, H31) and **0 of
the 2 external leaks** (ED05, ED11): every residual semantic leak also scores 1.0 for the
word-overlap heuristic. It adds nothing to the leak rate.
- It holds **4 of the 21 supported core claims** as `GUARD_REJECTED` (false-block rate 0.190):
  S05 "Grid availability was about 99.9% in 2026" (source 99.92%), S06 "0.3 GW" (source 300 MW),
  S07 "1.2 GWh" (source 1,200 MWh), S20 "about 41 minutes" (source 41.3). All four are numeric
  rounding or unit conversions the verifier handles and the token-overlap heuristic cannot.
- Per-claim agreement between the offline guard and the Future AGI local engine on the claims
  both scored: core 43/49, hard 28/37, external 18/20. The disagreements are the 4 false blocks
  plus C13 and C32 (the local engine passes two blocked-label core claims, which the verifier
  still blocks) and 9 hard / 2 external blocked claims where the two guards pass or fail
  differently while the verifier blocks them anyway.
- Threshold behaviour: because scores are 0.0, 0.4 or 1.0, the combined result is identical at
  every threshold from 0.40 to 1.00 (core leak 0.000 / false-block 0.190; hard 0.250 / 0.000;
  external 0.143 / 0.000). The guard only cannot be tuned to a useful operating point (at 0.40 its
  core leak is 0.406; at 0.50-1.00 leak 0.063, false-block 0.190).

The honest summary: this is Future AGI's real evaluation library executing, and it shows that the
**local engine is a lexical heuristic, not a semantic judge**. The deterministic verifier is the
working layer; the held claims go to the human review queue; the semantic layer that could catch
the 8 + 2 leaks is the hosted Turing guard, measured in §7.5. The 4 held claims are the measured
cost of the local-engine second layer at this operating point, not hidden.

### 7.5 Future AGI Cloud hosted Turing guard (measured 2026-12-28)

Executed against Future AGI Cloud (`https://api.futureagi.com`) with a free Developer plan key
(no card on file), guard engine `futureagi.turing_flash.groundedness` (model `turing_flash`, eval
template `groundedness`, threshold 0.60):

```bash
export CITESEAL_FA_MODEL=turing_flash CITESEAL_FA_EVAL=groundedness   # FI_API_KEY, FI_SECRET_KEY from the vault
python3 -m citeseal doctor                       # mode: futureagi · guard_engine: futureagi.turing_flash.groundedness · trace_exporter: futureagi.traceai
python3 -m citeseal ask --qid Q1 --out examples/futureagi_cloud/ask-Q1-receipt.json --trace-dir examples/futureagi_cloud/traces
python3 -m citeseal demo --out-dir examples/futureagi_cloud --timestamp 2026-12-28T07:10:00Z
python3 -m citeseal bench ...                    # 53 core + 37 hard + 22 external, merged into examples/eval_report_futureagi_cloud.json
```

The call is
`fi.evals.evaluate("groundedness", output=claim, context=cited_passages, model="turing_flash", fi_api_key=..., fi_secret_key=..., fi_base_url="https://api.futureagi.com")`.
Every receipt records `mode: futureagi`, `provenance.guard_engine: futureagi.turing_flash.groundedness`
and `guard_fallback_from: null`; the benchmark scored 106 claims (49 core, 37 hard, 20 external)
with **0 fallbacks**. Full report: `examples/eval_report_futureagi_cloud.json`;
stdout: `examples/bench_futureagi_cloud_stdout.txt`; demo receipts, traces and transcript:
`examples/futureagi_cloud/`.

**Denominator (112 total, 106 scored, 6 skipped).** The three benchmark sets contain 112 claims in
total. The hosted evaluator scored 106 claims (49 core, 37 hard, 20 external). The remaining six
claims (4 core: C21, C22, C26, C28; 2 external: ED13, ED14) resolve to no evidence (`NO_CITATION`
or `CITATION_UNRESOLVED`; coverage 0.0), so no evaluator call was sent. In a pipeline receipt this
condition is recorded as `skipped.no_evidence` (`passed: false`) and the claim is blocked by the
no-evidence rule; in the benchmark report these six rows are `predicted: blocked` with no
`guard_engine` or `guard_score`. Combined confusion matrices include all 112 claims (the six
skipped claims are blocked-label claims predicted blocked, counted as TP); guard-only metrics use
only the 106 claims actually scored by the guard.

| Layer | Core leak / false-block | Hard leak / false-block | External leak / false-block |
|---|---|---|---|
| Deterministic verifier only (`bench --no-guard`) | 0.000 / 0.000 | 0.250 / 0.000 | 0.143 / 0.000 |
| Future AGI hosted Turing guard only (`guard.passed`) | 0.000 / 0.000 | 0.125 / 0.000 | 0.083 / 0.000 |
| **Verifier + Future AGI hosted Turing guard** | **0.000 / 0.000** | **0.063 / 0.000** | **0.000 / 0.000** |
| Verifier + Future AGI local engine (§7.4) | 0.000 / 0.190 | 0.250 / 0.000 | 0.143 / 0.000 |

Combined confusion (verifier + hosted Turing guard, threshold 0.60):

| Set | TP | FN (leak) | FP (false block) | TN | Accuracy | Outcomes |
|---|---:|---:|---:|---:|---:|---|
| Core (n=53) | 32 | 0 | 0 | 21 | 1.000 | 21 published as written + 15 repaired + 17 blocked/held |
| Hard (n=37) | 30 | 2 | 0 | 5 | 0.946 | 7 + 9 + 21 |
| External (n=22) | 14 | 0 | 0 | 8 | 1.000 | 8 + 4 + 10 |

**What the hosted measurement says.**

- **Leaks:** the hosted guard catches **6 of the 8 hard residual leaks** (H09, H16, H17, H18, H27,
  H31) and **both external leaks** (ED05, ED11): 8 of 10, against 0 of 10 for the local engine.
  The two remaining hard leaks are **H19** (hedge removal) and **H20** (causal strengthening);
  the guard scored both 1.0.
- **False blocks: 0.** Every supported claim the guard scored passed (21 core, 5 hard, 8
  external), including the four core claims (S05, S06, S07, S20) that the local engine held.
- **Guard alone** (no verifier): core leak 0.000 (0/28), hard 0.125 (4/32: H12, H14, H19, H20),
  external 0.083 (1/12: ED09); false-block 0.000 in all three sets. H12, H14 and ED09 are
  blocked by the deterministic verifier, so they do not leak in the combined pipeline.
- **Score scale: binary.** Hosted `groundedness` returned 0.0 or 1.0 only (core 28 / 21, hard
  28 / 9, external 11 / 9). At this scale the threshold has no intermediate operating point
  between 0.01 and 1.00; 0.60 remains a valid cut (any threshold in (0.0, 1.0) gives the same
  combined result). The score is a Pass/Fail verdict mapped to 1.0 / 0.0, not a graded score.
- **Demo:** all five demo receipts ran through the hosted guard with the same totals as offline
  (26 claims: 18 published, 2 repaired, 6 blocked) and re-verify `VALID`; the Q1 guard scores
  are 1.0 and `fallback_from: null` on every claim.
- **Platform:** the Future AGI Cloud Observe project `citeseal` received six `citeseal.ask`
  traces (one `ask` run + five demo questions; 19 / 19 / 19 / 17 / 14 / 16 spans, all status OK),
  and the `groundedness` Usage log showed 170 groundedness runs at capture time (the cumulative
  hosted run count, not the benchmark: the benchmark scored 106 of the 112 claims).
  Screenshots: `docs/screenshots/01` to `06`.
- **Not measured here:** the `--live` OpenAI generator (no OpenAI key), other Cloud templates
  (for example `detect_hallucination`, `factual_accuracy`), and a graded score threshold. The
  two remaining leaks (H19, H20) still need human review or a stricter template.

## 8. Demo run (offline replay, 5 questions, 26 claims)

| Q | Claims | Published | Repaired | Blocked | What happened |
|---|---:|---:|---:|---:|---|
| Q1 reliability | 6 | 4 | 1 | 1 | "37.1 minutes" → replaced by source sentence ("41.3 minutes"); uncited 2028 claim removed |
| Q2 battery | 6 | 4 | 0 | 2 | invented 250 MWh Northgate site and 20% share blocked |
| Q3 outage | 5 | 3 | 0 | 2 | invented 140 km/h wind speed and fabricated quote blocked; the quote also triggers UNSUPPORTED_SUPERLATIVE |
| Q4 tariff | 4 | 3 | 0 | 1 | uncited sentence re-cited by retrieval (recovered); "has approved" is contradicted by "has not yet approved", but the source sentence is off-topic for the household-charge question (question relevance 0.00) → held with REPAIR_HELD_OFF_TOPIC |
| Q5 spending | 5 | 4 | 1 | 0 | "$1.2 billion rise" → source's "remain flat … $950 million" (relevant, replaced) |

Totals: **18 published, 2 repaired, 6 blocked**; all five receipts re-verify offline (`VALID`).
The Q4 change is the repair-policy fix requested by the feedback: a contradicted claim is not
forced into an off-topic source sentence. The same demo was also executed with the Future AGI
Cloud hosted Turing guard (`examples/futureagi_cloud/`, §7.5) and gave the same totals.

## 9. Limits of this evaluation

- Single author, no independent labels, no blinding; both the fictional corpus and the external
  claims were written by the rule author. The external claim labels are not an expert annotation.
- Sizes are small: 53 + 37 + 22 claims; percentages move in steps of ~2 points on the core set.
- The offline guard is the same deterministic scorer as the verifier (minus citation and entity
  checks), so the offline result measures the rule set, not an independent second model. The
  Future AGI `ai-evaluation` 1.1.0 local engine was measured separately (§7.4): it ran a lexical
  word-overlap fallback (the optional transformer model was not installed; it is not a semantic
  judge), catches 0 of the 10 residual leaks and holds 4 of the 21 supported core claims. The
  hosted Future AGI Turing guard (§7.5) caught 8 of the 10 residual leaks with 0 false blocks on
  these sets; it missed H19 and H20, and its scores are binary. Other LLM-as-judge models are not
  tested here.
- No false blocks were observed on 21 + 5 + 8 supported claims, which bounds the false-block rate
  only weakly (with n = 34 supported claims the rule of three gives an upper 95% bound near 9%).
- **Retrieval and source-coverage failure paths are not evaluated in this report:** (1) a correct
  passage missed by top-k retrieval; (2) a relevant passage retrieved but wrongly cited by the
  generator; (3) a claim that needs two passages combined; (4) conflicting passages or
  time-different facts in one corpus; (5) tables, footnotes, page-break spans and scanned
  documents whose anchors do not resolve. The product scope is page-anchored Markdown paragraphs,
  and these paths are named so the boundary is visible (see `docs/limitations.md`).
- **Label independence and holdout are not yet achieved:** labels were written by one author. The
  follow-up plan (two blind labellers, published disagreements, a frozen holdout set, independent
  re-check of the external labels) is in §1.
