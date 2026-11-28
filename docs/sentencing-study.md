# Nghiên cứu PhoBERT–LightGBM về thời hạn tù

Nghiên cứu hồi cứu trên các bản án được công bố. Đơn vị quan sát là bị cáo trong một bản án. Mục tiêu là ước lượng tháng tù có thời hạn phải chấp hành và đo chênh lệch so với mức tham chiếu giữa các tỉnh. Phần mô tả vụ án và tình tiết được tòa xác định là đầu vào. Mức án, đề nghị mức án, tên tòa và địa danh nhận diện địa phương cần được loại khỏi văn bản đưa vào mô hình.

## Dữ liệu

- Nguồn `tmquan/cbba-toaan-gov-vn`, cấu hình `documents`, phiên bản `8ace3afc9c974afd51e12dccbefd4b3ba54ce1ec`, CC BY 4.0.
- Lọc `Criminal`, `First-instance` và ngày ban hành 2018–2026. Dùng `doc_name` để loại trùng.
- Đã kiểm kê 225.511 bản án đủ điều kiện về siêu dữ liệu, gồm 1.415 bản thiếu tên tòa. Có 215 dòng hình sự sơ thẩm thiếu ngày hợp lệ, nằm ngoài số trên.
- Mẫu ban đầu gồm 45 bản án từ shard đầu tiên, năm bản mỗi năm. Mẫu phục vụ xây dựng quy tắc và kiểm thử. Đánh giá độ chính xác cần một mẫu độc lập.
- Nhãn loại trừ án treo, tù chung thân, tử hình và các trường hợp không thể ghép chắc chắn mức tù phải chấp hành với bị cáo. Ưu tiên tổng hình phạt nếu bản án có tuyên tổng rõ ràng. Những vụ thiếu thông tin giữ lại trong thống kê loại trừ.
- Địa phương lấy theo tòa xét xử qua bảng đối chiếu có mốc hiệu lực. Cần báo tỷ lệ ánh xạ và định nghĩa ranh giới địa lý sử dụng trước khi so sánh qua thời gian.

## Phương án mô hình

Phương án đã chọn dùng PhoBERT mã hóa văn bản đã làm sạch và LightGBM kết hợp vector với dữ liệu có cấu trúc. So sánh với LightGBM chỉ dùng trường có cấu trúc và trung vị theo nhóm tội danh, điều khoản. Trung vị giúp thấy mức cải thiện so với phương pháp tham chiếu đơn giản, còn LightGBM có cấu trúc giúp tách phần cải thiện nhờ văn bản.

Chia theo thời gian, giữ tất cả bị cáo trong một bản án ở cùng một tập. Lượt thử dùng bộ tham số cố định. Cờ `--validation-start` dành riêng một giai đoạn hiệu chỉnh trước ngày `--test-start`. Mô hình cuối được huấn luyện lại trên tất cả bản án trước ngày kiểm định, và chỉ dự đoán của tập kiểm định được đưa vào báo cáo tỉnh. Dùng MAE theo tháng và xem thêm RMSE để theo dõi lỗi lớn.

## So sánh tỉnh

Tính số tháng thực tế trừ dự đoán ngoài mẫu. Báo độ lệch có dấu, sai số tuyệt đối, số bị cáo và số bản án. So sánh trong nhóm tội danh và điều khoản có đủ mẫu ở các tỉnh, báo mức bao phủ của các nhóm chung và dùng khoảng bất định lấy mẫu theo bản án. Các chênh lệch mô tả tập án công bố có dữ liệu trích xuất được và các yếu tố quan sát được. Khả năng công bố, trích xuất và dữ liệu còn thiếu có thể khác giữa các địa phương.

## Cách tái lập kiểm kê

```powershell
uv run --no-project --with duckdb python scripts/sentencing_cohort.py
```

Kết quả mặc định ở `data/sentencing`. Dùng `--sample-per-year 5` để lấy mẫu xác định bằng băm định danh trên toàn bộ corpus. Tệp toàn văn nằm trong thư mục dữ liệu cục bộ.

## Quy trình chạy thử

Tạo danh sách ứng viên từ mẫu đã tải.

```powershell
python -m scripts.prepare_sentencing data/sentencing/pilot.jsonl data/sentencing/pilot-candidates.jsonl
```

Tạo `data/sentencing/annotations.jsonl` bằng cách đọc mỗi bản án và ghi một dòng cho mỗi bị cáo đã kiểm tra. Các trường bắt buộc gồm `doc_name`, `defendant_id` (mã cục bộ trong bản án), `approved` (true), `province`, `offense`, `article`, `months` và `text` (đoạn mô tả đã loại bỏ dấu hiệu về mức án và địa phương). `aggravating_count` và `mitigating_count` là tùy chọn. Chuẩn hóa nhãn tội danh và điều khoản nhất quán giữa các tỉnh. Ghi riêng các ca bị loại và lý do để đo độ bao phủ. Kiểm tra cả các bản án mà bộ trích xuất không trả về ứng viên.

