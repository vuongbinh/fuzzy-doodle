from pathlib import Path

from harness.config import CopilotProviderConfig
from harness.models import FailureType, ProcessResult
from harness.providers.copilot import CopilotProvider, build_copilot_args, classify_copilot_failure


class StubExecutor:
    def __init__(self, result): self.result = result; self.calls = []
    def run(self, args, *, cwd, timeout_seconds, env=None):
        self.calls.append((tuple(args), cwd, timeout_seconds))
        return self.result


def pr(code=0, out="", err="", timed_out=False):
    return ProcessResult(("copilot",), code, out, err, 0.1, timed_out)


def test_build_copilot_args_is_noninteractive_and_json():
    cfg = CopilotProviderConfig(executable="copilot", output_format="json", no_ask_user=True)
    args = build_copilot_args("/speckit-plan", "ctx", cfg)
    assert args[0] == "copilot"
    assert "-p" in args
    prompt = args[args.index("-p") + 1]
    assert "/speckit-plan" in prompt and "ctx" in prompt
    assert "--no-ask-user" in args
    assert "--output-format=json" in args


def test_copilot_success_normalizes(tmp_path: Path):
    provider = CopilotProvider(CopilotProviderConfig(), StubExecutor(pr(0, '{"type":"result","result":"done"}\n')))
    result = provider.execute(skill="/speckit-specify", prompt="ctx", cwd=tmp_path, timeout_seconds=30)
    assert result.status == "success"
    assert result.exit_code == 0


def test_copilot_timeout_is_failure_type_timeout(tmp_path: Path):
    provider = CopilotProvider(CopilotProviderConfig(), StubExecutor(pr(None, timed_out=True)))
    result = provider.execute(skill="/x", prompt="", cwd=tmp_path, timeout_seconds=1)
    assert result.status == "failed"
    assert result.failure_type is FailureType.TIMEOUT


def test_copilot_quota_exhausted_pauses(tmp_path: Path):
    provider = CopilotProvider(CopilotProviderConfig(), StubExecutor(pr(1, err="You have exhausted your premium request quota")))
    result = provider.execute(skill="/x", prompt="", cwd=tmp_path, timeout_seconds=1)
    assert result.status == "paused"
    assert result.failure_type is FailureType.QUOTA_EXHAUSTED


def test_copilot_rate_limit_pauses(tmp_path: Path):
    provider = CopilotProvider(CopilotProviderConfig(), StubExecutor(pr(1, err="rate limit exceeded; try again later")))
    result = provider.execute(skill="/x", prompt="", cwd=tmp_path, timeout_seconds=1)
    assert result.status == "paused"
    assert result.failure_type is FailureType.RATE_LIMITED


def test_copilot_authentication_pauses(tmp_path: Path):
    provider = CopilotProvider(CopilotProviderConfig(), StubExecutor(pr(1, err="authentication failed: please login")))
    result = provider.execute(skill="/x", prompt="", cwd=tmp_path, timeout_seconds=1)
    assert result.status == "paused"
    assert result.failure_type is FailureType.AUTHENTICATION


def test_unknown_nonzero_is_process_error(tmp_path: Path):
    provider = CopilotProvider(CopilotProviderConfig(), StubExecutor(pr(2, err="boom")))
    result = provider.execute(skill="/x", prompt="", cwd=tmp_path, timeout_seconds=1)
    assert result.status == "failed"
    assert result.failure_type is FailureType.PROCESS_ERROR


def test_provider_never_mutates_workspace_on_quota_failure(tmp_path: Path):
    tracked = tmp_path / "partial.txt"; tracked.write_text("keep", encoding="utf-8")
    provider = CopilotProvider(CopilotProviderConfig(), StubExecutor(pr(1, err="quota exhausted")))
    provider.execute(skill="/speckit-implement", prompt="", cwd=tmp_path, timeout_seconds=1)
    assert tracked.read_text(encoding="utf-8") == "keep"


def test_classifier_handles_patterns():
    assert classify_copilot_failure(pr(1, err="quota exhausted")) is FailureType.QUOTA_EXHAUSTED

def test_copilot_args_include_configured_extra_args():
    cfg = CopilotProviderConfig(extra_args=["--allow-tool=read", "--allow-tool=write"])
    args = build_copilot_args("/speckit-plan", "ctx", cfg)
    assert "--allow-tool=read" in args
    assert "--allow-tool=write" in args

def test_copilot_jsonl_output_returns_decoded_final_result(tmp_path: Path):
    stdout = '{"type":"progress","message":"working"}\n' + '{"type":"result","result":"<HARNESS_RESULT>\\noutcome: complete\\n</HARNESS_RESULT>"}\n'
    provider = CopilotProvider(CopilotProviderConfig(), StubExecutor(pr(0, stdout)))
    result = provider.execute(skill="/speckit-converge", prompt="ctx", cwd=tmp_path, timeout_seconds=30)
    assert result.output == "<HARNESS_RESULT>\noutcome: complete\n</HARNESS_RESULT>"
