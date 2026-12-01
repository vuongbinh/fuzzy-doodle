import json
from dataclasses import replace
from datetime import date

import numpy as np
import pytest

from scripts import hybrid_sentencing as hybrid
from scripts.hybrid_cases import file_sha256, fold_of, read_cases, split_cases
from scripts.train_sentencing import Case
from src.sentencing_features import FEATURE_NAMES


BASE = Case(
    "a",
    date(2020, 1, 1),
    "P",
    "trộm",
    "BLHS2015:173.1",
    12.0,
    "a",
    defendant_id="1",
    group="theft",
)


def make_inputs(tmp_path):
    """Invented rows whose text estimate is exactly right."""
    years = [2023] * 150 + [2024] * 30 + [2025] * 40 + [2026] * 10
    rows = [
        {
            "doc_name": f"d{i}",
            "defendant_id": "1",
            "issued_date": f"{year}-03-01",
            "province": "P" if i % 2 else "unknown",
            "group": "theft",
            "offense": "trộm",
            "article": "BLHS2015:173.1",
            "months": 6 + 6 * (i % 10),
            # A money fact that varies, so the table model has something to split on.
            "text": f"t{i} {i % 3 + 1}.000.000 đồng",
        }
        for i, year in enumerate(years)
    ]
    path = tmp_path / "rows.jsonl"
    path.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows), "utf-8")
    train = rows[:150]
    jobs = {"main": ({"stage": "main", "selected_epoch": 4}, rows[150:])}
    for fold in range(3):
        held = [r for r in train if fold_of(r["doc_name"]) == fold]
        jobs[f"copy{fold}"] = ({"stage": "copy", "fold": fold, "epochs": 4}, held)
    folders = []
    for name, (metrics, held) in jobs.items():
        folder = tmp_path / name
        folder.mkdir()
        metrics |= {"input_sha256": file_sha256(path), "model": "m", "revision": "r"}
        (folder / "metrics.json").write_text(json.dumps(metrics), "utf-8")
        lines = [
            {
                "doc_name": r["doc_name"],
                "defendant_id": "1",
                "estimate": r["months"],
            }
            for r in held
        ]
        (folder / "estimates.jsonl").write_text(
            "".join(json.dumps(line) + "\n" for line in lines), "utf-8"
        )
        folders.append(folder)
    return path, folders


def load(path, folders):
    parts = split_cases(read_cases(path))
    return hybrid.read_estimates(folders, *parts, file_sha256(path))


def score(path, folders, output):
    hybrid.main(
        [str(path), "--estimates", *map(str, folders), "--output-dir", str(output)]
    )


def test_features_ignore_everything_known_only_after_trial():
    other = replace(
        BASE,
        doc_name="b",
        issued_date=date(2025, 1, 1),
        province="Q",
        months=99.0,
        defendant_id="2",
    )
    categories = hybrid.categories_from([BASE, other])
    plain = hybrid.build_matrix([BASE, other], categories)
    placed = hybrid.build_matrix([BASE, other], categories, province=True)
    np.testing.assert_array_equal(plain[0], plain[1])
    assert placed[0][-1] != placed[1][-1]
    assert hybrid.feature_names(True, True) == [
        "group",
        "offence",
        "article",
        "clause",
        *FEATURE_NAMES,
        "text_estimate",
        "province",
    ]
    assert plain.shape[1] == len(hybrid.feature_names(False, False))


def test_a_value_unseen_in_training_is_missing_not_an_error():
    categories = hybrid.categories_from([BASE])
    new = replace(BASE, offense="khác", article="BLHS2015:321.2", group="gambling")
    row = hybrid.build_matrix([new], categories)[0]
    assert np.isnan(row[:4]).all()


def test_good_estimate_files_give_one_estimate_for_every_defendant(tmp_path):
    estimates = load(*make_inputs(tmp_path))
    assert len(estimates) == 230
    assert estimates["d0", "1"] == 6


def edit_lines(folder, change):
    path = folder / "estimates.jsonl"
    path.write_text("".join(change(path.read_text("utf-8").splitlines(True))), "utf-8")


