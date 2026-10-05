from __future__ import annotations

from pathlib import Path

from harness.models import AgentResult
from harness.providers.base import ProviderCall


class UnexpectedProviderCall(RuntimeError):
    pass


class FakeProvider:
    name = "fake"

    def __init__(self, scripted_results: list[AgentResult]):
        self._results = list(scripted_results)
        self.calls: list[ProviderCall] = []

    def execute(self, *, skill: str, prompt: str, cwd: Path, timeout_seconds: int) -> AgentResult:
        self.calls.append(ProviderCall(skill, prompt, cwd, timeout_seconds))
        if not self._results:
            raise UnexpectedProviderCall(f"unexpected provider call: {skill}")
        return self._results.pop(0)
