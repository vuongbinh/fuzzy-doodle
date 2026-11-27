# Vietnamese News RAG + Knowledge Graph Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A command line tool that collects Vietnamese news, indexes it into a LightRAG knowledge graph, answers questions with sources, and shows sourced chains between two entities, using the language model and key each user chooses.

**Architecture:** `src/news` fetches articles into our own SQLite store. `src/graph` wraps LightRAG (used as a library with file storage), the chosen provider's model and a local embedding model. `src/settings.py` holds the user's provider, key and model. LightRAG only ever sees our opaque article ids, and code maps them back to URLs. Chain finding is plain NetworkX over LightRAG's graph.

**Tech Stack:** Python 3.13, uv, `lightrag-hku==1.5.8`, `anthropic`, `openai`, `ollama`, `python-dotenv`, `sentence-transformers`, `torch` (CUDA 13.0 build on Windows), `trafilatura`, `httpx`, `networkx`, SQLite, pytest, ruff.

**Spec:** `docs/superpowers/specs/2026-11-27-news-graph-rag-design.md`

## Global Constraints

- Branch `tutor/rag`. `master` keeps the old version. Do not push unless the user asks.
- Python 3.13+ through `uv`; `.python-version` contains `3.13`.
- `lightrag-hku` is pinned to `==1.5.8`: the plan relies on its internals.
- Providers: `anthropic`, `openai`, `gemini`, `ollama`, `openai_compatible`. Any model id; default `claude-haiku-5-5` for Anthropic only. Never send `temperature`, `top_p` or `top_k`; `thinking={"type": "disabled"}` only for model ids starting `claude-haiku`.
- Embedding model `AITeamVN/Vietnamese_Embedding`, 1024 dimensions, max 2048 tokens.
- Price in config: `anthropic/claude-haiku-5-5` is `0.10` input and `0.50` output, USD per million tokens. Other models show tokens only.
- No key ships with the project. Keys are never printed or logged, live only in `.env` or environment variables, and an OpenAI key is never sent to a compatible service.
- `ingest` and `ask` need a configured model; `connect` does not.
- URLs shown to the user come from the article store, never from model output.
- No answer is shown without at least one stored article behind it.
- Never commit `data/`, `.env` or keys.
- Default `ingest --limit` is 20. Chains: at most 3, at most 4 links. Evidence: at most 2 sentences per link.
- Unit tests run offline: no network, no API key, no model download, no GPU.
- Every task ends with `uv run pytest`, `uv run ruff check .` and `uv run ruff format --check .` passing.
- Commit messages end with `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`.

## Review Focus

1. API key rejected or API down during indexing: articles become `failed`, the command says why and exits non-zero (test in Task 6).
2. A one or two character question: a friendly message, no traceback (test in Task 7).
3. A feed that returns broken XML, or a page with no article text: skipped and counted, the rest continue (test in Task 3).
4. Vietnamese typed in decomposed Unicode (NFD) or without accents: names still match (test in Task 8).
5. GPU runs out of memory while embedding: fall back to CPU (test in Task 4).

## LightRAG 1.5.8 facts this plan relies on

Read from the wheel's source on 2026-11-27, not yet run.

- Stored `file_path` is reduced to a basename, so pass the article id as both `ids` and `file_paths`.
- `apipeline_process_enqueue_documents()` does **not** retry `FAILED` documents. A manual retry request must be published first (Task 6).
- The default answer prompt asks the model to write a References section, so we pass our own `system_prompt` (placeholders `{response_type}`, `{user_prompt}`, `{context_data}`).
- The query answer cache key ignores retrieved content, so `enable_llm_cache=False` to avoid stale answers after new articles. Keep `enable_llm_cache_for_entity_extract=True`.
- Entity types are stored lowercased. Edge `file_path` joins several ids with `<SEP>`.

## File Structure

| File | Responsibility |
|---|---|
| `configs/config.yaml` | All settings |
| `src/utils/config.py`, `helpers.py` | Config loading, logger (kept) |
| `src/news/store.py` | Article record, ids, SQLite store |
| `src/news/fetch.py` | RSS parsing, safe download |
| `src/news/collect.py` | Text extraction, collection run |
| `src/graph/models.py` | Provider model function, usage and cost, embeddings |
| `src/settings.py` | Provider list, `.env` settings, setup questions |
| `src/graph/rag.py` | Open LightRAG, index pending articles |
| `src/graph/ask.py` | Question answering and sources |
| `src/graph/connect.py` | Name matching, chains, evidence |
| `src/cli.py`, `main.py` | Command line |
| `tests/fakes.py` | Fake LLM, embeddings, tokenizer |

---

### Task 1: Clean the repository and set up dependencies

**Files:**
- Delete: `src/pipelines/`, `tests/test_models.py`, `tests/test_preprocess.py`, `docs/spec.md`, `docs/plan.md`, `docs/code_review.md`, `codegraph.md`
- Modify: `pyproject.toml`, `.gitignore`, `configs/config.yaml`, `src/utils/helpers.py`, `src/utils/__init__.py`, `README.md`
- Create: `.python-version`, `src/__init__.py`, `src/news/__init__.py`, `src/graph/__init__.py`
- Test: `tests/test_project.py`

**Interfaces:**
- Produces: `load_config(config_path: str = "configs/config.yaml") -> dict` (unchanged), `setup_logger(name, log_file=None, level=logging.INFO)` (unchanged). `set_seed` is removed.

- [ ] **Step 1: Delete the listed files** with `git rm -r`.

- [ ] **Step 2: Write `configs/config.yaml`** exactly:

```yaml
data_dir: data

feeds:
  - outlet: VnExpress
    url: https://vnexpress.net/rss/tin-moi-nhat.rss
    domains: [vnexpress.net]
  - outlet: Tuổi Trẻ
    url: https://tuoitre.vn/rss/tin-moi-nhat.rss
    domains: [tuoitre.vn]

collect:
  default_limit: 20
  min_chars: 200
  delay_seconds: 1.0
  timeout_seconds: 15
  max_bytes: 5000000
  user_agent: newsgraph/0.1

llm:
  max_tokens: 8192
  ollama_num_ctx: 32768
  prices:
    anthropic/claude-haiku-5-5: [0.10, 0.50]

embedding:
  model: AITeamVN/Vietnamese_Embedding
  dim: 1024
  max_tokens: 2048
  batch_size: 8

graph:
  language: Vietnamese
  entity_types: |
    - Person: named people
    - Organization: companies, agencies, ministries and groups
    - Location: countries, provinces, cities and places
    - Event: named events and incidents
    Use only these four types.
  query_mode: mix
  max_chains: 3
  max_links: 4
  max_evidence: 2
```

- [ ] **Step 3: Write the failing test** `tests/test_project.py`

