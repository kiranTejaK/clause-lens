"""Offline feature hashing and the batch interface for embedding providers."""

import hashlib
import math
import re
import unicodedata
from itertools import chain, pairwise
from typing import Protocol


def tokenize(text: str) -> list[str]:
    return re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", text).casefold())


class EmbeddingProvider(Protocol):
    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """Return one same-dimensional vector per input, in input order."""
        ...


class LocalHashEmbeddingProvider:
    def __init__(self, dim: int = 384) -> None:
        if dim < 1:
            raise ValueError("Embedding dimension must be positive.")
        self.dim = dim

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        return [self._embed(text) for text in texts]

    def _embed(self, text: str) -> list[float]:
        tokens = tokenize(text)
        bigrams = (" ".join(pair) for pair in pairwise(tokens))
        vector = [0.0] * self.dim
        for feature in chain(tokens, bigrams):
            digest = hashlib.blake2b(feature.encode(), digest_size=8).digest()
            bucket = int.from_bytes(digest, "big")
            vector[(bucket >> 1) % self.dim] += 1 if bucket & 1 else -1
        norm = math.hypot(*vector)
        return [value / norm for value in vector] if norm else vector
