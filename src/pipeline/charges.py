"""The article and clause each defendant was charged with, read from the indictment.

Only passages before the court's reasoning are read: each sentence that says the
prosecutor charged someone ("truy tố"). The court's own choice is recorded apart,
for checking, and is never a model input.
"""

import re
from itertools import chain

from pyspark.sql import Column, DataFrame
from pyspark.sql import functions as F

from src.pipeline.text import java_pattern, matches
from src.sentencing_facts import _REASONING


GROUPS = {
    "theft": {173},
    "drugs": set(range(247, 260)),
    "traffic": {260},
    "gambling": {321, 322},
}
# A passage must name the offence its group is about; the 1999 Code reused numbers.
_GROUP_WORDS = {
    "theft": r"trộm\s+cắp",
    "drugs": r"ma\s*t(?:úy|uý)",
    "traffic": r"giao\s+thông",
    "gambling": r"(?:đánh|gá)\s+bạc",
}
# Articles of the 2015 Code that define offences; others are general provisions.
_OFFENCE_ARTICLES = (108, 425)
_CHARGED = re.compile(r"truy\s+tố", re.IGNORECASE)
# Words that charge several people without naming them.
_SEVERAL = r"(?:các|những|cả|hai|ba|bốn|năm|sáu|\d+)\s+(?:bị\s+(?:cáo|can)|đồng\s+phạm)"
# Java syntax: between a full stop and a word that starts with a capital letter.
_SENTENCE_BREAK = r"(?U)(?<=\.)(?=\s+\p{Lu})"
_PROVISION = re.compile(
    r"((?:khoản\s+\d{1,2}\s*(?:,\s*|và\s+)?)*)điều\s+(\d{3})(?!\d)", re.IGNORECASE
)
_OLD_CODE = re.compile(
    r"(?:bộ\s+luật\s+hình\s+sự|\bBLHS\b)[^.;]{0,60}?\b1999\b", re.IGNORECASE
)
_QUOTED = re.compile(
    r"""\btội\s*:?\s*[“"‘']\s*([^“”"‘'’.;]{4,120}?)\s*[”"’'“]""", re.IGNORECASE
)
_COMBINED = re.compile(r"\btổng\s+hợp\s+hình\s+phạt\b", re.IGNORECASE)
# How much of a long sentence is read around its first mention of a charge.
_BEFORE, _AFTER = 300, 2000


def _flat(text: Column) -> Column:
    return F.lower(F.trim(F.regexp_replace(text, r"(?U)\s+", " ")))


def _group_of(article: Column) -> Column:
    pairs = [(number, name) for name, numbers in GROUPS.items() for number in numbers]
    table = F.create_map(*map(F.lit, chain.from_iterable(pairs)))
    return F.try_element_at(table, article)


def _provisions(text: Column) -> Column:
    """Every `(clauses, article)` cited in the text."""
    pattern = F.lit(java_pattern(_PROVISION))
    return F.zip_with(
        F.regexp_extract_all(text, pattern, F.lit(1)),
        F.regexp_extract_all(text, pattern, F.lit(2)),
        lambda clauses, article: F.struct(
            clauses.alias("clauses"), article.cast("int").alias("article")
        ),
    )


def _cited(rows: DataFrame, text: str, *keys: str) -> DataFrame:
    """One row per offence article and clause cited in the `text` column."""
    return (
        rows.select(*keys, F.explode(_provisions(F.col(text))).alias("cited"))
        .where(F.col("cited.article").between(*_OFFENCE_ARTICLES))
        .select(
            *keys,
            F.col("cited.article").alias("article"),
            # An article cited without a clause keeps one row with a null clause.
            F.explode_outer(
                F.regexp_extract_all("cited.clauses", F.lit(r"\d+"), F.lit(0))
            ).alias("clause"),
        )
    )


def _passages(judgments: DataFrame) -> DataFrame:
    """The sentences before the reasoning that say who was charged with what."""
    reasoning = F.get(
        F.filter(
            matches(F.col("markdown"), java_pattern(_REASONING)),
            lambda m: m["start"] < F.col("ruling_start"),
        ),
        0,
    )["start"]
    before = F.substring(
        F.col("markdown"),
        F.lit(1),
        F.coalesce(reasoning, "ruling_start", F.length("markdown")),
    )
    charged = java_pattern(_CHARGED)

    def passage(sentence: Column) -> Column:
        mention = F.regexp_instr(sentence, F.lit(charged)) - 1
        first = F.greatest(mention - _BEFORE, F.lit(0))
        return F.substring(sentence, first + 1, F.lit(_BEFORE + _AFTER))

    mentioning = F.filter(
        F.split(before, _SENTENCE_BREAK, -1), lambda sentence: sentence.rlike(charged)
    )
    return judgments.select(
        "doc_name",
        F.posexplode(F.transform(mentioning, passage)).alias("p", "passage"),
    ).withColumns(
        {
            "flat": _flat(F.col("passage")),
            "old": F.col("passage").rlike(java_pattern(_OLD_CODE)),
            "quoted": F.regexp_extract("passage", java_pattern(_QUOTED), 1),
            **{
                name: F.col("passage").rlike(f"(?Uiu){words}")
                for name, words in _GROUP_WORDS.items()
            },
        }
    )


