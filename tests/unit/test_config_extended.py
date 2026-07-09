from src.utils.config import load_config

def test_extended_config():
    config = load_config()
    
    # Check preserved existing settings
    assert "seed" in config
    assert "preprocessing" in config
    assert "baseline" in config
    assert "transformer" in config
    
    # Check new settings
    assert config.get("default_language") == "vi"
    
    assert "extraction" in config
    assert config["extraction"]["timeout_seconds"] == 15
    assert config["extraction"]["min_content_length"] == 50
    
    assert "summarization" in config
    assert config["summarization"]["method"] == "textrank"
    
    assert "topic_classification" in config
    assert "ner" in config
    assert "similarity" in config
    assert "scam_detection" in config
    assert "misinfo_detection" in config
    assert "headline_check" in config
