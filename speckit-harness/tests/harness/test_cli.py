from pathlib import Path

from harness.cli import build_parser, main


def test_parser_supports_run_and_provider_commands():
    parser = build_parser()
    args = parser.parse_args(["run", "TC-123", "--task", "Automate login"])
    assert args.command == "run"
    assert args.task_id == "TC-123"
    assert args.task == "Automate login"

    generated = parser.parse_args(["run", "--task", "Implement STC-4752"])
    assert generated.task_id is None
    assert generated.task == "Implement STC-4752"

    status = parser.parse_args(["status", "TC-123", "--json"])
    assert status.json is True

    args = parser.parse_args(["provider", "set", "antigravity"])
    assert args.command == "provider"
    assert args.provider_command == "set"
    assert args.name == "antigravity"


def test_provider_set_only_updates_current_provider(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".speckit-harness").mkdir()
    (tmp_path / ".speckit-harness/config.yaml").write_text(
        """
version: 1
provider:
  active: copilot
  copilot: {executable: copilot, timeout_seconds: 1800, output_format: json, no_ask_user: true}
  antigravity: {enabled: true, automatic_fallback: false, executable: agy}
limits: {max_convergence_iterations: 2, max_provider_retries: 1}
validation: {stop_on_failure: false, commands: []}
context: {use_project_index: true, include_raw_logs: false, max_diagnostic_lines: 80}
state: {root: .speckit-harness/runs}
logging: {save_provider_transcript: false, redact_env: [TOKEN]}
""",
        encoding="utf-8",
    )
    assert main(["provider", "set", "antigravity"]) == 0
    assert (tmp_path / ".speckit-harness/current-provider").read_text().strip() == "antigravity"
    assert not (tmp_path / ".speckit-harness/runs").exists()
