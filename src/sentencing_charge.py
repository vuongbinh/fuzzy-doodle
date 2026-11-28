"""Provisional single-defendant charge metadata from express judicial findings."""

import re
import unicodedata
from typing import TypedDict

from src.sentencing_extract import _ACTION, PENALTY_VERB, name_key, ruling_section
from src.sentencing_facts import HEADING_END, HEADING_START, OF_THE_COURT


class Charge(TypedDict):
    offense: str
    article: str


# Narrower than the facts cut: charge findings take the full, unnumbered heading only.
_FINDINGS = re.compile(
    HEADING_START + r"NHẬN\s+ĐỊNH" + OF_THE_COURT + HEADING_END,
    re.IGNORECASE | re.MULTILINE,
)
_QUOTED = (
    r"""[“"”‘']\s*([^\r\n“"”‘'!?;]{1,100}(?:\n[^“"”‘'!?;]{1,100}){0,2}?)\s*[”"“’']"""
)
_GUILTY = re.compile(r"\bphạm\s+tội\b", re.IGNORECASE)
_PLURAL = re.compile(r"\b(?:các|những|hai|ba)\s+bị\s+cáo\b", re.IGNORECASE)
_OTHER_CHARGE = re.compile(
    r"""\b(?:và|về)\s+tội\b|[,;]\s*[“"‘]|\bvà\s+[“"‘]""", re.IGNORECASE
)
_SENTENCING_DEFENDANT = rf"\bxử\s+{PENALTY_VERB}\s*:?\s*bị\s+cáo\s+"
_PROVISION = (
    r"(?:(?:các\s+)?điểm\s+[a-zđ](?:\s*,\s*[a-zđ])*\s+)?"
    r"(?:khoản\s+(?P<clause>[1-9]\d?)\s+)?"
    r"điều\s+(?P<article>[1-9]\d{0,2})\b"
)
_OPERATIVE_APPLICATION = re.compile(
    r"\b(?:áp\s+dụng|căn\s+cứ(?:\s+vào)?(?:\s+áp\s+dụng)?)\s*:?\s*" + _PROVISION,
    re.IGNORECASE,
)
_STATUTE = re.compile(
    r"\s*(?:,\s*)?(?:theo\s+(?:quy\s+định\s+tại\s+)?|(?:được\s+)?quy\s+định\s+tại\s+)"
    + _PROVISION
    + r"(?:\s+(?:của\s+)?(?:bộ\s+luật\s+hình\s+sự|BLHS)"
    r"(?:\s+(?:năm\s+)?(?P<year>\d{4}))?)?",
    re.IGNORECASE,
)
_AMBIGUOUS_LINK = re.compile(
    r"^\s*(?:(?:[,;]|và|hoặc)\s*(?:điểm|khoản|điều)\s|"
    r"(?:của\s+)?(?:bộ\s+luật|luật)\s)",
    re.IGNORECASE,
)


def extract_charge(markdown: str, defendant: str) -> Charge | None:
    """Return a charge only where court findings explicitly associate it with a statute."""
    if not defendant.strip():
        return None
    markdown = unicodedata.normalize("NFC", markdown)
    section = ruling_section(markdown)
    if section is None:
        return None
    first_heading, ruling = section
    if _PLURAL.search(ruling) or len(_GUILTY.findall(ruling)) != 1:
        return None

    name = r"\s+".join(
        re.escape(token) for token in unicodedata.normalize("NFC", defendant).split()
    )
    if re.search(
        _SENTENCING_DEFENDANT + rf"(?!{name}(?=\s*(?:[\d(),:;.]|$)))", ruling, re.I
    ):
        return None
    verdict = re.search(
        rf"\btuyên\s+bố\s*:?\s*(?:bị\s+cáo\s+)?{name}\s*"
        rf"(?:\([^()\d]{{1,60}}\)\s*)?phạm\s+tội\s*:?\s*{_QUOTED}",
        ruling,
        re.IGNORECASE,
    )
    if not verdict or _OTHER_CHARGE.search(ruling[verdict.end() :]):
        return None
    offense = name_key(verdict[1])
    if not offense or not any(character.isalpha() for character in offense):
        return None

    sections = [ruling[verdict.start() :]]
    findings = _FINDINGS.search(markdown, 0, first_heading)
    if findings:
        sections.append(markdown[findings.end() : first_heading])
    links: set[tuple[str | None, str, str | None]] = set()
    for section in sections:
        for match in re.finditer(rf"\btội\s*:?\s*{_QUOTED}", section, re.IGNORECASE):
            if name_key(match[1]) != offense:
                continue
            law = _STATUTE.match(section, match.end())
            if not law:
                continue
            if _AMBIGUOUS_LINK.match(section[law.end() :]):
                return None
            links.add((law["clause"], law["article"], law["year"]))
    provisions = {(clause, article) for clause, article, _ in links}
    years = {year for _, _, year in links if year}
    if len(provisions) != 1 or len(years) > 1:
        return None
    ((clause, article),) = provisions
    action = _ACTION.search(ruling, verdict.end())
    before_sentence = action.start() if action else len(ruling)
    application = _OPERATIVE_APPLICATION.search(
        ruling, verdict.end(), before_sentence
    ) or _OPERATIVE_APPLICATION.search(ruling, 0, verdict.start())
    if (
        application
        and application["clause"]
        and (
            application["article"] != article
            or (clause is not None and application["clause"] != clause)
        )
    ):
        return None
    year = next(iter(years), "?")
    provision = f"BLHS{year}:{article}"
    if clause:
        provision += f".{clause}"
    return {"offense": offense, "article": provision}
