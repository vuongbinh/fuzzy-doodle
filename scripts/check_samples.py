"""Draw samples for the owner to check by hand, and score what they filled in."""

import argparse
import json
import random
from pathlib import Path

import numpy as np

from scripts.prepare_sentencing import read_jsonl, write_jsonl
from scripts.sample_review import write_texts
from scripts.select_unreviewed import OFFENSES
from src.sentencing_checks import is_finite_number, is_text
from src.sentencing_features import extract_facts


SEED = 42


def _pick(rows, size: int) -> list[dict]:
    ordered = sorted(rows, key=lambda row: row["doc_name"])
    return random.Random(SEED).sample(ordered, min(size, len(ordered)))


def label_sample(rows, documents, output_dir: Path, size: int) -> list[dict]:
    """Show whole judgments so that sentence and article can be verified."""
    picked = _pick(rows, size)
    wanted = {row["doc_name"] for row in picked}
    sources = {doc["doc_name"]: doc for doc in documents if doc["doc_name"] in wanted}
    missing = wanted - sources.keys()
    if missing:
        raise ValueError(f"No source document for {sorted(missing)[:5]}")
    files = write_texts(output_dir, [sources[row["doc_name"]] for row in picked])
    return [
        {
            "doc_name": row["doc_name"],
            "file": file,
            "months": row["months"],
            "article": row["article"],
            "reviewed_months": None,
            "reviewed_article": None,
        }
        for row, file in zip(picked, files, strict=True)
    ]


def fact_sample(rows, output_dir: Path, size: int) -> list[dict]:
    """Show the facts text the model reads beside what was extracted from it."""
    picked = _pick(rows, size)
    files = write_texts(output_dir, [{"markdown": row["text"]} for row in picked])
    return [
        {
            "doc_name": row["doc_name"],
            "file": file,
            "facts": extract_facts(row["text"]),
            "correct": None,
        }
        for row, file in zip(picked, files, strict=True)
    ]


def article_without_year(code: str) -> str:
    """The article without the year of the law code."""
    return code.split(":")[-1].strip()


def score_labels(labels, residuals) -> dict:
    """Label error rates, and model errors against the reviewed terms.

    `reviewed_months` of 0 means the judgment has no qualifying prison term.
    """
    predictions = {row["doc_name"]: row["predictions"] for row in residuals}
    wrong = []
    scored = []
    for row in labels:
        doc_name = row["doc_name"]
        months, article = row["reviewed_months"], row["reviewed_article"]
        if not (is_finite_number(months) and months >= 0 and is_text(article)):
            raise ValueError(f"Unreviewed row {doc_name}")
        if doc_name not in predictions:
            raise ValueError(f"No prediction for {doc_name}")
        wrong.append(
            (
                months != row["months"],
                article_without_year(article) != article_without_year(row["article"]),
            )
        )
        if months > 0:
            studied = article_without_year(article).split(".")[0] in OFFENSES
            scored.append((studied, months, predictions[doc_name]))
    if not wrong:
        raise ValueError("No reviewed rows")
    months_wrong, article_wrong = np.array(wrong).T

    def errors(items):
        models = items[0][2] if items else {}
        return {
            "defendants": len(items),
            "mae_months": {
                model: float(
                    np.mean([abs(months - p[model]) for _, months, p in items])
                )
                for model in models
            },
        }

    return {
        "reviewed": len(wrong),
        "wrong_months_share": float(months_wrong.mean()),
        "wrong_article_share": float(article_wrong.mean()),
        "wrong_either_share": float((months_wrong | article_wrong).mean()),
        "all": errors(scored),
        "studied_articles": errors([item for item in scored if item[0]]),
    }


def score_facts(rows) -> dict:
    for row in rows:
        if type(row["correct"]) is not bool:
            raise ValueError(f"Unreviewed row {row['doc_name']}")
    if not rows:
        raise ValueError("No reviewed rows")
    return {
        "reviewed": len(rows),
        "correct_share": float(np.mean([row["correct"] for row in rows])),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    labels = commands.add_parser("labels", help="Sample cases to verify their labels")
    labels.add_argument("rows", type=Path)
    labels.add_argument("documents", type=Path)
    labels.add_argument("output_dir", type=Path)
    labels.add_argument("--size", type=int, default=100)
    facts = commands.add_parser("facts", help="Sample cases to verify their facts")
    facts.add_argument("rows", type=Path)
    facts.add_argument("output_dir", type=Path)
    facts.add_argument("--size", type=int, default=50)
    scored_labels = commands.add_parser("score-labels")
    scored_labels.add_argument("labels", type=Path)
    scored_labels.add_argument("residuals", type=Path)
    scored_facts = commands.add_parser("score-facts")
    scored_facts.add_argument("facts", type=Path)
    for command in (scored_labels, scored_facts):
        command.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)

    sampling = args.command in ("labels", "facts")
    target = args.output_dir / f"{args.command}.jsonl" if sampling else args.output
    if target.exists():
        parser.error(f"{target} exists and may hold your review; choose another path")
    if sampling and args.size < 1:
        parser.error("--size must be positive")
    try:
        if args.command == "labels":
            rows = label_sample(
                list(read_jsonl(args.rows)),
                read_jsonl(args.documents),
                args.output_dir,
                args.size,
            )
        elif args.command == "facts":
            rows = fact_sample(list(read_jsonl(args.rows)), args.output_dir, args.size)
        elif args.command == "score-labels":
            result = score_labels(
                list(read_jsonl(args.labels)), list(read_jsonl(args.residuals))
            )
        else:
            result = score_facts(list(read_jsonl(args.facts)))
    except (KeyError, OSError, ValueError) as error:
        parser.error(str(error))
    if sampling:
        write_jsonl(target, rows)
    else:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
