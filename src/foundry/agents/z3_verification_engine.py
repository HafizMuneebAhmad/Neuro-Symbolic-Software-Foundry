from dataclasses import dataclass
from enum import Enum
from time import perf_counter
from uuid import UUID

import z3

from foundry.agents.proof_obligation_builder import ProofObligation


class ProofStatus(str, Enum):
    PROVEN = "proven"
    DISPROVEN = "disproven"
    INFEASIBLE = "infeasible"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class ProofCheckResult:
    specification_id: UUID
    plan_id: UUID
    property_id: UUID
    constraint_id: str
    status: ProofStatus
    feasibility_status: str
    counterexample_status: str | None
    execution_time_ms: float
    model: z3.ModelRef | None = None
    reason: str | None = None
    solver_attempts: int = 1
    attempt_timeouts_ms: tuple[int, ...] = ()


    @property
    def is_proven(self) -> bool:
        return self.status == ProofStatus.PROVEN

    @property
    def has_counterexample(self) -> bool:
        return (
            self.status == ProofStatus.DISPROVEN
            and self.model is not None
        )


class Z3VerificationEngine:

    def __init__(
        self,
        timeout_ms: int = 5000
    ):
        if timeout_ms < 1:
            raise ValueError(
                "Solver timeout must be positive."
            )

        self.timeout_ms = timeout_ms

    def create_solver(self) -> z3.Solver:
        solver = z3.SolverFor("QF_LIA")

        solver.set(
            timeout=self.timeout_ms
        )

        return solver

    def verify(
        self,
        obligation: ProofObligation
    ) -> ProofCheckResult:

        started_at = perf_counter()

        solver = self.create_solver()

        # Stage 1: Reject vacuous proofs.

        solver.add(
            obligation.feasibility_condition()
        )

        feasibility = solver.check()

        if feasibility == z3.unsat:
            return self.build_result(
                obligation=obligation,
                status=ProofStatus.INFEASIBLE,
                feasibility_status="unsat",
                started_at=started_at,
                reason="Proof assumptions are infeasible."
            )

        if feasibility != z3.sat:
            return self.build_result(
                obligation=obligation,
                status=ProofStatus.UNKNOWN,
                feasibility_status="unknown",
                started_at=started_at,
                reason=(
                    f"Feasibility check: "
                    f"{solver.reason_unknown()}"
                )
            )

        # Stage 2: Search for a counterexample.
        # Existing feasibility constraints remain active.

        solver.add(
            z3.Not(obligation.postcondition)
        )

        counterexample = solver.check()

        if counterexample == z3.unsat:
            return self.build_result(
                obligation=obligation,
                status=ProofStatus.PROVEN,
                feasibility_status="sat",
                counterexample_status="unsat",
                started_at=started_at
            )

        if counterexample == z3.sat:
            return self.build_result(
                obligation=obligation,
                status=ProofStatus.DISPROVEN,
                feasibility_status="sat",
                counterexample_status="sat",
                started_at=started_at,
                model=solver.model(),
                reason="Counterexample found."
            )

        return self.build_result(
            obligation=obligation,
            status=ProofStatus.UNKNOWN,
            feasibility_status="sat",
            counterexample_status="unknown",
            started_at=started_at,
            reason=(
                f"Counterexample check: "
                f"{solver.reason_unknown()}"
            )
        )

    def verify_all(
        self,
        obligations: list[ProofObligation]
    ) -> list[ProofCheckResult]:

        self.validate_obligations(obligations)

        return [
            self.verify(obligation)
            for obligation in obligations
        ]

    @staticmethod
    def validate_obligations(
        obligations: list[ProofObligation]
    ) -> None:

        if not obligations:
            raise ValueError(
                "At least one proof obligation is required."
            )

        specification_id = obligations[0].specification_id
        plan_id = obligations[0].plan_id

        property_ids = set()

        for obligation in obligations:

            if obligation.specification_id != specification_id:
                raise ValueError(
                    "Mixed specification identities."
                )

            if obligation.plan_id != plan_id:
                raise ValueError(
                    "Mixed verification plan identities."
                )

            if obligation.property_id in property_ids:
                raise ValueError(
                    "Duplicate proof obligation."
                )

            property_ids.add(
                obligation.property_id
            )

    @staticmethod
    def build_result(
        obligation: ProofObligation,
        status: ProofStatus,
        feasibility_status: str,
        started_at: float,
        counterexample_status: str | None = None,
        model: z3.ModelRef | None = None,
        reason: str | None = None
    ) -> ProofCheckResult:

        execution_time_ms = (
            perf_counter() - started_at
        ) * 1000

        return ProofCheckResult(
            specification_id=obligation.specification_id,
            plan_id=obligation.plan_id,
            property_id=obligation.property_id,
            constraint_id=obligation.constraint_id,
            status=status,
            feasibility_status=feasibility_status,
            counterexample_status=counterexample_status,
            execution_time_ms=execution_time_ms,
            model=model,
            reason=reason
        )
