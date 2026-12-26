import asyncio
from typing import TypedDict
from unittest.mock import Mock
from uuid import uuid4

from langchain_core.embeddings import Embeddings
from langgraph.graph import END, START, StateGraph

from foundry.memory.checkpoint_identity import WorkflowCheckpointIdentity
from foundry.memory.project_memory import ProjectMemory
from foundry.memory.retention import MemoryRetentionPolicy
from foundry.schemas.failure_pattern import FailurePattern


def test_same_request_and_pattern_ids_are_isolated_between_projects(tmp_path):
    project_id = uuid4()
    project_a = ProjectMemory(tmp_path, project_id)
    project_b = ProjectMemory(tmp_path, uuid4())

    model = Mock(spec=Embeddings)
    model.embed_documents.return_value = [[1.0, 0.0]]

    def vectors(project):
        return project.vectors(model, embedding_space="test-v1", dimensions=2)

    pattern_a = FailurePattern(
        request_id=uuid4(),
        stage="coding",
        summary="Project A is missing an interface.",
        source_record_ids=(uuid4(),),
    )
    pattern_b = pattern_a.model_copy(
        update={"summary": "Project B has an incorrect return value."}
    )

    vectors(project_a).save(pattern_a)
    assert vectors(project_b).load(pattern_a.request_id) == []

    vectors(project_b).save(pattern_b)
    vectors(project_b).apply_retention(pattern_b.request_id, MemoryRetentionPolicy())

    reopened_a = ProjectMemory(tmp_path, project_id)
    assert vectors(reopened_a).load(pattern_a.request_id) == [(pattern_a, (1.0, 0.0))]
    assert vectors(project_b).load(pattern_b.request_id) == [(pattern_b, (1.0, 0.0))]


class BuildState(TypedDict):
    label: str


def test_same_thread_id_has_independent_checkpoints(tmp_path):
    project_a = ProjectMemory(tmp_path, uuid4())
    project_b = ProjectMemory(tmp_path, uuid4())
    config = WorkflowCheckpointIdentity.thread_config(uuid4())

    builder = StateGraph(BuildState)
    builder.add_node("finish", lambda state: {"label": state["label"]})
    builder.add_edge(START, "finish")
    builder.add_edge("finish", END)

    async def exercise():
        async with project_a.checkpointer() as saver:
            graph = builder.compile(checkpointer=saver)
            await graph.ainvoke({"label": "A"}, config=config)

        async with project_b.checkpointer() as saver:
            assert await saver.aget_tuple(config) is None
            graph = builder.compile(checkpointer=saver)
            await graph.ainvoke({"label": "B"}, config=config)

        for project, expected in ((project_a, "A"), (project_b, "B")):
            async with project.checkpointer() as saver:
                graph = builder.compile(checkpointer=saver)
                snapshot = await graph.aget_state(config)
                assert snapshot.values["label"] == expected

    asyncio.run(exercise())