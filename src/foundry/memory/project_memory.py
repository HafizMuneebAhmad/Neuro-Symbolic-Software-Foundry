from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import UUID

from langchain_core.embeddings import Embeddings
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

from foundry.memory.checkpointer import open_checkpointer
from foundry.memory.vector_adapter import VectorMemoryAdapter


class ProjectMemory:
    def __init__(self, root: Path, project_id: UUID) -> None:
        self._directory = root / project_id.hex

    def vectors(
        self,
        embeddings: Embeddings,
        *,
        embedding_space: str,
        dimensions: int,
    ) -> VectorMemoryAdapter:
        return VectorMemoryAdapter(
            self._directory / "vectors.sqlite",
            embeddings,
            embedding_space=embedding_space,
            dimensions=dimensions,
        )

    @asynccontextmanager
    async def checkpointer(self) -> AsyncIterator[AsyncSqliteSaver]:
        async with open_checkpointer(self._directory / "checkpoints.sqlite") as saver:
            yield saver