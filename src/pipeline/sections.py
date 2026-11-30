"""Find the ruling section, as `ruling_section` does."""

from pyspark.sql import DataFrame
from pyspark.sql import functions as F

from src.pipeline.text import java_pattern, matches
from src.sentencing_extract import _BANNER, _RULING


def sections(judgments: DataFrame) -> DataFrame:
    """Add `ruling_start` and the primary dispositive text `ruling`."""
    found = judgments.withColumns(
        {
            "_headings": matches(F.col("markdown"), java_pattern(_RULING)),
            "_banners": matches(F.col("markdown"), java_pattern(_BANNER)),
        }
    ).withColumn("_first", F.get("_headings", 0))
    # An appended document starts at the first banner after the first heading.
    found = found.withColumn(
        "_end",
        F.coalesce(
            F.get(F.filter("_banners", lambda b: b["start"] >= F.col("_first.end")), 0)[
                "start"
            ],
            F.length("markdown"),
        ),
    )
    inside = F.filter(
        "_headings",
        lambda h: (h["start"] >= F.col("_first.end")) & (h["end"] <= F.col("_end")),
    )
    found = found.withColumn(
        "_last", F.coalesce(F.try_element_at(inside, F.lit(-1)), F.col("_first"))
    )
    return found.withColumns(
        {
            "ruling_start": F.col("_first.start"),
            "ruling": F.when(
                F.col("_first").isNotNull(),
                F.substring(
                    F.col("markdown"),
                    F.col("_last.end") + 1,
                    F.col("_end") - F.col("_last.end"),
                ),
            ),
        }
    ).drop("_headings", "_banners", "_first", "_end", "_last")
