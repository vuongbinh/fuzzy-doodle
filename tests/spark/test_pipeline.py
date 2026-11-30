import json

import pytest

from scripts import spark_pipeline
from src.pipeline import source


COURT = "Tòa án nhân dân quận Ninh Kiều, thành phố Cần Thơ"


def corpus(spark, folder, count=3, extra=""):
    """A tiny invented corpus with the public columns the pipeline reads."""
    rows = [
        (
            f"doc-{i}",
            "2020-05-01",
            COURT,
            f"NỘI DUNG VỤ ÁN\nTrần Văn B lấy điện thoại số {i}.{extra}\n"
            "QUYẾT ĐỊNH\nXử phạt bị cáo Trần Văn B 12 tháng tù.",
            "Criminal",
            "First-instance",
        )
        for i in range(count)
    ]
    schema = (
        "doc_name string, issued_date string, court string, markdown string, "
        "category string, instance_level string"
    )
    spark.createDataFrame(rows, schema).write.parquet(str(folder))
    return folder


def run(task, tmp_path):
    spark_pipeline.main(
        [
            task,
            "--source",
            str(tmp_path / "source"),
            "--work",
            str(tmp_path / "work"),
            "--out",
            str(tmp_path / "out"),
        ]
    )
    return json.loads((tmp_path / "out/report.json").read_text(encoding="utf-8"))


def test_the_parity_task_reports_the_cohort_and_each_rule(spark, tmp_path, monkeypatch):
    folder = corpus(spark, tmp_path / "corpus")
    monkeypatch.setattr(source, "fetch", lambda target: [folder])
    monkeypatch.setattr(spark_pipeline, "COHORT_SIZE", 3)
    report = run("parity", tmp_path)
    assert report["cohort"]["kept"] == 3 and report["not_nfc"] == 0
    assert report["parity"]["text"]["compared"] == 3
    assert report["parity"]["passed"] and report["ok"]


def test_an_unexpected_cohort_size_fails_the_report(spark, tmp_path, monkeypatch):
    folder = corpus(spark, tmp_path / "corpus")
    monkeypatch.setattr(source, "fetch", lambda target: [folder])
    report = run("parity", tmp_path)
    assert not report["ok"]


def test_a_saved_stage_is_reused_until_its_code_changes(spark, tmp_path):
    code = tmp_path / "rule.py"
    code.write_text("one", encoding="utf-8")
    built = []

    def build():
        built.append(1)
        return spark.range(len(built))

    def stage():
        return spark_pipeline.stage(spark, tmp_path / "work", "x", [code], build)

    assert stage().count() == 1 and stage().count() == 1 and len(built) == 1
    code.write_text("two", encoding="utf-8")
    assert stage().count() == 2 and len(built) == 2


def test_uncomposed_text_is_composed_before_the_rules(spark, tmp_path, monkeypatch):
    folder = corpus(spark, tmp_path / "corpus", extra=" to" + chr(0x300) + "a")
    monkeypatch.setattr(source, "fetch", lambda target: [folder])
    monkeypatch.setattr(spark_pipeline, "COHORT_SIZE", 3)
    report = run("parity", tmp_path)
    assert report["not_nfc"] == 0 and report["ok"]


@pytest.mark.parametrize("left,ok", [(10, True), (11, False)])
def test_only_a_few_uncomposed_judgments_are_tolerated(
    spark, tmp_path, monkeypatch, left, ok
):
    from src.pipeline import corpus as steps

    folder = corpus(spark, tmp_path / "corpus")
    monkeypatch.setattr(source, "fetch", lambda target: [folder])
    monkeypatch.setattr(spark_pipeline, "COHORT_SIZE", 3)
    monkeypatch.setattr(steps, "count_not_nfc", lambda judgments: left)
    report = run("parity", tmp_path)
    assert report["not_nfc"] == left and report["ok"] is ok
