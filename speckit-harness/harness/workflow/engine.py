from __future__ import annotations

import json
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from harness.progress import NullProgress

from harness.artifacts.guards import check_stage_artifacts
from harness.config import HarnessConfig
from harness.context.builder import ContextBuilder
from harness.models import ConvergeOutcome, FailureType, RunState, RunStatus, ValidationResult, WorkflowState
from harness.metrics.recorder import MetricsRecorder
from harness.providers.base import ProviderRegistry
from harness.state.hashing import sha256_file
from harness.state.store import StateStore
from harness.validation.parser import has_environment_failure, summarize_validation
from harness.workflow.transitions import apply_invalidation, next_state


SKILLS = {
    WorkflowState.SPECIFY: "/speckit-specify",
    WorkflowState.PLAN: "/speckit-plan",
    WorkflowState.TASKS: "/speckit-tasks",
    WorkflowState.IMPLEMENT: "/speckit-implement",
    WorkflowState.CONVERGE: "/speckit-converge",
}


class ValidationRunnerLike(Protocol):
    def run_all(self, project_root: Path) -> list[ValidationResult]: ...


@dataclass(slots=True)
class WorkspaceSnapshot:
    git_head: str | None
    status: str


def capture_workspace_snapshot(project_root: Path) -> WorkspaceSnapshot:
    try:
        head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=project_root, capture_output=True, text=True, timeout=5, check=False)
        status = subprocess.run(["git", "status", "--porcelain"], cwd=project_root, capture_output=True, text=True, timeout=5, check=False)
        return WorkspaceSnapshot(head.stdout.strip() if head.returncode == 0 else None, status.stdout)
    except OSError:
        return WorkspaceSnapshot(None, "")


def parse_converge_outcome(output: str) -> ConvergeOutcome:
    match = re.search(r"(?im)^\s*outcome\s*:\s*(complete|remaining[_ -]work|blocked)\s*$", output)
    if not match:
        raise ValueError("converge output does not contain a recognized outcome")
    value = match.group(1).lower().replace("-", "_").replace(" ", "_")
    return {
        "complete": ConvergeOutcome.COMPLETE,
        "remaining_work": ConvergeOutcome.REMAINING_WORK,
        "blocked": ConvergeOutcome.BLOCKED,
    }[value]


