"""Profiles (a kind of team) and team configs (one actual team)."""

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator


class ConfigError(Exception):
    pass


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Profile(_Strict):
    name: str
    stages: list[str]
    spec_instructions: str
    testplan_instructions: str
    trigger_label: str
    min_description_words: int = 5


class RemoteAgent(_Strict):
    url: str
    token_env: str

    @field_validator("url")
    @classmethod
    def _https_only(cls, url: str) -> str:
        if not url.startswith("https://"):
            raise ValueError("agent url must use https")
        return url


class Team(_Strict):
    name: str
    profile: Profile
    repo: str
    base_branch: str
    jira_project: str
    approver: str
    deputy: str
    models: dict[str, str]
    gateway_key_env: str
    agents: dict[Literal["spec", "testplan"], RemoteAgent] = Field(default_factory=dict)
    callers: dict[str, str] = Field(default_factory=dict)
    enabled: bool = True

    @property
    def approvers(self) -> set[str]:
        return {self.approver.lower(), self.deputy.lower()}


def _read(directory: Path) -> list[tuple[Path, dict]]:
    return [(p, yaml.safe_load(p.read_text())) for p in sorted(directory.glob("*.yaml"))]


def load_teams(config_dir: Path) -> dict[str, Team]:
    teams: dict[str, Team] = {}
    projects: set[str] = set()
    try:
        profiles = {p.name: p for p in (Profile(**d) for _, d in _read(config_dir / "profiles"))}
        for path, data in _read(config_dir / "teams"):
            profile = profiles.get(data.get("profile"))
            if profile is None:
                raise ConfigError(f"{path.name}: unknown profile {data.get('profile')!r}")
            team = Team(**(data | {"profile": profile}))
            if team.name in teams:
                raise ConfigError(f"{path.name}: duplicate team name {team.name!r}")
            if team.jira_project in projects:
                raise ConfigError(f"{path.name}: jira_project {team.jira_project!r} already used")
            teams[team.name] = team
            projects.add(team.jira_project)
    except (ValidationError, yaml.YAMLError) as e:
        raise ConfigError(str(e)) from e
    return teams
