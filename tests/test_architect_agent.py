import asyncio
from unittest.mock import MagicMock, AsyncMock

from langchain_core.language_models import BaseChatModel

from foundry.agents.architect_agent import ArchitectAgent
from foundry.schemas.agent_task import AgentTask, AgentRole
from foundry.schemas.agent_result import AgentResultStatus
from foundry.schemas.requirements import RequirementInput
from foundry.schemas.architecture import ArchitectureSchema, ModuleSpec


def test_architect_agent_execution():
    requirement = RequirementInput(
        description="Develop a secure banking transaction system.",
        acceptance_criteria=[
            "Prevent negative account balances"
        ]
    )

    architecture = ArchitectureSchema(
        project_name="Banking System",
        project_description="A secure modular banking transaction system.",
        modules=[
            ModuleSpec(
                name="accounts",
                purpose="Manage banking accounts and balances.",
                files=["accounts.py"],
                dependencies=[],
                public_interfaces=["Account"]
            ),
            ModuleSpec(
                name="transactions",
                purpose="Process secure banking transactions.",
                files=["transactions.py"],
                dependencies=["accounts"],
                public_interfaces=["TransactionManager"]
            )
        ],
        entrypoints=["transactions"]
    )

    model = MagicMock(spec=BaseChatModel)

    structured_model = model.with_structured_output.return_value

    structured_model.ainvoke = AsyncMock(
        return_value=architecture
    )

    agent = ArchitectAgent(model)

    task = AgentTask(
        assigned_to=AgentRole.ARCHITECT,
        description="Generate software architecture.",
        input_data={
            "requirement": requirement.model_dump(mode="json")
        }
    )

    result = asyncio.run(agent.execute(task))

    assert result.status == AgentResultStatus.SUCCESS
    assert result.task_id == task.task_id
    assert result.agent == AgentRole.ARCHITECT
    assert result.execution_time_ms >= 0

    generated = ArchitectureSchema.model_validate(
        result.output_data["architecture"]
    )

    assert generated == architecture

    model.with_structured_output.assert_called_once_with(
        ArchitectureSchema
    )

    structured_model.ainvoke.assert_awaited_once()