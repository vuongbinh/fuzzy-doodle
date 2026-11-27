"""Print random links of the graph as a checklist for judging them by hand.

Run from the project folder: uv run python -m scripts.sample_links
"""

import asyncio
import random
import sys
from pathlib import Path

import networkx

from src.cli import default_deps
from src.news.store import ArticleStore


def sample_links(
    graph: networkx.Graph, store: ArticleStore, n: int = 20, seed: int = 0
) -> str:
    """A Markdown checklist of up to n links with the text behind each."""
    from src.graph.connect import evidence

    links = sorted(tuple(sorted(edge)) for edge in graph.edges)
    chosen = random.Random(seed).sample(links, min(n, len(links)))
    blocks = []
    for number, (a, b) in enumerate(chosen, start=1):
        link = graph.edges[a, b]
        articles = [store.get(article_id) for article_id in link["articles"]]
        lines = [f"## {number}. {a} ── {b}", "", link["description"], ""]
        sentences = evidence(articles, a, b)
        for sentence, article in sentences:
            lines.append(f'- "{sentence}" ({article.outlet}, {article.url})')
        if not sentences:
            lines.extend(
                f"- Source: ({article.outlet}, {article.url})" for article in articles
            )
        lines.append("- [ ] correct")
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks)


async def _read_graph() -> str:
    deps = default_deps()

    from src.graph.connect import build_graph
    from src.graph.rag import open_rag

    async def no_model(*args, **kwargs):
        raise RuntimeError("sampling does not call a model")

    data = Path(deps.config["data_dir"])
    store = ArticleStore(data / "articles.db")
    async with open_rag(
        deps.config, data / "lightrag", no_model, deps.embedding(deps.config)
    ) as rag:
        graph = rag.chunk_entity_relation_graph
        nodes, edges = await graph.get_all_nodes(), await graph.get_all_edges()
    return sample_links(build_graph(nodes, edges, store), store)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    print(asyncio.run(_read_graph()) or "No links yet. Run ingest first.")
