from unittest.mock import Mock
from uuid import uuid4

import pytest
import z3

from foundry.agents.proof_obligation_builder import (
    ProofObligation,
    ProofObligationBuilder,
    ProofObligationError
)

from foundry.agents.symbolic_translator import (
    SymbolicTranslator,
    SymbolicTranslationError
)

from foundry.schemas.code_artifact import (
    GeneratedFile,
    ModuleCodeArtifact
)

from foundry.schemas.formal_specification import (
    ConstraintType,
    FormalConstraint,
    FormalSpecification
)

from foundry.schemas.verification_property import (
    VerificationTarget,
    VerificationProperty,
    VerificationPlan
)


@pytest.fixture
def builder():
    return ProofObligationBuilder()


@pytest.fixture
def specification():
    return FormalSpecification(
        task_id=uuid4(),
        constraints=[
            FormalConstraint(
                constraint_id="PRE_001",
                description="Input x must be non-negative.",
                expression="(>= x 0)",
                constraint_type=ConstraintType.PRECONDITION,
                variables=["x"]
            ),
            FormalConstraint(
                constraint_id="POST_001",
                description="Result must be non-negative.",
                expression="(>= result 0)",
                constraint_type=ConstraintType.POSTCONDITION,
                variables=["result"]
            )
        ]
    )


@pytest.fixture
def target():
    return VerificationTarget(
        module_name="calculator",
        file_path="calculator.py",
        function_name="calculate",
        parameters=["x"]
    )


@pytest.fixture
def plan(specification, target):
    return VerificationPlan(
        specification_id=specification.specification_id,
        properties=[
            VerificationProperty(
                target=target,
                constraint_id="POST_001",
                precondition_ids=["PRE_001"]
            )
        ]
    )


@pytest.fixture
def artifacts():
    return [
        ModuleCodeArtifact(
            task_id=uuid4(),
            module_name="calculator",
            files=[
                GeneratedFile(
                    file_path="calculator.py",
                    content=(
                        "def calculate(x):\n"
                        "    return x + 1\n"
                    )
                )
            ]
        )
    ]


def check(expression):
    solver = z3.SolverFor("QF_LIA")
    solver.add(expression)

    return solver.check()


def assert_equivalent(actual, expected):
    solver = z3.SolverFor("QF_LIA")
    solver.add(actual != expected)

    assert solver.check() == z3.unsat


def test_build_obligation(
    builder,
    specification,
    plan,
    artifacts
):
    obligations = builder.build(
        specification,
        plan,
        artifacts
    )

    assert len(obligations) == 1

    obligation = obligations[0]

    assert isinstance(obligation, ProofObligation)
    assert obligation.constraint_id == "POST_001"
    assert obligation.property_id == plan.properties[0].property_id
    assert obligation.specification_id == specification.specification_id
    assert obligation.plan_id == plan.plan_id


def test_assumption_binding(
    builder,
    specification,
    plan,
    artifacts
):
    obligation = builder.build(
        specification,
        plan,
        artifacts
    )[0]

    x = obligation.symbolic_function.parameters["x"]

    assert_equivalent(
        obligation.assumptions,
        x >= 0
    )


def test_implementation_relation(
    builder,
    specification,
    plan,
    artifacts
):
    obligation = builder.build(
        specification,
        plan,
        artifacts
    )[0]

    x = obligation.symbolic_function.parameters["x"]
    result = obligation.result_symbol

    assert_equivalent(
        obligation.implementation_relation,
        result == x + 1
    )


def test_postcondition_binding(
    builder,
    specification,
    plan,
    artifacts
):
    obligation = builder.build(
        specification,
        plan,
        artifacts
    )[0]

    assert_equivalent(
        obligation.postcondition,
        obligation.result_symbol >= 0
    )


def test_verification_condition(
    builder,
    specification,
    plan,
    artifacts
):
    obligation = builder.build(
        specification,
        plan,
        artifacts
    )[0]

    assert check(
        z3.Not(obligation.verification_condition())
    ) == z3.unsat


def test_valid_implementation(
    builder,
    specification,
    plan,
    artifacts
):
    obligation = builder.build(
        specification,
        plan,
        artifacts
    )[0]

    assert check(
        obligation.counterexample_condition()
    ) == z3.unsat

    assert check(
        obligation.feasibility_condition()
    ) == z3.sat


