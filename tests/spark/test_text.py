import pytest
from pyspark.sql import functions as F

from src.pipeline.text import java_pattern, matches
from src.sentencing_extract import _ACTION, _RULING, _TERM
from src.sentencing_facts import _NAMED_VENUE, _OUTCOME, _PROSECUTION, _REASONING


INVENTED = (
    "## 2. NHẬN ĐỊNH CỦA TÒA ÁN:\n"
    "Tại phiên tòa, đại diện Viện kiểm sát đề nghị mức án.\r\n"
    "Tại bản cáo trạng số 1, thôn Đông, xã Tây.\n"
    "  QUYẾT ĐỊNH:\n"
    "1. Xử phạt bị cáo A 02 (hai) năm 06 (sáu) tháng tù.\n"
    "- Phạt bổ sung tiền. Xử ph¹t B 18\u00a0tháng tï cho hưởng án treo.\n"
    "𝔸 quyết định\n"
    "**QUYẾT ĐỊNH**"
)


@pytest.mark.parametrize(
    "pattern",
    [_RULING, _ACTION, _TERM, _REASONING, _PROSECUTION, _OUTCOME, _NAMED_VENUE],
    ids=["ruling", "action", "term", "reasoning", "prosecution", "outcome", "venue"],
)
def test_spark_finds_what_python_finds(spark, pattern):
    frame = spark.createDataFrame([(INVENTED,)], "text string")
    (row,) = frame.select(
        matches(F.col("text"), java_pattern(pattern)).alias("found")
    ).collect()
    expected = [(m.start(), m.end(), m[0]) for m in pattern.finditer(INVENTED)]
    assert expected, "the invented text must exercise the pattern"
    assert [(m.start, m.end, m.text) for m in row.found] == expected


def test_no_match_and_missing_text(spark):
    frame = spark.createDataFrame([("khong co gi",), (None,)], "text string")
    rows = frame.select(
        matches(F.col("text"), java_pattern(_RULING)).alias("found")
    ).collect()
    assert rows[0].found == [] and rows[1].found is None
