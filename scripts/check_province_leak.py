"""Check whether saved text embeddings reveal the province in later years."""

import argparse
import json
from collections import Counter
from datetime import date
from pathlib import Path
from typing import NamedTuple

import numpy as np

from scripts.train_sentencing import judgment_interval, yearly_folds


class _Entry(NamedTuple):
    index: int
    doc_name: str
    issued_date: date


def check(vectors, doc_names, provinces, issued_dates, first_test_year: int) -> dict:
    """Predict each year's provinces from earlier years and from the majority guess."""
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    vectors = np.asarray(vectors)
    provinces = np.asarray(provinces)
    entries = sorted(
        (
            _Entry(index, str(doc_name), date.fromisoformat(str(day)))
            for index, (doc_name, day) in enumerate(
                zip(doc_names, issued_dates, strict=True)
            )
        ),
        key=lambda entry: entry.issued_date,
    )
    tested, correct, majority_correct, years = [], [], [], []
    for earlier, later in yearly_folds(entries, first_test_year):
        train = [entry.index for entry in earlier]
        test = [entry.index for entry in later]
        majority = Counter(provinces[train].tolist()).most_common(1)[0][0]
        if len(set(provinces[train].tolist())) == 1:
            predicted = np.full(len(test), majority)
        else:
            model = make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000))
            model.fit(vectors[train], provinces[train])
            predicted = model.predict(vectors[test])
        hits = predicted == provinces[test]
        majority_hits = provinces[test] == majority
        years.append(
            {
                "year": later[0].issued_date.year,
                "test_defendants": len(test),
                "accuracy": float(hits.mean()),
                "majority_accuracy": float(majority_hits.mean()),
            }
        )
        tested.extend(entry.doc_name for entry in later)
        correct.extend(hits)
        majority_correct.extend(majority_hits)

    gain, interval = judgment_interval(
        tested, np.array(correct, dtype=float) - np.array(majority_correct)
    )
    return {
        "test_defendants": len(tested),
        "accuracy": float(np.mean(correct)),
        "majority_accuracy": float(np.mean(majority_correct)),
        "accuracy_gain": gain,
        "accuracy_gain_ci95": interval,
        "years": years,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("embeddings", type=Path, help="embeddings.npz from training")
    parser.add_argument("--first-test-year", required=True, type=int)
    parser.add_argument("--labels", required=True, choices=("reviewed", "unreviewed"))
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        with np.load(args.embeddings) as saved:
            report = check(
                saved["vectors"],
                saved["doc_names"],
                saved["provinces"],
                saved["issued_dates"],
                args.first_test_year,
            )
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(
            json.dumps({"labels": args.labels, **report}, indent=2) + "\n",
            encoding="utf-8",
        )
    except (KeyError, OSError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
