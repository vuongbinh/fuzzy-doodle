import io
import zipfile

import pytest

from scripts import colab_job, run_colab
from scripts.colab_job import package


def results_zip(names):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name in names:
            archive.writestr(name, name)
    return buffer.getvalue()


class FakeColab:
    """Records commands; serves the results in two parts."""

    def __init__(self):
        self.calls = []
        self.options = []
        self.results = ["metrics.json", "train.log", "model/head.pt"]
        self.failures = {}

    def archive(self):
        return results_zip(self.results)

    def __call__(self, *args, **options):
        self.calls.append(args)
        self.options.append(options)
        if args[0] in self.failures:
            raise self.failures[args[0]]
        if args[0] == "download":
            remote, local = args[-2], args[-1]
            data = self.archive()
            if remote == "/content/parts.txt":
                content = b"2"
            elif remote.endswith(".000"):
                content = data[:50]
            else:
                content = data[50:]
            with open(local, "wb") as stream:
                stream.write(content)

    def names(self):
        return [call[0] for call in self.calls]


@pytest.fixture
def fake(monkeypatch):
    colab = FakeColab()
    monkeypatch.setattr(run_colab, "colab", colab)
    return colab


def arguments(tmp_path):
    (tmp_path / "vncorenlp").mkdir()
    (tmp_path / "vncorenlp/model.bin").write_bytes(b"m")
    (tmp_path / "rows.jsonl").write_text("{}", encoding="utf-8")
    return [
        str(tmp_path / "rows.jsonl"),
        "--vncorenlp-dir",
        str(tmp_path / "vncorenlp"),
        "--output-dir",
        str(tmp_path / "out"),
    ]


def test_bundle_holds_only_code_input_and_segmenter(tmp_path):
    repo = tmp_path / "repo"
    for name in (
        "src/a.py",
        "scripts/b.py",
        "data/secret.jsonl",
        ".git/config",
        "src/__pycache__/a.pyc",
        "scripts/notes.txt",
    ):
        (repo / name).parent.mkdir(parents=True, exist_ok=True)
        (repo / name).write_text("x", encoding="utf-8")
    arguments(tmp_path)
    target = tmp_path / "job.zip"
    run_colab.build_bundle(
        repo, tmp_path / "rows.jsonl", tmp_path / "vncorenlp", target
    )
    with zipfile.ZipFile(target) as archive:
        names = archive.namelist()
    assert sorted(names) == [
        "input.jsonl",
        "scripts/b.py",
        "src/a.py",
        "vncorenlp/model.bin",
    ]


def test_a_good_run_brings_results_back_and_stops_the_session(tmp_path, fake):
    run_colab.main(arguments(tmp_path))
    assert fake.names() == [
        "new",
        "upload",
        "exec",
        "download",
        "download",
        "download",
        "stop",
        "usage",
    ]
    assert fake.calls[0] == ("new", "-s", "sentencing", "--gpu", "L4")
    assert (tmp_path / "out/metrics.json").read_text() == "metrics.json"
    assert (tmp_path / "out/model/head.pt").exists()


@pytest.mark.parametrize("failure", [RuntimeError("boom"), KeyboardInterrupt()])
def test_the_session_is_stopped_when_the_run_fails(tmp_path, fake, failure):
    fake.failures["exec"] = failure
    with pytest.raises(type(failure)):
        run_colab.main(arguments(tmp_path))
    assert "stop" in fake.names()


def test_a_failed_stop_tells_the_owner_how_to_stop(tmp_path, fake, capsys):
    fake.failures["stop"] = RuntimeError("offline")
    run_colab.main(arguments(tmp_path))
    assert "colab stop -s sentencing" in capsys.readouterr().out


def test_an_interrupted_start_tells_the_owner_how_to_stop(tmp_path, fake, capsys):
    fake.failures["new"] = KeyboardInterrupt()
    with pytest.raises(KeyboardInterrupt):
        run_colab.main(arguments(tmp_path))
    assert "colab stop -s sentencing" in capsys.readouterr().out
    assert fake.names() == ["new"]


