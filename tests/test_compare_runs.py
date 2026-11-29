import json

import pytest

from scripts.compare_runs import compare, main

THEFT = "trộm cắp tài sản"
DRUGS = "tàng trữ trái phép chất ma túy"


def rows(model, predicted, median=20):
    """Four theft and four drug cases with a true term of 10 months."""
    return [
        {
            "doc_name": f"d{index}",
            "defendant_id": "1",
            "issued_date": "2025-01-01",
            "province": "unknown",
            "offense": THEFT if index < 4 else DRUGS,
            "article": "BLHS2015:173.1",
            "actual_months": 10,
            "predictions": {"median": median, model: value},
            "reviewed": False,
        }
        for index, value in enumerate(predicted)
    ]


CURRENT = rows("phobert_finetuned", [18] * 8, median=99)


def test_success_needs_an_interval_wholly_below_zero():
    final = rows("facts_lightgbm", [11, 12, 11, 12, 11, 12, 11, 12])
    result = compare(CURRENT, final)
    assert result["success"] == {
        "beats_median_theft": True,
        "beats_median_drugs": True,
        "beats_current_overall": True,
    }
    assert result["metrics"]["median"]["mae_months"] == 10
    assert result["metrics"]["current"]["mae_months"] == 8
    assert result["metrics"]["final"]["mae_months"] == 1.5
    assert set(result["by_offense"]) == {THEFT, DRUGS}
    assert result["labels"] == "unreviewed" and result["test_defendants"] == 8


def test_an_interval_that_reaches_zero_is_not_a_success():
    # Theft only ties the median in every case; drugs beat it.
    final = rows("phobert_finetuned", [20, 20, 20, 20, 11, 11, 11, 11])
    success = compare(CURRENT, final)["success"]
    assert success["beats_median_theft"] is False
    assert success["beats_median_drugs"] is True


@pytest.mark.parametrize("change", ["fewer", "other_term", "repeated"])
def test_runs_must_score_the_same_cases(change):
    final = rows("phobert_finetuned", [11] * 8)
    if change == "fewer":
        final = final[:-1]
    elif change == "other_term":
        final[0]["actual_months"] = 11
    else:
        final[1] = dict(final[0])
    with pytest.raises(ValueError, match="same cases"):
        compare(CURRENT, final)


def test_cli_writes_the_verdict_once(tmp_path):
    paths = []
    for name, content in (
        ("current", CURRENT),
        ("final", rows("phobert_finetuned", [11] * 8)),
    ):
        path = tmp_path / f"{name}.jsonl"
        path.write_text("\n".join(json.dumps(row) for row in content), "utf-8")
        paths.append(str(path))
    output = tmp_path / "verdict.json"
    main([*paths, "--output", str(output)])
    assert json.loads(output.read_text("utf-8"))["success"]["beats_current_overall"]
    with pytest.raises(SystemExit):
        main([*paths, "--output", str(output)])
