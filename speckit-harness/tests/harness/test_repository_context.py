from pathlib import Path
import subprocess

from harness.context.repository import build_repository_index
from harness.context.compression import compress_diagnostics


def test_repository_index_captures_roots_configs_and_git_head(tmp_path: Path):
    (tmp_path / "src").mkdir(); (tmp_path / "tests").mkdir()
    (tmp_path / "pyproject.toml").write_text("[project]\nname='x'\nversion='0.1'\n", encoding="utf-8")
    subprocess.run(["git", "init"], cwd=tmp_path, check=True, capture_output=True)
    subprocess.run(["git", "-c", "user.name=T", "-c", "user.email=t@x", "add", "."], cwd=tmp_path, check=True)
    subprocess.run(["git", "-c", "user.name=T", "-c", "user.email=t@x", "commit", "-m", "init"], cwd=tmp_path, check=True, capture_output=True)
    index = build_repository_index(tmp_path)
    assert "src" in index.source_roots
    assert "tests" in index.test_roots
    assert "pyproject.toml" in index.relevant_configs
    assert index.git_head


def test_compress_diagnostics_is_bounded_and_preserves_tail():
    text = "\n".join(f"line {i}" for i in range(500)) + "\nERROR final failure"
    result = compress_diagnostics(text, max_lines=20)
    assert len(result.splitlines()) <= 20
    assert "ERROR final failure" in result
