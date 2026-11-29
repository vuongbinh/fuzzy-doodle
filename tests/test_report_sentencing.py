import pytest

from scripts.report_sentencing import build_report


def row(case, province, article, residual, year=2024):
    return dict(
        doc_name=case,
        issued_date=f"{year}-06-01",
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


def test_peers_come_from_the_same_year():
    rows = [
        row("a", "North", "173.1", 5, year=2023),
        row("b", "South", "173.1", 1, year=2023),
        row("c", "South", "173.1", -10, year=2024),
    ]
    report = build_report(rows, draws=100, min_cases=1, min_peer_cases=1)
    north = report["provinces"][0]
    assert north["peer_adjusted_gap_months"] == pytest.approx(4)
    assert report["method"]["stratum_fields"] == ["offense", "article", "year"]


def test_corrected_interval_is_wider_and_needs_enough_draws():
    rows = [
        row(f"{province}{index}", province, "173.1", value)
        for province, base in (("North", 0), ("South", 5))
        for index, value in enumerate((base, base + 1, base + 4, base + 9))
    ]
    wide = build_report(rows, draws=2000, min_peer_cases=1)
    assert wide["method"]["corrected_comparisons"] == 2
    north = wide["provinces"][0]
    plain = north["peer_adjusted_gap_ci95"]
    corrected = north["peer_adjusted_gap_ci95_bonferroni"]
    assert corrected[0] <= plain[0] and corrected[1] >= plain[1]
    assert corrected != plain
    few = build_report(rows, draws=500, min_peer_cases=1)["provinces"][0]
    assert few["peer_adjusted_gap_ci95"]
    assert few["peer_adjusted_gap_ci95_bonferroni"] is None


@pytest.mark.parametrize(
    "flags, labels", [((True, True), "reviewed"), ((True, False), "unreviewed")]
)
def test_report_states_label_status(flags, labels):
    rows = [
        dict(row(name, "North", "173.1", 1), reviewed=flag)
        for name, flag in zip("ab", flags)
    ]
    assert build_report(rows, draws=100)["labels"] == labels


def test_rejects_missing_issue_date():
    bad = row("a", "North", "173.1", 1)
    del bad["issued_date"]
    with pytest.raises(ValueError, match="issued_date"):
        build_report([bad])


def test_report_can_use_another_models_predictions():
    rows = [
        dict(row("a", "North", "173.1", 5), predictions={"median": 15}),
        dict(row("b", "South", "173.1", 1), predictions={"median": 3}),
    ]
    reference = build_report(rows, draws=100, min_peer_cases=1)
    assert reference["method"]["model"] is None
    assert reference["provinces"][0]["peer_adjusted_gap_months"] == pytest.approx(4)
    median = build_report(rows, draws=100, min_peer_cases=1, model="median")
    assert median["method"]["model"] == "median"
    # Residuals against the median predictions are 2 and 10.
    assert median["provinces"][0]["peer_adjusted_gap_months"] == pytest.approx(-8)


def test_report_rejects_rows_without_the_requested_model():
    with pytest.raises(ValueError, match="row 1.*median"):
        build_report([row("a", "North", "173.1", 1)], model="median")
