"""Isolated browser fixture for retrying a terminal failed verifier."""
from contextlib import asynccontextmanager
from pathlib import Path

from foundry_web import Checkpoints, create_app
from foundry.graph.workflow_runner import FoundryWorkflowRunner
from foundry.memory.checkpointer import open_checkpointer
from test_complete_recovery import make_runner, DeterministicSandbox

root = Path('.tools/retry-browser')
database = root / 'checkpoints.sqlite'
orchestrator = None


@asynccontextmanager
async def runner():
    global orchestrator
    async with open_checkpointer(database) as saver:
        if orchestrator is None:
            current, _ = make_runner(saver, DeterministicSandbox(), fail_verification_once=True)
            orchestrator = current._fixture_orchestrator
        else:
            current = FoundryWorkflowRunner(orchestrator, DeterministicSandbox(), checkpointer=saver)
        yield current


app = create_app(checkpoint=Checkpoints(database), ledger_path=root/'web.sqlite', runner_factory=runner)
