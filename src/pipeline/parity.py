"""Compare the Spark rules with the tested Python rules on the same judgments."""

import re

from pyspark.sql import DataFrame
from pyspark.sql import functions as F

from scripts.map_sentencing_courts import TO_2025, resolve
from src.pipeline.model_text import PLATE
from src.sentencing_extract import extract, ruling_section
from src.sentencing_facts import prefill_facts


DEV_SIZE = 5000
TARGETS = {"sections": 0.99, "terms": 0.98, "text": 0.95}


def dev_sample(judgments: DataFrame, size: int = DEV_SIZE) -> DataFrame:
    """A fixed sample: the smallest hashes of the judgment ID."""
    return judgments.orderBy(F.sha2("doc_name", 256), "doc_name").limit(size)


def python_text(row: dict, defendant: str) -> str | None:
    """The model text as `prefill` makes it."""
    province = resolve(row["court"], row["issued_date"])
    places = tuple(TO_2025)
    if province:
        places += (province.province_at_issue, province.province_2025)
    return prefill_facts(
        row["markdown"],
        defendant_names=(defendant,),
        court=row["court"],
        localities=places,
    )


def _names(text: str, name: str) -> bool:
    words = r"\s+".join(map(re.escape, name.split()))
    return re.search(rf"(?<!\w){words}(?!\w)", text, re.IGNORECASE) is not None


def compare(rows: list[dict]) -> dict:
    """Shares of agreement per rule, and the IDs that differ. No text is reported.

    Each row holds a judgment and what Spark made of it: `ruling_start`, `ruling`,
    `prison` pairs, and `text` masked for the one defendant Python finds.
    """
    results = {rule: [] for rule in TARGETS}
    names_left = plates_missed = 0
    for row in rows:
        doc_name = row["doc_name"]
        section = ruling_section(row["markdown"]) or (None, None)
        results["sections"].append(
            (doc_name, (row["ruling_start"], row["ruling"]) == section)
        )
        python = extract(row["markdown"])
        expected = {(term["defendant"], term["months"]) for term in python}
        got = {(name, months) for name, months in row["prison"]}
        if len(expected) == 1 or len(got) == 1:
            results["terms"].append((doc_name, expected == got))
        if len(python) != 1:
            continue
        defendant = python[0]["defendant"]
        wanted, text = python_text(row, defendant), row["text"]
        if wanted is None and text is None:
            continue
        results["text"].append((doc_name, wanted == text))
        if text is not None:
            names_left += _names(text, defendant)
            if wanted is not None:
                plates_missed += text.count(PLATE) < wanted.count(PLATE)
    report = {}
    for rule, outcomes in results.items():
        same = sum(equal for _, equal in outcomes)
        share = same / len(outcomes) if outcomes else 0.0
        report[rule] = {
            "compared": len(outcomes),
            "same": same,
            "share": share,
            "target": TARGETS[rule],
            "passed": bool(outcomes) and share >= TARGETS[rule],
            "differences": [name for name, equal in outcomes if not equal],
        }
    passed = all(report[rule]["passed"] for rule in TARGETS)
    return report | {
        "names_left": names_left,
        "plates_missed": plates_missed,
        "passed": passed and not names_left and not plates_missed,
    }
