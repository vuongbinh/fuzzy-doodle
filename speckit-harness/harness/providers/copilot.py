from __future__ import annotations

import json
from pathlib import Path

from harness.config import CopilotProviderConfig
from harness.execution.process import ProcessExecutor
from harness.models import AgentResult, FailureType, ProcessResult


def build_copilot_args(skill: str, prompt: str, config: CopilotProviderConfig) -> tuple[str, ...]:
    combined = f"{skill}\n\n{prompt}".strip()
    args = [config.executable, "-p", combined]
    if config.no_ask_user:
        args.append("--no-ask-user")
    if config.output_format:
        args.append(f"--output-format={config.output_format}")
    args.extend(config.extra_args)
    return tuple(args)


def classify_copilot_failure(process: ProcessResult) -> FailureType | None:
    if process.timed_out:
        return FailureType.TIMEOUT
    if process.exit_code == 0:
        return None
    text = f"{process.stdout}\n{process.stderr}".lower()
    if any(p in text for p in ("quota exhausted", "exhausted your", "quota has been exhausted", "premium request quota")):
        return FailureType.QUOTA_EXHAUSTED
    if any(p in text for p in ("rate limit", "too many requests", "retry after")):
        return FailureType.RATE_LIMITED
    if any(p in text for p in ("authentication failed", "not authenticated", "please login", "please log in", "unauthorized")):
        return FailureType.AUTHENTICATION
    return FailureType.PROCESS_ERROR


def _extract_final_output(output: str) -> str:
    final: str | None = None
    for line in output.splitlines():
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(record, dict):
            continue
        if record.get("type") == "result":
            value = record.get("result")
            if isinstance(value, str):
                final = value
            elif value is not None:
                final = json.dumps(value, ensure_ascii=False)
    return final if final is not None else output


def _extract_session_id(output: str) -> str | None:
    for line in output.splitlines():
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(record, dict):
            for key in ("session_id", "sessionId", "sessionID"):
                if record.get(key):
                    return str(record[key])
    return None


class CopilotProvider:
    name = "copilot"

    def __init__(self, config: CopilotProviderConfig, executor: ProcessExecutor):
        self.config = config
        self.executor = executor

    def execute(self, *, skill: str, prompt: str, cwd: Path, timeout_seconds: int) -> AgentResult:
        process = self.executor.run(
            build_copilot_args(skill, prompt, self.config),
            cwd=cwd,
            timeout_seconds=timeout_seconds,
        )
        failure = classify_copilot_failure(process)
        output = _extract_final_output(process.stdout) if process.stdout else process.stderr
        if failure is None:
            status = "success"
        elif failure in {FailureType.QUOTA_EXHAUSTED, FailureType.RATE_LIMITED, FailureType.AUTHENTICATION}:
            status = "paused"
        else:
            status = "failed"
        return AgentResult(
            provider=self.name,
            status=status,
            exit_code=process.exit_code,
            output=output,
            session_id=_extract_session_id(process.stdout),
            failure_type=failure,
            duration_seconds=process.duration_seconds,
        )
