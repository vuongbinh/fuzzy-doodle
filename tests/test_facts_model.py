import json

import numpy as np
import pytest

from scripts import facts_model
from scripts.train_sentencing import lightgbm_predictions, selection_score
from src.sentencing_features import FEATURE_NAMES

# doc, year, offence, months, text
ROWS = [
    ("a", 2023, "theft", 10, "xe 2 triệu đồng"),
    ("b", 2023, "theft", 14, "không có gì"),
    ("c", 2023, "drugs", 30, "1 gam"),
    ("d", 2024, "theft", 20, "có 01 tiền án"),
    ("e", 2024, "drugs", 40, "2 gam"),
    ("f", 2024, "drugs", 20, "3 gam"),
    ("g", 2025, "theft", 50, "4 triệu đồng"),
]


def write(path, rows):
    path.write_text(
        "\n".join(
            json.dumps(
                {
                    "doc_name": doc,
                    "issued_date": f"{year}-03-01",
                    "province": "P",
                    "offense": offense,
                    "article": offense,
                    "months": months,
                    "text": text,
                },
                ensure_ascii=False,
            )
            for doc, year, offense, months, text in rows
        ),
        encoding="utf-8",
    )
    return path


@pytest.fixture
def fits(monkeypatch):
    """Record each fit; predict -1000 for the first case and +1 for the rest."""
    calls = []

    def predict(train_x, test_x, labels, model_path=None, floor=0):
        calls.append(
            {"labels": labels.tolist(), "width": train_x.shape[1], "floor": floor}
        )
        output = np.ones(len(test_x))
        output[0] = -1000
        return output

    monkeypatch.setattr(facts_model, "lightgbm_predictions", predict)
    return calls


def run(tmp_path, *extra):
    output = tmp_path / "out"
    facts_model.main(
        [str(write(tmp_path / "rows.jsonl", ROWS)), "--output-dir", str(output), *extra]
    )
    metrics = json.loads((output / "metrics.json").read_text("utf-8"))
    return output, metrics


def lines(path):
    return [json.loads(line) for line in path.read_text("utf-8").splitlines()]


def test_fits_learn_the_distance_from_the_median_of_earlier_cases(tmp_path, fits):
    output, metrics = run(tmp_path)
    # Medians before 2024: theft 12, drugs 30. Before 2025: theft 14, drugs 30.
    assert fits[0]["labels"] == [-2, 2, 0]
    assert fits[1]["labels"] == [-4, 0, 0, 6, 10, -10]
    assert all(call["floor"] is None for call in fits)
    assert fits[0]["width"] == 4 + len(FEATURE_NAMES)
    (row,) = lines(output / "residuals.jsonl")
    assert row["doc_name"] == "g"
    assert row["predictions"] == {"median": 14, "facts_lightgbm": 0}
    assert metrics["labels"] == "unreviewed"


def test_validation_score_averages_the_two_offences(tmp_path, fits):
    _, metrics = run(tmp_path)
    # 2024: d predicted 0 (error 20); e 31 (error 9); f 31 (error 11).
    assert metrics["validation"]["selection_score"] == pytest.approx((20 + 10) / 2)
    assert metrics["validation"]["by_offense"]["drugs"]["test_defendants"] == 2


def test_coverage_counts_what_was_found(tmp_path, fits):
    _, metrics = run(tmp_path)
    assert metrics["coverage"]["drugs"] == {
        "weight": 1.0,
        "money": 0.0,
        "prior_conviction": 0.0,
    }
    assert metrics["coverage"]["theft"] == {
        "weight": 0.0,
        "money": 0.5,
        "prior_conviction": 0.25,
    }


def test_another_file_is_scored_without_reaching_a_fit(tmp_path, fits):
    other = write(
        tmp_path / "locked.jsonl",
        [("x", 2024, "theft", 99, "t"), ("y", 2025, "theft", 99, "t")],
    )
    output, _ = run(tmp_path, "--score", str(other))
    assert [row["doc_name"] for row in lines(output / "score-residuals.jsonl")] == ["y"]
    assert len(fits) == 3
    assert fits[2]["labels"] == fits[1]["labels"]


def test_selection_score_is_the_mean_of_offence_errors():
    rows = [
        {"offense": offense, "actual_months": 10, "predictions": {"m": predicted}}
        for offense, predicted in (("a", 12), ("a", 14), ("b", 20))
    ]
    assert selection_score(rows, "m") == pytest.approx((3 + 10) / 2)


def test_lightgbm_can_leave_predictions_unclipped(monkeypatch):
    import sys
    from types import SimpleNamespace

    booster = SimpleNamespace(predict=lambda _: np.array([-0.5, 2.5]))
    model = SimpleNamespace(fit=lambda *args, **kwargs: None, booster_=booster)
    monkeypatch.setitem(
        sys.modules, "lightgbm", SimpleNamespace(LGBMRegressor=lambda **_: model)
    )
    result = lightgbm_predictions(None, None, [3, 6], floor=None)
    np.testing.assert_array_equal(result, [-0.5, 2.5])
