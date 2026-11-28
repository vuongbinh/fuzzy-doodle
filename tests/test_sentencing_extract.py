import pytest

from src.sentencing_extract import extract, ruling_section


def test_assigns_distinct_compound_terms():
    text = """
NỘI DUNG VỤ ÁN
Đề nghị xử phạt bị cáo Nguyễn Văn A 09 năm tù.
# QUYẾT ĐỊNH:
1. Xử phạt bị cáo Nguyễn Văn A 02 (hai) năm 06 (sáu) tháng tù.
2. Xử phạt Lê Thị B: 18 tháng tù.
Thời hạn tù tính từ ngày bắt tạm giam.
"""
    result = extract(text)
    assert [(row["defendant"], row["months"]) for row in result] == [
        ("Nguyễn Văn A", 30.0),
        ("Lê Thị B", 18.0),
    ]
    assert "02 (hai) năm 06 (sáu) tháng tù" in result[0]["evidence"]


@pytest.mark.parametrize(
    "ruling",
    [
        "Xử phạt bị cáo A 02 năm tù nhưng cho hưởng án treo.",
        "Xử phạt bị cáo A 02 năm tù. Cho bị cáo hưởng án treo.",
        "Xử phạt bị cáo A và bị cáo B 24 tháng tù.",
        "Xử phạt bị cáo A 2 năm tù, tổng hợp 3 năm tù.",
        "Xử phạt bị cáo A từ 12 đến 18 tháng tù.",
        "Không xử phạt bị cáo A 18 tháng tù.",
        "Viện kiểm sát đề nghị xử phạt bị cáo A 18 tháng tù.",
        "Xử phạt bị cáo A 2 năm 40 tháng tù.",
        "Xử phạt bị cáo A 02 năm tù; Xử phạt bị cáo A 03 năm tù.",
    ],
)
def test_rejects_unclear_or_excluded_terms(ruling):
    assert extract("QUYẾT ĐỊNH:\n" + ruling) == []


def test_parses_duration_first():
    rows = extract("QUYẾT ĐỊNH\nXử phạt 18 (mười tám) tháng tù đối với bị cáo A.")
    assert rows[0]["defendant"] == "A"
    assert rows[0]["months"] == 18


def test_requires_dispositive_heading():
    assert extract("Viện kiểm sát đề nghị xử phạt bị cáo A 24 tháng tù.") == []


def test_duration_first_name_ends_at_charge():
    rows = extract("QUYẾT ĐỊNH\nXử phạt 18 tháng tù đối với bị cáo A về tội giả định.")
    assert rows[0]["defendant"] == "A"


@pytest.mark.parametrize("heading", ["QUYẾT ĐỊNH;", "QUYẾT ĐỊNH:"])
def test_accepts_heading_variations(heading):
    assert extract(heading + "\nXử phạt bị cáo A 12 tháng tù.")[0]["months"] == 12


def test_accepts_legacy_encoding_of_prison_word():
    assert (
        extract("QUYẾT ĐỊNH\nXử phạt bị cáo A 15 (mười lăm) tháng tï.")[0]["months"]
        == 15
    )


@pytest.mark.parametrize("action", ["Phạt", "Xử ph ạt", "Xử ph¹t"])
def test_accepts_explicit_sentencing_verb_variants(action):
    result = extract(f"QUYẾT ĐỊNH:\n1. {action} bị cáo Nguyễn Văn A 18 tháng tù.")
    assert [(item["defendant"], item["months"]) for item in result] == [
        ("Nguyễn Văn A", 18)
    ]


def test_resolves_alias_to_primary_defendant_name():
    result = extract("QUYẾT ĐỊNH:\nXử phạt Nguyễn Văn A (Nguyễn Văn B) 18 tháng tù.")
    assert [(item["defendant"], item["months"]) for item in result] == [
        ("Nguyễn Văn A", 18)
    ]


def test_rejects_parenthetical_multi_person_assignment():
    assert (
        extract("QUYẾT ĐỊNH:\nXử phạt Nguyễn Văn A (và Nguyễn Văn B) 18 tháng tù.")
        == []
    )


def test_stops_at_a_separate_document_banner():
    text = """CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM
QUYẾT ĐỊNH:
Xử phạt bị cáo A 18 tháng tù.

CỘNG HOÀ XÃ HỘI CHỦ NGHĨA VIỆT NAM
QUYẾT ĐỊNH:
Xử phạt bị cáo B 30 tháng tù.
"""
    assert [(item["defendant"], item["months"]) for item in extract(text)] == [
        ("A", 18)
    ]


def test_ignores_title_heading_when_a_later_ruling_is_in_same_document():
    text = """QUYẾT ĐỊNH
Đã xử phạt bị cáo A 18 tháng tù.
QUYẾT ĐỊNH:
Xử phạt bị cáo B 30 tháng tù.
"""
    assert [(item["defendant"], item["months"]) for item in extract(text)] == [
        ("B", 30)
    ]


def test_does_not_treat_wrapped_aggregate_as_a_defendant():
    text = """QUYẾT ĐỊNH:
Xử phạt bị cáo A 06 tháng tù.
Tổng hợp với hình phạt 06 tháng tù tại bản án trước. Hình
phạt chung cho cả hai bản án là 12 tháng tù.
"""
    assert extract(text) == []


def test_shared_ruling_section_keeps_first_boundary_and_last_primary_heading():
    prefix = "Phần nhận định.\n"
    primary = "QUYẾT ĐỊNH:\nTiêu đề.\nQUYẾT ĐỊNH:\nPhần tuyên án.\n"
    appendix = "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM\nQUYẾT ĐỊNH:\nPhụ lục."
    assert ruling_section(prefix + primary + appendix) == (
        len(prefix),
        "\nPhần tuyên án.\n",
    )
    assert ruling_section(prefix) is None
