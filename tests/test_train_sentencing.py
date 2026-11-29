from datetime import date
import json
from types import SimpleNamespace

import numpy as np
import pytest

from scripts.train_sentencing import (
    Case,
    apply_medians,
    chunk_ids,
    error_metrics,
    evaluate,
    fit_medians,
    judgment_interval,
    structured_features,
    temporal_split,
    word_segmenter,
)


def case(doc, year, months, offense="A", article="1"):
    return Case(doc, date(year, 1, 1), "P", offense, article, months, "Nội dung")


def test_temporal_split_preserves_cases():
    rows = [
        case("d", 2025, 14),
        case("a", 2023, 6),
        case("a", 2023, 10),
        case("b", 2024, 12),
    ]
    train, test = temporal_split(rows, date(2025, 1, 1))
    assert [row.doc_name for row in train] == ["a", "a", "b"]
    assert [row.doc_name for row in test] == ["d"]


def test_reject_case_with_inconsistent_date():
    with pytest.raises(ValueError, match="inconsistent"):
        temporal_split([case("a", 2023, 6), case("a", 2025, 10)], date(2025, 1, 1))


def test_median_uses_train_only_and_falls_back_for_unseen_offense():
    train = [case("a", 2023, 6), case("b", 2023, 10), case("c", 2024, 20, "B")]
    test = [case("d", 2025, 15), case("e", 2025, 12, "C")]
    metrics, residuals = evaluate(train, test, median_only=True)
    assert metrics["median"]["mae_months"] == 4.5
    assert [row["predicted_months"] for row in residuals] == [8.0, 10.0]
    assert [row["residual_months"] for row in residuals] == [7.0, 2.0]


def test_structured_features_exclude_province_and_use_train_categories():
    train = [case("a", 2023, 6)]
    test = [
        Case("b", date(2025, 1, 1), "Q", "A", "1", 10, "Other text"),
        case("c", 2025, 14, "Unseen", "9"),
    ]
    train_x, test_x, vocab = structured_features(train, test)
    np.testing.assert_array_equal(train_x[0], test_x[0])
    assert np.isnan(test_x[1, :2]).all()
    assert vocab == {"offense": {"A": 0}, "article": {"1": 0}}


def test_hybrid_uses_same_fold_and_keeps_text_out_of_residuals(monkeypatch):
    from scripts import train_sentencing

    train = [case("a", 2023, 6), case("b", 2024, 8)]
    test = [case("c", 2025, 14)]
    shapes = []

    def predict(train_x, test_x, labels, model_path):
        shapes.append((train_x.shape, test_x.shape))
        np.testing.assert_array_equal(labels, [6, 8])
        return np.array([7])

    monkeypatch.setattr(train_sentencing, "lightgbm_predictions", predict)
    metrics, residuals = evaluate(
        train,
        test,
        embeddings=np.ones((3, 2)),
    )
    assert shapes == [((2, 4), (1, 4)), ((2, 6), (1, 6))]
    assert metrics["phobert_lightgbm"]["mae_months"] == 7.0
    assert residuals[0]["model"] == "phobert_lightgbm"
    assert "text" not in residuals[0]


