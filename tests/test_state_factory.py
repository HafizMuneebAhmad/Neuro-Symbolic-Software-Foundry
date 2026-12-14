from foundry.graph.state_factory import FoundryStateFactory

from foundry.schemas.requirements import RequirementInput


def create_requirement():

    return RequirementInput(
        description="Build a secure authentication system",

        target_language="python",

        constraints=[
            "Use JWT authentication"
        ],

        acceptance_criteria=[
            "Users can authenticate",
            "Invalid tokens must be rejected"
        ]
    )


def test_initial_state_creation():

    requirement = create_requirement()

    state = FoundryStateFactory.create_initial_state(
        requirement
    )

    assert state["requirement"] == requirement
    assert state["current_stage"] == "initialization"
    assert state["workflow_status"] == "initialized"


def test_empty_execution_records():

    state = FoundryStateFactory.create_initial_state(
        create_requirement()
    )

    assert state["tasks"] == {}
    assert state["agent_results"] == {}
    assert state["verification_reports"] == {}


def test_initial_counters():

    state = FoundryStateFactory.create_initial_state(
        create_requirement()
    )

    assert state["retry_count"] == 0
    assert state["errors"] == []
    assert state["human_approved"] is None


def test_independent_state_instances():

    state_1 = FoundryStateFactory.create_initial_state(
        create_requirement()
    )

    state_2 = FoundryStateFactory.create_initial_state(
        create_requirement()
    )

    state_1["errors"].append("Test error")

    assert state_2["errors"] == []