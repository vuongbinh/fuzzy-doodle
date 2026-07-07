from src.data.preprocess import preprocess_text, tokenize_vietnamese

def test_preprocess_text_lowercase() -> None:
    assert preprocess_text("Hello WORLD", lowercase=True) == "hello world"
    assert preprocess_text("Hello WORLD", lowercase=False) == "Hello WORLD"

def test_preprocess_text_remove_punctuation() -> None:
    assert preprocess_text("Hello, World!", remove_punctuation=True) == "hello world"
    assert preprocess_text("Hello, World!", remove_punctuation=False) == "hello, world!"

def test_preprocess_text_whitespace() -> None:
    assert preprocess_text("   hello     world   ") == "hello world"

def test_tokenize_vietnamese() -> None:
    # Test execution doesn't raise exception
    res = tokenize_vietnamese("học sinh học tập")
    assert isinstance(res, str)
    assert len(res) > 0
