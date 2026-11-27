from scripts.sample_links import sample_links
from src.graph.connect import build_graph
from src.news.store import ArticleStore
from tests.fakes import add_article


def test_checklist_has_one_box_and_source_per_link(tmp_path):
    store = ArticleStore(tmp_path / "a.db")
    one = add_article(store, "one", "Alpha ký với Beta.")
    two = add_article(store, "two", "Gamma mở rộng.")
    nodes = [{"id": name} for name in ("Alpha", "Beta", "Gamma")]
    edges = [
        {"source": "Alpha", "target": "Beta", "file_path": one, "description": "AB."},
        {"source": "Beta", "target": "Gamma", "file_path": two, "description": "BG."},
    ]
    graph = build_graph(nodes, edges, store)
    sheet = sample_links(graph, store, n=20)
    assert sheet.count("- [ ] correct") == 2
    assert "https://vnexpress.net/one.html" in sheet
    assert "https://vnexpress.net/two.html" in sheet
    assert '"Alpha ký với Beta."' in sheet
    assert sample_links(graph, store, n=20) == sheet
    assert sample_links(graph, store, n=1).count("- [ ] correct") == 1
