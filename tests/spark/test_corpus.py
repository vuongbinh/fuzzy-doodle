import unicodedata
from datetime import date

from pyspark.sql import functions as F

from src.pipeline import corpus


SCHEMA = (
    "doc_name string, issued_date string, court string, markdown string, "
    "category string, instance_level string, source_file string"
)


def raw(
    doc_name,
    issued="2020-05-01",
    court="Tòa A",
    markdown="văn bản",
    category="Criminal",
    level="First-instance",
    source_file="f0",
):
    return (doc_name, issued, court, markdown, category, level, source_file)


def frame(spark, *rows):
    return spark.createDataFrame(list(rows), SCHEMA)


def eligible_cases(spark):
    return frame(
        spark,
        raw("kept-1"),
        raw("civil", category="Civil"),
        raw("appeal", level="Appellate"),
        raw("old", issued="2017-12-31"),
        raw("future", issued="2027-01-01"),
        raw("bad", issued="2020"),
        raw("bad-2", issued=None),
        raw("  "),
        raw("empty", markdown="  "),
        raw("no-text", markdown=None),
        raw("kept-2", issued="2019-01-02", court="Tòa B", markdown="sớm hơn"),
        raw("kept-2", issued="2019-03-02", court="Tòa A", markdown="muộn hơn"),
    )


def test_cohort_keeps_dated_first_instance_criminal_rows_once(spark):
    rows = corpus.cohort(eligible_cases(spark)).orderBy("doc_name").collect()
    assert [r.doc_name for r in rows] == ["kept-1", "kept-2"]
    assert rows[1].markdown == "sớm hơn"
    assert rows[1].issued_date == date(2019, 1, 2)
    assert sorted(rows[0].asDict()) == ["court", "doc_name", "issued_date", "markdown"]


def test_every_eligible_row_is_counted(spark):
    assert corpus.cohort_counts(eligible_cases(spark)) == {
        "eligible": 10,
        "bad_date": 2,
        "out_of_range": 2,
        "empty_id": 1,
        "duplicate_id": 1,
        "empty_text": 2,
        "kept": 2,
    }


def test_ties_go_to_the_earlier_court_then_file_then_text(spark):
    rows = corpus.cohort(
        frame(
            spark,
            raw("court", court=None, markdown="sai"),
            raw("court", court="Tòa Z", markdown="đúng"),
            raw("file", source_file="f2", markdown="a sai"),
            raw("file", source_file="f1", markdown="z đúng"),
            raw("text", markdown="b sai"),
            raw("text", markdown=""),
            raw("text", markdown="a đúng"),
        )
    ).collect()
    assert {r.doc_name: r.markdown for r in rows} == {
        "court": "đúng",
        "file": "z đúng",
        "text": "a đúng",
    }


def test_a_missing_court_is_kept(spark):
    (row,) = corpus.cohort(frame(spark, raw("x", court=None))).collect()
    assert row.court is None


def test_identical_text_keeps_the_earliest_and_marks_the_rest(spark):
    cases = corpus.cohort(
        frame(
            spark,
            raw("late", issued="2021-01-01", markdown="giống"),
            raw("b", markdown="giống"),
            raw("a", markdown="giống"),
            raw("other", markdown="khác"),
        )
    )
    reasons = {r.doc_name: r.reason for r in corpus.deduplicate(cases).collect()}
    assert reasons == {
        "a": None,
        "b": "duplicate_text",
        "late": "duplicate_text",
        "other": None,
    }


def test_split_by_year(spark):
    years = [2018, 2023, 2024, 2025, 2026]
    dates = spark.createDataFrame([(date(y, 6, 1),) for y in years], "d date")
    splits = [
        r.s for r in dates.select(corpus.split_of(F.col("d")).alias("s")).collect()
    ]
    assert splits == ["train", "train", "validation", "test", "extra"]


def test_text_not_in_composed_form_is_counted(spark):
    forms = [(unicodedata.normalize(form, "tòa"),) for form in ("NFC", "NFD")]
    cases = spark.createDataFrame(forms, "markdown string")
    assert corpus.count_not_nfc(cases) == 1


def test_reading_records_the_source_file(spark, tmp_path):
    frame(spark, raw("x")).drop("source_file").write.parquet(str(tmp_path / "part"))
    (row,) = corpus.read(spark, [tmp_path / "part"]).collect()
    assert row.source_file.endswith(".parquet") and row.doc_name == "x"
