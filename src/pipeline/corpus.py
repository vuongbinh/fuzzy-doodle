"""Select the criminal first-instance judgments, as `sentencing_cohort` does."""

import unicodedata
from pathlib import Path

from pyspark.sql import Column, DataFrame, SparkSession, Window
from pyspark.sql import functions as F

from src.pipeline.compose import composed


def read(spark: SparkSession, paths: list[Path]) -> DataFrame:
    return spark.read.parquet(*map(str, paths)).withColumn(
        "source_file", F.input_file_name()
    )


def _ranked(raw: DataFrame) -> DataFrame:
    """Eligible rows with the reason each is outside the cohort, if any."""
    # Spark would read "2020" as a date, so require the whole form first.
    issued = F.when(
        F.col("issued_date").rlike(r"^\d{4}-\d{1,2}-\d{1,2}$"),
        F.expr("try_cast(issued_date AS date)"),
    )
    empty = F.coalesce(F.trim("markdown") == "", F.lit(True))
    eligible = raw.where(
        (F.col("category") == "Criminal")
        & (F.col("instance_level") == "First-instance")
    ).withColumns({"issued": issued, "empty": empty})
    outside = (
        F.when(F.col("issued").isNull(), "bad_date")
        .when(~F.year("issued").between(2018, 2026), "out_of_range")
        .when(F.coalesce(F.trim("doc_name") == "", F.lit(True)), "empty_id")
    )
    first = Window.partitionBy("outside", "doc_name").orderBy(
        F.col("issued").asc(),
        F.col("court").asc_nulls_last(),
        F.col("source_file").asc(),
        F.col("empty").asc(),
        F.col("markdown").asc(),
    )
    return eligible.withColumn("outside", outside).withColumn(
        "outside",
        F.when(F.col("outside").isNotNull(), F.col("outside"))
        .when(F.row_number().over(first) > 1, "duplicate_id")
        .when(F.col("empty"), "empty_text"),
    )


def cohort(raw: DataFrame) -> DataFrame:
    """One dated judgment per ID, with its court and text in composed form."""
    return (
        _ranked(raw)
        .where(F.col("outside").isNull())
        .select(
            "doc_name",
            F.col("issued").alias("issued_date"),
            composed(F.col("court")).alias("court"),
            composed(F.col("markdown")).alias("markdown"),
        )
    )


def cohort_counts(raw: DataFrame) -> dict:
    """How many eligible rows each reason removes; the parts add up."""
    names = (
        "bad_date",
        "out_of_range",
        "empty_id",
        "duplicate_id",
        "empty_text",
        "kept",
    )
    counted = {
        row.name: row["count"]
        for row in _ranked(raw)
        .groupBy(F.coalesce("outside", F.lit("kept")).alias("name"))
        .count()
        .collect()
    }
    return {
        "eligible": sum(counted.values()),
        **{name: counted.get(name, 0) for name in names},
    }


def deduplicate(judgments: DataFrame) -> DataFrame:
    """Mark every judgment whose exact text appeared in an earlier one."""
    first = Window.partitionBy(F.sha2("markdown", 256)).orderBy(
        "issued_date", "doc_name"
    )
    return judgments.withColumn(
        "reason", F.when(F.row_number().over(first) > 1, "duplicate_text")
    )


def split_of(issued: Column) -> Column:
    year = F.year(issued)
    return (
        F.when(year <= 2023, "train")
        .when(year == 2024, "validation")
        .when(year == 2025, "test")
        .otherwise("extra")
    )


def count_not_nfc(judgments: DataFrame) -> int:
    """Check on the driver that the text is composed Unicode, as the rules assume."""
    return sum(
        not unicodedata.is_normalized("NFC", row.markdown)
        for row in judgments.select("markdown").toLocalIterator()
    )
