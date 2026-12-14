from copy import deepcopy
from uuid import uuid4

import pytest

from foundry.agents.dependency_context_resolver import (
    DependencyContextResolver
)
from foundry.graph.state import FoundryState
from foundry.schemas.agent_task import AgentTask, AgentRole, TaskStatus
from foundry.schemas.agent_result import AgentResult, AgentResultStatus
from foundry.schemas.architecture import ArchitectureSchema, ModuleSpec
from foundry.schemas.code_artifact import (
    GeneratedFile,
    ModuleCodeArtifact
)


@pytest.fixture
def context():
    architecture = ArchitectureSchema(
        project_name="Banking System",
        project_description="A modular banking transaction platform.",
        modules=[
            ModuleSpec(
                name=name,
                purpose=f"Manage {name} module operations.",
                files=[f"{name}.py"],
                dependencies=dependencies,
                public_interfaces=[f"{name.capitalize()}Manager"]
            )
            for name, dependencies in {
                "database": [],
                "accounts": ["database"],
                "security": [],
                "transactions": ["accounts", "security"]
            }.items()
        ],
        entrypoints=["transactions"]
    )

    state = FoundryState(
        architecture=architecture,
        tasks={},
        agent_results={}
    )

    artifacts = {}

    for name in ["database", "accounts", "security"]:
        task = AgentTask(
            assigned_to=AgentRole.CODER,
            description=f"Implement the {name} module.",
            input_data={"module_name": name},
            status=TaskStatus.COMPLETED
        )

        artifact = ModuleCodeArtifact(
            task_id=task.task_id,
            module_name=name,
            files=[
                GeneratedFile(
                    file_path=f"{name}.py",
                    content=f"class {name.capitalize()}Manager:\n    pass\n"
                )
            ]
        )

        result = AgentResult(
            task_id=task.task_id,
            agent=AgentRole.CODER,
            status=AgentResultStatus.SUCCESS,
            output_data={
                "code_artifact": artifact.model_dump(mode="json")
            },
            execution_time_ms=100
        )

        state["tasks"][str(task.task_id)] = task
        state["agent_results"][str(result.result_id)] = result

        artifacts[name] = artifact

    return state, artifacts


def test_root_module(context):
    state, _ = context

    assert DependencyContextResolver.resolve(
        state, "database"
    ) == []


def test_direct_dependencies(context):
    state, artifacts = context

    resolved = DependencyContextResolver.resolve(
        state, "transactions"
    )

    assert resolved == [
        artifacts["accounts"],
        artifacts["security"]
    ]


def test_missing_dependency_task(context):
    state, artifacts = context

    del state["tasks"][str(artifacts["accounts"].task_id)]

    with pytest.raises(ValueError, match="exactly one coder task"):
        DependencyContextResolver.resolve(state, "transactions")


def test_incomplete_dependency(context):
    state, artifacts = context

    task = state["tasks"][str(artifacts["accounts"].task_id)]
    task.status = TaskStatus.RUNNING

    with pytest.raises(ValueError, match="not completed"):
        DependencyContextResolver.resolve(state, "transactions")


def test_missing_successful_result(context):
    state, _ = context
    state["agent_results"] = {}

    with pytest.raises(ValueError, match="exactly one successful result"):
        DependencyContextResolver.resolve(state, "transactions")


def test_duplicate_successful_results(context):
    state, artifacts = context

    result = next(
        result
        for result in state["agent_results"].values()
        if result.task_id == artifacts["accounts"].task_id
    )

    duplicate = result.model_copy(
        deep=True,
        update={"result_id": uuid4()}
    )

    state["agent_results"][str(duplicate.result_id)] = duplicate

    with pytest.raises(ValueError, match="exactly one successful result"):
        DependencyContextResolver.resolve(state, "transactions")


def test_failed_retry_is_ignored(context):
    state, artifacts = context

    failure = AgentResult(
        task_id=artifacts["accounts"].task_id,
        agent=AgentRole.CODER,
        status=AgentResultStatus.FAILURE,
        error_message="Temporary generation failure",
        execution_time_ms=100
    )

    state["agent_results"][str(failure.result_id)] = failure

    assert DependencyContextResolver.resolve(
        state, "transactions"
    ) == [
        artifacts["accounts"],
        artifacts["security"]
    ]


@pytest.mark.parametrize(
    "field,value,message",
    [
        ("task_id", str(uuid4()), "Artifact task ID mismatch"),
        ("module_name", "unknown", "Artifact module name mismatch")
    ]
)
def test_artifact_identity(context, field, value, message):
    state, artifacts = context

    result = next(
        result
        for result in state["agent_results"].values()
        if result.task_id == artifacts["accounts"].task_id
    )

    result.output_data["code_artifact"][field] = value

    with pytest.raises(ValueError, match=message):
        DependencyContextResolver.resolve(state, "transactions")


def test_unknown_module(context):
    state, _ = context

    with pytest.raises(ValueError, match="Unknown module"):
        DependencyContextResolver.resolve(state, "unknown")


def test_state_immutability(context):
    state, _ = context

    original = deepcopy(state)

    resolved = DependencyContextResolver.resolve(
        state, "transactions"
    )

    resolved[0].files[0].content = "modified content"

    assert state == original