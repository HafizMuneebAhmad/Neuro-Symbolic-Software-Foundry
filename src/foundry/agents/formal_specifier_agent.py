import json
from time import perf_counter

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import SystemMessage, HumanMessage

from foundry.agents.base_agent import BaseAgent
from foundry.schemas.agent_task import AgentTask, AgentRole
from foundry.schemas.agent_result import AgentResult, AgentResultStatus
from foundry.schemas.requirements import RequirementInput
from foundry.schemas.architecture import ArchitectureSchema
from foundry.schemas.formal_specification import FormalSpecification
from foundry.schemas.formal_specification_draft import (
    FormalSpecificationDraft
)
from foundry.agents.formal_specification_validator import (
    FormalSpecificationOutputValidator
)


class FormalSpecifierAgent(BaseAgent):

    SYSTEM_PROMPT = """
    You are a formal verification engineer.

    Transform software requirements and architecture into
    mathematical constraints.

    Rules:
    - Generate preconditions and postconditions only. Invariants and general
      constraints are not supported by the verification plan.
    - Use SMT-LIB2 Boolean expressions.
    - Use QF_LIA logic and integer variables only.
    - Only add preconditions stated in the requirements; inputs are otherwise
      unconstrained mathematical integers.
    - A requirement covering every integer means no finite input bounds.
    - Every constraint must have a unique constraint_id.
    - Explicitly list all variables used in each expression.
    - Avoid quantifiers and nonlinear arithmetic.
    - Do not generate declarations or solver commands.
    - Do not generate executable Python code.
    - Cover the supplied acceptance criteria.

    Example expression:
    (>= account_balance 0)

    Return only structured formal constraints.
    """

    def __init__(self, model: BaseChatModel):
        self.model = model.with_structured_output(
            FormalSpecificationDraft
        )
        self.validator = FormalSpecificationOutputValidator()

    @property
    def role(self) -> AgentRole:
        return AgentRole.FORMAL_SPECIFIER

    async def execute(self, task: AgentTask) -> AgentResult:
        self.validate_task(task)

        started = perf_counter()

        requirement = RequirementInput.model_validate(
            task.input_data["requirement"]
        )

        architecture = ArchitectureSchema.model_validate(
            task.input_data["architecture"]
        )

        payload = {
            "requirement": requirement.model_dump(mode="json"),
            "architecture": architecture.model_dump(mode="json")
        }

        messages = [
            SystemMessage(content=self.SYSTEM_PROMPT),
            HumanMessage(content=json.dumps(payload))
        ]

        response = await self.model.ainvoke(messages)

        if isinstance(response, FormalSpecificationDraft):
            response = response.model_dump(mode="python")

        draft = FormalSpecificationDraft.model_validate(response)

        specification = FormalSpecification(
            task_id=task.task_id,
            constraints=draft.constraints
        )
        
        constraint_consistency = self.validator.validate(specification)

        return AgentResult(
            task_id=task.task_id,
            agent=self.role,
            status=AgentResultStatus.SUCCESS,
            output_data={
                "formal_specification": specification.model_dump(
                    mode="json"
                ),
                "constraint_consistency": constraint_consistency
            },
            execution_time_ms=(perf_counter() - started) * 1000
        )