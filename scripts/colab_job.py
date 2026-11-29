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


def package(out: Path, root: Path, part_bytes: int = PART_BYTES) -> None:
    """Zip the output folder and cut the archive into numbered parts."""
    archive = Path(shutil.make_archive(str(root / "results"), "zip", out))
    count = 0
    with archive.open("rb") as source:
        while block := source.read(part_bytes):
            (root / f"results.zip.{count:03}").write_bytes(block)
            count += 1
    (root / "parts.txt").write_text(str(count))


def main():
    job, out = ROOT / "job", ROOT / "out"
    # A session may be reused: old results must never pass for this run's.
    for folder in (job, out):
        shutil.rmtree(folder, ignore_errors=True)
    for leftover in [ROOT / "parts.txt", *ROOT.glob("results.zip*")]:
        leftover.unlink(missing_ok=True)
    out.mkdir()
    try:
        with (out / "train.log").open("w", encoding="utf-8") as log:
            with zipfile.ZipFile(ROOT / "job.zip") as bundle:
                bundle.extractall(job)
            if not shutil.which("java"):
                stream(["apt-get", "-qq", "update"], log)
                stream(
                    ["apt-get", "-qq", "install", "-y", "openjdk-17-jre-headless"], log
                )
            stream([sys.executable, "-m", "pip", "install", "-q", *PACKAGES], log)
            command = [sys.executable, "-u", "-m", "scripts.finetune_sentencing"]
            command += ["train", "input.jsonl", "--output-dir", str(out)]
            command += ["--vncorenlp-dir", "vncorenlp"]
            # The runner passes options such as --facts through this variable.
            command += os.environ.get("TRAIN_FLAGS", "").split()
            stream(command, log, cwd=job)
    finally:
        package(out, ROOT)


if __name__ == "__main__":
    main()
