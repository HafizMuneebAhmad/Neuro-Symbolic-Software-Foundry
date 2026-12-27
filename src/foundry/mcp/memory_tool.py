import asyncio
from typing import Annotated
from uuid import UUID

from mcp.server.fastmcp import FastMCP
from pydantic import Field

from foundry.graph.workflow import WorkflowStage
from foundry.mcp.schemas import MCPToolOutput
from foundry.memory.retriever import FailurePatternRetriever


class MemorySearchHit(MCPToolOutput):
    pattern_id: UUID
    stage: WorkflowStage
    summary: str
    resolution: str | None
    similarity: float


class MemorySearchOutput(MCPToolOutput):
    request_id: UUID
    matches: list[MemorySearchHit]


class MemorySearchTool:
    def __init__(self, retriever: FailurePatternRetriever) -> None:
        self.retriever = retriever

    def register(self, server: FastMCP) -> None:
        @server.tool()
        async def search_memory(
            request_id: UUID,
            query: str,
            stage: WorkflowStage | None = None,
            top_k: Annotated[int, Field(gt=0)] = 5,
            min_similarity: Annotated[float, Field(ge=0, le=1)] = 0.7,
        ) -> MemorySearchOutput:
            """Search a request's stored failure patterns by semantic similarity."""
            matches = await asyncio.to_thread(
                self.retriever.search,
                request_id,
                query,
                stage=stage,
                top_k=top_k,
                min_similarity=min_similarity,
            )

            hits = []
            for match in matches:
                pattern = match.pattern
                hit = MemorySearchHit(
                    pattern_id=pattern.pattern_id,
                    stage=WorkflowStage(pattern.stage),
                    summary=pattern.summary,
                    resolution=pattern.resolution,
                    similarity=match.similarity,
                )
                hits.append(hit)

            return MemorySearchOutput(request_id=request_id, matches=hits)