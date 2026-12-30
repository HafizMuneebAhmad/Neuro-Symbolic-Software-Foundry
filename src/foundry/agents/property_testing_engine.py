from dataclasses import dataclass
from enum import Enum
from uuid import UUID

import z3

from hypothesis import find, settings, strategies as st
from hypothesis.errors import NoSuchExample

from foundry.agents.concrete_evaluator import ConcreteEvaluator
from foundry.agents.proof_obligation_builder import ProofObligation


class PropertyTestingStatus(str, Enum):
    NO_COUNTEREXAMPLE = "no_counterexample"
    COUNTEREXAMPLE = "counterexample"
    TRANSLATION_MISMATCH = "translation_mismatch"
    NO_VALID_INPUT = "no_valid_input"


@dataclass(frozen=True)
class PropertyTestingResult:
    specification_id: UUID
    plan_id: UUID
    property_id: UUID
    constraint_id: str
    status: PropertyTestingStatus
    tested_examples: int
    valid_examples: int
    counterexample: dict[str, int] | None = None
    actual_result: int | None = None
    symbolic_result: int | None = None


class PropertyTestingEngine:

    def __init__(
        self,
        max_examples: int = 100,
        min_value: int = -1000,
        max_value: int = 1000,
        evaluator: ConcreteEvaluator | None = None
    ):

        if max_examples < 1:
            raise ValueError(
                "Maximum examples must be positive."
            )

        if min_value > max_value:
            raise ValueError(
                "Invalid integer input range."
            )

        self.max_examples = max_examples
        self.min_value = min_value
        self.max_value = max_value

        self.evaluator = (
            evaluator
            if evaluator is not None
            else ConcreteEvaluator()
        )

    def build_strategy(
        self,
        obligation: ProofObligation
    ):

        return st.fixed_dictionaries({
            name: st.integers(
                min_value=self.min_value,
                max_value=self.max_value
            )
            for name in
            obligation.symbolic_function.parameters
        })

    def check(
        self,
        obligation: ProofObligation,
        source: str
    ) -> PropertyTestingResult:

        function = self.evaluator.prepare(
            source,
            obligation.property.target
        )

        strategy = self.build_strategy(obligation)

        tested_inputs = set()
        valid_inputs = set()

        def inspect(inputs):

            identity = tuple(sorted(inputs.items()))

            tested_inputs.add(identity)

            if not self.satisfies_assumptions(
                obligation,
                inputs
            ):
                return None, None, None

            valid_inputs.add(identity)

            try:
                actual_result = self.evaluator.evaluate(function, inputs)
            except Exception:
                return (PropertyTestingStatus.COUNTEREXAMPLE, None, None)

            symbolic_result = self.evaluate_symbolic_result(
                obligation,
                inputs
            )

            if (
                actual_result != symbolic_result
                or not self.evaluate_boolean(
                    obligation.implementation_relation,
                    self.build_substitutions(
                        obligation,
                        inputs,
                        actual_result
                    )
                )
            ):
                return (
                    PropertyTestingStatus.TRANSLATION_MISMATCH,
                    actual_result,
                    symbolic_result
                )

            if not self.satisfies_postcondition(
                obligation,
                inputs,
                actual_result
            ):
                return (
                    PropertyTestingStatus.COUNTEREXAMPLE,
                    actual_result,
                    symbolic_result
                )

            return None, actual_result, symbolic_result

        def violates_property(inputs):
            status, _, _ = inspect(inputs)

            return status is not None

        try:

            counterexample = find(
                strategy,
                violates_property,
                settings=settings(
                    max_examples=self.max_examples,
                    database=None,
                    derandomize=True,
                    deadline=None
                )
            )

        except NoSuchExample:

            # Absence of a sampled counterexample is not a proof.

            status = (
                PropertyTestingStatus.NO_COUNTEREXAMPLE
                if valid_inputs
                else PropertyTestingStatus.NO_VALID_INPUT
            )

            return PropertyTestingResult(
                specification_id=obligation.specification_id,
                plan_id=obligation.plan_id,
                property_id=obligation.property_id,
                constraint_id=obligation.constraint_id,
                status=status,
                tested_examples=len(tested_inputs),
                valid_examples=len(valid_inputs)
            )

        status, actual_result, symbolic_result = inspect(
            counterexample
        )

        if status is None:
            raise RuntimeError(
                "Counterexample could not be reproduced."
            )

        if actual_result is None:
            return PropertyTestingResult(
                specification_id=obligation.specification_id,
                plan_id=obligation.plan_id,
                property_id=obligation.property_id,
                constraint_id=obligation.constraint_id,
                status=PropertyTestingStatus.COUNTEREXAMPLE,
                tested_examples=len(tested_inputs),
                valid_examples=len(valid_inputs),
                counterexample=counterexample,
            )

        return PropertyTestingResult(
            specification_id=obligation.specification_id,
            plan_id=obligation.plan_id,
            property_id=obligation.property_id,
            constraint_id=obligation.constraint_id,
            status=status,
            tested_examples=len(tested_inputs),
            valid_examples=len(valid_inputs),
            counterexample=counterexample,
            actual_result=actual_result,
            symbolic_result=symbolic_result
        )

    @staticmethod
    def build_substitutions(
        obligation: ProofObligation,
        inputs: dict[str, int],
        actual_result: int | None = None
    ) -> list[tuple[z3.ExprRef, z3.ExprRef]]:

        parameters = obligation.symbolic_function.parameters

        if set(inputs) != set(parameters):
            raise ValueError(
                "Symbolic parameter mismatch."
            )

        substitutions = [
            (
                parameters[name],
                z3.IntVal(value)
            )
            for name, value in inputs.items()
        ]

        if actual_result is not None:
            substitutions.append(
                (
                    obligation.result_symbol,
                    z3.IntVal(actual_result)
                )
            )

        return substitutions

    @staticmethod
    def evaluate_boolean(
        expression: z3.BoolRef,
        substitutions: list[tuple[z3.ExprRef, z3.ExprRef]]
    ) -> bool:

        if substitutions:
            expression = z3.substitute(
                expression,
                *substitutions
            )

        value = z3.simplify(expression)

        if z3.is_true(value):
            return True

        if z3.is_false(value):
            return False

        raise ValueError(
            "Unresolved symbolic Boolean expression."
        )

    def satisfies_assumptions(
        self,
        obligation: ProofObligation,
        inputs: dict[str, int]
    ) -> bool:

        return self.evaluate_boolean(
            obligation.assumptions,
            self.build_substitutions(
                obligation,
                inputs
            )
        )

    def satisfies_postcondition(
        self,
        obligation: ProofObligation,
        inputs: dict[str, int],
        actual_result: int
    ) -> bool:

        return self.evaluate_boolean(
            obligation.postcondition,
            self.build_substitutions(
                obligation,
                inputs,
                actual_result
            )
        )

    def evaluate_symbolic_result(
        self,
        obligation: ProofObligation,
        inputs: dict[str, int]
    ) -> int:

        substitutions = self.build_substitutions(
            obligation,
            inputs
        )

        expression = obligation.symbolic_function.result

        if substitutions:
            expression = z3.substitute(
                expression,
                *substitutions
            )

        value = z3.simplify(expression)

        if not z3.is_int_value(value):
            raise ValueError(
                "Unresolved symbolic integer result."
            )

        return value.as_long()
