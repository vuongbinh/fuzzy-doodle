from pathlib import Path
from harness.state.hashing import hash_artifacts, sha256_file


def test_sha256_file_same_content_same_digest(tmp_path: Path):
    a = tmp_path / "a.txt"; b = tmp_path / "b.txt"; c = tmp_path / "c.txt"
    a.write_text("same", encoding="utf-8")
    b.write_text("same", encoding="utf-8")
    c.write_text("different", encoding="utf-8")
    assert sha256_file(a) == sha256_file(b)
    assert sha256_file(a).startswith("sha256:")
    assert sha256_file(a) != sha256_file(c)


def test_hash_artifacts_uses_names(tmp_path: Path):
    spec = tmp_path / "spec.md"; spec.write_text("x", encoding="utf-8")
    result = hash_artifacts({"spec": spec})
    assert set(result) == {"spec"}
    assert result["spec"].startswith("sha256:")
