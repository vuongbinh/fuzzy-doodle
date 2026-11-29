import json

import numpy as np
import pytest

from scripts.check_province_leak import check, main


def separable():
    """Three judgments per province and year; the first dimension gives the province."""
    vectors, doc_names, provinces, issued_dates = [], [], [], []
    for year in (2018, 2019, 2020):
        for province, side in (("North", 1.0), ("South", -1.0)):
            for index in range(3):
                vectors.append([side * (1 + index / 10), index])
                doc_names.append(f"{province}-{year}-{index}")
                provinces.append(province)
                issued_dates.append(f"{year}-01-01")
    return np.array(vectors), doc_names, provinces, issued_dates


def test_text_that_reveals_the_province_beats_the_majority_guess():
    result = check(*separable(), first_test_year=2019)
    assert result["test_defendants"] == 12
    assert result["accuracy"] == 1.0
    assert result["majority_accuracy"] == 0.5
    assert result["accuracy_gain"] == 0.5
    assert result["accuracy_gain_ci95"][0] > 0
    assert [item["year"] for item in result["years"]] == [2019, 2020]
    assert result["years"][0]["test_defendants"] == 6


def test_a_province_seen_only_later_counts_as_a_wrong_guess():
    result = check(
        np.zeros((5, 2)),
        ["a", "b", "c", "d", "e"],
        ["North", "North", "North", "North", "South"],
        ["2018-01-01", "2018-02-01", "2019-01-01", "2019-02-01", "2019-03-01"],
        first_test_year=2019,
    )
    assert result["accuracy"] == pytest.approx(2 / 3)
    assert result["majority_accuracy"] == pytest.approx(2 / 3)
    assert result["accuracy_gain"] == 0


def test_a_first_year_without_earlier_cases_is_named():
    with pytest.raises(ValueError, match="before 2018"):
        check(*separable(), first_test_year=2018)


def test_cli_reads_saved_embeddings_and_records_label_status(tmp_path):
    vectors, doc_names, provinces, issued_dates = separable()
    saved, output = tmp_path / "embeddings.npz", tmp_path / "out" / "leak.json"
    np.savez(
        saved,
        vectors=vectors,
        doc_names=np.array(doc_names),
        provinces=np.array(provinces),
        issued_dates=np.array(issued_dates),
    )
    main(
        [
            str(saved),
            "--first-test-year",
            "2019",
            "--labels",
            "unreviewed",
            "--output",
            str(output),
        ]
    )
    report = json.loads(output.read_text(encoding="utf-8"))
    assert report["labels"] == "unreviewed"
    assert report["accuracy"] == 1.0
