from src.pipeline.sections import sections
from src.sentencing_extract import ruling_section
from tests.spark.examples import literals


BANNER = "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM"
SECTION_CASES = [
    "mở đầu\nQUYẾT ĐỊNH\nthứ nhất\nQUYẾT ĐỊNH:\nthứ hai",
    f"mở\nQUYẾT ĐỊNH\nchính\n{BANNER}\nQUYẾT ĐỊNH\nphụ lục",
    f"{BANNER}\nmở\n**2. QUYẾT ĐỊNH**\nchính\n  {BANNER}  \nsau",
    "QUYẾT ĐỊNH",
    "không có tiêu đề: quyết định ở giữa câu",
    "",
]


def compare(spark, documents):
    frame = spark.createDataFrame(list(enumerate(documents)), "i int, markdown string")
    rows = sections(frame).orderBy("i").collect()
    got = [(row.ruling_start, row.ruling) for row in rows]
    expected = [ruling_section(text) or (None, None) for text in documents]
    assert got == expected


def test_ruling_section_matches_python(spark):
    compare(spark, SECTION_CASES)


def test_ruling_section_matches_python_on_the_existing_examples(spark):
    documents = literals("test_sentencing_extract.py")
    documents += literals("test_sentencing_facts.py")
    assert len(documents) > 50
    compare(spark, documents)
