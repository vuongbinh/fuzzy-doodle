from __future__ import annotations

from harness.models import ConvergeOutcome, RunState, WorkflowState

_FIXED = {
    WorkflowState.NEW: WorkflowState.SPECIFY,
    WorkflowState.SPECIFY: WorkflowState.PLAN,
    WorkflowState.PLAN: WorkflowState.TASKS,
    WorkflowState.TASKS: WorkflowState.IMPLEMENT,
    WorkflowState.IMPLEMENT: WorkflowState.VALIDATE,
    WorkflowState.VALIDATE: WorkflowState.CONVERGE,
}
_INVALIDATES = {
    WorkflowState.SPECIFY: frozenset({WorkflowState.PLAN, WorkflowState.TASKS, WorkflowState.IMPLEMENT, WorkflowState.VALIDATE, WorkflowState.CONVERGE}),
    WorkflowState.PLAN: frozenset({WorkflowState.TASKS, WorkflowState.IMPLEMENT, WorkflowState.VALIDATE, WorkflowState.CONVERGE}),
    WorkflowState.TASKS: frozenset({WorkflowState.IMPLEMENT, WorkflowState.VALIDATE, WorkflowState.CONVERGE}),
    WorkflowState.IMPLEMENT: frozenset({WorkflowState.VALIDATE, WorkflowState.CONVERGE}),
}


def next_state(current: WorkflowState, *, converge_outcome: ConvergeOutcome | None = None) -> WorkflowState:
    if current is WorkflowState.CONVERGE:
        if converge_outcome is None:
            raise ValueError("converge outcome is required")
        return {
            ConvergeOutcome.COMPLETE: WorkflowState.COMPLETED,
            ConvergeOutcome.REMAINING_WORK: WorkflowState.TASKS,
            ConvergeOutcome.BLOCKED: WorkflowState.PAUSED_USER,
        }[converge_outcome]
    try:
        return _FIXED[current]
    except KeyError as exc:
        raise ValueError(f"no transition from {current.value}") from exc


def invalidated_by(changed_state: WorkflowState) -> frozenset[WorkflowState]:
    return _INVALIDATES.get(changed_state, frozenset())


def apply_invalidation(state: RunState, changed_state: WorkflowState) -> RunState:
    invalid = invalidated_by(changed_state)
    state.completed_states = [s for s in state.completed_states if s not in invalid]
    for stage in invalid:
        if stage.value in state.iterations:
            state.iterations[stage.value] = 0
    return state
