from __future__ import annotations

import sys
from dataclasses import dataclass, field
from typing import TextIO

from harness.models import RunState, WorkflowState


PIPELINE = (
    WorkflowState.SPECIFY,
    WorkflowState.PLAN,
    WorkflowState.TASKS,
    WorkflowState.IMPLEMENT,
    WorkflowState.VALIDATE,
    WorkflowState.CONVERGE,
)


def _stage_symbol(state: RunState, stage: WorkflowState) -> str:
    if stage in state.completed_states:
        return "✓"
    if stage is state.current_state:
        return "●"
    return "○"


def render_status(state: RunState) -> str:
    lines = [
        "Spec Kit Harness",
        f"Task      {state.task_id}",
        f"Provider  {state.provider}",
        f"Status    {state.status.value}",
        "",
        "Pipeline",
    ]
    for stage in PIPELINE:
        lines.append(f"  {_stage_symbol(state, stage)} {stage.value.upper()}")

    if state.artifacts:
        lines.extend(["", "Artifacts"])
        for name in ("spec", "plan", "tasks"):
            if path := state.artifacts.get(name):
                lines.append(f"  {name:<5} {path}")

    if state.last_failure:
        lines.extend(["", "Last failure", f"  {state.last_failure.get('type', 'unknown')}"])
        if reason := state.last_failure.get("reason"):
            lines.append(f"  {reason}")

    return "\n".join(lines)


@dataclass(slots=True)
class TerminalProgress:
    task_id: str
    provider: str
    stream: TextIO = sys.stdout
    _started: set[WorkflowState] = field(default_factory=set)

    def _write(self, text: str) -> None:
        self.stream.write(text + "\n")
        self.stream.flush()

    def run_started(self) -> None:
        self._write("Spec Kit Harness")
        self._write(f"Task      {self.task_id}")
        self._write(f"Provider  {self.provider}")
        self._write("")
        self._write("Pipeline  SPECIFY -> PLAN -> TASKS -> IMPLEMENT -> VALIDATE -> CONVERGE")
        self._write("")

    def stage_started(self, stage: WorkflowState, skill: str | None = None) -> None:
        self._started.add(stage)
        detail = skill or "deterministic validation"
        self._write(f"● {stage.value.upper():<10} {detail}")

    def stage_completed(self, stage: WorkflowState, duration_seconds: float) -> None:
        self._write(f"✓ {stage.value.upper():<10} {duration_seconds:.2f}s")

    def paused(self, state: RunState) -> None:
        reason = (state.last_failure or {}).get("type", "unknown")
        self._write("")
        self._write(f"! {state.status.value.upper()}  {reason}")
        self._write(f"Run data  .speckit-harness/runs/{state.task_id}/")

    def failed(self, state: RunState) -> None:
        reason = (state.last_failure or {}).get("type", "unknown")
        self._write("")
        self._write(f"✗ FAILED  {reason}")
        self._write(f"Run data  .speckit-harness/runs/{state.task_id}/")

    def completed(self, state: RunState) -> None:
        self._write("")
        self._write("✓ COMPLETED")
        self._write(f"Run data  .speckit-harness/runs/{state.task_id}/")


class NullProgress:
    def run_started(self) -> None: pass
    def stage_started(self, stage: WorkflowState, skill: str | None = None) -> None: pass
    def stage_completed(self, stage: WorkflowState, duration_seconds: float) -> None: pass
    def paused(self, state: RunState) -> None: pass
    def failed(self, state: RunState) -> None: pass
    def completed(self, state: RunState) -> None: pass
