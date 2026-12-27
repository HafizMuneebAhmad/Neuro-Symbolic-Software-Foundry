import asyncio
from unittest.mock import create_autospec
from uuid import uuid4

from foundry.graph.workflow import WorkflowStage
from foundry.mcp.server import create_server
from foundry.memory.retriever import FailurePatternRetriever, MemoryMatch
from foundry.schemas.failure_pattern import FailurePattern


def test_search_memory_forwards_filters_and_returns_match():
    request_id = uuid4()
    pattern = FailurePattern(
        request_id=request_id,
        stage=WorkflowStage.CODING,
        summary="Generated module imported the wrong package.",
        resolution="Use the declared package name.",
        source_record_ids=(uuid4(),),
    )
    retriever = create_autospec(FailurePatternRetriever, instance=True)
    retriever.search.return_value = [
        MemoryMatch(pattern=pattern, similarity=0.92)
    ]

    server = create_server(memory_retriever=retriever)
    _, output = asyncio.run(
        server.call_tool(
            "search_memory",
            {
                "request_id": str(request_id),
                "query": "wrong package import",
                "stage": "coding",
                "top_k": 2,
                "min_similarity": 0.8,
            },
        )
    )

    retriever.search.assert_called_once_with(
        request_id,
        "wrong package import",
        stage=WorkflowStage.CODING,
        top_k=2,
        min_similarity=0.8,
    )
    assert output == {
        "request_id": str(request_id),
        "matches": [
            {
                "pattern_id": str(pattern.pattern_id),
                "stage": "coding",
                "summary": pattern.summary,
                "resolution": pattern.resolution,
                "similarity": 0.92,
            }
        ],
    }