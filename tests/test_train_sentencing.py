from datetime import date

import numpy as np
import pytest

from scripts.train_sentencing import Case, evaluate, structured_features, temporal_split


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
    from types import SimpleNamespace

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
