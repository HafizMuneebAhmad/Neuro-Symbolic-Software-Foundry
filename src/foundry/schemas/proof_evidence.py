from typing import Literal
from uuid import UUID

from pydantic import Field

from foundry.schemas.base import FoundryBaseModel


class ProofEvidenceIdentity(FoundryBaseModel):
    specification_id: UUID
    plan_id: UUID
    property_id: UUID
    constraint_id: str


class CounterexampleEvidence(ProofEvidenceIdentity):
    inputs: dict[str, int]
    actual_result: int
    assumptions_satisfied: Literal[True] = True
    implementation_satisfied: Literal[True] = True
    postcondition_satisfied: Literal[False] = False


class ProofCertificate(ProofEvidenceIdentity):
    certificate_type: Literal["solver_replay_v1"] = "solver_replay_v1"
    solver: Literal["z3"] = "z3"
    theory: Literal["QF_LIA"] = "QF_LIA"
    solver_version: str
    feasibility_query: str = Field(min_length=1)
    counterexample_query: str = Field(min_length=1)
    feasibility_status: Literal["sat"] = "sat"
    counterexample_status: Literal["unsat"] = "unsat"
    digest: str = Field(pattern=r"^[a-f0-9]{64}$")
