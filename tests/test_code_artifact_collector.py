from copy import deepcopy
from uuid import uuid4

import pytest

from foundry.agents.code_artifact_collector import (
    CodeArtifactCollector
)
from foundry.graph.state import FoundryState
from foundry.schemas.agent_task import AgentTask, AgentRole, TaskStatus
from foundry.schemas.agent_result import AgentResult, AgentResultStatus
from foundry.schemas.requirements import RequirementInput
from foundry.schemas.architecture import ArchitectureSchema, ModuleSpec
from foundry.schemas.code_artifact import (
    GeneratedFile,
    ModuleCodeArtifact
)


@pytest.fixture
def context():
    requirement = RequirementInput(
        description="Develop a modular banking transaction system.",
        acceptance_criteria=["Prevent negative account balances"]
    )

    architecture = ArchitectureSchema(
        project_name="Banking System",
        project_description="A modular banking transaction platform.",
        modules=[
            ModuleSpec(
                name="accounts",
                purpose="Manage customer account balances.",
                files=["accounts.py"],
                public_interfaces=["AccountManager"]
            ),
            ModuleSpec(
                name="transactions",
                purpose="Manage secure banking transactions.",
                files=["transactions.py"],
                dependencies=["accounts"],
                public_interfaces=["TransactionManager"]
            )
        ],
        entrypoints=["transactions"]
    )

    state = FoundryState(
        requirement=requirement,
        architecture=architecture,
        tasks={},
        agent_results={}
    )

    artifacts = {}

    for module in architecture.modules:

        task = AgentTask(
            assigned_to=AgentRole.CODER,
            description=f"Implement the {module.name} software module.",
            input_data={"module_name": module.name},
            status=TaskStatus.COMPLETED
        )

        artifact = ModuleCodeArtifact(
            task_id=task.task_id,
            module_name=module.name,
            files=[
                GeneratedFile(
                    file_path=module.files[0],
                    content=(
                        f"class {module.public_interfaces[0]}:\n"
                        "    pass\n"
                    )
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

        artifacts[module.name] = artifact

    return state, artifacts


def test_artifact_collection(context):
    state, artifacts = context

    collected = CodeArtifactCollector.collect(state)

    assert collected == [
        artifacts["accounts"],
        artifacts["transactions"]
    ]


def test_project_assembly(context):
    _, artifacts = context

    files = CodeArtifactCollector.assemble(
        list(artifacts.values())
    )

    assert files == {
        "accounts.py": "class AccountManager:\n    pass\n",
        "transactions.py": "class TransactionManager:\n    pass\n"
    }


def test_complete_project_build(context):
    state, _ = context

    files = CodeArtifactCollector.build(state)

    assert len(files) == 2
    assert "accounts.py" in files
    assert "transactions.py" in files


def test_missing_artifact(context):
    state, artifacts = context

    del state["tasks"][str(artifacts["transactions"].task_id)]

    with pytest.raises(ValueError, match="exactly one coder task"):
        CodeArtifactCollector.collect(state)


def test_invalid_artifact_content(context):
    state, artifacts = context

    result = next(
        result
        for result in state["agent_results"].values()
        if result.task_id == artifacts["accounts"].task_id
    )

    result.output_data["code_artifact"]["files"][0]["content"] = (
        "class InvalidManager:\n    pass\n"
    )

    with pytest.raises(ValueError, match="Missing public interfaces"):
        CodeArtifactCollector.collect(state)


@pytest.mark.parametrize(
    "file_path",
    ["accounts.py", "ACCOUNTS.py", "./accounts.py"]
)
def test_global_file_collision(context, file_path):
    _, artifacts = context

    artifacts["transactions"].files[0].file_path = file_path

    with pytest.raises(ValueError, match="Global file collision"):
        CodeArtifactCollector.assemble(
            list(artifacts.values())
        )


def test_file_directory_collision(context):
    _, artifacts = context

    artifacts["transactions"].files[0].file_path = (
        "accounts.py/service.py"
    )

    with pytest.raises(ValueError, match="File-directory collision"):
        CodeArtifactCollector.assemble(
            list(artifacts.values())
        )


def test_duplicate_module_artifact(context):
    _, artifacts = context

    duplicate = artifacts["accounts"].model_copy(
        deep=True,
        update={"artifact_id": uuid4()}
    )

    with pytest.raises(ValueError, match="Duplicate module artifact"):
        CodeArtifactCollector.assemble([
            artifacts["accounts"],
            duplicate
        ])


def test_empty_artifact_collection():
    with pytest.raises(ValueError, match="No code artifacts available"):
        CodeArtifactCollector.assemble([])


def test_deterministic_assembly(context):
    _, artifacts = context

    ordered = list(artifacts.values())
    reversed_order = list(reversed(ordered))

    first = CodeArtifactCollector.assemble(ordered)
    second = CodeArtifactCollector.assemble(reversed_order)

    assert first == second
    assert list(first) == list(second)


def test_missing_architecture(context):
    state, _ = context

    state["architecture"] = None

    with pytest.raises(ValueError, match="Architecture is missing"):
        CodeArtifactCollector.collect(state)


def test_state_immutability(context):
    state, _ = context

    original = deepcopy(state)

    CodeArtifactCollector.build(state)

    assert state == original
    