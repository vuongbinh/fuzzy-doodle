import pytest

from src.pipeline.charges import charges
from src.pipeline.sections import sections
from src.pipeline.sentences import defendants, sentences


def document(indictment, reasoning="Xét thấy lời khai phù hợp.", ruling=None):
    ruling = ruling or "Xử phạt bị cáo Trần Văn B 12 tháng tù."
    return (
        f"NỘI DUNG VỤ ÁN\nBị cáo lấy điện thoại.\n{indictment}\n"
        f"NHẬN ĐỊNH CỦA TÒA ÁN\n{reasoning}\nQUYẾT ĐỊNH\n{ruling}"
    )


def read(spark, documents):
    """The charge rows of each judgment, in defendant order."""
    frame = sections(
        spark.createDataFrame(
            [(str(i), text) for i, text in enumerate(documents)],
            "doc_name string, markdown string",
        )
    ).cache()
    people = defendants(frame, sentences(frame))
    rows = charges(frame, people).orderBy("number").collect()
    return [
        [row for row in rows if row.doc_name == str(i)] for i in range(len(documents))
    ]


THEFT = (
    "Tại cáo trạng, Viện kiểm sát đã truy tố bị cáo Trần Văn B về tội "
    "“Trộm cắp tài sản” theo khoản 1 Điều 173 Bộ luật hình sự năm 2015."
)


def test_reads_the_charge_from_the_indictment_not_the_verdict(spark):
    ((row,),) = read(
        spark,
        [
            document(
                THEFT,
                ruling="Áp dụng khoản 2 Điều 173 Bộ luật hình sự.\n"
                "Xử phạt bị cáo Trần Văn B 12 tháng tù.",
            )
        ],
    )
    assert row.asDict() == {
        "doc_name": "0",
        "number": 1,
        "group": "theft",
        "article": "BLHS2015:173.1",
        "applied_article": "BLHS2015:173.2",
        "offence_quoted": "trộm cắp tài sản",
        "reason": None,
    }


@pytest.mark.parametrize(
    "passage,group,article",
    [
        (
            "truy tố về tội tàng trữ trái phép chất ma túy theo điểm c khoản 1 "
            "Điều 249, áp dụng điểm s khoản 1 Điều 51.",
            "drugs",
            "BLHS2015:249.1",
        ),
        (
            "truy tố về tội vi phạm quy định về tham gia giao thông đường bộ theo "
            "quy định tại khoản 2, Điều 260.",
            "traffic",
            "BLHS2015:260.2",
        ),
        (
            "truy tố về tội đánh bạc theo khoản 1 Điều 321 của BLHS.",
            "gambling",
            "BLHS2015:321.1",
        ),
    ],
)
def test_each_offence_group(spark, passage, group, article):
    ((row,),) = read(spark, [document(passage)])
    assert (row.group, row.article, row.reason) == (group, article, None)
    assert row.applied_article is None


def test_each_defendant_gets_the_charge_in_the_passage_naming_them(spark):
    indictment = (
        "Viện kiểm sát truy tố bị cáo Trần Văn B về tội trộm cắp tài sản theo "
        "khoản 1 Điều 173. Viện kiểm sát truy tố bị cáo Lê Văn C về tội trộm cắp "
        "tài sản theo khoản 2 Điều 173."
    )
    ruling = (
        "Xử phạt bị cáo Lê Văn C 24 tháng tù.\nXử phạt bị cáo Trần Văn B 12 tháng tù."
    )
    (rows,) = read(spark, [document(indictment, ruling=ruling)])
    assert [(r.number, r.article, r.reason) for r in rows] == [
        (1, "BLHS2015:173.2", None),
        (2, "BLHS2015:173.1", None),
    ]


def test_one_charge_covers_all_defendants_and_a_list_with_two_covers_none(spark):
    ruling = (
        "Xử phạt bị cáo Trần Văn B 12 tháng tù.\nXử phạt bị cáo Lê Văn C 24 tháng tù."
    )
    shared = "truy tố các bị cáo về tội trộm cắp tài sản theo khoản 1 Điều 173."
    listed = (
        "truy tố: Trần Văn B về tội trộm cắp theo khoản 1 Điều 173; "
        "Lê Văn C về tội trộm cắp theo khoản 2 Điều 173."
    )
    one, two = read(
        spark,
        [document(shared, ruling=ruling), document(listed, ruling=ruling)],
    )
    assert [r.article for r in one] == ["BLHS2015:173.1"] * 2
    assert [(r.article, r.reason) for r in two] == [(None, "charge_ambiguous")] * 2


