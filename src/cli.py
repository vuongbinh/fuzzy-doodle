"""The command line: setup, ingest, ask and connect.

`lightrag` and `src.graph` are imported inside functions only: importing
lightrag loads `.env` into the environment, and the environment must be read
before that happens.
"""

import argparse
import asyncio
import getpass
import logging
import os
import sys
import time
import unicodedata
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx

from src.news.collect import CollectResult
from src.news.collect import collect as collect_articles
from src.news.fetch import download
from src.news.store import ArticleStore
from src.settings import (
    ModelSettings,
    NotConfigured,
    SetupFailed,
    load_settings,
    redact,
    run_setup,
)
from src.utils.config import load_config

PROJECT_ROOT = Path(__file__).resolve().parents[1]
NOTHING_INDEXED = "Nothing indexed yet. Run ingest first."
SETUP_HINT = 'Run "uv run python main.py setup" in PowerShell or Windows Terminal.'
DEBUG_VAR = "NEWSGRAPH_DEBUG"
QUIETED_LOGGERS = (
    "httpx",
    "httpx2",
    "lightrag",
    "nano-vectordb",
    "sentence_transformers",
    "huggingface_hub",
)


@dataclass
class Deps:
    """Everything the commands need from outside, so that tests can replace it."""

    config: dict
    env: Mapping[str, str]
    env_file: Path
    llm: Callable[[dict, ModelSettings, Any], Callable]
    embedding: Callable[[dict], Any]
    collect: Callable[[dict, int, ArticleStore], CollectResult]
    ask: Callable[[str], str]
    ask_secret: Callable[[str], str]
    interactive: bool
    tokenizer: Any = None


def _default_llm(config: dict, settings: ModelSettings, tracker: Any) -> Callable:
    from src.graph.models import make_llm_func

    llm = make_llm_func(settings, config, tracker)
    _quiet_libraries()
    return llm


def _default_embedding(config: dict) -> Any:
    from src.graph.models import make_embedding_func

    options = config["embedding"]
    return make_embedding_func(
        options["model"], options["dim"], options["max_tokens"], options["batch_size"]
    )


def _default_collect(config: dict, limit: int, store: ArticleStore) -> CollectResult:
    options = config["collect"]
    with httpx.Client(
        timeout=options["timeout_seconds"],
        headers={"User-Agent": options["user_agent"]},
    ) as client:

        def get(url: str, domains: tuple[str, ...]) -> bytes | None:
            return download(url, domains, client, options["max_bytes"])

        return collect_articles(
            config["feeds"],
            limit,
            store,
            get,
            options["min_chars"],
            options["delay_seconds"],
        )


def default_deps() -> Deps:
    env = dict(os.environ)  # before anything imports lightrag
    config = load_config()
    config["data_dir"] = str(PROJECT_ROOT / config["data_dir"])
    return Deps(
        config=config,
        env=env,
        env_file=PROJECT_ROOT / ".env",
        llm=_default_llm,
        embedding=_default_embedding,
        collect=_default_collect,
        ask=input,
        ask_secret=getpass.getpass,
        interactive=sys.stdin is not None and sys.stdin.isatty(),
    )


def _quiet_libraries() -> None:
    """Libraries log every step; failures are reported by the commands instead."""
    if not os.environ.get(DEBUG_VAR):
        for name in QUIETED_LOGGERS:
            logging.getLogger(name).setLevel(logging.CRITICAL)


def printable(text: str) -> str:
    """Text from articles or a model, without terminal control characters."""
    return "".join(c for c in text if c in "\n\t" or unicodedata.category(c) != "Cc")


def _store(deps: Deps) -> ArticleStore:
    return ArticleStore(Path(deps.config["data_dir"]) / "articles.db")


def _setup(deps: Deps) -> None:
    if not deps.interactive:
        raise SetupFailed(f"Setup has to ask you questions. {SETUP_HINT}")

    def test(settings: ModelSettings) -> None:
        from src.graph.models import UsageTracker

        llm = deps.llm(deps.config, settings, UsageTracker())
        asyncio.run(llm("Reply with OK."))

    try:
        run_setup(deps.env, deps.env_file, deps.ask, deps.ask_secret, print, test)
    except EOFError:
        raise SetupFailed(f"Setup cancelled. {SETUP_HINT}") from None


def _settings(deps: Deps) -> ModelSettings:
    try:
        return load_settings(deps.env, deps.env_file)
    except NotConfigured as error:
        if not deps.interactive:
            raise SetupFailed(f"No model is set up. {error}\n{SETUP_HINT}") from None
        print("No model is set up yet.")
        _setup(deps)
        return load_settings(deps.env, deps.env_file)


async def _with_rag(
    deps: Deps,
    llm: Callable,
    model_name: str,
    body: Callable,
    load_embedding: bool = True,
) -> Any:
    from lightrag.kg.shared_storage import finalize_share_data

    from src.graph.rag import open_rag

    _quiet_libraries()
    embedding = deps.embedding(deps.config)
    if load_embedding:
        # Outside LightRAG, whose time limit a first download would exceed.
        print("Loading the search model (the first run downloads it)...", flush=True)
        await embedding(["warm up"])
    try:
        async with open_rag(
            deps.config,
            Path(deps.config["data_dir"]) / "lightrag",
            llm,
            embedding,
            deps.tokenizer,
            model_name,
        ) as rag:
            return await body(rag)
    finally:
        finalize_share_data()


