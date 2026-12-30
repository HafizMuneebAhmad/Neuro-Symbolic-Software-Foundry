from dataclasses import dataclass
from uuid import UUID

import z3

from foundry.agents.code_artifact_collector import CodeArtifactCollector
from foundry.agents.code_file_validator import CodeFileValidator
from foundry.agents.constraint_compiler import ConstraintCompiler
from foundry.agents.constraint_validator import ConstraintSemanticValidator

from foundry.agents.symbolic_translator import (
    SymbolicTranslator,
    SymbolicFunction
)

from foundry.schemas.code_artifact import ModuleCodeArtifact

from foundry.schemas.formal_specification import (
    FormalConstraint,
    FormalSpecification
)

from foundry.schemas.verification_property import (
    VerificationPlan,
    VerificationProperty
)


class ProofObligationError(ValueError):
    pass


@dataclass(frozen=True)
class ProofObligation:
    specification_id: UUID
    plan_id: UUID
    property: VerificationProperty
    symbolic_function: SymbolicFunction
    assumptions: z3.BoolRef
    implementation_relation: z3.BoolRef
    postcondition: z3.BoolRef
    result_symbol: z3.ArithRef

    @property
    def property_id(self) -> UUID:
        return self.property.property_id

    @property
    def constraint_id(self) -> str:
        return self.property.constraint_id

    def verification_condition(self) -> z3.BoolRef:
        return z3.Implies(
            z3.And(
                self.assumptions,
                self.implementation_relation
            ),
            self.postcondition
        )

    def counterexample_condition(self) -> z3.BoolRef:
        return z3.And(
            self.assumptions,
            self.implementation_relation,
            z3.Not(self.postcondition)
        )

    def feasibility_condition(self) -> z3.BoolRef:
        return z3.And(
            self.assumptions,
            self.implementation_relation
        )


class ProofObligationBuilder:

    def __init__(
        self,
        translator: SymbolicTranslator | None = None
    ):
        self.translator = (
            translator
            if translator is not None
            else SymbolicTranslator()
        )

    def build(
        self,
        specification: FormalSpecification,
        plan: VerificationPlan,
        artifacts: list[ModuleCodeArtifact]
    ) -> list[ProofObligation]:

        specification = FormalSpecification.model_validate(
            specification.model_dump(mode="python")
        )

        plan = VerificationPlan.model_validate(
            plan.model_dump(mode="python")
        )

        ConstraintSemanticValidator.validate(specification)
        plan.validate_against(specification)

        project_files = CodeArtifactCollector.assemble(
            artifacts
        )

        file_ownership = self.build_file_ownership(
            artifacts
        )

        constraints = {
            constraint.constraint_id: constraint
            for constraint in specification.constraints
        }

        compiled_constraints = {
            constraint_id: ConstraintCompiler.compile(constraint)
            for constraint_id, constraint in constraints.items()
        }

        symbolic_cache: dict[
            tuple[str, str, str, tuple[str, ...]],
            SymbolicFunction
        ] = {}

        obligations = []

        for prop in plan.properties:

            source = self.resolve_source(
                prop,
                project_files,
                file_ownership
            )

            target_key = (*prop.target.identity(), tuple(sorted(prop.precondition_ids)))

            if target_key not in symbolic_cache:
                symbolic_cache[target_key] = (
                    self.translator.translate(
                        source,
                        prop.target,
                        assumptions=z3.And(*[compiled_constraints[key] for key in prop.precondition_ids]),
                    )
                )

            symbolic_function = symbolic_cache[target_key]

            obligation = self.build_obligation(
                specification_id=specification.specification_id,
                plan_id=plan.plan_id,
                prop=prop,
                symbolic_function=symbolic_function,
                constraints=constraints,
                compiled_constraints=compiled_constraints
            )

            obligations.append(obligation)

        return obligations

    @staticmethod
    def build_file_ownership(
        artifacts: list[ModuleCodeArtifact]
    ) -> dict[str, str]:

        ownership = {}

        for artifact in artifacts:
            for generated_file in artifact.files:

                path = CodeFileValidator.normalize_path(
                    generated_file.file_path
                )

                if path in ownership:
                    raise ProofObligationError(
                        f"Duplicate source ownership: {path}"
                    )

                ownership[path] = artifact.module_name

        return ownership

    @staticmethod
    def resolve_source(
        prop: VerificationProperty,
        project_files: dict[str, str],
        file_ownership: dict[str, str]
    ) -> str:

        target = prop.target

        path = CodeFileValidator.normalize_path(
            target.file_path
        )

        if path not in project_files:
            raise ProofObligationError(
                f"Verification source not found: {path}"
            )

        if file_ownership.get(path) != target.module_name:
            raise ProofObligationError(
                f"Source ownership mismatch: {path}"
            )

        return project_files[path]

    def build_obligation(
        self,
        specification_id: UUID,
        plan_id: UUID,
        prop: VerificationProperty,
        symbolic_function: SymbolicFunction,
        constraints: dict[str, FormalConstraint],
        compiled_constraints: dict[str, z3.BoolRef]
    ) -> ProofObligation:

        result_symbol = z3.Int("result")

        parameter_bindings = dict(
            symbolic_function.parameters
        )

        preconditions = []

        for constraint_id in prop.precondition_ids:

            constraint = constraints[constraint_id]

            expression = self.bind_constraint(
                constraint,
                compiled_constraints[constraint_id],
                parameter_bindings
            )

            preconditions.append(expression)

        assumptions = (
            z3.And(*preconditions)
            if preconditions
            else z3.BoolVal(True)
        )

        postcondition_bindings = {
            **parameter_bindings,
            "result": result_symbol
        }

        postcondition = self.bind_constraint(
            constraints[prop.constraint_id],
            compiled_constraints[prop.constraint_id],
            postcondition_bindings
        )

        implementation_relation = (
            result_symbol == symbolic_function.result
        )

        return ProofObligation(
            specification_id=specification_id,
            plan_id=plan_id,
            property=prop.model_copy(deep=True),
            symbolic_function=SymbolicFunction(
                target=symbolic_function.target.model_copy(
                    deep=True
                ),
                parameters=dict(symbolic_function.parameters),
                result=symbolic_function.result
            ),
            assumptions=z3.simplify(assumptions),
            implementation_relation=z3.simplify(
                implementation_relation
            ),
            postcondition=z3.simplify(postcondition),
            result_symbol=result_symbol
        )

    @staticmethod
    def bind_constraint(
        constraint: FormalConstraint,
        expression: z3.BoolRef,
        bindings: dict[str, z3.ArithRef]
    ) -> z3.BoolRef:

        substitutions = []

        for variable in constraint.variables:

            if variable not in bindings:
                raise ProofObligationError(
                    f"Unbound constraint variable: {variable}"
                )

            symbolic_value = bindings[variable]

            if not z3.is_int(symbolic_value):
                raise ProofObligationError(
                    f"Invalid symbolic sort: {variable}"
                )

            substitutions.append(
                (
                    z3.Int(variable),
                    symbolic_value
                )
            )

        bound_expression = (
            z3.substitute(expression, *substitutions)
            if substitutions
            else expression
        )

        if not z3.is_bool(bound_expression):
            raise ProofObligationError(
                "Proof obligation must be Boolean."
            )

        return bound_expression
