import asyncio
import json
from copy import deepcopy
from unittest.mock import MagicMock, AsyncMock

from langchain_core.language_models import BaseChatModel

from foundry.agents.architect_agent import ArchitectAgent
from foundry.agents.formal_specifier_agent import FormalSpecifierAgent
from foundry.agents.coder_agent import CoderAgent
from foundry.agents.registry import AgentRegistry
from foundry.agents.code_artifact_collector import CodeArtifactCollector
from foundry.core.orchestrator import FoundryOrchestrator
from foundry.core.config import OrchestratorConfig
from foundry.graph.state_validator import FoundryStateValidator
from foundry.graph.workflow import WorkflowStage, WorkflowStatus
from foundry.schemas.agent_task import AgentRole, TaskStatus
from foundry.schemas.agent_result import AgentResultStatus
from foundry.schemas.requirements import RequirementInput
from foundry.schemas.architecture import ArchitectureSchema, ModuleSpec
from foundry.schemas.formal_specification import (
    FormalConstraint,
    ConstraintType
)
from foundry.schemas.formal_specification_draft import (
    FormalSpecificationDraft
)
from foundry.schemas.code_artifact import (
    GeneratedFile,
    ModuleCodeDraft,
    ModuleCodeArtifact
)


def create_model(response):
    model = MagicMock(spec=BaseChatModel)

    model.with_structured_output.return_value.ainvoke = AsyncMock(
        return_value=response
    )

    return model


