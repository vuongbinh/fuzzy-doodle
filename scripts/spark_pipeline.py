"""Run one pipeline task on the machine that holds Spark."""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path


REPO = Path(__file__).resolve().parents[1]
PROBE_BYTES = 200 * 1024 * 1024
# Dated criminal first-instance judgments with text in the pinned corpus.
COHORT_SIZE = 225_511
# A few damaged judgments cannot be composed by the table; more means a new fault.
NOT_NFC_ALLOWED = 10
# Judgments used to compare the rules; never part of the hand-label sample.
DEV_SIZE = 5000
# The code that decides the saved cohort.
COHORT_CODE = [
    REPO / "src/pipeline" / name for name in ("compose.py", "corpus.py", "source.py")
]


def write_report(out: Path, report: dict) -> None:
    """The report is written last: its presence means the task finished."""
    (out / "report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def run_tests(args) -> None:
    command = [sys.executable, "-m", "pytest", "-q", "tests/spark"]
    if args.select:
        command += ["-k", args.select]
    code = subprocess.run(command).returncode
    # Pytest also fails when it finds no test to run.
    write_report(args.out, {"ok": code == 0, "pytest_exit_code": code})


def probe(args) -> None:
    """Record what the machine offers, and make a large file to download."""
    import pyspark
    from pyspark.sql import functions as F

    from src.pipeline.session import spark_session

    total = spark_session().range(1, 1001).agg(F.sum("id")).first()[0]
    java = subprocess.run(["java", "-version"], capture_output=True, text=True).stderr
    with (args.out / "download-check.bin").open("wb") as stream:
        for _ in range(PROBE_BYTES // 2**20):
            stream.write(os.urandom(2**20))
    memory = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
    facts = {
        "memory_gb": round(memory / 2**30, 1),
        "processors": os.cpu_count(),
        "free_disk_gb": round(shutil.disk_usage(args.out).free / 2**30, 1),
        "java": java.splitlines()[0],
        "python": sys.version.split()[0],
        "pyspark": pyspark.__version__,
        "spark_sum": total,
    }
    (args.out / "probe.json").write_text(
        json.dumps(facts, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(facts))
    write_report(args.out, {"ok": total == 500500, **facts})


def stage(spark, work: Path, name: str, code: list[Path], build):
    """Save a step's table, and reuse it only while its code is unchanged."""
    digest = hashlib.sha256(b"".join(path.read_bytes() for path in code))
    target = work / f"{name}-{digest.hexdigest()[:12]}"
    if (target / "_SUCCESS").exists():
        print(f"Reusing the saved {name}", flush=True)
    else:
        started = time.monotonic()
        build().write.mode("overwrite").parquet(str(target))
        print(f"Built {name} in {time.monotonic() - started:.0f}s", flush=True)
    return spark.read.parquet(str(target))


def load_cohort(spark, args):
    """The public rows, and the judgments selected from them."""
    from src.pipeline import corpus, source

    raw = corpus.read(spark, source.fetch(args.source))
    return raw, stage(
        spark, args.work, "cohort", COHORT_CODE, lambda: corpus.cohort(raw)
    )


def _tally(frame, column) -> dict:
    counted = frame.groupBy(column.alias("value")).count().collect()
    return {str(row.value): row["count"] for row in sorted(counted, key=str)}


def run_task(args) -> None:
    """Build every defendant row and the files made from them."""
    from pyspark.sql import functions as F

    from scripts.prepare_sentencing import write_jsonl
    from src.pipeline import corpus, parity, rows
    from src.pipeline.session import spark_session

    spark = spark_session()
    raw, judgments = load_cohort(spark, args)
    counts = corpus.cohort_counts(raw)
    not_nfc = corpus.count_not_nfc(judgments)
    code = [
        *sorted((REPO / "src/pipeline").glob("*.py")),
        *sorted((REPO / "src").glob("sentencing_*.py")),
        REPO / "scripts/map_sentencing_courts.py",
        REPO / "scripts/select_unreviewed.py",
    ]
    saved = {}

    def save(name, frame):
        saved[name] = stage(spark, args.work, name, code, lambda: frame)
        return saved[name]

    kept, left = rows.assemble(spark, judgments, save)
    kept.coalesce(8).write.mode("overwrite").parquet(str(args.out / "rows"))
    write_jsonl(args.out / "model.jsonl", rows.model_rows(kept))
    development = parity.dev_sample(judgments, DEV_SIZE).select("doc_name")
    samples, predicted = rows.label_sample(judgments, kept, left, development)
    write_jsonl(args.out / "labels-sample.jsonl", samples)
    write_jsonl(args.out / "labels-predicted.jsonl", predicted)
    defendants = kept.count()
    read = saved["texts"].count()
    left_defendants = left.where(F.col("number").isNotNull()).count()
    reasons = _tally(left, F.col("reason"))
    names_left = reasons.get("name_left", 0)
    ok = (
        counts["kept"] == COHORT_SIZE
        and not_nfc <= NOT_NFC_ALLOWED
        and not names_left
        and defendants + left_defendants == read
    )
    prison = kept.where(F.col("sentence_type") == "prison")
    write_report(
        args.out,
        {
            "ok": ok,
            "cohort": counts,
            "not_nfc": not_nfc,
            "judgments": judgments.count(),
            "defendants_read": read,
            "names_left": names_left,
            # Kept rows where a given name stood alone and was hidden.
            "short_names_hidden": saved["texts"]
            .where(F.col("reason").isNull() & F.col("short_hidden"))
            .count(),
            "kept": {
                "defendants": defendants,
                "judgments": kept.select("doc_name").distinct().count(),
                "group": _tally(kept, F.col("group")),
                "year": _tally(kept, F.year("issued_date")),
                "split": _tally(kept, F.col("split")),
                "sentence_type": _tally(kept, F.col("sentence_type")),
                "province": _tally(kept, F.col("province")),
                "group_sentence_type": _tally(
                    kept, F.concat_ws(" ", "group", "sentence_type")
                ),
                "prison_group_province": _tally(
                    prison, F.concat_ws(" | ", "group", "province")
                ),
            },
            "left_out_defendants": left_defendants,
            "left_out": reasons,
        },
    )


def parity_task(args) -> None:
    """Run the ported rules on the development sample beside the Python rules."""
    from pyspark.sql import functions as F

    from src.pipeline import corpus, parity
    from src.pipeline.model_text import cut_facts, mask, redactions
    from src.pipeline.places import province_table, with_places
    from src.pipeline.sections import sections
    from src.pipeline.sentences import sentences
    from src.pipeline.session import spark_session
    from src.sentencing_extract import extract

    def timed(label, work):
        started = time.monotonic()
        result = work()
        seconds[label] = round(time.monotonic() - started)
        print(f"{label}: {seconds[label]}s", flush=True)
        return result

    seconds = {}
    spark = spark_session()
    raw, judgments = timed("cohort", lambda: load_cohort(spark, args))
    counts = timed("counts", lambda: corpus.cohort_counts(raw))
    not_nfc = timed("unicode", lambda: corpus.count_not_nfc(judgments))
    sample = stage(
        spark,
        args.work,
        "dev-sample",
        [*COHORT_CODE, REPO / "src/pipeline/parity.py"],
        lambda: parity.dev_sample(judgments, DEV_SIZE),
    )
    found = sections(sample).persist()
    rows = timed("sections", found.collect)
    prison = {}
    for term in timed(
        "sentences",
        sentences(found)
        .where((F.col("sentence_type") == "prison") & F.col("reason").isNull())
        .collect,
    ):
        prison.setdefault(term.doc_name, []).append([term.defendant, term.months])
    # The text rules are compared with the name the Python extractor finds.
    single = {}
    for row in rows:
        terms = extract(row.markdown)
        if len(terms) == 1:
            single[row.doc_name] = terms[0]["defendant"]
    named = found.join(
        spark.createDataFrame(
            list(single.items()), "doc_name string, defendant string"
        ),
        "doc_name",
    )
    table = province_table(spark, [(row.court, row.issued_date) for row in rows])
    prepared = with_places(named, table).withColumn(
        "redactions",
        redactions(F.col("defendant"), F.array().cast("array<string>")),
    )
    texts = {
        row.doc_name: row.text
        for row in timed(
            "text", mask(cut_facts(prepared)).select("doc_name", "text").collect
        )
    }
    result = parity.compare(
        [
            row.asDict()
            | {
                "prison": prison.get(row.doc_name, []),
                "text": texts.get(row.doc_name),
            }
            for row in rows
        ]
    )
    ok = (
        counts["kept"] == COHORT_SIZE
        and not_nfc <= NOT_NFC_ALLOWED
        and result["passed"]
    )
    write_report(
        args.out,
        {
            "ok": ok,
            "cohort": counts,
            "not_nfc": not_nfc,
            "parity": result,
            "seconds": seconds,
        },
    )


TASKS = {"probe": probe, "test": run_tests, "parity": parity_task, "run": run_task}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task", choices=TASKS)
    parser.add_argument("--source", required=True, type=Path)
    parser.add_argument("--work", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("-k", dest="select", default="")
    args = parser.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    TASKS[args.task](args)


if __name__ == "__main__":
    main()
