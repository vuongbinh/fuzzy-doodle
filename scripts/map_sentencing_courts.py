"""Resolve explicit court locations and audit judgment-weighted coverage."""

import argparse
import csv
import json
import re
import unicodedata
from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

from src.sentencing_places import CITY, DISTRICTS, HCMC, PROVINCE

PROVINCE_SOURCE = (
    "https://congbao.cdnchinhphu.vn/CongBaoCP/VanBan/2025/6/45050/"
    "56708-1-2025773-774202-2025-qh15.pdf"
)
COURT_SOURCE = "https://vanban.chinhphu.vn/?docid=214391&pageid=27160"
HUE_SOURCE = "https://vanban.chinhphu.vn/?classid=0&docid=211916&pageid=27160"
COURT_REFORM_DATE = date(2025, 7, 1)
HUE_CITY_DATE = date(2025, 1, 1)
HCMC_PROVINCE = f"Thành phố {HCMC}"

# Resolution 202/2025/QH15, Article 1(1–24). The first entry is the 2025 name.
MERGERS = (
    ("Tuyên Quang", "Hà Giang"),
    ("Lào Cai", "Yên Bái"),
    ("Thái Nguyên", "Bắc Kạn"),
    ("Phú Thọ", "Vĩnh Phúc", "Hòa Bình"),
    ("Bắc Ninh", "Bắc Giang"),
    ("Hưng Yên", "Thái Bình"),
    ("Hải Phòng", "Hải Dương"),
    ("Ninh Bình", "Hà Nam", "Nam Định"),
    ("Quảng Trị", "Quảng Bình"),
    ("Đà Nẵng", "Quảng Nam"),
    ("Quảng Ngãi", "Kon Tum"),
    ("Gia Lai", "Bình Định"),
    ("Khánh Hòa", "Ninh Thuận"),
    ("Lâm Đồng", "Đắk Nông", "Bình Thuận"),
    ("Đắk Lắk", "Phú Yên"),
    (HCMC_PROVINCE, "Bà Rịa - Vũng Tàu", "Bình Dương"),
    ("Đồng Nai", "Bình Phước"),
    ("Tây Ninh", "Long An"),
    ("Cần Thơ", "Sóc Trăng", "Hậu Giang"),
    ("Vĩnh Long", "Bến Tre", "Trà Vinh"),
    ("Đồng Tháp", "Tiền Giang"),
    ("Cà Mau", "Bạc Liêu"),
    ("An Giang", "Kiên Giang"),
)
UNCHANGED = (
    "Cao Bằng",
    "Điện Biên",
    "Hà Tĩnh",
    "Lai Châu",
    "Lạng Sơn",
    "Nghệ An",
    "Quảng Ninh",
    "Thanh Hóa",
    "Sơn La",
    "Hà Nội",
    "Huế",
)
CENTRAL_CITIES = frozenset(
    (
        "Hà Nội",
        "Hải Phòng",
        "Đà Nẵng",
        HCMC_PROVINCE,
        "Cần Thơ",
        "Huế",
    )
)
TO_2025 = {name: group[0] for group in MERGERS for name in group}
TO_2025.update({name: name for name in UNCHANGED})
# Resolution 175/2024/QH15 established the centrally governed city of Huế.
TO_2025["Thừa Thiên Huế"] = "Huế"

COURT_PREFIX = re.compile(r"^(?:tòa án nhân dân|toà án nhân dân|tand)\s+")
# Court keys are normalised, so the city abbreviation has no dot.
_CITY_WORDS = f"{CITY}|tp"
CITY_PREFIX = re.compile(rf"^(?:{_CITY_WORDS})\s+")
REGIONAL = re.compile(r"^khu vực [1-9]\d* (.+)$")
DISTRICT = re.compile(rf"^(?:{'|'.join(DISTRICTS)}|{_CITY_WORDS})\s+(.+)$")
DISTRICT_PROVINCE = re.compile(rf"^(.+?) ({PROVINCE}|{_CITY_WORDS}) (.+)$")
NON_NAME = re.compile(
    rf"\b(?:{PROVINCE}|{_CITY_WORDS}|tại|trú|xét xử|phiên tòa|phiên toà"
    r"|cộng h[oò]a|nhân dân)\b"
)


@dataclass(frozen=True)
class CourtAlias:
    court: str
    province_at_issue: str
    valid_from: date
    valid_to: date
    source: str


@dataclass(frozen=True)
class ProvinceResolution:
    province_at_issue: str
    province_2025: str
    method: str


def _key(value: str) -> str:
    value = unicodedata.normalize("NFKC", value).casefold()
    value = re.sub(r"[\s,.:;\-–—]+", " ", value).strip()
    return re.sub(r"\bcộng h(?:òa|oà) xã hội chủ nghĩa việt nam$", "", value).strip()


PROVINCE_NAMES = {_key(name): name for name in TO_2025}
PROVINCE_NAMES.update(
    {
        HCMC.casefold(): HCMC_PROVINCE,
        "hoà bình": "Hòa Bình",
        "khánh hoà": "Khánh Hòa",
        "thanh hoá": "Thanh Hóa",
    }
)


def _available(province: str, issued_date: date) -> bool:
    if province == "Huế":
        return issued_date >= HUE_CITY_DATE
    if province == "Thừa Thiên Huế":
        return issued_date < HUE_CITY_DATE
    return issued_date < COURT_REFORM_DATE or TO_2025[province] == province


