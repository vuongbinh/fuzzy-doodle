from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import subprocess


@dataclass(slots=True)
class RepositoryIndex:
    source_roots: list[str] = field(default_factory=list)
    test_roots: list[str] = field(default_factory=list)
    frameworks: list[str] = field(default_factory=list)
    relevant_configs: list[str] = field(default_factory=list)
    git_head: str | None = None


_SOURCE_NAMES = ("src", "app", "lib", "backend", "frontend")
_TEST_NAMES = ("tests", "test", "e2e", "spec")
_CONFIG_NAMES = ("pyproject.toml", "package.json", "pytest.ini", "tox.ini", "playwright.config.ts", "playwright.config.js", "requirements.txt")


def build_repository_index(project_root: Path) -> RepositoryIndex:
    source_roots = [name for name in _SOURCE_NAMES if (project_root / name).is_dir()]
    test_roots = [name for name in _TEST_NAMES if (project_root / name).is_dir()]
    configs = [name for name in _CONFIG_NAMES if (project_root / name).is_file()]
    frameworks: list[str] = []
    if "pyproject.toml" in configs or "pytest.ini" in configs:
        frameworks.append("pytest")
    if any(name.startswith("playwright") for name in configs):
        frameworks.append("playwright")
    try:
        cp = subprocess.run(["git", "rev-parse", "HEAD"], cwd=project_root, capture_output=True, text=True, timeout=5, check=False)
        git_head = cp.stdout.strip() if cp.returncode == 0 else None
    except OSError:
        git_head = None
    return RepositoryIndex(source_roots, test_roots, frameworks, configs, git_head)
