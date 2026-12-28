import unittest

from tests.support import CiteSealTestCase  # noqa: F401  (sets sys.path)

from citeseal.textutil import (
    best_supporting_sentence,
    content_tokens,
    count_negations,
    coverage,
    entity_grounded,
    extract_citations,
    extract_entities,
    extract_numbers,
    extract_quoted_spans,
    normalize_text,
    numbers_match,
    split_sentences,
    tokens_match,
)
from citeseal.verifier import from_to_direction_conflict, number_attribution_conflicts


def first_number(text):
    return extract_numbers(text)[0]


class TextUtilTests(unittest.TestCase):
    def test_normalize_folds_dashes_and_quotes(self):
        self.assertEqual(normalize_text("A \u2013 B \u2014 C \u201cq\u201d"), 'A - B - C "q"')

    def test_split_sentences_keeps_decimals(self):
        s = split_sentences("Availability reached 99.92% in 2026. The target is 99.95%.")
        self.assertEqual(len(s), 2)
        self.assertIn("99.92%", s[0])

    def test_split_sentences_handles_abbreviations(self):
        s = split_sentences("See the glossary, e.g. SAIDI, for details. It defines the index.")
        self.assertEqual(len(s), 2)

    def test_extract_citations_and_clean_text(self):
        clean, ids = extract_citations("Grid was stable [doc#p3#c1][doc#p3#c2].")
        self.assertEqual(ids, ["doc#p3#c1", "doc#p3#c2"])
        self.assertEqual(clean, "Grid was stable.")

    def test_extract_quoted_spans(self):
        self.assertEqual(extract_quoted_spans('The report says "costs fell by half" here.'), ["costs fell by half"])

    def test_content_tokens_drop_stopwords_and_numbers(self):
        self.assertEqual(content_tokens("The grid delivered 38.6 TWh of electricity in 2026"), ["grid", "delivered", "twh", "electricity"])

    def test_tokens_match_stem_and_prefix(self):
        self.assertTrue(tokens_match("completed", "completion"))
        self.assertTrue(tokens_match("operating", "operation"))
        self.assertFalse(tokens_match("charge", "discharge"))
        self.assertFalse(tokens_match("transmission", "transformer"))

    def test_coverage(self):
        ratio, matched, total = coverage("Grid availability reached 99.92% in 2026", "Grid availability reached 99.92% in 2026.")
        self.assertEqual((matched, total), (3, 3))
        self.assertAlmostEqual(ratio, 1.0)

    def test_best_supporting_sentence(self):
        ev = "First sentence about nothing. Second sentence says the bridge opened in May 2024."
        self.assertIn("bridge opened", best_supporting_sentence("The bridge opened in May 2024", ev))

    def test_extract_numbers_values(self):
        self.assertEqual(first_number("99.92%").kind, "pct")
        self.assertAlmostEqual(first_number("99.92%").value, 99.92)
        self.assertAlmostEqual(first_number("$1.84 billion").value, 1.84e9)
        self.assertEqual(first_number("$1.84 billion").kind, "money")
        self.assertAlmostEqual(first_number("1,200 MWh").value, 1200e6)
        self.assertEqual(first_number("1,200 MWh").kind, "energy")
        self.assertAlmostEqual(first_number("300 MW").value, 300e6)
        self.assertEqual(first_number("300 MW").kind, "power")
        self.assertAlmostEqual(first_number("four hours").value, 240.0)
        self.assertEqual(first_number("four hours").kind, "time")

    def test_numbers_match_rounding(self):
        self.assertTrue(numbers_match(first_number("99.9%"), first_number("99.92%")))
        self.assertFalse(numbers_match(first_number("99.29%"), first_number("99.92%")))
        self.assertTrue(numbers_match(first_number("41 minutes"), first_number("41.3 minutes")))
        self.assertFalse(numbers_match(first_number("37.1 minutes"), first_number("41.3 minutes")))

    def test_numbers_match_unit_conversion(self):
        self.assertTrue(numbers_match(first_number("0.3 GW"), first_number("300 MW")))
        self.assertTrue(numbers_match(first_number("1.2 GWh"), first_number("1,200 MWh")))
        self.assertTrue(numbers_match(first_number("$1,840 million"), first_number("$1.84 billion")))
        self.assertFalse(numbers_match(first_number("300 MWh"), first_number("300 MW")))

    def test_count_negations(self):
        self.assertEqual(count_negations("The board has not yet approved the plan"), 1)
        self.assertEqual(count_negations("The board approved the plan"), 0)

    def test_extract_entities(self):
        ents = extract_entities("The Northgate substation upgrade was completed in 2026, according to the review")
        self.assertIn("Northgate", ents)
        self.assertNotIn("The", ents)
        ents2 = extract_entities("SAIDI fell to 41.3 minutes per customer")
        self.assertIn("SAIDI", ents2)
        ents3 = extract_entities("The six battery sites can discharge at a combined 0.3 GW")
        self.assertNotIn("GW", ents3)

    def test_entity_grounded(self):
        self.assertTrue(entity_grounded("Kestrel", "the site kestrel point has capacity"))
        self.assertFalse(entity_grounded("Northgate", "the eastmere substation upgrade"))
        self.assertTrue(entity_grounded("Authority's", "the authority network charge"))
        self.assertTrue(entity_grounded("Authority", "the authority's network charge"))

    def test_from_to_direction_conflict(self):
        evidence = "The number of outages dropped from 214 to 163 during the year."
        self.assertFalse(from_to_direction_conflict("Outages dropped from 214 to 163", evidence))
        self.assertTrue(from_to_direction_conflict("Outages rose from 163 to 214", evidence))

    def test_number_attribution_conflicts(self):
        p1 = "Grid availability reached 99.92% in 2026."
        p2 = "The Authority's target for 2027 is 99.95% availability."
        self.assertEqual(number_attribution_conflicts("Grid availability reached 99.92% in 2026", [p1, p2]), [])
        self.assertEqual(number_attribution_conflicts("Grid availability reached 99.95% in 2026", [p1, p2]),
                         ["99.95% / 2026"])


if __name__ == "__main__":
    unittest.main()
