import math
from pathlib import Path

import pytest

from app.services.chunker import chunk_contract_text
from app.services.embeddings import LocalHashEmbeddingProvider
from app.services.retrieval import (
    ScoredClause,
    bm25_search,
    cosine_search,
    hybrid_search,
    reciprocal_rank_fusion,
)

SAMPLES = Path(__file__).resolve().parents[1] / "fixtures/synthetic_contracts"


@pytest.mark.parametrize(("sample", "query", "heading"), [
    ("rental_agreement", "lock-in period", "3. Minimum Occupancy and Early Exit"),
    ("job_offer", "competition", "3. Post-Employment Competition Restriction"),
    ("general_agreement", "unlimited liability", "4. Liability and Indemnification"),
])
def test_fixture_rankings(sample, query, heading, monkeypatch):
    def reject_network(*args):
        pytest.fail("Unexpected network access")

    monkeypatch.setattr("socket.socket.connect", reject_network)
    raw = (SAMPLES / f"{sample}_sample.txt").read_text(encoding="utf-8")
    chunks = chunk_contract_text(raw)
    assert bm25_search(query, chunks)[0].clause.heading == heading
    results = hybrid_search(query, chunks, LocalHashEmbeddingProvider(), top_k=2)
    assert len(results) == 2
    first = results[0].clause
    assert first.heading == heading
    assert raw[first.start_offset:first.end_offset] == first.text


def test_hyphenated_keyword():
    chunks = chunk_contract_text("1. Duties\nPrepare reports.\n2. Non-compete\nTerms.")
    assert bm25_search("NON‐COMPETE", chunks)[0].clause.heading == "2. Non-compete"


def test_embedding_batch_is_stable_and_normalized():
    embedder = LocalHashEmbeddingProvider()
    first, empty, second = embedder.embed_texts(["Lease term", "", "LEASE-term"])
    repeated = LocalHashEmbeddingProvider().embed_texts(["lease term"])
    assert first == second == repeated[0]
    assert len(first) == 384
    assert math.hypot(*first) == pytest.approx(1)
    assert empty == [0.0] * 384
    assert len(LocalHashEmbeddingProvider(16).embed_texts(["rent"])[0]) == 16


def test_cosine_normalizes_skips_zero_and_preserves_negative_scores():
    a, b, c, d = chunk_contract_text("First.\n\nSecond.\n\nThird.\n\nFourth.")
    vectors = [(a, [1, 1]), (b, [-2, 0]), (c, [12, 0]), (d, [0, 0])]
    ranked = cosine_search([3, 0], vectors)
    assert [r.clause for r in ranked] == [c, a, b]
    assert [r.score for r in ranked] == pytest.approx([1, 1 / math.sqrt(2), -1])
    assert cosine_search([], vectors) == []
    assert cosine_search([1, 2], []) == []
    with pytest.raises(ValueError, match="dimensions"):
        cosine_search([1], vectors)


def test_rrf_rewards_agreement_and_breaks_ties_in_source_order():
    a, b, c = chunk_contract_text("First.\n\nSecond.\n\nThird.")
    lexical = [ScoredClause(c, 200), ScoredClause(b, 1)]
    dense = [ScoredClause(a, 1), ScoredClause(b, 0.5)]
    fused = reciprocal_rank_fusion(lexical, dense)
    assert [r.clause for r in fused] == [b, a, c]
    assert [r.score for r in fused] == pytest.approx([2 / 62, 1 / 61, 1 / 61])
