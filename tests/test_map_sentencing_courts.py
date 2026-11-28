from datetime import date

from scripts.map_sentencing_courts import CourtAlias, audit, resolve


def test_explicit_historical_province_preserves_two_geographies():
    result = resolve("TÒA ÁN NHÂN DÂN HUYỆN CHÂU THÀNH, TỈNH BẾN TRE", date(2024, 1, 1))
    assert result.province_at_issue == "Bến Tre"
    assert result.province_2025 == "Vĩnh Long"
    assert resolve("TAND tỉnh Bến Tre", date(2025, 7, 1)) is None


def test_regional_court_requires_date_and_explicit_province():
    court = "TAND KHU VỰC 6 – THÁI NGUYÊN"
    assert resolve(court, date(2025, 6, 30)) is None
    assert resolve(court, date(2025, 7, 1)).province_2025 == "Thái Nguyên"
    assert resolve("Tòa án nhân dân khu vực 6", date(2026, 1, 1)) is None


def test_only_central_city_names_match_city_marker():
    assert resolve("TAND thành phố Hải Dương", date(2024, 1, 1)) is None
    assert (
        resolve("TAND quận Cầu Giấy, TP. Hà Nội", date(2024, 1, 1)).province_2025
        == "Hà Nội"
    )
    assert resolve("TAND tối cao tại Hà Nội", date(2024, 1, 1)) is None
    assert resolve("TAND huyện Châu Thành", date(2024, 1, 1)) is None
    assert (
        resolve("TAND huyện Châu Thành tỉnh Tiền Giang, tỉnh Bến Tre", date(2024, 1, 1))
        is None
    )
    assert (
        resolve(
            "TAND huyện A tại phiên tòa có người trú ở tỉnh Bến Tre", date(2024, 1, 1)
        )
        is None
    )


def test_hue_has_a_separate_effective_date():
    assert resolve("TAND thành phố Huế", date(2024, 12, 31)) is None
    assert (
        resolve("TAND tỉnh Thừa Thiên Huế", date(2024, 12, 31)).province_2025 == "Huế"
    )
    assert resolve("TAND thành phố Huế", date(2025, 1, 1)).province_at_issue == "Huế"


def test_reviewed_alias_is_exact_and_date_bounded():
    alias = CourtAlias(
        court="TAND HUYỆN CHÂU THÀNH",
        province_at_issue="Bến Tre",
        valid_from=date(2020, 1, 1),
        valid_to=date(2025, 6, 30),
        source="fixture case heading",
    )
    assert resolve("TAND huyện Châu Thành", date(2019, 12, 31), [alias]) is None
    assert (
        resolve("TAND huyện Châu Thành", date(2020, 1, 1), [alias]).method
        == "reviewed_alias"
    )
    assert resolve("TAND huyện Châu Thành", date(2025, 7, 1), [alias]) is None


def test_year_only_audit_counts_only_stable_resolution():
    records = [
        {"issue_year": "2025", "court": "TAND tỉnh Bến Tre", "judgments": "11"},
        {"issue_year": "2025", "court": "TAND tỉnh Bắc Ninh", "judgments": "9"},
        {
            "issue_year": "2026",
            "court": "TAND khu vực 6 – Thái Nguyên",
            "judgments": "8",
        },
        {"issue_year": "2026", "court": "", "judgments": "2"},
    ]
    result = audit(records)
    assert result["judgments"] == 30
    assert result["resolved_judgments"] == 17
    assert result["by_year"]["2025"]["date_needed"] == 11
