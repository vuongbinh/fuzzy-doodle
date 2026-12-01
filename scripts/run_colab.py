"""Fine-tune on a temporary Colab session and bring the results back."""

import argparse
import os
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

from scripts.colab_job import PART_BYTES, join, split


SESSION = "sentencing"
COMMAND_LIMIT_SECONDS = 3 * 60 * 60
REPO = Path(__file__).resolve().parents[1]


def stop_hint(session: str) -> str:
    return f"A session may still be running. Stop it with: colab stop -s {session}"


def colab(
    *args: str, capture: bool = False, limit: int = COMMAND_LIMIT_SECONDS
) -> str | None:
    """Run one command of Google's colab tool; raise if it fails or hangs.

    With `capture`, return what it printed instead of showing it.
    """
    # A new machine can take longer to connect than the tool's 10-second default.
    environment = {**os.environ, "PYTHONIOENCODING": "utf-8", "REQUEST_TIMEOUT": "120"}
    options = {"capture_output": True, "encoding": "utf-8"} if capture else {}
    # The tool can hang after losing its connection; give up so the session stops.
    done = subprocess.run(
        ["colab", *args],
        check=True,
        env=environment,
        timeout=limit,
        **options,
    )
    return done.stdout if capture else None


def stop_session(name: str) -> None:
    """Stop a session and show the balance; say how to stop it if that fails."""
    try:
        colab("stop", "-s", name)
    except BaseException as error:
        print(stop_hint(name))
        # A second interrupt must still end the program.
        if not isinstance(error, Exception):
            raise
    try:
        colab("usage")
    except Exception:
        print("Could not read the compute unit balance.")


def build_bundle(
    repo: Path, input_path: Path, vncorenlp_dir: Path, target: Path
) -> None:
    """Zip the code, the training file and the word segmenter, and nothing else."""
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as bundle:
        for folder in ("src", "scripts"):
            for path in sorted((repo / folder).glob("*.py")):
                bundle.write(path, f"{folder}/{path.name}")
        bundle.write(input_path, "input.jsonl")
        for path in sorted(vncorenlp_dir.rglob("*")):
            if path.is_file():
                relative = path.relative_to(vncorenlp_dir).as_posix()
                bundle.write(path, f"vncorenlp/{relative}")


def download_results(session: tuple, work: Path, output_dir: Path) -> None:
    count_file = work / "parts.txt"
    colab("download", *session, "/content/parts.txt", str(count_file))
    archive = work / "results.zip"
    count = int(count_file.read_text())
    for index in range(count):
        name = f"results.zip.{index:03}"
        colab("download", *session, f"/content/{name}", str(work / name))
    join(work, archive, count)
    output_dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive) as results:
        results.extractall(output_dir)


def upload_bundle(session: tuple, bundle: Path) -> int:
    """Send the bundle, in parts if it is large; return the number of parts."""
    # The colab tool sends each file in one request.
    parts = 0
    if bundle.stat().st_size > PART_BYTES:
        parts = split(bundle, bundle.parent, PART_BYTES)
    names = [f"{bundle.name}.{index:03}" for index in range(parts)] or [bundle.name]
    for name in names:
        colab("upload", *session, str(bundle.parent / name), f"/content/{name}")
    return parts


def run(
    input_path: Path,
    vncorenlp_dir: Path,
    output_dir: Path,
    gpu: str,
    existing: str | None,
    job: str | None,
    flags: str,
    limit: int,
    keep: bool,
) -> None:
    """Use the `existing` session or start one.

    Stop it afterwards, unless `keep` and the job finished.
    """
    name = existing or SESSION
    session = ("-s", name)
    # The temporary folder holds judgment text and is removed afterwards.
    with tempfile.TemporaryDirectory() as temporary:
        work = Path(temporary)
        build_bundle(REPO, input_path, vncorenlp_dir, work / "job.zip")
        if existing is None:
            try:
                colab("new", *session, "--gpu", gpu)
            except BaseException:
                print(stop_hint(name))
                raise
        finished = False
        try:
            parts = upload_bundle(session, work / "job.zip")
            script = str(REPO / "scripts/colab_job.py")
            settings = {"TRAIN_JOB": job, "TRAIN_FLAGS": flags, "JOB_PARTS": parts}
            options = [
                item
                for key, value in settings.items()
                if value
                for item in ("--env", f"{key}={value}")
            ]
            # The tool's --timeout limits silence; `limit` limits the whole job.
            command = ["exec", *session, "-f", script, "--timeout", "1800"]
            colab(*command, *options, limit=limit)
            download_results(session, work, output_dir)
            finished = (output_dir / "metrics.json").exists()
        finally:
            if keep and finished:
                print(f"Session {name} is kept and uses units until it is stopped.")
                print(f"Stop it with: colab stop -s {name}")
            else:
                stop_session(name)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="Curated defendant JSONL")
    parser.add_argument("--vncorenlp-dir", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    machine = parser.add_mutually_exclusive_group()
    machine.add_argument("--gpu", default="L4", help="Colab GPU type")
    machine.add_argument(
        "--session", help="Use a session you started; it is stopped afterwards"
    )
    parser.add_argument(
        "--keep",
        action="store_true",
        help="Leave the session running if the job finishes",
    )
    parser.add_argument(
        "--facts", action="store_true", help="Train with the extracted facts"
    )
    parser.add_argument(
        "--job", help='What to run, such as "scripts.text_estimates main"'
    )
    parser.add_argument(
        "--flags", default="", help='More job options: --flags="--fold 0 --epochs 4"'
    )
    parser.add_argument(
        "--hours",
        type=float,
        default=COMMAND_LIMIT_SECONDS / 3600,
        help="Longest time the job may take",
    )
    args = parser.parse_args(argv)
    if args.output_dir.exists() and any(args.output_dir.iterdir()):
        parser.error(f"{args.output_dir} is not empty")
    if not args.input.is_file() or not args.vncorenlp_dir.is_dir():
        parser.error("input file or VnCoreNLP folder not found")
    flags = ["--facts"] if args.facts else []
    run(
        args.input,
        args.vncorenlp_dir,
        args.output_dir,
        args.gpu,
        args.session,
        args.job,
        " ".join([*flags, *args.flags.split()]),
        int(args.hours * 3600),
        args.keep,
    )
    if not (args.output_dir / "metrics.json").exists():
        sys.exit(f"Training did not finish; see {args.output_dir / 'train.log'}")


if __name__ == "__main__":
    main()
