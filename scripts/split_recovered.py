"""Split recovered cases into extra training rows and a locked later test."""

import argparse
import json
from collections import Counter
from itertools import chain
from pathlib import Path

from scripts.prepare_sentencing import read_jsonl, write_jsonl
from scripts.select_unreviewed import select
from scripts.train_sentencing import TEST_START


def split(used_rows, drafts, documents, counts: Counter):
    """Keep the used rows; new cases before TEST_START train, later ones are locked."""
    used = {row["doc_name"] for row in used_rows}
    rows = select(drafts, documents, counts, preferred=used)
    lost = used - {row["doc_name"] for row in rows}
    if lost:
        raise ValueError(f"Used judgments no longer selected: {sorted(lost)[:5]}")
    new = [row for row in rows if row["doc_name"] not in used]
    first_locked = TEST_START.isoformat()
    train = [*used_rows, *(row for row in new if row["issued_date"] < first_locked)]
    locked = [row for row in new if row["issued_date"] >= first_locked]
    return sorted(train, key=lambda row: (row["issued_date"], row["doc_name"])), locked


def _describe(rows):
    counts = Counter(f"{row['offense']} {row['issued_date'][:4]}" for row in rows)
    return {"rows": len(rows), **dict(sorted(counts.items()))}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("used", type=Path, help="Model rows already used")
    parser.add_argument("drafts", type=Path, help="The drafts those rows came from")
    parser.add_argument("recovered", type=Path, help="Drafts from unmapped courts")
    parser.add_argument("documents", type=Path)
    parser.add_argument("train", type=Path)
    parser.add_argument("locked", type=Path)
    parser.add_argument("--summary", required=True, type=Path)
    args = parser.parse_args(argv)
    # A locked test that could be rewritten would not be locked.
    for output in (args.train, args.locked):
        if output.exists():
            parser.error(f"{output} already exists")
    counts = Counter()
    try:
        train, locked = split(
            list(read_jsonl(args.used)),
            chain(read_jsonl(args.drafts), read_jsonl(args.recovered)),
            read_jsonl(args.documents),
            counts,
        )
    except ValueError as error:
        parser.error(str(error))
    write_jsonl(args.train, train)
    write_jsonl(args.locked, locked)
    summary = {
        "selection": counts,
        "files": {"train": _describe(train), "locked": _describe(locked)},
    }
    args.summary.parent.mkdir(parents=True, exist_ok=True)
    args.summary.write_text(
        json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
