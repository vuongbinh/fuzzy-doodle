import json
from datetime import date

from src.pipeline.parity import compare, dev_sample
from src.sentencing_extract import ruling_section


def row(doc_name, ruling="Xử phạt bị cáo Trần Văn B 12 tháng tù.", **changes):
    """A judgment with the results Spark gives when it agrees with Python."""
    markdown = (
        "NỘI DUNG VỤ ÁN\nTrần Văn B đi xe 29A1-345.67 lấy điện thoại.\n"
        f"QUYẾT ĐỊNH\n{ruling}"
    )
    start, section = ruling_section(markdown)
    result = {
        "doc_name": doc_name,
        "markdown": markdown,
        "court": None,
        "issued_date": date(2020, 1, 1),
        "ruling_start": start,
        "ruling": section,
        "prison": [["Trần Văn B", 12.0]],
        "text": "[BỊ CÁO] đi xe [BIỂN SỐ] lấy điện thoại.",
    }
    return result | changes


def test_agreement_passes_every_rule():
    report = compare([row("a"), row("b")])
    for rule in ("sections", "terms", "text"):
        assert report[rule]["compared"] == 2 and report[rule]["same"] == 2
        assert report[rule]["differences"] == [] and report[rule]["passed"]
    assert report["names_left"] == 0 and report["plates_missed"] == 0
    assert report["passed"]


def test_each_difference_is_counted_and_named_without_text():
    report = compare(
        [
            row("same"),
            row("section", ruling_start=0),
            row("term", prison=[["Trần Văn B", 13.0]]),
            row("text", text="[BỊ CÁO] đi xe [BIỂN SỐ] lấy đồ."),
            row("name", text="Trần  văn B đi xe [BIỂN SỐ] lấy điện thoại."),
            row("plate", text="[BỊ CÁO] đi xe 29A1-345.67 lấy điện thoại."),
        ]
    )
    assert report["sections"]["differences"] == ["section"]
    assert report["terms"]["differences"] == ["term"]
    assert report["text"]["differences"] == ["text", "name", "plate"]
    assert report["text"]["share"] == 0.5
    assert report["names_left"] == 1 and report["plates_missed"] == 1
    assert not report["passed"]
    assert "điện thoại" not in json.dumps(report, ensure_ascii=False)


def test_judgments_without_one_term_are_outside_the_term_rules():
    two = "Xử phạt bị cáo A 12 tháng tù.\nXử phạt bị cáo B 10 tháng tù."
    report = compare([row("two", two, prison=[["A", 12.0], ["B", 10.0]], text=None)])
    assert report["terms"]["compared"] == 0 and report["text"]["compared"] == 0
    # Nothing compared is not a pass.
    assert not report["terms"]["passed"] and not report["passed"]


def test_a_term_only_spark_reads_counts_against_it():
    none = "Bị cáo được miễn hình phạt."
    report = compare([row("extra", none, text=None)])
    assert report["terms"]["differences"] == ["extra"]


def test_the_development_sample_is_fixed_by_the_judgment_id(spark):
    names = spark.createDataFrame([(str(i),) for i in range(50)], "doc_name string")
    first = {r.doc_name for r in dev_sample(names, 10).collect()}
    again = {r.doc_name for r in dev_sample(names.repartition(7), 10).collect()}
    assert len(first) == 10 and first == again