def _applied(judgments: DataFrame) -> DataFrame:
    """The one group article and clause the ruling cites, if exactly one."""
    cited = _cited(judgments, "ruling", "doc_name").where(
        _group_of(F.col("article")).isNotNull() & F.col("clause").isNotNull()
    )
    only = cited.groupBy("doc_name").agg(
        F.collect_set(
            F.concat(F.lit("BLHS2015:"), "article", F.lit("."), "clause")
        ).alias("cited")
    )
    return only.where(F.size("cited") == 1).select(
        "doc_name", F.col("cited")[0].alias("applied_article")
    )


def charges(judgments: DataFrame, people: DataFrame) -> DataFrame:
    """One row per defendant: the charged article and group, or why there is none.

    Needs `doc_name`, `markdown`, `ruling_start`, `ruling`, and the result of
    `defendants`, whose names are in defendant-number order.
    """
    passages = _passages(judgments)
    cited = _cited(passages, "passage", "doc_name", "p")
    # Whether all the passages of a judgment cite one and the same charge.
    whole = cited.groupBy("doc_name").agg(
        (
            (F.size(F.collect_set("article")) == 1)
            & (F.size(F.collect_set("clause")) <= 1)
        ).alias("shared")
    )
    defendant = people.select(
        "doc_name",
        "names",
        F.size("names").alias("people"),
        F.posexplode("names").alias("i", "name"),
    ).select("doc_name", "names", "people", (F.col("i") + 1).alias("number"), "name")

    def mentions(name: Column) -> Column:
        return F.col("flat").contains(_flat(name))

    # A passage that names nobody but speaks of several charges all of them, if the
    # judgment has only that one charge.
    everyone = (
        F.coalesce("shared", F.lit(False))
        & F.col("flat").rlike(f"(?U){_SEVERAL}")
        & ~F.exists("names", mentions)
    )
    applicable = (
        defendant.join(whole, "doc_name", "left")
        .join(passages, "doc_name")
        .where((F.col("people") == 1) | mentions(F.col("name")) | everyone)
    )
    keys = ("doc_name", "number")
    about = applicable.groupBy(*keys).agg(
        F.max("old").alias("old"),
        F.min_by("quoted", F.when(F.col("quoted") != "", F.col("p"))).alias("quoted"),
        *(F.max(name).alias(name) for name in GROUPS),
    )
    named = (
        applicable.join(cited, ["doc_name", "p"])
        .groupBy(*keys)
        .agg(
            F.collect_set("article").alias("articles"),
            F.collect_set("clause").alias("clauses"),
        )
    )
    combined = judgments.select(
        "doc_name", F.col("ruling").rlike(java_pattern(_COMBINED)).alias("combined")
    )
    rows = (
        defendant.join(about, list(keys), "left")
        .join(named, list(keys), "left")
        .join(whole, "doc_name", "left")
        .join(combined, "doc_name", "left")
        .join(_applied(judgments), "doc_name", "left")
    )
    article = F.col("articles")[0]
    articles = F.coalesce(F.size("articles"), F.lit(0))
    clauses = F.size("clauses")
    group = F.when(articles == 1, _group_of(F.try_element_at("articles", F.lit(1))))
    mentioned = F.when(F.lit(False), F.lit(True))
    for name in GROUPS:
        mentioned = mentioned.when(group == name, F.col(name))
    # Charges exist in the judgment, but no passage tells which is this defendant's.
    unmatched = F.col("shared").isNotNull() & F.col("old").isNull()
    reason = (
        F.when(F.col("old"), "old_code")
        .when(F.col("combined") | (articles > 1), "several_offences")
        .when((articles == 0) & unmatched, "charge_ambiguous")
        .when(articles == 0, "charge_missing")
        .when(clauses > 1, "charge_ambiguous")
        .when(clauses == 0, "charge_no_clause")
        .when(group.isNull(), "outside_groups")
        .when(~F.coalesce(mentioned, F.lit(False)), "offence_mismatch")
    )
    rows = rows.withColumn("reason", reason)
    kept = F.col("reason").isNull()
    return rows.select(
        "doc_name",
        "number",
        F.when(kept, group).alias("group"),
        F.when(
            kept,
            F.concat(
                F.lit("BLHS2015:"),
                article,
                F.lit("."),
                F.try_element_at("clauses", F.lit(1)),
            ),
        ).alias("article"),
        "applied_article",
        F.when(F.col("quoted") != "", _flat(F.col("quoted"))).alias("offence_quoted"),
        "reason",
    )
