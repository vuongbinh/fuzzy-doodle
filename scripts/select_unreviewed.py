"""Select unreviewed drafts for a preliminary run, counting every dropped draft."""

import argparse
import hashlib
import json
import re
from collections import Counter
from datetime import date
from pathlib import Path

from scripts.prepare_sentencing import model_row, read_jsonl, write_jsonl
from src.sentencing_extract import name_key


OFFENSES = {
    "249": "tàng trữ trái phép chất ma túy",
    "173": "trộm cắp tài sản",
}
_ARTICLE = re.compile(r"BLHS(\?|\d{4}):(\d+)(\.\d+)?")


def _offense_key(offense):
    """Ignore spacing, punctuation, a leading "tội" and the two spellings of "túy"."""
    key = re.sub(r"\W", "", name_key(offense))
    return key.removeprefix("tội").replace("uý", "úy")


def select(drafts, documents, counts: Counter, preferred=frozenset()):
    """Of drafts with identical text keep a preferred judgment, else the earliest."""
    wanted = {}
    for draft in drafts:
        if draft["doc_name"] in wanted:
            raise ValueError(f"Second draft for judgment {draft['doc_name']}")
        wanted[draft["doc_name"]] = draft

    sources = {}
    for doc in documents:
        doc_name = doc["doc_name"]
        if doc_name not in wanted:
            continue
        if doc_name in sources:
            raise ValueError(f"Duplicate source judgment {doc_name}")
        sources[doc_name] = (
            date.fromisoformat(doc["issued_date"]).isoformat(),
            hashlib.sha256(doc["markdown"].encode()).digest(),
        )

    kept = []
    for doc_name, draft in wanted.items():
        if doc_name not in sources:
            raise ValueError(f"No source document for judgment {doc_name}")
        article = _ARTICLE.fullmatch(draft["article"])
        if not article or article[2] not in OFFENSES:
            counts["other_article"] += 1
            continue
        year, number, clause = article.groups()
        if year not in ("?", "2015"):
            counts["other_code_year"] += 1
            continue
        if _offense_key(draft["offense"]) != _offense_key(OFFENSES[number]):
            counts["offence_mismatch"] += 1
            continue
        issued_date, content = sources[doc_name]
        canonical = dict(
            draft,
            offense=OFFENSES[number],
            article=f"BLHS2015:{number}{clause or ''}",
        )
        row = dict(model_row(canonical, issued_date), reviewed=False)
        kept.append((issued_date, doc_name, content, year == "?", row))

    chosen, seen_content = [], set()
    for item in sorted(kept, key=lambda item: (item[1] not in preferred, item[:2])):
        content, year_filled = item[2], item[3]
        if content in seen_content:
            counts["duplicate_text"] += 1
            continue
        seen_content.add(content)
        counts["selected"] += 1
        if year_filled:
            counts["code_year_filled"] += 1
        chosen.append(item)
    return [item[4] for item in sorted(chosen, key=lambda item: item[:2])]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("drafts", type=Path)
    parser.add_argument("documents", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--summary", required=True, type=Path)
    args = parser.parse_args(argv)
    counts = Counter()
    rows = select(read_jsonl(args.drafts), read_jsonl(args.documents), counts)
    write_jsonl(args.output, rows)
    args.summary.parent.mkdir(parents=True, exist_ok=True)
    args.summary.write_text(json.dumps(counts, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