class _Model:
    """The chosen model, remembering whether a request to it failed."""

    def __init__(self, deps: Deps, settings: ModelSettings) -> None:
        from src.graph.models import UsageTracker, price_for

        self.settings = settings
        self.tracker = UsageTracker()
        self.price = price_for(deps.config, settings)
        self.name = f"{settings.provider}/{settings.model}"
        self.failed = False
        self._llm = deps.llm(deps.config, settings, self.tracker)

    async def __call__(self, *args: Any, **kwargs: Any) -> str:
        try:
            return await self._llm(*args, **kwargs)
        except Exception:
            self.failed = True
            raise

    def report(self) -> None:
        print(f"Model: {self.name}")
        print(self.tracker.summary(self.price))


def _report_spend(model: _Model | None) -> None:
    """Show tokens already used when a command ends early."""
    if model and model.tracker.calls:
        model.report()
        sys.stdout.flush()


def _ingest(deps: Deps, model: _Model, limit: int) -> int:
    from src.graph.rag import index_pending

    store = _store(deps)
    collected = deps.collect(deps.config, limit, store)
    print(
        f"Collected: {collected.added} added, {collected.skipped} skipped, "
        f"{collected.failed} failed"
    )
    waiting = len(store.by_status("pending", "failed"))
    print(f"Indexing {waiting} articles...", flush=True)
    start = time.monotonic()
    result = asyncio.run(
        _with_rag(
            deps, model, model.settings.model, lambda rag: index_pending(rag, store)
        )
    )
    seconds = time.monotonic() - start
    print(f"Indexed: {result.indexed}, failed: {result.failed}")
    if result.duplicates:
        print(f"Same text as another article, not indexed: {result.duplicates}")
    for error in result.errors:
        print(printable(f"  {redact(error, model.settings.api_key)}"))
    model.report()
    if result.indexed:
        cost = model.tracker.cost(model.price)
        priced = "" if cost is None else f"about ${cost / result.indexed:.4f}, "
        print(f"Per article: {priced}{seconds / result.indexed:.1f} seconds")
    return 1 if result.failed else 0


def _ask(deps: Deps, model: _Model, question: str) -> int:
    from src.graph.ask import ask

    store = _store(deps)
    options = deps.config["graph"]
    answer = asyncio.run(
        _with_rag(
            deps,
            model,
            model.settings.model,
            lambda rag: ask(
                rag,
                store,
                question,
                options["query_mode"],
                options["min_relevance"],
                options["max_sources"],
            ),
        )
    )
    print(printable(answer.text))
    if answer.sources:
        print("\nArticles retrieved for this answer:")
        for article in answer.sources:
            published = article.published or "date unknown"
            line = f"- {article.title} ({article.outlet}, {published}) {article.url}"
            print(printable(line))
    print()
    model.report()
    return 0


def _connect(deps: Deps, query_a: str, query_b: str) -> int:
    store = _store(deps)
    if not store.count("indexed"):
        print(NOTHING_INDEXED)
        return 1

    async def no_model(*args: Any, **kwargs: Any) -> str:
        raise RuntimeError("connect does not call a model")

    async def body(rag: Any) -> str:
        from src.graph.connect import connect

        graph = rag.chunk_entity_relation_graph
        options = deps.config["graph"]
        return connect(
            await graph.get_all_nodes(),
            await graph.get_all_edges(),
            store,
            query_a,
            query_b,
            options["max_chains"],
            options["max_links"],
            options["max_evidence"],
        )

    report = asyncio.run(_with_rag(deps, no_model, "none", body, load_embedding=False))
    print(printable(report))
    return 0


def _positive(value: str) -> int:
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("must be at least 1")
    return number


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="main.py", description="Vietnamese news questions and connections."
    )
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("setup", help="choose the provider, key and model")
    ingest = commands.add_parser("ingest", help="collect and index new articles")
    ingest.add_argument("--limit", type=_positive, help="most new articles to add")
    ask = commands.add_parser("ask", help="answer a question with sources")
    ask.add_argument("question")
    connect = commands.add_parser("connect", help="show how two names are linked")
    connect.add_argument("a")
    connect.add_argument("b")
    return parser


def main(argv: list[str] | None = None, deps: Deps | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    args = _parser().parse_args(argv)
    deps = deps or default_deps()
    model = None
    try:
        if args.command == "setup":
            _setup(deps)
            return 0
        if args.command == "connect":
            return _connect(deps, args.a, args.b)
        if args.command == "ask" and not _store(deps).count("indexed"):
            print(NOTHING_INDEXED)
            return 1
        model = _Model(deps, _settings(deps))
        if args.command == "ask":
            return _ask(deps, model, args.question)
        limit = args.limit or deps.config["collect"]["default_limit"]
        return _ingest(deps, model, limit)
    except SetupFailed as error:
        print(error, file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        _report_spend(model)
        hint = " Run ingest again to finish." if args.command == "ingest" else ""
        print(f"Stopped.{hint}", file=sys.stderr)
        return 130
    except Exception as error:
        # No traceback: a provider error can carry the key.
        _report_spend(model)
        label = "Model request failed" if model and model.failed else "Failed"
        secret = model.settings.api_key if model else ""
        message = printable(redact(str(error), secret))
        print(f"{label}: {message}", file=sys.stderr)
        if os.environ.get(DEBUG_VAR):
            raise
        return 1
