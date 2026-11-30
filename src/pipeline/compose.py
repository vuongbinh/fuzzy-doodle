"""Compose Vietnamese text with Spark's own functions.

Part of the corpus writes a tone mark as a separate character, which the text rules
do not match. Spark has no Unicode normalisation, so a table of equivalent
spellings is replaced instead. Each replacement keeps the meaning of the text, so
a result in composed form is exactly what normalisation would give.
"""

import unicodedata
from itertools import combinations, permutations
from string import ascii_letters


_VOWELS = "aăâeêioôơuưy"
# Grave, acute, tilde, hook above and dot below, as numbers: combining marks are
# invisible in source code.
_TONES = ("", *map(chr, (0x300, 0x301, 0x303, 0x309, 0x323)))
# Those, with circumflex, breve, ring, caron and horn.
_MARKS = _TONES[1:] + tuple(map(chr, (0x302, 0x306, 0x30A, 0x30C, 0x31B)))
# Single characters seen in the corpus that normalisation replaces.
_SINGLE = (chr(0x2126), chr(0x9DC))
# Text without one of these cannot need a replacement.
_NEEDS_WORK = "[\\u0300-\\u036f\\u2126\\u09dc]"


def _spellings(letter: str) -> set[str]:
    """Every other way to write `letter` that Unicode treats as the same."""
    base, *marks = unicodedata.normalize("NFD", letter)
    found = set()
    for size in range(len(marks) + 1):
        for chosen in combinations(range(len(marks)), size):
            head = unicodedata.normalize(
                "NFC", base + "".join(marks[i] for i in chosen)
            )
            if len(head) != 1:
                continue
            rest = [mark for i, mark in enumerate(marks) if i not in chosen]
            for order in permutations(rest):
                spelling = head + "".join(order)
                if (
                    spelling != letter
                    and unicodedata.normalize("NFC", spelling) == letter
                ):
                    found.add(spelling)
    return found


def _table() -> list[tuple[str, str]]:
    letters = {
        unicodedata.normalize("NFC", vowel + tone)
        for vowel in _VOWELS + _VOWELS.upper()
        for tone in _TONES
    }
    pairs = {spelling: letter for letter in letters for spelling in _spellings(letter)}
    # Damaged text also puts marks on other Latin letters, such as "t" with a dot.
    for base in (*ascii_letters, *letters):
        for mark in _MARKS:
            normal = unicodedata.normalize("NFC", base + mark)
            if normal != base + mark:
                pairs[base + mark] = normal
    pairs |= {char: unicodedata.normalize("NFC", char) for char in _SINGLE}
    # Longer spellings first, so that no shorter one splits them.
    return sorted(pairs.items(), key=lambda pair: (-len(pair[0]), pair[0]))


PAIRS = _table()


def composed(text):
    """The text with every spelling in the table composed."""
    from pyspark.sql import functions as F

    table = F.array(
        *(
            F.struct(F.lit(spelling).alias("spelling"), F.lit(letter).alias("letter"))
            for spelling, letter in PAIRS
        )
    )
    replaced = F.aggregate(
        table,
        text,
        lambda done, pair: F.replace(done, pair["spelling"], pair["letter"]),
    )
    return F.when(text.rlike(_NEEDS_WORK), replaced).otherwise(text)
