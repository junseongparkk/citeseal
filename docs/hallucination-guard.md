# How CiteSeal avoids hallucinating

*(submission paragraph: one paragraph, as the participant guide asks)*

CiteSeal is a claim-level trust layer that treats every sentence as a claim that must earn its place.
A deterministic verifier first checks the sentence against the passage it cites: any quoted text
must appear verbatim; every number must exist in the source with the same unit and rounding;
numbers and their adjacent years must sit in the same passage; a from-A-to-B range must keep its
direction; polarity must match the best supporting sentence; change words (rise/fall) must agree;
proper nouns must be grounded; a causal phrase's argument, superlative wording, scope words and
comparisons must be backed by the evidence; and enough of the sentence's content words must be
supported. A faithfulness/grounding guard then scores the claim against the cited passage with Future AGI's
`ai-evaluation` package (`fi.evals.evaluate("faithfulness", output=claim, context=passage)`; the
Future AGI Cloud hosted Turing guard uses the Cloud template `groundedness` with
`model="turing_flash"` and scored 8 of 10 residual leaks with 0 false blocks in the measured run,
`docs/eval-report.md` §7.5; the local engine ran the package's word-overlap fallback because its
optional transformer model was not installed; the built-in deterministic scorer is used when the
package is absent). A claim
is published only when its citation resolves, the deterministic verifier finds no explicit
evidence violation, and the configured faithfulness/grounding guard passes. Quoted text must match the source
verbatim; ordinary paraphrases are checked for evidence support rather than required to be
verbatim. Claims that cannot be supported are repaired only under the documented relevance and
re-verification gates, or held for human review. Contradicted claims are replaced with the
source's own sentence only when that sentence covers the claim, is relevant to the question,
re-verifies and passes the guard; otherwise the claim is held as insufficient evidence.
Unsupported claims are removed and listed with their reason codes for human review. Nothing
leaves the pipeline silently: every verdict, quote, source fingerprint, threshold and hash is
written into a hash-chained, independently re-verifiable evidence receipt with an optional
shared-secret HMAC authentication seal; anyone holding the receipt and the corpus can re-verify
the hash chain, receipt digest, provenance digests, quotes and corpus match offline with
`citeseal verify`, while checking the optional HMAC seal requires the same shared secret
(`key_id` is a public identifier, not a public key, and a key holder can also produce a seal, so
it gives no non-repudiation). The receipt is tamper-evident, not tamper-proof. The measured local
word-overlap fallback is not a semantic judge: it caught 0 of the 8 hard and 0 of the 2 external
residual leaks and held 4 of the 21 supported core claims (false-block 4/21 = 0.190); uncertainty
is held back rather than guessed.
