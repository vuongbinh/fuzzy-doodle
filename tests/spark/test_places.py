from datetime import date

from scripts.map_sentencing_courts import TO_2025, resolve
from src.pipeline.places import province_table, with_places


MAPPED = "Tòa án nhân dân quận Ninh Kiều, thành phố Cần Thơ"
ISSUED = date(2020, 5, 1)


def places(spark, *pairs):
    judgments = spark.createDataFrame(
        [(str(i), court, issued) for i, (court, issued) in enumerate(pairs)],
        "doc_name string, court string, issued_date date",
    )
    table = province_table(spark, [(court, issued) for court, issued in pairs])
    rows = with_places(judgments, table).orderBy("doc_name").collect()
    assert len(rows) == len(pairs)
    return rows


def test_a_mapped_court_gets_the_province_and_what_prefill_hides(spark):
    expected = resolve(MAPPED, ISSUED)
    assert expected is not None
    (row,) = places(spark, (MAPPED, ISSUED))
    assert row.province == expected.province_2025
    assert row.province_at_issue == expected.province_at_issue
    assert row.localities[0] == MAPPED
    for place in (
        *TO_2025,
        "Cần Thơ",
        expected.province_at_issue,
        expected.province_2025,
    ):
        assert place in row.localities
    assert "Ninh Kiều" in " ".join(row.localities[1:3])


def test_an_unclear_or_missing_court_is_unknown_and_still_joins(spark):
    rows = places(
        spark,
        (None, ISSUED),
        ("Tòa án nhân dân", ISSUED),
        ("Tòa án nhân dân", ISSUED),
    )
    assert [(r.province, r.province_at_issue) for r in rows] == [("unknown", None)] * 3
    assert set(rows[0].localities) == set(TO_2025)
