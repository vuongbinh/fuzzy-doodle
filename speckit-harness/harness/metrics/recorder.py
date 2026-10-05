from __future__ import annotations

import json
from pathlib import Path
from collections.abc import Sequence

from harness.models import RunStatus, ValidationResult, WorkflowState


class MetricsRecorder:
    def __init__(self, path: Path, *, task_id: str):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if self.path.is_file():
            self._data = json.loads(self.path.read_text(encoding="utf-8"))
        else:
            self._data = {
                "task_id": task_id,
                "provider_calls": 0,
                "calls_by_stage": {},
                "provider_switches": 0,
                "resumes": 0,
                "validation_runs": 0,
                "convergence_iterations": 0,
                "duration_seconds": 0.0,
                "last_provider": None,
                "status": "running",
            }

    def _save(self) -> None:
        self.path.write_text(json.dumps(self._data, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    def record_provider_call(self, stage: WorkflowState, provider: str, duration_seconds: float) -> None:
        last = self._data.get("last_provider")
        if last and last != provider:
            self._data["provider_switches"] = int(self._data["provider_switches"]) + 1
        self._data["last_provider"] = provider
        self._data["provider_calls"] = int(self._data["provider_calls"]) + 1
        calls = dict(self._data.get("calls_by_stage", {}))
        calls[stage.value] = int(calls.get(stage.value, 0)) + 1
        self._data["calls_by_stage"] = calls
        self._data["duration_seconds"] = float(self._data.get("duration_seconds", 0.0)) + float(duration_seconds)
        if stage is WorkflowState.CONVERGE:
            self._data["convergence_iterations"] = int(self._data["convergence_iterations"]) + 1
        self._save()

    def record_validation_run(self, results: Sequence[ValidationResult]) -> None:
        self._data["validation_runs"] = int(self._data["validation_runs"]) + 1
        self._data["validation_last"] = [
            {"name": r.name, "status": r.status, "exit_code": r.exit_code}
            for r in results
        ]
        self._save()

    def record_resume(self) -> None:
        self._data["resumes"] = int(self._data["resumes"]) + 1
        self._save()

    def record_provider_switch(self, previous: str, current: str) -> None:
        if previous != current:
            self._data["provider_switches"] = int(self._data["provider_switches"]) + 1
            self._data["last_provider"] = current
            self._save()

    def snapshot(self) -> dict[str, object]:
        return dict(self._data)

    def finalize(self, status: RunStatus) -> dict[str, object]:
        self._data["status"] = status.value
        self._save()
        return self.snapshot()
