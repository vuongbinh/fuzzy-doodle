import math

import pytest

from src.sentencing_features import FEATURE_NAMES, extract_facts, feature_vector


def test_weights_and_drug_types():
    facts = extract_facts(
        "thu giữ 0,35 gam Heroine và 1.2 g Methamphetamine; còn 0,35 gam"
    )
    assert facts["drug_grams_max"] == pytest.approx(1.2)
    assert facts["drug_grams_sum"] == pytest.approx(1.55)
    assert facts["drug_weight_count"] == 2
    assert facts["drug_heroin"] == facts["drug_methamphetamine"] == 1
    assert facts["drug_ketamine"] == 0
    assert extract_facts("2 kg cần sa")["drug_grams_max"] == 2000
    assert extract_facts("250 mg")["drug_grams_max"] == pytest.approx(0.25)
    assert extract_facts("1.000,5 gam")["drug_grams_max"] == pytest.approx(1000.5)


def test_money():
    facts = extract_facts(
        "xe trị giá 15.000.000 đồng, máy 2,5 triệu đồng, tiền 500 nghìn đồng"
    )
    assert (facts["money_max"], facts["money_sum"], facts["money_count"]) == (
        15e6,
        18e6,
        3,
    )
    assert extract_facts("1.500.000đ")["money_max"] == 1.5e6
    assert extract_facts("lấy 700000 VNĐ")["money_max"] == 700000


def test_other_numbers_are_not_money_or_weight():
    facts = extract_facts(
        "xe 29A-123.45 ngày 01.02.2020, số 15/2020/HS-ST, đường 3 tháng 2, "
        "2 đồng hồ, 5 giờ, 12 đã"
    )
    assert facts["money_count"] == facts["drug_weight_count"] == 0


@pytest.mark.parametrize(
    "text, value",
    [
        ("không có tiền án", 0),
        ("chưa có tiền án", 0),
        ("Tiền án, tiền sự: không", 0),
        ("Tiền án/tiền sự: Không", 0),
        ("Tiền án - tiền sự: chưa", 0),
        ("Tiền án và tiền sự: không", 0),
        ("có 01 tiền án", 1),
        ("không có tiền sự; có 02 tiền án", 1),
    ],
)
def test_prior_convictions(text, value):
    assert extract_facts(text)["prior_conviction"] == value


def test_vector_follows_the_names():
    vector = feature_vector("1 gam")
    assert list(extract_facts("1 gam")) == list(FEATURE_NAMES)
    assert len(vector) == len(FEATURE_NAMES)
    assert vector[0] == pytest.approx(math.log(2))
    assert vector[FEATURE_NAMES.index("drug_weight_count")] == 1


@pytest.mark.parametrize(
    "text, grams",
    [
        ("0, 357 gam", 0.357),
        ("0 ,35 g", 0.35),
        ("1,\n2345 gam", 1.2345),
        ("gói 1, khối lượng 2 gam", 2.0),
    ],
)
def test_a_decimal_split_by_a_space_is_one_weight(text, grams):
    facts = extract_facts(text)
    assert facts["drug_grams_max"] == pytest.approx(grams)
    assert facts["drug_weight_count"] == 1