def test_invalid_implementation(
    builder,
    specification,
    plan,
    artifacts
):
    artifacts[0].files[0].content = (
        "def calculate(x):\n"
        "    return x - 10\n"
    )

    obligation = builder.build(
        specification,
        plan,
        artifacts
    )[0]

    assert check(
        obligation.counterexample_condition()
    ) == z3.sat


def test_counterexample_model(
    builder,
    specification,
    plan,
    artifacts
):
    artifacts[0].files[0].content = (
        "def calculate(x):\n"
        "    return x - 1\n"
    )

    obligation = builder.build(
        specification,
        plan,
        artifacts
    )[0]

    solver = z3.SolverFor("QF_LIA")

    solver.add(
        obligation.counterexample_condition()
    )

    assert solver.check() == z3.sat

    model = solver.model()

    x = obligation.symbolic_function.parameters["x"]
    result = obligation.result_symbol

    assert model.eval(x).as_long() == 0
    assert model.eval(result).as_long() == -1


def test_without_preconditions(
    builder,
    specification,
    plan,
    artifacts
):
    specification.constraints = [
        specification.constraints[1]
    ]

    plan.properties[0].precondition_ids = []

    obligation = builder.build(
        specification,
        plan,
        artifacts
    )[0]

    assert z3.is_true(obligation.assumptions)

    assert check(
        obligation.counterexample_condition()
    ) == z3.sat


def test_multiple_preconditions(
    builder,
    specification,
    plan,
    artifacts
):
    specification.constraints.append(
        FormalConstraint(
            constraint_id="PRE_002",
            description="Input must not exceed one hundred.",
            expression="(<= x 100)",
            constraint_type=ConstraintType.PRECONDITION,
            variables=["x"]
        )
    )

    plan.properties[0].precondition_ids.append(
        "PRE_002"
    )

    obligation = builder.build(
        specification,
        plan,
        artifacts
    )[0]

    x = obligation.symbolic_function.parameters["x"]

    assert_equivalent(
        obligation.assumptions,
        z3.And(x >= 0, x <= 100)
    )


def test_infeasible_preconditions(
    builder,
    specification,
    plan,
    artifacts
):
    specification.constraints.append(
        FormalConstraint(
            constraint_id="PRE_002",
            description="Input must be less than zero.",
            expression="(< x 0)",
            constraint_type=ConstraintType.PRECONDITION,
            variables=["x"]
        )
    )

    plan.properties[0].precondition_ids.append(
        "PRE_002"
    )

    obligation = builder.build(
        specification,
        plan,
        artifacts
    )[0]

    assert check(
        obligation.feasibility_condition()
    ) == z3.unsat

    # UNSAT counterexample query alone does not prove
    # a property when its assumptions are infeasible.

    assert check(
        obligation.counterexample_condition()
    ) == z3.unsat


def test_postcondition_with_input_variables(
    builder,
    specification,
    plan,
    artifacts
):
    specification.constraints[1].expression = (
        "(= result (+ x 1))"
    )

    specification.constraints[1].variables = [
        "result",
        "x"
    ]

    obligation = builder.build(
        specification,
        plan,
        artifacts
    )[0]

    assert check(
        obligation.counterexample_condition()
    ) == z3.unsat


def test_multiple_properties(
    builder,
    specification,
    plan,
    artifacts,
    target
):
    specification.constraints.append(
        FormalConstraint(
            constraint_id="POST_002",
            description="Result must exceed the input value.",
            expression="(> result x)",
            constraint_type=ConstraintType.POSTCONDITION,
            variables=["result", "x"]
        )
    )

    plan.properties.append(
        VerificationProperty(
            target=target,
            constraint_id="POST_002",
            precondition_ids=["PRE_001"]
        )
    )

    obligations = builder.build(
        specification,
        plan,
        artifacts
    )

    assert len(obligations) == 2

    assert [
        obligation.constraint_id
        for obligation in obligations
    ] == ["POST_001", "POST_002"]

    for obligation in obligations:
        assert check(
            obligation.counterexample_condition()
        ) == z3.unsat


def test_symbolic_translation_cache(
    specification,
    plan,
    artifacts,
    target
):
    specification.constraints.append(
        FormalConstraint(
            constraint_id="POST_002",
            description="Result must exceed the input value.",
            expression="(> result x)",
            constraint_type=ConstraintType.POSTCONDITION,
            variables=["result", "x"]
        )
    )

    plan.properties.append(
        VerificationProperty(
            target=target,
            constraint_id="POST_002",
            precondition_ids=["PRE_001"]
        )
    )

    translator = Mock(
        wraps=SymbolicTranslator()
    )

    builder = ProofObligationBuilder(
        translator=translator
    )

    obligations = builder.build(
        specification,
        plan,
        artifacts
    )

    assert len(obligations) == 2
    assert translator.translate.call_count == 1


