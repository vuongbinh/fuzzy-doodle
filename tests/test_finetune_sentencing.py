import json
from datetime import date

import pytest

from scripts import finetune_sentencing
from scripts.finetune_sentencing import main, model_input
from scripts.train_sentencing import Case
from src.sentencing_features import FEATURE_NAMES

DOCS_2023 = ["a", "b", "c", "d"]
DOCS_2024 = ["e", "f"]
DOCS_2025 = ["g", "h", "i"]


def case(doc, article, text):
    return Case(doc, date(2023, 1, 1), "P", "trộm", article, 12, text)


def write_rows(path, docs):
    """Invented rows; "i" has an offence no earlier case has."""
    years = {doc: 2023 for doc in DOCS_2023}
    years.update({doc: 2024 for doc in DOCS_2024})
    years.update({doc: 2025 for doc in DOCS_2025})
    rows = [
        {
            "doc_name": doc,
            "issued_date": f"{years[doc]}-03-01",
            "province": "P",
            "offense": "other" if doc == "i" else "trộm",
            "article": "BLHS2015:173.1",
            "months": 6 + 3 * index,
            "text": "a b " * (index + 1),
            "reviewed": False,
        }
        for index, doc in enumerate(docs)
    ]
    path.write_text(
        "\n".join(json.dumps(row, ensure_ascii=False) for row in rows),
        encoding="utf-8",
    )
    return path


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


def train(tmp_path, tiny_model, *flags):
    rows = write_rows(tmp_path / "rows.jsonl", DOCS_2023 + DOCS_2024 + DOCS_2025)
    output = tmp_path / "run"
    main(
        [
            "train",
            str(rows),
            "--output-dir",
            str(output),
            "--model",
            str(tiny_model),
            "--word-segmented",
            *flags,
        ]
    )
    return rows, output


def read(output):
    metrics = json.loads((output / "metrics.json").read_text(encoding="utf-8"))
    residuals = [
        json.loads(line)
        for line in (output / "residuals.jsonl").read_text("utf-8").splitlines()
    ]
    return metrics, residuals


def test_model_input_names_offence_and_clause():
    assert (
        model_input(case("a", "BLHS2015:249.1", "x")) == "Tội trộm. Điều 249 khoản 1. x"
    )
    assert model_input(case("a", "BLHS2015:249", "x")) == "Tội trộm. Điều 249. x"


def test_train_never_fits_on_the_period_it_scores(tmp_path, tiny_model, monkeypatch):
    calls = []
    original = finetune_sentencing.fit

    def spy(rows, *args, **kwargs):
        calls.append([row.doc_name for row in rows])
        return original(rows, *args, **kwargs)

    monkeypatch.setattr(finetune_sentencing, "fit", spy)
    _, output = train(tmp_path, tiny_model)
    metrics, residuals = read(output)
    settings = json.loads((output / "model/settings.json").read_text("utf-8"))

    assert calls == [DOCS_2023, DOCS_2023 + DOCS_2024]
    assert [row["doc_name"] for row in residuals] == DOCS_2025
    assert set(residuals[0]["predictions"]) == {"median", "phobert_finetuned"}
    scores = metrics["epoch_validation_scores"]
    assert 3 <= len(scores) <= 12
    assert metrics["selected_epoch"] == scores.index(min(scores)) + 1
    assert metrics["validation"]["defendants"] == 2
    assert metrics["validation"]["selection_score"] == pytest.approx(min(scores))
    assert metrics["validation"]["by_offense"]["trộm"]["test_defendants"] == 2
    assert settings["facts"] is None
    assert settings["trained_before"] == "2025-01-01"
    assert settings["epochs"] == metrics["selected_epoch"]
    assert metrics["labels"] == "unreviewed"
    assert metrics["train_defendants"] == 6 and metrics["test_defendants"] == 3
    assert set(metrics["by_year"]) == {"2025"}
    interval = metrics["mae_differences"]["phobert_finetuned_minus_median"]["ci95"]
    assert metrics["beats_median"] == (interval[1] < 0)
    unseen = residuals[2]
    assert unseen["predictions"]["median"] == settings["fallback"]


