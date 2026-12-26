from unittest.mock import Mock
from uuid import UUID, uuid4

from foundry.graph.workflow import WorkflowStage
from foundry.memory.retriever import FailurePatternRetriever
from foundry.memory.vector_adapter import VectorMemoryAdapter
from foundry.schemas.failure_pattern import FailurePattern


def test_search_filters_by_stage_and_score_then_ranks_with_stable_ties():
    request_id = uuid4()

    def pattern(number, stage="verification"):
        return FailurePattern(
            pattern_id=UUID(int=number),
            request_id=request_id,
            stage=stage,
            summary=f"Failure {number}",
            source_record_ids=(uuid4(),),
        )

    best, tied_first, tied_second, irrelevant = [pattern(i) for i in range(1, 5)]
    adapter = Mock(spec=VectorMemoryAdapter)
    adapter.load.return_value = [
        (tied_second, (4.0, 3.0)),
        (irrelevant, (0.0, 1.0)),
        (pattern(5, "coding"), (1.0, 0.0)),
        (best, (2.0, 0.0)),
        (tied_first, (4.0, 3.0)),
    ]
    adapter.embed_query.return_value = (10.0, 0.0)
    retriever = FailurePatternRetriever(adapter)

    matches = retriever.search(
        request_id,
        "incorrect increment result",
        stage=WorkflowStage.VERIFICATION,
        top_k=2,
        min_similarity=0.75,
    )

    assert [match.pattern for match in matches] == [best, tied_first]
    assert [match.similarity for match in matches] == [1.0, 0.8]
    adapter.load.assert_called_once_with(request_id)
    adapter.embed_query.assert_called_once_with("incorrect increment result")


def test_empty_request_skips_query_embedding():
    adapter = Mock(spec=VectorMemoryAdapter)
    adapter.load.return_value = []

    assert FailurePatternRetriever(adapter).search(uuid4(), "missing interface") == []
    adapter.embed_query.assert_not_called()