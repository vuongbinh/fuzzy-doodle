"""The user's choice of provider, model and key.

This module must not import lightrag: importing it loads `.env` into the
environment, which would hide which values came from the user's shell.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import dotenv_values, set_key

PROVIDER_VAR = "NEWSGRAPH_PROVIDER"
MODEL_VAR = "NEWSGRAPH_MODEL"
BASE_URL_VAR = "NEWSGRAPH_BASE_URL"
PROVIDER_TRIES = 3


@dataclass(frozen=True)
class ModelSettings:
    provider: str
    model: str
    api_key: str = field(default="", repr=False)
    base_url: str = ""


@dataclass(frozen=True)
class Provider:
    label: str
    key_var: str | None
    default_model: str = ""
    default_base_url: str = ""
    needs_base_url: bool = False
    key_optional: bool = False


PROVIDERS = {
    "anthropic": Provider("Anthropic", "ANTHROPIC_API_KEY", "claude-haiku-5-5"),
    "openai": Provider("OpenAI", "OPENAI_API_KEY"),
    "gemini": Provider("Google Gemini", "GEMINI_API_KEY"),
    "ollama": Provider(
        "Ollama (local, no key)",
        None,
        default_base_url="http://localhost:11434",
        needs_base_url=True,
    ),
    "openai_compatible": Provider(
        "Other OpenAI-compatible",
        "NEWSGRAPH_API_KEY",
        needs_base_url=True,
        key_optional=True,
    ),
}


class NotConfigured(RuntimeError):
    """No usable model settings were found."""


class SetupFailed(RuntimeError):
    """The settings the user gave cannot be used."""


def redact(text: str, secret: str) -> str:
    return text.replace(secret, "***") if secret else text


def _stored(env_file: Path) -> dict[str, str]:
    values = dotenv_values(env_file, encoding="utf-8")
    return {name: value for name, value in values.items() if value}


def _merged(env: Mapping[str, str], env_file: Path) -> dict[str, str]:
    """Settings from `.env`, overridden by the environment."""
    return _stored(env_file) | {name: value for name, value in env.items() if value}


def load_settings(env: Mapping[str, str], env_file: Path) -> ModelSettings:
    values = _merged(env, env_file)
    name = values.get(PROVIDER_VAR, "")
    provider = PROVIDERS.get(name)
    if provider is None:
        known = ", ".join(PROVIDERS)
        raise NotConfigured(f"{PROVIDER_VAR} must be one of: {known}.")
    model = values.get(MODEL_VAR, "")
    api_key = values.get(provider.key_var, "") if provider.key_var else ""
    base_url = ""
    if provider.needs_base_url:
        base_url = values.get(BASE_URL_VAR, "") or provider.default_base_url
    missing = []
    if not model:
        missing.append(MODEL_VAR)
    if provider.key_var and not provider.key_optional and not api_key:
        missing.append(provider.key_var)
    if provider.needs_base_url and not base_url:
        missing.append(BASE_URL_VAR)
    if missing:
        raise NotConfigured(f"Missing: {', '.join(missing)}.")
    return ModelSettings(name, model, api_key, base_url)


def _written(settings: ModelSettings, save_key: bool) -> dict[str, str]:
    values = {
        PROVIDER_VAR: settings.provider,
        MODEL_VAR: settings.model,
        BASE_URL_VAR: settings.base_url,
    }
    key_var = PROVIDERS[settings.provider].key_var
    if key_var and save_key and settings.api_key:
        values[key_var] = settings.api_key
    return values


def _write(env_file: Path, values: Mapping[str, str]) -> None:
    if any("\n" in value or "\r" in value for value in values.values()):
        raise SetupFailed("Settings cannot contain line breaks.")
    env_file.touch(exist_ok=True)
    for name, value in values.items():
        set_key(env_file, name, value, encoding="utf-8")


def save_settings(
    settings: ModelSettings, env_file: Path, save_key: bool = True
) -> None:
    """Write the settings to `.env`, keeping its other lines."""
    _write(env_file, _written(settings, save_key))


def _ask_provider(ask: Callable[[str], str], out: Callable[[str], None]) -> str:
    names = list(PROVIDERS)
    for number, name in enumerate(names, start=1):
        out(f"  {number}) {PROVIDERS[name].label}")
    for _ in range(PROVIDER_TRIES):
        reply = ask("Provider: ").strip().lower()
        if reply in PROVIDERS:
            return reply
        if reply.isdecimal() and 1 <= int(reply) <= len(names):
            return names[int(reply) - 1]
        out(f"Enter a number from 1 to {len(names)}.")
    raise SetupFailed("No provider chosen.")


def _ask_base_url(provider: Provider, ask: Callable[[str], str]) -> str:
    default = provider.default_base_url
    hint = f" [{default}]" if default else ""
    base_url = ask(f"Base URL{hint}: ").strip() or default
    if not base_url.startswith(("http://", "https://")):
        raise SetupFailed("The base URL must start with http:// or https://.")
    return base_url


def run_setup(
    env: Mapping[str, str],
    env_file: Path,
    ask: Callable[[str], str],
    ask_secret: Callable[[str], str],
    out: Callable[[str], None],
    test: Callable[[ModelSettings], None],
) -> ModelSettings:
    """Ask for provider, key and model, test them, then save them."""
    name = _ask_provider(ask, out)
    provider = PROVIDERS[name]
    base_url = _ask_base_url(provider, ask) if provider.needs_base_url else ""

    api_key, save_key, forget_key = "", False, False
    if provider.key_var:
        hint = ", Enter if none" if provider.key_optional else ""
        api_key = ask_secret(f"API key (hidden{hint}): ").strip()
        save_key = bool(api_key)
        if not api_key:
            stored = _stored(env_file)
            # A key saved for one service address must not be sent to another.
            if provider.needs_base_url and stored.get(BASE_URL_VAR) != base_url:
                forget_key = provider.key_var in stored
                stored.pop(provider.key_var, None)
            api_key = env.get(provider.key_var) or stored.get(provider.key_var, "")
        if not api_key and not provider.key_optional:
            raise SetupFailed("An API key is required.")

    default = provider.default_model
    hint = f" [{default}]" if default else ""
    model = ask(f"Model{hint}: ").strip() or default
    if not model:
        raise SetupFailed("A model id is required.")

    settings = ModelSettings(name, model, api_key, base_url)
    out("Testing the connection...")
    try:
        test(settings)
    except Exception as error:
        message = redact(str(error), api_key)
        raise SetupFailed(f"Connection test failed: {message}") from None

    written = _written(settings, save_key)
    if forget_key:
        written[provider.key_var] = ""
    _write(env_file, written)
    out(f"OK. Saved to {env_file}.")
    for variable, value in written.items():
        if env.get(variable) and env[variable] != value:
            out(f"Warning: {variable} is set in your environment and overrides .env.")
    return settings
