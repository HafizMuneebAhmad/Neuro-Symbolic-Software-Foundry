import asyncio
from unittest.mock import Mock, AsyncMock

import pytest

from foundry.agents.architect_agent import ArchitectAgent
from foundry.agents.symbolic_translator import SymbolicTranslationError
from foundry.schemas.requirements import RequirementInput
from foundry.schemas.agent_task import AgentTask
from foundry.schemas.architecture import ArchitectureSchema


@pytest.mark.parametrize('annotation', ['int','float'])
def test_architecture_types_checked_before_generation(annotation):
    requirement = RequirementInput(description='Implement addition of two numbers.', acceptance_criteria=['Return the sum.'])
    architecture = ArchitectureSchema(project_name='numeric_adder', project_description='Implement arithmetic addition of two numeric arguments.', modules=[{'name':'adder','purpose':'Implement the public addition function.','files':['adder.py','tests/test_adder.py'],'public_interfaces':[f'add_numbers(a: {annotation}, b: {annotation}) -> {annotation}']}], entrypoints=['adder'])
    model = Mock()
    model.with_structured_output.return_value.ainvoke = AsyncMock(return_value=architecture)
    task = AgentTask(assigned_to='architect', description='Generate compatible numeric architecture.', input_data={'requirement':requirement.model_dump(mode='json')})
    if annotation == 'float':
        with pytest.raises(SymbolicTranslationError, match='Only integer annotations'):
            asyncio.run(ArchitectAgent(model).execute(task))
    else:
        assert asyncio.run(ArchitectAgent(model).execute(task)).status == 'success'
