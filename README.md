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
