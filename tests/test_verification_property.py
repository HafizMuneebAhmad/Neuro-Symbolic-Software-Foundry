from uuid import uuid4

import pytest
from pydantic import ValidationError

from foundry.schemas.verification_property import (
    VerificationTarget,
    VerificationProperty,
    VerificationPlan
)

from foundry.schemas.formal_specification import (
    FormalConstraint,
    FormalSpecification,
    ConstraintType
)


@pytest.fixture
def target():
    return VerificationTarget(
        module_name="calculator",
        file_path="calculator.py",
        function_name="calculate",
        parameters=["x", "y"]
    )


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
                description="Result must equal the sum of inputs.",
                expression="(= result (+ x y))",
                constraint_type=ConstraintType.POSTCONDITION,
                variables=["result", "x", "y"]
            )
        ]
    )


@pytest.fixture
def verification_property(target):
    return VerificationProperty(
        target=target,
        constraint_id="POST_001",
        precondition_ids=["PRE_001"]
    )


@pytest.fixture
def plan(specification, verification_property):
    return VerificationPlan(
        specification_id=specification.specification_id,
        properties=[verification_property]
    )


def test_valid_target(target):
    assert target.identity() == (
        "calculator",
        "calculator.py",
        "calculate"
    )

    assert target.parameters == ["x", "y"]


@pytest.mark.parametrize(
    "file_path",
    [
        "../calculator.py",
        "/calculator.py",
        "C:/calculator.py",
        "src/../calculator.py",
        "src\\calculator.py",
        "calculator.js",
        "src//calculator.py"
    ]
)
def test_invalid_file_paths(file_path):
    with pytest.raises(ValidationError):
        VerificationTarget(
            module_name="calculator",
            file_path=file_path,
            function_name="calculate",
            parameters=["x"]
        )


@pytest.mark.parametrize(
    "function_name",
    ["calculate-value", "123calculate", "return", "Calculator.run"]
)
def test_invalid_function_names(function_name):
    with pytest.raises(ValidationError):
        VerificationTarget(
            module_name="calculator",
            file_path="calculator.py",
            function_name=function_name,
            parameters=["x"]
        )


@pytest.mark.parametrize(
    "parameters",
    [
        ["x", "x"],
        ["result"],
        ["return"],
        ["1x"],
        ["x-value"]
    ]
)
def test_invalid_parameters(parameters):
    with pytest.raises(ValidationError):
        VerificationTarget(
            module_name="calculator",
            file_path="calculator.py",
            function_name="calculate",
            parameters=parameters
        )


def test_valid_property(verification_property):
    assert verification_property.constraint_id == "POST_001"
    assert verification_property.precondition_ids == ["PRE_001"]


def test_duplicate_preconditions(target):
    with pytest.raises(ValidationError):
        VerificationProperty(
            target=target,
            constraint_id="POST_001",
            precondition_ids=["PRE_001", "PRE_001"]
        )


def test_self_reference(target):
    with pytest.raises(ValidationError):
        VerificationProperty(
            target=target,
            constraint_id="POST_001",
            precondition_ids=["POST_001"]
        )


def test_valid_plan(plan, specification):
    plan.validate_against(specification)


def test_empty_plan(specification):
    with pytest.raises(ValidationError):
        VerificationPlan(
            specification_id=specification.specification_id,
            properties=[]
        )


def test_duplicate_property_id(
    specification,
    verification_property
):
    with pytest.raises(
        ValidationError,
        match="Duplicate property ID"
    ):
        VerificationPlan(
            specification_id=specification.specification_id,
            properties=[
                verification_property,
                verification_property.model_copy(deep=True)
            ]
        )


def test_duplicate_target_constraint(
    specification,
    verification_property
):
    duplicate = verification_property.model_copy(
        deep=True,
        update={"property_id": uuid4()}
    )

    with pytest.raises(
        ValidationError,
        match="Duplicate target constraint"
    ):
        VerificationPlan(
            specification_id=specification.specification_id,
            properties=[verification_property, duplicate]
        )


def test_inconsistent_target_configuration(
    specification,
    verification_property
):
    second = VerificationProperty(
        target=verification_property.target,
        constraint_id="POST_002",
        precondition_ids=[]
    )

    with pytest.raises(
        ValidationError,
        match="Inconsistent verification target"
    ):
        VerificationPlan(
            specification_id=specification.specification_id,
            properties=[verification_property, second]
        )


def test_specification_identity_mismatch(plan, specification):
    plan.specification_id = uuid4()

    with pytest.raises(
        ValueError,
        match="Specification identity mismatch"
    ):
        plan.validate_against(specification)


def test_unknown_constraint(plan, specification):
    plan.properties[0].constraint_id = "POST_UNKNOWN"

    with pytest.raises(ValueError, match="Unknown constraint"):
        plan.validate_against(specification)


def test_unknown_precondition(plan, specification):
    plan.properties[0].precondition_ids = ["PRE_UNKNOWN"]

    with pytest.raises(ValueError, match="Unknown precondition"):
        plan.validate_against(specification)


def test_invalid_constraint_type(plan, specification):
    plan.properties[0].precondition_ids = []
    plan.properties[0].constraint_id = "PRE_001"

    with pytest.raises(
        ValueError,
        match="must reference a postcondition"
    ):
        plan.validate_against(specification)


def test_unbound_postcondition_variables(plan, specification):
    plan.properties[0].target.parameters = ["x"]

    with pytest.raises(
        ValueError,
        match="Unbound postcondition variables"
    ):
        plan.validate_against(specification)


def test_unbound_precondition_variables(plan, specification):
    specification.constraints[0].variables = ["unknown"]

    with pytest.raises(
        ValueError,
        match="Unbound precondition variables"
    ):
        plan.validate_against(specification)


def test_incomplete_postcondition_coverage(plan, specification):
    specification.constraints.append(
        FormalConstraint(
            constraint_id="POST_002",
            description="Result must be greater than input x.",
            expression="(>= result x)",
            constraint_type=ConstraintType.POSTCONDITION,
            variables=["result", "x"]
        )
    )

    with pytest.raises(
        ValueError,
        match="Incomplete postcondition coverage"
    ):
        plan.validate_against(specification)


def test_incomplete_precondition_coverage(plan, specification):
    plan.properties[0].precondition_ids = []

    with pytest.raises(
        ValueError,
        match="Incomplete precondition coverage"
    ):
        plan.validate_against(specification)


def test_unsupported_constraint(plan, specification):
    specification.constraints.append(
        FormalConstraint(
            constraint_id="INV_001",
            description="Input must remain unchanged.",
            expression="(>= x 0)",
            constraint_type=ConstraintType.INVARIANT,
            variables=["x"]
        )
    )

    with pytest.raises(ValueError, match="Unsupported constraint"):
        plan.validate_against(specification)


def test_plan_serialization(plan):
    restored = VerificationPlan.model_validate(
        plan.model_dump(mode="json")
    )

    assert restored == plan


def test_plan_validation_immutability(plan, specification):
    original_plan = plan.model_copy(deep=True)
    original_specification = specification.model_copy(deep=True)

    plan.validate_against(specification)

    assert plan == original_plan
    assert specification == original_specification

