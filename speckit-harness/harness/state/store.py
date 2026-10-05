from __future__ import annotations

import json
import os
from pathlib import Path

from harness.models import RunState


class StateStoreError(RuntimeError):
    pass


class StateStore:
    def __init__(self, root: Path):
        self.root = root

    def _path(self, task_id: str) -> Path:
        return self.root / task_id / "state.json"

    def exists(self, task_id: str) -> bool:
        return self._path(task_id).is_file()

    def load(self, task_id: str) -> RunState:
        path = self._path(task_id)
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                raise ValueError("state root must be an object")
            return RunState.from_dict(data)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            raise StateStoreError(f"invalid state for {task_id}: {exc}") from exc

    def save(self, state: RunState) -> Path:
        path = self._path(state.task_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name("state.json.tmp")
        try:
            with tmp.open("w", encoding="utf-8") as fh:
                json.dump(state.to_dict(), fh, indent=2, sort_keys=True)
                fh.write("\n")
                fh.flush()
                os.fsync(fh.fileno())
            tmp.replace(path)
        except OSError as exc:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass
            raise StateStoreError(f"failed to save state for {state.task_id}: {exc}") from exc
        return path
