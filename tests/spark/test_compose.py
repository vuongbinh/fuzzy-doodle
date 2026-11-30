import unicodedata
from datetime import date

from pyspark.sql import functions as F

from src.pipeline.compose import composed
from src.pipeline.corpus import cohort


WORDS = "Tòa án nhân dân quyết định: Xử phạt bị cáo Nguyễn Văn Hưởng tù"


def test_spark_composes_as_python_normalises(spark):
    cases = [
        unicodedata.normalize("NFD", WORDS),
        WORDS,
        # Half composed: the circumflex is joined, the tone is separate.
        "quye" + chr(0x302) + chr(0x301) + "t " + chr(0xE2) + chr(0x323),
        "t" + chr(0x323) + " " + chr(0x2126) + " " + chr(0x1EDD) + chr(0x323),
        "",
        None,
    ]
    frame = spark.createDataFrame(list(enumerate(cases)), "i int, text string")
    rows = frame.select("i", composed(F.col("text")).alias("text")).orderBy("i")
    expected = [
        text if text is None else unicodedata.normalize("NFC", text) for text in cases
    ]
    assert [row.text for row in rows.collect()] == expected


def test_the_cohort_holds_composed_text_and_court(spark):
    apart = unicodedata.normalize("NFD", WORDS)
    raw = spark.createDataFrame(
        [("x", "2020-01-01", apart, apart, "Criminal", "First-instance", "f")],
        "doc_name string, issued_date string, court string, markdown string, "
        "category string, instance_level string, source_file string",
    )
    (row,) = cohort(raw).collect()
    assert row.asDict() == {
        "doc_name": "x",
        "issued_date": date(2020, 1, 1),
        "court": WORDS,
        "markdown": WORDS,
    }
