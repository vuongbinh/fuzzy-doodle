import json
from datetime import date

import pytest
from pyspark.sql import functions as F

from scripts.prepare_sentencing import write_jsonl
from scripts.train_sentencing import load_cases
from src.pipeline import rows as pipeline_rows
from src.pipeline.rows import assemble, label_sample


COURT = "Tòa án nhân dân quận Ninh Kiều, thành phố Cần Thơ"
NAMES = ("Trần Văn B", "Lê Văn C")
SCHEMA = "doc_name string, issued_date date, court string, markdown string"
THEFT = "truy tố các bị cáo về tội “Trộm cắp tài sản” theo khoản 1 Điều 173."
TWO = (
    "Xử phạt bị cáo Trần Văn B 12 tháng tù.\n"
    "Xử phạt bị cáo Lê Văn C 10 tháng tù cho hưởng án treo."
)


def judgment(
    doc_name,
    ruling=TWO,
    charge=THEFT,
    body="Trần Văn B cùng Lê Văn C lấy điện thoại",
    court=COURT,
    issued=date(2020, 5, 1),
    heading="QUYẾT ĐỊNH",
):
    text = (
        f"NỘI DUNG VỤ ÁN\n{body} ({doc_name}).\nTại cáo trạng, Viện kiểm sát "
        f"{charge}\nNHẬN ĐỊNH CỦA TÒA ÁN\nXét thấy đúng.\n{heading}\n{ruling}"
    )
    return (doc_name, issued, court, text)


def build(spark, *judgments):
    kept, left = assemble(spark, spark.createDataFrame(list(judgments), SCHEMA))
    kept = kept.orderBy("doc_name", "defendant_id").collect()
    left = left.orderBy("doc_name", "number").collect()
    return kept, [(row.doc_name, row.number, row.reason) for row in left]


def test_one_row_per_defendant_without_names(spark):
    kept, left = build(spark, judgment("a"))
    assert left == []
    assert [(r.defendant_id, r.sentence_type, r.months) for r in kept] == [
        ("1", "prison", 12.0),
        ("2", "suspended", 10.0),
    ]
    first = kept[0].asDict()
    assert first["text"].startswith("[BỊ CÁO] cùng [BỊ CÁO KHÁC] lấy điện thoại")
    assert kept[1].text.startswith("[BỊ CÁO KHÁC] cùng [BỊ CÁO] lấy điện thoại")
    for row in kept:
        values = " ".join(str(value) for value in row.asDict().values())
        assert not any(name in values for name in NAMES)
    assert {k: v for k, v in first.items() if k != "text"} == {
        "doc_name": "a",
        "defendant_id": "1",
        "issued_date": date(2020, 5, 1),
        "split": "train",
        "court": COURT,
        "province": "Cần Thơ",
        "province_at_issue": "Cần Thơ",
        "group": "theft",
        "offense": "trộm cắp tài sản",
        "article": "BLHS2015:173.1",
        "applied_article": None,
        "sentence_type": "prison",
        "months": 12.0,
    }


def test_every_defendant_is_kept_or_counted_with_a_reason(spark):
    kept, left = build(
        spark,
        judgment("charged"),
        judgment(
            "combined",
            ruling="Xử phạt bị cáo Trần Văn B 12 tháng tù, tổng hợp 2 năm tù.",
        ),
        judgment("copy-b", body="Giống nhau"),
        ("copy-c", date(2021, 1, 1), COURT, judgment("copy-b", body="Giống nhau")[3]),
        judgment("leak", body="Bị cáo từng bị phạt 2 năm tù"),
        judgment("no-charge", charge="không nêu gì."),
        judgment("no-ruling", heading="KẾT THÚC"),
        judgment("none", ruling="Đình chỉ vụ án."),
        judgment(
            "stranger",
            ruling="Xử phạt bị cáo Trần Văn B 12 tháng tù.\n"
            "Bị cáo Phạm Văn D được miễn hình phạt.",
        ),
    )
    assert [(r.doc_name, r.defendant_id) for r in kept] == [
        ("charged", "1"),
        ("charged", "2"),
        ("copy-b", "1"),
        ("copy-b", "2"),
    ]
    assert left == [
        ("combined", 1, "excluded_wording"),
        ("copy-c", None, "duplicate_text"),
        ("leak", 1, "outcome_in_text"),
        ("leak", 2, "outcome_in_text"),
        ("no-charge", 1, "charge_missing"),
        ("no-charge", 2, "charge_missing"),
        ("no-ruling", None, "no_ruling"),
        ("none", None, "no_defendants"),
        ("stranger", None, "unidentified"),
    ]


