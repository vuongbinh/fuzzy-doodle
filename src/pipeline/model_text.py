"""Cut the case description and mask it, as `prefill_facts` does."""

import re

from pyspark.sql import Column, DataFrame
from pyspark.sql import functions as F

from src import sentencing_facts as rules
from src.pipeline.text import java_pattern, matches


PLACE = "[ĐỊA DANH]"
PLATE = "[BIỂN SỐ]"
DEFENDANT = "[BỊ CÁO]"
OTHER_DEFENDANT = "[BỊ CÁO KHÁC]"
_EDGE_SPACE = r"(?U)^\s+|\s+\z"
_REGEX_SYMBOLS = r"([\\^$.|?*+()\[\]{}])"


def _strip(text: Column) -> Column:
    return F.regexp_replace(text, _EDGE_SPACE, "")


def cut_facts(judgments: DataFrame) -> DataFrame:
    """Add `facts_raw`, or `facts_reason` where there is no usable description.

    Needs `markdown` and `ruling_start`.
    """

    def first(pattern, after: Column) -> Column:
        """The first match between `after` and the ruling."""
        return F.get(
            F.filter(
                matches(F.col("markdown"), java_pattern(pattern)),
                lambda m: (m["start"] >= after) & (m["end"] <= F.col("_limit")),
            ),
            0,
        )

    found = judgments.withColumn(
        "_limit", F.coalesce("ruling_start", F.length("markdown"))
    ).withColumn("_facts", first(rules._FACTS, F.lit(0)))
    found = found.withColumn(
        "_boundary",
        F.least(
            F.col("ruling_start"),
            first(rules._PROSECUTION, F.col("_facts.end"))["start"],
            first(rules._REASONING, F.col("_facts.end"))["start"],
        ),
    )
    found = found.withColumn(
        "_text",
        _strip(
            F.substring(
                F.col("markdown"),
                F.col("_facts.end") + 1,
                F.col("_boundary") - F.col("_facts.end"),
            )
        ),
    ).withColumn(
        "facts_reason",
        F.when(F.col("_facts").isNull(), "no_facts_section")
        .when(F.col("_boundary").isNull(), "no_boundary")
        .when(F.col("_text") == "", "empty_facts")
        .when(F.col("_text").rlike(java_pattern(rules._OUTCOME)), "outcome_in_text"),
    )
    return found.withColumn(
        "facts_raw", F.when(F.col("facts_reason").isNull(), F.col("_text"))
    ).drop("_limit", "_facts", "_boundary", "_text")


def redactions(target: Column, others: Column) -> Column:
    """The names to hide: the row's defendant, and the other defendants."""

    def entry(name: Column, mark: str) -> Column:
        return F.struct(name.alias("name"), F.lit(mark).alias("replacement"))

    return F.concat(
        F.array(entry(target, DEFENDANT)),
        F.transform(others, lambda name: entry(name, OTHER_DEFENDANT)),
    )


def _name_pattern(name: Column) -> Column:
    """The words of a name, literally, with any spacing between them."""
    literal = F.regexp_replace(_strip(name), _REGEX_SYMBOLS, r"\\$1")
    return F.regexp_replace(literal, r"(?U)\s+", r"\\s+")


def _hide(pattern: Column) -> Column:
    return F.concat(F.lit(r"(?Uiu)(?<!\w)(?:"), pattern, F.lit(r")(?!\w)"))


def _longer_first(left: Column, right: Column) -> Column:
    return (
        F.when(F.length(left) > F.length(right), -1)
        .when(F.length(left) < F.length(right), 1)
        .when(left < right, -1)
        .when(left > right, 1)
        .otherwise(0)
    )


def names_any(text: Column, names: Column) -> Column:
    """Whether the text still holds any of the names as whole words."""
    named = F.filter(names, lambda name: _strip(name) != "")
    found = F.exists(named, lambda name: F.rlike(text, _hide(_name_pattern(name))))
    return F.coalesce(found, F.lit(False))


def without_marks(text: Column) -> Column:
    """The text with the inserted marks taken out, so their words are not names."""
    marks = (PLACE, PLATE, DEFENDANT, OTHER_DEFENDANT)
    return F.regexp_replace(text, "|".join(map(re.escape, marks)), " | ")


def _hide_places(text: Column, places: Column) -> Column:
    """Hide every place in one pass, preferring the longer name."""
    named = F.filter(places, lambda place: _strip(place) != "")
    ordered = F.array_sort(F.array_distinct(named), _longer_first)
    joined = F.array_join(F.transform(ordered, _name_pattern), "|")
    return F.when(
        F.size(named) > 0, F.regexp_replace(text, _hide(joined), F.lit(PLACE))
    ).otherwise(text)


