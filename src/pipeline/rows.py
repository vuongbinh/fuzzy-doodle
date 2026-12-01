"""One row per defendant, and every judgment or defendant left out with a reason."""

from pyspark.sql import Column, DataFrame, SparkSession, Window
from pyspark.sql import functions as F

from scripts.select_unreviewed import OFFENSES
from src.pipeline.charges import charges
from src.pipeline.corpus import deduplicate, split_of
from src.pipeline.model_text import (
    cut_facts,
    hide_short_names,
    mask,
    names_any,
    redactions,
    without_marks,
)
from src.pipeline.places import province_table, with_places
from src.pipeline.sections import sections
from src.pipeline.sentences import defendants, sentences


COLUMNS = (
    "doc_name",
    "defendant_id",
    "issued_date",
    "split",
    "court",
    "province",
    "province_at_issue",
    "group",
    "offense",
    "article",
    "applied_article",
    "sentence_type",
    "months",
    "text",
)
SAMPLE_PER_GROUP = 75


def _in_memory(name: str, frame: DataFrame) -> DataFrame:
    return frame.persist()


def _offences(kept: DataFrame) -> DataFrame:
    """The offence name of each article: fixed for 173 and 249, else the usual one."""
    number = F.regexp_extract("article", r":(\d+)", 1)
    counted = kept.where(F.col("offence_quoted").isNotNull()).groupBy(
        "article", "offence_quoted"
    )
    first = Window.partitionBy("article").orderBy(
        F.col("count").desc(), "offence_quoted"
    )
    usual = (
        counted.count()
        .withColumn("rank", F.row_number().over(first))
        .where("rank = 1")
        .select("article", F.col("offence_quoted").alias("usual"))
    )
    fixed = F.create_map(*(F.lit(value) for pair in OFFENSES.items() for value in pair))
    return kept.join(usual, "article", "left").withColumn(
        "offense",
        F.coalesce(
            F.try_element_at(fixed, number),
            "usual",
            F.concat(F.lit("Điều "), number),
        ),
    )


def _left(rows: DataFrame, number: Column) -> DataFrame:
    return rows.select("doc_name", number.cast("int").alias("number"), "reason")


def assemble(
    spark: SparkSession, judgments: DataFrame, save=_in_memory
) -> tuple[DataFrame, DataFrame]:
    """The defendant rows, and the left-out rows `(doc_name, number, reason)`.

    A left-out row without a number stands for a whole judgment. `save(name, frame)`
    stores a step so that later steps do not compute it again.
    """
    marked = deduplicate(judgments)
    unique = marked.where(F.col("reason").isNull()).drop("reason")
    found = save("sections", sections(unique))
    sentenced = save("sentences", sentences(found))
    people = save("people", defendants(found, sentenced))
    judged = found.join(people, "doc_name").withColumn(
        "reason",
        F.when(F.col("ruling_start").isNull(), "no_ruling")
        .when(F.col("unidentified"), "unidentified")
        .when(F.size("names") == 0, "no_defendants"),
    )
    usable = judged.where(F.col("reason").isNull()).select(found.columns)
    usable_people = people.join(usable, "doc_name", "left_semi")
    charged = save("charges", charges(usable, usable_people))
    facts = save("facts", cut_facts(usable))
    pairs = [
        (row.court, row.issued_date)
        for row in usable.select("court", "issued_date").distinct().collect()
    ]
    defendant = (
        # Both steps call theirs `reason`; keep them apart.
        sentenced.withColumnRenamed("reason", "sentence_reason")
        .join(usable_people.select("doc_name", "names"), "doc_name")
        .join(
            charged.withColumnRenamed("reason", "charge_reason"),
            ["doc_name", "number"],
            "left",
        )
        .join(
            facts.select(
                "doc_name", "issued_date", "court", "facts_raw", "facts_reason"
            ),
            "doc_name",
        )
    )
    placed = with_places(defendant, province_table(spark, pairs)).withColumn(
        "redactions",
        redactions(
            F.col("defendant"),
            F.filter("names", lambda _, index: index != F.col("number") - 1),
        ),
    )
    candidates = save(
        "texts",
        mask(placed)
        .withColumn("full_only", F.col("text"))
        .withColumn("text", hide_short_names(F.col("text"), F.col("redactions")))
        .withColumn("short_hidden", F.col("text") != F.col("full_only"))
        .withColumn(
            "reason",
            F.coalesce(
                "sentence_reason",
                "charge_reason",
                "facts_reason",
                F.when(F.col("text").isNull(), "empty_text"),
                # Checked before short forms are hidden, which could break up a
                # whole name that the masking missed.
                F.when(
                    names_any(without_marks(F.col("full_only")), F.col("names")),
                    "name_left",
                ),
                # Left out too: such a "name" is likely not a person's name.
                F.when(
                    names_any(F.col("full_only"), F.col("names")), "name_matches_mark"
                ),
            ),
        )
        .drop("markdown", "facts_raw", "full_only", "redactions", "localities"),
    )
    kept = (
        _offences(candidates.where(F.col("reason").isNull()))
        .withColumns(
            {
                "defendant_id": F.col("number").cast("string"),
                "split": split_of(F.col("issued_date")),
            }
        )
        .select(*COLUMNS)
    )
    left = (
        _left(marked.where(F.col("reason").isNotNull()), F.lit(None))
        .unionByName(_left(judged.where(F.col("reason").isNotNull()), F.lit(None)))
        .unionByName(
            _left(candidates.where(F.col("reason").isNotNull()), F.col("number"))
        )
    )
    return save("rows", kept), save("left-out", left)


