from __future__ import annotations

from pathlib import Path

from harness.config import ContextConfig, HarnessConfig, LimitsConfig, LoggingConfig, ProviderConfig, StateConfig, ValidationConfig
from harness.context.builder import ContextBuilder
from harness.context.repository import RepositoryIndex
from harness.models import AgentResult, FailureType, RunStatus, ValidationResult, WorkflowState
from harness.providers.base import ProviderCall, ProviderRegistry
from harness.state.hashing import sha256_file
from harness.state.store import StateStore
from harness.workflow.engine import WorkflowEngine


class WritingProvider:
    def __init__(self, name: str, root: Path, outcomes: list[str | FailureType]):
        self.name = name
        self.root = root
        self.outcomes = list(outcomes)
        self.calls: list[ProviderCall] = []

    def execute(self, *, skill: str, prompt: str, cwd: Path, timeout_seconds: int) -> AgentResult:
        self.calls.append(ProviderCall(skill, prompt, cwd, timeout_seconds))
        outcome = self.outcomes.pop(0)
        spec_dir = self.root / "specs" / "TC-123"
        spec_dir.mkdir(parents=True, exist_ok=True)
        if skill == "/speckit-specify": (spec_dir / "spec.md").write_text("spec v1", encoding="utf-8")
        if skill == "/speckit-plan": (spec_dir / "plan.md").write_text("plan v1", encoding="utf-8")
        if skill == "/speckit-tasks": (spec_dir / "tasks.md").write_text("tasks v1", encoding="utf-8")
        if isinstance(outcome, FailureType):
            return AgentResult(self.name, "paused", 1, outcome.value, failure_type=outcome)
        if skill == "/speckit-converge":
            return AgentResult(self.name, "success", 0, f"outcome: {outcome}")
        return AgentResult(self.name, "success", 0, str(outcome))


class StubValidationRunner:
    def __init__(self, results=None):
        self.results = results if results is not None else [ValidationResult("tests", "passed", 0, 0.1)]
        self.calls = 0
    def run_all(self, project_root: Path):
        self.calls += 1
        return list(self.results)


def config(max_conv=2):
    return HarnessConfig(
        1, ProviderConfig("copilot"), LimitsConfig(max_conv, 1), ValidationConfig(),
        ContextConfig(), StateConfig(root=".speckit-harness/runs"), LoggingConfig()
    )


def make_engine(tmp_path: Path, provider, validator=None, extra_providers=()):
    cfg = config()
    store = StateStore(tmp_path / cfg.state.root)
    registry = ProviderRegistry([provider, *extra_providers])
    context = ContextBuilder(tmp_path, cfg, RepositoryIndex())
    return WorkflowEngine(tmp_path, cfg, store, registry, context, validator or StubValidationRunner()), store


def test_clean_run_calls_exact_five_spec_kit_stages(tmp_path: Path):
    provider = WritingProvider("copilot", tmp_path, ["ok", "ok", "ok", "ok", "complete"])
    engine, store = make_engine(tmp_path, provider)
    state = engine.start("TC-123", "Automate login")
    assert state.status is RunStatus.COMPLETED
    assert [c.skill for c in provider.calls] == [
        "/speckit-specify", "/speckit-plan", "/speckit-tasks", "/speckit-implement", "/speckit-converge"
    ]
    assert store.load("TC-123").status is RunStatus.COMPLETED


def test_remaining_work_loops_without_specify_or_plan(tmp_path: Path):
    provider = WritingProvider("copilot", tmp_path, ["ok", "ok", "ok", "ok", "remaining_work", "ok", "ok", "complete"])
    engine, _ = make_engine(tmp_path, provider)
    state = engine.start("TC-123", "Automate login")
    assert state.status is RunStatus.COMPLETED
    assert [c.skill for c in provider.calls] == [
        "/speckit-specify", "/speckit-plan", "/speckit-tasks", "/speckit-implement", "/speckit-converge",
        "/speckit-tasks", "/speckit-implement", "/speckit-converge",
    ]


