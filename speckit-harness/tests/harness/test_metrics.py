from pathlib import Path
import json

from harness.metrics.recorder import MetricsRecorder
from harness.models import RunStatus, ValidationResult, WorkflowState


def test_metrics_records_provider_calls_validation_and_finalize(tmp_path: Path):
    recorder = MetricsRecorder(tmp_path / "metrics.json", task_id="TC-123")
    for stage in [WorkflowState.SPECIFY, WorkflowState.PLAN, WorkflowState.TASKS, WorkflowState.IMPLEMENT, WorkflowState.CONVERGE]:
        recorder.record_provider_call(stage, "copilot", 1.0)
    recorder.record_validation_run([ValidationResult("tests", "passed", 0, 0.2)])
    data = recorder.finalize(RunStatus.COMPLETED)
    assert data["provider_calls"] == 5
    assert data["calls_by_stage"]["implement"] == 1
    assert data["validation_runs"] == 1
    assert data["provider_switches"] == 0
    assert json.loads((tmp_path / "metrics.json").read_text())["status"] == "completed"


def test_metrics_records_resume_and_provider_switch(tmp_path: Path):
    recorder = MetricsRecorder(tmp_path / "metrics.json", task_id="TC")
    recorder.record_provider_call(WorkflowState.IMPLEMENT, "copilot", 1.0)
    recorder.record_resume()
    recorder.record_provider_call(WorkflowState.IMPLEMENT, "antigravity", 1.0)
    data = recorder.snapshot()
    assert data["resumes"] == 1
    assert data["provider_switches"] == 1
