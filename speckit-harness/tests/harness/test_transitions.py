from harness.models import ConvergeOutcome, RunState, WorkflowState
from harness.workflow.transitions import apply_invalidation, invalidated_by, next_state


def test_fixed_transitions():
    assert next_state(WorkflowState.NEW) is WorkflowState.SPECIFY
    assert next_state(WorkflowState.SPECIFY) is WorkflowState.PLAN
    assert next_state(WorkflowState.PLAN) is WorkflowState.TASKS
    assert next_state(WorkflowState.TASKS) is WorkflowState.IMPLEMENT
    assert next_state(WorkflowState.IMPLEMENT) is WorkflowState.VALIDATE
    assert next_state(WorkflowState.VALIDATE) is WorkflowState.CONVERGE


def test_converge_branches():
    assert next_state(WorkflowState.CONVERGE, converge_outcome=ConvergeOutcome.COMPLETE) is WorkflowState.COMPLETED
    assert next_state(WorkflowState.CONVERGE, converge_outcome=ConvergeOutcome.REMAINING_WORK) is WorkflowState.TASKS
    assert next_state(WorkflowState.CONVERGE, converge_outcome=ConvergeOutcome.BLOCKED) is WorkflowState.PAUSED_USER


def test_invalidation_sets():
    assert invalidated_by(WorkflowState.SPECIFY) == frozenset({WorkflowState.PLAN, WorkflowState.TASKS, WorkflowState.IMPLEMENT, WorkflowState.VALIDATE, WorkflowState.CONVERGE})
    assert invalidated_by(WorkflowState.PLAN) == frozenset({WorkflowState.TASKS, WorkflowState.IMPLEMENT, WorkflowState.VALIDATE, WorkflowState.CONVERGE})
    assert invalidated_by(WorkflowState.TASKS) == frozenset({WorkflowState.IMPLEMENT, WorkflowState.VALIDATE, WorkflowState.CONVERGE})
    assert invalidated_by(WorkflowState.IMPLEMENT) == frozenset({WorkflowState.VALIDATE, WorkflowState.CONVERGE})


def test_apply_invalidation_removes_only_downstream_completion():
    state = RunState.new("TC", "copilot")
    state.completed_states = [WorkflowState.SPECIFY, WorkflowState.PLAN, WorkflowState.TASKS, WorkflowState.IMPLEMENT, WorkflowState.VALIDATE]
    state.iterations.update({"specify":1,"plan":1,"tasks":1,"implement":1,"validate":1,"converge":1})
    apply_invalidation(state, WorkflowState.PLAN)
    assert state.completed_states == [WorkflowState.SPECIFY, WorkflowState.PLAN]
    assert state.iterations["specify"] == 1
    assert state.iterations["plan"] == 1
    assert state.iterations["tasks"] == 0
    assert state.iterations["implement"] == 0
    assert state.iterations["validate"] == 0
    assert state.iterations["converge"] == 0