def test_missing_source(
    builder,
    specification,
    plan,
    artifacts
):
    plan.properties[0].target.file_path = "missing.py"

    with pytest.raises(
        ProofObligationError,
        match="Verification source not found"
    ):
        builder.build(
            specification,
            plan,
            artifacts
        )


def test_source_ownership_mismatch(
    builder,
    specification,
    plan,
    artifacts
):
    plan.properties[0].target.module_name = "unknown_module"

    with pytest.raises(
        ProofObligationError,
        match="Source ownership mismatch"
    ):
        builder.build(
            specification,
            plan,
            artifacts
        )


def test_missing_function(
    builder,
    specification,
    plan,
    artifacts
):
    plan.properties[0].target.function_name = "missing"

    with pytest.raises(
        SymbolicTranslationError,
        match="Function not found"
    ):
        builder.build(
            specification,
            plan,
            artifacts
        )


def test_specification_identity_mismatch(
    builder,
    specification,
    plan,
    artifacts
):
    plan.specification_id = uuid4()

    with pytest.raises(
        ValueError,
        match="Specification identity mismatch"
    ):
        builder.build(
            specification,
            plan,
            artifacts
        )


def test_unsupported_solver(
    builder,
    specification,
    plan,
    artifacts
):
    specification.solver = "unknown_solver"

    with pytest.raises(ValueError):
        builder.build(
            specification,
            plan,
            artifacts
        )


def test_unsupported_symbolic_code(
    builder,
    specification,
    plan,
    artifacts
):
    artifacts[0].files[0].content = (
        "def calculate(x):\n"
        "    return x * x\n"
    )

    with pytest.raises(
        SymbolicTranslationError,
        match="Nonlinear multiplication"
    ):
        builder.build(
            specification,
            plan,
            artifacts
        )


def test_unbound_constraint_variable(builder):
    constraint = FormalConstraint(
        constraint_id="POST_001",
        description="Result must equal the input value.",
        expression="(= result x)",
        constraint_type=ConstraintType.POSTCONDITION,
        variables=["result", "x"]
    )

    expression = z3.Int("result") == z3.Int("x")

    with pytest.raises(
        ProofObligationError,
        match="Unbound constraint variable: x"
    ):
        builder.bind_constraint(
            constraint,
            expression,
            {"result": z3.Int("result")}
        )


def test_invalid_binding_sort(builder):
    constraint = FormalConstraint(
        constraint_id="POST_001",
        description="Result must be non-negative.",
        expression="(>= result 0)",
        constraint_type=ConstraintType.POSTCONDITION,
        variables=["result"]
    )

    with pytest.raises(
        ProofObligationError,
        match="Invalid symbolic sort"
    ):
        builder.bind_constraint(
            constraint,
            z3.Int("result") >= 0,
            {"result": z3.Bool("invalid")}
        )


def test_duplicate_artifact_paths(
    builder,
    specification,
    plan,
    artifacts
):
    artifacts.append(
        ModuleCodeArtifact(
            task_id=uuid4(),
            module_name="another_module",
            files=[
                GeneratedFile(
                    file_path="calculator.py",
                    content="def calculate(x):\n    return x\n"
                )
            ]
        )
    )

    with pytest.raises(ValueError):
        builder.build(
            specification,
            plan,
            artifacts
        )


def test_input_immutability(
    builder,
    specification,
    plan,
    artifacts
):
    original_specification = specification.model_copy(
        deep=True
    )

    original_plan = plan.model_copy(deep=True)

    original_artifacts = [
        artifact.model_copy(deep=True)
        for artifact in artifacts
    ]

    builder.build(
        specification,
        plan,
        artifacts
    )

    assert specification == original_specification
    assert plan == original_plan
    assert artifacts == original_artifacts


def test_obligation_isolation(
    builder,
    specification,
    plan,
    artifacts
):
    original_plan = plan.model_copy(deep=True)

    obligation = builder.build(
        specification,
        plan,
        artifacts
    )[0]

    obligation.property.target.parameters.append("y")

    obligation.symbolic_function.target.parameters.append(
        "z"
    )

    obligation.symbolic_function.parameters["extra"] = (
        z3.Int("extra")
    )

    assert plan == original_plan
