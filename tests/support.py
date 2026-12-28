"""Shared helpers for the CiteSeal test suite."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from citeseal.claims import claim_from_parts  # noqa: E402
from citeseal.corpus import Corpus, parse_document  # noqa: E402

DEFAULT_CORPUS_DIR = REPO_ROOT / "data" / "corpus"
DEFAULT_QUESTIONS = REPO_ROOT / "data" / "demo_questions.json"
DEFAULT_BENCH = REPO_ROOT / "data" / "bench" / "claim_bench.jsonl"
DEFAULT_BENCH_HARD = REPO_ROOT / "data" / "bench" / "claim_bench_hard.jsonl"

_CORPUS_CACHE: Corpus | None = None


def default_corpus() -> Corpus:
    global _CORPUS_CACHE
    if _CORPUS_CACHE is None:
        _CORPUS_CACHE = Corpus.from_dir(DEFAULT_CORPUS_DIR)
    return _CORPUS_CACHE


def tiny_corpus() -> Corpus:
    doc = """---
doc_id: tiny
title: Tiny Test Document
---
<!-- page: 1 -->
The Orion Bridge opened in May 2024 and carries 12,000 vehicles per day.

Its main span is 420 metres long.

<!-- page: 2 -->
Maintenance costs were $3.4 million in 2025, down 12% from 2024.

The bridge has not been closed for emergency repairs.
"""
    return Corpus(parse_document(doc))


def claim(text: str, citations: list[str], claim_id: str = "t1"):
    return claim_from_parts(claim_id, text, citations)


class CiteSealTestCase(unittest.TestCase):
    corpus = None

    @classmethod
    def setUpClass(cls) -> None:
        cls.corpus = default_corpus()
