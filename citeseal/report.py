"""Researcher-facing HTML view of one evidence receipt (self-contained, no external assets).

The page turns a receipt into something a reader can scan: every published sentence is marked
verified or repaired, every repaired sentence shows the rejected model sentence and the source
sentence it was replaced with, every blocked sentence shows its reason codes, and every citation
shows the passage id, document, page, paragraph and verbatim quote so a reader can follow it back
to the source. Verification state and the receipt's anchor line are printed at the top.
"""

from __future__ import annotations

import html
from typing import Any


def _esc(value: Any) -> str:
    return html.escape(str(value if value is not None else ""), quote=True)


def anchor_line(receipt: dict) -> str:
    """Compact, copyable anchor string for out-of-band publication of a receipt."""
    return (
        f"citeseal-anchor/1 | q_id={receipt.get('q_id') or '-'} | "
        f"head_hash={receipt.get('head_hash', '')} | receipt_digest={receipt.get('receipt_digest', '')} | "
        f"generated_at={receipt.get('generated_at', '')}"
    )


def _citation_block(cit: dict, anchor_id: str = "") -> str:
    locator = f"{_esc(cit.get('title'))}, p.{_esc(cit.get('page'))}, para.{_esc(cit.get('paragraph'))}"
    id_attr = f" id=\"{_esc(anchor_id)}\"" if anchor_id else ""
    return (
        f"<div class=\"cite\"{id_attr}>"
        f"<div class=\"locator\">{locator} <span class=\"pid\">[{_esc(cit.get('passage_id'))}]</span></div>"
        f"<blockquote>{_esc(cit.get('quote'))}</blockquote>"
        f"<div class=\"hash\">quote sha256: {_esc(str(cit.get('quote_sha256', ''))[:16])}…</div>"
        "</div>"
    )


