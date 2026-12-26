from uuid import UUID

from foundry.memory.retriever import FailurePatternRetriever


class AgentMemoryContext:
    def __init__(self, retriever: FailurePatternRetriever) -> None:
        self._retriever = retriever

    def build(self, request_id: UUID, query: str) -> list[dict]:
        matches = self._retriever.search(request_id, query, top_k=3)

        return [
            {
                "pattern_id": str(match.pattern.pattern_id),
                "stage": match.pattern.stage,
                "summary": match.pattern.summary,
                "resolution": match.pattern.resolution,
            }
            for match in matches
        ]