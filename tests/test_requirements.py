
from foundry.schemas.requirements import RequirementInput


def test_requirement_input():

    requirement = RequirementInput(
        description="Build a secure authentication system",
        target_language="python",
        constraints=[
            "Use JWT authentication",
            "Follow secure coding practices"
        ],
        acceptance_criteria=[
            "Users can authenticate successfully",
            "Invalid tokens must be rejected"
        ]
    )

    assert requirement.target_language == "python"
    assert len(requirement.acceptance_criteria) == 2
    assert requirement.request_id is not None


def test_extra_fields_rejected():

    try:
        RequirementInput(
            description="Build an authentication system",
            acceptance_criteria=["Authentication works"],
            unexpected_field="invalid"
        )
    except ValueError:
        return

    raise AssertionError("Unexpected field was accepted")