@pytest.mark.parametrize("opening", ["bị cáo", "các bị cáo"])
def test_a_charge_naming_only_some_defendants_does_not_cover_the_others(spark, opening):
    indictment = (
        f"Viện kiểm sát truy tố {opening} Trần Văn B về tội “Trộm cắp tài sản” theo "
        "khoản 1 Điều 173 BLHS. Bị cáo Lê Văn C về tội “Tiêu thụ tài sản do người "
        "khác phạm tội mà có” theo khoản 1 Điều 323."
    )
    ruling = (
        "Xử phạt bị cáo Trần Văn B 12 tháng tù.\nXử phạt bị cáo Lê Văn C 24 tháng tù."
    )
    (rows,) = read(spark, [document(indictment, ruling=ruling)])
    assert [(r.article, r.reason) for r in rows] == [
        ("BLHS2015:173.1", None),
        (None, "charge_ambiguous"),
    ]


@pytest.mark.parametrize("who", ["cả hai bị cáo", "02 bị cáo", "các bị can"])
def test_a_charge_naming_nobody_covers_all_when_it_speaks_of_several(spark, who):
    ruling = (
        "Xử phạt bị cáo Trần Văn B 12 tháng tù.\nXử phạt bị cáo Lê Văn C 24 tháng tù."
    )
    indictment = f"truy tố {who} về tội trộm cắp tài sản theo khoản 1 Điều 173."
    (rows,) = read(spark, [document(indictment, ruling=ruling)])
    assert [r.article for r in rows] == ["BLHS2015:173.1"] * 2


@pytest.mark.parametrize(
    "passage,reason",
    [
        ("truy tố bị cáo về tội trộm cắp tài sản theo Điều 173.", "charge_no_clause"),
        (
            "truy tố về tội trộm cắp tài sản theo khoản 1 Điều 138 "
            "Bộ luật hình sự năm 1999.",
            "old_code",
        ),
        (
            "truy tố về tội trộm cắp theo khoản 1 Điều 173 và khoản 1 Điều 168.",
            "several_offences",
        ),
        (
            "truy tố theo khoản 1 Điều 248 Bộ luật hình sự năm 1999 về tội đánh bạc.",
            "old_code",
        ),
        ("truy tố về tội đánh bạc theo khoản 1 Điều 248.", "offence_mismatch"),
        ("truy tố về tội cướp tài sản theo khoản 1 Điều 168.", "outside_groups"),
        (
            "truy tố về tội trộm cắp theo khoản 1, khoản 2 Điều 173.",
            "charge_ambiguous",
        ),
        ("Không có cáo trạng.", "charge_missing"),
        ("truy tố bị cáo. Xem khoản 1 Điều 173.", "charge_missing"),
    ],
)
def test_unclear_charges_are_left_out_with_a_reason(spark, passage, reason):
    ((row,),) = read(spark, [document(passage)])
    assert (row.article, row.group, row.reason) == (None, None, reason)


def test_a_combined_penalty_means_several_offences(spark):
    ruling = (
        "Xử phạt bị cáo Trần Văn B 12 tháng tù.\nTổng hợp hình phạt của bản án trước."
    )
    ((row,),) = read(spark, [document(THEFT, ruling=ruling)])
    assert row.reason == "several_offences"


def test_the_courts_reasoning_is_never_read_as_the_charge(spark):
    ((row,),) = read(
        spark,
        [
            document(
                "Hết phần nội dung.",
                reasoning="Viện kiểm sát truy tố về tội trộm cắp theo khoản 1 "
                "Điều 173 là đúng.",
            )
        ],
    )
    assert row.reason == "charge_missing"


def test_a_judgment_without_defendants_has_no_charge_rows(spark):
    (rows,) = read(spark, [document(THEFT, ruling="Đình chỉ vụ án.")])
    assert rows == []


@pytest.mark.parametrize("opening", ["Điều đó", "Ông ấy", "Ủy ban", "Tại phiên"])
def test_a_sentence_ends_before_any_capital_letter(spark, opening):
    passage = (
        "truy tố về tội trộm cắp tài sản theo khoản 1 Điều 173. "
        f"{opening} nhắc khoản 1 Điều 168."
    )
    ((row,),) = read(spark, [document(passage)])
    assert (row.article, row.reason) == ("BLHS2015:173.1", None)
