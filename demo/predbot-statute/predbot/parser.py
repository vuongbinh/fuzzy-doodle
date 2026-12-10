"""Dual-input parser for PredBot:
1. Leakage-safe extraction for pasted Vietnamese court judgments / indictments.
2. Bilingual (Vietnamese & English) statutory + tabular feature parser for short scenarios.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from banan.extract import (  # noqa: E402
    ART2GROUP,
    GROUP_ARTS,
    _is_blhs,
    clean,
    feat_danhbac,
    feat_giaothong,
    feat_matuy,
    header_flags,
    mask_pii,
    nhan_than_cung_toi,
    parse_decision,
    pretrial_text,
    property_value,
    province,
    split_sections,
    tien_an,
    tien_su,
    truy_to,
)
from predbot.statutes import ARTICLES, DRUG_NAMES, DRUG_THRESHOLDS, L, Localised  # noqa: E402

NAN = float("nan")
SUPPORTED_ARTS = ("173", "249", "250", "251", "255", "260", "321", "322")
_NUM_TOK = r"(?:\d{1,3}(?:[.,]\d{3})+|\d+)(?:[.,]\d+)?"
_TWO_OR_MORE = r"(?:\d{2,}|0?[2-9]|hai|ba|bốn|năm|sáu|bảy|tám|chín|mười|nhiều|two|three|four|five|six|seven|eight|nine|ten|several|multiple)"


@dataclass
class ParsedCase:
    article: int
    clause: int
    diem: str
    why: Localised
    mitigating: list[Localised]
    aggravating: list[Localised]
    raw_row: dict[str, object]
    phobert_text: str
    bi_cao_tag: str
    truy_to_str: str
    input_mode: str


# ---------------------------------------------------------------- helpers

_NUM_WORDS = {
    "một": 1, "hai": 2, "ba": 3, "bốn": 4, "năm": 5, "sáu": 6, "bảy": 7, "tám": 8, "chín": 9, "mười": 10,
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
}

_MITIGATING_RULES: list[tuple[str, Localised, str]] = [
    ("confess", L("thành khẩn khai báo, ăn năn hối cải", "honest confession or remorse"),
     r"thành\s+khẩn|ăn\s+năn|hối\s+cải|confess|remorse|admitted\s+guilt"),
    ("repair", L("tự nguyện sửa chữa, bồi thường thiệt hại hoặc khắc phục hậu quả", "harm returned or compensated"),
     r"bồi\s+thường|khắc\s+phục|trả\s+lại\s+tài\s+sản|đã\s+trả\s+lại|compensat|returned\s+(?:the\s+)?(?:property|it|money)|repaid|restitution"),
    ("first", L("phạm tội lần đầu và thuộc trường hợp ít nghiêm trọng", "first-time minor offence"),
     r"phạm\s+tội\s+lần\s+đầu|lần\s+đầu\s+phạm\s+tội|first[-\s]+(?:time\s+)?offen[cs]e|first[-\s]+time"),
    ("surrender", L("người phạm tội tự thú hoặc đầu thú", "surrendered to authorities"),
     r"tự\s+thú|đầu\s+thú|surrender|turned\s+(?:himself|herself|themselves)\s+in"),
    ("victim_plea", L("bị hại hoặc đại diện bị hại xin giảm nhẹ hình phạt", "victim requested leniency"),
     r"bị\s+hại\s+xin\s+giảm|xin\s+giảm\s+nhẹ|bãi\s+nại|leniency|forgave"),
    ("pregnant", L("người phạm tội là phụ nữ có thai", "defendant is pregnant"),
     r"(?:bị\s+cáo|người\s+phạm\s+tội)\s+(?:đang\s+)?mang\s+thai|đang\s+có\s+thai|pregnant\s+defendant"),
]

_AGGRAVATING_RULES: list[tuple[str, Localised, str]] = [
    ("organised", L("phạm tội có tổ chức", "organised crime"),
     r"có\s+tổ\s+chức|băng\s+nhóm\s+có\s+tổ\s+chức|organi[sz]ed\s+(?:group|crime|gang)|\borgani[sz]ed\b"),
    ("professional", L("phạm tội có tính chất chuyên nghiệp", "professional nature"),
     r"tính\s+chất\s+chuyên\s+nghiệp|chuyên\s+nghiệp|\bprofessional\b"),
    ("multi_times", L("phạm tội 02 lần trở lên", "committed two or more times"),
     rf"{_TWO_OR_MORE}\s+(?:lần|times)"),
    ("dangerous_recidivism", L("tái phạm nguy hiểm", "dangerous recidivism"),
     r"tái\s+phạm\s+nguy\s+hiểm|dangerous\s+recidivis"),
    ("repeat", L("tái phạm", "recidivism (repeat offender)"),
     r"\btái\s+phạm\b(?!\s+nguy\s+hiểm)|repeat\s+offender|\brecidivis"),
    ("vulnerable", L("phạm tội đối với người dưới 16 tuổi, phụ nữ có thai hoặc người già yếu", "committed against a child, pregnant woman, or elderly person"),
     r"(?:đối\s+với|nạn\s+nhân\s+là|bị\s+hại\s+là|cho)\s+[^.;]{0,25}?(?:trẻ\s+em|người\s+già|dưới\s+1[368]\s+tuổi|phụ\s+nữ\s+có\s+thai)|(?:child|minor|elderly)\s+victim|under\s+1[368]"),
]

_RE_JUDGMENT_MARKERS = re.compile(
    r"N\s?Ộ\s?I\s+D\s?U\s?N\s?G\s+V\s?Ụ\s+Á\s?N|NHẬN\s+ĐỊNH\s+CỦA\s+T[OÒ]A|QU\s?Y?\s?Ế?\s?T\s+Đ\s?Ị\s?N\s?H\s*:|"
    r"T[OÒ]A\s+Á\s?N\s+N\s?H\s?Â\s?N\s+D\s?Â\s?N|Cáo\s+trạng\s+số"
)

_RE_OUT_OF_SCOPE = re.compile(
    r"(?i)\b(?:lừa\s+đảo|cướp\s+tài\s+sản|cướp\s+giật|giết\s+người|hiếp\s+dâm|cưỡng\s+dâm|tham\s+ô|"
    r"nhận\s+hối\s+lộ|rửa\s+tiền|bắt\s+cóc|fraud|defraud|scam|ponzi|robbery|robbed|mugged|mugging|"
    r"murder|murdered|homicide|rape|embezzle)\b"
)

_RE_NEG_CLAUSE = re.compile(
    r"(?i)\b(?:không|chưa|chẳng|ko|not|never|did\s+not|didn't|does\s+not|doesn't|was\s+not|wasn't|were\s+not|weren't|no|without)\b"
    r"(?:(?![,.;!?]|\b(?:nhưng|mà|song|tuy\s+nhiên|và\s+(?:đã|có|đang)|but|however|yet|and\s+(?:has|had|already|later|returned|compensated))\b).){1,60}"
)

_DRUG_PATTERNS: list[tuple[str, str]] = [
    ("methamphetamine", r"methamphetamin[e]?|ma\s+t[uú][yý]\s+đá|\bmeth\b|crystal\s+meth"),
    ("heroin", r"h[eê]\s?r[oô]\s?in"),
    ("mdma", r"\bmdma\b|thuốc\s+lắc|ecstasy"),
    ("ketamine", r"ketamin[e]?|\bke\b(?=\s+ma\s+túy)"),
    ("can_sa", r"cần\s+sa|cannabis|marijuana|weed"),
    ("thuoc_phien", r"thuốc\s+phiện|opium"),
    ("cocaine", r"cocain[e]?"),
    ("amphetamine", r"(?<![mM]eth)(?<![mM]ath)amphetamin[e]?"),
]

_GAMBLING_FORMS: list[tuple[str, str]] = [
    ("online", r"qua\s+mạng|trực\s+tuyến|internet|website|trang\s+web|ứng\s+dụng|\bonline\b"),
    ("lo_de", r"lô\s+đề|ghi\s+lô|ghi\s+đề|số\s+đề|bảng\s+đề|bao\s+lô|thầu\s+đề|lottery\s+numbers"),
    ("ca_do", r"cá\s+độ|cá\s+cược|sports?\s+betting|football\s+betting"),
    ("xoc_dia", r"xóc\s+đĩa|xoc\s+dia"),
    ("da_ga", r"đá\s+gà|cockfight"),
    ("bai", r"tiến\s+lên|phỏm|mậu\s+binh|liêng|ba\s+cây|tá\s+lả|tú\s+lơ\s+khơ|đánh\s+bài|bài\s+tây|bài\s+cào|xì\s+dách|poker|cards"),
]


def _strip_negated_clauses(text: str) -> str:
    return _RE_NEG_CLAUSE.sub(" ", text)


def _is_penal_code_citation(text: str, match: re.Match) -> bool:
    if not _is_blhs(text, match):
        return False
    tail = re.split(r"[;:.]", text[match.end(): match.end() + 90])[0]
    if re.search(r"(?i)procedural|criminal\s+procedure|civil\s+code", tail):
        return False
    return True


def _find_blhs_articles(text: str) -> list[int]:
    out: list[int] = []
    for m in re.finditer(r"(?i)(?:Điều|Article)\s+(173|249|250|251|255|260|321|322)(?![\da-z])", text):
        if _is_penal_code_citation(text, m):
            out.append(int(m.group(1)))
    return out


def _empty_raw_row(article: int, clause: int, diem: str = "") -> dict[str, object]:
    spec = ARTICLES[article]
    return {
        "d": "2024-06-01",
        "nhom": spec.group,
        "dieu": str(article),
        "dieu_truyto": str(article),
        "khoan_truyto": int(clause),
        "diem_truyto": diem or "",
        "khoan_apdung": None,
        "n_defendants": 1,
        "court_level": "NA",
        "province": "NA",
        "has_noidung": True,
        "value_vnd": NAN,
        "value_how": None,
        "mt_loai": None,
        "mt_n_loai": NAN,
        "mt_khoiluong_g": NAN,
        "mt_nhieu_lan": NAN,
        "gt_n_chet": NAN,
        "gt_tt_max": NAN,
        "gt_tt_tong": NAN,
        "gt_thiethai_vnd": NAN,
        "gt_nongdo_mgl": NAN,
        "gt_ruou_bia": NAN,
        "gt_ma_tuy": NAN,
        "gt_bo_chay": NAN,
        "gt_khong_gplx": NAN,
        "gt_o_to": NAN,
        "gt_da_boi_thuong": NAN,
        "db_hinh_thuc": None,
        "db_tien_vnd": NAN,
        "db_tien_how": None,
        "db_thuloi_vnd": NAN,
        "db_n_lan": NAN,
        "db_tien_bc": NAN,
        "db_lam_cai": NAN,
        "tien_an": NAN,
        "tien_su": NAN,
        "nhan_than_cung_toi": NAN,
        "hd_tam_giam": NAN,
        "hd_tam_giu": NAN,
        "hd_tai_ngoai": NAN,
        "hd_tre": NAN,
        "hd_rank": 0.0,
        "co_51_2": False,
        "tai_pham": False,
        "ap_dung_54": False,
        "co_toi_khac": False,
    }


def _format_truy_to(article: int | str | None, clause: int | None, diem: str | None) -> str:
    if not article or str(article) == "NA":
        return "không rõ"
    s = f"điều {article}" + (f" khoản {int(clause)}" if clause else "")
    if diem:
        s += f" điểm {diem.replace(',', ' ')}"
    return s


def _fmt_vnd(vnd: float) -> Localised:
    millions = vnd / 1e6
    if millions >= 1000:
        b = round(millions / 1000, 2)
        b_str = int(b) if float(b).is_integer() else b
        return L(f"{str(b_str).replace('.', ',')} tỷ đồng", f"{b_str} billion VND")
    m = round(millions, 2)
    m_str = int(m) if float(m).is_integer() else m
    return L(f"{str(m_str).replace('.', ',')} triệu đồng", f"{m_str} million VND")


def _fmt_grams(g: float) -> Localised:
    if g >= 1000:
        kg = round(g / 1000, 3)
        k_str = int(kg) if float(kg).is_integer() else kg
        return L(f"{str(k_str).replace('.', ',')} kg", f"{k_str} kg")
    val = round(g, 3)
    v_str = int(val) if float(val).is_integer() else val
    return L(f"{str(v_str).replace('.', ',')} gam", f"{v_str} g")


def _is_vietnamese(text: str) -> bool:
    if re.search(r"[à-ỹđÀ-ỸĐ]", text):
        return True
    f = " " + re.sub(r"[^a-z0-9]+", " ", text.lower()) + " "
    return any(w in f for w in (" trom ", " ma tuy ", " danh bac ", " tai nan ", " trieu ", " dong "))


def _parse_float(raw: str, *, vi: bool = True, allow_thousands: bool = False) -> float:
    s = raw.strip()
    if "." in s and "," in s:
        if s.rfind(",") > s.rfind("."):
            return float(s.replace(".", "").replace(",", "."))
        return float(s.replace(",", ""))
    if "," in s:
        if s.startswith("0,"):
            return float(s.replace(",", "."))
        if not vi and allow_thousands and re.fullmatch(r"[1-9]\d{0,2}(?:,\d{3})+", s):
            return float(s.replace(",", ""))
        if s.count(",") > 1:
            return float(s.replace(",", ""))
        return float(s.replace(",", "."))
    if "." in s:
        if s.startswith("0."):
            return float(s)
        if vi and allow_thousands and re.fullmatch(r"[1-9]\d{0,2}(?:\.\d{3})+", s):
            return float(s.replace(".", ""))
        if s.count(".") > 1:
            return float(s.replace(".", ""))
        return float(s)
    return float(s)


def _extract_money_vnd(text: str, *, exclude_compensation: bool = False) -> list[float]:
    vi = _is_vietnamese(text)
    comp_prefix = re.compile(
        r"(?i)(?:bồi\s+thường|hỗ\s+trợ|khắc\s+phục|đền\s+bù|compensat(?:ed|ion)?|paid\s+(?:to\s+)?(?:the\s+)?(?:victim|family)|repaid)[^,.;\d]{0,45}$"
    )
    vals: list[float] = []
    unit_rx = re.compile(
        rf"(?i)({_NUM_TOK})\s*(tỷ|tỉ|ty\b|billion|bn\b|triệu|trieu|tr\b|million|m\b(?=\s*vnd)|nghìn|ngàn|thousand)(?:\s*(?:đồng|vnd|vnđ))?"
    )
    spans: list[tuple[int, int]] = []
    for m in unit_rx.finditer(text):
        spans.append(m.span())
        if exclude_compensation and comp_prefix.search(text[max(0, m.start() - 60): m.start()]):
            continue
        u = m.group(2).lower()
        unit_is_vi = vi or u in ("tỷ", "tỉ", "ty", "triệu", "trieu", "tr", "nghìn", "ngàn")
        if u in ("billion", "bn", "million", "m", "thousand"):
            unit_is_vi = False
        num = _parse_float(m.group(1), vi=unit_is_vi, allow_thousands=False)
        if u in ("tỷ", "tỉ", "ty", "billion", "bn"):
            mult = 1e9
        elif u in ("triệu", "trieu", "tr", "million", "m"):
            mult = 1e6
        else:
            mult = 1e3
        v = num * mult
        if 1e3 <= v < 1e13:
            vals.append(v)

    raw_rx = re.compile(r"(?i)(\d{1,3}(?:[.,]\d{3})+|\d{5,})\s*(?:đồng|đ\b|vnd|vnđ)")
    for m in raw_rx.finditer(text):
        if any(a <= m.start() < b for a, b in spans):
            continue
        if exclude_compensation and comp_prefix.search(text[max(0, m.start() - 60): m.start()]):
            continue
        digits = re.sub(r"[.,]", "", m.group(1))
        v = float(digits)
        if 1e3 <= v < 1e13:
            vals.append(v)
    return vals


def _extract_grams(text: str) -> float | None:
    vi = _is_vietnamese(text)
    rx = re.compile(rf"(?i)({_NUM_TOK})\s*(kilôgam|kilogam|kg|kilo|gam|grams?|g)\b")
    vals: list[float] = []
    for m in rx.finditer(text):
        if m.start() > 0 and text[m.start() - 1].lower() == "m":
            continue
        after = text[m.end(): m.end() + 5]
        if after.startswith("/"):
            continue
        unit = m.group(2).lower()
        is_kg = unit.startswith("k")
        unit_vi = True if unit in ("kilôgam", "kilogam", "gam") else (False if unit.startswith("gram") else vi)
        num = _parse_float(m.group(1), vi=unit_vi, allow_thousands=not is_kg)
        mult = 1000.0 if is_kg else 1.0
        if 0 < num * mult < 1e7:
            vals.append(num * mult)
    return max(vals) if vals else None


def _is_judgment_text(cleaned: str) -> bool:
    if _RE_JUDGMENT_MARKERS.search(cleaned):
        return True
    if len(cleaned) >= 800 and bool(_find_blhs_articles(cleaned)):
        return True
    return False


def _prep_phobert_text(masked: str) -> str:
    if not masked:
        return ""
    t = re.sub(r"\[BỊ CÁO ([A-Z])\]", r"BICAO_\1", masked).replace("[…]", "…")
    t = t.lstrip(": ").strip()
    words = t.split()
    if len(words) > 1500:
        t = " ".join(words[:1200] + ["…"] + words[-300:])
    return t


def _detect_court_level(header: str) -> str:
    h = header[:500]
    if re.search(r"(?i)T[OÒ]A\s+Á\s?N\s+QUÂN\s+SỰ", h):
        return "Military"
    if re.search(
        r"(?i)T[OÒ]A\s+Á\s?N\s+N\s?H\s?Â\s?N\s+D\s?Â\s?N\s+"
        r"(?:HUYỆN|QUẬN|THỊ\s+XÃ|KHU\s+VỰC|THÀNH\s+PHỐ\s+(?!HÀ\s+NỘI|HỒ\s+CHÍ\s+MINH|HẢI\s+PHÒNG|ĐÀ\s+NẴNG|CẦN\s+THƠ|HUẾ))",
        h,
    ):
        return "District"
    if re.search(r"(?i)T[OÒ]A\s+Á\s?N\s+N\s?H\s?Â\s?N\s+D\s?Â\s?N\s+(?:TỈNH|THÀNH\s+PHỐ)", h):
        return "Provincial"
    return "NA"


def _extract_circumstances(text: str, excluded_agg_ids: set[str] | None = None) -> tuple[list[Localised], list[Localised]]:
    excluded = excluded_agg_ids or set()
    pos_text = _strip_negated_clauses(text)
    mit = [label for _, label, rx in _MITIGATING_RULES if re.search(rx, pos_text, re.I)]
    agg: list[Localised] = []
    has_dang_recid = bool(re.search(r"(?i)tái\s+phạm\s+nguy\s+hiểm|dangerous\s+recidivis", pos_text))
    for aid, label, rx in _AGGRAVATING_RULES:
        if aid in excluded:
            continue
        if aid == "repeat" and (has_dang_recid or "dangerous_recidivism" in excluded):
            continue
        if re.search(rx, pos_text, re.I):
            agg.append(label)
    return mit, agg


# ---------------------------------------------------------------- clause placement

def _drug_mass_clause(substance: str | None, grams: float | None) -> int | None:
    if grams is None or grams <= 0:
        return None
    thresh = DRUG_THRESHOLDS.get(substance or "heroin") or DRUG_THRESHOLDS["heroin"]
    _, c2, c3, c4 = thresh
    if grams >= c4:
        return 4
    if grams >= c3:
        return 3
    if grams >= c2:
        return 2
    return 1


def _clause_used_aggravating(art: int, clause: int, row: dict[str, object], pos_text: str) -> set[str]:
    used: set[str] = set()
    if clause < 2:
        return used
    has_org = bool(re.search(r"(?i)có\s+tổ\s+chức|\borgani[sz]ed\b", pos_text))
    has_prof = bool(re.search(r"(?i)chuyên\s+nghiệp|\bprofessional\b", pos_text))
    has_dang = bool(re.search(r"(?i)tái\s+phạm\s+nguy\s+hiểm|dangerous\s+recidivis", pos_text))
    nhieu_lan = bool(
        (not (isinstance(row["mt_nhieu_lan"], float) and math.isnan(row["mt_nhieu_lan"])) and bool(row["mt_nhieu_lan"]))
        or re.search(rf"(?i){_TWO_OR_MORE}\s+(?:lần|times)", pos_text)
    )
    if art == 173 and clause == 2:
        if has_org:
            used.add("organised")
        if has_prof:
            used.add("professional")
        if has_dang:
            used.add("dangerous_recidivism")
    elif art in (249, 250, 251) and clause == 2:
        if has_org:
            used.add("organised")
        if nhieu_lan:
            used.add("multi_times")
        if has_dang:
            used.add("dangerous_recidivism")
    elif art == 255 and clause >= 2:
        if nhieu_lan:
            used.add("multi_times")
        if has_dang:
            used.add("dangerous_recidivism")
        if re.search(r"(?i)dưới\s+1[368]\s+tuổi|1[3-7]\s+tuổi|minor|under\s+1[368]|pregnant|có\s+thai", pos_text):
            used.add("vulnerable")
    elif art in (321, 322) and clause == 2:
        if has_prof:
            used.add("professional")
        if has_dang:
            used.add("dangerous_recidivism")
    return used


def _place_clause(
    art: int,
    row: dict[str, object],
    text: str,
    explicit_clause: int | None,
) -> tuple[int, Localised, set[str]]:
    pos_text = _strip_negated_clauses(text)
    max_cl = len(ARTICLES[art].clauses)
    if explicit_clause and 1 <= explicit_clause <= max_cl:
        used_agg = _clause_used_aggravating(art, explicit_clause, row, pos_text)
        return (
            explicit_clause,
            L(f"Văn bản nêu truy tố theo khoản {explicit_clause} Điều {art}.",
              f"The text cites Clause {explicit_clause} of Article {art}."),
            used_agg,
        )

    used_agg: set[str] = set()
    has_org = bool(re.search(r"(?i)có\s+tổ\s+chức|\borgani[sz]ed\b", pos_text))
    has_prof = bool(re.search(r"(?i)chuyên\s+nghiệp|\bprofessional\b", pos_text))
    has_dang_recid = bool(re.search(r"(?i)tái\s+phạm\s+nguy\s+hiểm|dangerous\s+recidivis", pos_text))

    if art == 173:
        v = row["value_vnd"]
        val = None if (v is None or (isinstance(v, float) and math.isnan(v))) else float(v)
        if val is not None and val >= 500e6:
            s = _fmt_vnd(val)
            return 4, L(f"Giá trị tài sản là {s['vi']} (từ 500 triệu đồng trở lên).", f"Property value is {s['en']} (500 million VND or more)."), used_agg
        if val is not None and val >= 200e6:
            s = _fmt_vnd(val)
            return 3, L(f"Giá trị tài sản là {s['vi']} (từ 200 đến dưới 500 triệu đồng).", f"Property value is {s['en']} (200 to under 500 million VND)."), used_agg
        if (val is not None and val >= 50e6) or has_org or has_prof or has_dang_recid:
            used_agg = _clause_used_aggravating(art, 2, row, pos_text)
            if val is not None and val >= 50e6:
                s = _fmt_vnd(val)
                return 2, L(f"Giá trị tài sản là {s['vi']} (từ 50 đến dưới 200 triệu đồng).", f"Property value is {s['en']} (50 to under 200 million VND)."), used_agg
            return 2, L("Có tình tiết định khung của khoản 2 (có tổ chức, chuyên nghiệp hoặc tái phạm nguy hiểm).", "A Clause 2 qualifying circumstance (organised, professional, or dangerous recidivism) applies."), used_agg
        if val is not None:
            s = _fmt_vnd(val)
            return 1, L(f"Giá trị tài sản là {s['vi']}, thuộc khung cơ bản.", f"Property value is {s['en']}, within the base clause."), used_agg
        return 1, L("Không nêu giá trị tài sản cụ thể, nên áp dụng khoản cơ bản.", "No property value is stated, so the base clause applies."), used_agg

    if art in (249, 250, 251):
        sub = row["mt_loai"] if isinstance(row["mt_loai"], str) else None
        g_raw = row["mt_khoiluong_g"]
        grams = None if (g_raw is None or (isinstance(g_raw, float) and math.isnan(g_raw))) else float(g_raw)
        mc = _drug_mass_clause(sub, grams)
        nhieu_lan = bool(row["mt_nhieu_lan"]) if not (isinstance(row["mt_nhieu_lan"], float) and math.isnan(row["mt_nhieu_lan"])) else False
        sub_lbl = DRUG_NAMES.get(sub, L("chất ma túy", "narcotics")) if sub else L("chất ma túy", "narcotics")
        if mc and mc >= 3:
            gs = _fmt_grams(grams)
            return mc, L(f"Khối lượng {sub_lbl['vi']} là {gs['vi']}.", f"The weight of {sub_lbl['en']} is {gs['en']}."), used_agg
        if mc == 2 or has_org or nhieu_lan or has_dang_recid:
            used_agg = _clause_used_aggravating(art, 2, row, pos_text)
            if mc == 2 and grams is not None:
                gs = _fmt_grams(grams)
                return 2, L(f"Khối lượng {sub_lbl['vi']} là {gs['vi']}, thuộc khung khoản 2.", f"The weight of {sub_lbl['en']} is {gs['en']}, placing it in Clause 2."), used_agg
            return 2, L("Có tình tiết định khung của khoản 2 (phạm tội 2 lần trở lên, có tổ chức hoặc tái phạm nguy hiểm).", "A Clause 2 factor (committed multiple times, organised, or dangerous recidivism) applies."), used_agg
        if grams is not None:
            gs = _fmt_grams(grams)
            return 1, L(f"Khối lượng {sub_lbl['vi']} là {gs['vi']}, thuộc khung cơ bản.", f"The weight of {sub_lbl['en']} is {gs['en']}, within the base clause."), used_agg
        return 1, L("Không nêu khối lượng cụ thể, nên áp dụng khoản cơ bản.", "No weight is stated, so the base clause applies."), used_agg

    if art == 255:
        deaths = 0
        dm = re.search(r"(?i)(\d+|một|hai|ba|one|two|three)\s+(?:người|people|victims?)\s+(?:bị\s+)?(?:chết|tử\s+vong|died|killed)", pos_text)
        if dm:
            tok = dm.group(1).lower()
            deaths = int(tok) if tok.isdigit() else _NUM_WORDS.get(tok, 1)
        elif re.search(r"(?i)chết\s+người|tử\s+vong|caused\s+a?\s*death", pos_text):
            deaths = 1
        if deaths >= 2:
            return 4, L(f"Gây tử vong cho {deaths} người.", f"Caused {deaths} deaths."), used_agg
        if deaths == 1 or re.search(r"(?i)dưới\s+13\s+tuổi|under\s+13", pos_text):
            used_agg.add("vulnerable")
            return 3, L("Gây chết người hoặc phạm tội đối với trẻ em dưới 13 tuổi.", "Caused a death or involved a child under 13."), used_agg
        multi_users = bool(re.search(rf"(?i){_TWO_OR_MORE}\s+(?:người|con\s+nghiện|people|users|friends)", pos_text))
        nhieu_lan = bool(row["mt_nhieu_lan"]) if not (isinstance(row["mt_nhieu_lan"], float) and math.isnan(row["mt_nhieu_lan"])) else False
        minor = bool(re.search(r"(?i)(?:1[3-7]|dưới\s+18)\s+tuổi|minor|under\s+18|pregnant|có\s+thai", pos_text))
        if multi_users or nhieu_lan or minor or has_dang_recid:
            used_agg = _clause_used_aggravating(art, 2, row, pos_text)
            return 2, L("Tổ chức sử dụng ma túy cho từ 2 người trở lên, nhiều lần hoặc đối với người dưới 18 tuổi.", "Organised drug use for 2 or more people, multiple times, or involving a minor."), used_agg
        return 1, L("Không có tình tiết định khung tăng nặng, áp dụng khoản cơ bản.", "No aggravating clause factor is stated, so the base clause applies."), used_agg

    if art == 260:
        d_raw = row["gt_n_chet"]
        deaths = 0 if (d_raw is None or (isinstance(d_raw, float) and math.isnan(d_raw))) else int(d_raw)
        th_raw = row["gt_thiethai_vnd"]
        dmg = None if (th_raw is None or (isinstance(th_raw, float) and math.isnan(th_raw))) else float(th_raw)
        tt_raw = row["gt_tt_tong"]
        tt_tong = 0.0 if (tt_raw is None or (isinstance(tt_raw, float) and math.isnan(tt_raw))) else float(tt_raw)
        if deaths >= 3 or tt_tong >= 201 or (dmg is not None and dmg >= 1.5e9):
            return 3, L("Hậu quả đặc biệt nghiêm trọng (làm chết từ 3 người trở lên, tổng thương tích từ 201% hoặc thiệt hại từ 1,5 tỷ đồng).", "Grave consequences (3 or more deaths, 201%+ combined injury, or 1.5B+ VND damage)."), used_agg
        alc = bool(row["gt_ruou_bia"]) if not (isinstance(row["gt_ruou_bia"], float) and math.isnan(row["gt_ruou_bia"])) else False
        drg = bool(row["gt_ma_tuy"]) if not (isinstance(row["gt_ma_tuy"], float) and math.isnan(row["gt_ma_tuy"])) else False
        fled = bool(row["gt_bo_chay"]) if not (isinstance(row["gt_bo_chay"], float) and math.isnan(row["gt_bo_chay"])) else False
        nolic = bool(row["gt_khong_gplx"]) if not (isinstance(row["gt_khong_gplx"], float) and math.isnan(row["gt_khong_gplx"])) else False
        if deaths == 2 or tt_tong >= 122 or alc or drg or fled or nolic or (dmg is not None and dmg >= 500e6):
            reasons_vi, reasons_en = [], []
            if alc or drg:
                reasons_vi.append("có sử dụng rượu bia/chất kích thích")
                reasons_en.append("alcohol or drug use")
            if nolic:
                reasons_vi.append("không có giấy phép lái xe")
                reasons_en.append("no driver's licence")
            if fled:
                reasons_vi.append("bỏ chạy sau tai nạn")
                reasons_en.append("fleeing the scene")
            if deaths == 2:
                reasons_vi.append("làm chết 2 người")
                reasons_en.append("2 deaths")
            if tt_tong >= 122:
                reasons_vi.append("tổng tỷ lệ thương tích từ 122% đến 200%")
                reasons_en.append("122% to 200% combined injury")
            if dmg is not None and dmg >= 500e6:
                reasons_vi.append("thiệt hại từ 500 triệu đồng trở lên")
                reasons_en.append("500M+ VND damage")
            return (
                2,
                L(f"Có tình tiết khoản 2: {', '.join(reasons_vi)}.",
                  f"Clause 2 circumstance applies: {', '.join(reasons_en)}."),
                used_agg,
            )
        if deaths == 0 and tt_tong < 61 and (dmg is None or dmg < 100e6) and re.search(r"(?i)ngăn\s+chặn\s+kịp|imminent|prevented\s+in\s+time", pos_text):
            return 4, L("Chưa xảy ra hậu quả chết người do được ngăn chặn kịp thời.", "Harm was prevented in time under Clause 4."), used_agg
        return 1, L("Gây hậu quả thuộc khung cơ bản của Điều 260 (không có tình tiết khoản 2, 3).", "Base consequence under Article 260 without Clause 2 or 3 factors."), used_agg

    if art == 321:
        v = row["db_tien_vnd"]
        stakes = None if (v is None or (isinstance(v, float) and math.isnan(v))) else float(v)
        online = row["db_hinh_thuc"] == "online"
        if (stakes is not None and stakes >= 50e6) or online or has_prof or has_dang_recid:
            used_agg = _clause_used_aggravating(art, 2, row, pos_text)
            if stakes is not None and stakes >= 50e6:
                s = _fmt_vnd(stakes)
                return 2, L(f"Tiền dùng đánh bạc là {s['vi']} (từ 50 triệu đồng trở lên).", f"Gambling stakes are {s['en']} (50 million VND or more)."), used_agg
            return 2, L("Đánh bạc qua mạng internet/viễn thông, có tính chất chuyên nghiệp hoặc tái phạm nguy hiểm.", "Gambling via internet/telecom network, professional nature, or dangerous recidivism."), used_agg
        if stakes is not None:
            s = _fmt_vnd(stakes)
            return 1, L(f"Tiền dùng đánh bạc là {s['vi']}, thuộc khung cơ bản.", f"Gambling stakes are {s['en']}, within the base clause."), used_agg
        return 1, L("Không nêu số tiền cụ thể thuộc khoản 2, nên áp dụng khoản cơ bản.", "No Clause 2 stake amount is stated, so the base clause applies."), used_agg

    # art == 322
    v_loi = row["db_thuloi_vnd"]
    gain = None if (v_loi is None or (isinstance(v_loi, float) and math.isnan(v_loi))) else float(v_loi)
    online = row["db_hinh_thuc"] == "online"
    if (gain is not None and gain >= 50e6) or online or has_prof or has_dang_recid:
        used_agg = _clause_used_aggravating(art, 2, row, pos_text)
        if gain is not None and gain >= 50e6:
            s = _fmt_vnd(gain)
            return 2, L(f"Thu lợi bất chính {s['vi']} (từ 50 triệu đồng trở lên).", f"Illicit gain is {s['en']} (50 million VND or more)."), used_agg
        return 2, L("Tổ chức đánh bạc sử dụng mạng internet/viễn thông, chuyên nghiệp hoặc tái phạm nguy hiểm.", "Organising gambling via internet/telecom network, professional, or dangerous recidivism."), used_agg
    return 1, L("Tổ chức đánh bạc hoặc gá bạc ở khung cơ bản.", "Organising gambling or running a venue under the base clause."), used_agg


# ---------------------------------------------------------------- judgment parser

_RE_EXPLICIT_DEC_CUT = re.compile(r"QU\s?Y?\s?Ế?\s?T\s+Đ\s?Ị\s?N\s?H\s*:|Vì\s+(?:các|những)\s+l[ẽý]\s+(?:trên|nêu\s+trên)")
_RE_NHANDINH_CUT = re.compile(r"NHẬN\s+ĐỊNH\s+CỦA|NHẬN\s+ĐỊNH\s*:|XÉT\s+THẤY\s*:")
_RE_TRIAL_EARLY = re.compile(
    r"Tại\s+phiên\s+t[oò]a|Tại\s+phiên\s+xét\s+xử|Đại\s+diện\s+Viện\s+kiểm\s+sát|Kiểm\s+sát\s+viên[^.]{0,150}(?:đề\s+nghị|luận\s+tội)"
)


def _extract_pretrial_names(text: str) -> list[str]:
    names: list[str] = []
    header_rx = re.compile(
        r"(?:Bị\s+cáo|Bị\s+can|Họ\s+và\s+tên(?:\s+bị\s+cáo)?)\s*(?:\d+\s*[./)]?\s*)?:?\s*"
        r"([A-ZĐÀ-Ỹ][A-Za-zÀ-ỹđĐ0-9\s]{2,40}?)(?=\s*(?:[,;(\n\-–]|sinh\b|Sinh\b|tên\s+gọi\s+khác))"
    )
    for m in header_rx.finditer(text):
        cand = m.group(1).strip(" -–:;,")
        if cand and cand not in names:
            names.append(cand)

    ind_rx = re.compile(
        r"truy\s+tố\s+(?:các\s+)?(?:bị\s+(?:can|cáo)\s+)?:?\s*([A-ZĐÀ-Ỹ][A-Za-zÀ-ỹđĐ0-9\s]{2,40}?)"
        r"(?=\s*(?:[,;(]|về\s+(?:các\s+)?tội\b|theo\s+(?:điểm|khoản|Điều)))"
    )
    for m in ind_rx.finditer(text):
        cand = m.group(1).strip(" -–:;,")
        if cand and cand not in names:
            names.append(cand)
    return names


def _cut_early_trial_text(text: str) -> str:
    for m in _RE_TRIAL_EARLY.finditer(text):
        before = text[max(0, m.start() - 35): m.start()].lower()
        if "diễn biến" in before:
            continue
        return text[: m.start()]
    return text


def _select_primary_defendant_and_charge(
    names: list[str],
    wins: list[tuple[str, list[tuple[int, str, int, str]]]],
) -> tuple[str, str | None, int | None, str]:
    if not wins:
        return (names[0] if names else "?"), None, None, ""

    # Map each indictment citation (pos, art, kl, dm) to the closest preceding defendant name in that window
    paired: list[tuple[str | None, str, int, str]] = []
    for w, kms in wins:
        name_positions = []
        for n in names:
            for nm in re.finditer(rf"(?<!\w){re.escape(n)}(?!\w)", w):
                name_positions.append((nm.start(), n))
        for pos, art, kl, dm in kms:
            preceding = [(p, n) for p, n in name_positions if p < pos]
            owner = max(preceding, key=lambda x: x[0])[1] if preceding else None
            paired.append((owner, art, kl, dm or ""))

    for n in names:
        for owner, art, kl, dm in paired:
            if owner == n and art in SUPPORTED_ARTS:
                return n, art, kl, dm

    _, art, kl, dm = paired[0]
    return (names[0] if names else "?"), art, kl, dm


def _parse_judgment(cleaned: str) -> ParsedCase | None:
    # 1. Hard-cut before any explicit QUYẾT ĐỊNH: / Vì các lẽ trên regardless of 30% position
    header, noidung, dec = split_sections(cleaned)
    m_dec_any = _RE_EXPLICIT_DEC_CUT.search(cleaned)
    if m_dec_any and (not dec or m_dec_any.start() < len(cleaned) - len(dec)):
        dec = cleaned[m_dec_any.start():]
        body_before_dec = cleaned[: m_dec_any.start()]
    else:
        body_before_dec = cleaned[: len(cleaned) - len(dec)] if dec else cleaned

    # Cut post-trial judicial deliberation (NHẬN ĐỊNH / XÉT THẤY) out of pre-trial body
    m_nd = _RE_NHANDINH_CUT.search(body_before_dec)
    body_pre = body_before_dec[: m_nd.start()] if m_nd else body_before_dec
    if len(body_pre.strip()) < 20:
        return None

    m_noidung = re.search(r"N\s?Ộ\s?I\s+D\s?U\s?N\s?G\s+V\s?Ụ\s+Á\s?N\s*:?", body_pre)
    if m_noidung:
        header = body_pre[: m_noidung.start()]
        noidung = body_pre[m_noidung.end():]
    else:
        header = body_pre[: min(len(body_pre), 1500)]
        noidung = body_pre

    pre_cut = _cut_early_trial_text(noidung)
    pre, _ = pretrial_text(pre_cut)
    pre = pre.lstrip(": ").strip()
    if not pre and not header.strip():
        return None

    # Defendant discovery: pre-trial names + decision names (for multi-defendant tag parity, never reading penalties)
    pre_names = _extract_pretrial_names(body_pre)
    dec_names = [n for n in (parse_decision(dec) if dec else {}) if n != "?"]
    names: list[str] = []
    for n in pre_names + dec_names:
        if n not in names:
            names.append(n)

    wins = truy_to(body_pre)
    primary_name, dieu_tt, k_tt, diem_tt = _select_primary_defendant_and_charge(names, wins)

    sorted_names = sorted(names, key=len, reverse=True)
    tag_map = {n: f"BICAO_{chr(65 + i % 26)}" for i, n in enumerate(sorted_names)}
    bi_cao_tag = tag_map.get(primary_name, "BICAO_A")

    art_num: int | None = int(dieu_tt) if dieu_tt else None
    if art_num is None:
        blhs_arts = _find_blhs_articles(body_pre)
        if blhs_arts:
            art_num = blhs_arts[0]
        else:
            art_num = _detect_scenario_article(header + " " + pre)

    if art_num not in ARTICLES:
        return None

    group = ARTICLES[art_num].group
    row = _empty_raw_row(art_num, k_tt or 1, diem_tt)
    row["dieu_truyto"] = dieu_tt if dieu_tt else "NA"
    row["khoan_truyto"] = int(k_tt) if k_tt else 0
    row["diem_truyto"] = diem_tt or ""
    row["n_defendants"] = max(1, len(names))
    row["has_noidung"] = bool(pre)
    prov, _ = province(None, header)
    row["province"] = prov or "NA"
    row["court_level"] = _detect_court_level(header)

    pos = sorted((header.find(n), n) for n in names if header.find(n) >= 0)
    blocks = {n: header[p: pos[j + 1][0] if j + 1 < len(pos) else len(header)] for j, (p, n) in enumerate(pos)}
    rank = {n: j for j, (_, n) in enumerate(pos)}
    block = blocks.get(primary_name) or (header if len(names) <= 1 else "")
    ta = tien_an(block) if block else None
    ts = tien_su(block) if block else None
    nt = nhan_than_cung_toi(block, group) if block else None
    row["tien_an"] = NAN if ta is None else float(ta)
    row["tien_su"] = NAN if ts is None else float(ts)
    row["nhan_than_cung_toi"] = NAN if nt is None else float(nt)
    row["hd_rank"] = float(rank.get(primary_name, 0))

    ym = re.search(r"\b(20[12]\d)\b", header[:500])
    year = int(ym.group(1)) if ym else 2024
    hf = header_flags(block, year)
    for k in ("hd_tam_giam", "hd_tam_giu", "hd_tai_ngoai", "hd_tre"):
        row[k] = NAN if hf[k] is None else float(hf[k])

    if group == "trom":
        val, vhow, _ = property_value(pre)
        if val is None:
            fallback_money = _extract_money_vnd(pre, exclude_compensation=True)
            if fallback_money:
                val, vhow = max(fallback_money), "tri_gia"
        row["value_vnd"] = NAN if val is None else float(val)
        row["value_how"] = vhow
    elif group == "matuy":
        fm = feat_matuy(pre)
        row["mt_loai"] = fm["mt_loai"]
        row["mt_n_loai"] = float(fm["mt_n_loai"])
        row["mt_khoiluong_g"] = NAN if fm["mt_khoiluong_g"] is None else float(fm["mt_khoiluong_g"])
        row["mt_nhieu_lan"] = float(fm["mt_nhieu_lan"])
    elif group == "giaothong":
        fg = feat_giaothong(pre)
        row["gt_n_chet"] = float(fg["gt_n_chet"])
        row["gt_tt_max"] = float(fg["gt_tt_max"])
        row["gt_tt_tong"] = float(fg["gt_tt_tong"])
        row["gt_thiethai_vnd"] = NAN if fg["gt_thiethai_vnd"] is None else float(fg["gt_thiethai_vnd"])
        row["gt_nongdo_mgl"] = NAN if fg["gt_nongdo_mgl"] is None else float(fg["gt_nongdo_mgl"])
        for bk in ("gt_ruou_bia", "gt_ma_tuy", "gt_bo_chay", "gt_khong_gplx", "gt_o_to", "gt_da_boi_thuong"):
            row[bk] = float(fg[bk])
    elif group == "danhbac":
        fd, db_per = feat_danhbac(pre, names)
        row["db_hinh_thuc"] = fd["db_hinh_thuc"]
        row["db_tien_vnd"] = NAN if fd["db_tien_vnd"] is None else float(fd["db_tien_vnd"])
        row["db_tien_how"] = fd["db_tien_how"]
        row["db_thuloi_vnd"] = NAN if fd["db_thuloi_vnd"] is None else float(fd["db_thuloi_vnd"])
        row["db_n_lan"] = float(fd["db_n_lan"])
        pinfo = db_per.get(primary_name, {})
        row["db_tien_bc"] = NAN if pinfo.get("db_tien_bc") is None else float(pinfo["db_tien_bc"])
        row["db_lam_cai"] = float(bool(pinfo.get("db_lam_cai", False) or str(art_num) == "322"))

    clause, why, used_agg = _place_clause(art_num, row, pre, k_tt)
    if len(names) > 1:
        why = L(
            f"(Đánh giá bị cáo {bi_cao_tag} trong vụ án {len(names)} bị cáo.) {why['vi']}",
            f"(Assessing defendant {bi_cao_tag} in a {len(names)}-defendant case.) {why['en']}",
        )
    mit, agg = _extract_circumstances(header + " " + pre, used_agg)

    masked = mask_pii(pre, names) if names else pre
    ph_text = _prep_phobert_text(masked)
    if bi_cao_tag not in ph_text:
        ph_text = f"Bị cáo {bi_cao_tag}: {ph_text}".strip()

    truy_to_s = _format_truy_to(dieu_tt, k_tt, diem_tt) if dieu_tt else "không rõ"
    return ParsedCase(
        article=art_num,
        clause=clause,
        diem=diem_tt,
        why=why,
        mitigating=mit,
        aggravating=agg,
        raw_row=row,
        phobert_text=ph_text,
        bi_cao_tag=bi_cao_tag,
        truy_to_str=truy_to_s,
        input_mode="judgment",
    )


# ---------------------------------------------------------------- scenario parser

def _detect_scenario_article(text: str) -> int | None:
    blhs_hits = _find_blhs_articles(text)
    if blhs_hits:
        return blhs_hits[0]

    if _RE_OUT_OF_SCOPE.search(text):
        return None

    has_drug_word = bool(
        re.search(r"(?i)ma\s+t[uú][yý]|chất\s+cấm|narcotic|drug\b|drugs\b", text)
        or any(re.search(rx, text, re.I) for _, rx in _DRUG_PATTERNS)
    )
    has_org_use = bool(re.search(
        r"(?i)tổ\s+chức\s+sử\s+dụng|tổ\s+chức\s+bay\s+lắc|cùng\s+sử\s+dụng\s+ma\s+t|"
        r"organi[sz](?:ed|ing)?\s+(?:illegal\s+)?(?:drug|narcotic)s?\s+use",
        text,
    ))
    if has_org_use:
        return 255

    if has_drug_word:
        if re.search(r"(?i)mua\s+bán|bán\s+(?:trái\s+phép|ma\s+t|lẻ|cho)|chia\s+nhỏ\s+để\s+bán|traffick|sold|selling|deal(?:er|ing)", text):
            return 251
        if re.search(r"(?i)vận\s+chuyển|chở\s+thuê|mang\s+thuê|transport|carrying|courier|smuggl", text):
            return 250
        if re.search(r"(?i)tàng\s+trữ|cất\s+giấu|bắt\s+quả\s+tang|mang\s+theo|possess|holding|caught\s+with", text) or _extract_grams(text) is not None:
            return 249

    if re.search(
        r"(?i)tai\s+nạn\s+giao\s+thông|tham\s+gia\s+giao\s+thông|"
        r"(?:lái\s+xe|điều\s+khiển\s+xe)[^.;]{0,90}?(?:tai\s+nạn|tông|đâm|va\s+chạm|chết|tử\s+vong|thương\s+tích)|"
        r"drunk\s+driv|(?:drove|driv(?:er|ing)|motorist)[^.;]{0,95}?(?:accident|crash|collision|killed|hit|death|injur)|"
        r"traffic\s+accident|fatal\s+crash|hit\s+and\s+run",
        text,
    ):
        return 260

    if has_drug_word:
        return 249

    if re.search(
        r"(?i)tổ\s+chức\s+đánh\s+bạc|gá\s+bạc|mở\s+sới|chứa\s+bạc|thầu\s+đề|làm\s+cái\s+thu\s+lợi|"
        r"organi[sz](?:ed|ing)?\s+gambling|ran\s+a\s+gambling|gambling\s+(?:den|ring)|bookmaker",
        text,
    ):
        return 322
    if re.search(
        r"(?i)đánh\s+bạc|chiếu\s+bạc|sới\s+bạc|ghi\s+lô|ghi\s+đề|lô\s+đề|cá\s+độ|xóc\s+đĩa|xoc\s+dia|đá\s+gà|đánh\s+bài|"
        r"gambl(?:ed|ing)|betting\s+on|cockfight",
        text,
    ):
        return 321

    if re.search(
        r"(?i)\btrộm\b|trộm\s+cắp|móc\s+túi|lén\s+lút\s+lấy|cạy\s+cửa\s+lấy|đột\s+nhập\s+lấy|"
        r"\bstole\b|\bsteal(?:ing)?\b|\btheft\b|shoplift|pickpocket|burglar",
        text,
    ):
        return 173

    return None


def _extract_explicit_offence_clause(text: str, art: int) -> tuple[int | None, str]:
    # Prefer direct pairing with the offence article (e.g. "điểm c khoản 2 Điều 173" or "Article 173, clause 2")
    m1 = re.search(
        rf"(?i)(?:điểm\s+([a-zđ](?:\s*(?:,|và)\s*[a-zđ])*)\s*,?\s*)?(?:khoản|clause)\s+(\d)\s*,?\s*(?:Điều|Article)\s+{art}(?![\da-z])",
        text,
    )
    if m1 and _is_penal_code_citation(text, m1):
        dm = ",".join(re.findall(r"[a-zđ]", (m1.group(1) or "").lower()))
        return int(m1.group(2)), dm

    m2 = re.search(rf"(?i)(?:Điều|Article)\s+{art}(?![\da-z])\s*,?\s*(?:khoản|clause)\s+(\d)\b", text)
    if m2:
        return int(m2.group(1)), ""

    # Standalone "khoản X" only if NOT followed by another Điều (like Điều 51, Điều 52, Điều 54)
    for m3 in re.finditer(r"(?i)(?:khoản|clause)\s+(\d)\b", text):
        tail = text[m3.end(): m3.end() + 25]
        if re.search(rf"(?i)^\s*,?\s*(?:Điều|Article)\s+(?!{art}\b)\d+", tail):
            continue
        return int(m3.group(1)), ""
    return None, ""


def _synthesize_vi_text(art: int, clause: int, row: dict[str, object], mit: list[Localised], agg: list[Localised]) -> str:
    spec = ARTICLES[art]
    parts = [f"Bị cáo BICAO_A bị truy tố về tội {spec.name['vi']} theo khoản {clause} Điều {art} Bộ luật Hình sự"]
    if art == 173 and not math.isnan(float(row["value_vnd"])):
        parts.append(f"tài sản chiếm đoạt trị giá {int(float(row['value_vnd'])):,} đồng".replace(",", "."))
    elif art in (249, 250, 251, 255):
        sub = DRUG_NAMES.get(str(row["mt_loai"] or ""), L("chất ma túy", "narcotics"))["vi"] if row["mt_loai"] else "chất ma túy"
        g = float(row["mt_khoiluong_g"])
        if not math.isnan(g):
            parts.append(f"với khối lượng {_fmt_grams(g)['vi']} {sub}")
        else:
            parts.append(f"liên quan đến {sub}")
    elif art == 260:
        d = int(0 if math.isnan(float(row["gt_n_chet"])) else float(row["gt_n_chet"]))
        if d:
            parts.append(f"gây tai nạn làm chết {d} người")
        if row["gt_ruou_bia"] == 1.0:
            parts.append("có sử dụng rượu bia")
        if row["gt_bo_chay"] == 1.0:
            parts.append("bỏ chạy sau khi gây tai nạn")
        if row["gt_khong_gplx"] == 1.0:
            parts.append("không có giấy phép lái xe")
    elif art in (321, 322):
        v = float(row["db_tien_vnd"])
        if not math.isnan(v):
            parts.append(f"tổng số tiền đánh bạc {int(v):,} đồng".replace(",", "."))
        vl = float(row["db_thuloi_vnd"])
        if not math.isnan(vl):
            parts.append(f"thu lợi bất chính {int(vl):,} đồng".replace(",", "."))
    if mit:
        parts.append("tình tiết giảm nhẹ: " + ", ".join(m["vi"] for m in mit))
    if agg:
        parts.append("tình tiết tăng nặng: " + ", ".join(a["vi"] for a in agg))
    return ", ".join(parts) + "."


def _parse_scenario(cleaned: str) -> ParsedCase | None:
    art = _detect_scenario_article(cleaned)
    if art is None:
        return None

    explicit_cl, diem = _extract_explicit_offence_clause(cleaned, art)
    pos_text = _strip_negated_clauses(cleaned)

    row = _empty_raw_row(art, explicit_cl or 1, diem)
    group = ARTICLES[art].group

    ndef = 1
    m_grp = re.search(r"(?i)(\d+|hai|ba|bốn|năm|two|three|four|five)\s+(?:bị\s+cáo|đối\s+tượng|đồng\s+phạm|defendants|accomplices)", pos_text)
    if m_grp:
        tok = m_grp.group(1).lower()
        ndef = int(tok) if tok.isdigit() else _NUM_WORDS.get(tok, 2)
    elif re.search(r"(?i)có\s+tổ\s+chức|nhóm|đồng\s+phạm|organi[sz]ed|gang|accomplices", pos_text):
        ndef = 2
    row["n_defendants"] = ndef

    prov, _ = province(None, cleaned)
    if prov:
        row["province"] = prov

    # Negation-aware prior record
    if re.search(
        r"(?i)(?:chưa|không)\s+(?:có\s+)?(?:tiền\s+án|tái\s+phạm)|tiền\s+án\s*(?:,\s*tiền\s+sự)?\s*:\s*không|"
        r"phạm\s+tội\s+lần\s+đầu|lần\s+đầu\s+phạm\s+tội|first[-\s]+(?:time\s+)?offen[cs]e|"
        r"(?:no|not\s+a)\s+(?:prior\s+(?:conviction|record)|repeat\s+offender)|clean\s+record",
        cleaned,
    ):
        row["tien_an"] = 0.0
        row["tien_su"] = 0.0
        row["nhan_than_cung_toi"] = 0.0
    else:
        m_ta = re.search(r"(?i)(\d+)\s*tiền\s+án|(\d+)\s+prior\s+convictions?", pos_text)
        if m_ta:
            row["tien_an"] = float(int(m_ta.group(1) or m_ta.group(2)))
        elif re.search(r"(?i)tái\s+phạm|có\s+tiền\s+án|repeat\s+offender|prior\s+conviction|recidivis", pos_text):
            row["tien_an"] = 1.0
        if re.search(r"(?i)(?:chưa|không)\s+có\s+tiền\s+sự", cleaned):
            row["tien_su"] = 0.0
        elif re.search(r"(?i)có\s+tiền\s+sự|đã\s+bị\s+xử\s+phạt\s+vi\s+phạm\s+hành\s+chính|prior\s+administrative", pos_text):
            row["tien_su"] = 1.0

    # Negation-aware custody / bail / minor flags
    has_giam = bool(re.search(r"(?i)tạm\s+giam|\bdetained\b|in\s+detention|in\s+custody", pos_text))
    has_giu = bool(re.search(r"(?i)tạm\s+giữ", pos_text))
    has_ngoai = bool(re.search(r"(?i)tại\s+ngoại|cấm\s+đi\s+khỏi|bảo\s+(?:lĩnh|lãnh)|on\s+bail|released\s+on\s+bail", pos_text))
    if has_giam or has_giu or has_ngoai:
        row["hd_tam_giam"] = float(has_giam)
        row["hd_tam_giu"] = float(has_giu)
        row["hd_tai_ngoai"] = float(has_ngoai)
    elif re.search(r"(?i)(?:không|chưa)\s+bị\s+tạm\s+giam|not\s+detained", cleaned):
        row["hd_tam_giam"] = 0.0

    if re.search(r"(?i)(?:bị\s+cáo|người\s+phạm\s+tội)[^.;]{0,20}?(?:1[4-7]\s+tuổi|dưới\s+18\s+tuổi|vị\s+thành\s+niên)|juvenile\s+defendant|aged\s+1[4-7]", pos_text):
        row["hd_tre"] = 1.0

    if group == "trom":
        money = _extract_money_vnd(cleaned, exclude_compensation=True)
        if money:
            row["value_vnd"] = float(max(money))
            row["value_how"] = "tri_gia"

    elif group == "matuy":
        found_drugs = [key for key, rx in _DRUG_PATTERNS if re.search(rx, cleaned, re.I)]
        row["mt_loai"] = found_drugs[0] if len(found_drugs) == 1 else ("nhieu_loai" if len(found_drugs) > 1 else None)
        row["mt_n_loai"] = float(len(found_drugs))
        grams = _extract_grams(cleaned)
        row["mt_khoiluong_g"] = NAN if grams is None else float(grams)
        row["mt_nhieu_lan"] = float(bool(re.search(rf"(?i){_TWO_OR_MORE}\s+(?:lần|times)", pos_text)))

    elif group == "giaothong":
        deaths = 0
        for m in re.finditer(
            r"(?i)(?:làm\s+chết|chết|killed|causing\s+death\s+of)?\s*(\d+|một|hai|ba|bốn|năm|one|two|three|four|five)\s+"
            r"(?:người|nạn\s+nhân|people|persons?|victims?|pedestrians?|passengers?)\s*(?:chết|tử\s+vong|died|dead)?",
            pos_text,
        ):
            span_txt = m.group(0).lower()
            if any(w in span_txt for w in ("chết", "tử vong", "killed", "died", "dead", "death")):
                tok = m.group(1).lower()
                deaths = max(deaths, int(tok) if tok.isdigit() else _NUM_WORDS.get(tok, 1))
        if deaths == 0 and re.search(r"(?i)làm\s+chết\s+người|tử\s+vong|gây\s+chết\s+người|killed\s+(?:a\s+|one\s+)?(?:person|pedestrian|man|woman)|fatal", pos_text):
            deaths = 1
        row["gt_n_chet"] = float(deaths)

        vi_flag = _is_vietnamese(cleaned)
        inj = [
            _parse_float(m.group(1), vi=vi_flag, allow_thousands=False)
            for m in re.finditer(r"(?i)(\d{1,3}(?:[.,]\d+)?)\s*%", cleaned)
            if 0 < _parse_float(m.group(1), vi=vi_flag, allow_thousands=False) <= 600
        ]
        row["gt_tt_max"] = float(max(inj)) if inj else 0.0
        row["gt_tt_tong"] = float(sum(inj)) if inj else 0.0

        # Only count property damage money (exclude victim compensation!)
        dmg_vals: list[float] = []
        for s in re.split(r"[.;!?\n]", cleaned):
            if re.search(r"(?i)thiệt\s+hại|hư\s+hỏng|damage", s):
                dmg_vals.extend(_extract_money_vnd(s, exclude_compensation=True))
        if dmg_vals:
            row["gt_thiethai_vnd"] = float(max(dmg_vals))

        m_mgl = re.search(rf"(?i)({_NUM_TOK})\s*mg\s*/\s*(?:1\s*)?(?:lít|l\b)", pos_text)
        mgl = _parse_float(m_mgl.group(1), vi=vi_flag, allow_thousands=False) if m_mgl else None
        row["gt_nongdo_mgl"] = NAN if mgl is None else float(mgl)
        row["gt_ruou_bia"] = float(bool((mgl and mgl > 0) or re.search(r"(?i)say\s+rượu|uống\s+(?:rượu|bia)|có\s+nồng\s+độ\s+cồn|nhậu|drunk|alcohol|intoxicated", pos_text)))
        row["gt_ma_tuy"] = float(bool(re.search(r"(?i)dương\s+tính\s+(?:với\s+)?ma\s+t|sử\s+dụng\s+ma\s+t|positive\s+for\s+drugs", pos_text)))
        row["gt_bo_chay"] = float(bool(re.search(r"(?i)bỏ\s+chạy|bỏ\s+trốn|rời\s+khỏi\s+hiện\s+trường|fled|hit\s+and\s+run|ran\s+away", pos_text)))
        row["gt_khong_gplx"] = float(bool(re.search(r"(?i)(?:không|chưa)\s+có\s+(?:giấy\s+phép\s+lái\s+xe|gplx|bằng\s+lái)|no\s+(?:driver'?s?\s+)?licen[cs]e|unlicensed", cleaned)))
        row["gt_o_to"] = float(bool(re.search(r"(?i)ô\s?tô|xe\s+tải|xe\s+khách|xe\s+con|xe\s+hơi|\bcar\b|\btruck\b|\bbus\b|\bsuv\b", cleaned)))
        row["gt_da_boi_thuong"] = float(bool(re.search(r"(?i)bồi\s+thường|khắc\s+phục|hỗ\s+trợ|compensat", pos_text)))

    elif group == "danhbac":
        money = _extract_money_vnd(cleaned)
        forms = [key for key, rx in _GAMBLING_FORMS if re.search(rx, cleaned, re.I)]
        row["db_hinh_thuc"] = forms[0] if forms else None
        gain_m = re.search(
            rf"(?i)(?:thu\s+lợi(?:\s+bất\s+chính)?|tiền\s+xâu|tiền\s+hồ|illicit\s+gain|profit(?:ed)?)\s*[^.;\d]{{0,25}}?"
            rf"({_NUM_TOK}\s*(?:tỷ|tỉ|triệu|million|billion)|\d{{1,3}}(?:[.,]\d{{3}})+\s*(?:đồng|vnd))",
            cleaned,
        )
        gain_vals = _extract_money_vnd(gain_m.group(0)) if gain_m else []
        if gain_vals:
            row["db_thuloi_vnd"] = float(max(gain_vals))
        non_gain = [v for v in money if v not in gain_vals] or (money if art == 321 else [])
        if non_gain:
            row["db_tien_vnd"] = float(max(non_gain))
            row["db_tien_how"] = "tong_dung_danh_bac"
        row["db_n_lan"] = 2.0 if re.search(rf"(?i){_TWO_OR_MORE}\s+(?:lần|times)", pos_text) else 1.0
        row["db_lam_cai"] = float(bool(art == 322 or re.search(r"(?i)làm\s+cái|cầm\s+cái|thầu\s+đề|ghi\s+đề|bookmaker|dealer", pos_text)))

    clause, why, used_agg = _place_clause(art, row, cleaned, explicit_cl)
    row["khoan_truyto"] = int(clause)
    mit, agg = _extract_circumstances(cleaned, used_agg)

    if _is_vietnamese(cleaned):
        pre, _ = pretrial_text(cleaned)
        ph_text = _prep_phobert_text(pre)
        if "BICAO_" not in ph_text:
            ph_text = f"Bị cáo BICAO_A: {ph_text}"
    else:
        ph_text = _synthesize_vi_text(art, clause, row, mit, agg)

    truy_to_s = _format_truy_to(art, clause, diem)
    return ParsedCase(
        article=art,
        clause=clause,
        diem=diem,
        why=why,
        mitigating=mit,
        aggravating=agg,
        raw_row=row,
        phobert_text=ph_text,
        bi_cao_tag="BICAO_A",
        truy_to_str=truy_to_s,
        input_mode="scenario",
    )


def parse_input(facts: str) -> ParsedCase | None:
    if not isinstance(facts, str):
        return None
    cleaned = clean(facts).strip()
    if not cleaned:
        return None
    if _is_judgment_text(cleaned):
        return _parse_judgment(cleaned)
    return _parse_scenario(cleaned)