def _name(value: str, issued_date: date, *, bare: bool) -> str | None:
    city = CITY_PREFIX.match(value)
    if city:
        name = PROVINCE_NAMES.get(value[city.end() :])
        if name not in CENTRAL_CITIES:
            return None
    elif value.startswith("tỉnh "):
        name = PROVINCE_NAMES.get(value[5:])
        if name in CENTRAL_CITIES:
            return None
    else:
        name = PROVINCE_NAMES.get(value) if bare else None
    return name if name and _available(name, issued_date) else None


def _result(province: str, method: str) -> ProvinceResolution:
    return ProvinceResolution(province, TO_2025[province], method)


def resolve(
    court: str | None, issued_date: date, aliases: Iterable[CourtAlias] = ()
) -> ProvinceResolution | None:
    """Resolve a full normalized court name only when its location is explicit."""
    key = _key(court or "")
    if not key:
        return None

    reviewed = {
        alias.province_at_issue
        for alias in aliases
        if _key(alias.court) == key
        and alias.valid_from <= issued_date <= alias.valid_to
    }
    if len(reviewed) > 1:
        raise ValueError("conflicting reviewed court aliases")
    if reviewed:
        province = reviewed.pop()
        if province not in TO_2025 or not _available(province, issued_date):
            raise ValueError(
                "reviewed court alias has an invalid province for the issue date"
            )
        return _result(province, "reviewed_alias")

    prefix = COURT_PREFIX.match(key)
    if prefix is None:
        return None
    label = key[prefix.end() :]
    regional = REGIONAL.fullmatch(label)
    if regional:
        province = _name(regional[1], issued_date, bare=True)
        if province and issued_date >= COURT_REFORM_DATE:
            return _result(province, "regional_explicit")
        return None

    province = _name(label, issued_date, bare=True)
    if province:
        return _result(province, "provincial_explicit")

    district = DISTRICT.fullmatch(label)
    if district and issued_date < COURT_REFORM_DATE:
        explicit = DISTRICT_PROVINCE.fullmatch(district[1])
        if explicit and not NON_NAME.search(explicit[1]):
            province = _name(f"{explicit[2]} {explicit[3]}", issued_date, bare=False)
            if province:
                return _result(province, "district_explicit")
    return None


def load_aliases(path: Path) -> tuple[CourtAlias, ...]:
    """Load reviewer-sourced exact aliases and inclusive validity windows."""
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        required = {"court", "province_at_issue", "valid_from", "valid_to", "source"}
        if not required.issubset(reader.fieldnames or ()):
            raise ValueError(
                "alias CSV needs court,province_at_issue,valid_from,valid_to,source"
            )
        aliases = []
        for number, row in enumerate(reader, 2):
            try:
                alias = CourtAlias(
                    row["court"].strip(),
                    row["province_at_issue"].strip(),
                    date.fromisoformat(row["valid_from"]),
                    date.fromisoformat(row["valid_to"]),
                    row["source"].strip(),
                )
                if (
                    not alias.court
                    or not alias.source
                    or alias.valid_from > alias.valid_to
                ):
                    raise ValueError("empty court/source or reversed validity dates")
                if alias.province_at_issue not in TO_2025 or not all(
                    _available(alias.province_at_issue, day)
                    for day in (alias.valid_from, alias.valid_to)
                ):
                    raise ValueError(
                        "province is invalid during part of the alias window"
                    )
            except (AttributeError, TypeError, ValueError) as error:
                raise ValueError(f"alias CSV row {number}: {error}") from error
            aliases.append(alias)
    return tuple(aliases)


def audit(records, aliases: Iterable[CourtAlias] = ()) -> dict:
    """Count only resolutions that are stable across an entire issue year."""
    aliases = tuple(aliases)
    boundaries = {COURT_REFORM_DATE, HUE_CITY_DATE}
    for alias in aliases:
        boundaries.add(alias.valid_from)
        if alias.valid_to < date.max:
            boundaries.add(alias.valid_to + timedelta(days=1))
    by_year = defaultdict(Counter)
    by_method = Counter()
    for record in records:
        year = int(record["issue_year"])
        count = int(record["judgments"])
        if count < 0:
            raise ValueError("judgments cannot be negative")
        court = record["court"]
        counts = by_year[str(year)]
        counts["judgments"] += count
        if not (court or "").strip():
            counts["missing_court"] += count
            continue
        start = date(year, 1, 1)
        dates = {start, *(day for day in boundaries if day.year == year)}
        options = {resolve(court, day, aliases) for day in dates}
        if len(options) > 1:
            counts["date_needed"] += count
        elif (resolved := options.pop()) is not None:
            counts["resolved_judgments"] += count
            by_method[resolved.method] += count
        else:
            counts["unresolved_court"] += count
    totals = sum(by_year.values(), Counter())
    fields = (
        "judgments",
        "resolved_judgments",
        "date_needed",
        "unresolved_court",
        "missing_court",
    )
    return {
        **{name: totals[name] for name in fields},
        "resolved_fraction": totals["resolved_judgments"] / totals["judgments"]
        if totals["judgments"]
        else 0,
        "by_year": {
            year: {name: counts[name] for name in fields}
            for year, counts in sorted(by_year.items())
        },
        "by_method": dict(sorted(by_method.items())),
        "sources": [PROVINCE_SOURCE, COURT_SOURCE, HUE_SOURCE],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "court_counts", type=Path, help="CSV with issue_year, court and judgments"
    )
    parser.add_argument("--aliases", type=Path, help="Reviewed court aliases CSV")
    args = parser.parse_args()
    try:
        aliases = load_aliases(args.aliases) if args.aliases else ()
        with args.court_counts.open(encoding="utf-8-sig", newline="") as handle:
            report = audit(csv.DictReader(handle), aliases)
    except (KeyError, OSError, ValueError) as error:
        parser.error(str(error))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
