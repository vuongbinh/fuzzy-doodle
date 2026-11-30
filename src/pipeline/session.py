"""The one Spark session of the pipeline."""

import os

from pyspark.sql import SparkSession


def spark_session() -> SparkSession:
    """Local mode on this machine, with most of its memory."""
    memory = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
    return (
        SparkSession.builder.master("local[*]")
        .appName("sentencing")
        .config("spark.driver.memory", f"{int(memory * 0.75) // 2**20}m")
        .config("spark.driver.maxResultSize", "4g")
        .config("spark.sql.session.timeZone", "UTC")
        .config("spark.sql.shuffle.partitions", "64")
        .getOrCreate()
    )
