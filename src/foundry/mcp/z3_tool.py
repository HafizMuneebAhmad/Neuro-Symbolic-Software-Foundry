
import asyncio
from threading import Lock
from uuid import UUID

from mcp.server.fastmcp import FastMCP

from foundry.agents.proof_obligation_builder import ProofObligationBuilder
from foundry.agents.z3_verification_engine import ProofStatus, Z3VerificationEngine
from foundry.mcp.schemas import MCPToolOutput
from foundry.schemas.code_artifact import ModuleCodeArtifact
from foundry.schemas.formal_specification import FormalSpecification
from foundry.schemas.verification_property import VerificationPlan


class Z3PropertyOutput(MCPToolOutput):
    property_id: UUID
    constraint_id: str
    status: ProofStatus
    reason: str | None


class Z3VerificationOutput(MCPToolOutput):
    specification_id: UUID
    plan_id: UUID
    results: list[Z3PropertyOutput]


_z3_lock = Lock()


def _verify(
    specification: FormalSpecification,
    plan: VerificationPlan,
    artifacts: list[ModuleCodeArtifact],
) -> Z3VerificationOutput:
    if not artifacts:
        raise ValueError("At least one code artifact is required.")

    if any(artifact.task_id != specification.task_id for artifact in artifacts):
        raise ValueError("Every artifact must belong to the specification task.")

    plan.validate_against(specification)

    with _z3_lock:
        obligations = ProofObligationBuilder().build(
            specification,
            plan,
            artifacts,
        )
        checks = Z3VerificationEngine().verify_all(obligations)

        return Z3VerificationOutput(
            specification_id=specification.specification_id,
            plan_id=plan.plan_id,
            results=[
                Z3PropertyOutput(
                    property_id=check.property_id,
                    constraint_id=check.constraint_id,
                    status=check.status,
                    reason=check.reason,
                )
                for check in checks
            ],
        )


def register_z3_tool(server: FastMCP) -> None:
    @server.tool()
    async def z3_verify(
        specification: FormalSpecification,
        plan: VerificationPlan,
        artifacts: list[ModuleCodeArtifact],
    ) -> Z3VerificationOutput:
        """Verify planned properties against the supplied Python code artifacts."""
        return await asyncio.to_thread(_verify, specification, plan, artifacts)