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
    - The formal verifier uses QF_LIA and supports pure integer functions.
      For unspecified numeric types, declare int parameters and int returns.
      Do not introduce float interfaces for an integer-verifiable request.
      Explicit float requirements exceed the current verifier capability.
    - Minimize coupling between modules.
    - Avoid circular dependencies.
    - Dependencies must reference declared modules.
    - Entrypoints must be exact module names, never file paths. For example,
      module "doubler" with file "doubler.py" uses entrypoints ["doubler"].
    - For Python modules, declare a pytest file for each module in its files,
      such as tests/test_<module_name>.py, so sandbox pytest has tests to run.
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
        if requirement.target_language.strip().lower() == 'python':
            from foundry.agents.python_ast_validator import PythonASTValidator
            from foundry.agents.symbolic_translator import SymbolicTranslator
            for module in architecture.modules:
                for interface in module.public_interfaces:
                    declared = PythonASTValidator.parse_declared_signature(interface)
                    if declared is not None:
                        SymbolicTranslator.validate_signature(declared[1])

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
