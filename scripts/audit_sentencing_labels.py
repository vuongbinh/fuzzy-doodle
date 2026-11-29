"""Compare suggested terms against adjudicated judgment-level gold labels."""

import argparse
from collections import Counter
import json
from pathlib import Path

from scripts.prepare_sentencing import read_jsonl
from src.sentencing_extract import name_key


def term_counts(terms):
    return Counter(
        (name_key(term["defendant"]), float(term["months"])) for term in terms
    )


def score(candidates, gold):
    suggested = {}
    for row in candidates:
        key = row["doc_name"]
        if key in suggested:
            raise ValueError(f"Duplicate candidate judgment {key}")
        suggested[key] = term_counts(row["suggestions"])

    reviewed = set()
    exact = true_positive = predicted = expected = 0
    for row in gold:
        key = row["doc_name"]
        if key in reviewed:
            raise ValueError(f"Duplicate gold judgment {key}")
        reviewed.add(key)
        if row["expected_terms"] is None:
            raise ValueError(f"Unreviewed gold judgment {key}")
        actual = term_counts(row["expected_terms"])
        found = suggested[key]
        true_positive += sum((actual & found).values())
        predicted += sum(found.values())
        expected += sum(actual.values())
        exact += actual == found

    if not reviewed:
        raise ValueError("No adjudicated gold judgments")
    return {
        "reviewed_judgments": len(reviewed),
        "exact_judgments": exact,
        "predicted_terms": predicted,
        "gold_terms": expected,
        "true_positive_terms": true_positive,
        "precision": true_positive / predicted if predicted else None,
        "recall": true_positive / expected if expected else None,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidates", type=Path)
    parser.add_argument("gold", type=Path)
    args = parser.parse_args()
    print(
        json.dumps(score(read_jsonl(args.candidates), read_jsonl(args.gold)), indent=2)
    )


if __name__ == "__main__":
    main()
