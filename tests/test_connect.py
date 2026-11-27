import unicodedata

import pytest

from src.graph.connect import build_graph, connect, evidence, find_chains, match_entity
from src.news.store import ArticleStore
from tests.fakes import add_article

NAMES = ["Nguyễn Văn An", "Nguyễn Văn Anh", "Lan Hương", "Đà Nẵng"]


def test_matching():
    assert match_entity("Nguyễn Văn An", NAMES) == ["Nguyễn Văn An"]
    decomposed = unicodedata.normalize("NFD", "nguyễn văn an")
    assert match_entity(decomposed, NAMES) == ["Nguyễn Văn An"]
    assert match_entity("da nang", NAMES) == ["Đà Nẵng"]
    assert match_entity("nguyen van", NAMES) == ["Nguyễn Văn An", "Nguyễn Văn Anh"]
    assert match_entity("an", NAMES) == ["Nguyễn Văn An"]
    assert match_entity("  ", NAMES) == []


def test_exact_accents_win_over_folded_matches():
    assert match_entity("Lê Hà", ["Lê Hà", "Lê Hạ"]) == ["Lê Hà"]
    assert match_entity("le ha", ["Lê Hà", "Lê Hạ"]) == ["Lê Hà", "Lê Hạ"]


def setup(tmp_path):
    store = ArticleStore(tmp_path / "a.db")
    one = add_article(store, "one", "Alpha ký với Beta. Chuyện khác.")
    two = add_article(store, "two", "Beta mở rộng. Gamma tăng trưởng.")
    nodes = [
        {"id": name, "entity_type": "organization"}
        for name in ("Alpha", "Beta", "Gamma", "Delta")
    ]
    nodes.append({"id": "Việt Nam", "entity_type": "location"})

    def edge(source, target, file_path):
        return {
            "source": source,
            "target": target,
            "file_path": file_path,
            "description": f"{source} and {target}.",
        }

    edges = [
        edge("Alpha", "Beta", one),
        edge("Beta", "Gamma", two),
        edge("Alpha", "Việt Nam", one),
        edge("Việt Nam", "Gamma", two),
        edge("Alpha", "Delta", "manual_creation"),
        edge("Delta", "Gamma", two),
    ]
    return store, nodes, edges


def test_chains_skip_locations_and_unsourced_links(tmp_path):
    store, nodes, edges = setup(tmp_path)
    graph = build_graph(nodes, edges, store)
    assert find_chains(graph, "Alpha", "Gamma") == [["Alpha", "Beta", "Gamma"]]
    assert find_chains(graph, "Alpha", "Việt Nam")[0] == ["Alpha", "Việt Nam"]
    assert find_chains(graph, "Alpha", "Gamma", max_links=1) == []
    assert find_chains(graph, "Alpha", "Missing") == []


def test_links_keep_only_stored_articles(tmp_path):
    store, nodes, edges = setup(tmp_path)
    first = edges[0]["file_path"]
    edges[0]["file_path"] = f"{first}<SEP>truncated"
    edges[0]["description"] = "One.<SEP>Two."
    link = build_graph(nodes, edges, store).edges["Alpha", "Beta"]
    assert (link["articles"], link["description"]) == ([first], "One. Two.")


def test_evidence_needs_both_names_in_one_sentence(tmp_path):
    store = ArticleStore(tmp_path / "a.db")
    text = "An gặp Bình. Lan gặp Bình.\nAn và Bình ký tên! An cùng Bình về."
    article = store.get(add_article(store, "one", text))
    found = [sentence for sentence, _ in evidence([article], "An", "Bình")]
    assert found == ["An gặp Bình.", "An và Bình ký tên!"]


def test_report(tmp_path):
    store, nodes, edges = setup(tmp_path)
    report = connect(nodes, edges, store, "alpha", "gamma")
    assert "Alpha ── Beta" in report and '"Alpha ký với Beta."' in report
    assert "No single sentence names both." in report
    assert "https://vnexpress.net/two.html" in report and "→" not in report
    missing = connect(nodes, edges, store, "alpha", "Zed")
    assert missing == 'No entity matches "Zed".'
    assert "same entity" in connect(nodes, edges, store, "Alpha", "alpha")
    assert "No chain" in connect(nodes, edges, store, "alpha", "gamma", max_links=1)


def test_ambiguous_name_lists_the_choices(tmp_path):
    store, nodes, edges = setup(tmp_path)
    nodes += [{"id": "Omega Một"}, {"id": "Omega Hai"}]
    report = connect(nodes, edges, store, "omega", "Alpha")
    assert report == (
        '"omega" matches several entities: Omega Hai; Omega Một. Use the full name.'
    )


@pytest.mark.parametrize(
    "query,wanted",
    [("Viet Nam", "Việt Nam"), ("ha noi", "Hà Nội")],
)
def test_unaccented_name_picks_the_entity_inside_longer_names(query, wanted):
    names = ["Việt Nam", "Đại sứ quán Việt Nam", "Hà Nội", "UBND Hà Nội"]
    assert match_entity(query, names) == [wanted]


@pytest.mark.parametrize("kind", ["địađiểm", "Địa danh", "geo"])
def test_chains_skip_locations_named_in_vietnamese(tmp_path, kind):
    store, nodes, edges = setup(tmp_path)
    nodes[-1]["entity_type"] = kind
    graph = build_graph(nodes, edges, store)
    assert find_chains(graph, "Alpha", "Gamma") == [["Alpha", "Beta", "Gamma"]]


def test_long_list_of_matches_is_cut(tmp_path):
    store, nodes, edges = setup(tmp_path)
    nodes += [{"id": f"Omega {number:02}"} for number in range(14)]
    report = connect(nodes, edges, store, "omega", "Alpha")
    assert "Omega 09" in report and "Omega 10" not in report
    assert "and 4 more" in report
