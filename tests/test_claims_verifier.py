import unittest

from tests.support import claim, default_corpus, tiny_corpus  # noqa: F401

from citeseal.claims import decompose
from citeseal.corpus import Corpus, parse_document
from citeseal.textutil import extract_quoted_spans
from citeseal.verifier import (
    CITATION_UNRESOLVED,
    DIRECTION_WORD_CONTRADICTED,
    DIRECTION_WORD_NOT_IN_SOURCE,
    ENTITY_NOT_IN_SOURCE,
    LOW_SUPPORT,
    NEGATION_MISMATCH,
    NO_CITATION,
    NUMERIC_DIRECTION_MISMATCH,
    NUMERIC_MISMATCH,
    NUMBER_ATTRIBUTION_MISMATCH,
    QUOTE_NOT_IN_SOURCE,
    UNSUPPORTED_CAUSE,
    UNSUPPORTED_COMPARISON,
    UNSUPPORTED_SCOPE,
    UNSUPPORTED_SUPERLATIVE,
    WORD_POLARITY_MISMATCH,
    grounding_score,
    verify_claim,
)


class ClaimDecompositionTests(unittest.TestCase):
    def test_decompose_basic(self):
        answer = ("The bridge opened in May 2024 [tiny#p1#c1]. It carries 12,000 vehicles per day [tiny#p1#c1].")
        claims = decompose(answer)
        self.assertEqual([c.claim_id for c in claims], ["c1", "c2"])
        self.assertEqual(claims[0].text, "The bridge opened in May 2024.")
        self.assertEqual(claims[0].cited_ids, ["tiny#p1#c1"])
        self.assertEqual(claims[1].index, 2)

    def test_citation_after_full_stop_attaches_to_previous_sentence(self):
        answer = "The bridge opened in May 2024. [tiny#p1#c1] It carries 12,000 vehicles per day. [tiny#p1#c1]"
        claims = decompose(answer)
        self.assertEqual(len(claims), 2)
        self.assertEqual(claims[0].cited_ids, ["tiny#p1#c1"])
        self.assertEqual(claims[1].cited_ids, ["tiny#p1#c1"])

    def test_quoted_spans_detected(self):
        claims = decompose('The review says the bridge is "the busiest in the country" [tiny#p1#c1].')
        self.assertEqual(claims[0].quoted_spans, ["the busiest in the country"])

    def test_empty_answer(self):
        self.assertEqual(decompose("   "), [])


