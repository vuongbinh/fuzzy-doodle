"""Fine-tune on a temporary Colab session and bring the results back."""

import argparse
import os
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path


SESSION = "sentencing"
COMMAND_LIMIT_SECONDS = 3 * 60 * 60
REPO = Path(__file__).resolve().parents[1]


def stop_hint(session: str) -> str:
    return f"A session may still be running. Stop it with: colab stop -s {session}"


def colab(*args: str, capture: bool = False) -> str | None:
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
        timeout=COMMAND_LIMIT_SECONDS,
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
    with archive.open("wb") as joined:
        for index in range(int(count_file.read_text())):
            name = f"results.zip.{index:03}"
            colab("download", *session, f"/content/{name}", str(work / name))
            joined.write((work / name).read_bytes())
    output_dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive) as results:
        results.extractall(output_dir)


def run(
    input_path: Path,
    vncorenlp_dir: Path,
    output_dir: Path,
    gpu: str,
    existing: str | None,
    facts: bool,
) -> None:
    """Use the `existing` session or start one; either way, stop it afterwards."""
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
        try:
            colab("upload", *session, str(work / "job.zip"), "/content/job.zip")
            script = str(REPO / "scripts/colab_job.py")
            flags = ["--env", "TRAIN_FLAGS=--facts"] if facts else []
            colab("exec", *session, "-f", script, "--timeout", "1800", *flags)
            download_results(session, work, output_dir)
        finally:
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
        "--facts", action="store_true", help="Train with the extracted facts"
    )
    args = parser.parse_args(argv)
    if args.output_dir.exists() and any(args.output_dir.iterdir()):
        parser.error(f"{args.output_dir} is not empty")
    if not args.input.is_file() or not args.vncorenlp_dir.is_dir():
        parser.error("input file or VnCoreNLP folder not found")
    run(
        args.input,
        args.vncorenlp_dir,
        args.output_dir,
        args.gpu,
        args.session,
        args.facts,
    )
    if not (args.output_dir / "metrics.json").exists():
        sys.exit(f"Training did not finish; see {args.output_dir / 'train.log'}")


if __name__ == "__main__":
    main()
