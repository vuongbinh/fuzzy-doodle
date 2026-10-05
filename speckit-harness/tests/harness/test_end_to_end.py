from __future__ import annotations

import json
from pathlib import Path

from harness.cli import main
from harness.config import ContextConfig, HarnessConfig, LimitsConfig, LoggingConfig, ProviderConfig, StateConfig, ValidationConfig
from harness.context.builder import ContextBuilder
from harness.context.repository import RepositoryIndex
from harness.models import AgentResult, FailureType, RunStatus, ValidationResult
from harness.providers.base import ProviderCall, ProviderRegistry
from harness.state.store import StateStore
from harness.workflow.engine import WorkflowEngine


class ScenarioProvider:
    def __init__(self, name: str, root: Path, script: list[str | FailureType]):
        self.name = name; self.root = root; self.script = list(script); self.calls = []
    def execute(self, *, skill, prompt, cwd, timeout_seconds):
        self.calls.append(ProviderCall(skill, prompt, cwd, timeout_seconds))
        item = self.script.pop(0)
        d = self.root / "specs/E2E"; d.mkdir(parents=True, exist_ok=True)
        if skill == "/speckit-specify": (d / "spec.md").write_text("spec", encoding="utf-8")
        elif skill == "/speckit-plan": (d / "plan.md").write_text("plan", encoding="utf-8")
        elif skill == "/speckit-tasks": (d / "tasks.md").write_text(f"tasks {len(self.calls)}", encoding="utf-8")
        elif skill == "/speckit-implement": (self.root / "partial.txt").write_text("keep", encoding="utf-8")
        if isinstance(item, FailureType):
            return AgentResult(self.name, "paused", 1, item.value, failure_type=item, duration_seconds=.1)
        output = f"outcome: {item}" if skill == "/speckit-converge" else item
        return AgentResult(self.name, "success", 0, output, duration_seconds=.1)


class SequenceValidator:
    def __init__(self, sequence): self.sequence = list(sequence); self.calls = 0
    def run_all(self, root):
        self.calls += 1
        if len(self.sequence) > 1: return self.sequence.pop(0)
        return self.sequence[0]


def cfg(max_conv=2):
    return HarnessConfig(1, ProviderConfig("copilot"), LimitsConfig(max_conv,1), ValidationConfig(), ContextConfig(), StateConfig(), LoggingConfig())


def engine(tmp_path, providers, validator, max_conv=2):
    c = cfg(max_conv)
    store = StateStore(tmp_path / c.state.root)
    return WorkflowEngine(tmp_path, c, store, ProviderRegistry(providers), ContextBuilder(tmp_path, c, RepositoryIndex()), validator), store


def test_e2e_clean_success_persists_state_and_metrics(tmp_path: Path):
    p = ScenarioProvider("copilot", tmp_path, ["ok","ok","ok","ok","complete"])
    v = SequenceValidator([[ValidationResult("tests","passed",0,.1)]])
    e, store = engine(tmp_path, [p], v)
    state = e.start("E2E", "small task")
    assert state.status is RunStatus.COMPLETED
    assert store.exists("E2E")
    metrics = json.loads((tmp_path / ".speckit-harness/runs/E2E/metrics.json").read_text())
    assert metrics["provider_calls"] == 5
    assert metrics["validation_runs"] == 1


def test_e2e_validation_repair_skips_upstream_stages(tmp_path: Path):
    p = ScenarioProvider("copilot", tmp_path, ["ok","ok","ok","ok","remaining_work","ok","ok","complete"])
    v = SequenceValidator([
        [ValidationResult("tests","failed",1,.1)],
        [ValidationResult("tests","passed",0,.1)],
    ])
    e, _ = engine(tmp_path, [p], v)
    assert e.start("E2E", "small task").status is RunStatus.COMPLETED
    skills = [c.skill for c in p.calls]
    assert skills.count("/speckit-specify") == 1
    assert skills.count("/speckit-plan") == 1
    assert skills.count("/speckit-implement") == 2


def test_e2e_quota_switch_resume_keeps_partial_changes(tmp_path: Path):
    c = ScenarioProvider("copilot", tmp_path, ["ok","ok","ok",FailureType.QUOTA_EXHAUSTED])
    a = ScenarioProvider("antigravity", tmp_path, ["ok","complete"])
    v = SequenceValidator([[ValidationResult("tests","passed",0,.1)]])
    e, store = engine(tmp_path, [c,a], v)
    paused = e.start("E2E", "small task")
    assert paused.status is RunStatus.PAUSED_PROVIDER
    assert (tmp_path / "partial.txt").read_text() == "keep"
    paused.provider = "antigravity"; store.save(paused)
    assert e.resume("E2E").status is RunStatus.COMPLETED
    assert (tmp_path / "partial.txt").read_text() == "keep"


def test_e2e_convergence_limit_pauses(tmp_path: Path):
    p = ScenarioProvider("copilot", tmp_path, ["ok","ok","ok","ok","remaining_work","ok","ok","remaining_work"])
    v = SequenceValidator([[ValidationResult("tests","passed",0,.1)]])
    e, _ = engine(tmp_path, [p], v, max_conv=2)
    state = e.start("E2E", "small task")
    assert state.status is RunStatus.PAUSED_USER
    assert state.last_failure["type"] == "convergence_limit_reached"


def test_cli_status_rejects_corrupt_state_instead_of_overwriting(tmp_path: Path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    h = tmp_path / ".speckit-harness"; h.mkdir()
    (h / "config.yaml").write_text(
        """version: 1
provider:
  active: copilot
  copilot: {}
  antigravity: {enabled: true, automatic_fallback: false, executable: agy}
limits: {max_convergence_iterations: 2, max_provider_retries: 1}
validation: {stop_on_failure: false, commands: []}
context: {use_project_index: true, include_raw_logs: false, max_diagnostic_lines: 80}
state: {root: .speckit-harness/runs}
logging: {save_provider_transcript: false, redact_env: []}
""", encoding="utf-8")
    p = h / "runs/E2E/state.json"; p.parent.mkdir(parents=True); p.write_text("{bad", encoding="utf-8")
    assert main(["status", "E2E"]) == 2
    assert "invalid state" in capsys.readouterr().err
    assert p.read_text(encoding="utf-8") == "{bad"

def test_e2e_validation_raw_output_is_written_to_local_log(tmp_path: Path):
    from harness.models import ValidationResult
    p = ScenarioProvider("copilot", tmp_path, ["ok","ok","ok","ok","complete"])
    result = ValidationResult("tests", "failed", 1, .1, raw_output="full raw validation output")
    v = SequenceValidator([[result]])
    e, _ = engine(tmp_path, [p], v)
    e.start("E2E", "small task")
    log = tmp_path / ".speckit-harness/runs/E2E/logs/validation-tests.log"
    assert log.read_text(encoding="utf-8") == "full raw validation output"
