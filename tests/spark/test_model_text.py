from pyspark.sql import functions as F

from src.pipeline.model_text import cut_facts, mask, redactions
from src.pipeline.sections import sections
from src.sentencing_facts import prefill_facts
from tests.spark.examples import literals


NAMES = ["Nguyễn Văn A"]
PLACES = ["Bình Dương", "Thủ Dầu Một", "Hồ Chí Minh"]


def document(body: str) -> str:
    if "NỘI DUNG VỤ ÁN" in body:
        return body
    return f"NỘI DUNG VỤ ÁN\n{body}\nQUYẾT ĐỊNH"


def texts(spark, documents, names=NAMES, others=(), places=PLACES):
    """Run the whole text path; return rows in input order."""
    frame = spark.createDataFrame(list(enumerate(documents)), "i int, markdown string")
    frame = cut_facts(sections(frame))
    frame = frame.withColumns(
        {
            "localities": F.array(*map(F.lit, places)).cast("array<string>"),
            "redactions": redactions(
                F.lit(names[0]), F.array(*map(F.lit, others)).cast("array<string>")
            ),
        }
    )
    return mask(frame).orderBy("i").collect()


def python_text(text):
    return prefill_facts(text, defendant_names=NAMES, localities=PLACES)


def test_model_text_matches_prefill_facts_on_the_existing_examples(spark):
    bodies = literals("test_sentencing_facts.py")
    assert len(bodies) > 50
    documents = [document(body) for body in bodies]
    got = [row.text for row in texts(spark, documents)]
    expected = [python_text(text) for text in documents]
    different = [
        (body, spark_text, python)
        for body, spark_text, python in zip(bodies, got, expected, strict=True)
        if spark_text != python
    ]
    assert different == []


def test_why_there_is_no_text_is_recorded(spark):
    rows = texts(
        spark,
        [
            "không có phần nội dung",
            "NỘI DUNG VỤ ÁN\nkhông có ranh giới",
            "NỘI DUNG VỤ ÁN\n \nQUYẾT ĐỊNH",
            document("Trước đó bị cáo bị phạt 2 năm tù về tội khác."),
            document("Bị cáo lấy điện thoại."),
        ],
    )
    assert [(row.text is None, row.facts_reason) for row in rows] == [
        (True, "no_facts_section"),
        (True, "no_boundary"),
        (True, "empty_facts"),
        (True, "outcome_in_text"),
        (False, None),
    ]


def test_other_defendants_get_their_own_mark(spark):
    (row,) = texts(
        spark,
        [document("Nguyễn Văn A cùng TRẦN VĂN\nB lấy một điện thoại.")],
        others=["Trần Văn B"],
    )
    assert row.text == "[BỊ CÁO] cùng [BỊ CÁO KHÁC] lấy một điện thoại."


def test_a_longer_name_is_replaced_before_a_name_inside_it(spark):
    (row,) = texts(
        spark,
        [document("Lê Văn An gặp Lê Văn.")],
        names=["Lê Văn"],
        others=["Lê Văn An"],
    )
    assert row.text == "[BỊ CÁO KHÁC] gặp [BỊ CÁO]."


def test_names_and_places_with_symbols_or_none_at_all(spark):
    body = document("Người tên A.B (C) ở đó.")
    (row,) = texts(spark, [body], names=["A.B (C)"], places=[])
    assert row.text == "Người tên [BỊ CÁO] ở đó."


def test_a_plate_needs_a_vehicle_word_when_it_is_short(spark):
    bodies = [
        "Bị cáo đi xe 29A1-34 qua. Mã hồ sơ 29A1-34 không đổi, "
        + "x" * 60
        + " 29A1-34.",
        "Không có phương tiện, mã 29A1-34.",
        "Hai xe: 29A1-34 và 30B-12.",
    ]
    documents = [document(body) for body in bodies]
    got = [row.text for row in texts(spark, documents)]
    assert got == [python_text(text) for text in documents]
    assert "[BIỂN SỐ]" in got[0] and "[BIỂN SỐ]" not in got[1]
