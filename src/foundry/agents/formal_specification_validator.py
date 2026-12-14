from foundry.agents.constraint_consistency import (
    ConstraintConsistencyAnalyzer
)
from foundry.schemas.formal_specification import FormalSpecification
from foundry.schemas.verification_report import SolverStatus


class FormalSpecificationOutputValidator:

    def __init__(self, timeout_ms: int = 1000):
        self.analyzer = ConstraintConsistencyAnalyzer(timeout_ms)

    def validate(
        self,
        specification: FormalSpecification
    ) -> dict[str, str]:

        statuses = self.analyzer.analyze(specification)

        invalid = {
            constraint_id: status.value
            for constraint_id, status in statuses.items()
            if status != SolverStatus.SAT
        }

        if invalid:
            raise ValueError(
                f"Constraint consistency check failed: {invalid}"
            )

        return {
            constraint_id: status.value
            for constraint_id, status in statuses.items()
        }