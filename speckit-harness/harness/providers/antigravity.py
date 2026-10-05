from __future__ import annotations

from pathlib import Path

from harness.config import AntigravityProviderConfig
from harness.execution.process import ProcessExecutor
from harness.models import AgentResult, FailureType


def build_antigravity_args(skill: str, prompt: str, config: AntigravityProviderConfig) -> tuple[str, ...]:
    executable = config.executable or "agy"
    combined = f"{skill}\n\n{prompt}".strip()
    return (executable, "-p", combined)


class AntigravityProvider:
    name = "antigravity"

    def __init__(self, config: AntigravityProviderConfig, executor: ProcessExecutor):
        self.config = config
        self.executor = executor

    def execute(self, *, skill: str, prompt: str, cwd: Path, timeout_seconds: int) -> AgentResult:
        process = self.executor.run(
            build_antigravity_args(skill, prompt, self.config),
            cwd=cwd,
            timeout_seconds=timeout_seconds,
        )
        text = f"{process.stdout}\n{process.stderr}".lower()
        failure = None
        status = "success"
        if process.timed_out:
            failure, status = FailureType.TIMEOUT, "failed"
        elif process.exit_code != 0:
            if "quota" in text or "usage limit" in text:
                failure, status = FailureType.QUOTA_EXHAUSTED, "paused"
            elif "rate limit" in text or "too many requests" in text:
                failure, status = FailureType.RATE_LIMITED, "paused"
            elif "auth" in text or "sign in" in text or "login" in text:
                failure, status = FailureType.AUTHENTICATION, "paused"
            else:
                failure, status = FailureType.PROCESS_ERROR, "failed"
        return AgentResult(
            provider=self.name,
            status=status,
            exit_code=process.exit_code,
            output=process.stdout or process.stderr,
            failure_type=failure,
            duration_seconds=process.duration_seconds,
        )
