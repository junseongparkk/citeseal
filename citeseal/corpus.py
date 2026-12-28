"""Corpus loading: Markdown files with a small front matter and explicit page markers.

File format
-----------
::

    ---
    doc_id: example-doc
    title: Example Document Title
    ---
    <!-- page: 1 -->
    First paragraph of page one.

    Second paragraph of page one.
    <!-- page: 2 -->
    First paragraph of page two.

Each paragraph becomes one :class:`Passage` with a stable id of the form
``<doc_id>#p<page>#c<paragraph>`` (both numbers are 1-based within the document).
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Iterable, Optional

from .models import Passage
from .textutil import normalize_text

_PAGE_RE = re.compile(r"^<!--\s*page:\s*(\d+)\s*-->\s*$")


def _parse_front_matter(lines: list[str]) -> tuple[dict[str, str], list[str]]:
    if not lines or lines[0].strip() != "---":
        raise ValueError("corpus file is missing the front matter block")
    meta: dict[str, str] = {}
    end = None
    for i in range(1, len(lines)):
        line = lines[i].strip()
        if line == "---":
            end = i
            break
        if ":" in line:
            key, value = line.split(":", 1)
            meta[key.strip()] = value.strip()
    if end is None:
        raise ValueError("front matter block is not closed")
    return meta, lines[end + 1:]


def parse_document(text: str, fallback_id: str = "doc") -> list[Passage]:
    """Parse one corpus document into page-anchored passages."""
    lines = text.splitlines()
    meta, body = _parse_front_matter(lines)
    doc_id = meta.get("doc_id", fallback_id).strip()
    title = meta.get("title", doc_id).strip()
    if not doc_id or not title:
        raise ValueError("front matter requires doc_id and title")

    passages: list[Passage] = []
    page: Optional[int] = None
    buffer: list[str] = []

    def flush() -> None:
        if page is None:
            return
        chunk = normalize_text(" ".join(buffer))
        if chunk:
            paragraph = sum(1 for p in passages if p.page == page) + 1
            passages.append(
                Passage(
                    passage_id=f"{doc_id}#p{page}#c{paragraph}",
                    doc_id=doc_id,
                    title=title,
                    page=page,
                    paragraph=paragraph,
                    text=chunk,
                )
            )
        buffer.clear()

    for raw_line in body:
        marker = _PAGE_RE.match(raw_line.strip())
        if marker:
            flush()
            page = int(marker.group(1))
            continue
        if raw_line.strip() == "":
            flush()
            continue
        if page is None:
            raise ValueError(f"{doc_id}: text appears before the first page marker")
        buffer.append(raw_line.strip())
    flush()
    if not passages:
        raise ValueError(f"{doc_id}: no passages found")
    return passages


class Corpus:
    """An immutable, addressable collection of passages."""

    def __init__(self, passages: Iterable[Passage]):
        self.passages: list[Passage] = list(passages)
        self.by_id: dict[str, Passage] = {p.passage_id: p for p in self.passages}
        if len(self.by_id) != len(self.passages):
            raise ValueError("duplicate passage ids in corpus")

    @classmethod
    def from_dir(cls, directory: str | Path) -> "Corpus":
        directory = Path(directory)
        files = sorted(directory.glob("*.md")) + sorted(directory.glob("*.txt"))
        if not files:
            raise FileNotFoundError(f"no corpus files found in {directory}")
        passages: list[Passage] = []
        for path in files:
            passages.extend(parse_document(path.read_text(encoding="utf-8"), fallback_id=path.stem))
        return cls(passages)

    def get(self, passage_id: str) -> Optional[Passage]:
        return self.by_id.get(passage_id)

    def __len__(self) -> int:
        return len(self.passages)

    def __iter__(self):
        return iter(self.passages)

    def digest(self) -> str:
        """Stable content digest over every passage id and its text."""
        payload = sorted([p.passage_id, p.text] for p in self.passages)
        blob = json.dumps(payload, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
        return "sha256:" + hashlib.sha256(blob.encode("utf-8")).hexdigest()

    def document_digests(self) -> dict[str, dict]:
        """Per-document fingerprint (title, pages, passage count, sha256 of its passages)."""
        grouped: dict[str, list] = {}
        for p in self.passages:
            grouped.setdefault(p.doc_id, []).append(p)
        out: dict[str, dict] = {}
        for doc_id, ps in sorted(grouped.items()):
            ordered = sorted(ps, key=lambda x: x.passage_id)
            blob = json.dumps(
                [[p.passage_id, p.text] for p in ordered], ensure_ascii=False, separators=(",", ":")
            )
            out[doc_id] = {
                "title": ordered[0].title,
                "passages": len(ordered),
                "pages": sorted({p.page for p in ordered}),
                "sha256": "sha256:" + hashlib.sha256(blob.encode("utf-8")).hexdigest(),
            }
        return out

    def stats(self) -> dict:
        docs = sorted({p.doc_id for p in self.passages})
        return {"documents": len(docs), "passages": len(self.passages), "digest": self.digest()}


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()
