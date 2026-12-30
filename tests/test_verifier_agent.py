import json

from unittest.mock import Mock
from uuid import uuid4

import pytest

from foundry.agents.verifier_agent import VerifierAgent
from foundry.agents.verification_plan_factory import VerificationPlanFactory
from foundry.agents.property_testing_engine import PropertyTestingEngine

from foundry.schemas.agent_task import (
    AgentTask,
    AgentRole
)

from foundry.schemas.agent_result import AgentResultStatus

from foundry.schemas.requirements import RequirementInput

from foundry.schemas.architecture import (
    ArchitectureSchema,
    ModuleSpec
)

from foundry.schemas.formal_specification import (
    FormalConstraint,
    FormalSpecification,
    ConstraintType
)

from foundry.schemas.code_artifact import (
    GeneratedFile,
    ModuleCodeArtifact
)

from foundry.schemas.verification_property import (
    VerificationPlan,
    VerificationProperty,
    VerificationTarget
)

from foundry.schemas.verification_report import (
    VerificationReport,
    VerificationStatus,
    SolverStatus
)

from foundry.schemas.proof_evidence import ProofCertificate


@pytest.fixture
def agent():
    return VerifierAgent(
        testing_engine=PropertyTestingEngine(
            max_examples=50
        )
    )


def make_task(
    source="def calculate(x):\n    return x + 1\n",
    precondition="(>= x 0)",
    interfaces=None
):

    requirement = RequirementInput(
        description=(
            "Implement a function returning "
            "a non-negative integer."
        ),
        acceptance_criteria=[
            "Result is non-negative."
        ]
    )

    architecture = ArchitectureSchema(
        project_name="calculator_project",
        project_description=(
            "Integer arithmetic utility project."
        ),
        modules=[
            ModuleSpec(
                name="calculator",
                purpose="Perform integer calculations.",
                files=["calculator.py"],
                public_interfaces=(
                    interfaces
                    if interfaces is not None
                    else ["calculate"]
                )
            )
        ],
        entrypoints=["calculator"]
    )

    specification = FormalSpecification(
        task_id=uuid4(),
        constraints=[
            FormalConstraint(
                constraint_id="PRE_001",
                description="Define the valid input domain.",
                expression=precondition,
                constraint_type=ConstraintType.PRECONDITION,
                variables=["x"]
            ),
            FormalConstraint(
                constraint_id="POST_001",
                description="Output must be non-negative.",
                expression="(>= result 0)",
                constraint_type=ConstraintType.POSTCONDITION,
                variables=["result"]
            )
        ]
    )

    artifact = ModuleCodeArtifact(
        task_id=uuid4(),
        module_name="calculator",
        files=[
            GeneratedFile(
                file_path="calculator.py",
                content=source
            )
        ]
    )

    return AgentTask(
        assigned_to=AgentRole.VERIFIER,
        description="Verify generated calculator implementation.",
        dependencies=[
            specification.task_id,
            artifact.task_id
        ],
        input_data={
            "requirement": requirement.model_dump(
                mode="json"
            ),
            "architecture": architecture.model_dump(
                mode="json"
            ),
            "formal_specification": specification.model_dump(
                mode="json"
            ),
            "code_artifacts": [
                artifact.model_dump(mode="json")
            ]
        }
    )


def get_report(result):
    return VerificationReport.model_validate(
        result.output_data["verification_report"]
    )


def test_agent_role(agent):
    assert agent.role == AgentRole.VERIFIER


def test_plan_factory(agent):

    task = make_task()

    _, architecture, specification, artifacts = (
        agent.parse_inputs(task)
    )

    plan = VerificationPlanFactory.create(
        architecture,
        specification,
        artifacts
    )

    assert isinstance(plan, VerificationPlan)

    assert len(plan.properties) == 1

    prop = plan.properties[0]

    assert prop.target.function_name == "calculate"
    assert prop.target.parameters == ["x"]
    assert prop.constraint_id == "POST_001"
    assert prop.precondition_ids == ["PRE_001"]


@pytest.mark.asyncio
async def test_signature_interface_proves_unbounded_double(agent):
    task = make_task(
        source=(
            "def double_number(value: int) -> int:\n"
            "    return value * 2\n"
        ),
        interfaces=["double_number(value: int) -> int"]
    )
    specification = FormalSpecification.model_validate(
        task.input_data["formal_specification"]
    )
    specification.constraints = [
        FormalConstraint(
            constraint_id="POST_DOUBLE",
            description="The result is twice the input value.",
            expression="(= result (* 2 value))",
            constraint_type=ConstraintType.POSTCONDITION,
            variables=["result", "value"]
        )
    ]
    task.input_data["formal_specification"] = specification.model_dump(
        mode="json"
    )

    result = await agent.execute(task)

    report = get_report(result)
    target = result.output_data["verification_plan"]["properties"][0]["target"]

    assert target["function_name"] == "double_number"
    assert report.status == VerificationStatus.PROVEN


@pytest.mark.asyncio
async def test_duplicate_signature_targets_remain_ambiguous(agent):
    task = make_task(
        source=(
            "def calculate(x: int) -> int:\n"
            "    return x + 1\n\n"
            "def calculate(x: int) -> int:\n"
            "    return x + 2\n"
        ),
        interfaces=["calculate(x: int) -> int"]
    )

    with pytest.raises(
        ValueError,
        match="Exactly one top-level function"
    ):
        await agent.execute(task)


@pytest.mark.asyncio
async def test_proven_implementation(agent):

    task = make_task()

    result = await agent.execute(task)

    report = get_report(result)

    assert result.status == AgentResultStatus.SUCCESS
    assert report.status == VerificationStatus.PROVEN
    assert report.solver_status == SolverStatus.UNSAT

    assert report.properties_checked == 1
    assert report.properties_passed == 1
    assert report.proof_certificate is not None
    assert report.counterexamples == []


