from time import perf_counter

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import SystemMessage, HumanMessage

from foundry.agents.base_agent import BaseAgent
from foundry.schemas.agent_task import AgentTask, AgentRole
from foundry.schemas.agent_result import AgentResult, AgentResultStatus
from foundry.schemas.requirements import RequirementInput
from foundry.schemas.architecture import ArchitectureSchema

from foundry.agents.architecture_validator import (
    ArchitectureSemanticValidator
)
from foundry.agents.architecture_dependency import (
    ArchitectureDependencyAnalyzer
)


class ArchitectAgent(BaseAgent):

    SYSTEM_PROMPT = """
    You are a senior software architect.

    Transform the supplied software requirements into a modular
    architecture.

    Rules:
    - Follow all requirements and acceptance criteria.
    - Maintain separation of concerns.
    - Define explicit public interfaces.
    - Minimize coupling between modules.
    - Avoid circular dependencies.
    - Dependencies must reference declared modules.
    - Entrypoints must reference declared modules.
    - Do not generate implementation code.
    - Return only the structured architecture.
    """

    def __init__(self, model: BaseChatModel):
        self.model = model.with_structured_output(
            ArchitectureSchema
        )

    @property
    def role(self) -> AgentRole:
        return AgentRole.ARCHITECT


    async def execute(self, task: AgentTask) -> AgentResult:
        self.validate_task(task)

        started = perf_counter()

        requirement = RequirementInput.model_validate(
            task.input_data["requirement"]
        )

        messages = [
            SystemMessage(content=self.SYSTEM_PROMPT),
            HumanMessage(content=requirement.model_dump_json())
        ]

        response = await self.model.ainvoke(messages)

        if isinstance(response, ArchitectureSchema):
            response = response.model_dump(mode="python")

        architecture = ArchitectureSchema.model_validate(response)

        ArchitectureSemanticValidator.validate(architecture)

        execution_layers = (
            ArchitectureDependencyAnalyzer.get_execution_layers(
                architecture
            )
        )

        return AgentResult(
            task_id=task.task_id,
            agent=self.role,
            status=AgentResultStatus.SUCCESS,
            output_data={
                "architecture": architecture.model_dump(mode="json"),
                "execution_layers": execution_layers
            },
            execution_time_ms=(perf_counter() - started) * 1000
        )