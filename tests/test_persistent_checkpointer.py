import asyncio
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from foundry.memory.checkpointer import open_checkpointer


class BuildState(TypedDict):
    stage: str


def mark_verified(state: BuildState) -> dict[str, str]:
    assert state["stage"] == "coding"
    return {"stage": "verification"}


def build_graph(saver):
    graph = StateGraph(BuildState)
    graph.add_node("verify", mark_verified)
    graph.add_edge(START, "verify")
    graph.add_edge("verify", END)
    return graph.compile(checkpointer=saver)


def test_checkpoint_survives_close_and_reopen(tmp_path):
    database = tmp_path / "checkpoints" / "foundry.sqlite"
    config = {"configurable": {"thread_id": "build-001"}}

    async def run():
        async with open_checkpointer(database) as saver:
            graph = build_graph(saver)
            await graph.ainvoke({"stage": "coding"}, config=config)
            saved = await graph.aget_state(config)
            checkpoint_id = saved.config["configurable"]["checkpoint_id"]

        async with open_checkpointer(database) as saver:
            reopened_graph = build_graph(saver)
            restored = await reopened_graph.aget_state(config)

            assert restored.values == {"stage": "verification"}
            assert restored.config["configurable"]["checkpoint_id"] == checkpoint_id
            assert restored.next == ()

    asyncio.run(run())