@pytest.mark.asyncio
async def test_disproven_implementation(agent):

    task = make_task(
        source=(
            "def calculate(x):\n"
            "    return x - 1\n"
        )
    )

    result = await agent.execute(task)

    report = get_report(result)

    assert result.status == AgentResultStatus.SUCCESS

    assert (
        report.status
        == VerificationStatus.COUNTEREXAMPLE_FOUND
    )

    assert report.solver_status == SolverStatus.SAT
    assert report.properties_passed == 0

    assert len(report.counterexamples) == 1

    assert report.counterexamples[0]["inputs"] == {
        "x": 0
    }

    assert (
        report.counterexamples[0]["actual_result"]
        == -1
    )


@pytest.mark.asyncio
async def test_infeasible_assumptions(agent):

    task = make_task(
        precondition="(and (> x 0) (< x 0))"
    )

    result = await agent.execute(task)

    report = get_report(result)

    assert report.status == VerificationStatus.ERROR
    assert report.properties_passed == 0
    assert report.error_message is not None


@pytest.mark.asyncio
async def test_no_valid_sample(agent):

    task = make_task(
        precondition="(> x 10000)"
    )

    result = await agent.execute(task)

    report = get_report(result)

    assert report.status == VerificationStatus.UNKNOWN
    assert report.properties_passed == 0


@pytest.mark.asyncio
async def test_result_identity(agent):

    task = make_task()

    result = await agent.execute(task)

    report = get_report(result)

    assert result.task_id == task.task_id
    assert result.agent == AgentRole.VERIFIER
    assert report.task_id == task.task_id


@pytest.mark.asyncio
async def test_certificate_payload(agent):

    result = await agent.execute(
        make_task()
    )

    report = get_report(result)

    certificates = json.loads(
        report.proof_certificate
    )

    assert len(certificates) == 1

    certificate = ProofCertificate.model_validate(
        certificates[0]
    )

    assert certificate.constraint_id == "POST_001"
    assert certificate.counterexample_status == "unsat"


@pytest.mark.asyncio
async def test_property_result_payload(agent):

    result = await agent.execute(
        make_task()
    )

    properties = result.output_data[
        "property_results"
    ]

    assert len(properties) == 1

    prop = properties[0]

    assert prop["constraint_id"] == "POST_001"
    assert prop["proof_status"] == "proven"
    assert prop["testing_status"] == "no_counterexample"
    assert prop["passed"] is True


@pytest.mark.asyncio
async def test_missing_input_payload(agent):

    task = make_task()

    del task.input_data["formal_specification"]

    with pytest.raises(
        ValueError,
        match="Incomplete verifier task payload"
    ):

        await agent.execute(task)


@pytest.mark.asyncio
async def test_dependency_identity_mismatch(agent):

    task = make_task()

    task.dependencies = [uuid4()]

    with pytest.raises(
        ValueError,
        match="Verifier dependency identity mismatch"
    ):

        await agent.execute(task)


@pytest.mark.asyncio
async def test_missing_artifact(agent):

    task = make_task()

    specification = FormalSpecification.model_validate(
        task.input_data["formal_specification"]
    )

    task.input_data["code_artifacts"] = []

    task.dependencies = [
        specification.task_id
    ]

    with pytest.raises(
        ValueError,
        match="Incomplete architecture artifact coverage"
    ):

        await agent.execute(task)


@pytest.mark.asyncio
async def test_reject_wrong_agent_role(agent):

    task = make_task()

    task.assigned_to = AgentRole.CODER

    with pytest.raises(ValueError):

        await agent.execute(task)


@pytest.mark.asyncio
async def test_ambiguous_target(agent):

    task = make_task(
        source=(
            "def calculate(x):\n"
            "    return x + 1\n\n"
            "def square(x):\n"
            "    return x * x\n"
        ),
        interfaces=["calculate", "square"]
    )

    with pytest.raises(
        ValueError,
        match="Ambiguous verification target"
    ):

        await agent.execute(task)


@pytest.mark.asyncio
async def test_explicit_plan_provider():

    task = make_task(
        source=(
            "def calculate(x):\n"
            "    return x + 1\n\n"
            "def helper(x):\n"
            "    return x - 1\n"
        ),
        interfaces=["calculate", "helper"]
    )

    def provider(
        architecture,
        specification,
        artifacts
    ):

        return VerificationPlan(
            specification_id=specification.specification_id,
            properties=[
                VerificationProperty(
                    target=VerificationTarget(
                        module_name="calculator",
                        file_path="calculator.py",
                        function_name="calculate",
                        parameters=["x"]
                    ),
                    constraint_id="POST_001",
                    precondition_ids=["PRE_001"]
                )
            ]
        )

    mocked_provider = Mock(
        side_effect=provider
    )

    agent = VerifierAgent(
        plan_provider=mocked_provider
    )

    result = await agent.execute(task)

    report = get_report(result)

    assert report.status == VerificationStatus.PROVEN

    mocked_provider.assert_called_once()


@pytest.mark.asyncio
async def test_task_immutability(agent):

    task = make_task()

    original = task.model_copy(
        deep=True
    )

    await agent.execute(task)

    assert task == original


@pytest.mark.asyncio
async def test_result_serialization(agent):

    result = await agent.execute(
        make_task()
    )

    serialized = json.dumps(
        result.output_data
    )

    assert isinstance(serialized, str)


@pytest.mark.asyncio
async def test_execution_time(agent):

    result = await agent.execute(
        make_task()
    )

    report = get_report(result)

    assert result.execution_time_ms >= 0
    assert report.execution_time_ms >= 0
