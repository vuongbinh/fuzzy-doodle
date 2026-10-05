from pathlib import Path

from harness.config import ValidationCommandConfig, ValidationConfig
from harness.models import ProcessResult
from harness.validation.parser import classify_validation_process, has_environment_failure, summarize_validation
from harness.validation.runner import ValidationRunner


def pr(code=0, out="", err="", timed_out=False):
    return ProcessResult(("cmd",), code, out, err, 0.2, timed_out)


def test_validation_classification():
    assert classify_validation_process("tests", pr(1, err="AssertionError: expected 1")).status == "failed"
    assert classify_validation_process("lint", pr(1, err="lint violations found")).status == "failed"
    assert classify_validation_process("tests", pr(127, err="command not found")).status == "environment_failure"
    assert classify_validation_process("tests", pr(126, err="Permission denied")).status == "environment_failure"
    assert classify_validation_process("tests", pr(None, timed_out=True)).status == "environment_failure"


class StubExecutor:
    def __init__(self, results): self.results = list(results); self.calls = []
    def run(self, args, *, cwd, timeout_seconds, env=None):
        self.calls.append(tuple(args)); return self.results.pop(0)


def test_runner_respects_stop_on_failure(tmp_path: Path):
    commands = [ValidationCommandConfig("first", "one"), ValidationCommandConfig("second", "two")]
    ex = StubExecutor([pr(1, err="assertion failed"), pr(0)])
    results = ValidationRunner(ValidationConfig(False, commands), ex).run_all(tmp_path)
    assert len(results) == 2 and len(ex.calls) == 2

    ex = StubExecutor([pr(1, err="assertion failed"), pr(0)])
    results = ValidationRunner(ValidationConfig(True, commands), ex).run_all(tmp_path)
    assert len(results) == 1 and len(ex.calls) == 1


def test_environment_signal_and_summary():
    results = [
        classify_validation_process("lint", pr(0)),
        classify_validation_process("tests", pr(127, err="command not found")),
    ]
    assert has_environment_failure(results) is True
    summary = summarize_validation(results)
    assert summary["passed"] == 1
    assert summary["environment_failure"] == 1

def test_validation_result_retains_raw_output_for_local_logging():
    result = classify_validation_process("tests", pr(1, out="stdout detail", err="stderr failure"))
    assert "stdout detail" in result.raw_output
    assert "stderr failure" in result.raw_output