```python
from src.utils.config import load_config

def test_config_has_required_settings():
    config = load_config()
    assert config["llm"]["prices"]["anthropic/claude-haiku-5-5"] == [0.10, 0.50]
    assert config["embedding"]["dim"] == 1024
    assert config["collect"]["default_limit"] == 20
    assert [f["outlet"] for f in config["feeds"]] == ["VnExpress", "Tuổi Trẻ"]

def test_lightrag_imports_on_this_python():
    from lightrag import LightRAG, QueryParam
    from lightrag.llm.anthropic import anthropic_complete_if_cache

    assert LightRAG and QueryParam and anthropic_complete_if_cache
```

- [ ] **Step 4: Update project files**
  - `pyproject.toml`: `name = "fuzzy-doodle"`, description `"Vietnamese news RAG and knowledge graph"`, `requires-python = ">=3.13"`. Dependencies: `lightrag-hku==1.5.8`, `anthropic`, `openai`, `ollama`, `python-dotenv`, `sentence-transformers`, `torch`, `trafilatura`, `httpx`, `networkx`, `numpy`, `pyyaml`. Dev: `pytest`, `ruff`. Add `[tool.pytest.ini_options]` with `pythonpath = ["."]`, `testpaths = ["tests"]` and a marker `live`, and `addopts = "-m 'not live'"`. Add:

```toml
[[tool.uv.index]]
name = "pytorch-cu130"
url = "https://download.pytorch.org/whl/cu130"
explicit = true

[tool.uv.sources]
torch = [{ index = "pytorch-cu130", marker = "sys_platform == 'win32'" }]
```

  - `.gitignore`: replace `data/` and `models/` with `/data/` and `/models/`; delete the `.python-version` line; confirm `.env` is listed.
  - `.python-version`: `3.13`.
  - `helpers.py`: remove `set_seed` and the `random` and `numpy` imports; export only `load_config` and `setup_logger`.
  - `README.md`: what the tool does, `uv sync`, that each user supplies their own model key, running tests, that article text is sent to the chosen provider, and that VnExpress feeds are for non-commercial use with attribution.

- [ ] **Step 5: Install and test**

Run: `uv sync` then `uv run pytest -v`
Expected: 2 passed. If `lightrag` cannot install or import on Python 3.13, **stop and tell the user**.

- [ ] **Step 6: Check the GPU build**

Run: `uv run python -c "import torch; print(torch.__version__, torch.cuda.is_available())"`
Expected: a version ending `+cu130` and `True`. If `False`, report it; CPU still works.

- [ ] **Step 7: Format, lint, commit** — `chore: replace classifier draft with news graph project setup`

---

### Task 2: Article store

**Files:**
- Create: `src/news/store.py`
- Test: `tests/test_store.py`

**Interfaces:**
- Produces:
  - `canonical_url(url: str) -> str`: lowercase scheme and host, drop fragment, drop query parameters starting `utm_` and `fbclid`, `gclid`; keep other parameters.
  - `article_id(url: str) -> str`: `"art-" + sha256(canonical_url(url)).hexdigest()[:20]`
  - `@dataclass(frozen=True) class Article: id: str; url: str; title: str; outlet: str; published: str; text: str; status: str = "pending"` (`published` is `YYYY-MM-DD` or `""`)
  - `class ArticleStore(path: Path)` with `add(article) -> bool` (False if the id exists), `get(article_id) -> Article | None`, `has_url(url) -> bool`, `by_status(*statuses: str) -> list[Article]` (insertion order), `set_status(article_id, status) -> None`, `count(status: str | None = None) -> int`, `close()`. Creates parent folders.

- [ ] **Step 1: Write the failing test**

```python
from src.news.store import Article, ArticleStore, article_id, canonical_url

URL = "https://vnexpress.net/bai-1.html"

def make(url=URL, **kw):
    return Article(id=article_id(url), url=canonical_url(url), title="T",
                   outlet="VnExpress", published="2026-11-27", text="Nội dung", **kw)

def test_tracking_parameters_do_not_change_identity():
    noisy = "HTTPS://VnExpress.net/bai-1.html?utm_source=x&fbclid=y#top"
    assert canonical_url(noisy) == URL
    assert article_id(noisy) == article_id(URL)
    assert canonical_url(URL + "?id=7") == URL + "?id=7"

def test_add_is_idempotent_and_persists(tmp_path):
    path = tmp_path / "sub" / "articles.db"
    store = ArticleStore(path)
    assert store.add(make()) is True
    assert store.add(make()) is False
    store.set_status(article_id(URL), "failed")
    store.close()
    again = ArticleStore(path)
    assert again.has_url(URL + "?utm_medium=a")
    assert again.get(article_id(URL)).text == "Nội dung"
    assert [a.status for a in again.by_status("pending", "failed")] == ["failed"]
    assert again.count() == 1 and again.count("indexed") == 0
```

- [ ] **Step 2: Run** `uv run pytest tests/test_store.py -v` — FAIL, module missing.
- [ ] **Step 3: Implement** with stdlib `sqlite3`, one `articles` table keyed on `id`, committing after each write.
- [ ] **Step 4: Run** the same command — PASS.
- [ ] **Step 5: Commit** — `feat: add article store`

---

### Task 3: Fetching and collecting articles

**Files:**
- Create: `src/news/fetch.py`, `src/news/collect.py`
- Test: `tests/test_collect.py`
- Reference only: `git show origin/feature/trustbrief-spec-architecture:src/extraction/extractor.py`

**Interfaces:**
- Consumes: Task 2.
- Produces:
  - `@dataclass(frozen=True) class FeedItem: url: str; title: str; outlet: str; published: str; domains: tuple[str, ...]`
  - `parse_feed(xml: bytes, outlet: str, domains: tuple[str, ...]) -> list[FeedItem]`: stdlib `ElementTree`; broken XML gives `[]`; `pubDate` parsed with `email.utils.parsedate_to_datetime`, unparsable gives `""`.
  - `is_allowed_url(url, domains, resolve=socket.getaddrinfo) -> bool`: http or https, host equals a domain or is its subdomain, and **every** resolved address is global (`ipaddress.ip_address(x).is_global`). Resolution errors give False.
  - `download(url, domains, client: httpx.Client, max_bytes, resolve=socket.getaddrinfo) -> bytes | None`: follows at most 5 redirects by hand, checking `is_allowed_url` on every hop; non-200, too large or `httpx.HTTPError` gives None.
  - `extract_article(html: bytes) -> tuple[str, str, str] | None` returning `(text, title, date)` from `trafilatura.extract(..., output_format="json", with_metadata=True)`; the text is unchanged. None when nothing is extracted.
  - `@dataclass class CollectResult: added: int = 0; skipped: int = 0; failed: int = 0`
  - `collect(feeds: list[dict], limit: int, store: ArticleStore, get: Callable[[str, tuple[str, ...]], bytes | None], min_chars: int, delay: float, sleep=time.sleep, extract=extract_article) -> CollectResult`
  - Rules: download all feeds first; a feed that cannot be downloaded or yields no items counts once in `failed`; take items round-robin across feeds; known URLs are passed over without counting or downloading; stop after `limit` **added**; call `sleep(delay)` before every request after the first; download failure counts `failed`; no text or shorter than `min_chars` counts `skipped`; an exception from `extract` counts `failed`. Title and date come from the feed, falling back to the extracted ones.

