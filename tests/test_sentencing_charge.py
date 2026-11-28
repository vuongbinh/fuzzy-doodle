import pytest

from src.sentencing_charge import extract_charge


@pytest.mark.parametrize(
    ("findings", "ruling"),
    [
        (
            "",
            "Tuyên bố: bị cáo Nguyễn Văn A phạm tội “Trộm cắp tài sản” "
            "theo quy định tại điểm a khoản 1 Điều 173 Bộ luật Hình sự năm 2015.",
        ),
        (
            'Hành vi của bị cáo Nguyễn Văn A đã đủ yếu tố cấu thành tội "Trộm cắp tài sản"\n'
            "theo khoản 1 Điều 173 Bộ luật hình sự năm 2015.",
            'Tuyên bố: bị cáo Nguyễn Văn A phạm tội "Trộm cắp tài sản".\n'
            "Áp dụng điểm a khoản 1 Điều 173, khoản 1 Điều 51 Bộ luật Hình sự.",
        ),
    ],
)
def test_extracts_explicit_charge_and_clause(findings, ruling):
    text = f"NHẬN ĐỊNH CỦA TÒA ÁN:\n{findings}\nQUYẾT ĐỊNH:\n{ruling}"
    assert extract_charge(text, "Nguyễn Văn A") == {
        "offense": "trộm cắp tài sản",
        "article": "BLHS2015:173.1",
    }


@pytest.mark.parametrize(
    "ruling",
    [
        "Tuyên bố bị cáo B phạm tội “Trộm cắp tài sản” theo khoản 1 Điều 173.",
        "Tuyên bố các bị cáo A và B phạm tội “Trộm cắp tài sản” theo khoản 1 Điều 173.",
        "Tuyên bố bị cáo A phạm tội “Trộm cắp tài sản” theo khoản 1 Điều 173 "
        "và tội “Đánh bạc” theo khoản 1 Điều 321.",
        "Tuyên bố bị cáo A phạm tội “Trộm cắp tài sản” theo khoản 1 Điều 173.\n"
        "Tuyên bố bị cáo B phạm tội “Đánh bạc” theo khoản 1 Điều 321.",
        "Tuyên bố bị cáo A phạm tội “Trộm cắp tài sản”.\n"
        "Áp dụng khoản 1 Điều 173, khoản 1 Điều 51.",
        "Tuyên bố bị cáo A phạm tội “Trộm cắp tài sản” theo khoản 1, khoản 2 Điều 173.",
        "Tuyên bố bị cáo A phạm tội “Trộm cắp tài sản” theo khoản 1 Điều 173 "
        "và khoản 2 Điều 173.",
        "Tuyên bố bị cáo A phạm tội “Trộm cắp tài sản” "
        "theo khoản 1 Điều 173 Bộ luật dân sự.",
    ],
)
def test_abstains_when_link_or_defendant_is_ambiguous(ruling):
    assert extract_charge("QUYẾT ĐỊNH:\n" + ruling, "A") is None


def test_does_not_use_indictment_as_article_evidence():
    text = """NỘI DUNG VỤ ÁN
Viện kiểm sát truy tố tội “Trộm cắp tài sản” theo khoản 1 Điều 173.
NHẬN ĐỊNH CỦA TÒA ÁN:
Hội đồng xét xử đồng ý.
QUYẾT ĐỊNH:
Tuyên bố bị cáo A phạm tội “Trộm cắp tài sản”.
"""
    assert extract_charge(text, "A") is None


def test_keeps_unknown_law_year_explicit():
    text = 'QUYẾT ĐỊNH:\nTuyên bố bị cáo A phạm tội "Đánh bạc", quy định tại khoản 1 Điều 321.'
    assert extract_charge(text, "A") == {
        "offense": "đánh bạc",
        "article": "BLHS?:321.1",
    }


def test_abstains_when_another_sentenced_defendant_shares_name_prefix():
    text = (
        'QUYẾT ĐỊNH:\nTuyên bố bị cáo Nguyễn Văn A phạm tội "Đánh bạc" '
        "theo khoản 1 Điều 321. Xử phạt bị cáo Nguyễn Văn A Anh 9 tháng tù."
    )
    assert extract_charge(text, "Nguyễn Văn A") is None


@pytest.mark.parametrize(
    "ruling",
    [
        'Tuyên bố bị cáo A phạm tội "Mua bán trái phép chất ma túy".\n'
        "Căn cứ khoản 1 Điều 255, điểm s khoản 1 Điều 51 Bộ luật Hình sự.\n"
        "Xử phạt bị cáo A 36 tháng tù.",
        "Áp dụng điểm b khoản 2 Điều 251, điểm s khoản 1 Điều 51 Bộ luật Hình sự.\n"
        'Tuyên bố bị cáo A phạm tội "Mua bán trái phép chất ma túy".\n'
        "Xử phạt bị cáo A 36 tháng tù.",
        'Tuyên bố bị cáo A phạm tội "Mua bán trái phép chất ma túy".\n'
        "Căn cứ vào khoản 2 Điều 251 Bộ luật Hình sự.\n"
        "Xử phạt bị cáo A 36 tháng tù.",
        'Tuyên bố bị cáo A phạm tội "Mua bán trái phép chất ma túy".\n'
        "Áp dụng điểm b, c khoản 2 Điều 251 Bộ luật Hình sự.\n"
        "Xử phạt bị cáo A 36 tháng tù.",
        'Tuyên bố bị cáo A phạm tội "Mua bán trái phép chất ma túy".\n'
        "Áp dụng các điểm b khoản 2 Điều 251 Bộ luật Hình sự.\n"
        "Xử phạt bị cáo A 36 tháng tù.",
    ],
)
def test_abstains_when_operative_provision_conflicts_with_reasoning(ruling):
    text = (
        'NHẬN ĐỊNH CỦA TÒA ÁN:\nBị cáo phạm tội "Mua bán trái phép chất ma túy" '
        "theo khoản 1 Điều 251 Bộ luật Hình sự năm 2015.\nQUYẾT ĐỊNH:\n" + ruling
    )
    assert extract_charge(text, "A") is None


def test_does_not_confuse_post_sentence_orders_with_conviction_provision():
    text = """NHẬN ĐỊNH CỦA TÒA ÁN:
Bị cáo phạm tội “Đánh bạc” theo khoản 1 Điều 321 Bộ luật Hình sự năm 2015.
QUYẾT ĐỊNH:
Tuyên bố bị cáo A phạm tội “Đánh bạc”.
Xử phạt bị cáo A 09 tháng tù.
Áp dụng khoản 1 Điều 47 Bộ luật Hình sự, tịch thu tiền.
"""
    assert extract_charge(text, "A") == {
        "offense": "đánh bạc",
        "article": "BLHS2015:321.1",
    }
