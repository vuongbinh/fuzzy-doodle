from __future__ import annotations

import shlex
from pathlib import Path

from harness.config import ValidationConfig
from harness.execution.process import ProcessExecutor
from harness.models import ValidationResult
from harness.validation.parser import classify_validation_process


class ValidationRunner:
    def __init__(self, config: ValidationConfig, executor: ProcessExecutor):
        self.config = config
        self.executor = executor

    def run_all(self, project_root: Path) -> list[ValidationResult]:
        results: list[ValidationResult] = []
        for command in self.config.commands:
            process = self.executor.run(
                shlex.split(command.command),
                cwd=project_root,
                timeout_seconds=command.timeout_seconds,
            )
            result = classify_validation_process(command.name, process)
            results.append(result)
            if self.config.stop_on_failure and result.status != "passed":
                break
        return results