def test_an_unknown_or_missing_court_gives_unknown(spark):
    kept, _ = build(
        spark,
        judgment("missing", court=None),
        judgment("unclear", court="Tòa án nhân dân", issued=date(2025, 5, 1)),
    )
    assert {(r.province, r.province_at_issue) for r in kept} == {("unknown", None)}
    assert {r.split for r in kept} == {"train", "test"}


def test_other_articles_are_named_from_the_judgments(spark):
    charge = "truy tố về tội “Đánh bạc” theo khoản 1 Điều 321."
    ruling = "Xử phạt bị cáo Trần Văn B 12 tháng tù."
    kept, _ = build(
        spark,
        judgment("g1", ruling=ruling, charge=charge),
        judgment("g2", ruling=ruling, charge=charge.replace("“Đánh bạc”", "đánh bạc")),
    )
    assert [r.offense for r in kept] == ["đánh bạc", "đánh bạc"]


def test_a_text_that_still_names_a_defendant_is_never_kept(spark, monkeypatch):
    monkeypatch.setattr(
        pipeline_rows,
        "mask",
        lambda frame: frame.withColumn("text", F.col("facts_raw")),
    )
    kept, left = build(spark, judgment("a"))
    assert kept == []
    assert left == [("a", 1, "name_left"), ("a", 2, "name_left")]


def test_a_name_found_only_inside_a_mark_has_its_own_reason(spark):
    # An invented one-word name that is also a word of the defendant mark.
    kept, left = build(
        spark,
        judgment(
            "a",
            ruling="Xử phạt bị cáo Cáo 12 tháng tù.",
            body="Cáo lấy điện thoại",
        ),
    )
    assert kept == []
    assert left == [("a", 1, "name_matches_mark")]


def test_short_forms_of_defendant_names_are_hidden(spark):
    ruling = (
        "Xử phạt bị cáo Trần Văn Hùng 12 tháng tù.\n"
        "Xử phạt bị cáo Lê Văn Dũng 10 tháng tù."
    )
    body = (
        "Trần Văn Hùng rủ Lê Văn Dũng. Hùng lấy xe, Văn Dũng đứng canh, HÙNG bỏ "
        "chạy. Cả hai hùng hổ"
    )
    kept, left = build(spark, judgment("a", ruling=ruling, body=body))
    assert left == []
    assert kept[0].text.startswith(
        "[BỊ CÁO] rủ [BỊ CÁO KHÁC]. [BỊ CÁO] lấy xe, [BỊ CÁO KHÁC] đứng canh, "
        "[BỊ CÁO] bỏ chạy. Cả hai hùng hổ"
    )


def test_hiding_a_short_form_leaves_the_marks_whole(spark):
    # Invented given names that are also words of the marks.
    ruling = (
        "Xử phạt bị cáo Trần Văn Cáo 12 tháng tù.\n"
        "Xử phạt bị cáo Lê Văn Khác 10 tháng tù."
    )
    body = "Trần Văn Cáo rủ Lê Văn Khác. Cáo lấy xe"
    kept, _ = build(spark, judgment("a", ruling=ruling, body=body))
    assert kept[0].text.startswith("[BỊ CÁO] rủ [BỊ CÁO KHÁC]. [BỊ CÁO] lấy xe")


def test_model_export_loads_in_the_training_code(spark, tmp_path):
    kept, _ = assemble(spark, spark.createDataFrame([judgment("a")], SCHEMA))
    write_jsonl(tmp_path / "model.jsonl", pipeline_rows.model_rows(kept))
    (case,) = load_cases(tmp_path / "model.jsonl")
    assert (case.months, case.article, case.reviewed) == (12.0, "BLHS2015:173.1", False)


@pytest.mark.parametrize("size", [1, 2])
def test_label_sample_has_no_predictions_and_skips_development_judgments(spark, size):
    judgments = spark.createDataFrame(
        [
            judgment("d1", issued=date(2020, 1, 1)),
            judgment("d2", issued=date(2021, 1, 1)),
            judgment("d3", issued=date(2021, 1, 1)),
        ],
        SCHEMA,
    )
    kept, left = assemble(spark, judgments)
    development = spark.createDataFrame([("d2",)], "doc_name string")
    samples, predicted = label_sample(judgments, kept, left, development, size)
    names = [sample["doc_name"] for sample in samples]
    # Years take turns, so two judgments come from two years.
    assert sorted(names) == (["d1"] if size == 1 else ["d1", "d3"])
    assert all(sorted(s) == ["doc_name", "markdown", "texts"] for s in samples)
    assert len(samples[0]["texts"]) == 2
    assert "article" not in json.dumps(samples)
    assert [(p["doc_name"], p["defendant_id"]) for p in predicted] == [
        (name, number) for name in sorted(names) for number in ("1", "2")
    ]
    assert predicted[0]["article"] == "BLHS2015:173.1"
    assert predicted[0]["months"] == 12.0