```powershell
python -m scripts.prepare_sentencing data/sentencing/pilot.jsonl data/sentencing/curated.jsonl --annotations data/sentencing/annotations.jsonl
python scripts/train_sentencing.py data/sentencing/curated.jsonl --output-dir data/sentencing/model --test-start 2025-01-01 --structured-only
python scripts/report_sentencing.py data/sentencing/model/residuals.jsonl --output data/sentencing/province-report.json
```

Chế độ `--structured-only` cần NumPy, scikit-learn và LightGBM. Với mô hình lai, thay cờ này bằng `--vncorenlp-dir` trỏ đến bản VnCoreNLP đã cài hoặc dùng `--word-segmented` khi văn bản đã được tách từ. Mô hình lai cần thêm Transformers và PyTorch. Chạy VnCoreNLP qua `py-vncorenlp` cần Java. Ghim `--revision` của mô hình PhoBERT khi ghi kết quả nghiên cứu.

Phiên bản đầu của bộ trích xuất trả về 23 ứng viên từ 21/45 bản án phát triển. Bộ nhận diện hiện ưu tiên một mức tù có thời hạn xác định và bỏ qua một số trường hợp tổng hợp hoặc mơ hồ. Các số liệu mô hình và chênh lệch tỉnh cần một tập nhãn đã qua đối chiếu đủ lớn.

## Kiểm tra nhãn độc lập

Ghi mỗi bản án đã đối chiếu vào tệp gold JSONL với `doc_name` và `expected_terms`. Mỗi phần tử của `expected_terms` chứa `defendant` như ghi trong bản án và `months`. Dùng danh sách rỗng cho bản án đã đọc và không có mức tù đủ điều kiện. Giữ các tệp gold và tệp ứng viên trong thư mục cục bộ vì chúng có thể chứa tên và trích đoạn bản án.

```powershell
python -m scripts.prepare_sentencing data/sentencing/sample.jsonl data/sentencing/sample-candidates.jsonl
python -m scripts.audit_sentencing_labels data/sentencing/sample-candidates.jsonl data/sentencing/sample-gold.jsonl
```

Lần đo đầu trên 18 bản án ngoài mẫu phát triển, chấm với bộ trích xuất ban đầu, khớp toàn bộ nhãn ở 14 bản án. Cả 9 nhãn trả về đều đúng và thu được 9 trên 14 mức tù đủ điều kiện. Các lỗi bỏ sót gồm mẫu câu tuyên án khác, ký tự lỗi, bí danh và văn bản ghép nhiều quyết định. Các tỷ lệ này chỉ mô tả mẫu nhỏ đã kiểm tra.

Sau khi sửa quy tắc trên mẫu 18 bản án, phiên bản hiện tại được kiểm tra trên 9 bản án khác, không trùng với mẫu phát triển hoặc mẫu 18 bản. Kết quả khớp toàn bộ nhãn ở 6/9 bản án, đúng 6/6 ứng viên và thu được 6/9 mức tù đủ điều kiện. Độ bao phủ này chưa đủ cơ sở để suy rộng kết quả đến toàn bộ tập văn bản, đặc biệt nếu kiểu lỗi khác nhau giữa các năm hoặc giữa các tòa.

## Kiểm tra tích hợp

Mẫu 10 bị cáo đã đối chiếu được chia thành 5 bản án trước ngày 2022-01-01, 2 bản án hiệu chỉnh từ năm 2022 đến 2024, và 3 bản án kiểm định từ ngày 2025-01-01. Lượt chạy VnCoreNLP, PhoBERT trên CUDA và LightGBM đã lưu cả hai mô hình LightGBM, ngữ vựng biến có cấu trúc, sai số và dự đoán ngoài mẫu. Ba dòng kiểm định thuộc ba tỉnh khác nhau. Cả ba đều bị gắn cờ thiếu hỗ trợ theo cấu hình báo cáo mặc định.

Để xuất toàn văn bản án thuộc cohort vào thư mục dữ liệu cục bộ, chạy script kiểm kê với `--all-documents`, rồi dùng `documents.jsonl` thay `pilot.jsonl` khi tạo danh sách ứng viên. Để mở rộng nghiên cứu cần kiểm định độ bao phủ theo nhóm và chuẩn hóa trường tội danh, điều khoản, địa phương và văn bản đã loại bỏ tín hiệu lộ nhãn.
