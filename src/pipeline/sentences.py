"""Each defendant's sentence, as `extract` reads prison terms, plus other types."""

import re

from pyspark.sql import Column, DataFrame, Window
from pyspark.sql import functions as F

from src import sentencing_extract as rules
from src.pipeline.text import java_pattern, matches


_PRISON_END = r"\s+t[ùï]\b"
assert rules._TERM.pattern.endswith(_PRISON_END)
_COMMUNITY = re.compile(
    rules._TERM.pattern.removesuffix(_PRISON_END)
    + r"\s+cải\s+tạo\s+không\s+giam\s+giữ\b",
    re.IGNORECASE,
)
_LIFE = re.compile(r"(?:\btù\s+)?\bchung\s+thân\b|\btử\s+hình\b", re.IGNORECASE)
# "Phạt tiền bị cáo A 30.000.000 đồng", or the same without the first "tiền".
_FINE = re.compile(
    rf"^\s*(?:tiền\s+)?(?:đối\s+với\s+)?(?:bị\s+cáo\s*:?\s*)?(?P<name>{rules._NAME}?)"
    r"\s*:?\s*(?:(?:số\s+)?tiền\s*(?:là\s*)?:?\s*)?\d[\d.,]*\s*(?:\([^()]*\)\s*)?đồng",
    re.IGNORECASE,
)
_COMBINED = re.compile(r"\b(?:tổng\s+hợp|đề\s+nghị)\b", re.IGNORECASE)
_LIFE_WORDS = re.compile(r"\b(?:chung\s+thân|tử\s+hình)\b", re.IGNORECASE)
_SUSPENDED = re.compile(r"\bán\s+treo\b", re.IGNORECASE)
_ALIAS_WORDS = r"(?U)\S\s+\S"
_TITLE_CASE = r"(?U)^[\p{Lu}\p{Lt}]\p{Ll}*(?:[ -]+[\p{Lu}\p{Lt}]\p{Ll}*)*$"
_AFTER_BI_CAO = r"(?U)(?i:bị\s+cáo)\s*:?\s*(\p{Lu}\p{L}*(?:\s+\p{Lu}\p{L}*){0,6})"
# A name of two words or more, and an optional other name in brackets.
_FULL_NAME = r"\p{Lu}\p{L}*(?:\s+\p{Lu}\p{L}*)+"
_BRACKETS = r"\([^()]*\)"
_ALIAS = rf"(?:\s*{_BRACKETS})?"
_SEPARATOR = r"\s*(?:[,;]|\bvà\b)\s*"
# The names that follow the first one in "bị cáo A, B và C".
_LISTED = (
    rf"(?U)(?i:bị\s+cáo)\s*:?\s*\p{{Lu}}\p{{L}}*(?:\s+\p{{Lu}}\p{{L}}*)*{_ALIAS}"
    rf"((?:{_SEPARATOR}(?:(?i:bị\s+cáo)\s*:?\s*)?{_FULL_NAME}{_ALIAS})+)"
)
# "..., B 01 năm tù": a name given a term of its own without "bị cáo".
_OWN_TERM = (
    rf"(?U){_SEPARATOR}({_FULL_NAME}){_ALIAS}\s*[:,–-]?\s*\d{{1,3}}\s*"
    rf"(?:{_BRACKETS}\s*)?(?i:năm|tháng)"
)


def _one_line(text: Column) -> Column:
    return F.trim(F.regexp_replace(text, r"(?U)\s+", " "))


def _group(text: Column, pattern, number: int) -> Column:
    return F.regexp_extract(text, java_pattern(pattern), number)


def _has(text: Column, pattern) -> Column:
    return text.rlike(java_pattern(pattern))