def model_rows(kept: DataFrame):
    """The immediate prison terms, in the form the training scripts read."""
    prison = kept.where((F.col("sentence_type") == "prison") & (F.col("months") > 0))
    for row in prison.orderBy("doc_name", "defendant_id").toLocalIterator():
        record = row.asDict()
        record["issued_date"] = record["issued_date"].isoformat()
        yield record | {"reviewed": False}


def label_sample(
    judgments: DataFrame,
    kept: DataFrame,
    left: DataFrame,
    development: DataFrame,
    size: int = SAMPLE_PER_GROUP,
) -> tuple[list[dict], list[dict]]:
    """Judgments to label by hand, and apart from them what the pipeline said.

    Each group gets `size` judgments, its years taking turns in hash order. The
    development judgments are never used.
    """
    one = kept.groupBy("doc_name").agg(
        F.min_by("group", F.col("defendant_id").cast("int")).alias("group"),
        F.first("issued_date").alias("issued_date"),
    )
    hashed = F.sha2("doc_name", 256)
    in_year = Window.partitionBy("group", F.year("issued_date")).orderBy(hashed)
    in_group = Window.partitionBy("group").orderBy("turn", "issued_date", hashed)
    names = [
        row.doc_name
        for row in one.join(development, "doc_name", "left_anti")
        .withColumn("turn", F.row_number().over(in_year))
        .withColumn("place", F.row_number().over(in_group))
        .where(F.col("place") <= size)
        .select("doc_name")
        .collect()
    ]

    def chosen(frame: DataFrame):
        return frame.where(F.col("doc_name").isin(names)).collect()

    rows = sorted(chosen(kept), key=lambda r: (r.doc_name, int(r.defendant_id)))
    texts = {}
    predicted = []
    for row in rows:
        texts.setdefault(row.doc_name, []).append(row.text)
        predicted.append(
            {
                name: row[name]
                for name in (
                    "doc_name",
                    "defendant_id",
                    "article",
                    "sentence_type",
                    "months",
                )
            }
        )
    predicted += [
        {
            "doc_name": row.doc_name,
            "defendant_id": str(row.number),
            "left_out": row.reason,
        }
        for row in chosen(left)
    ]
    predicted.sort(key=lambda r: (r["doc_name"], int(r["defendant_id"])))
    samples = [
        {
            "doc_name": row.doc_name,
            "markdown": row.markdown,
            "texts": texts[row.doc_name],
        }
        for row in sorted(chosen(judgments), key=lambda r: r.doc_name)
    ]
    return samples, predicted
