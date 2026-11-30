import re

import pytest

from src.pipeline import source
from src.pipeline.text import java_pattern


def test_flags_and_named_groups_are_translated():
    pattern = re.compile(r"(?P<extra_months>\d+) tháng", re.IGNORECASE | re.MULTILINE)
    assert java_pattern(pattern) == r"(?Udium)(\d+) tháng"


def test_a_case_sensitive_pattern_gets_no_case_flag():
    assert java_pattern(re.compile(r"\bTổ\s+(?:một)")) == r"(?Ud)\bTổ\s+(?:một)"


def test_the_corpus_is_pinned():
    assert source.REVISION == "8ace3afc9c974afd51e12dccbefd4b3ba54ce1ec"
    assert len(source.URLS) == 16
    assert source.URLS[0].endswith(
        f"{source.REVISION}/documents-00000-of-00016.parquet"
    )


def test_fetch_downloads_missing_files_only(tmp_path, monkeypatch):
    urls = ["https://example.test/a.parquet", "https://example.test/b.parquet"]
    monkeypatch.setattr(source, "URLS", urls)
    (tmp_path / "a.parquet").write_bytes(b"kept")
    fetched = []

    def download(url, target):
        fetched.append(url)
        with open(target, "wb") as stream:
            stream.write(b"new")

    monkeypatch.setattr(source, "urlretrieve", download)
    paths = source.fetch(tmp_path)
    assert paths == [tmp_path / "a.parquet", tmp_path / "b.parquet"]
    assert fetched == urls[1:]
    assert paths[0].read_bytes() == b"kept" and paths[1].read_bytes() == b"new"


def test_an_interrupted_download_is_not_kept(tmp_path, monkeypatch):
    monkeypatch.setattr(source, "URLS", ["https://example.test/a.parquet"])

    def fail(url, target):
        with open(target, "wb") as stream:
            stream.write(b"half")
        raise OSError("connection lost")

    monkeypatch.setattr(source, "urlretrieve", fail)
    with pytest.raises(OSError):
        source.fetch(tmp_path)
    assert not (tmp_path / "a.parquet").exists()
