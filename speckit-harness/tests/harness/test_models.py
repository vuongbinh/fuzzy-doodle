from pathlib import Path

import pytest

from harness.config import ConfigError, load_config
from harness.models import AgentResult, RunState, RunStatus, WorkflowState


def test_core_model_values_and_agent_defaults():
    assert WorkflowState.SPECIFY.value == "specify"
    assert WorkflowState.VALIDATE.value == "validate"
    assert RunStatus.PAUSED_PROVIDER.value == "paused_provider"

    result = AgentResult(provider="copilot", status="success", exit_code=0, output="ok")
    assert result.failure_type is None


def test_run_state_defaults_iteration_counters():
    state = RunState.new(task_id="TC-1", provider="copilot")
    assert state.current_state is WorkflowState.NEW
    assert state.iterations == {
        "specify": 0,
        "plan": 0,
        "tasks": 0,
        "implement": 0,
        "validate": 0,
        "converge": 0,
    }


def test_load_config_reads_required_values(tmp_path: Path):
    path = tmp_path / "config.yaml"
    path.write_text(
        """
version: 1
provider:
  active: copilot
  copilot:
    executable: copilot
    timeout_seconds: 1800
    output_format: json
    no_ask_user: true
  antigravity:
    enabled: true
    automatic_fallback: false
limits:
  max_convergence_iterations: 2
  max_provider_retries: 1
validation:
  stop_on_failure: false
  commands: []
context:
  use_project_index: true
  include_raw_logs: false
  max_diagnostic_lines: 80
state:
  root: .speckit-harness/runs
logging:
  save_provider_transcript: false
  redact_env: [API_KEY, TOKEN, PASSWORD]
""",
        encoding="utf-8",
    )
    config = load_config(path)
    assert config.provider.active == "copilot"
    assert config.limits.max_convergence_iterations == 2
    assert config.context.include_raw_logs is False


def test_load_config_rejects_missing_required_section(tmp_path: Path):
    path = tmp_path / "config.yaml"
    path.write_text("version: 1\nprovider: {active: copilot}\n", encoding="utf-8")
    with pytest.raises(ConfigError, match="missing required section"):
        load_config(path)


def test_load_config_accepts_null_validation_commands_as_empty_list(tmp_path: Path):
    path = tmp_path / "config.yaml"
    path.write_text(
        """
version: 1
provider:
  active: copilot
  copilot: {}
  antigravity: {}
limits: {}
validation:
  stop_on_failure: false
  commands:
context: {}
state:
  root: .speckit-harness/runs
logging: {}
""",
        encoding="utf-8",
    )

    config = load_config(path)

    assert config.validation.commands == []
