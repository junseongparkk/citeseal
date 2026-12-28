"""Command-line interface: ``python -m citeseal <command>``."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Optional

from .bench import load_bench, run_ablation, run_bench
from .corpus import Corpus
from .futureagi import FutureAGIBridge, FutureAGIConfig
from .generator import GeneratorError, OpenAIGenerator, ReplayGenerator
from .ledger import seal_key_id, verify_receipt
from .pipeline import CiteSealPipeline, PipelineConfig
from .report import anchor_line, render_report
from .retriever import BM25Retriever

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CORPUS = REPO_ROOT / "data" / "corpus"
DEFAULT_QUESTIONS = REPO_ROOT / "data" / "demo_questions.json"
DEFAULT_BENCH = REPO_ROOT / "data" / "bench" / "claim_bench.jsonl"
DEFAULT_BENCH_HARD = REPO_ROOT / "data" / "bench" / "claim_bench_hard.jsonl"
DEFAULT_EXTERNAL_CORPUS = REPO_ROOT / "data" / "external" / "corpus"
DEFAULT_EXTERNAL_BENCH = REPO_ROOT / "data" / "external" / "claims.jsonl"
DEMO_SEAL_KEY = "demo-seal-key-not-secret"


def _load_corpus(path: Optional[str]) -> Corpus:
    return Corpus.from_dir(path or DEFAULT_CORPUS)


def _warn_if_demo_seal_key(seal_key: Optional[str], receipt: Optional[dict] = None) -> None:
    """Repeat the warning: the bundled demo seal key is an example, never a production key."""
    demo = seal_key == DEMO_SEAL_KEY
    if receipt is not None and (receipt.get("seal") or {}).get("key_id") == seal_key_id(DEMO_SEAL_KEY):
        demo = True
    if demo:
        print("warning: demo-seal-key-not-secret is a public example key for the bundled example only; "
              "never use it to seal a real receipt.", file=sys.stderr)


def _shorten(text: str, limit: int = 160) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _print_receipt_summary(result: dict, verified: dict) -> None:
    receipt = result["receipt"]
    summary = receipt["summary"]
    print()
    print(f"Question: {receipt['question']}")
    guard_engine = (receipt.get("provenance") or {}).get("guard_engine", "")
    print(f"Mode: {receipt['mode']} · guard: {guard_engine} · generator: {result['generator']['source']} · trace exporter: {result['trace']['exporter']}")

    n_verified = sum(1 for e in receipt["answer"] if e["action"] == "published")
    n_repaired = sum(1 for e in receipt["answer"] if e["action"] == "repaired")
    print(f"\nAnswer ({len(receipt['answer'])} of {summary['claims_total']} claims kept: "
          f"{n_verified} verified, {n_repaired} repaired):")
    for entry in receipt["answer"]:
        cites = entry.get("citations") or []
        loc = "; ".join(f"{c['title']}, p.{c['page']} [{c['passage_id']}]" for c in cites)
        tag = "repaired" if entry["action"] == "repaired" else ("recovered citation" if entry.get("recovered") else "verified")
        print(f"  [{entry['index']}] ({tag}) {entry['text']}")
        print(f"       source: {loc}")
        if entry["action"] == "repaired":
            print(f"       model sentence replaced: {_shorten(entry['original_text'])}")
            print(f"       rejected because: {', '.join(entry['codes'])}")
        for c in cites[:1]:
            print(f"       quote: \"{_shorten(c['quote'], 140)}\"")

    if receipt["blocked"]:
        print(f"\nBlocked ({len(receipt['blocked'])}):")
        for entry in receipt["blocked"]:
            print(f"  [{entry['index']}] {', '.join(entry['codes'])}: {_shorten(entry['text'])}")
            for f in entry.get("findings", [])[:2]:
                print(f"       {f['message']}")

    print(f"\nLedger: {len(receipt['ledger'])} entries · head {receipt['head_hash'][:16]}… · receipt_digest {receipt['receipt_digest'][:23]}…")
    print(f"Offline verification: {'VALID' if verified['valid'] else 'INVALID'} "
          f"(ledger {verified['checked']['ledger_entries']}, citations {verified['checked']['citations_checked']})")
    if not verified["valid"]:
        for err in verified["errors"]:
            print(f"  ! {err['code']}: {err['detail']}")
    if result.get("trace_path"):
        print(f"Trace: {result['trace']['spans']} spans → {result['trace_path']}")


def cmd_ask(args: argparse.Namespace) -> int:
    corpus = _load_corpus(args.corpus)
    bridge = FutureAGIBridge(FutureAGIConfig.from_env())
    if args.live:
        generator = OpenAIGenerator()
    else:
        generator = ReplayGenerator(args.questions or DEFAULT_QUESTIONS)
    config = PipelineConfig(top_k=args.top_k, min_support=args.min_support, on_fail=args.on_fail)
    pipeline = CiteSealPipeline(corpus, bridge=bridge, generator=generator, config=config)
    seal_key = os.environ.get("CITESEAL_SEAL_KEY")
    _warn_if_demo_seal_key(seal_key)

    question = args.question
    if not question:
        try:
            item = generator.lookup(q_id=args.qid)
        except GeneratorError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
        question = item["question"]

    try:
        result = pipeline.ask(
            question,
            q_id=args.qid,
            generated_at=args.timestamp,
            seal_key=seal_key,
            trace_path=None,
            instrument_openai=args.live,
        )
    except GeneratorError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    if args.trace_dir:
        trace_dir = Path(args.trace_dir)
        trace_path = trace_dir / f"trace-{result['trace']['trace_id'][:12]}.jsonl"
        pipeline.last_session.export_jsonl(trace_path)
        result["trace_path"] = str(trace_path)

    verified = verify_receipt(result["receipt"], corpus, seal_key=seal_key)
    result["verification"] = verified
    _print_receipt_summary(result, verified)

    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(result["receipt"], ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"Receipt written: {out}")
    return 0 if verified["valid"] else 1


def cmd_verify(args: argparse.Namespace) -> int:
    receipt = json.loads(Path(args.receipt).read_text(encoding="utf-8"))
    corpus = _load_corpus(args.corpus) if not args.no_corpus else None
    seal_key = os.environ.get("CITESEAL_SEAL_KEY")
    _warn_if_demo_seal_key(seal_key, receipt)
    verified = verify_receipt(receipt, corpus, seal_key=seal_key)
    if args.json:
        print(json.dumps(verified, ensure_ascii=False, indent=2))
    else:
        print("VALID" if verified["valid"] else "INVALID")
        print(f"  ledger entries : {verified['checked']['ledger_entries']}")
        print(f"  answer entries : {verified['checked']['answer_entries']}")
        print(f"  blocked entries: {verified['checked']['blocked_entries']}")
        print(f"  citations      : {verified['checked']['citations_checked']}")
        print(f"  corpus checked : {verified['checked']['corpus_checked']}")
        seal = receipt.get("seal")
        if seal:
            print(f"  seal           : hmac-sha256 shared-secret authentication (key_id {seal.get('key_id')}); "
                  f"verification requires the same secret")
        for err in verified["errors"]:
            print(f"  ! {err['code']}: {err['detail']}")
    return 0 if verified["valid"] else 1


def cmd_report(args: argparse.Namespace) -> int:
    """Researcher-facing HTML view of a receipt with citation navigation."""
    receipt = json.loads(Path(args.receipt).read_text(encoding="utf-8"))
    corpus = _load_corpus(args.corpus) if not args.no_corpus else None
    seal_key = os.environ.get("CITESEAL_SEAL_KEY")
    _warn_if_demo_seal_key(seal_key, receipt)
    verified = verify_receipt(receipt, corpus, seal_key=seal_key)
    html_text = render_report(receipt, verified)
    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(html_text, encoding="utf-8")
        print(f"Report written: {out} ({'VALID' if verified['valid'] else 'INVALID'})")
    else:
        print(html_text)
    return 0 if verified["valid"] else 1


def cmd_anchor(args: argparse.Namespace) -> int:
    """Print the compact anchor string (head hash + receipt digest) for out-of-band publication."""
    receipt = json.loads(Path(args.receipt).read_text(encoding="utf-8"))
    print(anchor_line(receipt))
    return 0


def _frac3(numerator: int, denominator: int) -> str:
    """Format an exact count ratio to three decimals (round half up, one rule for every rate)."""
    if not denominator:
        return "0.000"
    scaled = (2 * numerator * 1000 + denominator) // (2 * denominator)
    return f"{scaled // 1000}.{scaled % 1000:03d}"


def _print_bench_report(report: dict, title: str) -> None:
    m = report["metrics"]
    c = report["confusion"]
    tp, fn, fp, tn = c["tp_blocked"], c["fn_leaked"], c["fp_overblocked"], c["tn_supported"]
    n = report["config"]["n"]
    print(f"{title} · n={n} "
          f"(supported={report['config']['supported_label']}, blocked={report['config']['blocked_label']})")
    print(f"decision rule: {report['config']['decision_rule']}")
    print(f"  accuracy             {_frac3(tp + tn, n)}")
    print(f"  blocked class        P={_frac3(tp, tp + fp)}  R={_frac3(tp, tp + fn)}  "
          f"F1={_frac3(2 * tp, 2 * tp + fp + fn)}  (support {m['blocked_class']['support']})")
    print(f"  supported class      P={_frac3(tn, tn + fn)}  R={_frac3(tn, tn + fp)}  "
          f"F1={_frac3(2 * tn, 2 * tn + fn + fp)}  (support {m['supported_class']['support']})")
    print(f"  false block rate     {_frac3(fp, fp + tn)}  = FP/(FP+TN): supported claim wrongly blocked")
    print(f"  leak rate            {_frac3(fn, tp + fn)}  = FN/(TP+FN): blocked claim wrongly published")
    print(f"  confusion: TP={tp} FN={fn} FP={fp} TN={tn}")
    rp = report["repair"]
    oc = report["outcomes"]
    print(f"  repair               {rp['repaired_source_sentence']}/{rp['contradicted_claims']} contradicted claims "
          f"replaced by the source sentence (contradicted {rp['contradicted_claims']} of "
          f"{report['config']['blocked_label']} blocked-label; eligible coverage >= "
          f"{report['config']['repair_min_coverage']:.2f}: {rp['repair_candidates']}; not repaired: "
          f"{rp['contradicted_not_eligible']} below coverage + {rp['candidate_failed_reverify']} failed re-verify; "
          f"re-verify rate {rp['repair_reverify_rate']:.3f})")
    print(f"  outcomes             published as written {oc['published_as_written']} · repaired "
          f"{oc['repaired_from_source']} · blocked/held {oc['blocked_held']} (n={report['config']['n']})")
    print(f"  without the gate, {report['without_guard']['count']} of {report['config']['n']} claims "
          f"({report['without_guard']['hallucinated_share']:.1%}) would be published as-is")
    print("\nby type:")
    for typ, v in report["by_type"].items():
        extra = ""
        if v["leak_rate"] is not None:
            extra = (f"  leak {_frac3(v['fn_leaked'], v['tp_blocked'] + v['fn_leaked'])} "
                     f"({v['fn_leaked']}/{v['tp_blocked'] + v['fn_leaked']})")
        if v["false_block_rate"] is not None:
            extra += f"  false-block {_frac3(v['fp_overblocked'], v['fp_overblocked'] + v['tn_supported'])}"
        print(f"  {typ:<34} {v['correct']}/{v['n']}{extra}")
    print("\nby category:")
    for cat, v in report["by_category"].items():
        print(f"  {cat:<34} {v['correct']}/{v['n']}")
    if report["errors"]:
        print("\nmisclassified:")
        for e in report["errors"]:
            print(f"  {e['id']} [{e['category']}] label={e['label']} predicted={e['predicted']} "
                  f"status={e['status']} codes={e['codes']} score={e['score']} cov={e['coverage']}")
            print(f"      {e['claim']}")


def _print_ablation(ablation: dict) -> None:
    print("\n" + "=" * 78)
    print("Rule-family ablation (verifier only, guard off): what each rule family added")
    print(f"note: {ablation['note']}")
    for st in ablation["stages"]:
        sets = st["sets"]
        parts = []
        for name in ("core", "hard", "external"):
            if name not in sets:
                continue
            conf = sets[name]["confusion"]
            blocked_n = conf["tp_blocked"] + conf["fn_leaked"]
            supported_n = conf["fp_overblocked"] + conf["tn_supported"]
            parts.append(
                f"{name} blocked {conf['tp_blocked']}/{blocked_n} "
                f"(leak {_frac3(conf['fn_leaked'], blocked_n)}, "
                f"false-block {_frac3(conf['fp_overblocked'], supported_n)})"
            )
        six = st.get("original_six")
        six_txt = f" · original six {six['blocked']}/{six['of']} blocked" if six else ""
        print(f"  [{st['stage']}] {st['label']}{six_txt}")
        print("        " + " · ".join(parts))
        if st["disabled_rules"]:
            print("        disabled: " + ", ".join(st["disabled_rules"]))


def cmd_bench(args: argparse.Namespace) -> int:
    corpus = _load_corpus(args.corpus)
    bridge = FutureAGIBridge(FutureAGIConfig.from_env())
    rows = load_bench(args.bench or DEFAULT_BENCH)
    report = run_bench(
        rows,
        corpus,
        min_support=args.min_support,
        threshold=args.threshold,
        include_guard=not args.no_guard,
        bridge=bridge if not args.no_guard else None,
    )
    _print_bench_report(report, "CiteSeal claim benchmark")
    payload: dict = report
    if args.hard:
        hard_rows = load_bench(DEFAULT_BENCH_HARD)
        hard_report = run_bench(hard_rows, corpus, min_support=args.min_support, threshold=args.threshold,
                                include_guard=not args.no_guard, bridge=bridge if not args.no_guard else None)
        print("\n" + "=" * 78 + "\n")
        _print_bench_report(hard_report, "CiteSeal hard adversarial slice")
        payload = {"core": report, "hard": hard_report}
    if args.external:
        ext_corpus = _load_corpus(args.external_corpus or str(DEFAULT_EXTERNAL_CORPUS))
        ext_rows = load_bench(args.external_bench or str(DEFAULT_EXTERNAL_BENCH))
        ext_report = run_bench(ext_rows, ext_corpus, min_support=args.min_support, threshold=args.threshold,
                               include_guard=not args.no_guard, bridge=bridge if not args.no_guard else None)
        print("\n" + "=" * 78 + "\n")
        _print_bench_report(ext_report, "CiteSeal external-document slice (Declaration of Independence, 1776)")
        if isinstance(payload, dict) and "core" in payload:
            payload["external"] = ext_report
        else:
            payload = {"core": report, "external": ext_report}
    if args.ablation:
        ablation_sets = {"core": (rows, corpus)}
        if args.hard:
            ablation_sets["hard"] = (load_bench(DEFAULT_BENCH_HARD), corpus)
        if args.external:
            ablation_sets["external"] = (
                load_bench(args.external_bench or str(DEFAULT_EXTERNAL_BENCH)),
                _load_corpus(args.external_corpus or str(DEFAULT_EXTERNAL_CORPUS)),
            )
        ablation = run_ablation(ablation_sets, min_support=args.min_support, threshold=args.threshold)
        _print_ablation(ablation)
        if isinstance(payload, dict):
            payload["ablation"] = ablation
    if args.json:
        out = Path(args.json)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"\nReport written: {out}")
    return 0


def cmd_demo(args: argparse.Namespace) -> int:
    corpus = _load_corpus(args.corpus)
    bridge = FutureAGIBridge(FutureAGIConfig.from_env())
    generator = ReplayGenerator(args.questions or DEFAULT_QUESTIONS)
    config = PipelineConfig(top_k=args.top_k, min_support=args.min_support, on_fail=args.on_fail)
    pipeline = CiteSealPipeline(corpus, bridge=bridge, generator=generator, config=config)

    out_dir = Path(args.out_dir) if args.out_dir else None
    trace_dir = Path(args.trace_dir) if args.trace_dir else (out_dir / "traces" if out_dir else None)
    if out_dir:
        out_dir.mkdir(parents=True, exist_ok=True)
    timestamp = args.timestamp or "2026-12-27T00:00:00Z"

    print("CiteSeal demo: every sentence needs proof")
    print(f"corpus: {len(corpus)} passages · digest {corpus.digest()[:26]}…")
    print(f"mode: {bridge.mode} · guard threshold {bridge.config.threshold}")
    totals = {"claims_total": 0, "published": 0, "repaired": 0, "blocked": 0}
    seal_key = os.environ.get("CITESEAL_SEAL_KEY")
    _warn_if_demo_seal_key(seal_key)

    for item in generator.list_questions():
        result = pipeline.ask(item["question"], q_id=item["q_id"], generated_at=timestamp, seal_key=seal_key)
        receipt = result["receipt"]
        for k in totals:
            totals[k] += receipt["summary"][k]
        trace_path = None
        if trace_dir is not None:
            trace_path = trace_dir / f"{item['q_id']}-trace.jsonl"
            pipeline.last_session.export_jsonl(trace_path)
            result["trace_path"] = str(trace_path)
        verified = verify_receipt(receipt, corpus, seal_key=seal_key)
        result["verification"] = verified
        _print_receipt_summary(result, verified)
        if out_dir:
            (out_dir / f"{item['q_id']}-receipt.json").write_text(
                json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )
        print("-" * 78)

    print(f"Demo totals: claims={totals['claims_total']} published={totals['published']} "
          f"repaired={totals['repaired']} blocked={totals['blocked']}")
    return 0


def cmd_review(args: argparse.Namespace) -> int:
    """Human review queue: blocked claims with the closest passages to check by hand."""
    receipt = json.loads(Path(args.receipt).read_text(encoding="utf-8"))
    corpus = _load_corpus(args.corpus)
    retriever = BM25Retriever(corpus)
    blocked = receipt.get("blocked", [])
    print(f"Review queue for {args.receipt}: {len(blocked)} blocked claim(s) awaiting a human decision")
    for entry in blocked:
        print(f"\n[{entry['claim_id']}] {entry['text']}")
        print(f"  status: {entry['status']} · codes: {', '.join(entry['codes'])}")
        for finding in entry.get("findings", []):
            print(f"  - {finding['message']}")
        hits = retriever.search(entry["text"], top_k=args.top_k)
        print("  closest passages a human can check:")
        for passage, score in hits:
            print(f"    {passage.passage_id} (score {score:.2f}) p.{passage.page}: {_shorten(passage.text, 120)}")
        if not hits:
            print("    (no passage shares content words with this claim)")
    if not blocked:
        print("Nothing to review: every claim was published, repaired or nothing was blocked.")
    return 0


def cmd_doctor(args: argparse.Namespace) -> int:
    bridge = FutureAGIBridge(FutureAGIConfig.from_env())
    corpus = _load_corpus(args.corpus)
    status = bridge.status()
    print("CiteSeal doctor")
    for key, value in status.items():
        print(f"  {key}: {value}")
    print(f"  corpus: {corpus.stats()}")
    if status["mode"] == "offline":
        print("  note: offline mode: install the Future AGI package (pip install -r requirements-live.txt) "
              "to run the guard through fi.evals.evaluate('faithfulness', output, context) -- the local "
              "engine needs no key; set FI_TRACES_URL to export traceAI spans to a collector.")
    elif status["guard_engine"].startswith("futureagi.local."):
        print("  note: Future AGI ai-evaluation local engine: the guard runs "
              "fi.evals.evaluate('faithfulness', output=claim, context=passage) with no model= inside "
              "the ai-evaluation package (no key, no network call). Hosted Turing is opt-in: set "
              "CITESEAL_FA_MODEL=turing_flash with FI_API_KEY and FI_SECRET_KEY (Future AGI Cloud, or a "
              "self-hosted Enterprise licence).")
    else:
        print("  note: Future AGI hosted Turing engine is active for the guard; a failed call falls back "
              "to the offline scorer and records fallback_from in the receipt.")
    if status["trace_exporter"] == "local.jsonl":
        print("  note: traceAI export is off: set FI_TRACES_URL (self-hosted Future AGI: http://localhost:4318) "
              "to export spans through fi-instrumentation-otel; without it spans stay in the local JSONL trace.")
    else:
        print(f"  note: traceAI exports spans to {status['trace_endpoint']} (project {status['project_name']}, OBSERVE).")
    return 0


def cmd_list(args: argparse.Namespace) -> int:
    corpus = _load_corpus(args.corpus)
    generator = ReplayGenerator(args.questions or DEFAULT_QUESTIONS)
    print(f"Corpus: {corpus.stats()['documents']} documents, {corpus.stats()['passages']} passages")
    for doc_id in sorted({p.doc_id for p in corpus.passages}):
        pages = sorted({p.page for p in corpus.passages if p.doc_id == doc_id})
        print(f"  - {doc_id} (pages {pages[0]}-{pages[-1]})")
    print("\nReplay questions:")
    for q in generator.list_questions():
        print(f"  {q['q_id']}: {q['question']}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="citeseal", description="Claim-verified research answers with hash-chained, independently re-verifiable evidence receipts and an optional shared-secret HMAC authentication seal.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_ask = sub.add_parser("ask", help="answer one question through the verify/guard/seal pipeline")
    p_ask.add_argument("--qid", help="replay question id (Q1..Q5)")
    p_ask.add_argument("--question", help="question text")
    p_ask.add_argument("--live", action="store_true", help="use the OpenAI generator instead of the replay candidate")
    p_ask.add_argument("--corpus", help="corpus directory (default: data/corpus)")
    p_ask.add_argument("--questions", help="replay questions JSON (default: data/demo_questions.json)")
    p_ask.add_argument("--top-k", type=int, default=4)
    p_ask.add_argument("--min-support", type=float, default=0.5)
    p_ask.add_argument("--on-fail", choices=["quote", "block"], default="quote")
    p_ask.add_argument("--timestamp", help="fixed receipt timestamp for reproducible receipts")
    p_ask.add_argument("--out", help="write the receipt JSON to this path")
    p_ask.add_argument("--trace-dir", help="write the span trace JSONL into this directory")
    p_ask.set_defaults(func=cmd_ask)

    p_ver = sub.add_parser("verify", help="re-verify a receipt offline (optional seal = shared-secret HMAC-SHA256; needs CITESEAL_SEAL_KEY; demo-seal-key-not-secret is example-only)")
    p_ver.add_argument("receipt")
    p_ver.add_argument("--corpus", help="corpus directory (default: data/corpus)")
    p_ver.add_argument("--no-corpus", action="store_true", help="verify the hash chain without re-checking quotes against the corpus")
    p_ver.add_argument("--json", action="store_true")
    p_ver.set_defaults(func=cmd_verify)

    p_bench = sub.add_parser("bench", help="run the labelled claim benchmark")
    p_bench.add_argument("--bench", help="benchmark JSONL (default: data/bench/claim_bench.jsonl)")
    p_bench.add_argument("--corpus", help="corpus directory (default: data/corpus)")
    p_bench.add_argument("--min-support", type=float, default=0.5)
    p_bench.add_argument("--threshold", type=float, default=0.6)
    p_bench.add_argument("--no-guard", action="store_true", help="score the verifier only")
    p_bench.add_argument("--hard", action="store_true", help="also run the hard adversarial slice")
    p_bench.add_argument("--external", action="store_true", help="also run the external-document slice")
    p_bench.add_argument("--ablation", action="store_true",
                         help="add the rule-family ablation ladder (verifier only: base -> +direction -> full)")
    p_bench.add_argument("--external-corpus", help="corpus directory for the external slice")
    p_bench.add_argument("--external-bench", help="claims JSONL for the external slice")
    p_bench.add_argument("--json", help="write the full report JSON to this path")
    p_bench.set_defaults(func=cmd_bench)

    p_demo = sub.add_parser("demo", help="run all replay questions with a printed walkthrough")
    p_demo.add_argument("--corpus", help="corpus directory (default: data/corpus)")
    p_demo.add_argument("--questions", help="replay questions JSON")
    p_demo.add_argument("--top-k", type=int, default=4)
    p_demo.add_argument("--min-support", type=float, default=0.5)
    p_demo.add_argument("--on-fail", choices=["quote", "block"], default="quote")
    p_demo.add_argument("--timestamp", default="2026-12-27T00:00:00Z")
    p_demo.add_argument("--out-dir", help="write receipts and traces into this directory")
    p_demo.add_argument("--trace-dir", help="write span traces into this directory")
    p_demo.set_defaults(func=cmd_demo)

    p_rep = sub.add_parser("report", help="write a researcher-facing HTML report for a receipt")
    p_rep.add_argument("receipt")
    p_rep.add_argument("--corpus", help="corpus directory (default: data/corpus)")
    p_rep.add_argument("--no-corpus", action="store_true", help="verify the hash chain without re-checking quotes against the corpus")
    p_rep.add_argument("--out", help="write the HTML report to this path")
    p_rep.set_defaults(func=cmd_report)

    p_anc = sub.add_parser("anchor", help="print the compact anchor string (head hash + receipt digest)")
    p_anc.add_argument("receipt")
    p_anc.set_defaults(func=cmd_anchor)

    p_rev = sub.add_parser("review", help="list blocked claims with the closest passages for human review")
    p_rev.add_argument("receipt")
    p_rev.add_argument("--corpus", help="corpus directory (default: data/corpus)")
    p_rev.add_argument("--top-k", type=int, default=3)
    p_rev.set_defaults(func=cmd_review)

    p_doc = sub.add_parser("doctor", help="show offline/Future AGI mode and installed packages")
    p_doc.add_argument("--corpus", help="corpus directory")
    p_doc.set_defaults(func=cmd_doctor)

    p_list = sub.add_parser("list", help="list corpus documents and replay questions")
    p_list.add_argument("--corpus", help="corpus directory")
    p_list.add_argument("--questions", help="replay questions JSON")
    p_list.set_defaults(func=cmd_list)

    return parser


def main(argv: Optional[list[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except FileNotFoundError as exc:
        print(f"error: file not found: {exc.filename or exc}", file=sys.stderr)
        return 2
    except (json.JSONDecodeError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
