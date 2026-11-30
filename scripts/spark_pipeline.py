"""Run one pipeline task on the machine that holds Spark."""

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path


PROBE_BYTES = 200 * 1024 * 1024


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


TASKS = {"probe": probe, "test": run_tests}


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
