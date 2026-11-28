"""Prepare a conservative facts-only excerpt for human review."""

import re
import unicodedata
from collections.abc import Iterable

from src.sentencing_extract import PENALTY_VERB, ruling_start
from src.sentencing_places import (
    CITY,
    COMMUNES,
    COURTS,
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


def _words(phrases: Iterable[str]) -> str:
    return "|".join(r"\s+".join(phrase.split()) for phrase in phrases)


def _spaced(phrase: str) -> str:
    """Match a phrase even where PDF text put a space inside one of its words."""
    return r"\s+".join(
        r"\s?".join(re.findall(r"\[[^]]*]|.", word)) for word in phrase.split()
    )


_PENALTY = rf"(?:{PENALTY_VERB}|{_spaced('phạt')})"
_PRISON = _spaced("t[ùũ]")
_OUTCOME = re.compile(
    rf"\b(?:(?:{_spaced('xử')}|{_spaced('tuyên')})\s+{_PENALTY}"
    rf"|{_PENALTY}\s+{_PRISON}"
    rf"|(?:{_spaced('năm')}|{_spaced('tháng')}|{_spaced('ngày')})\s+{_PRISON}"
    rf"|{_PRISON}\s+{_spaced('chung thân')}"
    rf"|{_spaced('hình')}\s+{_PENALTY}\s+{_spaced('chung')}"
    rf"|{_spaced('thời gian')}\s+(?:{_spaced('chấp hành')}|{_spaced('thử thách')})"
    rf"|{'|'.join(map(_spaced, ('tuyên án', 'tử hình', 'án treo', 'mức án')))})\b",
    re.IGNORECASE,
)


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
    *("công an", *COURTS, "ubnd", "ủy ban nhân dân"),
)
_VENUE = "|".join(map(_spaced, _VENUE_PHRASES)) + r"|TP\.?|Q\.|H\."
_UPPER = "A-ZÀÁẢÃẠĂẰẮẲẴẶÂẦẤẨẪẬĐÈÉẺẼẸÊỀẾỂỄỆÌÍỈĨỊÒÓỎÕỌÔỒỐỔỖỘƠỜỚỞỠỢÙÚỦŨỤƯỪỨỬỮỰỲÝỶỸỴ"
_TITLE = rf"[{_UPPER}][^\W\d_]*\d*"
# A wrapped line continues a venue name. A blank line starts a new paragraph.
_LINE_BREAK = r"[ \t]*\n[ \t]*"
_NAME_GAP = rf"(?:[ \t]+|{_LINE_BREAK})"
# At the end of a line, "H." or "Q." is usually a person's initial closing a sentence.
_CUE_GAP = rf"(?:[ \t]+|(?<![HhQq]\.){_LINE_BREAK}|(?<=\.)(?=[{_UPPER}\d]))"
# "bản" also means a document, so these titles after it are not hamlet names.
_NOT_A_TITLE = r"(?!(?i:cáo\s+trạng|kết\s+luận)\b)"
_NAMED_VENUE = re.compile(
    rf"\b(?i:{_VENUE}){_CUE_GAP}{_NOT_A_TITLE}"
    rf"(?:(?i:số){_NAME_GAP})?(?:\[ĐỊA DANH\]|\d+[A-Za-z0-9]*(?:[./-][A-Za-z0-9]+)*"
    rf"|{_TITLE}(?:{_NAME_GAP}{_TITLE})*)"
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
_SERIES = "[A-ZĐ]"
_PLATE_NUMBER = (
    rf"\d{{2}}\s*[-–.]?\s*{_SERIES}\s*\d?\s*[-–.:]?\s*\d{{3,6}}(?:\s*[.-]\s*\d{{1,3}})?"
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
    # Two letters, a space and a year form a case reference such as "12 HS 2019".
    rf"(?<!\w)(?!\d{{2}}[ -]?{_SERIES}{{2}}\s+(?:19|20)\d{{2}}(?![\d.]))"
    rf"\d{{2}}[ -]?{_SERIES}(?:[0-9]|{_SERIES})?(?:\s*[-–.]\s*|\s+)"
    r"\d{3}(?:\.\d{2}|\d{1,2})(?!\w)"
)
# Series and number written together. A slash marks a case or statute number.
_COMPACT_PLATE = re.compile(
    rf"(?<![\w/])\d{{2}}{_SERIES}{{1,2}}(?:\d{{3,4}}\.\d{{2}}|\d{{4,6}})(?![\w/])"
)
# Short or partly hidden numbers still show the province, but look like other codes,
# so they count only shortly after a vehicle word.
_HYPHENATED_PLATE = re.compile(
    rf"(?<![\w/])\d{{2}}(?:\s*[-–]\s*{_SERIES}{{1,2}}\d?\s*[-–.:]?"
    rf"|[ .]?{_SERIES}{{1,2}}\d?\s*[-–:])"
    r"\s*(?:…|[\dxXyY*…](?:[.-]?[\dxXyY*…])+)(?![\w/])"
)
_VEHICLE = re.compile(
    r"\b(?:xe|BKS|BS|"
    + "|".join(map(_spaced, ("biển", "kiểm soát", "đăng ký", "mô tô", "ô tô")))
    + r")\b",
    re.IGNORECASE,
)
# Every spelling of Ho Chi Minh City, with or without its city prefix.
_CITY_ALIAS = re.compile(
    rf"\b(?:(?:{_spaced(CITY)}|TP\.?)\s*)?{_words((HCMC,))}\b"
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


def _mask_near_vehicle(match: re.Match[str]) -> str:
    before = match.string[max(0, match.start() - 60) : match.start()]
    return "[BIỂN SỐ]" if _VEHICLE.search(before) else match[0]


def mask_venues(text: str, *, localities: Iterable[str] = ()) -> str:
    """Mask common venue cues in a draft for subsequent human review."""
    text = unicodedata.normalize("NFC", text)
    text = _CITY_ALIAS.sub("[ĐỊA DANH]", text)
    text = _redact(text, localities, "[ĐỊA DANH]")
    text = _PLATE.sub("[BIỂN SỐ]", text)
    text = _UNRESOLVED_PLATE.sub("[BIỂN SỐ]", text)
    text = _STANDALONE_PLATE.sub("[BIỂN SỐ]", text)
    text = _COMPACT_PLATE.sub("[BIỂN SỐ]", text)
    text = _HYPHENATED_PLATE.sub(_mask_near_vehicle, text)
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
