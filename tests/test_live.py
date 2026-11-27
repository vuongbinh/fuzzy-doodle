"""Calls the configured model and the real news sites. Run: uv run pytest -m live -s"""

import pytest

from src.cli import default_deps, main
from src.news.store import ArticleStore
from src.settings import NotConfigured, load_settings


@pytest.mark.live
def test_ingest_three_articles_and_ask(tmp_path, capsys):
    deps = default_deps()
    try:
        load_settings(deps.env, deps.env_file)
    except NotConfigured as error:
        pytest.skip(f"No model is set up: {error}")
    deps.config["data_dir"] = str(tmp_path)
    deps.interactive = False
    assert main(["ingest", "--limit", "3"], deps) == 0
    # A specific question: a vague one may match no article at all.
    title = ArticleStore(tmp_path / "articles.db").by_status("indexed")[0].title
    capsys.readouterr()
    assert main(["ask", f"{title}: chuyện gì đã xảy ra?"], deps) == 0
    assert "Articles retrieved for this answer:" in capsys.readouterr().out
