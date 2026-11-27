import asyncio
import logging
import subprocess
import sys
from pathlib import Path

import pytest
from lightrag.utils import EmbeddingFunc

from src.cli import Deps, default_deps, main
from src.news.collect import CollectResult
from tests.fakes import FakeLLM, add_article, fake_embedding, fake_tokenizer

ENV = {
    "NEWSGRAPH_PROVIDER": "anthropic",
    "NEWSGRAPH_MODEL": "claude-haiku-5-5",
    "ANTHROPIC_API_KEY": "sk-test",
}


def deps(config, tmp_path, env=None, llm=None):
    def collect(cfg, limit, store):
        add_article(store, "one", "PAIR Alpha -- Beta. Alpha ký với Beta.")
        return CollectResult(added=1)

    def no_prompt(text):
        pytest.fail("prompted without a terminal")

    return Deps(
        config={**config, "data_dir": str(tmp_path)},
        env=ENV if env is None else env,
        env_file=tmp_path / ".env",
        llm=lambda cfg, settings, tracker: llm or FakeLLM(),
        embedding=lambda cfg: fake_embedding,
        collect=collect,
        ask=no_prompt,
        ask_secret=no_prompt,
        interactive=False,
        tokenizer=fake_tokenizer(),
    )


def test_unconfigured_stops_before_collecting(config, tmp_path, capsys):
    d = deps(config, tmp_path, env={})
    d.collect = lambda *a: pytest.fail("collected without a model")
    assert main(["ingest"], d) == 2
    assert "setup" in capsys.readouterr().err


def test_first_ingest_asks_for_settings(config, tmp_path, capsys):
    d = deps(config, tmp_path, env={})
    answers = iter(["1", ""])
    d.interactive, d.ask = True, lambda p: next(answers)
    d.ask_secret = lambda p: "sk-typed"
    assert main(["ingest"], d) == 0
    assert "sk-typed" in (tmp_path / ".env").read_text(encoding="utf-8")
    assert "sk-typed" not in capsys.readouterr().out


def test_setup_command_saves_settings(config, tmp_path, capsys):
    d = deps(config, tmp_path, env={})
    answers = iter(["openai", "some-model"])
    d.ask, d.ask_secret = lambda p: next(answers), lambda p: "sk-typed"
    d.interactive = True
    assert main(["setup"], d) == 0
    saved = (tmp_path / ".env").read_text(encoding="utf-8")
    assert "some-model" in saved


def test_failed_setup_hides_the_key(config, tmp_path, capsys):
    async def refuse(*args, **kwargs):
        raise RuntimeError("bad key sk-typed")

    d = deps(config, tmp_path, env={}, llm=refuse)
    d.interactive = True
    answers = iter(["1", ""])
    d.ask, d.ask_secret = lambda p: next(answers), lambda p: "sk-typed"
    assert main(["setup"], d) == 2
    output = capsys.readouterr()
    assert "Connection test failed" in output.err
    assert "sk-typed" not in output.err + output.out
    assert not (tmp_path / ".env").exists()


def test_empty_index(config, tmp_path, capsys):
    assert main(["ask", "Alpha là gì?"], deps(config, tmp_path)) == 1
    assert "Nothing indexed yet" in capsys.readouterr().out
    assert main(["connect", "Alpha", "Beta"], deps(config, tmp_path, env={})) == 1
    assert "Nothing indexed yet" in capsys.readouterr().out


def test_ingest_ask_connect(config, tmp_path, capsys):
    assert main(["ingest"], deps(config, tmp_path)) == 0
    output = capsys.readouterr().out
    assert "Collected: 1 added, 0 skipped, 0 failed" in output
    assert "Indexed: 1, failed: 0" in output
    assert "Model: anthropic/claude-haiku-5-5" in output
    assert "Per article:" in output
    assert main(["ask", "Alpha hợp tác với ai?"], deps(config, tmp_path)) == 0
    output = capsys.readouterr().out
    assert "Articles retrieved for this answer:" in output
    assert "- one (VnExpress, 2026-11-27) https://vnexpress.net/one.html" in output
    assert main(["connect", "Alpha", "Beta"], deps(config, tmp_path, env={})) == 0
    assert "Alpha ── Beta" in capsys.readouterr().out


def test_failed_indexing_exits_nonzero(config, tmp_path, capsys):
    llm = FakeLLM()
    llm.fail = True
    assert main(["ingest"], deps(config, tmp_path, llm=llm)) == 1
    assert "401" in capsys.readouterr().out


def test_failed_question_is_reported_without_the_key(config, tmp_path, capsys):
    assert main(["ingest"], deps(config, tmp_path)) == 0

    async def refuse(*args, **kwargs):
        raise RuntimeError("401 for sk-test")

    assert main(["ask", "Alpha là gì?"], deps(config, tmp_path, llm=refuse)) == 1
    output = capsys.readouterr()
    assert "Model request failed: 401 for ***" in output.err
    assert "sk-test" not in output.err


