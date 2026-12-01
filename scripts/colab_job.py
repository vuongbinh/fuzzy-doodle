"""Runs on the Colab machine: install, train, and package the results.

Keep this file ASCII: the colab tool reads it with the local default encoding.
"""

import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path("/content")
# The colab tool sends each file in one request, so the results travel in parts.
PART_BYTES = 40 * 1024 * 1024
# transformers matches uv.lock so that the owner's computer can load the model.
PACKAGES = ["py_vncorenlp", "transformers==5.13.0"]


def stream(command, log, cwd=None):
    """Run a command, showing its output here and keeping it in the log."""
    print("$", " ".join(command), flush=True)
    process = subprocess.Popen(
        command,
        cwd=cwd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    for line in process.stdout:
        print(line, end="", flush=True)
        log.write(line)
        log.flush()
    if process.wait():
        raise RuntimeError(f"{command[0]} failed with code {process.returncode}")


def split(archive: Path, root: Path, part_bytes: int = PART_BYTES) -> int:
    """Cut a file into numbered parts named after it; return how many."""
    count = 0
    with archive.open("rb") as source:
        while block := source.read(part_bytes):
            (root / f"{archive.name}.{count:03}").write_bytes(block)
            count += 1
    return count


def join(root: Path, target: Path, count: int) -> None:
    """Put together the numbered parts in `root` that are named after `target`."""
    with target.open("wb") as whole:
        for index in range(count):
            whole.write((root / f"{target.name}.{index:03}").read_bytes())


def package(out: Path, root: Path, part_bytes: int = PART_BYTES) -> None:
    """Zip the output folder and cut the archive into numbered parts."""
    archive = Path(shutil.make_archive(str(root / "results"), "zip", out))
    (root / "parts.txt").write_text(str(split(archive, root, part_bytes)))


def main():
    job, out = ROOT / "job", ROOT / "out"
    # Removed once read: a reused kernel would otherwise repeat an earlier job.
    parts = int(os.environ.pop("JOB_PARTS", "0"))
    name = os.environ.pop("TRAIN_JOB", "scripts.finetune_sentencing train")
    flags = os.environ.pop("TRAIN_FLAGS", "").split()
    # A session may be reused: old results must never pass for this run's.
    for folder in (job, out):
        shutil.rmtree(folder, ignore_errors=True)
    for leftover in [ROOT / "parts.txt", *ROOT.glob("results.zip*")]:
        leftover.unlink(missing_ok=True)
    out.mkdir()
    try:
        with (out / "train.log").open("w", encoding="utf-8") as log:
            if parts:
                join(ROOT, ROOT / "job.zip", parts)
            with zipfile.ZipFile(ROOT / "job.zip") as bundle:
                bundle.extractall(job)
            if not shutil.which("java"):
                stream(["apt-get", "-qq", "update"], log)
                stream(
                    ["apt-get", "-qq", "install", "-y", "openjdk-17-jre-headless"], log
                )
            stream([sys.executable, "-m", "pip", "install", "-q", *PACKAGES], log)
            module, *stage = name.split()
            command = [sys.executable, "-u", "-m", module, *stage]
            command += ["input.jsonl", "--output-dir", str(out)]
            command += ["--vncorenlp-dir", "vncorenlp", *flags]
            stream(command, log, cwd=job)
    finally:
        package(out, ROOT)


if __name__ == "__main__":
    main()
