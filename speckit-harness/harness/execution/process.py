from __future__ import annotations

import subprocess
import time
from collections.abc import Mapping, Sequence
from pathlib import Path

from harness.models import ProcessResult


class ProcessExecutor:
    def run(
        self,
        args: Sequence[str],
        *,
        cwd: Path,
        timeout_seconds: float,
        env: Mapping[str, str] | None = None,
    ) -> ProcessResult:
        started = time.monotonic()
        try:
            completed = subprocess.run(
                list(args),
                cwd=cwd,
                env=None if env is None else dict(env),
                capture_output=True,
                text=True,
                timeout=timeout_seconds,
                check=False,
            )
            return ProcessResult(tuple(args), completed.returncode, completed.stdout, completed.stderr, time.monotonic() - started, False)
        except subprocess.TimeoutExpired as exc:
            stdout = exc.stdout.decode() if isinstance(exc.stdout, bytes) else (exc.stdout or "")
            stderr = exc.stderr.decode() if isinstance(exc.stderr, bytes) else (exc.stderr or "")
            return ProcessResult(tuple(args), None, stdout, stderr, time.monotonic() - started, True)
        except OSError as exc:
            return ProcessResult(tuple(args), 127, "", str(exc), time.monotonic() - started, False)