def test_interrupt_says_how_to_finish(config, tmp_path, capsys):
    d = deps(config, tmp_path)

    def stop(*args):
        raise KeyboardInterrupt

    d.collect = stop
    assert main(["ingest"], d) == 130
    assert "Run ingest again" in capsys.readouterr().err


@pytest.mark.parametrize("limit", ["0", "-3", "many"])
def test_bad_limit(config, tmp_path, limit):
    with pytest.raises(SystemExit):
        main(["ingest", "--limit", limit], deps(config, tmp_path))


def test_default_data_and_env_file_are_in_the_project():
    d = default_deps()
    root = Path(__file__).resolve().parents[1]
    assert Path(d.config["data_dir"]) == root / "data"
    assert d.env_file == root / ".env"


def test_importing_cli_does_not_load_lightrag():
    code = "import src.cli, sys; sys.exit('lightrag' in sys.modules)"
    assert subprocess.run([sys.executable, "-c", code]).returncode == 0


def test_help_prints_no_warnings():
    run = subprocess.run(
        [sys.executable, "main.py", "--help"],
        cwd=Path(__file__).resolve().parents[1],
        capture_output=True,
        text=True,
    )
    assert (run.returncode, run.stderr) == (0, "")


@pytest.mark.parametrize(
    "name",
    [
        "httpx",
        "httpx2",
        "lightrag",
        "nano-vectordb",
        "sentence_transformers",
        "huggingface_hub",
    ],
)
def test_request_logs_do_not_clutter_the_output(config, tmp_path, name):
    logging.getLogger(name).setLevel(logging.INFO)
    assert main(["ingest"], deps(config, tmp_path)) == 0
    assert not logging.getLogger(name).isEnabledFor(logging.INFO)


def test_slow_first_model_load_does_not_fail_indexing(config, tmp_path, capsys):
    """The first call downloads the model, far longer than LightRAG waits."""
    config["embedding"]["timeout_seconds"] = 1
    calls = []

    async def slow_to_load(texts):
        if not calls:
            await asyncio.sleep(3)
        calls.append(texts)
        return await fake_embedding.func(texts)

    d = deps(config, tmp_path)
    d.embedding = lambda cfg: EmbeddingFunc(
        embedding_dim=32, max_token_size=8192, func=slow_to_load, model_name="fake"
    )
    assert main(["ingest"], d) == 0
    output = capsys.readouterr().out
    assert "Indexed: 1, failed: 0" in output
    assert "Loading the search model" in output


def spending(config, tmp_path, then):
    """Dependencies whose model reports tokens and then behaves as `then`."""
    d = deps(config, tmp_path)

    def make(cfg, settings, tracker):
        async def llm(*args, **kwargs):
            tracker.add_usage({"prompt_tokens": 10, "completion_tokens": 2})
            return then()

        return llm

    d.llm = make
    return d


def test_spend_is_shown_when_ingest_is_interrupted(
    config, tmp_path, capsys, monkeypatch
):
    async def call_then_stop(rag, store):
        await rag.llm_model_func("x")
        raise KeyboardInterrupt

    monkeypatch.setattr("src.graph.rag.index_pending", call_then_stop)
    assert main(["ingest"], spending(config, tmp_path, lambda: "ok")) == 130
    assert "1 calls, 10 input + 2 output tokens" in capsys.readouterr().out


def test_spend_is_shown_when_a_question_fails(config, tmp_path, capsys):
    assert main(["ingest"], deps(config, tmp_path)) == 0
    capsys.readouterr()

    def fail():
        raise RuntimeError("model went away")

    d = spending(config, tmp_path, fail)
    assert main(["ask", "Alpha hợp tác với ai?"], d) == 1
    assert "10 input + 2 output tokens" in capsys.readouterr().out


def test_setup_needs_a_terminal(config, tmp_path, capsys):
    assert main(["setup"], deps(config, tmp_path, env={})) == 2
    assert "PowerShell" in capsys.readouterr().err
    assert not (tmp_path / ".env").exists()


def test_setup_with_no_input_says_what_to_do(config, tmp_path, capsys):
    d = deps(config, tmp_path, env={})

    def closed(prompt):
        raise EOFError

    d.interactive, d.ask = True, closed
    assert main(["setup"], d) == 2
    assert "PowerShell" in capsys.readouterr().err


def test_control_characters_are_not_sent_to_the_terminal(config, tmp_path, capsys):
    assert main(["ingest"], deps(config, tmp_path)) == 0
    capsys.readouterr()
    llm = FakeLLM("Alpha \x1b]0;title\x07 và\x9b Beta\nDòng hai")
    assert main(["ask", "Alpha là gì?"], deps(config, tmp_path, llm=llm)) == 0
    output = capsys.readouterr().out
    assert "Dòng hai" in output
    assert not {"\x1b", "\x07", "\x9b"} & set(output)


def test_relevance_limit_comes_from_config(config, tmp_path, capsys):
    assert main(["ingest"], deps(config, tmp_path)) == 0
    capsys.readouterr()
    config["graph"]["min_relevance"] = 1.01
    assert main(["ask", "Alpha là gì?"], deps(config, tmp_path)) == 0
    assert "No indexed article covers" in capsys.readouterr().out
