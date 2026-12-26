from unittest.mock import Mock
from uuid import uuid4

from foundry.memory.agent_context import AgentMemoryContext
from foundry.memory.retriever import FailurePatternRetriever, MemoryMatch
from foundry.schemas.failure_pattern import FailurePattern


def test_coder_context_includes_relevant_failure_and_resolution():
    request_id = uuid4()
    pattern = FailurePattern(
        request_id=request_id,
        stage="verification",
        summary="Increment returned the original input.",
        resolution="Return x + 1.",
        source_record_ids=(uuid4(),),
    )

    retriever = Mock(spec=FailurePatternRetriever)
    retriever.search.return_value = [
        MemoryMatch(pattern=pattern, similarity=0.94)
    ]

    context = AgentMemoryContext(retriever).build(
        request_id, "increment_post failed"
    )

    retriever.search.assert_called_once_with(
        request_id, "increment_post failed", top_k=3
    )
    assert context == [
        {
            "pattern_id": str(pattern.pattern_id),
            "stage": "verification",
            "summary": "Increment returned the original input.",
            "resolution": "Return x + 1.",
        }
    ]


def test_empty_retrieval_produces_empty_context():
    retriever = Mock(spec=FailurePatternRetriever)
    retriever.search.return_value = []

    assert AgentMemoryContext(retriever).build(uuid4(), "missing interface") == []
    