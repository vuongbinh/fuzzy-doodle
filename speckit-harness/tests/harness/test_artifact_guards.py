from pathlib import Path

from harness.artifacts.guards import check_stage_artifacts
from harness.models import RunState, WorkflowState
from harness.state.hashing import sha256_file


def state_for(tmp_path: Path):
    state = RunState.new("TC", "copilot")
    state.artifacts = {
        "spec": "specs/TC/spec.md",
        "plan": "specs/TC/plan.md",
        "tasks": "specs/TC/tasks.md",
    }
    (tmp_path / "specs/TC").mkdir(parents=True)
    return state


def test_specify_requires_nonempty_spec(tmp_path: Path):
    state = state_for(tmp_path)
    spec = tmp_path / state.artifacts["spec"]
    spec.write_text("requirements", encoding="utf-8")
    assert check_stage_artifacts(WorkflowState.SPECIFY, project_root=tmp_path, state=state).ok
    spec.unlink()
    assert not check_stage_artifacts(WorkflowState.SPECIFY, project_root=tmp_path, state=state).ok
    spec.write_text("", encoding="utf-8")
    assert not check_stage_artifacts(WorkflowState.SPECIFY, project_root=tmp_path, state=state).ok


def test_plan_rejects_changed_spec_hash(tmp_path: Path):
    state = state_for(tmp_path)
    spec = tmp_path / state.artifacts["spec"]; plan = tmp_path / state.artifacts["plan"]
    spec.write_text("v1", encoding="utf-8"); state.artifact_hashes["spec"] = sha256_file(spec)
    plan.write_text("plan", encoding="utf-8")
    spec.write_text("v2", encoding="utf-8")
    result = check_stage_artifacts(WorkflowState.PLAN, project_root=tmp_path, state=state)
    assert not result.ok and "spec" in result.reason.lower()


def test_tasks_rejects_changed_plan_hash(tmp_path: Path):
    state = state_for(tmp_path)
    spec = tmp_path / state.artifacts["spec"]; plan = tmp_path / state.artifacts["plan"]; tasks = tmp_path / state.artifacts["tasks"]
    spec.write_text("spec", encoding="utf-8"); plan.write_text("p1", encoding="utf-8"); tasks.write_text("tasks", encoding="utf-8")
    state.artifact_hashes.update({"spec": sha256_file(spec), "plan": sha256_file(plan)})
    plan.write_text("p2", encoding="utf-8")
    result = check_stage_artifacts(WorkflowState.TASKS, project_root=tmp_path, state=state)
    assert not result.ok and "plan" in result.reason.lower()
