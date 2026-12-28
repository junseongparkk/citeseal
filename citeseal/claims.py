"""Split a candidate answer into claims with their citation markers and quoted spans."""

from __future__ import annotations

import re

from .models import Claim
from .textutil import CITATION_RE, extract_citations, extract_quoted_spans, split_sentences

_LEADING_CITES = re.compile(
    r"^(?:\s*\[[A-Za-z0-9][A-Za-z0-9._-]*#p\d+#c\d+\])+\s*"
)


def decompose(answer: str) -> list[Claim]:
    """Turn a candidate answer into atomic claims.

    A citation marker placed right after a full stop (``... 2024. [doc#p1#c1] Next ...``) is
    attached back to the sentence it follows. A sentence with no text after removing citation
    markers is attached to the claim before it.
    """
    claims: list[Claim] = []
    for sentence in split_sentences(answer):
        leading = _LEADING_CITES.match(sentence)
        if leading:
            lead_ids = CITATION_RE.findall(leading.group(0))
            if claims:
                claims[-1].cited_ids.extend(lead_ids)
            sentence = sentence[leading.end():]
            if not sentence.strip():
                continue
        clean, cited_ids = extract_citations(sentence)
        if not clean.strip():
            if cited_ids and claims:
                claims[-1].cited_ids.extend(cited_ids)
                claims[-1].raw = claims[-1].raw + " " + sentence
            continue
        claims.append(
            Claim(
                claim_id=f"c{len(claims) + 1}",
                index=len(claims) + 1,
                raw=sentence,
                text=clean.strip(),
                cited_ids=list(cited_ids),
                quoted_spans=extract_quoted_spans(clean),
            )
        )
    return claims


def claim_from_parts(claim_id: str, text: str, cited_ids: list[str], index: int = 0) -> Claim:
    """Build a claim directly from free text (used by the labelled benchmark)."""
    return Claim(
        claim_id=claim_id,
        index=index,
        raw=text + " " + " ".join(f"[{cid}]" for cid in cited_ids),
        text=text.strip(),
        cited_ids=list(cited_ids),
        quoted_spans=extract_quoted_spans(text),
    )
