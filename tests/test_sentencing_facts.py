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
    "venue",
    [
        "xã\nTân Lập",
        "xã Tân\nLập",
        "xã Tân \n Lập",
        "huyện\n12",
        "tổ số\n12",
        "tổ\nsố 12",
        "TP.\nThủ Đức",
    ],
)
def test_masks_venues_wrapped_onto_the_next_line(venue):
    from src.sentencing_facts import mask_venues

    assert mask_venues(f"Bị cáo đến {venue} rồi về.") == (
        "Bị cáo đến [ĐỊA DANH] rồi về."
    )


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("Bị cáo về xã\n\nSau đó đi ngủ.", "Bị cáo về xã\n\nSau đó đi ngủ."),
        (
            "Bị cáo về xã Tân\n \nSau đó đi ngủ.",
            "Bị cáo về [ĐỊA DANH]\n \nSau đó đi ngủ.",
        ),
    ],
)
def test_venue_names_stop_at_a_blank_line(source, expected):
    from src.sentencing_facts import mask_venues

    assert mask_venues(source) == expected


@pytest.mark.parametrize(
    "document",
    ["bản\nCáo trạng", "b ản Cáo trạng", "bản Kết luận", "bả n\nKết  luận"],
)
def test_keeps_document_titles_after_the_word_ban(document):
    from src.sentencing_facts import mask_venues

    text = f"Hành vi như {document} đã nêu."
    assert mask_venues(text) == text


def test_masks_a_hamlet_name_after_the_word_ban():
    from src.sentencing_facts import mask_venues

    assert mask_venues("Đến bản\nNà Phặc rồi về.") == "Đến [ĐỊA DANH] rồi về."


@pytest.mark.parametrize("initial", ["H.", "Q."])
def test_keeps_the_next_line_after_a_person_initial(initial):
    from src.sentencing_facts import mask_venues

    text = f"Bị cáo gặp anh {initial}\nSau đó đi về."
    assert mask_venues(text) == text


@pytest.mark.parametrize(
    "venue",
    [
        "Qu ận 7",
        "huy ện Tân Lập",
        "t ỉnh\nTân Lập",
        "thành ph ố Tân Lập",
        "x ã M1",
        "phư ờng 3",
        "th ị \ntrấn Tân Lập",
        "c ông an Tân Lập",
    ],
)
def test_masks_venue_cues_with_broken_spacing(venue):
    from src.sentencing_facts import mask_venues

    result = mask_venues(f"Bị cáo đến {venue} rồi về.")
    assert result.replace("[ĐỊA DANH] [ĐỊA DANH]", "[ĐỊA DANH]") == (
        "Bị cáo đến [ĐỊA DANH] rồi về."
    )


@pytest.mark.parametrize(
    "outcome",
    [
        "bị ph ạt tù",
        "bị p hạt tù",
        "bị ph¹t tù",
        "bị x ử ph ạt",
        "bị xử p hạt",
        "bị xử phạ t",
        "nhận hai năm t ù",
    ],
)
def test_rejects_outcome_phrases_with_broken_spacing(outcome):
    document = f"NỘI DUNG VỤ ÁN\nTrước đây {outcome}.\nQUYẾT ĐỊNH\nNội dung"
    assert prefill_facts(document) is None


@pytest.mark.parametrize(
    "plate",
    [
        "29A112345",
        "29AB12345",
        "29MĐ112345",
        "29Đ11234",
        "29A1234.56",
        "29MĐ1 - 123.45",
        "29Đ1-12345",
        "29A1-123",
        "29A1 – 123.xx",
        "29A1-12XX",
        "29A1-123.**",
        "29AA – 123…",
        "29A - …",
        "29-A1 12xx",
        "29-AA 123.xx",
        "29A1 -\n123",
    ],
)
def test_masks_compact_and_hyphenated_plates_near_vehicle_words(plate):
    from src.sentencing_facts import mask_venues

    assert mask_venues(f"Chiếc xe mang số {plate} đã cũ.") == (
        "Chiếc xe mang số [BIỂN SỐ] đã cũ."
    )


@pytest.mark.parametrize("plate", ["29A112345", "29MĐ112345"])
def test_masks_compact_plates_without_a_vehicle_word(plate):
    from src.sentencing_facts import mask_venues

    assert mask_venues(f"Vật có chữ {plate} đã cũ.") == ("Vật có chữ [BIỂN SỐ] đã cũ.")


@pytest.mark.parametrize(
    "reference",
    [
        "12 HS 2019",
        "12/2019/HS-ST",
        "45/2019/HS-ST",
        "số 45/2019/HSST ngày 12/3/2019",
        "Nghị quyết 02-NQ/TW",
        "Nghị quyết 41/2017/QH14",
        "ngày 12-3-2019",
        "từ 10-12 giờ",
        "12A1-1",
    ],
)
def test_keeps_case_statute_numbers_and_dates_near_vehicle_words(reference):
    from src.sentencing_facts import mask_venues

    text = f"Chiếc xe được ghi tại {reference} của hồ sơ."
    assert mask_venues(text) == text


def test_prefixed_plate_with_d_series_keeps_the_rest_of_the_clause():
    from src.sentencing_facts import mask_venues

    assert mask_venues("Xe biển số 29Đ1-123.45 bị giữ.") == "Xe [BIỂN SỐ] bị giữ."


def test_short_hyphenated_code_needs_a_vehicle_word():
    from src.sentencing_facts import mask_venues

    text = "Căn phòng 12A-101 đã khóa."
    assert mask_venues(text) == text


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