- [ ] **Step 1: Write the failing tests**

```python
import httpx
import pytest

from src.news.collect import collect
from src.news.fetch import download, is_allowed_url, parse_feed
from src.news.store import ArticleStore

DOMAINS = ("vnexpress.net",)
def public(host, port, *args, **kwargs):
    return [(2, 1, 6, "", ("93.184.216.34", 0))]

def private(host, port, *args, **kwargs):
    return [(2, 1, 6, "", ("192.168.1.5", 0))]

def rss(*slugs, host="vnexpress.net"):
    items = "".join(
        f"<item><title>{s}</title><link>https://{host}/{s}.html</link>"
        "<pubDate>Fri, 27 Nov 2026 08:00:00 +0700</pubDate></item>" for s in slugs)
    return f"<rss><channel>{items}</channel></rss>".encode()

def test_parse_feed_and_broken_xml():
    item = parse_feed(rss("a"), "VnExpress", DOMAINS)[0]
    assert (item.url, item.published) == ("https://vnexpress.net/a.html", "2026-11-27")
    assert parse_feed(b"<html>oops", "VnExpress", DOMAINS) == []

@pytest.mark.parametrize("url,resolve,ok", [
    ("https://vnexpress.net/a", public, True),
    ("https://e.vnexpress.net/a", public, True),
    ("https://evilvnexpress.net/a", public, False),
    ("ftp://vnexpress.net/a", public, False),
    ("https://vnexpress.net/a", private, False),
])
def test_is_allowed_url(url, resolve, ok):
    assert is_allowed_url(url, DOMAINS, resolve) is ok

def test_redirect_off_domain_is_refused():
    seen = []
    def handler(request):
        seen.append(str(request.url))
        return httpx.Response(302, headers={"location": "https://evil.example/x"})
    client = httpx.Client(transport=httpx.MockTransport(handler))
    assert download("https://vnexpress.net/a", DOMAINS, client, 100, public) is None
    assert seen == ["https://vnexpress.net/a"]

def test_collect_limit_round_robin_failures_and_rerun(tmp_path):
    feeds = [
        {"outlet": "A", "url": "https://vnexpress.net/rss", "domains": ["vnexpress.net"]},
        {"outlet": "B", "url": "https://tuoitre.vn/rss", "domains": ["tuoitre.vn"]},
    ]
    pages = {
        feeds[0]["url"]: rss("bad", "short", "a1", "a2"),
        feeds[1]["url"]: rss("b1", "b2", host="tuoitre.vn"),
    }
    def get(url, domains):
        if url in pages:
            return pages[url]
        return None if "bad" in url else url.encode()
    def extract(html):
        return ("short" if b"short" in html else "x" * 300), "t", ""
    store, waits = ArticleStore(tmp_path / "a.db"), []
    def run(limit):
        return collect(feeds, limit, store, get, 200, 1.0, waits.append, extract)
    # Order: bad (fails), b1, short (skipped), b2, a1, a2
    first = run(2)
    assert (first.added, first.failed, first.skipped) == (2, 1, 1)
    assert [a.title for a in store.by_status("pending")] == ["b1", "b2"]
    assert waits == [1.0] * 5
    second = run(10)
    assert (second.added, second.failed, second.skipped) == (2, 1, 1)
    assert run(10).added == 0 and store.count() == 4

def test_broken_feed_does_not_stop_the_others(tmp_path):
    feeds = [{"outlet": n, "url": f"https://vnexpress.net/{n}", "domains": ["vnexpress.net"]}
             for n in ("broken", "ok")]
    def get(url, domains):
        if url.endswith("broken"):
            return b"<html"
        return rss("a") if url.endswith("ok") else b"page"
    result = collect(feeds, 5, ArticleStore(tmp_path / "a.db"), get, 1, 0,
                     lambda seconds: None, lambda html: None)
    assert (result.added, result.skipped, result.failed) == (0, 1, 1)
```

- [ ] **Step 2: Run** `uv run pytest tests/test_collect.py -v` — FAIL.
- [ ] **Step 3: Implement both modules.**
- [ ] **Step 4: Run** the same command — PASS.
- [ ] **Step 5: Commit** — `feat: collect news articles from RSS feeds`

---

### Task 4: Model functions

**Files:**
- Create: `src/graph/models.py`, `src/settings.py` (the `ModelSettings` record and `PROVIDERS` only)
- Test: `tests/test_models.py`

**Interfaces:**
- Produces, in `src/settings.py` (stdlib and `python-dotenv` imports only, never `lightrag`):
  - `@dataclass(frozen=True) class ModelSettings: provider: str; model: str; api_key: str = field(default="", repr=False); base_url: str = ""`
- Produces, in `src/graph/models.py`:
  - `class UsageTracker` with `add_usage(counts: dict) -> None`, attributes `prompt_tokens`, `completion_tokens`, `calls`, `cost(price: Sequence[float] | None) -> float | None`, `summary(price) -> str`: `"{calls} calls, {in} input + {out} output tokens, about ${cost:.4f}"`, or ending `", cost unknown for this model"` when `price` is None.
  - `price_for(config: dict, settings: ModelSettings) -> list[float] | None`, key `"{provider}/{model}"`.
  - `load_adapter(provider: str) -> Callable`, importing lazily: `anthropic` → `lightrag.llm.anthropic.anthropic_complete_if_cache`; `openai` and `openai_compatible` → `lightrag.llm.openai.openai_complete_if_cache`; `gemini` → `lightrag.llm.gemini.gemini_complete_if_cache`; `ollama` → `lightrag.llm.ollama._ollama_model_if_cache`.
  - `make_llm_func(settings, config: dict, tracker: UsageTracker, complete: Callable | None = None)` returning `async (prompt, system_prompt=None, history_messages=None, **kwargs) -> str`. It drops `temperature`, `top_p`, `top_k` and any incoming `token_tracker`, then calls `complete(settings.model, prompt, system_prompt=..., history_messages=history_messages or [], token_tracker=tracker, **kwargs)` plus, by provider:

