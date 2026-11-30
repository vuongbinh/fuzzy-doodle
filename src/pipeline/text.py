"""The tested Python regular expressions, run by Spark's Java engine."""

import re


def java_pattern(pattern: re.Pattern) -> str:
    """The same regular expression for Java: same flags, Unicode classes, "\\n" lines."""
    flags = "Ud"
    if pattern.flags & re.IGNORECASE:
        flags += "iu"
    if pattern.flags & re.MULTILINE:
        flags += "m"
    # Java forbids "_" in group names; Spark reads groups by number anyway.
    return f"(?{flags})" + re.sub(r"\(\?P<\w+>", "(", pattern.pattern)


def matches(column, pattern: str):
    """Every match as `array<struct<start, end, text>>`, like Python's `finditer`.

    Positions count characters from 0. The pattern must not match empty text.
    """
    from pyspark.sql import functions as F

    found = F.regexp_extract_all(column, F.lit(pattern), F.lit(0))
    # Splitting on the pattern leaves the text before each match.
    pieces = F.zip_with(
        found,
        F.slice(F.split(column, pattern, -1), F.lit(1), F.size(found)),
        lambda text, gap: F.struct(gap.alias("gap"), text.alias("text")),
    )
    nothing = F.struct(
        F.lit(0).alias("end"),
        F.array().cast("array<struct<start:int,end:int,text:string>>").alias("found"),
    )

    def place(state, piece):
        start = state["end"] + F.length(piece["gap"])
        end = start + F.length(piece["text"])
        item = F.struct(
            start.alias("start"), end.alias("end"), piece["text"].alias("text")
        )
        return F.struct(
            end.alias("end"), F.concat(state["found"], F.array(item)).alias("found")
        )

    return F.aggregate(pieces, nothing, place, lambda state: state["found"])
