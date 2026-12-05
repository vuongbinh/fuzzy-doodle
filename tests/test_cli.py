import pytest

from leetcode import cli
from leetcode.client import LeetCodeError

URL = "https://leetcode.com/problems/two-sum/"


@pytest.fixture(autouse=True)
def in_tmp(monkeypatch, tmp_path, make_problem):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(cli, "fetch_problem", lambda slug: make_problem())


def test_url_creates_notebook(capsys, tmp_path):
    assert cli.main([URL]) == 0
    out = capsys.readouterr().out
    assert "1. Two Sum" in out and "problems/0001-two-sum.ipynb" in out
    assert any(cheer in out for cheer in cli.CHEERS)
    assert (tmp_path / "problems/0001-two-sum.ipynb").exists()


def test_second_run_reports_existing(capsys):
    cli.main([URL])
    capsys.readouterr()
    assert cli.main([URL]) == 0
    assert "already" in capsys.readouterr().out


def test_failure_is_one_sentence_and_writes_nothing(monkeypatch, capsys, tmp_path):
    def fail(slug):
        raise LeetCodeError("That is a paid problem.")

    monkeypatch.setattr(cli, "fetch_problem", fail)
    assert cli.main([URL]) == 1
    assert capsys.readouterr().err == "That is a paid problem.\n"
    assert not (tmp_path / "problems").exists()


def test_unwritable_folder_is_one_sentence(capsys, tmp_path):
    (tmp_path / "problems").write_text("a file, not a folder")
    assert cli.main([URL]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.startswith("Could not write the notebook")
    assert captured.err.count("\n") == 1


def test_unencodable_text_is_one_sentence(monkeypatch, capsys, make_problem):
    monkeypatch.setattr(cli, "fetch_problem", lambda slug: make_problem(content="\ud800"))
    assert cli.main([URL]) == 1
    assert capsys.readouterr().err.count("\n") == 1


@pytest.mark.parametrize("argv", [[], [URL, URL]])
def test_wrong_argument_count_shows_usage(argv, capsys, tmp_path):
    assert cli.main(argv) != 0
    assert capsys.readouterr().err == "Usage: leetcode <problem-url>\n"
    assert not (tmp_path / "problems").exists()
