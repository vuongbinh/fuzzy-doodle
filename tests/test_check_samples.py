import json

import pytest

from scripts.check_samples import main, score_facts, score_labels


def write(path, rows):
    path.write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), "utf-8"
    )
    return str(path)


def lines(path):
    return [json.loads(line) for line in path.read_text("utf-8").splitlines()]


def locked(count):
    return [
        {
            "doc_name": f"d{index}",
            "months": 12,
            "article": "BLHS2015:173.1",
            "text": f"{index + 1} gam",
        }
        for index in range(count)
    ]


def documents(count):
    return [
        {"doc_name": f"d{index}", "markdown": f"judgment {index}"}
        for index in range(count)
    ]


def label(doc, months, article):
    return {
        "doc_name": doc,
        "months": 12,
        "article": "BLHS2015:173.1",
        "reviewed_months": months,
        "reviewed_article": article,
    }


RESIDUALS = [
    {"doc_name": doc, "predictions": {"median": 10, "model": 14}}
    for doc in ("a", "b", "c", "d")
]


def test_label_review_counts_errors_and_rescores():
    reviewed = [
        label("a", 12, "BLHS2015:173.1"),
        label("b", 18, "BLHS2017:173.1"),
        label("c", 12, "BLHS2015:134.1"),
        label("d", 0, "BLHS2015:173.1"),
    ]
    result = score_labels(reviewed, RESIDUALS)
    assert result["reviewed"] == 4
    assert result["wrong_months_share"] == 0.5
    assert result["wrong_article_share"] == 0.25
    assert result["wrong_either_share"] == 0.75
    # "d" has no qualifying term, so it is not scored.
    assert result["all"] == {
        "defendants": 3,
        "mae_months": {
            "median": pytest.approx((2 + 8 + 2) / 3),
            "model": pytest.approx((2 + 4 + 2) / 3),
        },
    }
    assert result["studied_articles"]["defendants"] == 2


@pytest.mark.parametrize(
    "months, article",
    [(None, "BLHS2015:173.1"), (12, None), ("12", "x"), (-1, "x")],
)
def test_an_unfinished_label_row_is_refused(months, article):
    with pytest.raises(ValueError, match="Unreviewed row a"):
        score_labels([label("a", months, article)], RESIDUALS)


def test_a_labelled_case_without_a_prediction_is_refused():
    with pytest.raises(ValueError, match="z"):
        score_labels([label("z", 12, "x")], RESIDUALS)


def test_fact_review():
    rows = [{"doc_name": "a", "correct": True}, {"doc_name": "b", "correct": False}]
    assert score_facts(rows) == {"reviewed": 2, "correct_share": 0.5}
    with pytest.raises(ValueError, match="Unreviewed row c"):
        score_facts([{"doc_name": "c", "correct": None}])


def test_label_sample_never_overwrites_the_owners_file(tmp_path):
    source = write(tmp_path / "locked.jsonl", locked(5))
    judgments = write(tmp_path / "documents.jsonl", documents(5))
    arguments = ["labels", source, judgments, str(tmp_path / "review"), "--size", "3"]
    main(arguments)
    path = tmp_path / "review/labels.jsonl"
    rows = lines(path)
    assert len(rows) == 3
    assert rows[0]["reviewed_months"] is None and rows[0]["reviewed_article"] is None
    assert rows[0]["months"] == 12
    number = rows[0]["doc_name"][1:]
    assert (tmp_path / "review" / rows[0]["file"]).read_text("utf-8") == (
        f"judgment {number}"
    )
    filled = path.read_text("utf-8").replace("null", "12", 1)
    path.write_text(filled, "utf-8")
    with pytest.raises(SystemExit):
        main(arguments)
    assert path.read_text("utf-8") == filled


def test_fact_sample_shows_the_text_the_facts_came_from(tmp_path):
    source = write(tmp_path / "train.jsonl", locked(4))
    main(["facts", source, str(tmp_path / "review"), "--size", "10"])
    rows = lines(tmp_path / "review/facts.jsonl")
    assert len(rows) == 4 and rows[0]["correct"] is None
    number = int(rows[0]["doc_name"][1:]) + 1
    assert rows[0]["facts"]["drug_grams_max"] == number
    assert (tmp_path / "review" / rows[0]["file"]).read_text("utf-8") == (
        f"{number} gam"
    )


def test_scoring_from_the_command_line(tmp_path):
    labels = write(tmp_path / "labels.jsonl", [label("a", 12, "BLHS2015:173.1")])
    residuals = write(tmp_path / "residuals.jsonl", RESIDUALS)
    output = tmp_path / "score.json"
    main(["score-labels", labels, residuals, "--output", str(output)])
    assert json.loads(output.read_text("utf-8"))["wrong_either_share"] == 0
    unfilled = write(tmp_path / "facts.jsonl", [{"doc_name": "c", "correct": None}])
    with pytest.raises(SystemExit):
        main(["score-facts", unfilled, "--output", str(tmp_path / "facts-score.json")])
    assert not (tmp_path / "facts-score.json").exists()
