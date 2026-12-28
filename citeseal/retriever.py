"""A small deterministic BM25 retriever (standard library only)."""

from __future__ import annotations

import math
from collections import Counter
from typing import Optional

from .corpus import Corpus
from .models import Passage
from .textutil import content_tokens


class BM25Retriever:
    """Okapi BM25 over passage content tokens with deterministic tie-breaking."""

    def __init__(self, corpus: Corpus, k1: float = 1.5, b: float = 0.75):
        self.corpus = corpus
        self.k1 = k1
        self.b = b
        self._doc_tokens: list[list[str]] = [content_tokens(p.text) for p in corpus.passages]
        self._doc_freqs: list[Counter] = [Counter(toks) for toks in self._doc_tokens]
        self._doc_lens = [len(toks) for toks in self._doc_tokens]
        self._avg_len = (sum(self._doc_lens) / len(self._doc_lens)) if self._doc_lens else 0.0
        self._df: Counter = Counter()
        for toks in self._doc_tokens:
            for term in set(toks):
                self._df[term] += 1
        self._n = len(self._doc_tokens)

    def _idf(self, term: str) -> float:
        df = self._df.get(term, 0)
        return math.log(1.0 + (self._n - df + 0.5) / (df + 0.5))

    def score(self, query: str, passage_index: int) -> float:
        q_terms = content_tokens(query)
        if not q_terms:
            return 0.0
        q_counts = Counter(q_terms)
        freqs = self._doc_freqs[passage_index]
        dl = self._doc_lens[passage_index] or 1
        total = 0.0
        for term, qtf in q_counts.items():
            tf = freqs.get(term, 0)
            if tf == 0:
                continue
            denom = tf + self.k1 * (1 - self.b + self.b * dl / (self._avg_len or 1.0))
            total += qtf * self._idf(term) * (tf * (self.k1 + 1)) / denom
        return total

    def search(self, query: str, top_k: int = 4) -> list[tuple[Passage, float]]:
        scored = []
        for i, passage in enumerate(self.corpus.passages):
            s = self.score(query, i)
            if s > 0:
                scored.append((passage, s))
        scored.sort(key=lambda item: (-item[1], item[0].passage_id))
        return scored[:top_k]

    def best_passage_for(self, text: str, top_k: int = 5) -> Optional[tuple[Passage, float]]:
        hits = self.search(text, top_k=top_k)
        return hits[0] if hits else None