def test_quota_pause_during_implement_resumes_same_stage_with_manual_provider(tmp_path: Path):
    copilot = WritingProvider("copilot", tmp_path, ["ok", "ok", "ok", FailureType.QUOTA_EXHAUSTED])
    antigravity = WritingProvider("antigravity", tmp_path, ["ok", "complete"])
    engine, store = make_engine(tmp_path, copilot, extra_providers=(antigravity,))
    state = engine.start("TC-123", "Automate login")
    assert state.status is RunStatus.PAUSED_PROVIDER
    assert state.current_state is WorkflowState.IMPLEMENT
    assert state.completed_states == [WorkflowState.SPECIFY, WorkflowState.PLAN, WorkflowState.TASKS]

    state.provider = "antigravity"
    store.save(state)
    resumed = engine.resume("TC-123")
    assert resumed.status is RunStatus.COMPLETED
    assert [c.skill for c in antigravity.calls] == ["/speckit-implement", "/speckit-converge"]
    assert [c.skill for c in copilot.calls].count("/speckit-specify") == 1


def test_environment_failure_pauses_without_converge(tmp_path: Path):
    provider = WritingProvider("copilot", tmp_path, ["ok", "ok", "ok", "ok"])
    validator = StubValidationRunner([ValidationResult("tests", "environment_failure", 127, 0.1)])
    engine, _ = make_engine(tmp_path, provider, validator=validator)
    state = engine.start("TC-123", "Automate login")
    assert state.status is RunStatus.PAUSED_USER
    assert state.current_state is WorkflowState.VALIDATE
    assert "/speckit-converge" not in [c.skill for c in provider.calls]


def test_mutated_spec_invalidates_plan_before_tasks(tmp_path: Path):
    provider = WritingProvider("copilot", tmp_path, ["ok", "ok"])
    engine, store = make_engine(tmp_path, provider)
    # Manually build a state equivalent to having completed SPECIFY and PLAN.
    state = engine.create_state("TC-123", "Automate login")
    spec_dir = tmp_path / "specs/TC-123"; spec_dir.mkdir(parents=True)
    spec = spec_dir / "spec.md"; plan = spec_dir / "plan.md"
    spec.write_text("spec v1", encoding="utf-8"); plan.write_text("plan v1", encoding="utf-8")
    state.current_state = WorkflowState.TASKS
    state.completed_states = [WorkflowState.SPECIFY, WorkflowState.PLAN]
    state.artifact_hashes = {"spec": sha256_file(spec), "plan": sha256_file(plan)}
    store.save(state)
    spec.write_text("spec v2 manually changed", encoding="utf-8")

    reconciled = engine.reconcile_artifacts(store.load("TC-123"))
    assert reconciled.current_state is WorkflowState.PLAN
    assert reconciled.completed_states == [WorkflowState.SPECIFY]
    assert reconciled.artifact_hashes["spec"] == sha256_file(spec)


def test_convergence_limit_pauses_user(tmp_path: Path):
    provider = WritingProvider("copilot", tmp_path, ["ok", "ok", "ok", "ok", "remaining_work", "ok", "ok", "remaining_work"])
    engine, _ = make_engine(tmp_path, provider)
    state = engine.start("TC-123", "Automate login")
    assert state.status is RunStatus.PAUSED_USER
    assert state.last_failure["type"] == "convergence_limit_reached"


def test_parse_converge_outcome_does_not_treat_incomplete_as_complete():
    import pytest
    from harness.workflow.engine import parse_converge_outcome
    with pytest.raises(ValueError):
        parse_converge_outcome("implementation is incomplete")


def test_resume_preserves_interruption_reason_in_next_implement_prompt(tmp_path: Path):
    copilot = WritingProvider("copilot", tmp_path, ["ok", "ok", "ok", FailureType.QUOTA_EXHAUSTED])
    antigravity = WritingProvider("antigravity", tmp_path, ["ok", "complete"])
    engine, store = make_engine(tmp_path, copilot, extra_providers=(antigravity,))
    paused = engine.start("TC-123", "Automate login")
    paused.provider = "antigravity"; store.save(paused)
    engine.resume("TC-123")
    assert "quota_exhausted" in antigravity.calls[0].prompt


