from foundry.graph.state import FoundryState
from foundry.schemas.requirements import RequirementInput


class FoundryStateFactory:

    @staticmethod
    def create_initial_state(
        requirement: RequirementInput
    ) -> FoundryState:

        return FoundryState(

            requirement=requirement,

            architecture=None,

            formal_specification=None,

            tasks={},

            agent_results={},

            verification_reports={},

            current_stage="initialization",

            workflow_status="initialized",

            retry_count=0,

            errors=[],

            human_approved=None,
            
            sandbox_reports={}
        )