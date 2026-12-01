import json

import pytest

from scripts import text_estimates
from scripts.hybrid_cases import fold_of


TRAIN = [f"d{i}" for i in range(12)]
LATER = {"v1": 2024, "v2": 2024, "t1": 2025, "x1": 2026}


def write_rows(path):
    """Invented rows: twelve training judgments and four later ones."""
    rows = [
        {
            "doc_name": doc,
            "defendant_id": "1",
            "issued_date": f"{LATER.get(doc, 2023)}-03-01",
            "province": "P",
            "group": "theft",
            "offense": "trộm",
            "article": "BLHS2015:173.1",
            "months": 6 + 3 * index,
            "text": "a b " * (index + 1),
        }
        for index, doc in enumerate([*TRAIN, *LATER])
    ]
    path.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows), "utf-8")
    return path


def run(tmp_path, tiny_model, stage, *flags):
    output = tmp_path / stage
    text_estimates.main(
        [
            stage,
            str(write_rows(tmp_path / "rows.jsonl")),
            "--output-dir",
            str(output),
            "--model",
            str(tiny_model),
            "--word-segmented",
            *flags,
        ]
    )
    return output


def read(output):
    metrics = json.loads((output / "metrics.json").read_text("utf-8"))
    lines = (output / "estimates.jsonl").read_text("utf-8").splitlines()
    return metrics, [json.loads(line) for line in lines]


@pytest.fixture
def fitted_rows(monkeypatch):
    calls = []
    original = text_estimates.fit

    def spy(rows, *args, **kwargs):
        calls.append([row.doc_name for row in rows])
        return original(rows, *args, **kwargs)

    monkeypatch.setattr(text_estimates, "fit", spy)
    return calls


def test_main_trains_before_2024_and_estimates_only_later_cases(
    tmp_path, tiny_model, fitted_rows
):
    output = run(tmp_path, tiny_model, "main")
    metrics, estimates = read(output)
    assert fitted_rows == [TRAIN]
    assert [row["doc_name"] for row in estimates] == list(LATER)
    # No error of 2025 or any other later year is reported.
    assert set(metrics) == {
        "stage",
        "input_sha256",
        "model",
        "revision",
        "train_defendants",
        "estimated_defendants",
        "labels",
        "selected_epoch",
        "validation_mae_by_epoch",
        "seconds_per_pass",
    }
    assert metrics["train_defendants"] == 12 and metrics["estimated_defendants"] == 4


def test_main_keeps_the_best_pass(tmp_path, tiny_model, monkeypatch):
    scores = iter([5, 4, 4.5, 4.6, 3])
    monkeypatch.setattr(text_estimates, "validation_error", lambda *a: next(scores))
    saved = []
    original = text_estimates.save

    def spy(fitted, folder, settings):
        saved.append(settings["epochs"])
        original(fitted, folder, settings)

    monkeypatch.setattr(text_estimates, "save", spy)
    output = run(tmp_path, tiny_model, "main")
    metrics, _ = read(output)
    assert saved == [1, 2]
    assert metrics["selected_epoch"] == 2
    assert metrics["validation_mae_by_epoch"] == [5, 4, 4.5, 4.6]


def test_a_copy_never_estimates_a_case_it_trained_on(tmp_path, tiny_model, fitted_rows):
    held = fold_of(TRAIN[0])
    output = run(tmp_path, tiny_model, "copy", "--fold", str(held), "--epochs", "2")
    metrics, estimates = read(output)
    assert fitted_rows == [[doc for doc in TRAIN if fold_of(doc) != held]]
    assert [r["doc_name"] for r in estimates] == [
        doc for doc in TRAIN if fold_of(doc) == held
    ]
    assert (metrics["fold"], metrics["epochs"]) == (held, 2)
    assert not (output / "model").exists()


def test_a_run_projected_over_the_limit_stops_after_one_pass(
    tmp_path, tiny_model, capsys
):
    with pytest.raises(SystemExit):
        run(tmp_path, tiny_model, "main", "--hour-limit", "0")
    assert "GPU hours" in capsys.readouterr().err
    assert not (tmp_path / "main/metrics.json").exists()


def test_existing_results_are_not_overwritten(tmp_path, tiny_model):
    (tmp_path / "main").mkdir()
    (tmp_path / "main/metrics.json").write_text("kept", "utf-8")
    with pytest.raises(SystemExit):
        run(tmp_path, tiny_model, "main")
    assert (tmp_path / "main/metrics.json").read_text("utf-8") == "kept"


@pytest.mark.parametrize("left", ["estimates.jsonl", "model"])
def test_a_folder_left_by_a_failed_run_is_not_reused(
    tmp_path, tiny_model, capsys, left
):
    (tmp_path / "main").mkdir()
    (tmp_path / "main" / left).write_text("kept", "utf-8")
    with pytest.raises(SystemExit):
        run(tmp_path, tiny_model, "main")
    assert (tmp_path / "main" / left).read_text("utf-8") == "kept"
    assert "earlier output" in capsys.readouterr().err


def test_the_log_the_colab_machine_opens_first_is_no_obstacle(tmp_path, tiny_model):
    (tmp_path / "copy").mkdir()
    (tmp_path / "copy/train.log").write_text("log", "utf-8")
    output = run(tmp_path, tiny_model, "copy", "--fold", "0", "--epochs", "1")
    assert (output / "metrics.json").exists()
