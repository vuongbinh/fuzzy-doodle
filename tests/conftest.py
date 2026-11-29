import pytest


@pytest.fixture
def tiny_model(tmp_path, monkeypatch):
    """A random one-layer encoder and a tokenizer, saved locally. No network."""
    import torch
    from transformers import PhobertTokenizer, RobertaConfig, RobertaModel

    monkeypatch.setattr(torch.cuda, "is_available", lambda: False)
    folder = tmp_path / "tiny"
    folder.mkdir()
    vocab, merges = folder / "source-vocab.txt", folder / "source-bpe.codes"
    vocab.write_text("a 1\nb 1\n", encoding="utf-8")
    merges.write_text("x y 1\n", encoding="utf-8")
    tokenizer = PhobertTokenizer(str(vocab), str(merges))
    tokenizer.save_pretrained(folder)
    config = RobertaConfig(
        vocab_size=len(tokenizer),
        hidden_size=16,
        num_hidden_layers=1,
        num_attention_heads=2,
        intermediate_size=32,
        max_position_embeddings=258,
        pad_token_id=tokenizer.pad_token_id,
    )
    RobertaModel(config, add_pooling_layer=False).save_pretrained(folder)
    return folder
