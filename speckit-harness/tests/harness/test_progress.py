from io import StringIO

from harness.models import RunState, RunStatus, WorkflowState
from harness.progress import TerminalProgress, render_status


def test_terminal_progress_shows_task_provider_and_stage_events():
    out = StringIO()
    progress = TerminalProgress(task_id="STC-4752-20261005-133045", provider="copilot", stream=out)

    progress.run_started()
    progress.stage_started(WorkflowState.SPECIFY, "/speckit-specify")
    progress.stage_completed(WorkflowState.SPECIFY, 1.25)

    text = out.getvalue()
    assert "STC-4752-20261005-133045" in text
    assert "Provider  copilot" in text
    assert "SPECIFY" in text
    assert "/speckit-specify" in text
    assert "1.25s" in text


def test_render_status_is_human_readable():
    state = RunState.new("TC-123", "copilot")
    state.status = RunStatus.RUNNING
    state.current_state = WorkflowState.IMPLEMENT
    state.completed_states = [WorkflowState.SPECIFY, WorkflowState.PLAN, WorkflowState.TASKS]
    state.artifacts = {
        "spec": "specs/TC-123/spec.md",
        "plan": "specs/TC-123/plan.md",
        "tasks": "specs/TC-123/tasks.md",
    }

    text = render_status(state)

    assert "Task      TC-123" in text
    assert "Provider  copilot" in text
    assert "IMPLEMENT" in text
    assert "SPECIFY" in text
    assert "specs/TC-123/spec.md" in text
