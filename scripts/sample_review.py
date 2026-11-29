"""Draw judgments mentioning a studied offence for a hand check of the extractor."""

import argparse
import hashlib
import heapq
import re
import unicodedata
from pathlib import Path

from scripts.prepare_sentencing import read_jsonl, write_jsonl
from scripts.select_unreviewed import OFFENSES
from src.sentencing_extract import extract


_MENTION = re.compile(
    "|".join(
        r"\s+".join(name.split()).replace("túy", "t(?:úy|uý)")
        for name in OFFENSES.values()
    ),
    re.IGNORECASE,
)


def sample(documents, size: int) -> list[dict]:
    """Pick mentioning judgments year by year in a fixed pseudo-random order."""
    years, seen = {}, set()
    for doc in documents:
        if not _MENTION.search(unicodedata.normalize("NFC", doc["markdown"])):
            continue
        doc_name = doc["doc_name"]
        if doc_name in seen:
            raise ValueError(f"Duplicate source judgment {doc_name}")
        seen.add(doc_name)
        rank = int.from_bytes(hashlib.sha256(doc_name.encode()).digest())
        # A max-heap on the negated rank keeps each year's `size` smallest hashes.
        kept = years.setdefault(doc["issued_date"][:4], [])
        entry = (-rank, doc_name, doc)
        if len(kept) < size:
            heapq.heappush(kept, entry)
        else:
            heapq.heappushpop(kept, entry)

    queues = [sorted(years[year]) for year in sorted(years)]
    picked = []
    while len(picked) < size and any(queues):
        for queue in queues:
            if queue and len(picked) < size:
                # The smallest hash has the largest negated rank, at the end.
                picked.append(queue.pop()[2])
    return picked


def write_texts(output_dir: Path, documents: list[dict]) -> list[str]:
    """Save each document's text as a numbered file; return the relative names."""
    (output_dir / "texts").mkdir(parents=True, exist_ok=True)
    files = []
    for number, doc in enumerate(documents, 1):
        files.append(f"texts/{number:03}.md")
        (output_dir / files[-1]).write_text(doc["markdown"], encoding="utf-8")
    return files


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("documents", type=Path)
    parser.add_argument("drafts", type=Path)
    parser.add_argument("output_dir", type=Path)
    parser.add_argument("--size", type=int, default=200)
    args = parser.parse_args(argv)
    if args.size < 1:
        parser.error("--size must be positive")
    gold_path = args.output_dir / "review-gold.jsonl"
    if gold_path.exists():
        parser.error(
            f"{gold_path} exists and may hold your review; choose another path"
        )

    picked = sample(read_jsonl(args.documents), args.size)
    names = {doc["doc_name"] for doc in picked}
    drafts = {
        draft["doc_name"]: {
            key: value
            for key, value in draft.items()
            if key not in ("evidence", "text")
        }
        for draft in read_jsonl(args.drafts)
        if draft["doc_name"] in names
    }
    files = write_texts(args.output_dir, picked)
    write_jsonl(args.output_dir / "review-sample.jsonl", picked)
    gold = []
    for doc, file in zip(picked, files, strict=True):
        gold.append(
            {
                "doc_name": doc["doc_name"],
                "file": file,
                "issued_date": doc["issued_date"],
                "expected_terms": None,
                "extractor_found": [
                    {"defendant": term["defendant"], "months": term["months"]}
                    for term in extract(doc["markdown"])
                ],
                "draft": drafts.get(doc["doc_name"]),
            }
        )
    write_jsonl(gold_path, gold)


if __name__ == "__main__":
    main()
