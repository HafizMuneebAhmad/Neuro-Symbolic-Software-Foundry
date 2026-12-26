from dataclasses import dataclass
from uuid import UUID

from foundry.graph.workflow import WorkflowStage
from foundry.memory.vector_adapter import VectorMemoryAdapter
from foundry.memory.vector_math import cosine_of_unit_vectors, unit_vector
from foundry.schemas.failure_pattern import FailurePattern


@dataclass(frozen=True)
class MemoryMatch:
    pattern: FailurePattern
    similarity: float


class FailurePatternRetriever:
    def __init__(self, adapter: VectorMemoryAdapter) -> None:
        self._adapter = adapter

    def search(
        self,
        request_id: UUID,
        query: str,
        *,
        stage: WorkflowStage | None = None,
        top_k: int = 5,
        min_similarity: float = 0.7,
    ) -> list[MemoryMatch]:
        if top_k < 1:
            raise ValueError("top_k must be positive")
        if not 0.0 <= min_similarity <= 1.0:
            raise ValueError("min_similarity must be between 0 and 1")
        if not query.strip():
            raise ValueError("Query text is empty")

        candidates = [
            (pattern, vector)
            for pattern, vector in self._adapter.load(request_id)
            if stage is None or pattern.stage == stage
        ]
        if not candidates:
            return []

        query_vector = unit_vector(self._adapter.embed_query(query))
        matches = []

        for pattern, vector in candidates:
            score = cosine_of_unit_vectors(query_vector, unit_vector(vector))
            if score >= min_similarity:
                matches.append(MemoryMatch(pattern=pattern, similarity=score))

        matches.sort(key=lambda match: (-match.similarity, match.pattern.pattern_id))
        return matches[:top_k]