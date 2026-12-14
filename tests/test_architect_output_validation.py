import asyncio
from unittest.mock import MagicMock, AsyncMock

import pytest
from pydantic import ValidationError
from langchain_core.language_models import BaseChatModel

from foundry.agents.architect_agent import ArchitectAgent
from foundry.agents.architect_task_factory import ArchitectTaskFactory
from foundry.schemas.requirements import RequirementInput
from foundry.schemas.architecture import ArchitectureSchema, ModuleSpec
from foundry.schemas.agent_result import AgentResultStatus


@pytest.fixture
def task():
    requirement = RequirementInput(
        description="Develop a modular inventory management system.",
        acceptance_criteria=["Prevent negative inventory quantities"]
    )

    return ArchitectTaskFactory.create(requirement)


@pytest.fixture
def architecture():
    return ArchitectureSchema(
        project_name="Inventory System",
        project_description="A modular inventory management system.",
        modules=[
            ModuleSpec(
                name="storage",
                purpose="Manage persistent inventory records.",
                files=["storage.py"],
                public_interfaces=["StorageManager"]
            ),
            ModuleSpec(
                name="service",
                purpose="Manage inventory business operations.",
                files=["service.py"],
                dependencies=["storage"],
                public_interfaces=["InventoryService"]
            )
        ],
        entrypoints=["service"]
    )


def create_agent(response) -> ArchitectAgent:
    model = MagicMock(spec=BaseChatModel)

    model.with_structured_output.return_value.ainvoke = AsyncMock(
        return_value=response
    )

    return ArchitectAgent(model)


def test_validated_architecture_output(task, architecture):
    agent = create_agent(architecture)

    result = asyncio.run(agent.execute(task))

    assert result.status == AgentResultStatus.SUCCESS

    assert result.output_data["execution_layers"] == [
        ["storage"],
        ["service"]
    ]

    assert ArchitectureSchema.model_validate(
        result.output_data["architecture"]
    ) == architecture


def test_invalid_semantic_output(task, architecture):
    architecture.modules[1].files = ["storage.py"]

    agent = create_agent(architecture)

    with pytest.raises(ValueError, match="Duplicate file ownership"):
        asyncio.run(agent.execute(task))


def test_invalid_schema_output(task):
    agent = create_agent({"project_name": "Invalid"})

    with pytest.raises(ValidationError):
        asyncio.run(agent.execute(task))


def test_empty_model_response(task):
    agent = create_agent(None)

    with pytest.raises(ValidationError):
        asyncio.run(agent.execute(task))


def test_architecture_immutability(task, architecture):
    original = architecture.model_copy(deep=True)

    agent = create_agent(architecture)

    asyncio.run(agent.execute(task))

    assert architecture == original