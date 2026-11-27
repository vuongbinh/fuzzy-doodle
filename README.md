# fuzzy-doodle

Vietnamese news RAG and knowledge graph. It collects articles from Vietnamese
news feeds, builds a knowledge graph from them with
[LightRAG](https://github.com/HKUDS/LightRAG), answers questions with sources,
and shows the chain of links between two people or organisations.

## Setup

```bash
uv sync
```

You need your own language model: an Anthropic, OpenAI or Google Gemini API key,
a local Ollama, or any OpenAI-compatible service. No key ships with this
project.

Article text and your questions are sent to the provider you choose. With
Ollama they stay on your computer.

Search embeddings run locally (`AITeamVN/Vietnamese_Embedding`, downloaded on
first use). A CUDA GPU is used when available.

## Usage

```bash
uv run python main.py setup                    # choose provider, key and model
uv run python main.py ingest --limit 20        # collect and index new articles
uv run python main.py ask "Giá vàng hôm nay thế nào?"
uv run python main.py connect "Name A" "Name B"
```

`setup` also runs on its own the first time you use `ingest` or `ask`. It tests
the connection with one short request before saving anything. Run it in
PowerShell or Windows Terminal: it needs to prompt you and hide your key.

`ask` answers only when some article text is close enough to the question,
and then lists up to 5 of the closest articles. They show where to read; they do
not prove each sentence of the answer, which may also draw on the graph. If no
article is close enough, no model is called. Ask about a person, place or topic:
a very broad question such as "what is the latest news?" matches nothing.
`graph.min_relevance` and `graph.max_sources` in `configs/config.yaml` tune this.

`connect` shows chains of links between two entities. Names ignore case and
accents. Links have no direction, and a quoted sentence naming both ends does
not prove the link is right. It calls no model.

```text
Chain 1
A ── C
    A chairs C.
    "A sentence from the article naming both."  (VnExpress, 2026-11-26, URL)
C ── B
    C owns B.
    No single sentence names both. Source: (Tuổi Trẻ, 2026-11-25, URL)
```

`ingest` fetches up to `--limit` new articles (20 by default), and retries any
that failed before. Press Ctrl+C to stop; run it again to finish.

## Model settings

`setup` writes these to `.env` in the project folder, in plain text. Git ignores
the file. Environment variables override it.

| Variable | Meaning |
|---|---|
| `NEWSGRAPH_PROVIDER` | `anthropic`, `openai`, `gemini`, `ollama` or `openai_compatible` |
| `NEWSGRAPH_MODEL` | Any model id the provider accepts |
| `NEWSGRAPH_BASE_URL` | Address, for `ollama` and `openai_compatible` |
| `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `GEMINI_API_KEY` | Key of that provider |
| `NEWSGRAPH_API_KEY` | Key of an OpenAI-compatible service, if it needs one |

Token use is printed after `ingest` and `ask`. A cost estimate appears only for
models listed under `llm.prices` in `configs/config.yaml`.

Small local models, and models that spend their output on reasoning, may extract
few or wrong links. Changing the model keeps the graph already built; only new
articles use the new one.

If a provider hangs instead of refusing, lower `llm.timeout_seconds` in
`configs/config.yaml`.

Set `NEWSGRAPH_DEBUG=1` to see library logs and full errors. Debug output may
include sensitive request details, so check it before sharing.

## News sources

VnExpress offers its RSS feeds free to individuals and non-profit
organisations, requires the source to be shown, and may ask you to stop. Do not
use them commercially. Check each other outlet's terms before adding it.

## Development

```bash
uv run pytest
uv run ruff check .
uv run ruff format --check .
```
