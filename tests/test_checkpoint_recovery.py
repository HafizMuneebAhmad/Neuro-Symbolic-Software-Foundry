import asyncio
import sqlite3
from contextlib import closing
from typing import TypedDict
from uuid import uuid4

import pytest
from langgraph.graph import END, START, StateGraph

from foundry.memory.checkpointer import open_checkpointer
from foundry.memory.checkpoint_identity import WorkflowCheckpointIdentity


class RecoveryState(TypedDict):
    value: int


def test_corrupt_database_recovers_pending_node_from_backup(tmp_path):
    database = tmp_path / "workflow.sqlite"
    backup = tmp_path / "backup.sqlite"
    restored = tmp_path / "restored.sqlite"
    config = WorkflowCheckpointIdentity.thread_config(uuid4())
    calls = []

    def prepare(state: RecoveryState) -> dict:
        calls.append("prepare")
        return {"value": state["value"] + 1}

    def finish(state: RecoveryState) -> dict:
        calls.append("finish")
        return {"value": state["value"] * 2}

    builder = StateGraph(RecoveryState)
    builder.add_node("prepare", prepare)
    builder.add_node("finish", finish)
    builder.add_edge(START, "prepare")
    builder.add_edge("prepare", "finish")
    builder.add_edge("finish", END)

    def copy_database(source, destination):
        with (
            closing(sqlite3.connect(source)) as src,
            closing(sqlite3.connect(destination)) as dst,
        ):
            src.backup(dst)

    async def exercise():
        async with open_checkpointer(database) as saver:
            graph = builder.compile(checkpointer=saver, interrupt_before=["finish"])
            await graph.ainvoke({"value": 4}, config=config, durability="sync")

            saved = await graph.aget_state(config)
            assert saved.values == {"value": 5}
            assert saved.next == ("finish",)
            checkpoint_id = saved.config["configurable"]["checkpoint_id"]

        copy_database(database, backup)

        # Damage only the temporary database header, after the saver closes.
        with database.open("r+b") as file:
            file.write(b"X" * 16)

        with pytest.raises(sqlite3.DatabaseError):
            async with open_checkpointer(database) as saver:
                await saver.aget_tuple(config)

        copy_database(backup, restored)

        async with open_checkpointer(restored) as saver:
            graph = builder.compile(checkpointer=saver, interrupt_before=["finish"])
            recovered = await graph.aget_state(config)

            assert recovered.config["configurable"]["checkpoint_id"] == checkpoint_id
            assert recovered.values == {"value": 5}
            assert recovered.next == ("finish",)

            result = await graph.ainvoke(None, config=config, durability="sync")
            assert result["value"] == 10

            final = await graph.aget_state(config)
            assert final.next == ()

    asyncio.run(exercise())
    assert calls == ["prepare", "finish"]