"""The table that composes Vietnamese text. Applied here in Python, in Spark's order."""

import unicodedata
from itertools import permutations

import pytest

from src.pipeline.compose import PAIRS


# Every Vietnamese vowel, with each tone or none, in both cases.
LETTERS = [
    unicodedata.normalize("NFC", vowel + tone)
    for vowel in "aăâeêioôơuưyAĂÂEÊIOÔƠUƯY"
    for tone in ("", *map(chr, (0x300, 0x301, 0x303, 0x309, 0x323)))
]


def apply(text: str) -> str:
    for sequence, letter in PAIRS:
        text = text.replace(sequence, letter)
    return text


def spellings(letter: str):
    """Every way to write a letter that Unicode treats as the same."""
    base, *marks = unicodedata.normalize("NFD", letter)
    heads = [(base, marks)]
    for mark in marks:
        head = unicodedata.normalize("NFC", base + mark)
        heads.append((head, [other for other in marks if other != mark]))
    for head, rest in heads:
        for order in permutations(rest):
            spelling = head + "".join(order)
            if unicodedata.normalize("NFC", spelling) == letter:
                yield spelling


@pytest.mark.parametrize("letter", LETTERS)
def test_every_spelling_of_a_letter_becomes_one_character(letter):
    for spelling in spellings(letter):
        assert apply(spelling) == letter, [hex(ord(c)) for c in spelling]


def test_whole_words_match_python_normalisation():
    words = "Tòa án nhân dân quyết định: Xử phạt bị cáo Nguyễn Văn Hưởng tù"
    assert apply(unicodedata.normalize("NFD", words)) == words


# Marks on letters Vietnamese does not use, found in damaged text.
@pytest.mark.parametrize(
    "base,mark",
    [
        ("t", 0x323),
        ("T", 0x323),
        ("r", 0x301),
        ("u", 0x306),
        ("i", 0x30C),
        (chr(0xF5), 0x301),
    ],
)
def test_stray_marks_compose_as_normalisation_would(base, mark):
    spelling = base + chr(mark)
    assert apply(spelling) == unicodedata.normalize("NFC", spelling)
    assert len(apply(spelling)) == 1


@pytest.mark.parametrize("base,mark", [(0x1EDD, 0x323), (0xF5, 0x323)])
def test_a_second_mark_is_reordered_as_normalisation_would(base, mark):
    spelling = chr(base) + chr(mark)
    assert apply(spelling) == unicodedata.normalize("NFC", spelling) != spelling


@pytest.mark.parametrize("character", [chr(0x2126), chr(0x9DC)])
def test_the_rare_replaced_characters_seen_in_the_corpus(character):
    assert apply(character) == unicodedata.normalize("NFC", character)


def test_every_replacement_keeps_the_meaning_of_the_text():
    # So text left in composed form is exactly what normalisation would give.
    for sequence, letter in PAIRS:
        assert unicodedata.normalize("NFD", sequence) == unicodedata.normalize(
            "NFD", letter
        )


def test_longer_sequences_come_first():
    lengths = [len(sequence) for sequence, _ in PAIRS]
    assert lengths == sorted(lengths, reverse=True)
