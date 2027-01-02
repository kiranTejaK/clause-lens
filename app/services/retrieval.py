"""Single-document clause retrieval. Equal scores follow source order."""

import math
from collections import Counter
from dataclasses import dataclass

from app.schemas.contract import ClauseChunk
from app.services.embeddings import EmbeddingProvider, tokenize


@dataclass(frozen=True)
class ScoredClause:
    clause: ClauseChunk
    score: float


def _rank(results: list[ScoredClause], top_k: int) -> list[ScoredClause]:
    return sorted(results, key=lambda r: (-r.score, r.clause.clause_index))[:top_k]


def bm25_search(
    query: str, chunks: list[ClauseChunk], top_k: int = 5,
) -> list[ScoredClause]:
    terms = sorted(set(tokenize(query)))
    if not terms or not chunks or top_k <= 0:
        return []
    counts = [Counter(tokenize(chunk.text)) for chunk in chunks]
    lengths = [count.total() for count in counts]
    average = sum(lengths) / len(chunks)
    if not average:
        return []
    idf = {}
    for term in terms:
        frequency = sum(term in count for count in counts)
        idf[term] = math.log1p((len(chunks) - frequency + 0.5) / (frequency + 0.5))

    results = []
    k1, b = 1.2, 0.75
    for chunk, count, length in zip(chunks, counts, lengths):
        penalty = k1 * (1 - b + b * length / average)
        score = sum(
            idf[t] * count[t] * (k1 + 1) / (count[t] + penalty)
            for t in terms if t in count
        )
        if score:
            results.append(ScoredClause(chunk, score))
    return _rank(results, top_k)


def cosine_search(
    query_vector: list[float], chunk_vectors: list[tuple[ClauseChunk, list[float]]],
    top_k: int = 5,
) -> list[ScoredClause]:
    query_norm = math.hypot(*query_vector)
    if not query_norm or top_k <= 0:
        return []
    if not math.isfinite(query_norm):
        raise ValueError("Expected a finite query vector.")
    unit_query = [v / query_norm for v in query_vector]
    results = []
    for chunk, vector in chunk_vectors:
        if len(vector) != len(query_vector):
            raise ValueError("Embedding dimensions must match.")
        norm = math.hypot(*vector)
        if not math.isfinite(norm):
            raise ValueError("Expected a finite clause vector.")
        if norm:
            score = sum(q * (v / norm) for q, v in zip(unit_query, vector))
            results.append(ScoredClause(chunk, max(-1.0, min(1.0, score))))
    return _rank(results, top_k)


def reciprocal_rank_fusion(
    bm25_results: list[ScoredClause], dense_results: list[ScoredClause],
    k: int = 60, top_k: int = 5,
) -> list[ScoredClause]:
    if k < 0:
        raise ValueError("RRF offset must be nonnegative.")
    if top_k <= 0:
        return []
    clauses = {}
    scores = Counter()
    for ranking in (bm25_results, dense_results):
        seen = set()
        for rank, result in enumerate(ranking, start=1):
            index = result.clause.clause_index
            if index not in seen:
                seen.add(index)
                clauses[index] = result.clause
                scores[index] += 1 / (k + rank)
    return _rank([ScoredClause(clauses[i], s) for i, s in scores.items()], top_k)


def hybrid_search(
    query: str, chunks: list[ClauseChunk], embedder: EmbeddingProvider, top_k: int = 5,
) -> list[ScoredClause]:
    if not query.strip() or not chunks or top_k <= 0:
        return []
    query_vector, *vectors = embedder.embed_texts([query, *(c.text for c in chunks)])
    candidates = list(zip(chunks, vectors, strict=True))
    lexical = bm25_search(query, chunks, len(chunks))
    dense = cosine_search(query_vector, candidates, len(chunks))
    return reciprocal_rank_fusion(lexical, dense, top_k=top_k)
