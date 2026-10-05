from __future__ import annotations

from collections.abc import Sequence

from harness.models import ProcessResult, ValidationResult

_ENV_PATTERNS = (
    "command not found", "permission denied", "no such file or directory",
    "docker daemon", "cannot connect to the docker", "network is unreachable",
)


def classify_validation_process(name: str, process: ProcessResult) -> ValidationResult:
    text = f"{process.stdout}\n{process.stderr}".strip()
    low = text.lower()
    env_failure = process.timed_out or process.exit_code in {126, 127} or any(p in low for p in _ENV_PATTERNS)
    if env_failure:
        status = "environment_failure"
    elif process.exit_code == 0:
        status = "passed"
    else:
        status = "failed"
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    diagnostics = [{"message": line} for line in lines[-20:]]
    return ValidationResult(
        name=name,
        status=status,
        exit_code=process.exit_code,
        duration_seconds=process.duration_seconds,
        summary={"line_count": len(lines)},
        diagnostics=diagnostics,
        raw_output=text,
    )


def summarize_validation(results: Sequence[ValidationResult]) -> dict[str, object]:
    counts = {"passed": 0, "failed": 0, "environment_failure": 0}
    for result in results:
        counts[result.status] += 1
    return {
        **counts,
        "commands": [
            {"name": r.name, "status": r.status, "exit_code": r.exit_code, "diagnostics": r.diagnostics}
            for r in results
        ],
    }


def has_environment_failure(results: Sequence[ValidationResult]) -> bool:
    return any(r.status == "environment_failure" for r in results)
