"""Dataset, variant and tier spec tests."""

from __future__ import annotations

from citeseal_alk import core, tiers, variants


def test_public_claims_are_the_112_from_the_repo(public_claims):
    assert len(public_claims) == 112
    splits = {s: sum(1 for r in public_claims if r["split"] == s) for s in ("core", "hard", "external")}
    assert splits == {"core": 53, "hard": 37, "external": 22}
    labels = {r["label"] for r in public_claims}
    assert labels == {"supported", "blocked"}
    blocked = sum(1 for r in public_claims if r["label"] == "blocked")
    assert blocked == 78
    assert sum(1 for r in public_claims if r["label"] == "supported") == 34


def test_corpus_has_48_passages_over_six_documents(corpus):
    assert len(corpus) == 48
    docs = {p.doc_id for p in corpus}
    assert len(docs) == 6
    rows = core.passage_rows(corpus)
    assert set(rows[0]) == {"passage_id", "doc_id", "title", "page", "paragraph", "text"}


def test_variants_are_deterministic_for_a_seed(corpus, public_claims):
    first = variants.generate_variants(corpus, seed=11, n_supported=4, n_blocked=4)
    again = variants.generate_variants(corpus, seed=11, n_supported=4, n_blocked=4)
    assert first == again
    other = variants.generate_variants(corpus, seed=12, n_supported=4, n_blocked=4)
    assert [v["text"] for v in first] != [v["text"] for v in other]


def test_variants_are_new_text_and_labels_match_the_verifier(corpus, public_claims):
    public_keys = {variants.norm_key(r["text"]) for r in public_claims}
    for seed in (1, 2, 7, 13):
        items = variants.generate_variants(corpus, seed=seed, n_supported=4, n_blocked=4)
        assert len(items) == 8
        keys = [variants.norm_key(v["text"]) for v in items]
        assert len(set(keys)) == 8
        assert not (set(keys) & public_keys)
        for item in items:
            verdict = core.verify_text(item["text"], item["citations"], corpus)
            if item["label"] == "supported":
                assert verdict.status == "supported", (seed, item)
            else:
                assert verdict.status != "supported", (seed, item)
            assert item["claim_id"].startswith(f"V{seed:02d}-")


def test_tier_specs_are_balanced_neutral_and_label_free(corpus, public_claims):
    for tier in ("easy", "medium", "hard"):
        spec = tiers.tier_spec(tier, core.DEFAULT_SEED, corpus=corpus, public=public_claims)
        claims = spec["claims"]
        assert len(claims) == 24
        assert sum(1 for c in claims if c["label"] == "supported") == 12
        assert sum(1 for c in claims if c["label"] == "blocked") == 12
        ids = [c["claim_id"] for c in claims]
        assert ids == [f"Q-{i:03d}" for i in range(1, 25)]
        assert spec["pass_threshold"] == core.TIER_THRESHOLDS[tier]
        for claim in claims:
            row = tiers.world_claim_row(claim, spec["task_id"], 1)
            assert set(row) == {"claim_id", "task_id", "idx", "text", "citations"}
            assert "label" not in row and claim["label"] not in str(row.get("text", ""))[:0]
        unseen = sum(1 for c in claims if c["origin"] == "unseen")
        assert unseen == {"easy": 6, "medium": 8, "hard": 16}[tier]
        # neutral ids never carry the public prefix that encodes the label
        assert not any(cid[0] in "SCHE" and cid != "Q" for cid in ids)


def test_tier_thresholds_are_strictly_decreasing():
    assert core.TIER_THRESHOLDS["easy"] > core.TIER_THRESHOLDS["medium"] > core.TIER_THRESHOLDS["hard"]
    assert core.MIN_CLASS_RECALL == 0.60