def render_report(receipt: dict, verified: dict | None = None) -> str:
    summary = receipt.get("summary") or {}
    valid = bool(verified and verified.get("valid"))
    prov = receipt.get("provenance") or {}
    errors = (verified or {}).get("errors") or []

    parts: list[str] = []
    parts.append("<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\">")
    parts.append(f"<title>CiteSeal report: {_esc(receipt.get('q_id') or '')}</title>")
    parts.append(
        "<style>"
        "body{font-family:-apple-system,Segoe UI,Helvetica,Arial,sans-serif;max-width:980px;margin:28px auto;"
        "padding:0 18px;color:#16181d;line-height:1.45}"
        "h1{font-size:22px;margin:0 0 4px}h2{font-size:16px;margin:26px 0 8px;border-bottom:1px solid #d9dce3;padding-bottom:3px}"
        ".meta{color:#5a5f6b;font-size:13px}.badge{display:inline-block;padding:1px 7px;border-radius:3px;font-size:12px;"
        "font-weight:600;color:#fff}.verified{background:#1f7a3d}.repaired{background:#b26a00}.blocked{background:#b3261e}"
        ".valid{background:#1f7a3d}.invalid{background:#b3261e}"
        ".claim{border:1px solid #d9dce3;border-radius:5px;padding:10px 12px;margin:9px 0}"
        ".claim p{margin:6px 0}.rejected{color:#8a1c14;text-decoration:line-through}"
        ".codes{font-family:ui-monospace,Menlo,Consolas,monospace;font-size:12px;color:#5a5f6b}"
        ".cite{border-left:3px solid #e8552b;padding:2px 10px;margin:7px 0;background:#f7f7f9}"
        "blockquote{margin:3px 0;font-style:italic}.hash{font-size:11px;color:#7a808c}"
        ".anchor{font-family:ui-monospace,Menlo,Consolas,monospace;font-size:12px;background:#f4f5f7;padding:8px;"
        "border:1px solid #d9dce3;word-break:break-all}"
        "table{border-collapse:collapse;font-size:13px}td,th{border:1px solid #d9dce3;padding:3px 7px;text-align:left}"
        "</style></head><body>"
    )
    parts.append("<h1>CiteSeal evidence report</h1>")
    parts.append(
        f"<div class=\"meta\">{_esc(receipt.get('question'))}<br>"
        f"q_id {_esc(receipt.get('q_id') or '-')} · generated {_esc(receipt.get('generated_at'))} · "
        f"mode {_esc(receipt.get('mode'))} · "
        f"claims {summary.get('claims_total', 0)} = published {summary.get('published', 0)} + "
        f"repaired {summary.get('repaired', 0)} + blocked {summary.get('blocked', 0)}</div>"
    )
    status_text = "VALID" if valid else ("INVALID" if verified is not None else "NOT VERIFIED")
    status_cls = "valid" if valid else "invalid"
    parts.append(f"<p>Offline verification: <span class=\"badge {status_cls}\">{status_text}</span></p>")
    for err in errors:
        parts.append(f"<div class=\"codes\">! {_esc(err.get('code'))}: {_esc(err.get('detail'))}</div>")

    parts.append("<h2>Answer: sentence by sentence</h2>")
    if not receipt.get("answer"):
        parts.append("<p class=\"meta\">No sentence was published.</p>")
    for entry in receipt.get("answer", []):
        action = entry.get("action")
        if action == "repaired":
            badge = "<span class=\"badge repaired\">repaired from source</span>"
        elif entry.get("recovered"):
            badge = "<span class=\"badge verified\">verified · citation recovered</span>"
        else:
            badge = "<span class=\"badge verified\">verified</span>"
        parts.append(f"<div class=\"claim\"><div>{badge} <span class=\"meta\">claim {_esc(entry.get('claim_id'))}</span></div>")
        parts.append(f"<p>{_esc(entry.get('text'))}</p>")
        cites = entry.get("citations", []) or []
        if cites:
            links = " ".join(
                f"<a href=\"#cite-{_esc(entry.get('claim_id'))}-{i}\">{_esc(c.get('passage_id'))}</a>"
                for i, c in enumerate(cites)
            )
            parts.append(f"<div class=\"meta\">source: {links}</div>")
        rep = entry.get("repair") or {}
        if action == "repaired":
            parts.append(
                f"<p class=\"meta\">model sentence rejected: <span class=\"rejected\">{_esc(entry.get('original_text'))}</span></p>"
                f"<div class=\"codes\">codes: {_esc(', '.join(entry.get('codes', [])))} · "
                f"re-verified: {_esc(rep.get('reverified_status', ''))} · "
                f"guard passed: {_esc(rep.get('guard_passed'))} · "
                f"question relevance {_esc(rep.get('question_relevance'))} "
                f"(threshold {_esc(rep.get('question_relevance_threshold'))})</div>"
            )
        for i, cit in enumerate(cites):
            parts.append(_citation_block(cit, f"cite-{entry.get('claim_id')}-{i}"))
        parts.append("</div>")

    parts.append("<h2>Blocked: held for human review</h2>")
    if not receipt.get("blocked"):
        parts.append("<p class=\"meta\">Nothing was blocked.</p>")
    for entry in receipt.get("blocked", []):
        parts.append("<div class=\"claim\">")
        parts.append(
            f"<div><span class=\"badge blocked\">blocked</span> <span class=\"meta\">claim {_esc(entry.get('claim_id'))} · "
            f"status {_esc(entry.get('status'))}</span></div>"
        )
        parts.append(f"<p>{_esc(entry.get('text'))}</p>")
        parts.append(f"<div class=\"codes\">codes: {_esc(', '.join(entry.get('codes', [])))}</div>")
        for finding in entry.get("findings", []) or []:
            parts.append(f"<div class=\"meta\">- {_esc(finding.get('message'))}</div>")
        for i, cit in enumerate(entry.get("citations", []) or []):
            parts.append(_citation_block(cit, f"cite-{entry.get('claim_id')}-{i}"))
        parts.append("</div>")

    parts.append("<h2>Receipt provenance and trust anchor</h2>")
    parts.append(f"<div class=\"anchor\">{_esc(anchor_line(receipt))}</div>")
    parts.append(
        "<table><tr><th>field</th><th>value</th></tr>"
        f"<tr><td>schema</td><td>{_esc(receipt.get('schema'))}</td></tr>"
        f"<tr><td>corpus_digest</td><td>{_esc(receipt.get('corpus_digest'))}</td></tr>"
        f"<tr><td>verifier_ruleset</td><td>{_esc(prov.get('verifier_ruleset', ''))}</td></tr>"
        f"<tr><td>min_support / guard_threshold</td><td>{_esc(prov.get('min_support', ''))} / {_esc(prov.get('guard_threshold', ''))}</td></tr>"
        f"<tr><td>guard_engine</td><td>{_esc(prov.get('guard_engine', ''))}</td></tr>"
        f"<tr><td>generator</td><td>{_esc((prov.get('generator') or {}).get('source', ''))}</td></tr>"
        f"<tr><td>input_sha256</td><td>{_esc(prov.get('input_sha256', ''))}</td></tr>"
        f"<tr><td>output_sha256</td><td>{_esc(prov.get('output_sha256', ''))}</td></tr>"
        f"<tr><td>seal</td><td>{_esc((receipt.get('seal') or {}).get('alg', 'none'))} "
        f"key_id {_esc((receipt.get('seal') or {}).get('key_id', '-'))}</td></tr>"
        "</table>"
    )
    docs = prov.get("documents") or {}
    if docs:
        parts.append("<h2>Source documents (fingerprints)</h2><table><tr><th>doc_id</th><th>title</th><th>pages</th><th>passages</th><th>sha256</th></tr>")
        for doc_id, info in docs.items():
            parts.append(
                f"<tr><td>{_esc(doc_id)}</td><td>{_esc(info.get('title'))}</td>"
                f"<td>{_esc(info.get('pages'))}</td><td>{_esc(info.get('passages'))}</td>"
                f"<td>{_esc(str(info.get('sha256', ''))[:24])}…</td></tr>"
            )
        parts.append("</table>")
    parts.append("</body></html>")
    return "".join(parts)
