from pathlib import Path

import pytest
import yaml

from agentflow.config import ConfigError, load_teams

PROFILE = {
    "name": "automation-qa",
    "stages": ["spec", "testplan"],
    "spec_instructions": "spec rules",
    "testplan_instructions": "plan rules",
    "trigger_label": "agentflow",
}
TEAM = {
    "name": "qa",
    "profile": "automation-qa",
    "repo": "o/r",
    "base_branch": "main",
    "jira_project": "QA",
    "approver": "QA-Lead",
    "deputy": "qa-deputy",
    "models": {"spec": "strong", "testplan": "cheap"},
    "gateway_key_env": "QA_GATEWAY_KEY",
}


def write(root: Path, *teams: dict) -> Path:
    (root / "profiles").mkdir()
    (root / "teams").mkdir()
    (root / "profiles" / "qa.yaml").write_text(yaml.safe_dump(PROFILE))
    for i, team in enumerate(teams):
        (root / "teams" / f"t{i}.yaml").write_text(yaml.safe_dump(team))
    return root


def test_loads_team_with_its_profile(tmp_path):
    t = load_teams(write(tmp_path, TEAM))["qa"]
    assert t.profile.name == "automation-qa"
    assert t.approvers == {"qa-lead", "qa-deputy"}


def test_unknown_profile_is_rejected(tmp_path):
    with pytest.raises(ConfigError, match="profile"):
        load_teams(write(tmp_path, TEAM | {"profile": "nope"}))


def test_two_teams_cannot_share_a_jira_project(tmp_path):
    with pytest.raises(ConfigError, match="jira_project"):
        load_teams(write(tmp_path, TEAM, TEAM | {"name": "backend"}))


@pytest.mark.parametrize("agents", [
    {"spec": {"url": "http://a.example", "token_env": "T"}},
])
def test_remote_agent_must_be_https(tmp_path, agents):
    with pytest.raises(ConfigError, match="https"):
        load_teams(write(tmp_path, TEAM | {"agents": agents}))


def test_second_team_needs_only_yaml(tmp_path):
    other = TEAM | {"name": "backend", "jira_project": "BE"}
    assert set(load_teams(write(tmp_path, TEAM, other))) == {"qa", "backend"}


def test_shipped_config_is_valid():
    teams = load_teams(Path(__file__).parent.parent / "config")
    assert teams["qa"].profile.stages == ["spec", "testplan"]
