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


def test_pick_passes_choices_and_skips_existing(monkeypatch, make_problem):
    seen = []

    def fake_pick(difficulty, category, topic, skip_slugs):
        seen.append((difficulty, category, topic, skip_slugs))
        return make_problem()

    monkeypatch.setattr(cli, "pick", fake_pick)
    assert cli.main(["pick", "--difficulty", "easy", "--topic", "array"]) == 0
    assert cli.main(["pick"]) == 0
    assert seen == [("easy", None, "array", set()), (None, None, None, {"two-sum"})]


def test_pick_rejects_unknown_category():
    with pytest.raises(SystemExit) as exit_info:
        cli.main(["pick", "--category", "shell"])
    assert exit_info.value.code != 0


def test_bad_pick_option_is_one_line(capsys, tmp_path):
    with pytest.raises(SystemExit):
        cli.main(["pick", "--difficulty", "extreme"])
    assert capsys.readouterr().err.count("\n") == 1
    assert not (tmp_path / "problems").exists()


def test_pick_failure_is_one_sentence_and_writes_nothing(monkeypatch, capsys, tmp_path):
    def fail(*choices):
        raise LeetCodeError("Nothing new matches those choices. Try widening them.")

    monkeypatch.setattr(cli, "pick", fail)
    assert cli.main(["pick"]) == 1
    assert capsys.readouterr().err == "Nothing new matches those choices. Try widening them.\n"
    assert not (tmp_path / "problems").exists()


def test_help_shows_both_forms(capsys):
    assert cli.main(["--help"]) == 0
    out = capsys.readouterr().out
    assert "leetcode <problem-url>" in out and "leetcode pick" in out


def test_pick_help_lists_options(capsys):
    with pytest.raises(SystemExit) as exit_info:
        cli.main(["pick", "--help"])
    assert exit_info.value.code == 0
    out = capsys.readouterr().out
    assert all(option in out for option in ("--difficulty", "--category", "--topic"))
