"""Calls the configured model and the real news sites. Run: uv run pytest -m live -s"""

import pytest

from src.cli import default_deps, main
from src.settings import NotConfigured, load_settings


@pytest.mark.live
def test_ingest_three_articles_and_ask(tmp_path):
    deps = default_deps()
    try:
        load_settings(deps.env, deps.env_file)
    except NotConfigured as error:
        pytest.skip(f"No model is set up: {error}")
    deps.config["data_dir"] = str(tmp_path)
    deps.interactive = False
    assert main(["ingest", "--limit", "3"], deps) == 0
    assert main(["ask", "Tin tức mới nhất nói về những gì?"], deps) == 0