class VerifierTests(unittest.TestCase):
    def setUp(self):
        self.tiny = tiny_corpus()
        self.corpus = default_corpus()

    def verify(self, text, cites, corpus=None):
        return verify_claim(claim(text, cites), corpus or self.tiny)

    def test_supported_claim(self):
        v = self.verify("The Orion Bridge opened in May 2024 and carries 12,000 vehicles per day", ["tiny#p1#c1"])
        self.assertEqual(v.status, "supported")
        self.assertEqual(v.codes, [])
        self.assertEqual(len(v.citations), 1)
        c = v.citations[0]
        self.assertEqual(c.quote, "The Orion Bridge opened in May 2024 and carries 12,000 vehicles per day.")
        self.assertIn(c.quote, self.tiny.get("tiny#p1#c1").text)
        self.assertEqual(len(c.quote_sha256), 64)
        self.assertGreaterEqual(v.score, 0.75)
        self.assertLessEqual(v.score, 1.0)

    def test_numeric_mismatch(self):
        v = self.verify("The Orion Bridge opened in May 2024 and carries 21,000 vehicles per day", ["tiny#p1#c1"])
        self.assertIn(NUMERIC_MISMATCH, v.codes)
        self.assertEqual(v.status, "contradicted")

    def test_quote_not_in_source(self):
        v = self.verify('The document says the span is "900 metres long"', ["tiny#p1#c2"])
        self.assertIn(QUOTE_NOT_IN_SOURCE, v.codes)
        self.assertEqual(v.status, "contradicted")
        # the fabricated quote is carried back from the source when it *does* exist
        alt = self.verify('The document says the span is "420 metres long"', ["tiny#p1#c2"])
        self.assertEqual(alt.status, "supported")
        self.assertEqual(alt.citations[0].quote, "420 metres long")

    def test_negation_mismatch(self):
        v = self.verify("The bridge has been closed for emergency repairs", ["tiny#p2#c2"])
        self.assertIn(NEGATION_MISMATCH, v.codes)
        self.assertEqual(v.status, "contradicted")
        alt = self.verify("The bridge has not been closed for emergency repairs", ["tiny#p2#c2"])
        self.assertEqual(alt.status, "supported")

    def test_entity_not_in_source(self):
        v = self.verify("The Orion Bridge was designed by Halvorsen Engineering", ["tiny#p1#c1"])
        self.assertIn(ENTITY_NOT_IN_SOURCE, v.codes)
        self.assertEqual(v.status, "unsupported")

    def test_low_support(self):
        v = self.verify("The bridge is the longest suspension bridge in the country", ["tiny#p1#c2"])
        self.assertIn(LOW_SUPPORT, v.codes)
        self.assertEqual(v.status, "unsupported")

    def test_no_citation(self):
        v = self.verify("The Orion Bridge opened in May 2024", [])
        self.assertEqual(v.codes, [NO_CITATION])
        self.assertEqual(v.status, "unsupported")
        self.assertLessEqual(v.score, 0.5)

    def test_citation_unresolved(self):
        v = self.verify("The Orion Bridge opened in May 2024", ["tiny#p9#c1"])
        self.assertEqual(v.codes, [CITATION_UNRESOLVED])
        self.assertEqual(v.status, "unsupported")

    def test_contradicted_takes_precedence(self):
        v = self.verify("The bridge saw 99,000 emergency visits in 2031 by the national authority", ["tiny#p1#c2"])
        self.assertEqual(v.status, "contradicted")

    def test_word_polarity_mismatch(self):
        v = self.verify(
            "The Kestrel Point site has a storage capacity of 400 MWh and can charge at 100 MW for four hours",
            ["helios-battery-program-factsheet#p1#c3"],
            self.corpus,
        )
        self.assertIn(WORD_POLARITY_MISMATCH, v.codes)
        self.assertEqual(v.status, "contradicted")

    def test_numeric_direction_mismatch(self):
        v = self.verify(
            "The number of unplanned outages longer than 60 minutes rose from 163 to 214 during the year",
            ["helios-reliability-review-2026#p2#c2"],
            self.corpus,
        )
        self.assertIn(NUMERIC_DIRECTION_MISMATCH, v.codes)
        self.assertEqual(v.status, "contradicted")

    def test_number_attribution_mismatch(self):
        v = self.verify(
            "Grid availability reached 99.95% in 2026",
            ["helios-reliability-review-2026#p3#c1", "helios-reliability-review-2026#p3#c2"],
            self.corpus,
        )
        self.assertIn(NUMBER_ATTRIBUTION_MISMATCH, v.codes)

    def test_direction_word_not_in_source(self):
        v = self.verify("The programme's costs decreased to $615 million", ["helios-battery-program-factsheet#p2#c1"], self.corpus)
        self.assertIn(DIRECTION_WORD_NOT_IN_SOURCE, v.codes)
        self.assertEqual(v.status, "unsupported")

    def test_unsupported_cause(self):
        v = self.verify(
            "Three of the twelve planned maintenance windows were postponed because of staff shortages",
            ["helios-reliability-review-2026#p3#c3"],
            self.corpus,
        )
        self.assertIn(UNSUPPORTED_CAUSE, v.codes)
        self.assertEqual(v.status, "unsupported")
        ok = self.verify(
            "Three of the twelve planned maintenance windows were postponed because of storm warnings",
            ["helios-reliability-review-2026#p3#c3"],
            self.corpus,
        )
        self.assertEqual(ok.status, "supported")

    def test_unsupported_superlative(self):
        v = self.verify(
            "Battery storage provided 3.1% of total electricity delivered in 2026, the smallest share of any source",
            ["helios-battery-program-factsheet#p3#c1"],
            self.corpus,
        )
        self.assertIn(UNSUPPORTED_SUPERLATIVE, v.codes)
        self.assertEqual(v.status, "unsupported")
        ok = self.verify(
            "Peak demand reached 6,850 MW on 4 August 2026, the highest load ever recorded by the Authority",
            ["helios-reliability-review-2026#p1#c3"],
            self.corpus,
        )
        self.assertEqual(ok.status, "supported")

    def test_unsupported_scope(self):
        v = self.verify(
            "All six battery sites can discharge at a combined 300 MW",
            ["helios-battery-program-factsheet#p1#c2"],
            self.corpus,
        )
        self.assertIn(UNSUPPORTED_SCOPE, v.codes)
        self.assertEqual(v.status, "unsupported")
        ok = self.verify(
            "Six battery sites were operating by November 2026, with 1,200 MWh in total",
            ["helios-battery-program-factsheet#p1#c2"],
            self.corpus,
        )
        self.assertEqual(ok.status, "supported")

    def test_unsupported_comparison(self):
        v = self.verify(
            "Battery storage provided a larger share of electricity than gas in 2026",
            ["helios-battery-program-factsheet#p3#c1"],
            self.corpus,
        )
        self.assertIn(UNSUPPORTED_COMPARISON, v.codes)
        self.assertEqual(v.status, "unsupported")
        ok = self.verify(
            "The Authority received 14,300 customer complaints in 2026, 18% fewer than in 2025",
            ["helios-outage-incident-log-2026#p2#c3"],
            self.corpus,
        )
        self.assertEqual(ok.status, "supported")

    def test_direction_word_contradicted(self):
        doc = """---
doc_id: dir
title: Direction Test
---
<!-- page: 1 -->
The network charge fell by $0.90 in 2026.
"""
        corpus = Corpus(parse_document(doc))
        v = verify_claim(claim("The network charge rose by $0.90 in 2026", ["dir#p1#c1"]), corpus)
        self.assertIn(DIRECTION_WORD_CONTRADICTED, v.codes)
        self.assertEqual(v.status, "contradicted")
        ok = verify_claim(claim("The network charge fell by $0.90 in 2026", ["dir#p1#c1"]), corpus)
        self.assertEqual(ok.status, "supported")

    def test_multiple_citations_produce_one_record_each(self):
        v = self.verify(
            "Grid availability reached 99.92% in 2026, against a 2027 target of 99.95%",
            ["helios-reliability-review-2026#p3#c1", "helios-reliability-review-2026#p3#c2"],
            self.corpus,
        )
        self.assertEqual(v.status, "supported")
        self.assertEqual(len(v.citations), 2)
        self.assertEqual({c.passage_id for c in v.citations},
                         {"helios-reliability-review-2026#p3#c1", "helios-reliability-review-2026#p3#c2"})

    def test_grounding_score_supported_and_bad(self):
        score, reason = grounding_score("The Orion Bridge carries 12,000 vehicles per day", "The Orion Bridge opened in May 2024 and carries 12,000 vehicles per day.")
        self.assertGreaterEqual(score, 0.75)
        self.assertIn("grounded", reason)
        bad_score, bad_reason = grounding_score("The Orion Bridge carries 21,000 vehicles per day", "The Orion Bridge opened in May 2024 and carries 12,000 vehicles per day.")
        self.assertLess(bad_score, 0.6)
        self.assertIn("number", bad_reason)

    def test_quoted_span_helper_is_consistent(self):
        spans = extract_quoted_spans('A "420 metres long" span')
        self.assertEqual(spans, ["420 metres long"])
        v = self.verify('The "420 metres long" span is recorded', ["tiny#p1#c2"])
        self.assertEqual(v.status, "supported")


if __name__ == "__main__":
    unittest.main()
