"""Draw the blank hand-label sheet of the pipeline and score the finished labels."""

import argparse
import json
from pathlib import Path

import numpy as np

from scripts.check_samples import article_without_year
from scripts.prepare_sentencing import read_jsonl, write_jsonl
from scripts.sample_review import write_texts
from src.sentencing_checks import is_finite_number, is_text


TYPES = ("prison", "suspended", "community", "fine", "other")
# Only these kinds of sentence may come without a number of months.
UNTIMED = ("fine", "other")
FIELDS = ("article", "type", "months")


def sheet(samples: list[dict], output_dir: Path) -> list[dict]:
    """Write each judgment and its model text; return rows with nothing filled in."""
    judgments = write_texts(output_dir / "judgments", samples)
    texts = write_texts(
        output_dir / "model-text",
        [
            {
                "markdown": "\n\n".join(
                    f"--- text {number} ---\n{text}"
                    for number, text in enumerate(sample["texts"], 1)
                )
            }
            for sample in samples
        ],
    )
    return [
        {
            "doc_name": sample["doc_name"],
            "judgment_file": f"judgments/{judgment}",
            "text_file": f"model-text/{text}",
            "defendants": [],
            "leaked_outcome": None,
        }
        for sample, judgment, text in zip(samples, judgments, texts, strict=True)
    ]


def _labels(row: dict) -> list[tuple]:
    """The text number and (article, type, months) of each label, if complete."""
    unfinished = ValueError(f"Unreviewed row {row['doc_name']}")
    entries = row.get("defendants")
    if not entries or type(row.get("leaked_outcome")) is not bool:
        raise unfinished
    labels = []
    for item in entries:
        article, kind = item.get("article"), item.get("sentence_type")
        months, text = item.get("months"), item.get("text")
        timed = is_finite_number(months) and months >= 0
        # `text` must be written, as a number or as null.
        if "text" not in item or not (text is None or type(text) is int):
            raise unfinished
        if not (is_text(article) and kind in TYPES):
            raise unfinished
        if not (timed or (months is None and kind in UNTIMED)):
            raise unfinished
        labels.append((text, (article_without_year(article), kind, months)))
    return labels


def score(sheet_rows: list[dict], predicted: list[dict]) -> dict:
    """How often the pipeline agrees with the labels, defendant by defendant.

    A label's `text` is the number of the model text about that defendant; text N
    belongs to the judgment's N-th pipeline row. Labelled defendants without a
    text are first explained by those the pipeline counted as left out, then are
    missing.
    """
    rows, left_out = {}, {}
    for item in predicted:
        found = rows.setdefault(item["doc_name"], [])
        if "left_out" in item:
            left_out[item["doc_name"]] = left_out.get(item["doc_name"], 0) + 1
        else:
            article = article_without_year(item["article"])
            values = (article, item["sentence_type"], item["months"])
            found.append((int(item["defendant_id"]), values))
    agreed = []
    labelled = missing = extra = explained = 0
    leaked = []
    for row in sheet_rows:
        doc_name = row["doc_name"]
        labels = _labels(row)
        if doc_name not in rows:
            raise ValueError(f"No prediction for {doc_name}")
        found = [values for _, values in sorted(rows[doc_name])]
        used = [text for text, _ in labels if text is not None]
        if len(set(used)) != len(used) or not all(
            1 <= text <= len(found) for text in used
        ):
            raise ValueError(f"Wrong text number in row {doc_name}")
        agreed += [
            [a == b for a, b in zip(values, found[text - 1])]
            for text, values in labels
            if text is not None
        ]
        unpaired = len(labels) - len(used)
        counted = min(unpaired, left_out.get(doc_name, 0))
        labelled += len(labels)
        explained += counted
        missing += unpaired - counted
        extra += len(found) - len(used)
        leaked.append(row["leaked_outcome"])
    if not agreed:
        raise ValueError("No labelled defendant has a pipeline row")
    shares = np.array(agreed)
    return {
        "judgments": len(sheet_rows),
        "defendants_labelled": labelled,
        "compared": len(agreed),
        **{
            f"{name}_correct": float(shares[:, i].mean())
            for i, name in enumerate(FIELDS)
        },
        "all_correct": float(shares.all(axis=1).mean()),
        "missing": missing,
        "extra": extra,
        "left_out": explained,
        "leaked_share": float(np.mean(leaked)),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    blank = commands.add_parser("sheet", help="Make the blank sheet and its files")
    blank.add_argument("samples", type=Path)
    blank.add_argument("output_dir", type=Path)
    scoring = commands.add_parser("score", help="Score a finished sheet")
    scoring.add_argument("sheet", type=Path)
    scoring.add_argument("predicted", type=Path)
    scoring.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)

    making = args.command == "sheet"
    target = args.output_dir / "sheet.jsonl" if making else args.output
    if target.exists():
        parser.error(f"{target} exists and may hold your labels; choose another path")
    try:
        if making:
            write_jsonl(target, sheet(list(read_jsonl(args.samples)), args.output_dir))
        else:
            result = score(
                list(read_jsonl(args.sheet)), list(read_jsonl(args.predicted))
            )
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    except (KeyError, OSError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
