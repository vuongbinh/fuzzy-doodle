"""Runs on the Colab machine: prepare Java and Spark, run one task, package it.

Keep this file ASCII: the colab tool reads it with the local default encoding.
"""

import importlib
import os
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path("/content")
# The version the session check found; a different one is replaced.
PYSPARK_VERSION = "4.0.5"
JAVA_HOME = "/usr/lib/jvm/java-17-openjdk-amd64"


def prepare(log, stream):
    """Install Java and the pinned PySpark only where the machine differs."""
    java = shutil.which("java")
    version = ""
    if java:
        version = subprocess.run(
            [java, "-version"], capture_output=True, text=True
        ).stderr
    if not re.search(r'version "(17|21)\.', version):
        stream(["apt-get", "-qq", "update"], log)
        stream(["apt-get", "-qq", "install", "-y", "openjdk-17-jre-headless"], log)
        os.environ["JAVA_HOME"] = JAVA_HOME
    probe = [sys.executable, "-c", "import pyspark; print(pyspark.__version__)"]
    found = subprocess.run(probe, capture_output=True, text=True).stdout
    if found.strip() != PYSPARK_VERSION:
        package = f"pyspark=={PYSPARK_VERSION}"
        stream([sys.executable, "-m", "pip", "install", "-q", package], log)


def tools(job):
    """Load the command and packaging helpers from the code just uploaded."""
    # A reused kernel may still hold an older copy of the code.
    for name in [name for name in sys.modules if name.split(".")[0] == "scripts"]:
        del sys.modules[name]
    sys.path.insert(0, str(job))
    colab_job = importlib.import_module("scripts.colab_job")
    sys.path.remove(str(job))
    return colab_job.stream, colab_job.package


def main():
    job, out = ROOT / "job", ROOT / "out"
    # A session is reused: old code and results must never pass for this run's.
    for folder in (job, out):
        shutil.rmtree(folder, ignore_errors=True)
    for leftover in [ROOT / "parts.txt", *ROOT.glob("results.zip*")]:
        leftover.unlink(missing_ok=True)
    out.mkdir()
    with zipfile.ZipFile(ROOT / "job.zip") as bundle:
        bundle.extractall(job)
    stream, package = tools(job)
    with (out / "job.log").open("w", encoding="utf-8") as log:
        try:
            prepare(log, stream)
            command = [sys.executable, "-u", "-m", "scripts.spark_pipeline"]
            command += [os.environ["SPARK_TASK"], "--out", str(out)]
            command += ["--source", str(ROOT / "source"), "--work", str(ROOT / "work")]
            if select := os.environ.get("SPARK_SELECT"):
                command += ["-k", select]
            stream(command, log, cwd=job)
        except RuntimeError as error:
            # The runner sees the missing report; the session stays usable.
            print(error)
            log.write(f"{error}\n")
    package(out, ROOT)


if __name__ == "__main__":
    main()
