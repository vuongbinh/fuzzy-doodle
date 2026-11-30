"""The pinned public corpus, and its download."""

from pathlib import Path
from urllib.request import urlretrieve


REVISION = "8ace3afc9c974afd51e12dccbefd4b3ba54ce1ec"
ROOT = f"https://huggingface.co/datasets/tmquan/cbba-toaan-gov-vn/resolve/{REVISION}"
URLS = [f"{ROOT}/documents-{i:05d}-of-00016.parquet" for i in range(16)]


def fetch(target: Path) -> list[Path]:
    """Download the corpus files that are not already complete."""
    target.mkdir(parents=True, exist_ok=True)
    paths = []
    for url in URLS:
        path = target / url.rsplit("/", 1)[1]
        if not path.exists():
            print(f"Downloading {path.name}", flush=True)
            # The final name appears only once the whole file has arrived.
            partial = path.with_suffix(".partial")
            urlretrieve(url, partial)
            partial.replace(path)
        paths.append(path)
    return paths
