from pathlib import Path

from harness.config import AntigravityProviderConfig
from harness.models import ProcessResult
from harness.providers.antigravity import AntigravityProvider, build_antigravity_args


class StubExecutor:
    def __init__(self, result): self.result = result
    def run(self, args, *, cwd, timeout_seconds, env=None): return self.result


def test_antigravity_headless_command_uses_agy_print_mode():
    cfg = AntigravityProviderConfig(executable="agy")
    args = build_antigravity_args("/speckit-plan", "ctx", cfg)
    assert args[0] == "agy"
    assert "-p" in args
    prompt = args[args.index("-p") + 1]
    assert "/speckit-plan" in prompt and "ctx" in prompt


def test_antigravity_success_normalizes(tmp_path: Path):
    process = ProcessResult(("agy",), 0, "done", "", 0.2)
    provider = AntigravityProvider(AntigravityProviderConfig(executable="agy"), StubExecutor(process))
    result = provider.execute(skill="/x", prompt="ctx", cwd=tmp_path, timeout_seconds=30)
    assert result.status == "success"
    assert result.provider == "antigravity"
