import operator

from typing import Annotated, TypedDict, Any

from foundry.schemas.requirements import RequirementInput
from foundry.schemas.architecture import ArchitectureSchema
from foundry.schemas.formal_specification import FormalSpecification
from foundry.schemas.agent_task import AgentTask
from foundry.schemas.agent_result import AgentResult
from foundry.schemas.verification_report import VerificationReport

from foundry.schemas.sandbox_execution import SandboxExecutionReport

def merge_records(
    existing: dict[str, Any],
    updates: dict[str, Any]
) -> dict[str, Any]:

    return {
        **existing,
        **updates
    }


class FoundryState(TypedDict, total=False):

    # Request
    requirement: RequirementInput

    # Architecture
    architecture: ArchitectureSchema | None

    # Formal specifications
    formal_specification: FormalSpecification | None

    # Agent execution records
    tasks: Annotated[
        dict[str, AgentTask],
        merge_records
    ]

    agent_results: Annotated[
        dict[str, AgentResult],
        merge_records
    ]

    # Verification
    verification_reports: Annotated[
        dict[str, VerificationReport],
        merge_records
    ]
    
    sandbox_reports: Annotated[
    dict[str, SandboxExecutionReport],
    merge_records,
    ]

    # Workflow control
    current_stage: str

    workflow_status: str

    retry_count: int

    # Error tracking
    errors: Annotated[
        list[str],
        operator.add
    ]

    # Human approval
    human_approved: bool | None    