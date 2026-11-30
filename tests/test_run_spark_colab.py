import io
import json
import zipfile

import pytest

from scripts import run_colab, run_spark_colab, spark_job, spark_pipeline
from scripts.colab_job import package as real_package
from tests.test_run_colab import FakeColab


class FakeSparkColab(FakeColab):
    """Also answers `status`, and returns a result report."""

    def __init__(self):
        super().__init__()
        self.existing = False
        self.report = {"ok": True}

    def archive(self):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr("job.log", "log")
            if self.report is not None:
                archive.writestr("report.json", json.dumps(self.report))
        return buffer.getvalue()

    def __call__(self, *args, capture=False):
        super().__call__(*args)
        if args[0] == "status":
            found = "[spark] CPU | IDLE" if self.existing else "Session not found."
            return f"[colab] {found}"


@pytest.fixture
def fake(monkeypatch):
    colab = FakeSparkColab()
    monkeypatch.setattr(run_colab, "colab", colab)
    return colab


def main(tmp_path, *extra, task="probe"):
    run_spark_colab.main([task, "--output-dir", str(tmp_path / "out"), *extra])


def test_bundle_holds_code_and_tests_and_never_data(tmp_path):
    repo = tmp_path / "repo"
    for name in (
        "src/a.py",
        "src/pipeline/b.py",
        "scripts/c.py",
        "tests/spark/test_d.py",
        "data/secret.jsonl",
        "docs/x.md",
        ".git/config",
        "src/__pycache__/a.pyc",
        "tests/spark/__pycache__/d.pyc",
    ):
        (repo / name).parent.mkdir(parents=True, exist_ok=True)
        (repo / name).write_text("x", encoding="utf-8")
    run_spark_colab.build_bundle(repo, tmp_path / "job.zip")
    with zipfile.ZipFile(tmp_path / "job.zip") as bundle:
        names = bundle.namelist()
    assert sorted(names) == [
        "scripts/c.py",
        "src/a.py",
        "src/pipeline/b.py",
        "tests/spark/test_d.py",
    ]


def test_a_new_session_is_high_memory_cpu_and_is_stopped(tmp_path, fake):
    main(tmp_path)
    assert fake.names() == [
        "status",
        "new",
        "upload",
        "exec",
        "download",
        "download",
        "download",
        "stop",
        "usage",
    ]
    assert fake.calls[1] == ("new", "-s", "spark", "--high-mem")
    assert (tmp_path / "out/report.json").exists()


def test_keep_reuses_a_listed_session_and_leaves_it_open(tmp_path, fake):
    fake.existing = True
    main(tmp_path, "--keep")
    assert "new" not in fake.names()
    assert "stop" not in fake.names()


def test_a_listed_session_is_stopped_without_keep(tmp_path, fake):
    fake.existing = True
    main(tmp_path)
    assert "new" not in fake.names()
    assert "stop" in fake.names()


@pytest.mark.parametrize("failure", [RuntimeError("boom"), KeyboardInterrupt()])
def test_a_failed_run_stops_the_session_even_with_keep(tmp_path, fake, failure):
    fake.failures["exec"] = failure
    with pytest.raises(type(failure)):
        main(tmp_path, "--keep")
    assert "stop" in fake.names()


def test_an_interrupted_start_tells_the_owner_how_to_stop(tmp_path, fake, capsys):
    fake.failures["new"] = KeyboardInterrupt()
    with pytest.raises(KeyboardInterrupt):
        main(tmp_path)
    assert "colab stop -s spark" in capsys.readouterr().out


def test_the_task_and_selection_reach_the_machine(tmp_path, fake):
    main(tmp_path, "-k", "text or corpus", task="test")
    (call,) = [call for call in fake.calls if call[0] == "exec"]
    assert "SPARK_TASK=test" in call
    assert "SPARK_SELECT=text or corpus" in call
    assert call[call.index("--timeout") + 1] == "3600"


def test_an_empty_selection_is_still_sent(tmp_path, fake):
    # A reused kernel keeps earlier environment values.
    main(tmp_path)
    (call,) = [call for call in fake.calls if call[0] == "exec"]
    assert "SPARK_SELECT=" in call


def test_a_non_empty_output_folder_is_refused_before_any_session(tmp_path, fake):
    (tmp_path / "out").mkdir()
    (tmp_path / "out/old.txt").write_text("kept", encoding="utf-8")
    with pytest.raises(SystemExit):
        main(tmp_path)
    assert fake.calls == []


