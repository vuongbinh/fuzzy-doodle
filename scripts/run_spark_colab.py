"""Run a Spark task on a temporary Colab CPU session and bring the results back."""

import argparse
import json
import sys
import tempfile
import zipfile
from pathlib import Path

from scripts import run_colab
from scripts.spark_pipeline import TASKS


REPO = Path(__file__).resolve().parents[1]
SESSION = "spark"


def build_bundle(repo: Path, target: Path) -> None:
    """Zip the code and the tests, and nothing else."""
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as bundle:
        for folder in ("src", "scripts", "tests"):
            for path in sorted((repo / folder).rglob("*.py")):
                bundle.write(path, path.relative_to(repo).as_posix())


def _exists(name: str) -> bool:
    return "not found" not in run_colab.colab("status", "-s", name, capture=True)


def run(task: str, output_dir: Path, name: str, keep: bool, select: str) -> None:
    """Use or start the session. Stop it afterwards, unless `keep` and all went well."""
    session = ("-s", name)
    with tempfile.TemporaryDirectory() as temporary:
        work = Path(temporary)
        build_bundle(REPO, work / "job.zip")
        if not _exists(name):
            try:
                run_colab.colab("new", *session, "--high-mem")
            except BaseException:
                print(run_colab.stop_hint(name))
                raise
        finished = False
        try:
            run_colab.colab(
                "upload", *session, str(work / "job.zip"), "/content/job.zip"
            )
            run_colab.colab(
                "exec",
                *session,
                "-f",
                str(REPO / "scripts/spark_job.py"),
                "--timeout",
                "3600",
                # Both are always sent: a reused kernel keeps earlier values.
                "--env",
                f"SPARK_TASK={task}",
                "--env",
                f"SPARK_SELECT={select}",
            )
            run_colab.download_results(session, work, output_dir)
            finished = True
        finally:
            if finished and keep:
                print(f"Session {name} is still running: colab stop -s {name}")
            else:
                run_colab.stop_session(name)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task", choices=TASKS)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--session", default=SESSION)
    parser.add_argument(
        "--keep", action="store_true", help="Leave the session open afterwards"
    )
    parser.add_argument("-k", dest="select", default="", help="Choose tests by name")
    args = parser.parse_args(argv)
    if args.output_dir.exists() and any(args.output_dir.iterdir()):
        parser.error(f"{args.output_dir} is not empty")
    run(args.task, args.output_dir, args.session, args.keep, args.select)
    report = args.output_dir / "report.json"
    if not report.exists():
        sys.exit(f"The task did not finish; see {args.output_dir / 'job.log'}")
    if not json.loads(report.read_text(encoding="utf-8")).get("ok", True):
        sys.exit(f"The task reported a failure; see {args.output_dir}")


if __name__ == "__main__":
    main()
