from math import isclose
from uuid import UUID

from foundry.memory.vector_adapter import VectorMemoryAdapter
from foundry.memory.vector_math import cosine_of_unit_vectors, unit_vector
from foundry.schemas.failure_pattern import FailurePattern


class FailurePatternClusterer:
    def __init__(
        self,
        adapter: VectorMemoryAdapter,
        *,
        min_similarity: float = 0.85,
    ) -> None:
        if not 0.0 <= min_similarity <= 1.0:
            raise ValueError("min_similarity must be between 0 and 1")

        self._adapter = adapter
        self._threshold = min_similarity

    def cluster(self, request_id: UUID) -> list[list[FailurePattern]]:
        rows = sorted(
            self._adapter.load(request_id),
            key=lambda row: row[0].pattern_id,
        )
        groups: list[list[tuple[FailurePattern, tuple[float, ...]]]] = []

        for pattern, vector in rows:
            unit = unit_vector(vector)
            best_index = None
            best_score = float("-inf")

            for index, group in enumerate(groups):
                score = min(
                    cosine_of_unit_vectors(unit, member)
                    for _, member in group
                )

                if score < self._threshold and not isclose(
                    score, self._threshold, rel_tol=0.0, abs_tol=1e-12
                ):
                    continue

                if score > best_score:
                    best_index = index
                    best_score = score

            if best_index is None:
                groups.append([(pattern, unit)])
            else:
                groups[best_index].append((pattern, unit))

        return [[pattern for pattern, _ in group] for group in groups]