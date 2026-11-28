"""Prepare a conservative facts-only excerpt for human review."""

import re
import unicodedata
from collections.abc import Iterable

from src.sentencing_extract import ruling_start
from src.sentencing_places import (
    CITY,
    COMMUNES,
    DISTRICTS,
    HAMLETS,
    HCMC,
    PROVINCE,
)

HEADING_START = r"^[ \t#*_]*"
HEADING_END = r"[ \t#*_:.,;]*$"
OF_THE_COURT = r"\s+CỦA\s+T[ÒO]A\s+ÁN"
_NUMBERED_START = HEADING_START + r"(?:\d+[.)][ \t#*_]*)?"
_FACTS = re.compile(
    _NUMBERED_START + r"NỘI\s+DUNG\s+VỤ\s+ÁN(?:\s+HÌNH\s+SỰ)?" + HEADING_END,
    re.IGNORECASE | re.MULTILINE,
)
_REASONING = re.compile(
    _NUMBERED_START
    + rf"(?:NHẬN\s+ĐỊNH(?:{OF_THE_COURT})?|(?:HỘI\s+ĐỒNG\s+XÉT\s+XỬ\s+)?XÉT\s+THẤY)"
    + HEADING_END,
    re.IGNORECASE | re.MULTILINE,
)
_PROSECUTION = re.compile(
    r"\b(?:tại\s+phiên\s+t[òo]a(?:\s+hôm\s+nay)?\s*[,;:]?\s*)?"
    r"(?:đại\s+diện\s+(?:viện\s+kiểm\s+sát|VKS(?:ND)?)|kiểm\s+sát\s+viên)\b"
    r"|(?:^[ \t#*_>-]*|(?<=[.!?;])[ \t]+)"
    r"(?:tại\s+(?:bản\s+)?cáo\s+trạng|(?:bản\s+)?cáo\s+trạng\s+số)\b",
    re.IGNORECASE | re.MULTILINE,
)
_OUTCOME = re.compile(
    r"\b(?:xử\s+phạt|tuyên\s+(?:phạt|án)|phạt\s+tù|(?:năm|tháng|ngày)\s+t[ùũ]"
    r"|t[ùũ]\s+chung\s+thân|tử\s+hình|án\s+treo|mức\s+án|hình\s+phạt\s+chung"
    r"|thời\s+gian\s+(?:chấp\s+hành|thử\s+thách))\b",
    re.IGNORECASE,
)


def _words(phrases: Iterable[str]) -> str:
    return "|".join(r"\s+".join(phrase.split()) for phrase in phrases)


# Court names stop at district level and also use abbreviations.
_COURT_LOCALITY = re.compile(
    rf"\b(?:{_words((PROVINCE, CITY, *DISTRICTS))}|TP\.|Q\.|H\.)\s*([^,;\n()]+)",
    re.IGNORECASE,
)

# _ADDRESS swallows the rest of a sentence, so it takes administrative units only.
# A named venue is short, so it also takes streets, hamlet-like words and institutions.
_ADMIN_UNITS = (PROVINCE, CITY, *DISTRICTS, *COMMUNES, *HAMLETS)
_VENUE_PHRASES = (
    *_ADMIN_UNITS,
    *("đặc khu", "khu vực", "bản", "buôn", "làng", "khu phố", "khu dân cư"),
    *("tổ dân phố", "tổ", "đường", "phố", "hẻm", "ngõ", "ngách", "quốc lộ"),
    *("tỉnh lộ", "cầu", "khu công nghiệp", "chợ", "bến xe", "bệnh viện", "trường"),
    *("công an", "tòa án nhân dân", "toà án nhân dân", "tand", "ubnd"),
    "ủy ban nhân dân",
)
_VENUE = _words(_VENUE_PHRASES) + r"|TP\.?|Q\.|H\."
_UPPER = "A-ZÀÁẢÃẠĂẰẮẲẴẶÂẦẤẨẪẬĐÈÉẺẼẸÊỀẾỂỄỆÌÍỈĨỊÒÓỎÕỌÔỒỐỔỖỘƠỜỚỞỠỢÙÚỦŨỤƯỪỨỬỮỰỲÝỶỸỴ"
_TITLE = rf"[{_UPPER}][^\W\d_]*\d*"
_NAMED_VENUE = re.compile(
    rf"\b(?i:{_VENUE})(?:[ \t]+|(?<=\.)(?=[{_UPPER}\d]))"
    rf"(?:(?i:số)[ \t]+)?(?:\[ĐỊA DANH\]|\d+[A-Za-z0-9]*(?:[./-][A-Za-z0-9]+)*"
    rf"|{_TITLE}(?:[ \t]+{_TITLE})*)"
    r"(?!\w)",
)
_ADDRESS = re.compile(
    r"\b(?:địa\s+chỉ|nơi\s+(?:cư\s+trú|thường\s+trú|tạm\s+trú)|hộ\s+khẩu\s+thường\s+trú)"
    r"[ \t]*(?::|là\b|tại\b)[ \t]*[^.;!?\r\n]+"
    r"|\b(?:tại|thuộc|trên\s+địa\s+bàn)\s+"
    rf"(?:{_words(_ADMIN_UNITS)})\s+"
    r"[^\W\d_][^.;!?\r\n]*",
    re.IGNORECASE,
)
_PLATE_PREFIX = r"(?:BKS|biển\s+(?:kiểm\s+soát|số)(?:\s+xe)?)"
_PLATE_NUMBER = (
    r"\d{2}\s*[-–.]?\s*[A-Z]\s*\d?\s*[-–.:]?\s*\d{3,6}(?:\s*[.-]\s*\d{1,3})?"
)
_PLATE = re.compile(
    rf"\b{_PLATE_PREFIX}\s*[:.]?\s*{_PLATE_NUMBER}(?!\w)",
    re.IGNORECASE,
)
_UNRESOLVED_PLATE = re.compile(
    rf"\b{_PLATE_PREFIX}\s*[:.]?\s*(?=\d)[^,;!?\r\n]+",
    re.IGNORECASE,
)


