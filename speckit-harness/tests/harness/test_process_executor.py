from pathlib import Path
import sys

from harness.execution.process import ProcessExecutor


def test_process_executor_success(tmp_path: Path):
    result = ProcessExecutor().run([sys.executable, "-c", "print('ok')"], cwd=tmp_path, timeout_seconds=5)
    assert result.exit_code == 0
    assert result.stdout.strip() == "ok"
    assert result.timed_out is False


def test_process_executor_nonzero(tmp_path: Path):
    result = ProcessExecutor().run([sys.executable, "-c", "import sys; print('bad', file=sys.stderr); sys.exit(3)"], cwd=tmp_path, timeout_seconds=5)
    assert result.exit_code == 3
    assert "bad" in result.stderr
    assert result.timed_out is False


def test_process_executor_timeout(tmp_path: Path):
    result = ProcessExecutor().run([sys.executable, "-c", "import time; time.sleep(2)"], cwd=tmp_path, timeout_seconds=0.05)
    assert result.exit_code is None
    assert result.timed_out is True

def test_process_executor_missing_executable_returns_process_result(tmp_path: Path):
    result = ProcessExecutor().run(["definitely-not-a-real-command-speckit"], cwd=tmp_path, timeout_seconds=1)
    assert result.exit_code == 127
    assert result.timed_out is False
    assert "No such file" in result.stderr or "not found" in result.stderr