def test_cli_validation_refits_before_test_and_embeds_once(tmp_path, monkeypatch):
    import json

    from scripts import train_sentencing

    path = tmp_path / "defendants.jsonl"
    path.write_text(
        "\n".join(
            json.dumps(
                {
                    "doc_name": key,
                    "issued_date": f"{year}-01-01",
                    "province": "P",
                    "offense": "A",
                    "article": "1",
                    "months": months,
                    "text": key,
                }
            )
            for key, year, months in [
                ("test", 2025, 20),
                ("train", 2023, 6),
                ("validation", 2024, 14),
            ]
        ),
        encoding="utf-8",
    )
    encoded, fits = [], []

    def encode(texts, segment, model, revision, *_):
        assert model == "vinai/phobert-base-v2"
        assert revision == "86cd7fd4c148980922ac11a2cf5e257f2ba639e1"
        encoded.append(texts)
        return np.arange(len(texts)).reshape(-1, 1)

    def predict(train_x, test_x, labels, model_path):
        fits.append((labels.tolist(), model_path is not None))
        return np.full(len(test_x), np.mean(labels))

    monkeypatch.setattr(train_sentencing, "phobert_embeddings", encode)
    monkeypatch.setattr(train_sentencing, "lightgbm_predictions", predict)
    train_sentencing.main(
        [
            str(path),
            "--output-dir",
            str(tmp_path),
            "--validation-start",
            "2024-01-01",
            "--test-start",
            "2025-01-01",
            "--word-segmented",
        ]
    )
    summary = json.loads((tmp_path / "metrics.json").read_text(encoding="utf-8"))
    assert encoded == [["train", "validation", "test"]]
    assert summary["phobert"]["revision"] == "86cd7fd4c148980922ac11a2cf5e257f2ba639e1"
    assert fits == [([6], False), ([6], False), ([6, 14], True), ([6, 14], True)]
    assert summary["validation"]["metrics"]["median"]["mae_months"] == 8.0
    assert summary["metrics"]["median"]["mae_months"] == 10.0
    assert summary["validation"]["train_judgments"] == 1
    assert summary["validation"]["validation_judgments"] == 1
    residuals = [
        json.loads(line)
        for line in (tmp_path / "residuals.jsonl").read_text().splitlines()
    ]
    assert [row["doc_name"] for row in residuals] == ["test"]