| Provider | Extra arguments |
|---|---|
| `anthropic` | `api_key`, `max_tokens`, and `thinking={"type": "disabled"}` if the model starts `claude-haiku` |
| `openai` | `api_key`, `base_url=None` |
| `openai_compatible` | `api_key` or the literal `"not-needed"` (an empty key makes LightRAG fall back to `OPENAI_API_KEY`), `base_url` |
| `gemini` | `api_key`, `max_tokens` |
| `ollama` | `host=base_url`, `options={"num_ctx": config["llm"]["ollama_num_ctx"]}` |

  - `make_embedding_func(model_name: str, dim: int, max_tokens: int, batch_size: int, load: Callable[[str, str], Any] = load_encoder) -> EmbeddingFunc`
  - `load_encoder(model_name: str, device: str)`: `SentenceTransformer(model_name, device=device)`, `.half()` on `cuda`, `max_seq_length = 2048`.
  - Embedding behaviour: load lazily on first call and only once; device `cuda` if `torch.cuda.is_available()` else `cpu`; encode in `asyncio.to_thread` with `normalize_embeddings=True`; return `float32`. On a `RuntimeError` containing `out of memory` while on `cuda`, log a warning, reload on `cpu`, retry once; other errors propagate.

- [ ] **Step 1: Write the failing tests**

```python
import asyncio

import numpy as np
import pytest

from src.graph import models
from src.settings import ModelSettings
from src.utils.config import load_config


def call(settings):
    seen = {}

    async def complete(model, prompt, **kw):
        seen.update(kw, model=model)
        kw["token_tracker"].add_usage(
            {"prompt_tokens": 1_000_000, "completion_tokens": 200_000}
        )
        return "ok"

    tracker = models.UsageTracker()
    func = models.make_llm_func(settings, load_config(), tracker, complete)
    assert asyncio.run(func("hi", temperature=0.2, top_p=1, hashing_kv="h")) == "ok"
    assert "temperature" not in seen and "top_p" not in seen
    assert seen["hashing_kv"] == "h" and seen["model"] == settings.model
    return seen, tracker


@pytest.mark.parametrize(
    "provider,model,base,expected,absent",
    [
        ("anthropic", "claude-haiku-5-5", "",
         {"api_key": "k", "max_tokens": 8192, "thinking": {"type": "disabled"}}, ()),
        ("anthropic", "claude-opus-5-5", "", {"api_key": "k"}, ("thinking",)),
        ("openai", "m", "http://stale", {"api_key": "k", "base_url": None},
         ("thinking", "max_tokens")),
        ("gemini", "m", "", {"api_key": "k", "max_tokens": 8192}, ("thinking",)),
        ("openai_compatible", "m", "http://x/v1",
         {"api_key": "k", "base_url": "http://x/v1"}, ("thinking",)),
        ("ollama", "m", "http://h:1",
         {"host": "http://h:1", "options": {"num_ctx": 32768}}, ("api_key",)),
    ],
)
def test_provider_arguments(provider, model, base, expected, absent):
    seen, _ = call(ModelSettings(provider, model, "k", base))
    assert {k: seen[k] for k in expected} == expected
    assert not set(absent) & set(seen)


def test_empty_compatible_key_never_uses_openai_key(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-private")
    seen, _ = call(ModelSettings("openai_compatible", "m", "", "http://x/v1"))
    assert seen["api_key"] == "not-needed"


def test_cost_only_for_priced_models():
    config = load_config()
    settings = ModelSettings("anthropic", "claude-haiku-5-5", "secret")
    _, tracker = call(settings)
    price = models.price_for(config, settings)
    assert tracker.cost(price) == pytest.approx(0.20)
    assert "$0.2000" in tracker.summary(price)
    assert models.price_for(config, ModelSettings("openai", "m")) is None
    assert tracker.summary(None).endswith("cost unknown for this model")
    assert "secret" not in repr(settings)


class Encoder:
    def __init__(self, fail):
        self.fail = fail

    def encode(self, texts, **kw):
        if self.fail:
            raise RuntimeError("CUDA out of memory")
        return np.ones((len(texts), 4))


def test_embedding_loads_once_and_falls_back_to_cpu(monkeypatch):
    monkeypatch.setattr("torch.cuda.is_available", lambda: True)
    loaded = []

    def load(name, device):
        loaded.append(device)
        return Encoder(fail=device == "cuda")

    embed = models.make_embedding_func("m", 4, 2048, 8, load)
    assert loaded == []
    for _ in range(2):
        out = asyncio.run(embed(["a", "b"]))
    assert out.shape == (2, 4) and out.dtype == np.float32
    assert loaded == ["cuda", "cpu"]
```

- [ ] **Step 2: Run** `uv run pytest tests/test_models.py -v` — FAIL.
- [ ] **Step 3: Implement.** Return `lightrag.utils.EmbeddingFunc(embedding_dim=dim, max_token_size=max_tokens, model_name=model_name, func=...)`.
- [ ] **Step 4: Run** — PASS.
- [ ] **Step 5: Commit** — `feat: add provider model and embedding functions`

---

### Task 5: Settings and setup

**Files:**
- Modify: `src/settings.py`
- Test: `tests/test_settings.py`

**Interfaces:**
- Consumes: `ModelSettings`.
- Produces:
  - `@dataclass(frozen=True) class Provider: label: str; key_var: str | None; default_model: str = ""; default_base_url: str = ""; needs_base_url: bool = False; key_optional: bool = False`
  - `PROVIDERS: dict[str, Provider]`, in menu order:

| id | label | key_var | other |
|---|---|---|---|
| `anthropic` | Anthropic | `ANTHROPIC_API_KEY` | default_model `claude-haiku-5-5` |
| `openai` | OpenAI | `OPENAI_API_KEY` | |
| `gemini` | Google Gemini | `GEMINI_API_KEY` | |
| `ollama` | Ollama (local, no key) | None | needs_base_url, default `http://localhost:11434` |
| `openai_compatible` | Other OpenAI-compatible | `NEWSGRAPH_API_KEY` | needs_base_url, key_optional |

  - `class NotConfigured(RuntimeError)`, `class SetupFailed(RuntimeError)`
  - `load_settings(env: Mapping[str, str], env_file: Path) -> ModelSettings`: merge `dotenv_values(env_file)` with `env`, **env wins**, empty strings count as unset. Variables `NEWSGRAPH_PROVIDER`, `NEWSGRAPH_MODEL`, `NEWSGRAPH_BASE_URL` plus the provider's `key_var`. `NotConfigured` names whatever is missing or unknown. `base_url` is `""` for providers that do not need one, and falls back to `default_base_url`.
  - `save_settings(settings: ModelSettings, env_file: Path, save_key: bool = True) -> None`: `dotenv.set_key` per variable so other lines survive; writes `NEWSGRAPH_BASE_URL` even when empty; writes the key only if `save_key` and it is non-empty. A value containing a newline raises `SetupFailed`.
  - `redact(text: str, secret: str) -> str`: replaces the secret with `***`.
  - `run_setup(env, env_file, ask: Callable[[str], str], ask_secret: Callable[[str], str], out: Callable[[str], None], test: Callable[[ModelSettings], None]) -> ModelSettings`
