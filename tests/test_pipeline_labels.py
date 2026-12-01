import json

import pytest

from scripts import pipeline_labels
from scripts.pipeline_labels import score, sheet


SAMPLES = [
    {
        "doc_name": "a",
        "markdown": "Bản án giả định A",
        "texts": ["[BỊ CÁO] một", "[BỊ CÁO] hai"],
    },
    {"doc_name": "b", "markdown": "Bản án giả định B", "texts": ["[BỊ CÁO] ba"]},
]


def predicted(doc_name, number, article="BLHS2015:173.1", kind="prison", months=12.0):
    return {
        "doc_name": doc_name,
        "defendant_id": str(number),
        "article": article,
        "sentence_type": kind,
        "months": months,
    }


def entry(article="173.1", kind="prison", months=12, text=1):
    return {
        "text": text,
        "article": article,
        "sentence_type": kind,
        "months": months,
    }


def labelled(doc_name, *entries, leaked=False):
    return {"doc_name": doc_name, "defendants": list(entries), "leaked_outcome": leaked}


def test_the_blank_sheet_holds_files_and_no_labels(tmp_path):
    rows = sheet(SAMPLES, tmp_path)
    assert rows[0] == {
        "doc_name": "a",
        "judgment_file": "judgments/texts/001.md",
        "text_file": "model-text/texts/001.md",
        "defendants": [],
        "leaked_outcome": None,
    }
    assert (tmp_path / rows[1]["judgment_file"]).read_text(
        encoding="utf-8"
    ) == "Bản án giả định B"
    text = (tmp_path / rows[0]["text_file"]).read_text(encoding="utf-8")
    assert "[BỊ CÁO] một" in text and "[BỊ CÁO] hai" in text


def test_matching_labels_score_in_full_whatever_the_order():
    result = score(
        [
            labelled(
                "a",
                entry("249.2", "suspended", 24, text=2),
                entry("BLHS2015:173.1"),
            )
        ],
        [predicted("a", 2, "BLHS2015:249.2", "suspended", 24.0), predicted("a", 1)],
    )
    assert result == {
        "judgments": 1,
        "defendants_labelled": 2,
        "compared": 2,
        "article_correct": 1.0,
        "type_correct": 1.0,
        "months_correct": 1.0,
        "all_correct": 1.0,
        "missing": 0,
        "extra": 0,
        "left_out": 0,
        "leaked_share": 0.0,
    }


def test_each_wrong_field_is_counted():
    result = score(
        [
            labelled("a", entry(months=13), leaked=True),
            labelled("b", entry("173.2", "fine", None)),
        ],
        [predicted("a", 1), predicted("b", 1, kind="fine", months=None)],
    )
    assert result["article_correct"] == 0.5 and result["type_correct"] == 1.0
    assert result["months_correct"] == 0.5 and result["all_correct"] == 0.0
    assert result["leaked_share"] == 0.5


def test_missing_extra_and_left_out_defendants_are_told_apart():
    left = {"doc_name": "a", "defendant_id": "2", "left_out": "charge_missing"}
    result = score(
        [
            labelled(
                "a", entry(), entry(months=6, text=None), entry(months=8, text=None)
            ),
            labelled("b", entry()),
        ],
        [predicted("a", 1), left, predicted("b", 1), predicted("b", 2, months=99)],
    )
    assert (result["missing"], result["extra"], result["left_out"]) == (1, 1, 1)
    assert result["compared"] == 2 and result["all_correct"] == 1.0


def test_terms_swapped_between_two_defendants_are_wrong():
    result = score(
        [labelled("a", entry(months=12, text=1), entry(months=24, text=2))],
        [predicted("a", 1, months=24.0), predicted("a", 2, months=12.0)],
    )
    assert result["months_correct"] == 0.0 and result["all_correct"] == 0.0


@pytest.mark.parametrize("numbers", [(0,), (3,), (1, 1)])
def test_a_text_number_that_cannot_be_right_is_refused(numbers):
    entries = [entry(text=number) for number in numbers]
    with pytest.raises(ValueError, match="Wrong text number in row a"):
        score([labelled("a", *entries)], [predicted("a", 1), predicted("a", 2)])


@pytest.mark.parametrize(
    "row",
    [
        labelled("a"),
        labelled("a", entry(), leaked=None),
        labelled("a", entry(kind="jail")),
        labelled("a", entry(article="")),
        labelled("a", entry(months=None)),
        labelled("a", entry(kind="fine", months="none")),
        labelled("a", entry(text="1")),
        labelled("a", entry(text=True)),
        labelled("a", {"article": "173.1", "sentence_type": "prison", "months": 12}),
    ],
)
def test_an_unfinished_or_invalid_label_is_refused(row):
    with pytest.raises(ValueError, match="Unreviewed row a"):
        score([row], [predicted("a", 1)])


def test_a_labelled_judgment_without_predictions_is_refused():
    with pytest.raises(ValueError, match="No prediction for z"):
        score([labelled("z", entry())], [predicted("a", 1)])


def write(path, rows):
    path.write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows),
        encoding="utf-8",
    )


def test_the_commands_write_once_and_never_overwrite(tmp_path):
    write(tmp_path / "samples.jsonl", SAMPLES)
    arguments = ["sheet", str(tmp_path / "samples.jsonl"), str(tmp_path / "out")]
    pipeline_labels.main(arguments)
    made = tmp_path / "out/sheet.jsonl"
    assert len(made.read_text(encoding="utf-8").splitlines()) == 2
    made.write_text("my labels", encoding="utf-8")
    with pytest.raises(SystemExit):
        pipeline_labels.main(arguments)
    assert made.read_text(encoding="utf-8") == "my labels"

    write(tmp_path / "labels.jsonl", [labelled("a", entry())])
    write(tmp_path / "predicted.jsonl", [predicted("a", 1)])
    scoring = [
        "score",
        str(tmp_path / "labels.jsonl"),
        str(tmp_path / "predicted.jsonl"),
        "--output",
        str(tmp_path / "score.json"),
    ]
    pipeline_labels.main(scoring)
    assert json.loads((tmp_path / "score.json").read_text())["all_correct"] == 1.0
    with pytest.raises(SystemExit):
        pipeline_labels.main(scoring)