@pytest.mark.parametrize("months", [True, "12"])
def test_load_cases_rejects_non_numeric_months(tmp_path, months):
    import json

    from scripts.train_sentencing import load_cases

    path = tmp_path / "defendant.jsonl"
    path.write_text(
        json.dumps(
            {
                "doc_name": "a",
                "issued_date": "2024-01-01",
                "province": "P",
                "offense": "A",
                "article": "1",
                "months": months,
                "text": "Nội dung",
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="invalid defendant record"):
        load_cases(path)


def test_lightgbm_clips_negative_predictions(monkeypatch):
    import sys

    from scripts.train_sentencing import lightgbm_predictions

    booster = SimpleNamespace(predict=lambda _: np.array([-0.5, 2.5]))
    model = SimpleNamespace(fit=lambda *args, **kwargs: None, booster_=booster)
    monkeypatch.setitem(
        sys.modules, "lightgbm", SimpleNamespace(LGBMRegressor=lambda **_: model)
    )
    np.testing.assert_array_equal(lightgbm_predictions(None, None, [3, 6]), [0.0, 2.5])


def test_load_and_residuals_preserve_defendant_id(tmp_path):
    import json

    from scripts.train_sentencing import load_cases

    path = tmp_path / "defendants.jsonl"
    fields = {
        "doc_name": "d",
        "issued_date": "2025-01-01",
        "province": "P",
        "offense": "A",
        "article": "1",
        "months": 12,
        "text": "Nội dung",
    }
    path.write_text(
        "\n".join(
            json.dumps(dict(fields, defendant_id=identity)) for identity in ("1", "2")
        ),
        encoding="utf-8",
    )
    _, residuals = evaluate([case("a", 2024, 10)], load_cases(path), median_only=True)
    assert [row["defendant_id"] for row in residuals] == ["1", "2"]


def write_rows(path, rows):
    """Write curated rows from (doc, year, months, reviewed) tuples."""
    path.write_text(
        "\n".join(
            json.dumps(
                {
                    "doc_name": doc,
                    "issued_date": f"{year}-01-01",
                    "province": f"P-{doc}",
                    "offense": "A",
                    "article": "1",
                    "months": months,
                    "text": doc,
                    "reviewed": reviewed,
                }
            )
            for doc, year, months, reviewed in rows
        ),
        encoding="utf-8",
    )


def test_rolling_years_train_only_on_earlier_judgments(tmp_path, monkeypatch):
    from scripts import train_sentencing

    path = tmp_path / "defendants.jsonl"
    write_rows(
        path,
        [
            ("c", 2019, 20, True),
            ("a", 2018, 6, True),
            ("b", 2019, 14, True),
            ("d", 2021, 30, False),
        ],
    )
    encoded, fits = [], []

    def encode(texts, *_):
        encoded.append(texts)
        return np.arange(len(texts)).reshape(-1, 1)

    def predict(train_x, test_x, labels, model_path):
        assert model_path is None
        # The text column holds the row's position, so rows must stay aligned.
        if train_x.shape[1] == 5:
            assert train_x[:, -1].tolist() == list(range(len(labels)))
            assert test_x[0, -1] == len(labels)
        fits.append(labels.tolist())
        return np.full(len(test_x), np.mean(labels))

    monkeypatch.setattr(train_sentencing, "phobert_embeddings", encode)
    monkeypatch.setattr(train_sentencing, "lightgbm_predictions", predict)
    train_sentencing.main(
        [
            str(path),
            "--output-dir",
            str(tmp_path),
            "--first-test-year",
            "2019",
            "--word-segmented",
        ]
    )
    summary = json.loads((tmp_path / "metrics.json").read_text(encoding="utf-8"))
    residuals = [
        json.loads(line)
        for line in (tmp_path / "residuals.jsonl").read_text().splitlines()
    ]
    assert encoded == [["a", "c", "b", "d"]]
    assert fits[::2] == [[6], [6, 20, 14]]
    assert [item["year"] for item in summary["years"]] == [2019, 2021]
    assert summary["years"][1]["train_defendants"] == 3
    assert [row["doc_name"] for row in residuals] == ["c", "b", "d"]
    assert [row["reviewed"] for row in residuals] == [True, True, False]
    assert set(residuals[0]["predictions"]) == {
        "median",
        "structured_lightgbm",
        "phobert_lightgbm",
    }
    assert summary["labels"] == "unreviewed"
    assert summary["first_test_year"] == 2019
    assert summary["metrics"]["median"]["mae_months"] == pytest.approx(
        (14 + 8 + 16) / 3
    )
    assert summary["by_offense"]["A"]["test_defendants"] == 3
    assert set(summary["mae_differences"]) == {
        "structured_lightgbm_minus_median",
        "phobert_lightgbm_minus_median",
        "phobert_lightgbm_minus_structured_lightgbm",
    }
    # Errors: median 14, 8, 16; structured 14, 8, 50 / 3.
    difference = summary["mae_differences"]["structured_lightgbm_minus_median"]
    assert difference["mae_difference_months"] == pytest.approx((50 / 3 - 16) / 3)
    assert len(difference["ci95"]) == 2
    saved = np.load(tmp_path / "embeddings.npz")
    assert saved["doc_names"].tolist() == ["a", "c", "b", "d"]
    assert saved["provinces"].tolist() == ["P-a", "P-c", "P-b", "P-d"]
    assert saved["issued_dates"][0] == "2018-01-01"
    assert saved["vectors"].shape == (4, 1)
    assert not list(tmp_path.glob("*.txt"))


@pytest.mark.parametrize(
    "flags, message",
    [
        (["--first-test-year", "2019"], "before 2019"),
        (["--first-test-year", "2030"], "2030"),
        (
            ["--first-test-year", "2019", "--validation-start", "2018-01-01"],
            "--validation-start",
        ),
        ([], "--first-test-year"),
    ],
)
def test_unusable_test_periods_fail_with_a_message(tmp_path, capsys, flags, message):
    from scripts import train_sentencing

    path = tmp_path / "defendants.jsonl"
    write_rows(path, [("a", 2019, 6, True), ("b", 2020, 8, True)])
    with pytest.raises(SystemExit):
        train_sentencing.main(
            [str(path), "--output-dir", str(tmp_path), "--median-only", *flags]
        )
    assert message in capsys.readouterr().err


@pytest.mark.parametrize(
    "flags, labels",
    [([True, True, True], "reviewed"), ([True, False, True], "unreviewed")],
)
def test_labels_are_reviewed_only_when_every_row_is(tmp_path, flags, labels):
    from scripts import train_sentencing

    path = tmp_path / "defendants.jsonl"
    write_rows(path, list(zip("abc", (2018, 2019, 2020), (6, 8, 10), flags)))
    train_sentencing.main(
        [
            str(path),
            "--output-dir",
            str(tmp_path),
            "--median-only",
            "--test-start",
            "2020-01-01",
        ]
    )
    summary = json.loads((tmp_path / "metrics.json").read_text(encoding="utf-8"))
    assert summary["labels"] == labels
    assert summary["mae_differences"] == {}


def test_judgment_interval_resamples_whole_judgments():
    mean, interval = judgment_interval(
        ["a", "a", "b"], np.array([1.0, 1.0, 4.0]), draws=500
    )
    assert mean == 2.0 and interval == [1.0, 4.0]
    assert judgment_interval(["a", "a"], np.array([1.0, 3.0])) == (2.0, None)


def test_load_cases_rejects_non_boolean_reviewed(tmp_path):
    from scripts.train_sentencing import load_cases

    path = tmp_path / "defendants.jsonl"
    write_rows(path, [("a", 2019, 6, "yes")])
    with pytest.raises(ValueError, match="invalid defendant record"):
        load_cases(path)


def test_rolling_metrics_break_errors_down_by_offense_and_article(tmp_path):
    from scripts import train_sentencing

    path = tmp_path / "defendants.jsonl"
    write_rows(
        path,
        [
            ("a", 2018, 6, False),
            ("b", 2019, 14, False),
            ("c", 2019, 20, False),
            ("d", 2020, 30, False),
        ],
    )
    train_sentencing.main(
        [
            str(path),
            "--output-dir",
            str(tmp_path),
            "--median-only",
            "--first-test-year",
            "2019",
        ]
    )
    summary = json.loads((tmp_path / "metrics.json").read_text(encoding="utf-8"))
    for group in (summary["by_offense"]["A"], summary["by_article"]["1"]):
        assert group["test_defendants"] == 3
        assert group["mae_differences"] == {}
        assert group["median_actual_months_by_year"] == {"2019": 17, "2020": 30}
        assert "median" in group["metrics"]


def test_error_metrics_report_fit_and_closeness():
    rows = [
        {"actual_months": actual, "predictions": {"m": predicted}}
        for actual, predicted in ((10, 10), (20, 24), (30, 50))
    ]
    result = error_metrics(rows)["m"]
    assert result["r2"] == pytest.approx(1 - 416 / 200)
    assert result["within_3_months"] == pytest.approx(1 / 3)
    assert result["within_12_months"] == pytest.approx(2 / 3)
    same = [{"actual_months": 5, "predictions": {"m": 6}}] * 2
    assert error_metrics(same)["m"]["r2"] is None


def test_medians_fall_back_for_an_unseen_group():
    medians, fallback = fit_medians(
        [case("a", 2023, 6), case("b", 2023, 10), case("c", 2023, 30, "B")]
    )
    unseen = [case("d", 2025, 1), case("e", 2025, 1, "C")]
    assert apply_medians(medians, fallback, unseen).tolist() == [8, 10]


def test_chunk_ids_are_spread_over_a_long_text():
    tokenizer = SimpleNamespace(
        encode=lambda text, **_: list(range(len(text.split()))),
        num_special_tokens_to_add=lambda pair: 2,
        build_inputs_with_special_tokens=lambda ids: [-1, *ids, -2],
    )
    chunks = chunk_ids(tokenizer, "w " * 1000, 2)
    assert [len(chunk) for chunk in chunks] == [256, 1000 - 3 * 254 + 2]
    assert chunks[0][1] == 0 and chunks[-1][-2] == 999
    with pytest.raises(ValueError, match="empty"):
        chunk_ids(tokenizer, "", 2)


def test_word_segmenter_leaves_presegmented_text_alone():
    assert word_segmenter(None)("a b") == "a b"
