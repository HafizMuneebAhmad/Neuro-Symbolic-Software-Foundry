import pytest

from foundry.core.config import OrchestratorConfig
from foundry.core.scheduler import TaskScheduler

from foundry.schemas.agent_task import (
    AgentTask,
    AgentRole,
    TaskStatus
)

@pytest.fixture
def scheduler():

    return TaskScheduler(
        OrchestratorConfig(max_concurrent_agents=2)
    )

def create_task(
    status=TaskStatus.PENDING,
    dependencies=None
):

    return AgentTask(
        assigned_to=AgentRole.CODER,
        description="Implement software module",
        input_data={},
        status=status,
        dependencies=dependencies or []
    )

def create_state(*tasks):

    return {
        "tasks": {
            str(task.task_id): task
            for task in tasks
        }
    }

def test_ready_tasks(scheduler):

    task = create_task()

    assert scheduler.get_ready_tasks(
        create_state(task)
    ) == [task]

def test_unresolved_dependencies(scheduler):

    parent = create_task()

    child = create_task(
        dependencies=[parent.task_id]
    )

    state = create_state(parent, child)

    assert scheduler.get_ready_tasks(state) == [parent]

def test_satisfied_dependencies(scheduler):

    parent = create_task(TaskStatus.COMPLETED)

    child = create_task(
        dependencies=[parent.task_id]
    )

    state = create_state(parent, child)

    assert scheduler.get_ready_tasks(state) == [child]

def test_completed_tasks_not_scheduled(scheduler):

    task = create_task(TaskStatus.COMPLETED)

    assert scheduler.schedule(create_state(task)) == []

def test_failed_tasks_not_scheduled(scheduler):

    task = create_task(TaskStatus.FAILED)

    assert scheduler.schedule(create_state(task)) == []

def test_concurrency_limit(scheduler):

    tasks = [create_task() for _ in range(5)]

    scheduled = scheduler.schedule(
        create_state(*tasks)
    )

    assert len(scheduled) == 2

def test_available_slots(scheduler):

    running = create_task(TaskStatus.RUNNING)

    pending = create_task()

    state = create_state(running, pending)

    assert scheduler.get_available_slots(state) == 1
    assert scheduler.schedule(state) == [pending]

def test_no_available_slots(scheduler):

    state = create_state(
        create_task(TaskStatus.RUNNING),
        create_task(TaskStatus.RUNNING),
        create_task()
    )

    assert scheduler.schedule(state) == []

def test_missing_dependency_rejected(scheduler):

    from uuid import uuid4

    task = create_task(dependencies=[uuid4()])

    with pytest.raises(ValueError, match="Missing dependency"):

        scheduler.schedule(create_state(task))

def test_empty_state(scheduler):

    assert scheduler.schedule({"tasks": {}}) == []

def test_scheduler_does_not_mutate_state(scheduler):

    task = create_task()

    state = create_state(task)

    scheduler.schedule(state)

    assert task.status == TaskStatus.PENDING