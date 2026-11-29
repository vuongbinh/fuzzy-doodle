"""Export extraction candidates or assemble reviewer-approved modeling rows."""

import argparse
import hashlib
import json
import unicodedata
from datetime import date
from pathlib import Path

from src.sentencing_checks import is_count, is_finite_number, is_text
from src.sentencing_extract import extract, ruling_start


def read_jsonl(path: Path):
    with path.open(encoding="utf-8-sig") as handle:
        for line in handle:
            if line.strip():
                yield json.loads(line)


def write_jsonl(path: Path, rows) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False, allow_nan=False) + "\n")
    temporary.replace(path)


def candidates(documents):
    for doc in documents:
        markdown = unicodedata.normalize("NFC", doc["markdown"])
        start = ruling_start(markdown)
        yield {
            "doc_name": doc["doc_name"],
            "issued_date": doc["issued_date"],
            "court": doc["court"],
            "ruling_found": start is not None,
            "suggestions": extract(markdown),
        }


def model_row(annotation, issued_date):
    """Validate one annotation and assemble the fields a model may use."""
    doc_name = annotation["doc_name"]
    defendant_id = annotation["defendant_id"]
    if not is_text(defendant_id):
        raise ValueError(f"Missing defendant ID in {doc_name}")
    row = {
        "doc_name": doc_name,
        "defendant_id": defendant_id.strip(),
        "issued_date": issued_date,
    }
    for field in ("province", "offense", "article", "text"):
        value = annotation[field]
        if not is_text(value):
            raise ValueError(f"Missing {field} in {doc_name}")
        row[field] = value.strip()
    if "?" in row["article"]:
        raise ValueError(f"Unresolved law code year in article of {doc_name}")
    months = annotation["months"]
    if not is_finite_number(months) or months <= 0:
        raise ValueError(f"Invalid prison duration in {doc_name}")
    row["months"] = months
    for field in ("aggravating_count", "mitigating_count"):
        value = annotation.get(field)
        if value is not None:
            if not is_count(value):
                raise ValueError(f"Invalid {field} in {doc_name}")
            row[field] = value
    return row


def modeling_rows(documents, annotations):
    dates = {}
    content_hashes = {}
    for doc in documents:
        doc_name = doc["doc_name"]
        if doc_name in dates:
            raise ValueError(f"Duplicate source judgment {doc_name}")
        dates[doc_name] = date.fromisoformat(doc["issued_date"]).isoformat()
        if doc.get("markdown"):
            content_hashes[doc_name] = hashlib.sha256(doc["markdown"].encode()).digest()

    seen = set()
    content_owners = {}
    for annotation in annotations:
        if annotation.get("approved") is not True:
            continue
        doc_name = annotation["doc_name"]
        content_hash = content_hashes.get(doc_name)
        if (
            content_hash is not None
            and content_owners.setdefault(content_hash, doc_name) != doc_name
        ):
            raise ValueError(
                f"Approved judgments have duplicate full text at {doc_name}"
            )
        row = model_row(annotation, dates[doc_name])
        key = (doc_name, row["defendant_id"])
        if key in seen:
            raise ValueError(f"Duplicate defendant in {doc_name}")
        seen.add(key)
        yield dict(row, reviewed=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("documents", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--annotations", type=Path)
    args = parser.parse_args()
    documents = read_jsonl(args.documents)
    rows = (
        modeling_rows(documents, read_jsonl(args.annotations))
        if args.annotations
        else candidates(documents)
    )
    write_jsonl(args.output, rows)


if __name__ == "__main__":
    main()