def test_a_saved_model_scores_the_same_after_reload(tmp_path, tiny_model):
    rows, output = train(tmp_path, tiny_model)
    again = tmp_path / "again"
    main(
        [
            "evaluate",
            str(output / "model"),
            str(rows),
            "--output-dir",
            str(again),
            "--word-segmented",
        ]
    )
    _, first = read(output)
    metrics, second = read(again)
    assert [row["doc_name"] for row in second] == DOCS_2025
    for before, after in zip(first, second, strict=True):
        assert after["predictions"] == pytest.approx(before["predictions"], abs=1e-5)
    assert metrics["trained_before"] == "2025-01-01"
    assert metrics["training_labels"] == "unreviewed"
    assert metrics["test_defendants"] == 3


def test_evaluate_without_a_later_case_fails_clearly(tmp_path, tiny_model, capsys):
    _, output = train(tmp_path, tiny_model)
    older = write_rows(tmp_path / "older.jsonl", DOCS_2023)
    with pytest.raises(SystemExit):
        main(
            [
                "evaluate",
                str(output / "model"),
                str(older),
                "--output-dir",
                str(tmp_path / "none"),
                "--word-segmented",
            ]
        )
    assert "2025-01-01" in capsys.readouterr().err


def test_existing_results_are_not_overwritten(tmp_path, tiny_model):
    output = tmp_path / "run"
    output.mkdir()
    (output / "metrics.json").write_text("kept", encoding="utf-8")
    with pytest.raises(SystemExit):
        train(tmp_path, tiny_model)
    assert (output / "metrics.json").read_text(encoding="utf-8") == "kept"


@pytest.mark.parametrize(
    "device, supported, reduced",
    [("cpu", True, False), ("cuda", False, False), ("cuda", True, True)],
)
def test_bfloat16_is_used_only_where_the_gpu_supports_it(
    monkeypatch, device, supported, reduced
):
    import torch

    monkeypatch.setattr(torch.cuda, "is_bf16_supported", lambda: supported)
    precision = finetune_sentencing._precision(device)
    assert isinstance(precision, torch.autocast) is reduced


def evaluate_again(tmp_path, rows, output):
    again = tmp_path / "again"
    main(
        [
            "evaluate",
            str(output / "model"),
            str(rows),
            "--output-dir",
            str(again),
            "--word-segmented",
        ]
    )
    return read(again)[1]


def predictions(residuals):
    return [row["predictions"]["phobert_finetuned"] for row in residuals]


def test_training_stops_after_two_epochs_without_improvement(
    tmp_path, tiny_model, monkeypatch
):
    scores = iter([5, 4, 4.5, 4.6, 3])
    monkeypatch.setattr(
        finetune_sentencing, "selection_score", lambda *args: next(scores)
    )
    _, output = train(tmp_path, tiny_model)
    metrics, _ = read(output)
    assert metrics["epoch_validation_scores"] == [5, 4, 4.5, 4.6]
    assert metrics["selected_epoch"] == 2
    assert metrics["settings"]["epochs"] == 2


def test_a_model_with_facts_scores_the_same_after_reload(tmp_path, tiny_model):
    rows, output = train(tmp_path, tiny_model, "--facts")
    settings = json.loads((output / "model/settings.json").read_text("utf-8"))
    assert settings["facts"]["names"] == list(FEATURE_NAMES)
    assert len(settings["facts"]["mean"]) == len(FEATURE_NAMES)
    assert min(settings["facts"]["std"]) > 0
    assert (output / "model/facts.pt").exists()
    _, first = read(output)
    again = evaluate_again(tmp_path, rows, output)
    assert predictions(again) == pytest.approx(predictions(first), abs=1e-5)


def test_facts_reach_the_prediction(tmp_path, tiny_model, monkeypatch):
    rows, output = train(tmp_path, tiny_model, "--facts")
    _, first = read(output)
    monkeypatch.setattr(
        finetune_sentencing,
        "feature_vector",
        lambda text: [100.0] * len(FEATURE_NAMES),
    )
    changed = evaluate_again(tmp_path, rows, output)
    assert predictions(changed) != pytest.approx(predictions(first), abs=1e-5)


def test_a_model_saved_without_facts_settings_still_loads(tmp_path, tiny_model):
    rows, output = train(tmp_path, tiny_model)
    _, first = read(output)
    path = output / "model/settings.json"
    settings = json.loads(path.read_text("utf-8"))
    del settings["facts"]
    path.write_text(json.dumps(settings, ensure_ascii=False), encoding="utf-8")
    again = evaluate_again(tmp_path, rows, output)
    assert predictions(again) == pytest.approx(predictions(first), abs=1e-5)
