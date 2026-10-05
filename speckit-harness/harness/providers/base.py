from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from harness.models import AgentResult


class AgentProvider(Protocol):
    name: str
    def execute(self, *, skill: str, prompt: str, cwd: Path, timeout_seconds: int) -> AgentResult: ...


@dataclass(slots=True)
class ProviderCall:
    skill: str
    prompt: str
    cwd: Path
    timeout_seconds: int


class ProviderRegistry:
    def __init__(self, providers: list[AgentProvider]):
        self._providers = {p.name: p for p in providers}

    def get(self, name: str) -> AgentProvider:
        return self._providers[name]