def test_paused_provider_is_reflected_in_metrics_status(tmp_path: Path):
    import json
    provider = WritingProvider("copilot", tmp_path, ["ok", "ok", "ok", FailureType.QUOTA_EXHAUSTED])
    engine, _ = make_engine(tmp_path, provider)
    state = engine.start("TC-123", "Automate login")
    assert state.status is RunStatus.PAUSED_PROVIDER
    metrics = json.loads((tmp_path / ".speckit-harness/runs/TC-123/metrics.json").read_text())
    assert metrics["status"] == "paused_provider"


class AlternateFeatureDirProvider(WritingProvider):
    def execute(self, *, skill: str, prompt: str, cwd: Path, timeout_seconds: int) -> AgentResult:
        self.calls.append(ProviderCall(skill, prompt, cwd, timeout_seconds))
        outcome = self.outcomes.pop(0)
        feature = self.root / "specs" / "001-login"
        feature.mkdir(parents=True, exist_ok=True)
        if skill == "/speckit-specify": (feature / "spec.md").write_text("spec", encoding="utf-8")
        if skill == "/speckit-plan": (feature / "plan.md").write_text("plan", encoding="utf-8")
        if skill == "/speckit-tasks": (feature / "tasks.md").write_text("tasks", encoding="utf-8")
        if skill == "/speckit-converge": return AgentResult(self.name, "success", 0, f"outcome: {outcome}")
        return AgentResult(self.name, "success", 0, str(outcome))


def test_specify_discovers_actual_feature_directory(tmp_path: Path):
    provider = AlternateFeatureDirProvider("copilot", tmp_path, ["ok", "ok", "ok", "ok", "complete"])
    engine, _ = make_engine(tmp_path, provider)
    state = engine.start("TC-123", "Automate login")
    assert state.status is RunStatus.COMPLETED
    assert state.artifacts["spec"] == "specs/001-login/spec.md"
    assert state.artifacts["plan"] == "specs/001-login/plan.md"
    assert state.artifacts["tasks"] == "specs/001-login/tasks.md"


class RecordingObserver:
    def __init__(self):
        self.events = []

    def run_started(self):
        self.events.append(("run_started",))

    def stage_started(self, stage, skill=None):
        self.events.append(("stage_started", stage, skill))

    def stage_completed(self, stage, duration_seconds):
        self.events.append(("stage_completed", stage, duration_seconds))

    def paused(self, state):
        self.events.append(("paused", state.status))

    def completed(self, state):
        self.events.append(("completed", state.status))


def test_engine_emits_progress_events_for_clean_run(tmp_path: Path):
    provider = WritingProvider("copilot", tmp_path, ["ok", "ok", "ok", "ok", "complete"])
    observer = RecordingObserver()
    cfg = config()
    store = StateStore(tmp_path / cfg.state.root)
    registry = ProviderRegistry([provider])
    context = ContextBuilder(tmp_path, cfg, RepositoryIndex())
    engine = WorkflowEngine(tmp_path, cfg, store, registry, context, StubValidationRunner(), observer=observer)

    state = engine.start("TC-123", "Automate login")

    assert state.status is RunStatus.COMPLETED
    started = [event for event in observer.events if event[0] == "stage_started"]
    completed = [event for event in observer.events if event[0] == "stage_completed"]
    assert [event[1] for event in started] == [
        WorkflowState.SPECIFY, WorkflowState.PLAN, WorkflowState.TASKS,
        WorkflowState.IMPLEMENT, WorkflowState.VALIDATE, WorkflowState.CONVERGE,
    ]
    assert [event[1] for event in completed] == [
        WorkflowState.SPECIFY, WorkflowState.PLAN, WorkflowState.TASKS,
        WorkflowState.IMPLEMENT, WorkflowState.VALIDATE, WorkflowState.CONVERGE,
    ]
    assert observer.events[-1] == ("completed", RunStatus.COMPLETED)