- `run_setup` flow: print the numbered menu; `ask("Provider: ")` accepts a number or id, anything else is asked again (3 tries, then `SetupFailed`); if it needs a base URL, ask, Enter taking the default, empty with no default or not starting `http://`/`https://` raises; if it has a `key_var`, `ask_secret`, Enter meaning "use the one already in the environment or `.env`" (then `save_key=False`), still empty and not `key_optional` raises; ask the model, Enter taking the default, empty raises; call `test(settings)`, any exception becomes `SetupFailed` with the redacted message and **nothing is saved**; save; if `env` already sets one of the variables to a different value, `out` a warning naming the variable (never its value) that it overrides `.env`.

- [ ] **Step 1: Write the failing tests**

```python
import pytest

from src.settings import NotConfigured, SetupFailed, load_settings, run_setup


def setup(tmp_path, answers, secret="sk-test", env=None, fail=None):
    replies, lines = iter(answers), []

    def test(settings):
        if fail:
            raise RuntimeError(f"401 bad key {fail}")

    result = run_setup(env or {}, tmp_path / ".env", lambda p: next(replies),
                       lambda p: secret, lines.append, test)
    return result, "\n".join(lines)


def test_unconfigured_is_explained(tmp_path):
    with pytest.raises(NotConfigured, match="NEWSGRAPH_PROVIDER"):
        load_settings({}, tmp_path / ".env")


def test_setup_saves_and_keeps_other_lines(tmp_path):
    (tmp_path / ".env").write_text("OTHER=1\n", encoding="utf-8")
    result, output = setup(tmp_path, ["1", ""])
    assert (result.provider, result.model) == ("anthropic", "claude-haiku-5-5")
    assert load_settings({}, tmp_path / ".env") == result
    assert "OTHER=1" in (tmp_path / ".env").read_text(encoding="utf-8")
    assert "sk-test" not in output


def test_environment_overrides_file_and_warns(tmp_path):
    env = {"NEWSGRAPH_MODEL": "from-env"}
    _, output = setup(tmp_path, ["openai", "from-file"], env=env)
    assert load_settings(env, tmp_path / ".env").model == "from-env"
    assert "NEWSGRAPH_MODEL" in output and "from-env" not in output


def test_existing_key_is_used_but_not_copied(tmp_path):
    env = {"ANTHROPIC_API_KEY": "sk-shell"}
    result, _ = setup(tmp_path, ["1", ""], secret="", env=env)
    assert result.api_key == "sk-shell"
    assert "sk-shell" not in (tmp_path / ".env").read_text(encoding="utf-8")


def test_switching_provider_clears_base_url(tmp_path):
    setup(tmp_path, ["4", "", "qwen"])
    assert load_settings({}, tmp_path / ".env").base_url == "http://localhost:11434"
    setup(tmp_path, ["2", "m"])
    assert load_settings({}, tmp_path / ".env").base_url == ""


def test_compatible_service_does_not_take_openai_key(tmp_path):
    env = {"OPENAI_API_KEY": "sk-private"}
    result, _ = setup(tmp_path, ["5", "http://x/v1", "m"], secret="", env=env)
    assert result.api_key == ""


def test_failed_connection_saves_nothing_and_hides_key(tmp_path):
    with pytest.raises(SetupFailed) as error:
        setup(tmp_path, ["1", ""], fail="sk-test")
    assert "sk-test" not in str(error.value) and "401" in str(error.value)
    assert not (tmp_path / ".env").exists()


@pytest.mark.parametrize(
    "answers,secret",
    [(["9", "x", "0"], "k"), (["1", ""], ""), (["2", ""], "k"), (["5", "nourl"], "")],
)
def test_bad_input_is_refused(tmp_path, answers, secret):
    with pytest.raises(SetupFailed):
        setup(tmp_path, answers, secret=secret)
```

- [ ] **Step 2: Run** `uv run pytest tests/test_settings.py -v` — FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** — PASS.
- [ ] **Step 5: Commit** — `feat: let users choose provider, key and model`

---

### Task 6: Indexing with LightRAG

**Files:**
- Create: `src/graph/rag.py`, `tests/fakes.py`, `tests/conftest.py`
- Test: `tests/test_index.py`

**Interfaces:**
- Consumes: `ArticleStore`, `Article`; an `EmbeddingFunc`; an LLM function.
- Produces:
  - `open_rag(config: dict, working_dir: Path, llm_func, embedding_func, tokenizer=None, model_name: str = "model")`: async context manager yielding an initialised `LightRAG`, calling `finalize_storages()` on exit. Constructor arguments: `working_dir=str(working_dir)`, `llm_model_func`, `llm_model_name=model_name`, `embedding_func`, `embedding_batch_num=config["embedding"]["batch_size"]`, `addon_params={"language": ..., "entity_types_guidance": ...}` from `config["graph"]`, `enable_llm_cache=False`, `enable_llm_cache_for_entity_extract=True`, and `tokenizer` only when given.
  - `document_text(article: Article) -> str`: `"Tiêu đề: {title}\nNguồn: {outlet}\nNgày đăng: {published or 'không rõ'}\n\n{text}"`. No URL.
  - `@dataclass class IndexResult: indexed: int = 0; failed: int = 0; errors: list[str] = field(default_factory=list)`
  - `async index_pending(rag, store: ArticleStore) -> IndexResult`

`index_pending` algorithm:
1. `articles = store.by_status("pending", "failed")`; return early if empty.
2. `known = await rag.aget_docs_by_ids(ids)`.
3. Enqueue only unknown ids: `await rag.apipeline_enqueue_documents(texts, ids=ids, file_paths=ids)`.
4. If any known status is `DocStatus.FAILED`, publish a retry request, because the pipeline never retries by itself:

```python
from lightrag.kg.pipeline_ingress import PipelineIngressMessage
from lightrag.kg.shared_storage import get_pipeline_ingress

request_id = uuid4().hex
ingress = await get_pipeline_ingress(rag.workspace)
ingress.request_manual_retry(
    request_id,
    PipelineIngressMessage(kind="rescan", retry_failed=True, request_id=request_id),
)
```

5. `await rag.apipeline_process_enqueue_documents()`.
6. Re-read statuses. `DocStatus.PROCESSED` → `indexed`; anything else, including no record → `failed`. Collect distinct non-empty `error_msg` values into `errors`.

- [ ] **Step 1: Write the test fakes**

`tests/fakes.py`:

