import pytest

from src.pipeline.sections import sections
from src.pipeline.sentences import defendants, sentences
from src.sentencing_extract import extract
from tests.spark.examples import literals


def read(spark, rulings, heading="QUYẾT ĐỊNH:\n"):
    """Sentence rows and defendant rows for each ruling, keyed by its position."""
    documents = [(str(i), heading + text) for i, text in enumerate(rulings)]
    frame = sections(
        spark.createDataFrame(documents, "doc_name string, markdown string")
    ).cache()
    found = sentences(frame).cache()
    rows = {str(i): [] for i in range(len(rulings))}
    for row in found.orderBy("number").collect():
        rows[row.doc_name].append(row)
    people = {row.doc_name: row for row in defendants(frame, found).collect()}
    assert people.keys() == rows.keys()
    return [(rows[str(i)], people[str(i)]) for i in range(len(rulings))]


def short(rows):
    return [(r.defendant, r.sentence_type, r.months, r.reason) for r in rows]


def test_prison_rows_match_the_python_extractor(spark):
    documents = literals("test_sentencing_extract.py")
    documents += literals("test_sentencing_charge.py")
    assert len(documents) > 30
    got = read(spark, documents, heading="")
    different = []
    for text, (rows, _) in zip(documents, got, strict=True):
        spark_terms = {
            (r.defendant, r.months)
            for r in rows
            if r.sentence_type == "prison" and r.reason is None
        }
        python = {(r["defendant"], r["months"]) for r in extract(text)}
        if spark_terms != python:
            different.append((text, spark_terms, python))
    assert different == []


@pytest.mark.parametrize(
    "ruling,expected",
    [
        (
            "Xử phạt bị cáo A 02 năm tù nhưng cho hưởng án treo.",
            ("A", "suspended", 24.0, None),
        ),
        (
            "Xử phạt bị cáo A 1 năm 6 tháng cải tạo không giam giữ.",
            ("A", "community", 18.0, None),
        ),
        ("Phạt tiền bị cáo A 30.000.000 đồng.", ("A", "fine", None, None)),
        (
            "Xử phạt bị cáo Trần Văn B số tiền 30.000.000 đồng.",
            ("Trần Văn B", "fine", None, None),
        ),
        ("Xử phạt bị cáo A tù chung thân.", ("A", "other", None, None)),
        ("Xử phạt bị cáo A tử hình.", ("A", "other", None, None)),
    ],
)
def test_other_sentence_types(spark, ruling, expected):
    ((rows, people),) = read(spark, [ruling])
    assert short(rows) == [expected]
    assert not people.unidentified


@pytest.mark.parametrize(
    "ruling,reason",
    [
        ("Xử phạt bị cáo A 2 năm tù, tổng hợp 3 năm tù.", "excluded_wording"),
        ("Xử phạt bị cáo A 2 năm tù, tổng hợp hình phạt chung.", "excluded_wording"),
        ("Xử phạt bị cáo A 2 năm 40 tháng tù.", "invalid_term"),
        (
            "Xử phạt bị cáo A 02 năm tù; Xử phạt bị cáo A 03 năm tù.",
            "conflicting_entries",
        ),
    ],
)
def test_unclear_sentences_are_marked_not_dropped(spark, ruling, reason):
    ((rows, _),) = read(spark, [ruling])
    assert [(r.defendant, r.reason) for r in rows] == [("A", reason)]


def test_an_extra_fine_does_not_hide_the_prison_term(spark):
    ((rows, _),) = read(
        spark,
        [
            "Xử phạt bị cáo A 12 tháng tù.\n"
            "Phạt tiền bị cáo A 5.000.000 đồng để bổ sung."
        ],
    )
    assert short(rows) == [("A", "prison", 12.0, None)]


def test_defendants_are_numbered_in_order_of_sentencing(spark):
    ((rows, people),) = read(
        spark,
        [
            "Tuyên bố bị cáo Lê Văn C và bị cáo Trần Văn B phạm tội.\n"
            "1. Xử phạt bị cáo Trần Văn B 12 tháng tù.\n"
            "2. Xử phạt bị cáo Lê Văn C 10 tháng tù.\n"
            "Bị cáo C được quyền kháng cáo."
        ],
    )
    assert [(r.number, r.defendant) for r in rows] == [
        (1, "Trần Văn B"),
        (2, "Lê Văn C"),
    ]
    assert people.names == ["Trần Văn B", "Lê Văn C"]


def test_a_list_under_one_verb_makes_the_judgment_unidentified(spark):
    ((_, people),) = read(
        spark,
        [
            "Xử phạt các bị cáo:\n- Bị cáo Trần Văn B 12 tháng tù.\n"
            "- Bị cáo Lê Văn C 10 tháng tù."
        ],
    )
    assert people.unidentified


def test_a_named_defendant_without_a_sentence_is_not_overlooked(spark):
    ((rows, people),) = read(
        spark,
        [
            "Xử phạt bị cáo Trần Văn B 12 tháng tù.\n"
            "Bị cáo Lê Văn C được miễn hình phạt."
        ],
    )
    assert [r.defendant for r in rows] == ["Trần Văn B"]
    assert people.unidentified


@pytest.mark.parametrize(
    "ruling",
    [
        # Listed after one "bị cáo".
        "Xử phạt 02 năm tù đối với bị cáo Nguyễn Văn An, Trần Văn Bình.",
        # Given a term of their own without the words "bị cáo".
        "Xử phạt bị cáo Lê Văn Cường 01 năm tù.\n"
        "Xử phạt bị cáo Nguyễn Văn An 02 năm tù, Trần Văn Bình 01 năm tù.",
        # Listed later, after a name with another name in brackets.
        "Xử phạt bị cáo Nguyễn Văn An 02 năm tù.\n"
        "Tịch thu của bị cáo Nguyễn Văn An (tên khác: Tí); Trần Văn Bình một máy.",
    ],
)
def test_a_defendant_listed_without_their_own_title_is_not_overlooked(spark, ruling):
    ((_, people),) = read(spark, [ruling])
    assert people.unidentified


def test_a_list_of_known_defendants_and_other_capitals_stays_identified(spark):
    ((_, people),) = read(
        spark,
        [
            "Xử phạt bị cáo Nguyễn Văn An 02 năm tù.\n"
            "Xử phạt bị cáo Trần Văn Bình 01 năm tù.\n"
            "Buộc các bị cáo Nguyễn Văn An, Trần Văn Bình, Cơ quan thi hành án "
            "thực hiện theo Điều 136; Bộ luật Hình sự năm 2015, Hà Nội."
        ],
    )
    assert not people.unidentified


def test_a_judgment_without_a_ruling_has_no_defendants(spark):
    ((rows, people),) = read(spark, ["Nội dung không có tiêu đề."], heading="")
    assert rows == [] and people.names == [] and not people.unidentified
