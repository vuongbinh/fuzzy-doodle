"""Chains of sourced links between two entities of the knowledge graph.

Relations are undirected: direction comes only from their description.
"""

import re
import unicodedata
from collections.abc import Iterable

import networkx
from lightrag.constants import GRAPH_FIELD_SEP

from src.news.store import Article, ArticleStore

SENTENCE_BREAK = re.compile(r"(?<=[.!?…])\s+|\n+")
LISTED_SOURCES = 5
LISTED_MATCHES = 10
# Entity types that mean a place, folded. A model may translate the type.
LOCATION_TYPES = {"location", "geo", "place", "diadiem", "diadanh"}


def fold(text: str) -> str:
    """Lower case without accents, for forgiving comparison."""
    decomposed = unicodedata.normalize("NFD", text)
    bare = "".join(c for c in decomposed if not unicodedata.combining(c))
    return " ".join(bare.replace("đ", "d").replace("Đ", "d").casefold().split())


def _composed(text: str) -> str:
    return " ".join(unicodedata.normalize("NFC", text).split())


def _contains(folded_text: str, folded_name: str) -> bool:
    """True if the name appears as whole words."""
    pattern = rf"(?<!\w){re.escape(folded_name)}(?!\w)"
    return re.search(pattern, folded_text) is not None


def match_entity(query: str, names: Iterable[str]) -> list[str]:
    """Entities the user may mean. An exact match with accents wins."""
    names = list(names)
    wanted = _composed(query)
    if not wanted:
        return []
    for same in (str, str.casefold):
        exact = [n for n in names if same(_composed(n)) == same(wanted)]
        if exact:
            return sorted(exact)
    folded = fold(wanted)
    by_name = {n: fold(n) for n in names}
    # Without accents too, the whole name beats names that contain it.
    exact = sorted(n for n, other in by_name.items() if other == folded)
    if exact:
        return exact
    return sorted(n for n, other in by_name.items() if _contains(other, folded))


def build_graph(
    nodes: list[dict], edges: list[dict], store: ArticleStore
) -> networkx.Graph:
    """All entities, joined only by links with a stored article behind them."""
    graph = networkx.Graph()
    for node in nodes:
        graph.add_node(node["id"], entity_type=node.get("entity_type") or "")
    for edge in edges:
        articles = [
            article_id
            for article_id in (edge.get("file_path") or "").split(GRAPH_FIELD_SEP)
            if store.get(article_id)
        ]
        if not articles:
            continue
        description = (edge.get("description") or "").replace(GRAPH_FIELD_SEP, " ")
        graph.add_edge(
            edge["source"],
            edge["target"],
            description=description,
            articles=articles,
        )
    return graph


def _is_location(kind: str | None) -> bool:
    return fold(kind or "").replace(" ", "") in LOCATION_TYPES


def find_chains(
    graph: networkx.Graph, a: str, b: str, max_chains: int = 3, max_links: int = 4
) -> list[list[str]]:
    """Shortest chains from a to b that do not pass through a location."""
    if a not in graph or b not in graph:
        return []
    usable = [
        node
        for node, kind in graph.nodes(data="entity_type")
        if node in (a, b) or not _is_location(kind)
    ]
    chains: list[list[str]] = []
    try:
        for path in networkx.shortest_simple_paths(graph.subgraph(usable), a, b):
            if len(path) - 1 > max_links:
                break
            chains.append(path)
            if len(chains) == max_chains:
                break
    except networkx.NetworkXNoPath:
        return []
    return chains


def evidence(
    articles: list[Article], a: str, b: str, limit: int = 2
) -> list[tuple[str, Article]]:
    """Sentences of the articles that name both ends of a link."""
    first, second = fold(a), fold(b)
    found: list[tuple[str, Article]] = []
    for article in articles:
        for sentence in SENTENCE_BREAK.split(article.text):
            folded = fold(sentence)
            if _contains(folded, first) and _contains(folded, second):
                found.append((sentence.strip(), article))
                if len(found) == limit:
                    return found
    return found


def _source(article: Article) -> str:
    published = article.published or "date unknown"
    return f"({article.outlet}, {published}, {article.url})"


def _describe_link(
    graph: networkx.Graph,
    store: ArticleStore,
    a: str,
    b: str,
    max_evidence: int,
) -> list[str]:
    link = graph.edges[a, b]
    articles = [store.get(article_id) for article_id in link["articles"]]
    lines = [f"{a} ── {b}", f"    {link['description']}"]
    sentences = evidence(articles, a, b, max_evidence)
    for sentence, article in sentences:
        lines.append(f'    "{sentence}"  {_source(article)}')
    if not sentences:
        listed = articles[:LISTED_SOURCES]
        lines.append(f"    No single sentence names both. Source: {_source(listed[0])}")
        lines.extend(f"    Source: {_source(article)}" for article in listed[1:])
        if len(articles) > len(listed):
            lines.append(f"    and {len(articles) - len(listed)} more articles")
    return lines


def connect(
    nodes: list[dict],
    edges: list[dict],
    store: ArticleStore,
    query_a: str,
    query_b: str,
    max_chains: int = 3,
    max_links: int = 4,
    max_evidence: int = 2,
) -> str:
    """A readable report of how the two named entities are linked."""
    graph = build_graph(nodes, edges, store)
    ends = []
    for query in (query_a, query_b):
        matches = match_entity(query, graph.nodes)
        if not matches:
            return f'No entity matches "{query}".'
        if len(matches) > 1:
            choices = "; ".join(matches[:LISTED_MATCHES])
            if len(matches) > LISTED_MATCHES:
                choices += f"; and {len(matches) - LISTED_MATCHES} more"
            return f'"{query}" matches several entities: {choices}. Use the full name.'
        ends.append(matches[0])
    a, b = ends
    if a == b:
        return f"Both names refer to the same entity: {a}."
    chains = find_chains(graph, a, b, max_chains, max_links)
    if not chains:
        return f"No chain of at most {max_links} links connects {a} and {b}."
    lines: list[str] = []
    for number, chain in enumerate(chains, start=1):
        lines.append(f"Chain {number}")
        for left, right in zip(chain, chain[1:], strict=False):
            lines.extend(_describe_link(graph, store, left, right, max_evidence))
    return "\n".join(lines)
