from __future__ import annotations

import re
from collections.abc import Callable
from datetime import datetime


_TICKET_KEY = re.compile(r"\b([A-Za-z][A-Za-z0-9]*-\d+)\b")


def generate_task_id(task: str, *, now: datetime | None = None) -> str:
    timestamp = now or datetime.now()
    match = _TICKET_KEY.search(task)
    prefix = match.group(1).upper() if match else "TASK"
    return f"{prefix}-{timestamp:%Y%m%d-%H%M%S}"


def generate_unique_task_id(
    task: str,
    *,
    exists: Callable[[str], bool],
    now: datetime | None = None,
) -> str:
    base = generate_task_id(task, now=now)
    if not exists(base):
        return base

    suffix = 2
    while exists(f"{base}-{suffix}"):
        suffix += 1
    return f"{base}-{suffix}"
