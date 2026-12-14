import z3

from foundry.agents.constraint_compiler import ConstraintCompiler
from foundry.agents.constraint_validator import (
    ConstraintSemanticValidator
)
from foundry.schemas.formal_specification import (
    FormalSpecification,
    FormalConstraint
)
from foundry.schemas.verification_report import SolverStatus


class ConstraintConsistencyAnalyzer:

    def __init__(self, timeout_ms: int = 1000):
        if timeout_ms <= 0:
            raise ValueError("Solver timeout must be positive")

        self.timeout_ms = timeout_ms

    def create_solver(self) -> z3.Solver:
        solver = z3.SolverFor("QF_LIA")
        solver.set(timeout=self.timeout_ms)

        return solver

    @staticmethod
    def resolve_status(result: z3.CheckSatResult) -> SolverStatus:
        if result == z3.sat:
            return SolverStatus.SAT

        if result == z3.unsat:
            return SolverStatus.UNSAT

        return SolverStatus.UNKNOWN

    def check_constraint(
        self,
        constraint: FormalConstraint
    ) -> SolverStatus:

        return self.check_group([constraint])

    def check_group(
        self,
        constraints: list[FormalConstraint]
    ) -> SolverStatus:

        if not constraints:
            raise ValueError("Constraint group cannot be empty")

        solver = self.create_solver()

        for constraint in constraints:
            expression = ConstraintCompiler.compile(constraint)
            solver.add(expression)

        return self.resolve_status(solver.check())

    def analyze(
        self,
        specification: FormalSpecification
    ) -> dict[str, SolverStatus]:

        ConstraintSemanticValidator.validate(specification)

        return {
            constraint.constraint_id: self.check_constraint(constraint)
            for constraint in specification.constraints
        }