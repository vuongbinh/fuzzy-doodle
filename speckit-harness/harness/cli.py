from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from collections.abc import Sequence

from harness.config import HarnessConfig, load_config
from harness.context.builder import ContextBuilder
from harness.context.repository import build_repository_index
from harness.execution.process import ProcessExecutor
from harness.providers.antigravity import AntigravityProvider
from harness.providers.base import ProviderRegistry
from harness.providers.copilot import CopilotProvider
from harness.progress import TerminalProgress, render_status
from harness.task_id import generate_unique_task_id
from harness.state.store import StateStore, StateStoreError
from harness.validation.parser import summarize_validation
from harness.validation.runner import ValidationRunner
from harness.workflow.engine import WorkflowEngine


SUPPORTED_PROVIDERS = {"copilot", "antigravity"}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="speckit-harness")
    sub = parser.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run")
    run.add_argument("task_id", nargs="?")
    run.add_argument("--task", required=True)

    status = sub.add_parser("status")
    status.add_argument("task_id")
    status.add_argument("--json", action="store_true")

    resume = sub.add_parser("resume")
    resume.add_argument("task_id")

    provider = sub.add_parser("provider")
    psub = provider.add_subparsers(dest="provider_command", required=True)
    psub.add_parser("show")
    pset = psub.add_parser("set")
    pset.add_argument("name", choices=sorted(SUPPORTED_PROVIDERS))

    validate = sub.add_parser("validate")
    validate.add_argument("task_id")

    metrics = sub.add_parser("metrics")
    metrics.add_argument("task_id")
    return parser


def _root() -> Path:
    return Path.cwd()


def _config_path(root: Path) -> Path:
    return root / ".speckit-harness" / "config.yaml"


def _provider_file(root: Path) -> Path:
    return root / ".speckit-harness" / "current-provider"


def _selected_provider(root: Path, config: HarnessConfig) -> str:
    path = _provider_file(root)
    return path.read_text(encoding="utf-8").strip() if path.is_file() else config.provider.active


def _build_engine(root: Path, config: HarnessConfig, observer=None) -> WorkflowEngine:
    config.provider.active = _selected_provider(root, config)
    executor = ProcessExecutor()
    registry = ProviderRegistry([
        CopilotProvider(config.provider.copilot, executor),
        AntigravityProvider(config.provider.antigravity, executor),
    ])
    store = StateStore(root / config.state.root)
    index = build_repository_index(root)
    context = ContextBuilder(root, config, index)
    validation = ValidationRunner(config.validation, executor)
    return WorkflowEngine(root, config, store, registry, context, validation, observer=observer)


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    root = _root()
    try:
        config = load_config(_config_path(root))
    except (OSError, ValueError) as exc:
        print(f"configuration error: {exc}", file=sys.stderr)
        return 2

    if args.command == "provider":
        path = _provider_file(root)
        if args.provider_command == "show":
            print(_selected_provider(root, config))
            return 0
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(args.name + "\n", encoding="utf-8")
        print(args.name)
        return 0

    store = StateStore(root / config.state.root)
    if args.command == "status":
        try:
            state = store.load(args.task_id)
            if args.json:
                print(json.dumps(state.to_dict(), indent=2, sort_keys=True))
            else:
                print(render_status(state))
            return 0
        except StateStoreError as exc:
            print(str(exc), file=sys.stderr)
            return 2

    if args.command == "metrics":
        path = root / config.state.root / args.task_id / "metrics.json"
        if not path.is_file():
            print(f"metrics not found for {args.task_id}", file=sys.stderr)
            return 2
        print(path.read_text(encoding="utf-8"), end="")
        return 0

    if args.command == "validate":
        runner = ValidationRunner(config.validation, ProcessExecutor())
        print(json.dumps(summarize_validation(runner.run_all(root)), indent=2, sort_keys=True))
        return 0

    if args.command == "run":
        task_id = args.task_id or generate_unique_task_id(args.task, exists=store.exists)
        progress = TerminalProgress(task_id=task_id, provider=_selected_provider(root, config))
        engine = _build_engine(root, config, observer=progress)
        state = engine.start(task_id, args.task)
        return 0 if state.status.value in {"completed", "paused_provider", "paused_user"} else 1

    if args.command == "resume":
        try:
            state = store.load(args.task_id)
        except StateStoreError as exc:
            print(str(exc), file=sys.stderr)
            return 2
        selected = _selected_provider(root, config)
        if state.provider != selected:
            state.provider = selected
            store.save(state)
        progress = TerminalProgress(task_id=args.task_id, provider=selected)
        engine = _build_engine(root, config, observer=progress)
        state = engine.resume(args.task_id)
        return 0 if state.status.value in {"completed", "paused_provider", "paused_user"} else 1

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