def test_a_failed_training_keeps_its_log_and_exits_nonzero(tmp_path, fake):
    fake.results = ["train.log"]
    with pytest.raises(SystemExit) as error:
        run_colab.main(arguments(tmp_path))
    assert error.value.code != 0
    assert (tmp_path / "out/train.log").exists()
    assert "stop" in fake.names()


def test_a_non_empty_output_folder_is_refused_before_any_session(tmp_path, fake):
    (tmp_path / "out").mkdir()
    (tmp_path / "out/old.txt").write_text("kept", encoding="utf-8")
    with pytest.raises(SystemExit):
        run_colab.main(arguments(tmp_path))
    assert fake.calls == []


def test_results_are_split_into_parts_that_join_back(tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    (out / "weights.bin").write_bytes(bytes(range(256)) * 40)
    package(out, tmp_path, part_bytes=100)
    count = int((tmp_path / "parts.txt").read_text())
    assert count > 1
    joined = b"".join(
        (tmp_path / f"results.zip.{index:03}").read_bytes() for index in range(count)
    )
    with zipfile.ZipFile(io.BytesIO(joined)) as archive:
        assert archive.read("weights.bin") == bytes(range(256)) * 40


def test_colab_commands_wait_for_slow_connections_and_cannot_hang(monkeypatch):
    seen = {}

    def run(command, **options):
        seen.update(command=command, **options)

    monkeypatch.setattr(run_colab.subprocess, "run", run)
    run_colab.colab("sessions")
    assert seen["command"] == ["colab", "sessions"]
    assert seen["check"] is True
    # The tool waits 10 seconds for its connection unless told otherwise.
    assert seen["env"]["REQUEST_TIMEOUT"] == "120"
    assert seen["timeout"] == 3 * 60 * 60


def test_a_session_the_owner_started_is_used_and_then_stopped(tmp_path, fake):
    run_colab.main([*arguments(tmp_path), "--session", "mine"])
    assert fake.names() == [
        "upload",
        "exec",
        "download",
        "download",
        "download",
        "stop",
        "usage",
    ]
    assert all(call[1:3] == ("-s", "mine") for call in fake.calls[:-1])


def test_the_stop_hint_names_the_session_in_use(tmp_path, fake, capsys):
    fake.failures["stop"] = RuntimeError("offline")
    run_colab.main([*arguments(tmp_path), "--session", "mine"])
    assert "colab stop -s mine" in capsys.readouterr().out


def test_an_earlier_job_on_the_machine_leaves_nothing_behind(tmp_path, monkeypatch):
    for name in ("out/metrics.json", "job/stale.py", "results.zip.007"):
        (tmp_path / name).parent.mkdir(exist_ok=True)
        (tmp_path / name).write_text("old", encoding="utf-8")
    with zipfile.ZipFile(tmp_path / "job.zip", "w") as bundle:
        bundle.writestr("input.jsonl", "{}")
    monkeypatch.setattr(colab_job, "ROOT", tmp_path)
    monkeypatch.setattr(colab_job.shutil, "which", lambda name: name)
    monkeypatch.setattr(colab_job, "stream", lambda *args, **kwargs: None)
    colab_job.main()
    assert not (tmp_path / "job/stale.py").exists()
    assert not (tmp_path / "results.zip.007").exists()
    with zipfile.ZipFile(tmp_path / "results.zip") as results:
        assert results.namelist() == ["train.log"]


def test_an_interrupted_stop_still_tells_the_owner_how_to_stop(tmp_path, fake, capsys):
    fake.failures["stop"] = KeyboardInterrupt()
    with pytest.raises(KeyboardInterrupt):
        run_colab.main(arguments(tmp_path))
    assert "colab stop -s sentencing" in capsys.readouterr().out


@pytest.mark.parametrize("flag", [True, False])
def test_the_facts_flag_reaches_the_machine(tmp_path, fake, flag):
    extra = ["--facts"] if flag else []
    run_colab.main([*arguments(tmp_path), *extra])
    (exec_call,) = [call for call in fake.calls if call[0] == "exec"]
    if flag:
        assert exec_call[-2:] == ("--env", "TRAIN_FLAGS=--facts")
    else:
        assert "--env" not in exec_call


def test_the_machine_passes_the_training_flags_on(tmp_path, monkeypatch):
    with zipfile.ZipFile(tmp_path / "job.zip", "w") as bundle:
        bundle.writestr("input.jsonl", "{}")
    commands = []
    monkeypatch.setattr(colab_job, "ROOT", tmp_path)
    monkeypatch.setattr(colab_job.shutil, "which", lambda name: name)
    monkeypatch.setattr(
        colab_job, "stream", lambda command, *args, **kwargs: commands.append(command)
    )
    monkeypatch.setenv("TRAIN_FLAGS", "--facts")
    colab_job.main()
    assert commands[-1][-1] == "--facts"


def exec_call(fake):
    index = fake.names().index("exec")
    return fake.calls[index], fake.options[index]


def test_a_named_job_and_its_flags_reach_the_machine(tmp_path, fake):
    run_colab.main(
        [
            *arguments(tmp_path),
            "--job",
            "scripts.text_estimates copy",
            "--flags=--fold 1 --epochs 4",
        ]
    )
    call, _ = exec_call(fake)
    assert "TRAIN_JOB=scripts.text_estimates copy" in call
    assert "TRAIN_FLAGS=--fold 1 --epochs 4" in call


def test_a_long_job_may_run_longer_than_three_hours(tmp_path, fake):
    run_colab.main([*arguments(tmp_path), "--hours", "8"])
    assert exec_call(fake)[1]["limit"] == 8 * 60 * 60


def test_a_large_bundle_travels_in_parts(tmp_path, fake, monkeypatch):
    monkeypatch.setattr(run_colab, "PART_BYTES", 50)
    run_colab.main(arguments(tmp_path))
    targets = [call[-1] for call in fake.calls if call[0] == "upload"]
    assert len(targets) > 1
    assert targets[:2] == ["/content/job.zip.000", "/content/job.zip.001"]
    assert f"JOB_PARTS={len(targets)}" in exec_call(fake)[0]


def test_the_machine_runs_the_named_job_on_a_joined_bundle(tmp_path, monkeypatch):
    whole = tmp_path / "whole.zip"
    with zipfile.ZipFile(whole, "w") as bundle:
        bundle.writestr("input.jsonl", "{}" * 100)
    count = colab_job.split(whole, tmp_path, 40)
    for index in range(count):
        (tmp_path / f"whole.zip.{index:03}").rename(tmp_path / f"job.zip.{index:03}")
    commands = []
    monkeypatch.setattr(colab_job, "ROOT", tmp_path)
    monkeypatch.setattr(colab_job.shutil, "which", lambda name: name)
    monkeypatch.setattr(
        colab_job, "stream", lambda command, *a, **k: commands.append(command)
    )
    monkeypatch.setenv("JOB_PARTS", str(count))
    monkeypatch.setenv("TRAIN_JOB", "scripts.text_estimates main")
    colab_job.main()
    assert (tmp_path / "job/input.jsonl").read_text() == "{}" * 100
    assert commands[-1][2:6] == ["-m", "scripts.text_estimates", "main", "input.jsonl"]
    assert "TRAIN_JOB" not in colab_job.os.environ
    assert "JOB_PARTS" not in colab_job.os.environ


def test_a_kept_session_stays_after_a_good_run(tmp_path, fake, capsys):
    run_colab.main([*arguments(tmp_path), "--session", "mine", "--keep"])
    assert "stop" not in fake.names()
    assert "colab stop -s mine" in capsys.readouterr().out


def test_a_failed_job_stops_the_session_even_if_it_was_to_be_kept(tmp_path, fake):
    fake.results = ["train.log"]
    with pytest.raises(SystemExit):
        run_colab.main([*arguments(tmp_path), "--keep"])
    assert "stop" in fake.names()


@pytest.mark.parametrize("failure", [RuntimeError("boom"), KeyboardInterrupt()])
def test_an_interrupted_run_stops_a_session_that_was_to_be_kept(
    tmp_path, fake, failure
):
    fake.failures["exec"] = failure
    with pytest.raises(type(failure)):
        run_colab.main([*arguments(tmp_path), "--keep"])
    assert "stop" in fake.names()
