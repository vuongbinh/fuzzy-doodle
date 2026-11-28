import pytest

from scripts.report_sentencing import build_report


def row(case, province, article, residual):
    return dict(
        doc_name=case,
        province=province,
        offense="Theft",
        article=article,
        actual_months=12 + residual,
        predicted_months=12,
    )


def test_comparison_uses_only_shared_strata_and_counts_cases():
    report = build_report(
        [
            row("a", "North", "173.1", 3),
            row("a", "North", "173.1", 1),
            row("b", "North", "173.2", 8),
            row("c", "South", "173.1", -2),
            row("d", "South", "173.1", -2),
        ],
        draws=200,
        seed=17,
        min_cases=2,
        min_peer_cases=2,
    )
    north, south = report["provinces"]
    assert north["province"] == "North"
    assert north["cases"] == 2
    assert north["mean_residual_months"] == pytest.approx(4)
    assert north["mean_absolute_residual_months"] == pytest.approx(4)
    assert north["mean_residual_ci95"] == pytest.approx([2, 8])
    assert north["comparable_rows"] == 2
    assert north["overlap_fraction"] == pytest.approx(2 / 3)
    assert north["comparable_cases"] == 1
    assert north["peer_adjusted_gap_months"] == pytest.approx(4)
    assert south["peer_adjusted_gap_months"] is None
    assert south["mean_absolute_residual_ci95"] == pytest.approx([2, 2])


def test_rejects_cases_assigned_to_two_provinces():
    with pytest.raises(ValueError, match="multiple provinces"):
        build_report(
            [row("same", "North", "173.1", 1), row("same", "South", "173.1", 2)],
        )


def test_distinguishes_signed_and_absolute_and_flags_one_case():
    result = build_report(
        [row("a", "North", "173.1", -2), row("a", "North", "173.1", 2)]
    )["provinces"][0]
    assert result["mean_residual_months"] == 0
    assert result["mean_absolute_residual_months"] == 2
    assert result["mean_residual_ci95"] is None
    assert result["low_support"] is True
    assert result["peer_adjusted_gap_months"] is None


def test_adjusted_gap_resamples_local_and_peer_cases():
    rows = [
        row("a", "North", "173.1", 1),
        row("a", "North", "173.1", 3),
        row("b", "North", "173.1", 8),
        row("c", "South", "173.1", -2),
        row("d", "South", "173.1", 4),
    ]
    settings = dict(draws=1000, seed=17, min_cases=2, min_peer_cases=2)
    result = build_report(rows, **settings)["provinces"][0]
    assert result["peer_adjusted_gap_months"] == pytest.approx(3)
    assert result["peer_adjusted_gap_ci95"] == pytest.approx([-2, 10])
    assert result["peer_adjusted_gap_usable_draws"] == 1000
    assert result == build_report(rows, **settings)["provinces"][0]


def test_adjusted_gap_interval_is_null_when_common_stratum_often_disappears():
    rows = [row("a", "North", "173.1", 2), row("b", "North", "173.1", 4)]
    rows.extend(
        row(f"peer-{index}", "South", "173.1" if index == 0 else "173.2", 0)
        for index in range(10)
    )
    result = build_report(rows, draws=1000, min_peer_cases=1)["provinces"][0]
    assert result["peer_adjusted_gap_months"] == 3
    assert 0 < result["peer_adjusted_gap_usable_draws"] < 800
    assert result["peer_adjusted_gap_ci95"] is None