@pytest.mark.parametrize("damage", ["missing", "repeated", "wrong copy", "no number"])
def test_wrong_estimate_files_stop_the_run(tmp_path, damage):
    path, folders = make_inputs(tmp_path)
    first = (folders[1] / "estimates.jsonl").read_text("utf-8").splitlines(True)[0]
    if damage == "missing":
        edit_lines(folders[1], lambda lines: lines[1:])
    elif damage == "repeated":
        edit_lines(folders[1], lambda lines: [*lines, lines[0]])
    elif damage == "wrong copy":
        edit_lines(folders[1], lambda lines: lines[1:])
        edit_lines(folders[2], lambda lines: [*lines, first])
    else:
        broken = {**json.loads(first), "estimate": float("nan")}
        edit_lines(folders[1], lambda lines: [json.dumps(broken) + "\n", *lines[1:]])
    with pytest.raises(ValueError, match="estimate"):
        load(path, folders)


@pytest.mark.parametrize(
    "key, value",
    [("input_sha256", "other"), ("epochs", 5), ("fold", 1), ("revision", "other")],
)
def test_jobs_that_do_not_belong_together_are_refused(tmp_path, key, value):
    path, folders = make_inputs(tmp_path)
    metrics = json.loads((folders[1] / "metrics.json").read_text("utf-8"))
    (folders[1] / "metrics.json").write_text(
        json.dumps({**metrics, key: value}), "utf-8"
    )
    with pytest.raises(ValueError):
        load(path, folders)


def test_a_model_wins_only_when_the_whole_interval_agrees():
    def difference(low, high):
        return {"mae_difference_months": (low + high) / 2, "ci95": [low, high]}

    result = hybrid.verdicts(
        {
            "hybrid_minus_median": difference(-2, -1),
            "hybrid_minus_lightgbm": difference(-1, 0.1),
            "hybrid_minus_phobert": difference(0.5, 1),
            "hybrid_minus_hybrid_province": difference(0.2, 0.4),
        }
    )
    assert result == {
        "hybrid_beats_median": True,
        "hybrid_beats_lightgbm": False,
        "hybrid_beats_phobert": False,
        "province_helps": True,
    }


def test_scoring_writes_models_predictions_and_a_report(tmp_path):
    lightgbm = pytest.importorskip("lightgbm")
    path, folders = make_inputs(tmp_path)
    output = tmp_path / "scored"
    score(path, folders, output)
    metrics = json.loads((output / "metrics.json").read_text("utf-8"))
    report = metrics["2025"]
    assert report["defendants"] == 40 and metrics["2026"]["defendants"] == 10
    assert metrics["2024"]["defendants"] == 30
    assert metrics["train_defendants"] == 150
    assert metrics["removed_repeated_texts"] == 0
    errors = {name: m["mae_months"] for name, m in report["metrics"].items()}
    assert list(errors) == [
        "median",
        "lightgbm",
        "phobert",
        "hybrid_province",
        "hybrid",
    ]
    assert errors["phobert"] == 0 and errors["hybrid"] < errors["lightgbm"]
    assert set(report["by_group"]) == {"theft"}
    assert set(report["by_article"]) == {"BLHS2015:173.1"}
    assert metrics["2026"]["by_article"] == {}
    assert metrics["known_province_2025"]["defendants"] == 20
    assert set(metrics["verdicts"]) == {
        "hybrid_beats_median",
        "hybrid_beats_lightgbm",
        "hybrid_beats_phobert",
        "province_helps",
    }
    assert "province" in metrics["shap"]["hybrid_province"]["theft"]
    assert "province" not in metrics["shap"]["hybrid"]["all"]
    predictions = (output / "predictions.jsonl").read_text("utf-8").splitlines()
    assert len(predictions) == 80 and "text" not in json.loads(predictions[0])
    estimates = (output / "estimates.jsonl").read_text("utf-8").splitlines()
    assert len(estimates) == 230

    features = json.loads((output / "features.json").read_text("utf-8"))
    booster = lightgbm.Booster(model_file=str(output / "hybrid.txt"))
    names = hybrid.feature_names(True, False)
    vector = hybrid.build_matrix([BASE], features["categories"], [12.0])[0]
    explained = hybrid.explain(booster, names, vector)
    total = explained["base"] + sum(explained["contributions"].values())
    assert total == pytest.approx(booster.predict(vector[None])[0])

    with pytest.raises(SystemExit):
        score(path, folders, output)


def test_scoring_never_writes_into_a_folder_that_holds_files(tmp_path, capsys):
    path, folders = make_inputs(tmp_path)
    output = tmp_path / "taken"
    output.mkdir()
    (output / "estimates.jsonl").write_text("kept", "utf-8")
    with pytest.raises(SystemExit):
        score(path, folders, output)
    assert [item.name for item in output.iterdir()] == ["estimates.jsonl"]
    assert (output / "estimates.jsonl").read_text("utf-8") == "kept"
    assert "not empty" in capsys.readouterr().err