def _hide_names(text: Column, names: Column) -> Column:
    named = F.filter(names, lambda item: _strip(item["name"]) != "")
    ordered = F.array_sort(named, lambda a, b: _longer_first(a["name"], b["name"]))
    return F.aggregate(
        ordered,
        text,
        lambda done, item: F.regexp_replace(
            done, _hide(_name_pattern(item["name"])), item["replacement"]
        ),
    )


def hide_short_names(text: Column, names: Column) -> Column:
    """Hide the last word, and last two words, of each name where capitalised.

    Judgments often go on with a given name alone. `names` is as in `redactions`.
    A given name shared with another defendant gets the other defendants' mark.
    """

    def short(item: Column, count: int) -> Column:
        words = F.split(_strip(item["name"]), r"(?U)\s+")
        # Only a form shorter than the whole name; the whole name is hidden already.
        form = F.when(
            F.size(words) > count, F.array_join(F.slice(words, -count, count), " ")
        )
        return F.struct(form.alias("name"), item["replacement"].alias("replacement"))

    forms = F.flatten(
        F.transform(names, lambda item: F.array(short(item, 2), short(item, 1)))
    )
    named = F.filter(forms, lambda item: item["name"].isNotNull())

    def order(a: Column, b: Column) -> Column:
        # Longer first, then the other defendants' mark: its text is the longer one.
        longer = _longer_first(a["name"], b["name"])
        mark = _longer_first(a["replacement"], b["replacement"])
        return F.when(F.length(a["name"]) != F.length(b["name"]), longer).otherwise(
            F.when(
                F.length(a["replacement"]) != F.length(b["replacement"]), mark
            ).otherwise(longer)
        )

    def hide(done: Column, item: Column) -> Column:
        pattern = F.concat(
            # A capital first letter, in any case after it, and not inside a mark.
            F.lit(r"(?U)(?<!\w)(?=\p{Lu})(?iu:"),
            _name_pattern(item["name"]),
            F.lit(r")(?!\w)(?![^\[\]]{0,11}\])"),
        )
        return F.regexp_replace(done, pattern, item["replacement"])

    return F.aggregate(F.array_sort(named, order), text, hide)


def _hide_plates_near_vehicles(text: Column) -> Column:
    """Short plate forms count only within 60 characters after a vehicle word."""
    found = matches(text, java_pattern(rules._HYPHENATED_PLATE))
    vehicle = java_pattern(rules._VEHICLE)
    start_state = F.struct(F.lit(0).alias("done"), F.lit("").alias("out"))

    def step(state: Column, match: Column) -> Column:
        window = F.greatest(match["start"] - 60, F.lit(0))
        before = F.substring(text, window + 1, match["start"] - window)
        shown = F.when(before.rlike(vehicle), PLATE).otherwise(match["text"])
        kept = F.substring(text, state["done"] + 1, match["start"] - state["done"])
        return F.struct(
            match["end"].alias("done"),
            F.concat(state["out"], kept, shown).alias("out"),
        )

    return F.aggregate(
        found,
        start_state,
        step,
        lambda state: F.concat(
            state["out"],
            F.substring(text, state["done"] + 1, F.length(text) - state["done"]),
        ),
    )


def mask(judgments: DataFrame) -> DataFrame:
    """Add `text`: `facts_raw` with places, names, plates and venues hidden.

    Needs `localities` (array of place names) and `redactions` (see `redactions`).
    The order of the rules is the order of `prefill_facts` and `mask_venues`.
    """

    def sub(pattern, replacement):
        return lambda text: F.regexp_replace(text, java_pattern(pattern), replacement)

    steps = (
        lambda text: _hide_places(text, F.col("localities")),
        lambda text: _hide_names(text, F.col("redactions")),
        sub(rules._CITY_ALIAS, PLACE),
        sub(rules._PLATE, PLATE),
        sub(rules._UNRESOLVED_PLATE, PLATE),
        sub(rules._STANDALONE_PLATE, PLATE),
        sub(rules._COMPACT_PLATE, PLATE),
        _hide_plates_near_vehicles,
        sub(rules._NAMED_VENUE, PLACE),
        sub(rules._ADDRESS, PLACE),
        _strip,
    )
    masked = judgments.withColumn("text", F.col("facts_raw"))
    # One column per rule: later rules read an earlier result more than once.
    for step in steps:
        masked = masked.withColumn("text", step(F.col("text")))
    return masked.withColumn("text", F.when(F.col("text") != "", F.col("text")))
