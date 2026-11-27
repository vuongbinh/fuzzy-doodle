"""Our own record of collected articles. LightRAG only ever sees article ids."""

import hashlib
import sqlite3
from dataclasses import astuple, dataclass, fields
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

TRACKING_PARAMETERS = {"fbclid", "gclid"}


def canonical_url(url: str) -> str:
    """Return the URL without its fragment and tracking parameters."""
    parts = urlsplit(url.strip())
    query = [
        (key, value)
        for key, value in parse_qsl(parts.query, keep_blank_values=True)
        if not key.startswith("utm_") and key not in TRACKING_PARAMETERS
    ]
    return urlunsplit(
        (
            parts.scheme.lower(),
            parts.netloc.lower(),
            parts.path,
            urlencode(query),
            "",
        )
    )


def article_id(url: str) -> str:
    """Return the stable id of the article at this URL."""
    digest = hashlib.sha256(canonical_url(url).encode("utf-8")).hexdigest()
    return f"art-{digest[:20]}"


@dataclass(frozen=True)
class Article:
    """One collected article. `published` is YYYY-MM-DD or empty."""

    id: str
    url: str
    title: str
    outlet: str
    published: str
    text: str
    status: str = "pending"


COLUMNS = ", ".join(field.name for field in fields(Article))
PLACEHOLDERS = ", ".join("?" for _ in fields(Article))


class ArticleStore:
    """Articles in a SQLite file, in the order they were added."""

    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(path)
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS articles ("
            "id TEXT PRIMARY KEY, url TEXT NOT NULL, title TEXT NOT NULL, "
            "outlet TEXT NOT NULL, published TEXT NOT NULL, text TEXT NOT NULL, "
            "status TEXT NOT NULL)"
        )
        # Pages with too little text, so they are not downloaded again.
        self._db.execute("CREATE TABLE IF NOT EXISTS skipped (id TEXT PRIMARY KEY)")
        self._db.commit()

    def add(self, article: Article) -> bool:
        """Store a new article. Return False if its id is already stored."""
        with self._db:
            cursor = self._db.execute(
                f"INSERT OR IGNORE INTO articles ({COLUMNS}) VALUES ({PLACEHOLDERS})",
                astuple(article),
            )
        return cursor.rowcount == 1

    def get(self, article_id: str) -> Article | None:
        row = self._db.execute(
            f"SELECT {COLUMNS} FROM articles WHERE id = ?", (article_id,)
        ).fetchone()
        return Article(*row) if row else None

    def has_url(self, url: str) -> bool:
        return self.get(article_id(url)) is not None

    def mark_skipped(self, url: str) -> None:
        with self._db:
            self._db.execute(
                "INSERT OR IGNORE INTO skipped (id) VALUES (?)", (article_id(url),)
            )

    def is_skipped(self, url: str) -> bool:
        row = self._db.execute(
            "SELECT 1 FROM skipped WHERE id = ?", (article_id(url),)
        ).fetchone()
        return row is not None

    def by_status(self, *statuses: str) -> list[Article]:
        marks = ", ".join("?" for _ in statuses)
        rows = self._db.execute(
            f"SELECT {COLUMNS} FROM articles WHERE status IN ({marks}) ORDER BY rowid",
            statuses,
        )
        return [Article(*row) for row in rows]

    def set_status(self, article_id: str, status: str) -> None:
        with self._db:
            self._db.execute(
                "UPDATE articles SET status = ? WHERE id = ?", (status, article_id)
            )

    def count(self, status: str | None = None) -> int:
        query, values = "SELECT COUNT(*) FROM articles", ()
        if status is not None:
            query, values = f"{query} WHERE status = ?", (status,)
        return self._db.execute(query, values).fetchone()[0]

    def close(self) -> None:
        self._db.close()
