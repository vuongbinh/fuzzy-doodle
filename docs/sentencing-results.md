# Kết quả sơ bộ: dự đoán thời hạn tù và so sánh tỉnh, Điều 249 và Điều 173

**Đây là kết quả sơ bộ từ nhãn trích xuất tự động, chưa được người đối chiếu.** Độ chính xác của việc trích xuất trên bộ dữ liệu này chưa được đo. Không dùng các số dưới đây để kết luận về một tỉnh, một tòa án hay một vụ án. Ngày chạy: 29/11/2026. Số liệu mô hình, so sánh tỉnh và rò rỉ tỉnh lấy từ `data/sentencing/preliminary/final/`; số liệu lựa chọn và mẫu đối chiếu lấy từ `data/sentencing/preliminary/` (chỉ lưu trên máy).

## Tóm tắt

- **Văn bản không giúp dự đoán tốt hơn.** Trên toàn bộ mẫu kiểm tra, trung vị theo tội danh và điều khoản có sai số thấp nhất. Mô hình lai PhoBERT–LightGBM kém trung vị 0,54 tháng.
- Ở hai khoản chiếm đa số (khoản 1 Điều 249 và khoản 1 Điều 173), mô hình lai chênh trung vị không quá khoảng 0,1 tháng và chưa cho thấy tốt hơn rõ rệt.
- Hai mô hình LightGBM thua chủ yếu ở các khoản ít mẫu. Với mô hình cấu trúc, một phép thử tạm cho thấy nguyên nhân là cách LightGBM gộp các nhóm hiếm. Mô hình lai còn kém thêm mô hình cấu trúc ở tội trộm cắp và ở một vài khoản; phần này chưa rõ nguyên nhân.
- **Biểu diễn văn bản vẫn nhận ra được tỉnh** (đúng 55,9% so với 11,6% khi luôn đoán tỉnh phổ biến nhất). Chênh lệch tỉnh tính theo mô hình lai vì vậy có thể bị đánh giá thấp.
- Sau khi hiệu chỉnh Bonferroni, số tỉnh có khoảng chênh lệch không chứa 0 là **8 trong 34 khi so với mô hình lai và 11 trong 34 khi so với trung vị**. Đây là chênh lệch chưa giải thích được, chưa phải bằng chứng về sự không công bằng.
- Năm 2025 và 2026 sai số tăng mạnh. Một lời giải thích có thể, chưa kiểm chứng, là Bộ luật Hình sự được sửa đổi từ ngày 01/7/2025.

## Dữ liệu và lựa chọn

Nguồn là 13.330 bản nháp từ `drafts-closeout.jsonl`. Mỗi bản nháp là một bản án một bị cáo với một mức tù.

| Kết quả lựa chọn | Số bản nháp |
|---|---:|
| Điều khác ngoài 249 và 173 | 4.929 |
| Tên tội không khớp điều luật | 12 |
| Bộ luật ghi năm khác 2015 | 1 |
| Trùng toàn văn với bản án khác | 158 |
| **Được chọn** | **8.230** |

Trong số được chọn, 6.761 dòng không xác định được năm bộ luật và được điền `BLHS2015` theo quy tắc.

Số bản án được chọn theo năm tuyên án: 2018: 422; 2019: 813; 2020: 1.107; 2021: 1.397; 2022: 1.445; 2023: 1.312; 2024: 1.106; 2025: 483; 2026: 145.

## Sai số mô hình

Mỗi năm được dự đoán bằng mô hình chỉ huấn luyện trên các bản án của những năm trước đó. Năm 2018 chỉ dùng để huấn luyện. Tổng số bị cáo kiểm tra là 7.808. MAE và RMSE tính bằng tháng.

Ba mô hình:

- **Trung vị:** trung vị theo (tội danh, điều khoản) của các năm trước.
- **Cấu trúc:** LightGBM với tội danh và điều khoản. Dữ liệu này không có số tình tiết tăng nặng, giảm nhẹ.
- **Lai:** như mô hình cấu trúc, thêm biểu diễn PhoBERT (`vinai/phobert-base-v2`, không tinh chỉnh) của đoạn mô tả vụ án.

### Gộp tất cả các năm

| Mô hình | MAE | RMSE |
|---|---:|---:|
| Trung vị | 5,72 | 9,12 |
| Cấu trúc | 6,22 | 11,18 |
| Lai | 6,27 | 11,25 |

Chênh lệch MAE (dương nghĩa là mô hình đứng trước kém hơn), khoảng 95% lấy mẫu lại theo bản án:

| So sánh | Chênh lệch | Khoảng 95% |
|---|---:|---|
| Cấu trúc trừ trung vị | +0,50 | [0,37; 0,63] |
| Lai trừ trung vị | +0,54 | [0,41; 0,69] |
| Lai trừ cấu trúc | +0,05 | [−0,01; 0,10] |

Trên toàn bộ mẫu, chưa phân biệt được mô hình lai với mô hình cấu trúc.

### Theo năm kiểm tra

| Năm | Huấn luyện | Kiểm tra | MAE trung vị | MAE cấu trúc | MAE lai |
|---|---:|---:|---:|---:|---:|
| 2019 | 422 | 813 | 5,43 | 7,82 | 8,32 |
| 2020 | 1.235 | 1.107 | 5,61 | 5,86 | 6,07 |
| 2021 | 2.342 | 1.397 | 5,53 | 5,91 | 5,79 |
| 2022 | 3.739 | 1.445 | 5,42 | 5,55 | 5,46 |
| 2023 | 5.184 | 1.312 | 5,46 | 5,85 | 5,88 |
| 2024 | 6.496 | 1.106 | 5,27 | 5,49 | 5,47 |
| 2025 | 7.602 | 483 | 7,47 | 7,62 | 7,45 |
| 2026 | 8.085 | 145 | 13,02 | 13,75 | 14,65 |

### Theo tội danh

| Tội danh | Kiểm tra | MAE trung vị | MAE cấu trúc | MAE lai | Lai trừ trung vị (khoảng 95%) | Lai trừ cấu trúc (khoảng 95%) |
|---|---:|---:|---:|---:|---|---|
| Trộm cắp tài sản | 3.021 | 5,29 | 5,43 | 5,57 | +0,28 [0,10; 0,45] | +0,14 [0,02; 0,25] |
| Tàng trữ trái phép chất ma túy | 4.787 | 5,99 | 6,72 | 6,71 | +0,71 [0,51; 0,94] | −0,01 [−0,07; 0,06] |

Cấu trúc trừ trung vị: trộm cắp +0,14 [−0,01; 0,28]; ma túy +0,72 [0,53; 0,92].

### Theo điều khoản

| Điều khoản | Kiểm tra | MAE trung vị | MAE cấu trúc | MAE lai | Lai trừ trung vị (khoảng 95%) | Lai trừ cấu trúc (khoảng 95%) |
|---|---:|---:|---:|---:|---|---|
| Điều 173, không ghi khoản | 74 | 11,12 | 10,72 | 11,35 | +0,23 [−1,06; 1,49] | +0,64 [−0,28; 1,57] |
| Điều 173, khoản 1 | 2.523 | 4,49 | 4,47 | 4,46 | −0,03 [−0,11; 0,04] | −0,01 [−0,09; 0,07] |
| Điều 173, khoản 2 | 390 | 7,49 | 7,49 | 8,07 | +0,57 [0,23; 0,91] | +0,57 [0,23; 0,91] |
| Điều 173, khoản 3 | 27 | 27,00 | 38,76 | 42,25 | +15,25 [−0,42; 28,14] | +3,50 [−2,78; 10,07] |
| Điều 173, khoản 4 | 7 | 24,00 | 51,46 | 60,73 | +36,73 [18,13; 52,72] | +9,27 [−2,93; 24,84] |
| Điều 249, không ghi khoản | 73 | 17,60 | 17,58 | 18,39 | +0,78 [−0,71; 2,34] | +0,81 [−0,69; 2,36] |
| Điều 249, khoản 1 | 4.382 | 5,45 | 5,45 | 5,40 | −0,05 [−0,11; 0,00] | −0,05 [−0,11; 0,00] |
| Điều 249, khoản 2 | 299 | 9,17 | 14,11 | 14,07 | +4,90 [3,32; 6,71] | −0,04 [−0,43; 0,36] |
| Điều 249, khoản 3 | 27 | 12,00 | 76,98 | 79,71 | +67,71 [58,47; 76,23] | +2,73 [0,43; 4,79] |
| Điều 249, khoản 4 | 6 | 80,00 | 116,40 | 128,96 | +48,96 [−12,52; 111,34] | +12,56 [8,42; 16,88] |

