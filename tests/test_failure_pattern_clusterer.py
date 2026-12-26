from unittest.mock import Mock
from uuid import UUID, uuid4

from foundry.memory.failure_pattern_clusterer import FailurePatternClusterer
from foundry.memory.vector_adapter import VectorMemoryAdapter
from foundry.schemas.failure_pattern import FailurePattern


def test_shared_neighbor_cannot_merge_incompatible_failures():
    request_id = uuid4()

    def pattern(number):
        return FailurePattern(
            pattern_id=UUID(int=number),
            request_id=request_id,
            stage="verification",
            summary=f"Failure {number}",
            source_record_ids=(uuid4(),),
        )

    first, middle, last = (pattern(i) for i in (1, 2, 3))

    rows = [
        (first, (5.0, 0.0)),
        (middle, (4.0, 3.0)),
        (last, (7.0, 24.0)),
    ]
    adapter = Mock(spec=VectorMemoryAdapter)
    adapter.load.side_effect = [rows, list(reversed(rows))]
    clusterer = FailurePatternClusterer(adapter, min_similarity=0.8)

    expected = [[first, middle], [last]]
    assert clusterer.cluster(request_id) == expected
    assert clusterer.cluster(request_id) == expected


def test_request_without_patterns_returns_no_clusters():
    request_id = uuid4()
    adapter = Mock(spec=VectorMemoryAdapter)
    adapter.load.return_value = []

    assert FailurePatternClusterer(adapter).cluster(request_id) == []
    adapter.load.assert_called_once_with(request_id)