def _statements(judgments: DataFrame) -> DataFrame:
    """One row per sentencing statement that states a sentence."""
    found = judgments.select(
        "doc_name",
        "ruling",
        matches(F.col("ruling"), java_pattern(rules._ACTION)).alias("actions"),
    ).select("*", F.posexplode("actions").alias("order", "action"))
    following = F.get("actions", F.col("order") + 1)["start"]
    before_start = F.greatest(F.col("action.start") - 50, F.lit(0))
    found = found.withColumns(
        {
            "span": F.substring(
                F.col("ruling"),
                F.col("action.end") + 1,
                F.coalesce(following, F.length("ruling")) - F.col("action.end"),
            ),
            "lead": F.substring(
                F.col("ruling"),
                before_start + 1,
                F.col("action.start") - before_start,
            ),
        }
    ).where(~_has(F.col("lead"), rules._NONFINAL_PREFIX))

    span = F.col("span")
    found = found.withColumns(
        {
            "terms": matches(span, java_pattern(rules._TERM)),
            "community": F.get(matches(span, java_pattern(_COMMUNITY)), 0),
            "life": F.get(matches(span, java_pattern(_LIFE)), 0),
        }
    )
    prison = F.size("terms") > 0
    found = found.withColumn(
        "kind",
        F.when(prison, "prison")
        .when(F.col("community").isNotNull(), "community")
        .when(F.col("life").isNotNull(), "other")
        .when(_has(span, _FINE), "fine"),
    ).where(F.col("kind").isNotNull())
    found = found.withColumn(
        "term",
        F.when(F.col("kind") == "prison", F.get("terms", 0))
        .when(F.col("kind") == "community", F.col("community"))
        .when(F.col("kind") == "other", F.col("life")),
    )
    before = F.substring(span, 1, F.col("term.start"))
    after = F.substring(span, F.col("term.end") + 1, F.length(span))
    duration_first = before.rlike(r"^[ \r\n\t:]*$")
    found = found.withColumns(
        {
            "name": F.when(F.col("kind") == "fine", _group(span, _FINE, 1))
            .when(duration_first, _group(after, rules._DURATION_FIRST, 1))
            .otherwise(_group(_one_line(before), rules._NAME_FIRST, 1)),
            "alias": F.when(
                (F.col("kind") != "fine") & ~duration_first,
                _group(_one_line(before), rules._NAME_FIRST, 2),
            ),
        }
    )
    bad_alias = (F.coalesce("alias", F.lit("")) != "") & (
        ~F.col("alias").rlike(_ALIAS_WORDS) | ~F.col("alias").rlike(_TITLE_CASE)
    )
    named = (F.col("name") != "") & ~_has(F.col("name"), rules._BAD_NAME) & ~bad_alias

    is_community = F.col("kind") == "community"

    def part(number: int) -> Column:
        """Years, extra months or months: both patterns number them alike."""
        value = F.when(
            is_community, _group(F.col("term.text"), _COMMUNITY, number)
        ).otherwise(_group(F.col("term.text"), rules._TERM, number))
        return F.coalesce(value.try_cast("int"), F.lit(0))

    years, extra, months = part(1), part(2), part(3)
    timed = F.col("kind").isin("prison", "community")
    total = F.when(timed, (12 * years + extra + months).cast("double"))

    prison = F.col("kind") == "prison"
    combined = _has(span, _COMBINED) | (prison & _has(span, _LIFE_WORDS))
    unclear = (prison & (F.size("terms") != 1)) | (
        timed & ((F.col("term.start") > 120) | (total <= 0) | (extra >= 12))
    )
    return found.select(
        "doc_name",
        "order",
        F.col("name").alias("defendant"),
        named.alias("named"),
        F.when(prison & _has(span, _SUSPENDED), "suspended")
        .otherwise(F.col("kind"))
        .alias("sentence_type"),
        total.alias("months"),
        F.when(combined, "excluded_wording")
        .when(unclear, "invalid_term")
        .alias("reason"),
    )


def sentences(judgments: DataFrame) -> DataFrame:
    """One row per defendant named in a sentencing statement.

    Needs `doc_name` and `ruling`. A defendant with more than one statement
    (extra fines apart) is marked `conflicting_entries`.
    """
    named = _statements(judgments).where("named")
    named = named.withColumn("key", F.lower("defendant"))
    person = Window.partitionBy("doc_name", "key")
    # A fine counts only when it is all the defendant has.
    main = F.col("sentence_type") != "fine"
    named = named.withColumns(
        {
            "first": F.min("order").over(person),
            "has_main": F.max(main).over(person),
        }
    ).where(main | ~F.col("has_main"))
    entry = F.struct("order", "defendant", "sentence_type", "months", "reason")
    one = named.groupBy("doc_name", "key", "first").agg(
        F.min(entry).alias("entry"), F.count(F.lit(1)).alias("entries")
    )
    single = F.col("entries") == 1
    return one.select(
        "doc_name",
        F.col("entry.defendant").alias("defendant"),
        F.row_number()
        .over(Window.partitionBy("doc_name").orderBy("first", "key"))
        .alias("number"),
        F.col("entry.sentence_type").alias("sentence_type"),
        F.when(single, F.col("entry.months")).alias("months"),
        F.when(single, F.col("entry.reason"))
        .otherwise(F.lit("conflicting_entries"))
        .alias("reason"),
    )


def defendants(judgments: DataFrame, found: DataFrame) -> DataFrame:
    """Per judgment: the names in `number` order, and whether any is unidentified.

    A judgment is unidentified when a sentence has no readable name, or the ruling
    calls someone "bị cáo", lists them after "bị cáo" or gives them a term, who is
    not among the names. Its names then cannot all be hidden.
    """
    names = found.groupBy("doc_name").agg(
        F.transform(
            F.sort_array(F.collect_list(F.struct("number", "defendant"))),
            lambda item: item["defendant"],
        ).alias("names")
    )
    unnamed = (
        _statements(judgments)
        .where(~F.col("named") & (F.col("sentence_type") != "fine"))
        .select("doc_name")
        .distinct()
        .withColumn("unnamed", F.lit(True))
    )
    people = (
        judgments.select("doc_name", "ruling")
        .join(names, "doc_name", "left")
        .join(unnamed, "doc_name", "left")
        .withColumn("names", F.coalesce("names", F.array().cast("array<string>")))
    )

    def found_by(pattern: str) -> Column:
        return F.regexp_extract_all("ruling", F.lit(pattern), F.lit(1))

    listed = F.transform(
        found_by(_LISTED),
        lambda names: F.regexp_extract_all(
            F.regexp_replace(names, _BRACKETS, " "),
            F.lit(f"(?U){_FULL_NAME}"),
            F.lit(0),
        ),
    )
    mentioned = F.concat(
        found_by(_AFTER_BI_CAO), F.flatten(listed), found_by(_OWN_TERM)
    )

    def known(mention: Column) -> Column:
        said = F.lower(_one_line(mention))
        # A full name, a name with words after it, or a short form of a name.
        return F.exists(
            "names",
            lambda name: (
                (said == F.lower(_one_line(name)))
                | said.startswith(F.concat(F.lower(_one_line(name)), F.lit(" ")))
                | F.lower(_one_line(name)).endswith(F.concat(F.lit(" "), said))
            ),
        )

    strangers = F.coalesce(
        F.exists(mentioned, lambda mention: ~known(mention)), F.lit(False)
    )
    return people.select(
        "doc_name",
        "names",
        (F.coalesce("unnamed", F.lit(False)) | strangers).alias("unidentified"),
    )