Các khoản có vài chục dòng trở xuống cho khoảng bất định rộng và không nên đọc riêng lẻ.

**Nguyên nhân đã thử.** Phép thử này làm sau khi đã xem kết quả, trên chính các năm kiểm tra, bằng đoạn mã tạm không lưu trong kho mã. Nó chỉ dùng để chẩn đoán, không thay cho kết quả trên và không tái lập được bằng các lệnh ở cuối tài liệu. Khi nới cách gộp nhóm hiếm của mô hình cấu trúc (`min_data_per_group=1`, `cat_smooth=0`, `cat_l2=0`, `min_child_samples=2`), MAE giảm từ 6,22 xuống 5,71, ngang trung vị (5,72). Phép thử không chạy lại mô hình lai, nên không giải thích phần mô hình lai kém thêm mô hình cấu trúc.

### Năm 2025 và 2026

Trong các năm kiểm tra, trung vị mức tù ở khoản 1 Điều 249 là 18 tháng từ 2019 đến 2024, 24 tháng năm 2025 và 42 tháng năm 2026. Ở khoản 1 Điều 173, trung vị là 12 tháng trong cả 2019 đến 2026.

Một lời giải thích có thể: [bài tổng hợp trên Tạp chí Luật sư Việt Nam](https://lsvn.vn/nhung-diem-moi-cua-luat-sua-doi-bo-sung-mot-so-dieu-cua-bo-luat-hinh-su-a163635.html) cho biết Luật số 86/2025/QH15, hiệu lực từ ngày 01/7/2025, tăng mức khởi điểm tại khoản 1 Điều 249 từ 01 năm lên 03 năm, và quy định nặng hơn không áp dụng cho hành vi trước thời điểm đó. Thông tin này lấy từ nguồn thứ cấp, chưa đối chiếu với văn bản luật. Dữ liệu không ghi thời điểm phạm tội nên không kiểm tra được lời giải thích này. Nếu đúng, khoản 1 Điều 249 trước và sau sửa đổi là hai khung khác nhau đang bị gộp chung dưới `BLHS2015`, và mô hình huấn luyện trên các năm trước không thể biết thay đổi đó. Cũng có thể có nguyên nhân khác: hai năm này ít bản án (483 và 145), bản án công bố chậm có thể không đại diện cho cả năm.

## So sánh tỉnh

Mỗi tỉnh được so với các tỉnh khác trong cùng tội danh, điều khoản và năm tuyên án. Chênh lệch dương nghĩa là phần dư cao hơn các tỉnh khác. Dùng 20.000 lần lấy mẫu lại, hiệu chỉnh Bonferroni cho 34 phép so sánh. Số liệu gộp cả hai tội danh và các năm 2019 đến 2026.

Hai cách tính phần dư:

- **So với mô hình lai** (theo thiết kế): số tháng thực tế trừ dự đoán của mô hình lai.
- **So với trung vị:** trong cùng nhóm tội danh, điều khoản và năm, dự đoán trung vị là một số cố định, nên cách này tương đương so trực tiếp số tháng tù. Nó không dùng văn bản nên không bị rò rỉ tỉnh qua văn bản.

Độ bao phủ: 7.664 trong 7.808 dòng so sánh được. 32 trong 34 tỉnh có ít nhất 30 bản án so sánh được; Sơn La và Lạng Sơn mỗi tỉnh chỉ có 16.

Với khoảng 95% riêng lẻ, 16 tỉnh (so với mô hình lai) và 15 tỉnh (so với trung vị) không chứa 0. Sau hiệu chỉnh còn 8 và 11. Cả 8 tỉnh của cách thứ nhất đều nằm trong 11 tỉnh của cách thứ hai: Ninh Bình, Thái Nguyên (cao hơn) và Hải Phòng, Vĩnh Long, Cà Mau, Tuyên Quang, Cao Bằng, Huế (thấp hơn). Chỉ so với trung vị mới thấy thêm Lâm Đồng, TP. Hồ Chí Minh (cao hơn) và Điện Biên (thấp hơn). Ở một số tỉnh, chênh lệch nhỏ đi rõ khi so với mô hình lai, ví dụ Điện Biên (−2,02 còn −0,75), Tuyên Quang (−3,61 còn −2,51) và Thái Nguyên (+2,86 còn +1,76). Điều này phù hợp với việc mô hình lai học một phần khác biệt giữa các tỉnh qua văn bản.

Chênh lệch tính bằng tháng. Dấu `*` đánh dấu khoảng hiệu chỉnh không chứa 0.

| Tỉnh, thành phố | Bản án so sánh được | Lai: chênh lệch | Lai: khoảng 95% | Lai: khoảng hiệu chỉnh | Trung vị: chênh lệch | Trung vị: khoảng 95% | Trung vị: khoảng hiệu chỉnh |
|---|---:|---:|---|---|---:|---|---|
| Sơn La (ít mẫu) | 16 | +4,62 | [−0,93; 11,44] | [−3,22; 17,02] | +3,18 | [−2,19; 9,60] | [−4,46; 14,77] |
| Ninh Bình | 738 | +3,26 | [2,70; 3,83] | [2,38; 4,20] * | +3,74 | [3,17; 4,32] | [2,88; 4,69] * |
| Cần Thơ | 101 | +2,44 | [0,70; 4,27] | [−0,30; 5,36] | +2,39 | [0,62; 4,22] | [−0,46; 5,46] |
| Thái Nguyên | 408 | +1,76 | [1,08; 2,46] | [0,63; 2,93] * | +2,86 | [2,19; 3,53] | [1,77; 3,99] * |
| Lâm Đồng | 332 | +1,47 | [0,52; 2,46] | [−0,07; 3,18] | +1,74 | [0,78; 2,73] | [0,17; 3,50] * |
| Phú Thọ | 197 | +1,31 | [0,38; 2,21] | [−0,14; 2,82] | +0,94 | [0,01; 1,86] | [−0,56; 2,50] |
| Tây Ninh | 164 | +1,00 | [−0,26; 2,30] | [−1,05; 3,12] | +1,08 | [−0,15; 2,35] | [−0,83; 3,15] |
| Lai Châu | 95 | +0,96 | [−0,40; 2,45] | [−1,26; 3,44] | +0,25 | [−1,14; 1,78] | [−1,95; 2,83] |
| TP. Hồ Chí Minh | 905 | +0,87 | [0,32; 1,42] | [−0,01; 1,75] | +1,15 | [0,61; 1,69] | [0,26; 2,04] * |
| Lạng Sơn (ít mẫu) | 16 | +0,69 | [−2,40; 3,80] | [−4,31; 5,76] | −0,28 | [−3,06; 2,49] | [−4,74; 3,99] |
| Lào Cai | 147 | +0,48 | [−0,62; 1,63] | [−1,31; 2,49] | +0,09 | [−1,01; 1,25] | [−1,70; 2,06] |
| Hà Tĩnh | 125 | +0,12 | [−1,39; 1,81] | [−2,29; 2,98] | +0,07 | [−1,41; 1,73] | [−2,23; 2,89] |
| Gia Lai | 79 | +0,11 | [−1,79; 2,07] | [−3,00; 3,29] | +0,40 | [−1,47; 2,33] | [−2,62; 3,58] |
| Nghệ An | 128 | −0,10 | [−1,32; 1,23] | [−2,00; 2,13] | −0,58 | [−1,81; 0,75] | [−2,51; 1,68] |
| Hưng Yên | 319 | −0,27 | [−1,01; 0,50] | [−1,42; 0,98] | −0,40 | [−1,13; 0,34] | [−1,50; 0,84] |
| Quảng Ngãi | 103 | −0,35 | [−2,06; 1,47] | [−3,20; 2,64] | −0,45 | [−2,19; 1,39] | [−3,31; 2,66] |
| Quảng Trị | 156 | −0,52 | [−1,66; 0,69] | [−2,34; 1,47] | −0,32 | [−1,50; 0,93] | [−2,18; 1,79] |
| Đồng Tháp | 171 | −0,52 | [−1,84; 0,96] | [−2,57; 1,96] | +0,14 | [−1,21; 1,61] | [−1,92; 2,66] |
| Đồng Nai | 393 | −0,60 | [−1,34; 0,13] | [−1,79; 0,62] | −0,68 | [−1,40; 0,04] | [−1,84; 0,59] |
| Thanh Hóa | 126 | −0,66 | [−1,78; 0,48] | [−2,43; 1,26] | −0,47 | [−1,57; 0,65] | [−2,23; 1,47] |
| Hà Nội | 289 | −0,69 | [−1,54; 0,19] | [−2,03; 0,87] | −0,51 | [−1,37; 0,40] | [−1,84; 1,08] |
| Đắk Lắk | 170 | −0,74 | [−1,70; 0,23] | [−2,22; 0,91] | −0,58 | [−1,53; 0,39] | [−2,01; 1,07] |
| Điện Biên | 644 | −0,75 | [−1,34; −0,14] | [−1,68; 0,25] | −2,02 | [−2,63; −1,37] | [−3,00; −0,96] * |
| Bắc Ninh | 105 | −0,95 | [−2,15; 0,35] | [−2,82; 1,21] | −0,96 | [−2,19; 0,36] | [−2,86; 1,26] |
| Đà Nẵng | 118 | −1,10 | [−2,41; 0,25] | [−3,24; 1,07] | −0,71 | [−2,02; 0,63] | [−2,81; 1,51] |
| An Giang | 175 | −1,26 | [−2,39; −0,14] | [−3,06; 0,56] | −0,84 | [−1,93; 0,26] | [−2,60; 0,95] |
| Quảng Ninh | 147 | −1,30 | [−2,27; −0,28] | [−2,85; 0,37] | −1,50 | [−2,41; −0,54] | [−2,94; 0,10] |
| Khánh Hòa | 98 | −1,64 | [−2,85; −0,44] | [−3,66; 0,21] | −1,91 | [−3,12; −0,67] | [−3,90; 0,02] |
| Hải Phòng | 435 | −1,69 | [−2,33; −1,00] | [−2,74; −0,56] * | −2,18 | [−2,83; −1,50] | [−3,24; −1,06] * |
| Vĩnh Long | 270 | −1,84 | [−2,76; −0,90] | [−3,30; −0,29] * | −1,62 | [−2,50; −0,73] | [−3,00; −0,13] * |
| Cà Mau | 218 | −2,48 | [−3,33; −1,57] | [−3,90; −1,00] * | −2,21 | [−3,06; −1,29] | [−3,55; −0,72] * |
| Tuyên Quang | 157 | −2,51 | [−3,35; −1,60] | [−3,84; −0,88] * | −3,61 | [−4,48; −2,66] | [−4,96; −1,89] * |
| Cao Bằng | 86 | −2,54 | [−3,88; −1,18] | [−4,76; −0,29] * | −2,71 | [−4,09; −1,31] | [−4,98; −0,42] * |
| Huế | 33 | −3,56 | [−5,01; −2,06] | [−5,88; −1,00] * | −3,09 | [−4,67; −1,35] | [−5,51; −0,03] * |

Một chênh lệch có thể đến từ tình tiết vụ án mà dữ liệu không ghi (khối lượng ma túy, giá trị tài sản, nhân thân, tình tiết tăng nặng và giảm nhẹ), từ lỗi trích xuất khác nhau giữa các tòa, từ việc chọn bản án công bố, từ thời điểm xét xử trong năm 2025, hoặc từ hạn chế của mô hình. Nghiên cứu này không tách được các nguyên nhân đó. So với trung vị còn không tính đến bất cứ tình tiết nào trong văn bản.

## Kiểm tra rò rỉ tỉnh

Dự đoán tỉnh từ biểu diễn PhoBERT bằng hồi quy logistic, huấn luyện trên các năm trước và kiểm tra trên 7.808 dòng của 2019 đến 2026.

| | Độ đúng |
|---|---:|
| Dự đoán từ biểu diễn văn bản | 55,9% |
| Luôn đoán tỉnh phổ biến nhất của các năm trước | 11,6% |
| Chênh lệch | 44,2 điểm phần trăm, khoảng 95% [43,1; 45,4] |

Theo năm, độ đúng nằm trong khoảng 38,4% (2019) đến 62,5% (2022). Văn bản đã che vẫn chứa thông tin về nơi xét xử. Nguyên nhân chưa xác định; một khả năng chưa kiểm chứng là cách hành văn riêng của từng tòa.

Hệ quả: mô hình lai có thể học luôn thói quen của từng tỉnh qua văn bản, làm phần dư của tỉnh đó nhỏ đi. Chênh lệch tính theo mô hình lai vì vậy có thể thấp hơn thực tế, và mô hình lai chưa phù hợp làm chuẩn so sánh tỉnh. Nên đọc cả hai cột ở bảng trên.

## Hạn chế

- Nhãn chưa được đối chiếu; độ chính xác trích xuất chưa được đo.
- Một phần lời lẽ cáo trạng và địa danh còn trong văn bản; biểu diễn văn bản còn nhận ra tỉnh.
- Chỉ gồm bản án một bị cáo, một mức tù có thời hạn.
- Năm bộ luật được điền theo quy tắc, kể cả các bản án 2018 (có thể thuộc bộ luật trước) và bản án sau sửa đổi 2025.
- Ranh giới tỉnh sau sáp nhập 2025 theo một bảng chưa đối chiếu với nghị quyết.
- Không có đặc trưng về tình tiết vụ án ngoài văn bản; không tinh chỉnh siêu tham số, không tinh chỉnh PhoBERT. Mỗi đoạn được biểu diễn bằng tối đa 8 khúc.
- Năm 2019 chỉ có 422 dòng huấn luyện; năm 2026 chỉ có 145 dòng kiểm tra.

## Đối chiếu 200 bản án

Mẫu nằm ở `data/sentencing/preliminary/review/`: `texts/001.md` đến `texts/200.md` và `review-gold.jsonl`. Mẫu trải đều theo năm (22 đến 23 bản mỗi năm). Bộ trích xuất tìm được 0 mức tù ở 58 bản, 1 ở 118 bản, 2 ở 20 bản và từ 3 trở lên ở 4 bản.

**Mẫu này đo việc trích xuất mức tù trên các bản án có nhắc đến hai tội danh, không đo trực tiếp nhãn của 8.230 dòng đã dùng.** Chỉ 12 bản trong mẫu có bản nháp (6 theo Điều 249, 5 theo Điều 173, 1 theo điều khác), vì nhiều bản án chỉ nhắc tội danh, ví dụ trong phần tiền án.

1. Đọc từng tệp trong `texts/`.
2. Trong `review-gold.jsonl`, thay `"expected_terms": null` bằng danh sách mọi mức tù có thời hạn mà phần quyết định tuyên cho từng bị cáo, không tính án treo, hình phạt tổng hợp, chung thân hay tử hình. Ví dụ `[{"defendant": "<tên như trong bản án>", "months": 18}]`. Bản án không có mức tù đủ điều kiện ghi `[]`. Phải điền đủ 200 dòng.
3. Chấm:

```powershell
$P = "data/sentencing/preliminary/review"
python -m scripts.prepare_sentencing $P/review-sample.jsonl $P/review-candidates.jsonl
python -m scripts.audit_sentencing_labels $P/review-candidates.jsonl $P/review-gold.jsonl
```

## Chạy lại với nhãn đã duyệt

Để đo nhãn của chính nghiên cứu, hãy đối chiếu các bản nháp Điều 249 và Điều 173 (mã bản án nằm trong `curated-unreviewed.jsonl`). Chép các dòng cần dùng vào `data/sentencing/annotations.jsonl`, kiểm tra từng trường, đặt `approved` là `true`, sửa `BLHS?` thành năm đúng và viết tên tội danh thống nhất (bước này không tự chuẩn hóa tên). Cần có bản án đã duyệt trước năm kiểm tra đầu tiên.

```powershell
$env:PYTHONPATH = "$PWD/data/sentencing/model-deps"
$env:HF_HOME = "$PWD/data/sentencing/hf-cache"
$env:HF_HUB_OFFLINE = "1"
$R = "data/sentencing/reviewed"
python -m scripts.prepare_sentencing data/sentencing/documents.jsonl $R/curated.jsonl --annotations data/sentencing/annotations.jsonl
python -m scripts.train_sentencing $R/curated.jsonl --output-dir $R/model --first-test-year 2019 --vncorenlp-dir data/sentencing/vncorenlp
python -m scripts.report_sentencing $R/model/residuals.jsonl --output $R/province-report.json
python -m scripts.report_sentencing $R/model/residuals.jsonl --model median --output $R/province-report-median.json
python -m scripts.check_province_leak $R/model/embeddings.npz --first-test-year 2019 --labels reviewed --output $R/province-leak.json
```

Chỉ truyền `--labels reviewed` khi `metrics.json` ghi `"labels": "reviewed"`.

## Cách tạo kết quả sơ bộ

Đặt ba biến môi trường như ở mục trên. `python` là Python của môi trường dự án (lần chạy này dùng `../fuzzy-doodle/.venv`). Lệnh cuối không ghi đè `review-gold.jsonl` đã có.

```powershell
$P = "data/sentencing/preliminary"
$F = "$P/final"
python -m scripts.select_unreviewed data/sentencing/drafts-closeout.jsonl data/sentencing/documents.jsonl $P/curated-unreviewed.jsonl --summary $P/selection.json
python -m scripts.train_sentencing $P/curated-unreviewed.jsonl --output-dir $F/model --first-test-year 2019 --vncorenlp-dir data/sentencing/vncorenlp
python -m scripts.report_sentencing $F/model/residuals.jsonl --output $F/province-report.json
python -m scripts.report_sentencing $F/model/residuals.jsonl --model median --output $F/province-report-median.json
python -m scripts.check_province_leak $F/model/embeddings.npz --first-test-year 2019 --labels unreviewed --output $F/province-leak.json
python -m scripts.sample_review data/sentencing/documents.jsonl data/sentencing/drafts-closeout.jsonl $P/review --size 200
```