class WorkflowEngine:
    def __init__(
        self,
        project_root: Path,
        config: HarnessConfig,
        state_store: StateStore,
        providers: ProviderRegistry,
        context_builder: ContextBuilder,
        validation_runner: ValidationRunnerLike,
        observer=None,
    ):
        self.project_root = project_root
        self.config = config
        self.state_store = state_store
        self.providers = providers
        self.context_builder = context_builder
        self.validation_runner = validation_runner
        self.observer = observer or NullProgress()
        self._metrics_cache: dict[str, MetricsRecorder] = {}

    def _run_dir(self, task_id: str) -> Path:
        return Path(self.state_store.root) / task_id

    def _task_text_path(self, task_id: str) -> Path:
        return self._run_dir(task_id) / "task.txt"

    def _metrics(self, task_id: str) -> MetricsRecorder:
        if task_id not in self._metrics_cache:
            self._metrics_cache[task_id] = MetricsRecorder(self._run_dir(task_id) / "metrics.json", task_id=task_id)
        return self._metrics_cache[task_id]

    def create_state(self, task_id: str, user_task: str) -> RunState:
        state = RunState.new(task_id, self.config.provider.active)
        state.artifacts = {
            "spec": f"specs/{task_id}/spec.md",
            "plan": f"specs/{task_id}/plan.md",
            "tasks": f"specs/{task_id}/tasks.md",
        }
        run_dir = self._run_dir(task_id)
        run_dir.mkdir(parents=True, exist_ok=True)
        self._task_text_path(task_id).write_text(user_task, encoding="utf-8")
        self.state_store.save(state)
        return state

    def start(self, task_id: str, user_task: str) -> RunState:
        if self.state_store.exists(task_id):
            raise ValueError(f"task already exists: {task_id}")
        self.create_state(task_id, user_task)
        self.observer.run_started()
        return self.run_until_pause_or_complete(task_id, user_task=user_task)

    def resume(self, task_id: str) -> RunState:
        state = self.state_store.load(task_id)
        if state.status in {RunStatus.COMPLETED, RunStatus.FAILED}:
            return state
        state.status = RunStatus.RUNNING
        self.observer.run_started()
        self._metrics(task_id).record_resume()
        self.state_store.save(state)
        user_task = self._task_text_path(task_id).read_text(encoding="utf-8") if self._task_text_path(task_id).is_file() else None
        return self.run_until_pause_or_complete(task_id, user_task=user_task)

    def _append_attempt(self, state: RunState, payload: dict[str, object]) -> None:
        path = self._run_dir(state.task_id) / "attempts.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(payload, sort_keys=True) + "\n")

    def _write_validation(self, state: RunState, summary: dict[str, object]) -> None:
        path = self._run_dir(state.task_id) / "validation.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    def _write_validation_logs(self, state: RunState, results: list[ValidationResult]) -> None:
        logs = self._run_dir(state.task_id) / "logs"
        logs.mkdir(parents=True, exist_ok=True)
        for result in results:
            safe_name = re.sub(r"[^A-Za-z0-9_.-]+", "-", result.name).strip("-") or "command"
            (logs / f"validation-{safe_name}.log").write_text(result.raw_output, encoding="utf-8")

    def _spec_snapshot(self) -> dict[str, str]:
        specs_root = self.project_root / "specs"
        if not specs_root.is_dir():
            return {}
        return {
            str(path.relative_to(self.project_root)): sha256_file(path)
            for path in specs_root.glob("*/spec.md")
            if path.is_file()
        }

    def _discover_spec_artifacts(self, state: RunState, before: dict[str, str]) -> None:
        expected_rel = state.artifacts.get("spec")
        if expected_rel and (self.project_root / expected_rel).is_file():
            return
        after = self._spec_snapshot()
        changed = [rel for rel, digest in after.items() if before.get(rel) != digest]
        if len(changed) != 1:
            return
        spec_rel = Path(changed[0])
        parent = spec_rel.parent
        state.artifacts.update({
            "spec": str(spec_rel),
            "plan": str(parent / "plan.md"),
            "tasks": str(parent / "tasks.md"),
        })

    def reconcile_artifacts(self, state: RunState) -> RunState:
        checks = [
            ("spec", WorkflowState.SPECIFY, WorkflowState.PLAN),
            ("plan", WorkflowState.PLAN, WorkflowState.TASKS),
            ("tasks", WorkflowState.TASKS, WorkflowState.IMPLEMENT),
        ]
        rank = {
            WorkflowState.NEW: 0,
            WorkflowState.SPECIFY: 1,
            WorkflowState.PLAN: 2,
            WorkflowState.TASKS: 3,
            WorkflowState.IMPLEMENT: 4,
            WorkflowState.VALIDATE: 5,
            WorkflowState.CONVERGE: 6,
            WorkflowState.COMPLETED: 7,
            WorkflowState.PAUSED_PROVIDER: 7,
            WorkflowState.PAUSED_USER: 7,
            WorkflowState.FAILED: 7,
        }
        for name, owner, restart in checks:
            expected = state.artifact_hashes.get(name)
            rel = state.artifacts.get(name)
            if not expected or not rel:
                continue
            path = self.project_root / rel
            if not path.is_file():
                continue
            actual = sha256_file(path)
            if actual != expected and rank.get(state.current_state, 0) >= rank[restart]:
                state.artifact_hashes[name] = actual
                apply_invalidation(state, owner)
                state.current_state = restart
                state.status = RunStatus.RUNNING
                self.state_store.save(state)
                return state
        return state

    def run_until_pause_or_complete(self, task_id: str, user_task: str | None = None) -> RunState:
        while True:
            state = self.state_store.load(task_id)
            if state.status in {RunStatus.COMPLETED, RunStatus.FAILED, RunStatus.PAUSED_PROVIDER, RunStatus.PAUSED_USER}:
                return state

            state = self.reconcile_artifacts(state)

            if state.current_state is WorkflowState.NEW:
                state.current_state = WorkflowState.SPECIFY
                self.state_store.save(state)
                continue

            if state.current_state is WorkflowState.VALIDATE:
                self.observer.stage_started(WorkflowState.VALIDATE, None)
                results = self.validation_runner.run_all(self.project_root)
                self._metrics(task_id).record_validation_run(results)
                summary = summarize_validation(results)
                self._write_validation_logs(state, results)
                self._write_validation(state, summary)
                state.iterations["validate"] = state.iterations.get("validate", 0) + 1
                validation_duration = sum(result.duration_seconds for result in results)
                if has_environment_failure(results):
                    state.status = RunStatus.PAUSED_USER
                    state.last_failure = {"type": "environment_failure"}
                    self.state_store.save(state)
                    self._metrics(task_id).finalize(state.status)
                    self.observer.paused(state)
                    return state
                self.observer.stage_completed(WorkflowState.VALIDATE, validation_duration)
                if WorkflowState.VALIDATE not in state.completed_states:
                    state.completed_states.append(WorkflowState.VALIDATE)
                state.current_state = WorkflowState.CONVERGE
                self.state_store.save(state)
                continue

            if state.current_state is WorkflowState.COMPLETED:
                state.status = RunStatus.COMPLETED
                self.state_store.save(state)
                return state

            stage = state.current_state
            if stage not in SKILLS:
                raise RuntimeError(f"unsupported workflow state: {stage.value}")

            provider = self.providers.get(state.provider)
            validation_summary = None
            validation_path = self._run_dir(task_id) / "validation.json"
            if validation_path.is_file():
                validation_summary = json.loads(validation_path.read_text(encoding="utf-8"))
            interruption_summary = None
            if stage is WorkflowState.IMPLEMENT and state.last_failure:
                interruption_summary = json.dumps(state.last_failure, sort_keys=True)
            prompt = self.context_builder.build(
                stage,
                state,
                user_task=user_task,
                validation=validation_summary,
                interruption_summary=interruption_summary,
            )

            before = capture_workspace_snapshot(self.project_root) if stage is WorkflowState.IMPLEMENT else None
            spec_before = self._spec_snapshot() if stage is WorkflowState.SPECIFY else {}
            self.observer.stage_started(stage, SKILLS[stage])
            result = provider.execute(
                skill=SKILLS[stage],
                prompt=prompt,
                cwd=self.project_root,
                timeout_seconds=self.config.provider.copilot.timeout_seconds,
            )

            state.iterations[stage.value] = state.iterations.get(stage.value, 0) + 1
            self._metrics(task_id).record_provider_call(stage, state.provider, result.duration_seconds or 0.0)

            if result.status == "paused":
                if stage is WorkflowState.IMPLEMENT:
                    self._append_attempt(state, {
                        "stage": stage.value,
                        "provider": state.provider,
                        "status": "interrupted",
                        "failure_type": result.failure_type.value if result.failure_type else None,
                        "git_head_before": before.git_head if before else None,
                        "working_tree_before": before.status if before else "",
                    })
                state.status = RunStatus.PAUSED_PROVIDER
                state.last_failure = {"type": result.failure_type.value if result.failure_type else "provider_failure"}
                self.state_store.save(state)
                self._metrics(task_id).finalize(state.status)
                self.observer.paused(state)
                return state

            if result.status != "success":
                state.status = RunStatus.FAILED
                state.last_failure = {"type": result.failure_type.value if result.failure_type else "provider_failure"}
                self.state_store.save(state)
                self._metrics(task_id).finalize(state.status)
                self.observer.failed(state)
                return state

            if stage in {WorkflowState.SPECIFY, WorkflowState.PLAN, WorkflowState.TASKS, WorkflowState.IMPLEMENT}:
                if stage is WorkflowState.SPECIFY:
                    self._discover_spec_artifacts(state, spec_before)
                artifact_check = check_stage_artifacts(stage, project_root=self.project_root, state=state)
                if not artifact_check.ok:
                    state.status = RunStatus.FAILED
                    state.last_failure = {"type": "artifact_check_failed", "reason": artifact_check.reason}
                    self.state_store.save(state)
                    self._metrics(task_id).finalize(state.status)
                    self.observer.failed(state)
                    return state
                state.artifact_hashes.update(artifact_check.hashes)
                if stage is WorkflowState.IMPLEMENT:
                    after = capture_workspace_snapshot(self.project_root)
                    self._append_attempt(state, {
                        "stage": stage.value,
                        "provider": state.provider,
                        "status": "success",
                        "git_head_before": before.git_head if before else None,
                        "working_tree_before": before.status if before else "",
                        "working_tree_after": after.status,
                    })
                    state.last_failure = None
                if stage not in state.completed_states:
                    state.completed_states.append(stage)
                self.observer.stage_completed(stage, result.duration_seconds or 0.0)
                state.current_state = next_state(stage)
                self.state_store.save(state)
                continue

            if stage is WorkflowState.CONVERGE:
                try:
                    outcome = parse_converge_outcome(result.output)
                except ValueError as exc:
                    state.status = RunStatus.FAILED
                    state.last_failure = {"type": FailureType.INVALID_OUTPUT.value, "reason": str(exc)}
                    self.state_store.save(state)
                    self._metrics(task_id).finalize(state.status)
                    self.observer.failed(state)
                    return state
                self.observer.stage_completed(stage, result.duration_seconds or 0.0)
                if stage not in state.completed_states:
                    state.completed_states.append(stage)
                if outcome is ConvergeOutcome.COMPLETE:
                    state.current_state = WorkflowState.COMPLETED
                    state.status = RunStatus.COMPLETED
                    self.state_store.save(state)
                    self._metrics(task_id).finalize(state.status)
                    self.observer.completed(state)
                    return state
                if outcome is ConvergeOutcome.BLOCKED:
                    state.status = RunStatus.PAUSED_USER
                    state.last_failure = {"type": "converge_blocked"}
                    self.state_store.save(state)
                    self._metrics(task_id).finalize(state.status)
                    self.observer.paused(state)
                    return state
                if state.iterations["converge"] >= self.config.limits.max_convergence_iterations:
                    state.status = RunStatus.PAUSED_USER
                    state.last_failure = {"type": "convergence_limit_reached"}
                    self.state_store.save(state)
                    self._metrics(task_id).finalize(state.status)
                    self.observer.paused(state)
                    return state
                state.current_state = WorkflowState.TASKS
                # Validation/convergence are iteration-local; tasks/implementation will be redone.
                for completed in (WorkflowState.TASKS, WorkflowState.IMPLEMENT, WorkflowState.VALIDATE, WorkflowState.CONVERGE):
                    if completed in state.completed_states:
                        state.completed_states.remove(completed)
                self.state_store.save(state)
                continue
