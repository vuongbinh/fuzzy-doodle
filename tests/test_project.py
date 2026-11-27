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
