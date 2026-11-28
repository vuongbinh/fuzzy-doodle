import pytest

from src.sentencing_facts import prefill_facts


def test_redacts_supplied_names_and_stops_before_recommendation():
    text = """Trang đầu có tên người và địa chỉ.

## NỘI DUNG VỤ ÁN:
Nguyễn Văn A lấy một chiếc điện thoại tại Bình Dương.
Một người khác gặp NGUYỄN  VĂN
A tại Thủ Dầu Một, vào 10 giờ.
Tại phiên tòa, đại diện Viện kiểm sát đề nghị xử phạt bị cáo 18 tháng tù.
NHẬN ĐỊNH CỦA TÒA ÁN
Xem xét chứng cứ.
QUYẾT ĐỊNH
Xử phạt bị cáo 20 tháng tù."""
    result = prefill_facts(
        text,
        defendant_names=["Nguyễn Văn A"],
        localities=["Bình Dương"],
        court="Tòa án nhân dân thành phố Thủ Dầu Một, tỉnh Bình Dương",
    )
    assert result == (
        "[BỊ CÁO] lấy một chiếc điện thoại tại [ĐỊA DANH].\n"
        "Một người khác gặp [BỊ CÁO] tại [ĐỊA DANH], vào 10 giờ."
    )


def test_needs_both_recognizable_boundaries():
    assert prefill_facts("Đoạn mở đầu\nQUYẾT ĐỊNH\nNội dung") is None
    assert prefill_facts("NỘI DUNG VỤ ÁN\nHành vi lấy điện thoại.") is None
    assert prefill_facts("QUYẾT ĐỊNH\nNỘI DUNG VỤ ÁN\nNội dung\nQUYẾT ĐỊNH") is None


def test_rejects_sentence_leak_in_facts():
    for outcome in (
        "Bị cáo từng bị xử phạt.",
        "Bị cáo nhận mười hai tháng tù.",
        "Bị cáo hưởng án treo.",
    ):
        document = f"NỘI DUNG VỤ ÁN\n{outcome}\nQUYẾT ĐỊNH\nNội dung"
        assert prefill_facts(document) is None


def test_stops_before_numbered_reasoning_heading():
    text = "NỘI DUNG VỤ ÁN\nMất điện thoại.\n**2. NHẬN ĐỊNH CỦA TÒA ÁN:**\nLý do.\nQUYẾT ĐỊNH"
    assert prefill_facts(text) == "Mất điện thoại."


def test_stops_before_inline_prosecutor_request():
    text = (
        "NỘI DUNG VỤ ÁN\nBị cáo lấy điện thoại. "
        "Đại diện Viện kiểm sát sau khi luận tội đề nghị 12 tháng tù.\nQUYẾT ĐỊNH"
    )
    assert prefill_facts(text) == "Bị cáo lấy điện thoại."


def test_masks_named_and_numbered_locations_without_losing_case_details():
    from src.sentencing_facts import mask_venues

    text = (
        "Tại thôn K, xã M, huyện Nam Trực, bị cáo lấy một điện thoại. "
        "Sau đó đi đường Trần Phú đến tổ dân phố 3. "
        "Bị cáo đi trên đường đến nhà bạn."
    )
    assert mask_venues(text) == (
        "Tại [ĐỊA DANH], [ĐỊA DANH], [ĐỊA DANH], bị cáo lấy một điện thoại. "
        "Sau đó đi [ĐỊA DANH] đến [ĐỊA DANH]. "
        "Bị cáo đi trên đường đến nhà bạn."
    )


def test_masks_plates_and_supplied_names_across_lines():
    from src.sentencing_facts import mask_venues

    text = "Bị cáo đi xe mang biển kiểm soát 29-C1 123.45 qua Hồ\nChí Minh."
    assert (
        mask_venues(text, localities=["Hồ Chí Minh"])
        == "Bị cáo đi xe mang [BIỂN SỐ] qua [ĐỊA DANH]."
    )


def test_prefill_removes_unresolved_address_clause():
    text = (
        "NỘI DUNG VỤ ÁN\nĐịa chỉ: phía sau trường, bên bờ sông; "
        "bị cáo cầm hai điện thoại.\nQUYẾT ĐỊNH"
    )
    assert prefill_facts(text) == "[ĐỊA DANH]; bị cáo cầm hai điện thoại."


def test_masks_alphanumeric_address_values():
    from src.sentencing_facts import mask_venues

    assert mask_venues("xã M1, đường 1a10; bị cáo chạy xe.") == (
        "[ĐỊA DANH], [ĐỊA DANH]; bị cáo chạy xe."
    )


@pytest.mark.parametrize(
    "plate",
    [
        "29A1 -345.67",
        "29A1 - 345.67",
        "29A -345.67",
        "29A1 - 3456",
        "29A1 -\n345.67",
        "29A1 – 345.67",
        "29AB-345.67",
    ],
)
def test_masks_spaced_standalone_plates_but_not_weights(plate):
    from src.sentencing_facts import mask_venues

    assert (
        mask_venues(f"Xe {plate} đi qua, nặng 12 kg.")
        == "Xe [BIỂN SỐ] đi qua, nặng 12 kg."
    )


def test_masks_standalone_plate_and_common_city_aliases():
    from src.sentencing_facts import mask_venues

    source = "Xe 29-C1 123.45 đi đến TP.HCM, rồi qua thành ph ố Hồ Chí Minh. Người đó có 12 kg hàng."
    assert mask_venues(source) == (
        "Xe [BIỂN SỐ] đi đến [ĐỊA DANH], rồi qua [ĐỊA DANH]. Người đó có 12 kg hàng."
    )


@pytest.mark.parametrize(
    "city", ["HCM", "TPHCM", "TP HCM", "Sài Gòn", "Hồ Chí Minh", "TP. Hồ Chí Minh"]
)
def test_masks_every_ho_chi_minh_city_spelling(city):
    from src.sentencing_facts import mask_venues

    assert mask_venues(f"Bị cáo đi {city} rồi về.") == "Bị cáo đi [ĐỊA DANH] rồi về."


@pytest.mark.parametrize(
    "opening",
    ["Tại cáo trạng số", "Tại bản cáo trạng số", "Bản cáo trạng số", "Cáo trạng số"],
)
def test_indictment_boundary_preserves_facts_intro(opening):
    facts = "Nội dung cáo trạng cho biết bị cáo lấy một điện thoại."
    indictment = f"{opening} 3/CT, Viện kiểm sát truy tố."
    assert prefill_facts(f"NỘI DUNG VỤ ÁN\n{facts}\n{indictment}\nQUYẾT ĐỊNH") == facts