_STANDALONE_PLATE = re.compile(
    r"(?<!\w)\d{2}[ -]?[A-Z](?:[0-9]|[A-Z])?(?:\s*[-–.]\s*|\s+)\d{3}(?:\.\d{2}|\d{1,2})(?!\w)",
)
# Every spelling of Ho Chi Minh City, with or without its city prefix.
_CITY_ALIAS = re.compile(
    rf"\b(?:(?:thành\s+ph\s*ố|TP\.?)\s*)?{_words((HCMC,))}\b"
    r"|\b(?:TP\.?\s*)?HCM\b|\bSài\s+Gòn\b",
    re.IGNORECASE,
)


def _redact(text: str, values: Iterable[str], replacement: str) -> str:
    names = {
        unicodedata.normalize("NFC", value).strip() for value in values if value.strip()
    }
    for name in sorted(names, key=lambda value: (-len(value), value)):
        tokens = r"\s+".join(map(re.escape, name.split()))
        text = re.sub(rf"(?<!\w){tokens}(?!\w)", replacement, text, flags=re.IGNORECASE)
    return text


def mask_venues(text: str, *, localities: Iterable[str] = ()) -> str:
    """Mask common venue cues in a draft for subsequent human review."""
    text = unicodedata.normalize("NFC", text)
    text = _CITY_ALIAS.sub("[ĐỊA DANH]", text)
    text = _redact(text, localities, "[ĐỊA DANH]")
    text = _PLATE.sub("[BIỂN SỐ]", text)
    text = _UNRESOLVED_PLATE.sub("[BIỂN SỐ]", text)
    text = _STANDALONE_PLATE.sub("[BIỂN SỐ]", text)
    text = _NAMED_VENUE.sub("[ĐỊA DANH]", text)
    return _ADDRESS.sub("[ĐỊA DANH]", text).strip()


def prefill_facts(
    markdown: str,
    *,
    defendant_names: Iterable[str] = (),
    court: str | None = None,
    localities: Iterable[str] = (),
) -> str | None:
    """Return a candidate facts excerpt, pending review for labels and identifying clues."""
    markdown = unicodedata.normalize("NFC", markdown)
    ruling = ruling_start(markdown)
    end = ruling if ruling is not None else len(markdown)
    facts = _FACTS.search(markdown, 0, end)
    if facts is None:
        return None

    boundaries = [ruling] if ruling is not None else []
    for marker in (_PROSECUTION, _REASONING):
        match = marker.search(markdown, facts.end(), end)
        if match:
            boundaries.append(match.start())
    if not boundaries:
        return None

    text = markdown[facts.end() : min(boundaries)].strip()
    if not text or _OUTCOME.search(text):
        return None

    court_names = [court] if court else []
    if court:
        court_names.extend(_COURT_LOCALITY.findall(court))
    text = _redact(text, [*court_names, *localities], "[ĐỊA DANH]")
    return mask_venues(_redact(text, defendant_names, "[BỊ CÁO]")) or None
