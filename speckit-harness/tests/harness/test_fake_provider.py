from pathlib import Path
import pytest

from harness.models import AgentResult
from harness.providers.base import AgentProvider, ProviderRegistry
from harness.providers.fake import FakeProvider, UnexpectedProviderCall


def test_fake_provider_returns_scripted_result_and_records_call(tmp_path: Path):
    provider = FakeProvider([AgentResult(provider="fake", status="success", exit_code=0, output="done")])
    result = provider.execute(skill="/speckit-specify", prompt="context", cwd=tmp_path, timeout_seconds=30)
    assert result.status == "success"
    assert provider.calls[0].skill == "/speckit-specify"
    assert provider.calls[0].prompt == "context"


def test_fake_provider_raises_when_script_exhausted(tmp_path: Path):
    provider = FakeProvider([])
    with pytest.raises(UnexpectedProviderCall):
        provider.execute(skill="/x", prompt="", cwd=tmp_path, timeout_seconds=1)


def test_provider_registry_resolves_by_name():
    fake = FakeProvider([])
    registry = ProviderRegistry([fake])
    assert registry.get("fake") is fake
    with pytest.raises(KeyError):
        registry.get("missing")