```python
import json
import re

import asyncio

import numpy as np
from lightrag.utils import EmbeddingFunc, Tokenizer

from src.graph.rag import open_rag
from src.news.store import Article, article_id

D, END = "<|#|>", "<|COMPLETE|>"

class FakeLLM:
    """Extracts every 'A -- B' pair in the text; answers with a fixed string."""

    def __init__(self, answer="Câu trả lời."):
        self.answer, self.fail, self.calls = answer, False, []

    async def __call__(self, prompt, system_prompt=None, history_messages=None, **kwargs):
        full = f"{system_prompt or ''}\n{prompt}"
        self.calls.append(full)
        if self.fail:
            raise RuntimeError("401 invalid x-api-key")
        if "high_level_keywords" in full:
            return json.dumps({"high_level_keywords": ["tin"], "low_level_keywords": ["Alpha"]})
        if D in full:
            rows = []
            for a, b in re.findall(r"PAIR (\w+) -- (\w+)", full):
                rows += [f"entity{D}{n}{D}Organization{D}{n} is a group." for n in (a, b)]
                rows.append(f"relation{D}{a}{D}{b}{D}link{D}{a} works with {b}.")
            return "\n".join(rows + [END])
        return self.answer

async def _embed(texts):
    return np.array([[1.0] * 31 + [(len(t) % 7) / 100] for t in texts], dtype=np.float32)

fake_embedding = EmbeddingFunc(embedding_dim=32, max_token_size=8192, func=_embed,
                               model_name="fake")

class _Chars:
    def encode(self, content):
        return [ord(c) for c in content]

    def decode(self, tokens):
        return "".join(map(chr, tokens))

def fake_tokenizer():
    return Tokenizer(model_name="fake", tokenizer=_Chars())

def add_article(store, slug, text):
    url = f"https://vnexpress.net/{slug}.html"
    store.add(Article(article_id(url), url, slug, "VnExpress", "2026-11-27", text))
    return article_id(url)

def run_rag(config, tmp_path, llm, body):
    async def main():
        async with open_rag(config, tmp_path / "rag", llm, fake_embedding,
                            fake_tokenizer()) as rag:
            return await body(rag)
    return asyncio.run(main())
```

Put the imports in one sorted block.

`tests/conftest.py`: an autouse fixture that calls `lightrag.kg.shared_storage.finalize_share_data()` after each test, and a `config` fixture returning `load_config()`.

- [ ] **Step 2: Write the failing tests**

```python
from src.graph.rag import document_text, index_pending
from src.news.store import Article, ArticleStore
from tests.fakes import FakeLLM, add_article, run_rag

def test_document_text_has_metadata_but_no_url():
    a = Article("art-1", "https://vnexpress.net/x", "T", "VnExpress", "", "Body")
    assert document_text(a) == "Tiêu đề: T\nNguồn: VnExpress\nNgày đăng: không rõ\n\nBody"

def test_index_then_rerun_is_free(config, tmp_path):
    store, llm = ArticleStore(tmp_path / "a.db"), FakeLLM()
    doc = add_article(store, "one", "PAIR Alpha -- Beta. Alpha ký với Beta.")
    async def body(rag):
        first = await index_pending(rag, store)
        calls = len(llm.calls)
        second = await index_pending(rag, store)
        edges = await rag.chunk_entity_relation_graph.get_all_edges()
        return first, second, calls == len(llm.calls), edges
    first, second, no_new_calls, edges = run_rag(config, tmp_path, llm, body)
    assert (first.indexed, first.failed) == (1, 0)
    assert (second.indexed, second.failed) == (0, 0) and no_new_calls
    assert edges[0]["file_path"] == doc
    assert store.get(doc).status == "indexed"

def test_auth_failure_is_reported_then_retried(config, tmp_path):
    store, llm = ArticleStore(tmp_path / "a.db"), FakeLLM()
    doc = add_article(store, "one", "PAIR Alpha -- Beta.")
    async def body(rag):
        llm.fail = True
        broken = await index_pending(rag, store)
        status = store.get(doc).status
        llm.fail = False
        return broken, status, await index_pending(rag, store)
    broken, status, fixed = run_rag(config, tmp_path, llm, body)
    assert (broken.indexed, broken.failed, status) == (0, 1, "failed")
    assert any("401" in e for e in broken.errors)
    assert (fixed.indexed, fixed.failed) == (1, 0)
```

- [ ] **Step 3: Run** `uv run pytest tests/test_index.py -v` — FAIL.
- [ ] **Step 4: Implement `src/graph/rag.py`.** These tests run the real library. If a LightRAG behaviour differs from the facts above, fix the code to match the library; if a spec requirement becomes impossible, stop and tell the user.
- [ ] **Step 5: Run** — PASS, with no network access.
- [ ] **Step 6: Commit** — `feat: index articles with LightRAG`

---

### Task 7: Asking questions

**Files:**
- Create: `src/graph/ask.py`
- Test: `tests/test_ask.py`

**Interfaces:**
- Consumes: `open_rag`, `index_pending`, `ArticleStore`, fakes.
- Produces:
  - `NOT_COVERED = "No indexed article covers this question."`
  - `TOO_SHORT = "The question is too short. Please add a few more words."`
  - `@dataclass class Answer: found: bool; text: str; sources: list[Article] = field(default_factory=list)`
  - `clean_answer(text: str) -> str`: cut from a `References` heading (`#`s optional, case-insensitive) to the end; remove `http(s)://…` and `www.…` URLs, `[n]` markers and `art-<20 hex>` ids; strip.
  - `collect_sources(data: dict, store) -> list[Article]`: ids from `data["references"]`, then `entities` and `relationships` `file_path` split on `<SEP>`; keep ids found in the store, no duplicates, in that order.
  - `async ask(rag, store, question: str, mode: str = "mix") -> Answer`
  - `ANSWER_PROMPT` with exactly the placeholders `{response_type}`, `{user_prompt}`, `{context_data}`, instructing: answer only from the context; say clearly when it does not cover the question; reply in the language of the question; use publication dates to order events. It contains the sentence `Write no references section, links or citation numbers.`

`ask` calls `rag.aquery_llm(question, QueryParam(mode=mode, enable_rerank=False, stream=False), system_prompt=ANSWER_PROMPT)`. `lightrag.query_validation.RAGQueryTooShortError` or `EmptyQueryError` → `Answer(False, TOO_SHORT)`. `status != "success"` or no sources → `Answer(False, NOT_COVERED)`. Other errors propagate.

- [ ] **Step 1: Write the failing tests**

