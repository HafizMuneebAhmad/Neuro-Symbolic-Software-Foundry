import asyncio
from unittest.mock import Mock

import pytest
from langgraph.graph import END, START, StateGraph

from foundry.graph.state import FoundryState
from foundry.graph.workflow_graph import FoundryWorkflowGraph
from foundry.graph.workflow_runner import FoundryWorkflowRunner
from foundry.memory.checkpointer import open_checkpointer
from foundry.schemas.requirements import RequirementInput


def test_reopened_runner_resumes_only_the_unfinished_node(tmp_path, monkeypatch):
    calls = []

    def prepare(state):
        calls.append("prepare")
        return {"current_stage": "architecture", "workflow_status": "running"}

    def process(state):
        calls.append("process")
        if calls.count("process") == 1:
            raise RuntimeError("Simulated interruption")

        assert isinstance(state["requirement"], RequirementInput)
        return {"current_stage": "formal_specification"}

    def build(self, *, checkpointer=None):
        graph = StateGraph(FoundryState)
        graph.add_node("prepare", prepare)
        graph.add_node("process", process)
        graph.add_edge(START, "prepare")
        graph.add_edge("prepare", "process")
        graph.add_edge("process", END)
        return graph.compile(checkpointer=checkpointer)

    monkeypatch.setattr(FoundryWorkflowGraph, "build", build)

    orchestrator = Mock()
    orchestrator.repair_policy.max_repair_attempts = 3
    requirement = RequirementInput(
        description="Implement an integer increment module.",
        acceptance_criteria=["Return the input plus one."],
    )
    database = tmp_path / "foundry.sqlite"

    async def exercise():
        async with open_checkpointer(database) as saver:
            runner = FoundryWorkflowRunner(orchestrator, Mock(), checkpointer=saver)

            with pytest.raises(RuntimeError, match="Simulated interruption"):
                await runner.run(requirement)

        async with open_checkpointer(database) as saver:
            runner = FoundryWorkflowRunner(orchestrator, Mock(), checkpointer=saver)

            with pytest.raises(ValueError, match="already exists"):
                await runner.run(requirement)

            restored = await runner.resume(requirement.request_id)
            assert restored["requirement"] == requirement
            assert restored["current_stage"] == "formal_specification"

            assert await runner.resume(requirement.request_id) == restored

    asyncio.run(exercise())
    assert calls == ["prepare", "process", "process"]