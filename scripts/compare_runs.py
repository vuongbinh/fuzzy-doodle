"""Judge a new model against the median and the current model on the same cases."""

import argparse
import json
from operator import itemgetter
from pathlib import Path

from scripts.prepare_sentencing import read_jsonl
from scripts.select_unreviewed import OFFENSES
from scripts.train_sentencing import error_metrics, group_results, mae_differences
from src.sentencing_checks import label_status


CURRENT_MODEL = "phobert_finetuned"


def _by_case(rows) -> dict:
    cases = {(row["doc_name"], row["defendant_id"]): row for row in rows}
    if len(cases) != len(rows):
        raise ValueError("Runs must score the same cases, each once")
    return cases


def _below_zero(difference) -> bool:
    interval = difference["ci95"]
    return interval is not None and interval[1] < 0


def compare(current_rows, final_rows) -> dict:
    """Apply the success rule fixed before training. The median is the final run's."""
    current, final = _by_case(current_rows), _by_case(final_rows)
    if current.keys() != final.keys() or any(
        current[key]["actual_months"] != final[key]["actual_months"] for key in final
    ):
        raise ValueError("Runs must score the same cases with the same terms")
    (final_model,) = set(final_rows[0]["predictions"]) - {"median"}
    merged = [
        {
            **row,
            "predictions": {
                "median": row["predictions"]["median"],
                "current": current[key]["predictions"][CURRENT_MODEL],
                "final": row["predictions"][final_model],
            },
        }
        for key, row in final.items()
    ]
    differences = mae_differences(merged)
    offenses = group_results(merged, itemgetter("offense"))
    beats_median = {
        number: OFFENSES[number] in offenses
        and _below_zero(
            offenses[OFFENSES[number]]["mae_differences"]["final_minus_median"]
        )
        for number in ("173", "249")
    }
    return {
        "labels": label_status(row["reviewed"] for row in merged),
        "final_model": final_model,
        "test_defendants": len(merged),
        "metrics": error_metrics(merged),
        "mae_differences": differences,
        "by_offense": offenses,
        "success": {
            "beats_median_theft": beats_median["173"],
            "beats_median_drugs": beats_median["249"],
            "beats_current_overall": _below_zero(differences["final_minus_current"]),
        },
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("current", type=Path, help="Current model's residuals.jsonl")
    parser.add_argument("final", type=Path, help="New model's residuals.jsonl")
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)
    if args.output.exists():
        parser.error(f"{args.output} already exists")
    try:
        result = compare(list(read_jsonl(args.current)), list(read_jsonl(args.final)))
    except (OSError, ValueError) as error:
        parser.error(str(error))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