```python
from src.graph.ask import NOT_COVERED, TOO_SHORT, ask, clean_answer
from src.graph.rag import index_pending
from src.news.store import ArticleStore
from tests.fakes import FakeLLM, add_article, run_rag

def test_clean_answer_removes_model_citations():
    raw = ("Alpha ký hợp đồng [1]. Xem https://fake.example/x (art-" + "a" * 20 +
           ")\n\n### References\n- [1] bịa")
    cleaned = clean_answer(raw)
    assert cleaned.startswith("Alpha ký hợp đồng.")
    for bad in ("http", "[1]", "art-", "References", "bịa"):
        assert bad not in cleaned

def test_answer_has_sources_from_store(config, tmp_path):
    store = ArticleStore(tmp_path / "a.db")
    llm = FakeLLM("Alpha hợp tác với Beta [1] http://made.up")
    doc = add_article(store, "one", "PAIR Alpha -- Beta.")
    async def body(rag):
        await index_pending(rag, store)
        return await ask(rag, store, "Alpha hợp tác với ai?")
    answer = run_rag(config, tmp_path, llm, body)
    assert answer.found and [a.id for a in answer.sources] == [doc]
    assert "made.up" not in answer.text
    assert "write no references" in llm.calls[-1].lower()

def test_empty_index_does_not_ask_the_model_to_answer(config, tmp_path):
    store, llm = ArticleStore(tmp_path / "a.db"), FakeLLM("SHOULD NOT APPEAR")
    answer = run_rag(config, tmp_path, llm, lambda rag: ask(rag, store, "Alpha là gì vậy?"))
    assert (answer.found, answer.text, answer.sources) == (False, NOT_COVERED, [])
    assert all("high_level_keywords" in c for c in llm.calls)

def test_too_short_question(config, tmp_path):
    store = ArticleStore(tmp_path / "a.db")
    answer = run_rag(config, tmp_path, FakeLLM(), lambda rag: ask(rag, store, "AI"))
    assert (answer.found, answer.text) == (False, TOO_SHORT)
```

- [ ] **Step 2: Run** `uv run pytest tests/test_ask.py -v` — FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `uv run pytest -v` — PASS.
- [ ] **Step 5: Commit** — `feat: answer questions with sources from the store`

---

### Task 8: Connecting entities

**Files:**
- Create: `src/graph/connect.py`
- Test: `tests/test_connect.py`

**Interfaces:**
- Consumes: `ArticleStore`; node dicts (`id`, `entity_type`) and edge dicts (`source`, `target`, `description`, `file_path`) from `rag.chunk_entity_relation_graph.get_all_nodes()` / `get_all_edges()`.
- Produces:
  - `fold(text: str) -> str`: NFD, drop combining marks, `đ/Đ` → `d`, casefold, collapse spaces.
  - `match_entity(query: str, names: Iterable[str]) -> list[str]`: if one name equals the query after NFC + casefold, return it alone; otherwise every name whose folded form contains the folded query as whole words, sorted.
  - `build_graph(nodes, edges, store) -> networkx.Graph`: only edges with at least one stored article; edge attributes `description` (`<SEP>` replaced by a space) and `articles: list[str]`; node attribute `entity_type`.
  - `find_chains(graph, a, b, max_chains=3, max_links=4) -> list[list[str]]`: remove nodes with `entity_type.casefold() == "location"` except `a` and `b`; take `networkx.shortest_simple_paths` while `len(path) - 1 <= max_links`, up to `max_chains`; no path or missing node → `[]`.
  - `evidence(articles: list[Article], a: str, b: str, limit=2) -> list[tuple[str, Article]]`: split on `(?<=[.!?…])\s+|\n+`; keep sentences whose folded form contains both folded names as whole words, in article order.
  - `connect(nodes, edges, store, query_a, query_b, max_chains=3, max_links=4, max_evidence=2) -> str`

Output of `connect`, one block per link, chains numbered:

```
Chain 1
Alpha ── Beta
    Alpha works with Beta.
    "Alpha ký với Beta."  (VnExpress, 2026-11-27, https://vnexpress.net/one.html)
Beta ── Gamma
    Beta owns Gamma.
    No single sentence names both. Source: (Tuổi Trẻ, 2026-11-26, https://tuoitre.vn/two.html)
```

Other exact messages: `No entity matches "{q}".`; `"{q}" matches several entities: A; B. Use the full name.`; `Both names refer to the same entity: {name}.`; `No chain of at most {max_links} links connects {a} and {b}.`

- [ ] **Step 1: Write the failing tests**

```python
import unicodedata

from src.graph.connect import build_graph, connect, find_chains, match_entity
from src.news.store import ArticleStore
from tests.fakes import add_article

NAMES = ["Nguyễn Văn An", "Nguyễn Văn Anh", "Lan Hương", "Đà Nẵng"]

def test_matching():
    assert match_entity("Nguyễn Văn An", NAMES) == ["Nguyễn Văn An"]
    assert match_entity(unicodedata.normalize("NFD", "nguyễn văn an"), NAMES) == ["Nguyễn Văn An"]
    assert match_entity("da nang", NAMES) == ["Đà Nẵng"]
    assert match_entity("nguyen van", NAMES) == ["Nguyễn Văn An", "Nguyễn Văn Anh"]
    assert match_entity("an", NAMES) == ["Nguyễn Văn An"]

def setup(tmp_path):
    store = ArticleStore(tmp_path / "a.db")
    one = add_article(store, "one", "Alpha ký với Beta. Chuyện khác.")
    two = add_article(store, "two", "Beta mở rộng. Gamma tăng trưởng.")
    nodes = [{"id": n, "entity_type": "organization"} for n in ("Alpha", "Beta", "Gamma", "Delta")]
    nodes.append({"id": "Việt Nam", "entity_type": "location"})
    def edge(s, t, f):
        return {"source": s, "target": t, "file_path": f, "description": f"{s} and {t}."}
    edges = [edge("Alpha", "Beta", one), edge("Beta", "Gamma", two),
             edge("Alpha", "Việt Nam", one), edge("Việt Nam", "Gamma", two),
             edge("Alpha", "Delta", "manual_creation"), edge("Delta", "Gamma", two)]
    return store, nodes, edges

def test_chains_skip_locations_and_unsourced_links(tmp_path):
    store, nodes, edges = setup(tmp_path)
    graph = build_graph(nodes, edges, store)
    assert find_chains(graph, "Alpha", "Gamma") == [["Alpha", "Beta", "Gamma"]]
    assert find_chains(graph, "Alpha", "Việt Nam")[0] == ["Alpha", "Việt Nam"]
    assert find_chains(graph, "Alpha", "Gamma", max_links=1) == []

def test_report(tmp_path):
    store, nodes, edges = setup(tmp_path)
    report = connect(nodes, edges, store, "alpha", "gamma")
    assert "Alpha ── Beta" in report and '"Alpha ký với Beta."' in report
    assert "No single sentence names both." in report
    assert "https://vnexpress.net/two.html" in report and "→" not in report
    assert connect(nodes, edges, store, "alpha", "Zed") == 'No entity matches "Zed".'
    assert "same entity" in connect(nodes, edges, store, "Alpha", "alpha")
    assert "No chain" in connect(nodes, edges, store, "alpha", "gamma", max_links=1)
```

- [ ] **Step 2: Run** `uv run pytest tests/test_connect.py -v` — FAIL.
- [ ] **Step 3: Implement.** Wrap the `shortest_simple_paths` loop for `NetworkXNoPath` and `NodeNotFound`.
- [ ] **Step 4: Run** — PASS.
- [ ] **Step 5: Commit** — `feat: show sourced chains between entities`