def test_coder_end_to_end():
    requirement = RequirementInput(
        description="Develop a modular inventory management system.",
        acceptance_criteria=[
            "Prevent negative stock quantities",
            "Reject invalid order quantities",
            "Calculate total order prices"
        ]
    )

    architecture = ArchitectureSchema(
        project_name="Inventory System",
        project_description="A modular inventory and order management system.",
        modules=[
            ModuleSpec(
                name="inventory",
                purpose="Manage available inventory stock.",
                files=["inventory.py"],
                public_interfaces=[
                    "InventoryManager",
                    "InventoryManager.remove"
                ]
            ),
            ModuleSpec(
                name="pricing",
                purpose="Calculate total order prices.",
                files=["pricing.py"],
                public_interfaces=["calculate_price"]
            ),
            ModuleSpec(
                name="orders",
                purpose="Process inventory orders.",
                files=["orders.py"],
                dependencies=["inventory", "pricing"],
                public_interfaces=["OrderManager"]
            )
        ],
        entrypoints=["orders"]
    )

    draft = FormalSpecificationDraft(
        constraints=[
            FormalConstraint(
                constraint_id="PRE-001",
                description="Order quantity must be positive.",
                expression="(> quantity 0)",
                constraint_type=ConstraintType.PRECONDITION,
                variables=["quantity"]
            ),
            FormalConstraint(
                constraint_id="INV-001",
                description="Inventory stock must remain non-negative.",
                expression="(>= stock 0)",
                constraint_type=ConstraintType.INVARIANT,
                variables=["stock"]
            )
        ]
    )

    sources = {
        "inventory": (
            "class InventoryManager:\n"
            "    def __init__(self, stock):\n"
            "        if stock < 0:\n"
            "            raise ValueError('Invalid stock')\n"
            "        self.stock = stock\n"
            "\n"
            "    def remove(self, quantity):\n"
            "        if quantity <= 0 or quantity > self.stock:\n"
            "            raise ValueError('Invalid quantity')\n"
            "        self.stock -= quantity\n"
            "        return self.stock\n"
        ),
        "pricing": (
            "def calculate_price(quantity, unit_price):\n"
            "    if quantity <= 0 or unit_price < 0:\n"
            "        raise ValueError('Invalid pricing input')\n"
            "    return quantity * unit_price\n"
        ),
        "orders": (
            "from inventory import InventoryManager\n"
            "from pricing import calculate_price\n"
            "\n"
            "class OrderManager:\n"
            "    def process(self, inventory, quantity, unit_price):\n"
            "        total = calculate_price(quantity, unit_price)\n"
            "        inventory.remove(quantity)\n"
            "        return total\n"
        )
    }

    payloads = {}
    started_modules = set()
    completed_modules = set()

    async def execute_pipeline():

        parallel_gate = asyncio.Event()

        async def generate_module(messages):
            payload = json.loads(messages[1].content)

            module_name = payload["module"]["name"]

            payloads[module_name] = payload
            started_modules.add(module_name)

            if module_name in {"inventory", "pricing"}:

                if {"inventory", "pricing"} <= started_modules:
                    parallel_gate.set()

                await asyncio.wait_for(
                    parallel_gate.wait(),
                    timeout=3
                )

            if module_name == "orders":
                assert {"inventory", "pricing"} <= completed_modules

            completed_modules.add(module_name)

            return ModuleCodeDraft(
                files=[
                    GeneratedFile(
                        file_path=f"{module_name}.py",
                        content=sources[module_name]
                    )
                ]
            )

        coder_model = MagicMock(spec=BaseChatModel)

        coder_model.with_structured_output.return_value.ainvoke = (
            AsyncMock(side_effect=generate_module)
        )

        registry = AgentRegistry()

        registry.register(
            ArchitectAgent(create_model(architecture))
        )

        registry.register(
            FormalSpecifierAgent(create_model(draft))
        )

        registry.register(CoderAgent(coder_model))

        orchestrator = FoundryOrchestrator(
            registry,
            OrchestratorConfig(max_concurrent_agents=2)
        )

        initial = orchestrator.initialize(requirement)

        designed = await orchestrator.run_architecture(initial)

        specified = await orchestrator.run_formal_specification(
            designed
        )

        snapshot = deepcopy(specified)

        coded = await orchestrator.run_coding(specified)

        assert specified == snapshot

        return initial, designed, specified, coded

    initial, designed, specified, coded = asyncio.run(
        execute_pipeline()
    )

    for state in [initial, designed, specified, coded]:
        FoundryStateValidator.validate(state)

    assert initial["current_stage"] == WorkflowStage.ARCHITECTURE
    assert designed["current_stage"] == WorkflowStage.FORMAL_SPECIFICATION
    assert specified["current_stage"] == WorkflowStage.CODING
    assert coded["current_stage"] == WorkflowStage.VERIFICATION

    assert coded["workflow_status"] == WorkflowStatus.RUNNING

    assert coded["requirement"] == requirement
    assert coded["architecture"] == architecture

    assert coded["formal_specification"].constraints == (
        draft.constraints
    )

    assert completed_modules == {
        "inventory", "pricing", "orders"
    }

    assert len(coded["tasks"]) == 5
    assert len(coded["agent_results"]) == 5

    assert all(
        task.status == TaskStatus.COMPLETED
        for task in coded["tasks"].values()
    )

    assert all(
        result.status == AgentResultStatus.SUCCESS
        for result in coded["agent_results"].values()
    )

    coder_tasks = {
        task.input_data["module_name"]: task
        for task in coded["tasks"].values()
        if task.assigned_to == AgentRole.CODER
    }

    specifier_task = next(
        task
        for task in coded["tasks"].values()
        if task.assigned_to == AgentRole.FORMAL_SPECIFIER
    )

    assert coder_tasks["inventory"].dependencies == [
        specifier_task.task_id
    ]

    assert coder_tasks["pricing"].dependencies == [
        specifier_task.task_id
    ]

    assert coder_tasks["orders"].dependencies == [
        specifier_task.task_id,
        coder_tasks["inventory"].task_id,
        coder_tasks["pricing"].task_id
    ]

    artifacts = CodeArtifactCollector.collect(coded)

    assert [artifact.module_name for artifact in artifacts] == [
        "inventory",
        "pricing",
        "orders"
    ]

    for artifact in artifacts:
        assert isinstance(artifact, ModuleCodeArtifact)

        assert artifact.task_id == (
            coder_tasks[artifact.module_name].task_id
        )

    dependencies = [
        ModuleCodeArtifact.model_validate(artifact)
        for artifact in payloads["orders"]["dependency_artifacts"]
    ]

    assert dependencies == artifacts[:2]

    assert payloads["inventory"]["dependency_artifacts"] == []
    assert payloads["pricing"]["dependency_artifacts"] == []

    for payload in payloads.values():

        assert payload["requirement"] == (
            requirement.model_dump(mode="json")
        )

        assert payload["formal_specification"] == (
            coded["formal_specification"].model_dump(mode="json")
        )

    project_files = CodeArtifactCollector.build(coded)

    assert project_files == {
        f"{name}.py": source
        for name, source in sources.items()
    }

    assert coded["verification_reports"] == {}

    assert initial["tasks"] == {}
    assert len(designed["tasks"]) == 1
    assert len(specified["tasks"]) == 2

  