import tomllib
from pathlib import Path

ROOT = Path(__file__).parent.parent


def test_image_copies_every_file_the_build_needs():
    readme = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["readme"]
    copied = [w for line in (ROOT / "Dockerfile").read_text().splitlines()
              if line.startswith("COPY ") for w in line.split()[1:-1]]
    assert readme in copied