---

### Task 9: Command line

**Files:**
- Create: `src/cli.py`
- Modify: `main.py`, `README.md`
- Test: `tests/test_cli.py`

**Interfaces:**
- Consumes: everything above.
- Produces: `main(argv: list[str] | None = None, deps: Deps | None = None) -> int`
  - `@dataclass class Deps: config: dict; env: Mapping[str, str]; env_file: Path; llm: Callable[[dict, ModelSettings, UsageTracker], Callable]; embedding: Callable[[dict], EmbeddingFunc]; collect: Callable[[dict, int, ArticleStore], CollectResult]; ask: Callable[[str], str]; ask_secret: Callable[[str], str]; interactive: bool; tokenizer: Any = None`
  - `default_deps() -> Deps`: `env = dict(os.environ)` taken **before** anything imports `lightrag` (which loads `.env` into the environment); `env_file` is `.env` in the project root; `input`, `getpass.getpass`, `sys.stdin.isatty()`; Tasks 3 and 4 with an `httpx.Client` using the configured timeout and User-Agent.
  - `src/cli.py` imports `lightrag` and `src.graph.*` only inside functions.
  - Paths: `<data_dir>/articles.db`, `<data_dir>/lightrag/`.
- `main.py`: `raise SystemExit(main())`.

Behaviour:
- Reconfigure stdout and stderr to UTF-8 first.
- `setup`: run `run_setup`; the connection test builds the model function and sends the prompt `Reply with OK.`. Exit 0.
- `ingest` and `ask` load settings; on `NotConfigured`, run setup first when `interactive`, otherwise print the message plus `Run "uv run python main.py setup" in a terminal.` to stderr and exit 2. This happens **before** any other network use.
- `ingest [--limit N]` (positive integer, default from config): collect; index; print `Collected: A added, S skipped, F failed`, `Indexed: I, failed: F`, each distinct error (redacted), `Model: provider/model`, the usage summary, and when I > 0 `Per article: s seconds` plus the cost per article when priced. Exit 1 if any article failed to index, else 0.
- `ask "question"`: with nothing indexed print `Nothing indexed yet. Run ingest first.` and exit 1; otherwise print the text, then `Articles retrieved for this answer:` with `- {title} ({outlet}, {published}) {url}`, then the usage summary. Exit 0.
- `connect "A" "B"`: no settings needed (use a model function that raises if called), same empty-index message, prints `connect(...)` output. Exit 0.
- `SetupFailed` prints its message to stderr, exit 2. Any other error from a model request prints `Model request failed: {redacted error}`, exit 1. `KeyboardInterrupt` prints `Stopped. Run ingest again to finish.`, exit 130.

- [ ] **Step 1: Write the failing tests**

```python
import subprocess
import sys

import pytest

from src.cli import Deps, main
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


def test_empty_index(config, tmp_path, capsys):
    assert main(["ask", "Alpha là gì?"], deps(config, tmp_path)) == 1
    assert "Nothing indexed yet" in capsys.readouterr().out


def test_ingest_ask_connect(config, tmp_path, capsys):
    assert main(["ingest"], deps(config, tmp_path)) == 0
    assert "Indexed: 1, failed: 0" in capsys.readouterr().out
    assert main(["ask", "Alpha hợp tác với ai?"], deps(config, tmp_path)) == 0
    assert "https://vnexpress.net/one.html" in capsys.readouterr().out
    assert main(["connect", "Alpha", "Beta"], deps(config, tmp_path, env={})) == 0
    assert "Alpha ── Beta" in capsys.readouterr().out


def test_failed_indexing_exits_nonzero(config, tmp_path, capsys):
    llm = FakeLLM()
    llm.fail = True
    assert main(["ingest"], deps(config, tmp_path, llm=llm)) == 1
    assert "401" in capsys.readouterr().out


@pytest.mark.parametrize("limit", ["0", "-3", "many"])
def test_bad_limit(config, tmp_path, limit):
    with pytest.raises(SystemExit):
        main(["ingest", "--limit", limit], deps(config, tmp_path))


def test_importing_cli_does_not_load_lightrag():
    code = "import src.cli, sys; sys.exit('lightrag' in sys.modules)"
    assert subprocess.run([sys.executable, "-c", code]).returncode == 0
```

- [ ] **Step 2: Run** `uv run pytest tests/test_cli.py -v` — FAIL.
- [ ] **Step 3: Implement** with `argparse` and `asyncio.run`. Call `lightrag.kg.shared_storage.finalize_share_data()` after each command closes LightRAG, so a second command in the same process (as in the tests) starts clean. Update the README with the four commands, the `.env` variables, a note that small or reasoning local models may extract poorly, and example output.
- [ ] **Step 4: Run** `uv run pytest -v` — PASS. Run `uv run python main.py --help` — lists `ingest`, `ask`, `connect`.
- [ ] **Step 5: Commit** — `feat: add ingest, ask and connect commands`

---

### Task 10: Live check and quality evaluation

**Needs the user to run `setup` with their own provider and key. It may spend money and downloads the embedding model (a few GB). Ask the user before the first live run.**

**Files:**
- Create: `tests/test_live.py`, `scripts/sample_links.py`, `docs/evaluation.md`
- Test: `tests/test_sample_links.py`

**Interfaces:**
- Consumes: `build_graph`, `evidence`, `default_deps`.
- Produces: `sample_links(graph, store, n=20, seed=0) -> str`, a Markdown checklist with one block per sampled edge: both names, description, evidence sentences or source URL, and `- [ ] correct`.

- [ ] **Step 1: Write the failing test**: for a two-edge graph, `sample_links(graph, store, n=20)` contains `- [ ] correct` exactly 2 times and both source URLs; the same seed gives identical output.
- [ ] **Step 2: Run** — FAIL. **Step 3: Implement.** **Step 4: Run** — PASS.
- [ ] **Step 5: Write `tests/test_live.py`**, marked `@pytest.mark.live`: skip when `load_settings` raises `NotConfigured`; otherwise `main(["ingest", "--limit", "3"])` into a temporary data dir returns 0, then one `ask` returns 0.
- [ ] **Step 6: Run the live test** — `uv run pytest -m live -v -s`. Expected: PASS, with tokens and cost printed.
- [ ] **Step 7: Walk through spec section 9** — `ingest --limit 20` twice (second run adds no duplicate of an article already stored), one Vietnamese question, one off-topic question, one `connect` between two linked entities and one between unlinked ones.
- [ ] **Step 8: Record results in `docs/evaluation.md`**: provider and model, cost and seconds per article, GPU or CPU used, the output of `sample_links` (no full article text). The **user** marks which links are correct and decides whether that model is good enough. Do not mark them yourself.
- [ ] **Step 9: Commit** — `docs: record live evaluation`
