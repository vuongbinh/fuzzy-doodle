"""The province of each court, and the place names to hide for it.

The one rule not rewritten in Spark: the driver asks the tested `resolve` for each
distinct (court, date) and Spark joins the answers.
"""

from datetime import date

from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F

from scripts.map_sentencing_courts import TO_2025, resolve
from src.sentencing_facts import _COURT_LOCALITY


def _row(court: str | None, issued: date) -> tuple:
    province = resolve(court, issued)
    own = [court, *_COURT_LOCALITY.findall(court)] if court else []
    if province:
        own += [province.province_at_issue, province.province_2025]
    return (
        court,
        issued,
        province.province_2025 if province else "unknown",
        province.province_at_issue if province else None,
        own,
    )


def province_table(
    spark: SparkSession, pairs: list[tuple[str | None, date]]
) -> DataFrame:
    """One row per (court, date): province, and the places `prefill` would hide."""
    table = spark.createDataFrame(
        [_row(*pair) for pair in dict.fromkeys(pairs)],
        "court string, issued_date date, province string, "
        "province_at_issue string, own array<string>",
    )
    # Every judgment also hides every province name; add those inside Spark.
    everywhere = F.array(*map(F.lit, TO_2025))
    return table.withColumn("localities", F.concat("own", everywhere)).drop("own")


def with_places(judgments: DataFrame, table: DataFrame) -> DataFrame:
    """Join the province table, matching missing courts too."""
    known = F.broadcast(
        table.withColumnsRenamed({"court": "_court", "issued_date": "_issued"})
    )
    match = judgments["court"].eqNullSafe(known["_court"]) & (
        judgments["issued_date"] == known["_issued"]
    )
    return judgments.join(known, match, "left").drop("_court", "_issued")
