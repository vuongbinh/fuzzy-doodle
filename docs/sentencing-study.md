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

## Tạo bản nháp để đối chiếu ở quy mô lớn

```powershell
python -m scripts.prefill_sentencing data/sentencing/documents.jsonl data/sentencing/candidates.jsonl data/sentencing/drafts.jsonl --summary data/sentencing/prefill-summary.json
```

Script ghép các dòng theo đúng thứ tự định danh và ghi một bản nháp khi có một mức tù ứng viên, địa phương xác định được, một tội danh gắn với điều khoản và đoạn tình tiết trích xuất được. Các bản nháp có `approved: false`. Đối chiếu mức tù, bị cáo, tội danh và địa phương với bản án. Kiểm tra đoạn tình tiết để loại các câu tiết lộ mức án, đề xuất hình phạt, tên tòa hoặc địa danh. Mã điều khoản dạng `BLHS2015:249.1` biểu diễn khoản 1 Điều 249. Dấu `?` biểu thị bản nháp chưa xác định năm của bộ luật.

Địa phương được giữ theo tên lúc ban hành và tên theo địa giới năm 2025. Kết quả kiểm kê theo năm giải được 140.167/225.511 bản án với quy tắc thận trọng. Thêm 9.190 bản cần ngày chính xác để xử lý giao thời. Các tên tòa huyện không kèm tỉnh có thể được bổ sung qua CSV `--court-aliases` với các cột `court,province_at_issue,valid_from,valid_to,source`. Nguồn địa giới và tổ chức tòa gồm [Nghị quyết 202/2025/QH15](https://vanban.chinhphu.vn/?docid=213930&pageid=27160) và [Nghị quyết 81/2025/UBTVQH15](https://vanban.chinhphu.vn/?docid=214391&pageid=27160).

## Kiểm kê toàn bộ bản phát hành

Trên 225.511 bản án có ngày ban hành trong phạm vi, bộ trích xuất nhận diện được phần quyết định ở 218.637 bản và đề xuất 156.988 mức tù trong 132.269 bản án. Đây là số ứng viên, gồm cả bản sao trùng toàn văn nếu nguồn cấp mã định danh khác nhau. Kiểm tra SHA-256 cho thấy có 4.462 dòng trùng toàn văn. Bước chuẩn bị dữ liệu mô hình phát hiện ngay nếu hai bản sao có cùng toàn văn được duyệt dưới hai mã bản án.

Với ngày ban hành chính xác, quy tắc tỉnh ánh xạ được 149.304/225.511 bản án và 89.420/132.269 bản án có ứng viên mức tù. Đây là tỷ lệ bao phủ của quy tắc; bỏ sót và nhầm định danh cần được định lượng trong mẫu kiểm toán trước khi dùng để so sánh tỉnh.

Lượt tạo bản nháp trên toàn bộ dữ liệu tạo 12.023 bản nháp, có đại diện từ 34 địa phương theo địa giới năm 2025. Trong số này 9.552 bản nháp chưa xác định được năm của bộ luật. Trong chuỗi lọc tuần tự, 111.562 bản án có số ứng viên khác một, 36.709 bản chưa xác định được tỉnh, 62.401 bản chưa ghép được tội danh với điều khoản và 2.816 bản chưa lấy được đoạn tình tiết theo quy tắc. Mỗi bản án bị loại được đếm ở bước đầu tiên gặp lỗi.

Trong mẫu đối chiếu 20 bản nháp từ cả chín năm, ngày ban hành, tỉnh tại thời điểm xét xử và tỉnh theo địa giới năm 2025 khớp với bản gốc ở cả 20. Mẫu chỉ lấy từ những bản nháp đã ánh xạ được tỉnh. Tất cả 20 đoạn tình tiết ban đầu vẫn chứa dấu hiệu địa lý cấp dưới tỉnh hoặc thông tin địa chỉ khác. Mười đoạn có tham chiếu giống biển số xe. Không phát hiện câu tuyên hoặc đề nghị mức án theo các mẫu câu được kiểm tra.

Trong cùng mẫu 20 bản nháp, đối chiếu với bản gốc xác nhận đúng bị cáo, thời hạn tù và tội danh ở 20/20. Có 19/20 bản nháp được xác nhận về điều và khoản. Một bản gốc ghi điều khoản khác nhau giữa phần nhận định và phần quyết định. Trong 9 bản có năm bộ luật ghi rõ tại đoạn áp dụng liên quan, bản nháp giữ được năm ở 5 bản.

Sau một lượt làm mờ địa chỉ, địa danh đã biết và biển số, bộ rà soát theo mẫu câu không còn gắn cờ địa lý ở 20 đoạn ban đầu hoặc 20 đoạn khác chưa dùng để sửa quy tắc. Một đoạn trong mẫu thứ hai vẫn có ngôn ngữ của giai đoạn truy tố, không kèm mức tù bằng số. Đánh giá theo mẫu câu có thể bỏ sót địa danh hoặc dấu hiệu gián tiếp. Các bản nháp vẫn cần đối chiếu trước khi dùng cho nghiên cứu.
