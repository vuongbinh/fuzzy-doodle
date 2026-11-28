"""Conservative extraction of defendant-level immediate prison terms."""

import re
import unicodedata
from typing import TypedDict


class PrisonTerm(TypedDict):
    defendant: str
    months: float
    evidence: str


_RULING = re.compile(
    r"^[ \t#*_\[\]]*(?:\d+[.)]\s*)?QUYẾT\s+ĐỊNH[ \t#*_:.,;\[\]]*$",
    re.IGNORECASE | re.MULTILINE,
)
_BANNER = re.compile(
    r"^[ \t]*CỘNG\s+H(?:ÒA|OÀ)\s+XÃ\s+HỘI\s+CHỦ\s+NGHĨA\s+VIỆT\s+NAM[ \t]*$",
    re.IGNORECASE | re.MULTILINE,
)
# "phạt" as PDF text may render it: split by a space, or "¹" from a legacy font.
PENALTY_VERB = r"ph\s*[ạ¹]t"
_ACTION = re.compile(
    rf"(?:\bxử\s+{PENALTY_VERB}"
    r"|^[ \t]*(?:[-–]|\d+[.)])?[ \t]*phạt(?!\s+chung\s+cho\b))\b",
    re.IGNORECASE | re.MULTILINE,
)
_TERM = re.compile(
    r"(?<![\w/])(?:(?P<years>\d{1,3})(?:\s*\([^()]{1,45}\))?\s*năm"
    r"(?:\s*(?:và\s+)?(?P<extra_months>\d{1,3})(?:\s*\([^()]{1,45}\))?"
    r"\s*tháng)?|(?P<months>\d{1,3})(?:\s*\([^()]{1,45}\))?\s*tháng)"
    r"\s+t[ùï]\b",
    re.IGNORECASE,
)
_NAME = r"[^\W\d_]+(?:[ -][^\W\d_]+){0,9}"
_NAME_FIRST = re.compile(
    rf"^\s*:?\s*(?:bị\s+cáo\s*:?\s*)?(?P<name>{_NAME})\s*(?:\(\s*(?P<alias>{_NAME})\s*\))?\s*[:,]?\s*$",
    re.IGNORECASE,
)
_DURATION_FIRST = re.compile(
    rf"^\s+(?:đối\s+với\s+)?bị\s+cáo\s+(?P<name>{_NAME}?)"
    r"(?=\s*(?:[.,;:\n]|$)|\s+về\s+tội\b)",
    re.IGNORECASE,
)
_NONFINAL_PREFIX = re.compile(
    r"\b(?:không|đề\s+nghị)\s*$",
    re.IGNORECASE,
)
_EXCLUDED = re.compile(
    r"\b(?:án\s+treo|tổng\s+hợp|chung\s+thân|tử\s+hình|đề\s+nghị)\b",
    re.IGNORECASE,
)
_BAD_NAME = re.compile(
    r"\b(?:bị\s+cáo|đến|và|các|từ|về|cùng|đối\s+với)\b",
    re.IGNORECASE,
)


def name_key(text: str) -> str:
    """Compare names and offence titles regardless of case, spacing and Unicode form."""
    return " ".join(unicodedata.normalize("NFC", text).casefold().split())


def ruling_start(markdown: str) -> int | None:
    """Return the first standalone dispositive heading boundary, if present."""
    section = ruling_section(markdown)
    return section[0] if section else None


def ruling_section(markdown: str) -> tuple[int, str] | None:
    """Return the first heading offset and primary dispositive text."""
    first_heading = _RULING.search(markdown)
    if not first_heading:
        return None

    appendix = _BANNER.search(markdown, first_heading.end())
    document_end = appendix.start() if appendix else len(markdown)
    last_heading = first_heading
    for heading in _RULING.finditer(markdown, first_heading.end(), document_end):
        last_heading = heading
    return first_heading.start(), markdown[last_heading.end() : document_end]


def extract(markdown: str) -> list[PrisonTerm]:
    """Return only unambiguous defendant-specific terms from the ruling."""
    section = ruling_section(unicodedata.normalize("NFC", markdown))
    if section is None:
        return []

    _, ruling = section
    actions = list(_ACTION.finditer(ruling))
    candidates: dict[str, list[PrisonTerm | None]] = {}
    for index, action in enumerate(actions):
        if _NONFINAL_PREFIX.search(
            ruling[max(0, action.start() - 50) : action.start()]
        ):
            continue

        end = actions[index + 1].start() if index + 1 < len(actions) else len(ruling)
        span = ruling[action.end() : end]
        terms = list(_TERM.finditer(span))
        if not terms:
            continue

        term = terms[0]
        before = span[: term.start()]
        after = span[term.end() :]
        name_match = (
            _DURATION_FIRST.match(after)
            if not before.strip(" \r\n\t:")
            else _NAME_FIRST.fullmatch(" ".join(before.split()))
        )
        if not name_match:
            continue
        defendant = name_match["name"]
        alias = name_match.groupdict().get("alias")
        if _BAD_NAME.search(defendant) or (
            alias and (len(alias.split()) < 2 or not alias.istitle())
        ):
            continue

        key = defendant.casefold()
        bucket = candidates.setdefault(key, [])
        if len(terms) != 1 or _EXCLUDED.search(span) or term.start() > 120:
            bucket.append(None)
            continue

        years = int(term["years"] or 0)
        extra_months = int(term["extra_months"] or 0)
        months = 12 * years + extra_months + int(term["months"] or 0)
        if months <= 0 or extra_months >= 12:
            bucket.append(None)
            continue

        evidence_end = term.end()
        if name_match.re is _DURATION_FIRST:
            evidence_end += name_match.end()
        evidence = ruling[action.start() : action.end() + evidence_end]
        bucket.append(
            {"defendant": defendant, "months": float(months), "evidence": evidence}
        )

    return [
        bucket[0] for bucket in candidates.values() if len(bucket) == 1 and bucket[0]
    ]
