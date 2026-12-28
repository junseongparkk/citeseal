import unittest

from tests.support import default_corpus, tiny_corpus  # noqa: F401

from citeseal.corpus import Corpus, parse_document
from citeseal.retriever import BM25Retriever


class CorpusTests(unittest.TestCase):
    def test_default_corpus_shape(self):
        corpus = default_corpus()
        stats = corpus.stats()
        self.assertEqual(stats["documents"], 5)
        self.assertEqual(stats["passages"], 36)
        self.assertTrue(stats["digest"].startswith("sha256:"))

    def test_passage_ids_and_pages(self):
        corpus = default_corpus()
        p = corpus.get("helios-reliability-review-2026#p3#c1")
        self.assertIsNotNone(p)
        self.assertEqual(p.page, 3)
        self.assertEqual(p.paragraph, 1)
        self.assertIn("99.92%", p.text)
        self.assertIsNone(corpus.get("helios-reliability-review-2026#p9#c1"))

    def test_tiny_corpus_pages_and_paragraphs(self):
        corpus = tiny_corpus()
        self.assertEqual([p.passage_id for p in corpus.passages],
                         ["tiny#p1#c1", "tiny#p1#c2", "tiny#p2#c1", "tiny#p2#c2"])
        self.assertIn("Orion Bridge", corpus.get("tiny#p1#c1").text)

    def test_digest_changes_with_text(self):
        a = tiny_corpus()
        doc = """---
doc_id: tiny
title: Tiny Test Document
---
<!-- page: 1 -->
The Orion Bridge opened in June 2024 and carries 12,000 vehicles per day.
"""
        b = Corpus(parse_document(doc))
        self.assertNotEqual(a.digest(), b.digest())

    def test_errors(self):
        with self.assertRaises(ValueError):
            parse_document("no front matter here")
        with self.assertRaises(ValueError):
            parse_document("---\ndoc_id: x\ntitle: X\n---\ntext before page marker\n")
        with self.assertRaises(ValueError):
            parse_document("---\ndoc_id: x\ntitle: X\n---\n<!-- page: 1 -->\n")

    def test_duplicate_passage_ids_rejected(self):
        p = default_corpus().passages[0]
        with self.assertRaises(ValueError):
            Corpus([p, p])


class RetrieverTests(unittest.TestCase):
    def test_relevant_passage_ranks_first(self):
        corpus = default_corpus()
        r = BM25Retriever(corpus)
        hits = r.search("battery storage capacity Kestrel Point", top_k=3)
        self.assertTrue(hits)
        self.assertTrue(any("battery" in p.passage_id for p, _ in hits))
        self.assertEqual(hits[0][1], max(s for _, s in hits))

    def test_deterministic_and_bounded(self):
        corpus = default_corpus()
        r = BM25Retriever(corpus)
        a = [p.passage_id for p, _ in r.search("network charge household", top_k=3)]
        b = [p.passage_id for p, _ in r.search("network charge household", top_k=3)]
        self.assertEqual(a, b)
        self.assertLessEqual(len(a), 3)

    def test_empty_query_returns_nothing(self):
        r = BM25Retriever(default_corpus())
        self.assertEqual(r.search("the of and"), [])

    def test_rank_order_non_increasing(self):
        r = BM25Retriever(default_corpus())
        scores = [s for _, s in r.search("outage storm Halden Ridge cost", top_k=5)]
        self.assertEqual(scores, sorted(scores, reverse=True))


if __name__ == "__main__":
    unittest.main()
