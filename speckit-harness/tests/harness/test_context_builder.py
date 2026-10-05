from pathlib import Path

from harness.config import ContextConfig, HarnessConfig, LimitsConfig, LoggingConfig, ProviderConfig, StateConfig, ValidationConfig
from harness.context.builder import ContextBuilder
from harness.context.repository import RepositoryIndex
from harness.models import RunState, WorkflowState


def cfg():
    return HarnessConfig(1, ProviderConfig("copilot"), LimitsConfig(), ValidationConfig(), ContextConfig(include_raw_logs=False), StateConfig(), LoggingConfig())


def setup_state(tmp_path: Path):
    root = tmp_path / "specs/TC"; root.mkdir(parents=True)
    for name, text in {"spec":"REQ login", "plan":"PLAN use fixture", "tasks":"TASK implement login"}.items():
        (root / f"{name}.md").write_text(text, encoding="utf-8")
    state = RunState.new("TC", "copilot")
    state.artifacts = {k: f"specs/TC/{k}.md" for k in ("spec","plan","tasks")}
    return state


def builder(tmp_path):
    return ContextBuilder(tmp_path, cfg(), RepositoryIndex(source_roots=["src"], test_roots=["tests"], frameworks=["pytest"], relevant_configs=["pyproject.toml"], git_head="abc"))


def test_specify_context_has_user_task_not_validation(tmp_path: Path):
    state = setup_state(tmp_path)
    text = builder(tmp_path).build(WorkflowState.SPECIFY, state, user_task="Automate login", validation={"raw_log":"SECRET RAW"})
    assert "Automate login" in text
    assert "SECRET RAW" not in text


def test_plan_and_tasks_context_use_stable_artifacts(tmp_path: Path):
    state = setup_state(tmp_path); b = builder(tmp_path)
    plan = b.build(WorkflowState.PLAN, state)
    assert "REQ login" in plan and "pyproject.toml" in plan
    tasks = b.build(WorkflowState.TASKS, state)
    assert "REQ login" in tasks and "PLAN use fixture" in tasks


def test_implement_context_includes_tasks_and_interruption(tmp_path: Path):
    state = setup_state(tmp_path)
    text = builder(tmp_path).build(WorkflowState.IMPLEMENT, state, interruption_summary="partial change exists")
    assert "TASK implement login" in text
    assert "partial change exists" in text


def test_converge_context_has_structured_validation_not_raw_log(tmp_path: Path):
    state = setup_state(tmp_path)
    validation = {"passed": 2, "failed": 1, "raw_log": "VERY LARGE RAW LOG"}
    text = builder(tmp_path).build(WorkflowState.CONVERGE, state, validation=validation)
    assert '"failed": 1' in text
    assert "VERY LARGE RAW LOG" not in text

def test_converge_context_requests_machine_readable_outcome(tmp_path: Path):
    state = setup_state(tmp_path)
    text = builder(tmp_path).build(WorkflowState.CONVERGE, state, validation={"passed": 1})
    assert "<HARNESS_RESULT>" in text
    assert "outcome:" in text
    assert "complete|remaining_work|blocked" in text