@pytest.mark.parametrize("report", [None, {"ok": False}])
def test_an_unfinished_or_failed_task_exits_nonzero(tmp_path, fake, report):
    fake.report = report
    with pytest.raises(SystemExit) as error:
        main(tmp_path, "--keep")
    assert error.value.code != 0
    assert (tmp_path / "out/job.log").exists()
    assert "stop" not in fake.names()


def machine(tmp_path, monkeypatch, stream):
    (tmp_path / "job.zip").unlink(missing_ok=True)
    with zipfile.ZipFile(tmp_path / "job.zip", "w") as bundle:
        bundle.writestr("scripts/keep.py", "")
    monkeypatch.setattr(spark_job, "ROOT", tmp_path)
    monkeypatch.setattr(spark_job, "prepare", lambda log, stream: None)
    monkeypatch.setattr(spark_job, "tools", lambda job: (stream, real_package))
    spark_job.main()


def test_the_machine_runs_the_task_and_clears_old_results(tmp_path, monkeypatch):
    for name in ("out/report.json", "job/stale.py", "results.zip.007", "parts.txt"):
        (tmp_path / name).parent.mkdir(exist_ok=True)
        (tmp_path / name).write_text("old", encoding="utf-8")
    commands = []
    monkeypatch.setenv("SPARK_TASK", "test")
    monkeypatch.setenv("SPARK_SELECT", "text")
    machine(tmp_path, monkeypatch, lambda command, *a, **k: commands.append(command))
    (command,) = commands
    assert command[command.index("scripts.spark_pipeline") + 1] == "test"
    assert command[-2:] == ["-k", "text"]
    assert not (tmp_path / "job/stale.py").exists()
    assert not (tmp_path / "results.zip.007").exists()
    with zipfile.ZipFile(tmp_path / "results.zip") as results:
        assert results.namelist() == ["job.log"]


def test_a_crashed_task_still_returns_its_log(tmp_path, monkeypatch):
    def crash(command, log, **kwargs):
        raise RuntimeError("python failed with code 1")

    monkeypatch.setenv("SPARK_TASK", "run")
    monkeypatch.setenv("SPARK_SELECT", "")
    machine(tmp_path, monkeypatch, crash)
    with zipfile.ZipFile(tmp_path / "results.zip") as results:
        assert "failed with code 1" in results.read("job.log").decode()
    assert (tmp_path / "parts.txt").exists()


def test_the_machine_file_is_ascii():
    (run_spark_colab.REPO / "scripts/spark_job.py").read_text(encoding="ascii")


@pytest.mark.parametrize("code,ok", [(0, True), (1, False), (5, False)])
def test_the_test_task_reports_failures_and_empty_runs(tmp_path, monkeypatch, code, ok):
    seen = []

    def run(command, **kwargs):
        seen.append(command)
        return type("Done", (), {"returncode": code})()

    monkeypatch.setattr(spark_pipeline.subprocess, "run", run)
    spark_pipeline.main(
        ["test", "--out", str(tmp_path), "--source", "s", "--work", "w", "-k", "x"]
    )
    report = json.loads((tmp_path / "report.json").read_text())
    assert report["ok"] is ok
    assert seen[0][-2:] == ["-k", "x"] and "tests/spark" in seen[0]


@pytest.mark.parametrize(
    "java,pyspark,installed",
    [
        ('openjdk version "21.0.1"', "4.0.5\n", []),
        ('openjdk version "21.0.1"', "4.1.0\n", ["pip"]),
        ('openjdk version "11.0.2"', "4.0.5\n", ["apt-get", "apt-get"]),
    ],
)
def test_the_machine_installs_only_what_differs(monkeypatch, java, pyspark, installed):
    def run(command, **kwargs):
        return type("Done", (), {"stderr": java, "stdout": pyspark})()

    monkeypatch.setattr(spark_job.shutil, "which", lambda name: name)
    monkeypatch.setattr(spark_job.subprocess, "run", run)
    monkeypatch.setattr(spark_job.os, "environ", {})
    done = []
    spark_job.prepare(
        None,
        lambda command, log: done.append("pip" if "pip" in command else command[0]),
    )
    assert done == installed


def test_saved_steps_are_rebuilt_when_any_selection_rule_changes():
    names = {path.name for path in spark_pipeline.COHORT_CODE}
    assert names == {"compose.py", "corpus.py", "source.py"}
    assert all(path.is_file() for path in spark_pipeline.COHORT_CODE)
