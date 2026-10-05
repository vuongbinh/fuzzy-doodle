from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


class ConfigError(ValueError):
    pass


@dataclass(slots=True)
class CopilotProviderConfig:
    executable: str = "copilot"
    timeout_seconds: int = 1800
    output_format: str = "json"
    no_ask_user: bool = True
    extra_args: list[str] = field(default_factory=list)


@dataclass(slots=True)
class AntigravityProviderConfig:
    enabled: bool = True
    automatic_fallback: bool = False
    executable: str | None = None


@dataclass(slots=True)
class ProviderConfig:
    active: str
    copilot: CopilotProviderConfig = field(default_factory=CopilotProviderConfig)
    antigravity: AntigravityProviderConfig = field(default_factory=AntigravityProviderConfig)


@dataclass(slots=True)
class LimitsConfig:
    max_convergence_iterations: int = 2
    max_provider_retries: int = 1


@dataclass(slots=True)
class ValidationCommandConfig:
    name: str
    command: str
    timeout_seconds: int = 300


@dataclass(slots=True)
class ValidationConfig:
    stop_on_failure: bool = False
    commands: list[ValidationCommandConfig] = field(default_factory=list)


@dataclass(slots=True)
class ContextConfig:
    use_project_index: bool = True
    include_raw_logs: bool = False
    max_diagnostic_lines: int = 80


@dataclass(slots=True)
class StateConfig:
    root: str = ".speckit-harness/runs"


@dataclass(slots=True)
class LoggingConfig:
    save_provider_transcript: bool = False
    redact_env: list[str] = field(default_factory=lambda: ["API_KEY", "TOKEN", "PASSWORD"])


@dataclass(slots=True)
class HarnessConfig:
    version: int
    provider: ProviderConfig
    limits: LimitsConfig
    validation: ValidationConfig
    context: ContextConfig
    state: StateConfig
    logging: LoggingConfig


def _required(data: dict[str, Any], key: str) -> dict[str, Any]:
    value = data.get(key)
    if not isinstance(value, dict):
        raise ConfigError(f"missing required section: {key}")
    return value


def load_config(path: Path) -> HarnessConfig:
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if not isinstance(raw, dict):
        raise ConfigError("configuration root must be a mapping")

    provider_raw = _required(raw, "provider")
    limits_raw = _required(raw, "limits")
    validation_raw = _required(raw, "validation")
    context_raw = _required(raw, "context")
    state_raw = _required(raw, "state")
    logging_raw = _required(raw, "logging")

    if "active" not in provider_raw:
        raise ConfigError("missing required setting: provider.active")

    copilot_raw = provider_raw.get("copilot") or {}
    antigravity_raw = provider_raw.get("antigravity") or {}
    commands = [
        ValidationCommandConfig(
            name=str(item["name"]),
            command=str(item["command"]),
            timeout_seconds=int(item.get("timeout_seconds", 300)),
        )
        for item in (validation_raw.get("commands") or [])
    ]

    return HarnessConfig(
        version=int(raw.get("version", 1)),
        provider=ProviderConfig(
            active=str(provider_raw["active"]),
            copilot=CopilotProviderConfig(
                executable=str(copilot_raw.get("executable", "copilot")),
                timeout_seconds=int(copilot_raw.get("timeout_seconds", 1800)),
                output_format=str(copilot_raw.get("output_format", "json")),
                no_ask_user=bool(copilot_raw.get("no_ask_user", True)),
                extra_args=[str(v) for v in copilot_raw.get("extra_args", [])],
            ),
            antigravity=AntigravityProviderConfig(
                enabled=bool(antigravity_raw.get("enabled", True)),
                automatic_fallback=bool(antigravity_raw.get("automatic_fallback", False)),
                executable=antigravity_raw.get("executable"),
            ),
        ),
        limits=LimitsConfig(
            max_convergence_iterations=int(limits_raw.get("max_convergence_iterations", 2)),
            max_provider_retries=int(limits_raw.get("max_provider_retries", 1)),
        ),
        validation=ValidationConfig(
            stop_on_failure=bool(validation_raw.get("stop_on_failure", False)),
            commands=commands,
        ),
        context=ContextConfig(
            use_project_index=bool(context_raw.get("use_project_index", True)),
            include_raw_logs=bool(context_raw.get("include_raw_logs", False)),
            max_diagnostic_lines=int(context_raw.get("max_diagnostic_lines", 80)),
        ),
        state=StateConfig(root=str(state_raw.get("root", ".speckit-harness/runs"))),
        logging=LoggingConfig(
            save_provider_transcript=bool(logging_raw.get("save_provider_transcript", False)),
            redact_env=[str(v) for v in logging_raw.get("redact_env", ["API_KEY", "TOKEN", "PASSWORD"])],
        ),
    )
