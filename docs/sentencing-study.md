# Nghiên cứu PhoBERT–LightGBM về thời hạn tù

Nghiên cứu hồi cứu trên các bản án được công bố. Đơn vị quan sát là bị cáo trong một bản án. Mục tiêu là ước lượng tháng tù có thời hạn phải chấp hành và đo chênh lệch so với mức tham chiếu giữa các tỉnh. Phần mô tả vụ án và tình tiết được tòa xác định là đầu vào. Mức án, đề nghị mức án, tên tòa và địa danh nhận diện địa phương cần được loại khỏi văn bản đưa vào mô hình.

## Dữ liệu

- Nguồn `tmquan/cbba-toaan-gov-vn`, cấu hình `documents`, phiên bản `8ace3afc9c974afd51e12dccbefd4b3ba54ce1ec`, CC BY 4.0.
- Lọc `Criminal`, `First-instance` và ngày ban hành 2018–2026. Dùng `doc_name` để loại trùng.
- Đã kiểm kê 225.511 bản án đủ điều kiện về siêu dữ liệu, gồm 1.415 bản thiếu tên tòa. Có 215 dòng hình sự sơ thẩm thiếu ngày hợp lệ, nằm ngoài số trên.
- Mẫu ban đầu gồm 45 bản án từ shard đầu tiên, năm bản mỗi năm. Mẫu phục vụ xây dựng quy tắc và kiểm thử. Đánh giá độ chính xác cần một mẫu độc lập.
- Nhãn loại trừ án treo, tù chung thân, tử hình và các trường hợp không thể ghép chắc chắn mức tù phải chấp hành với bị cáo. Bộ trích xuất chưa lấy tổng hình phạt. Nó bỏ bị cáo khi đoạn từ câu tuyên phạt người đó đến câu tuyên phạt kế tiếp, hoặc đến hết phần quyết định, có cụm "tổng hợp", kể cả khi tổng hình phạt được tuyên rõ ràng. Cách này gây thiên lệch chọn mẫu: bị cáo bị tổng hợp hình phạt của nhiều tội hoặc của bản án trước, thường có thời hạn dài hơn, bị thiếu trong nhãn, và tỷ lệ thiếu có thể khác nhau giữa các tỉnh. Những vụ thiếu thông tin giữ lại trong thống kê loại trừ.
- Địa phương lấy theo tòa xét xử qua bảng đối chiếu có mốc hiệu lực. Cần báo tỷ lệ ánh xạ và định nghĩa ranh giới địa lý sử dụng trước khi so sánh qua thời gian.

## Phương án mô hình

Phương án đã chọn dùng PhoBERT mã hóa văn bản đã làm sạch và LightGBM kết hợp vector với dữ liệu có cấu trúc. So sánh với LightGBM chỉ dùng trường có cấu trúc và trung vị theo nhóm tội danh, điều khoản. Trung vị giúp thấy mức cải thiện so với phương pháp tham chiếu đơn giản, còn LightGBM có cấu trúc giúp tách phần cải thiện nhờ văn bản.

Chia theo thời gian, giữ tất cả bị cáo trong một bản án ở cùng một tập. Lượt thử dùng bộ tham số cố định. Cờ `--validation-start` tách thêm một giai đoạn đánh giá trước ngày `--test-start`: mô hình huấn luyện trên các bản án trước giai đoạn này, và chỉ số trên giai đoạn này chỉ được ghi vào trường `validation` của `metrics.json`. Không có tham số hay mô hình nào được chọn hoặc hiệu chỉnh theo các chỉ số đó. Mô hình cuối được huấn luyện lại trên tất cả bản án trước ngày kiểm định, và chỉ dự đoán của tập kiểm định được đưa vào báo cáo tỉnh. Dùng MAE theo tháng và xem thêm RMSE để theo dõi lỗi lớn.

## So sánh tỉnh

Tính số tháng thực tế trừ dự đoán ngoài mẫu. Báo độ lệch có dấu, sai số tuyệt đối, số bị cáo và số bản án. So sánh trong nhóm cùng tội danh, điều khoản và năm tuyên án có đủ mẫu ở các tỉnh, để thay đổi theo thời gian không hiện ra như chênh lệch giữa các tỉnh, báo mức bao phủ của các nhóm chung và dùng khoảng bất định lấy mẫu theo bản án. Báo cáo tỉnh đưa ra hai khoảng cho từng tỉnh: khoảng 95% riêng lẻ và khoảng hiệu chỉnh Bonferroni theo số tỉnh có khoảng. Khi xem nhiều tỉnh cùng lúc, một số khoảng riêng lẻ có thể không chứa 0 chỉ do ngẫu nhiên, nên chỉ đọc chênh lệch bằng khoảng đã hiệu chỉnh. Khoảng hiệu chỉnh để trống khi số lần lấy mẫu không đủ. Các chênh lệch mô tả tập án công bố có dữ liệu trích xuất được và các yếu tố quan sát được. Khả năng công bố, trích xuất và dữ liệu còn thiếu có thể khác giữa các địa phương.

## Cách tái lập kiểm kê

```powershell
uv run --no-project --with duckdb python scripts/sentencing_cohort.py
```

Kết quả mặc định ở `data/sentencing`. Dùng `--sample-per-year 5` để lấy mẫu xác định bằng băm định danh trên toàn bộ corpus. Tệp toàn văn nằm trong thư mục dữ liệu cục bộ.

## Quy trình chạy thử

Cài phụ thuộc của pipeline.

```powershell
uv sync --group sentencing
```

Nhóm `sentencing` trong `pyproject.toml` gồm DuckDB, LightGBM, py-vncorenlp, scikit-learn và Transformers. NumPy và PyTorch thuộc phụ thuộc chính của dự án. Chạy các lệnh `python` bên dưới từ thư mục gốc của kho mã, trong môi trường `.venv` vừa đồng bộ.

Lấy mẫu năm bản án mỗi năm bằng lệnh kiểm kê ở mục trên kèm `--sample-per-year 5`; script ghi mẫu vào `data/sentencing/sample.jsonl`. Tạo danh sách ứng viên từ mẫu này.

```powershell
python -m scripts.prepare_sentencing data/sentencing/sample.jsonl data/sentencing/sample-candidates.jsonl
```

Tạo `data/sentencing/annotations.jsonl` bằng cách đọc mỗi bản án và ghi một dòng cho mỗi bị cáo đã kiểm tra. Các trường bắt buộc gồm `doc_name`, `defendant_id` (mã cục bộ trong bản án), `approved` (true), `province`, `offense`, `article`, `months` và `text` (đoạn mô tả đã loại bỏ dấu hiệu về mức án và địa phương). `aggravating_count` và `mitigating_count` là tùy chọn. Chuẩn hóa nhãn tội danh và điều khoản nhất quán giữa các tỉnh. Ghi riêng các ca bị loại và lý do để đo độ bao phủ. Kiểm tra cả các bản án mà bộ trích xuất không trả về ứng viên.

Mã điều khoản dạng `BLHS?:249.1` chưa xác định năm của bộ luật. Người đối chiếu phải xác định năm từ bản án và sửa mã, chẳng hạn thành `BLHS2015:249.1`, trước khi đặt `approved` là true. Bước chuẩn bị dữ liệu mô hình dừng và báo mã bản án nếu một dòng đã duyệt còn dấu `?` trong `article`. Script không suy đoán năm.

```powershell
python -m scripts.prepare_sentencing data/sentencing/sample.jsonl data/sentencing/curated.jsonl --annotations data/sentencing/annotations.jsonl
python -m scripts.train_sentencing data/sentencing/curated.jsonl --output-dir data/sentencing/model --test-start 2025-01-01 --structured-only
python -m scripts.report_sentencing data/sentencing/model/residuals.jsonl --output data/sentencing/province-report.json
```

Chế độ `--structured-only` cần NumPy, scikit-learn và LightGBM. Với mô hình lai, thay cờ này bằng `--vncorenlp-dir` trỏ đến bản VnCoreNLP đã cài hoặc dùng `--word-segmented` khi văn bản đã được tách từ. Mô hình lai cần thêm Transformers và PyTorch. Chạy VnCoreNLP qua `py-vncorenlp` cần Java. Với bộ mã hóa mặc định `vinai/phobert-base-v2`, nếu không truyền `--revision` thì script ghim commit `86cd7fd4c148980922ac11a2cf5e257f2ba639e1`. Khi đổi mô hình bằng `--model`, cần tự truyền `--revision` trước khi ghi kết quả nghiên cứu. Ở mô hình lai, `metrics.json` lưu tên mô hình và revision đã dùng.

Dự đoán của hai mô hình LightGBM được chặn dưới ở 0 tháng trước khi tính MAE, RMSE và sai số; `metrics.json` ghi mức chặn này ở `prediction_floor_months`. Mỗi dòng trong `residuals.jsonl` có `doc_name` và `defendant_id`. `prepare_sentencing` giữ `defendant_id` từ tệp annotations. Nếu tệp đầu vào của bước huấn luyện không có trường này, giá trị trong `residuals.jsonl` là `null`.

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

Mẫu 10 bị cáo đã đối chiếu được chia thành 5 bản án trước ngày 2022-01-01, 2 bản án thuộc giai đoạn đánh giá trước kiểm định từ năm 2022 đến 2024, và 3 bản án kiểm định từ ngày 2025-01-01. Lượt chạy VnCoreNLP, PhoBERT trên CUDA và LightGBM đã lưu cả hai mô hình LightGBM, ngữ vựng biến có cấu trúc, sai số và dự đoán ngoài mẫu. Ba dòng kiểm định thuộc ba tỉnh khác nhau. Cả ba đều bị gắn cờ thiếu hỗ trợ theo cấu hình báo cáo mặc định.

Lượt chạy lại được lưu ở `data/sentencing/genuine-reviewed-output/`. Đầu vào `data/sentencing/curated-reviewed-smoke.jsonl` gồm 10 dòng bị cáo của mẫu trên, có thêm `defendant_id`, và cách chia vẫn là 5, 2 và 3 bản án với `--validation-start 2022-01-01` và `--test-start 2025-01-01`. `metrics.json` ghi revision PhoBERT mặc định đã ghim, tách từ bằng VnCoreNLP, `batch_size` 16, `max_chunks` 8 và `prediction_floor_months` 0. Cả 3 dòng sai số có `defendant_id`, không có dự đoán âm, và cả 3 tỉnh vẫn bị gắn cờ thiếu hỗ trợ. Mẫu này chỉ đủ để kiểm tra các bước nối được với nhau.

Để xuất toàn văn bản án thuộc cohort vào thư mục dữ liệu cục bộ, chạy script kiểm kê với `--all-documents`, rồi dùng `documents.jsonl` thay `sample.jsonl` khi tạo danh sách ứng viên. Để mở rộng nghiên cứu cần kiểm định độ bao phủ theo nhóm và chuẩn hóa trường tội danh, điều khoản, địa phương và văn bản đã loại bỏ tín hiệu lộ nhãn.

## Tạo bản nháp để đối chiếu ở quy mô lớn

Lệnh đầu tạo tệp ứng viên cho toàn bộ `documents.jsonl`, lệnh sau tạo bản nháp.

```powershell
python -m scripts.prepare_sentencing data/sentencing/documents.jsonl data/sentencing/candidates.jsonl
python -m scripts.prefill_sentencing data/sentencing/documents.jsonl data/sentencing/candidates.jsonl data/sentencing/drafts-closeout.jsonl --summary data/sentencing/prefill-closeout-summary.json
```

Tệp cần đối chiếu là `data/sentencing/drafts-closeout.jsonl`. Các tệp bản nháp khác trong `data/sentencing` (`drafts.jsonl`, `drafts-masked.jsonl`, `drafts-reviewed-rules.jsonl`, `pilot-drafts.jsonl`, `draft-audit-fold.jsonl` và `draft-audit-text-holdout.jsonl`) tạo bằng quy tắc cũ; không dùng chúng để đối chiếu.

Script ghép các dòng theo đúng thứ tự định danh và ghi một bản nháp khi có một mức tù ứng viên, địa phương xác định được, một tội danh gắn với điều khoản và đoạn tình tiết trích xuất được. Các bản nháp có `approved: false`. Đối chiếu mức tù, bị cáo, tội danh và địa phương với bản án. Kiểm tra đoạn tình tiết để loại các câu tiết lộ mức án, đề xuất hình phạt, tên tòa hoặc địa danh. Mã điều khoản dạng `BLHS2015:249.1` biểu diễn khoản 1 Điều 249. Dấu `?` biểu thị bản nháp chưa xác định năm của bộ luật.

Khi trích điều khoản, script đối chiếu với một trích dẫn trong phần quyết định và chỉ nhận trích dẫn có dạng sau: "áp dụng", "căn cứ", "căn cứ vào" hoặc "căn cứ áp dụng" (có thể kèm dấu hai chấm), liền sau là một chuỗi gồm "điểm" hoặc "các điểm" với một hay nhiều chữ cái cách nhau bằng dấu phẩy (không bắt buộc), một "khoản" kèm số (không bắt buộc), rồi "điều" kèm số. Giữa phần điểm, phần khoản và phần điều chỉ được có khoảng trắng, không được có dấu phẩy. Script lấy trích dẫn khớp đầu tiên nằm giữa câu tuyên bố phạm tội và câu tuyên phạt; nếu ở đó không có, nó lấy trích dẫn khớp đầu tiên đứng trước câu tuyên bố. Khi trích dẫn này có ghi khoản mà số điều khác với điều đã gắn với tội danh, hoặc số khoản khác với khoản đã gắn, bản án không tạo bản nháp và được đếm vào `unresolved_charge`.

Giới hạn đã biết: trích dẫn không đúng dạng trên bị bỏ qua, chẳng hạn "Áp dụng điểm b, điểm s khoản 1 Điều 51", "Áp dụng khoản 1, khoản 2 Điều 249", "Áp dụng điểm c khoản 2, khoản 5 Điều 249" hoặc "Căn cứ vào các Điều 106". Khi đó script so với một trích dẫn khớp khác tìm được theo thứ tự trên, hoặc không so gì nếu không có, nên bản nháp có thể được tạo dù trích dẫn bị bỏ qua chưa được đối chiếu. Ngoài ra, nếu trích dẫn được lấy không ghi khoản (dạng "Áp dụng Điều ..."), script không so nó với phần nhận định, và cũng không xét tiếp trích dẫn có ghi khoản đứng sau. Quy tắc cũng không phân biệt bộ luật được trích, nên một trích dẫn luật tố tụng đứng đầu có thể khiến bản án bị bỏ qua. Người đối chiếu vẫn cần kiểm tra điều khoản của từng bản nháp.

Đoạn tình tiết được cắt trước phần quyết định, tiêu đề nhận định hoặc dấu hiệu mở đầu giai đoạn truy tố mà quy tắc nhận ra: nhắc đến đại diện viện kiểm sát hay kiểm sát viên, hoặc "tại cáo trạng", "tại bản cáo trạng", "cáo trạng số", "bản cáo trạng số" ở đầu dòng hay đầu câu. Do ranh giới đầu dòng tính cả những dòng bị ngắt giữa câu, đoạn tình tiết có thể bị cắt giữa chừng. Nếu đoạn sau khi cắt vẫn chứa mẫu câu về kết quả xét xử thì bản án không tạo bản nháp. Mẫu câu này vẫn khớp khi trong một từ có một khoảng trắng thừa do trích xuất văn bản (chẳng hạn "ph ạt tù" hoặc "x ử phạt").

Đoạn còn lại được che tên bị cáo, tên tòa, tên tỉnh, địa danh và biển số. Địa danh theo sau một từ chỉ địa điểm (đơn vị hành chính, đường, chợ, trường, cơ quan và các từ tương tự trong `src.sentencing_facts`) được che khi là số, chữ cái viết hoa hoặc chuỗi từ viết hoa. Từ chỉ địa điểm, "số" và các từ trong tên được phép cách nhau bởi một lần xuống dòng; một dòng trống kết thúc tên. Riêng ngay sau "H." và "Q.", quy tắc không đọc sang dòng kế tiếp, vì hai dạng này ở cuối dòng thường là chữ viết tắt tên người kết thúc câu; tên huyện hoặc quận xuống dòng ngay sau chúng vì thế không được che. "Cáo trạng" và "Kết luận" đứng ngay sau từ chỉ địa điểm (thường là "bản") được giữ lại vì đó là tên văn bản. Sau cụm chỉ địa chỉ, nơi cư trú, hoặc sau "tại", "thuộc", "trên địa bàn" kèm đơn vị hành chính, phần còn lại của câu trên cùng dòng được che. Từ chỉ địa điểm vẫn khớp khi bên trong có khoảng trắng thừa, trừ các dạng viết tắt "TP", "Q." và "H.". Biển số được che khi đứng sau "BKS", "biển số" hoặc "biển kiểm soát"; khi series và số cách nhau bằng khoảng trắng, dấu gạch hoặc dấu chấm và đủ 4–5 chữ số; khi hai chữ số, một hoặc hai chữ cái hoa (kể cả Đ) viết liền với 4–6 chữ số (hoặc 3–4 chữ số, dấu chấm và 2 chữ số) và không kề dấu gạch chéo; và khi dạng có gạch nối, kể cả số ngắn hoặc bị che một phần bằng "x", "*" hay "…", đứng trong vòng 60 ký tự sau từ chỉ xe hoặc biển số. Chuỗi gồm hai chữ số, hai chữ cái, khoảng trắng và một năm (chẳng hạn "12 HS 2019") được xem là số hồ sơ và giữ lại.

Địa phương được giữ theo tên lúc ban hành và tên theo địa giới năm 2025. Kết quả kiểm kê theo năm giải được 140.167/225.511 bản án với quy tắc thận trọng. Thêm 9.190 bản cần ngày chính xác để xử lý giao thời. Các tên tòa huyện không kèm tỉnh có thể được bổ sung qua CSV `--court-aliases` với các cột `court,province_at_issue,valid_from,valid_to,source`. Nguồn địa giới và tổ chức tòa gồm [Nghị quyết 202/2025/QH15](https://congbao.cdnchinhphu.vn/CongBaoCP/VanBan/2025/6/45050/56708-1-2025773-774202-2025-qh15.pdf), [Nghị quyết 81/2025/UBTVQH15](https://vanban.chinhphu.vn/?docid=214391&pageid=27160) và [Nghị quyết 175/2024/QH15](https://vanban.chinhphu.vn/?classid=0&docid=211916&pageid=27160) về thành phố Huế.

## Kiểm kê toàn bộ bản phát hành

Trên 225.511 bản án có ngày ban hành trong phạm vi, bộ trích xuất nhận diện được phần quyết định ở 218.637 bản và đề xuất 156.988 mức tù trong 132.269 bản án. Đây là số ứng viên, gồm cả bản sao trùng toàn văn nếu nguồn cấp mã định danh khác nhau. Kiểm tra SHA-256 cho thấy có 4.462 dòng trùng toàn văn. Bước chuẩn bị dữ liệu mô hình phát hiện ngay nếu hai bản sao có cùng toàn văn được duyệt dưới hai mã bản án.

Với ngày ban hành chính xác, quy tắc tỉnh ánh xạ được 149.304/225.511 bản án và 89.420/132.269 bản án có ứng viên mức tù. Đây là tỷ lệ bao phủ của quy tắc; bỏ sót và nhầm định danh cần được định lượng trong mẫu kiểm toán trước khi dùng để so sánh tỉnh.

Lượt tạo bản nháp trên toàn bộ dữ liệu với quy tắc hiện tại tạo 13.330 bản nháp, có đại diện từ 34 địa phương theo địa giới năm 2025. Trong số này 10.634 bản nháp chưa xác định được năm của bộ luật, nên phải được xác định năm trước khi duyệt. Trong chuỗi lọc tuần tự, 111.562 bản án có số ứng viên khác một, 36.709 bản chưa xác định được tỉnh, 62.553 bản chưa ghép được tội danh với điều khoản (gồm cả trường hợp bỏ qua do điều khoản mâu thuẫn) và 1.357 bản chưa lấy được đoạn tình tiết theo quy tắc. Mỗi bản án bị loại được đếm ở bước đầu tiên gặp lỗi. Số liệu lấy từ `data/sentencing/drafts-closeout.jsonl` và `data/sentencing/prefill-closeout-summary.json`.

Rà soát tự động trên trường `text` của 13.330 bản nháp này cho kết quả sau. Mỗi số là số bản nháp có ít nhất một chỗ khớp. Phạm vi của từng phép dò được nêu sau bảng.

| Dấu hiệu kiểm tra | Số bản nháp |
|---|---:|
| Khớp `_STANDALONE_PLATE` | 0 |
| Khớp `_CITY_ALIAS` | 0 |
| Khớp `_PROSECUTION` | 0 |
| Khớp `_OUTCOME` | 0 |
| Có "cáo trạng" | 1.026 |
| Trong đó đoạn cũng có "truy tố" hoặc "đề nghị" ở vị trí bất kỳ | 915 |
| Có "cáo trạng số" | 541 |
| Có "truy tố" | 1.760 |
| Từ chỉ đơn vị hành chính, một lần xuống dòng, rồi tên hoặc số | 0 |
| Từ chỉ địa điểm bất kỳ trong danh sách, một lần xuống dòng, rồi tên hoặc số | 0 |
| Từ chỉ địa điểm, ít nhất một dòng trống, rồi tên hoặc số | 0 |
| "H." hoặc "Q.", một lần xuống dòng, rồi tên hoặc số | 425 |
| "[ĐỊA DANH]", một lần xuống dòng, rồi từ viết hoa | 301 |
| "quận" hoặc "qu ận", khoảng trắng, rồi số | 0 |
| Từ chỉ địa điểm có khoảng trắng thừa bên trong, rồi tên hoặc số | 2 |
| Chuỗi giống biển số viết liền | 0 |
| Chuỗi giống biển số nối bằng gạch, đứng sau từ chỉ xe | 1 |
| Chuỗi giống biển số theo mẫu rộng, đứng sau từ chỉ xe | 43 |
| Chuỗi giống biển số theo mẫu rộng, không chỗ nào đứng sau từ chỉ xe | 96 |
| "phạt tù" có khoảng trắng thừa | 0 |
| "xử phạt" có khoảng trắng thừa | 0 |
| Cụm kết quả xét xử khác trong danh sách dò có khoảng trắng thừa | 0 |

**Bốn dòng đầu.** Các mẫu này lấy từ `src.sentencing_facts` và cũng là mẫu pipeline dùng để che, cắt hoặc loại đoạn. Vì vậy bốn số 0 chỉ xác nhận bước lọc đã được áp dụng, không cho biết còn rò rỉ ở dạng khác hay không. `_STANDALONE_PLATE` chỉ bắt biển số có dấu phân cách giữa series và phần số, đủ 4–5 chữ số. `_CITY_ALIAS` chỉ bắt các cách viết "Hồ Chí Minh", "HCM" và "Sài Gòn". `_PROSECUTION` chỉ bắt các dấu hiệu cắt đoạn nêu ở mục trên. `_OUTCOME` chỉ bắt một danh sách cụm về kết quả xét xử.

**Ngôn ngữ truy tố.** Bốn dòng này tìm đúng các cụm đã nêu, không phân biệt hoa thường và tính cả khi cụm bị ngắt dòng. Chúng không bắt cách diễn đạt khác hoặc từ có khoảng trắng thừa, và không phân biệt câu của giai đoạn truy tố với câu khác. Các số cho thấy ngôn ngữ này vẫn còn trong bản nháp. Chẳng hạn, "cáo trạng số" chỉ là ranh giới cắt khi cụm này, kể cả khi có "bản", "tại" hoặc "tại bản" đứng trước, nằm ở đầu dòng hay sau dấu `.`, `!`, `?`, `;`; ở vị trí khác nó được giữ lại.

**Địa danh xuống dòng.** "Tên hoặc số" là chữ số hoặc một từ bắt đầu bằng chữ hoa, có thể có "số" đứng trước; các phép dò địa danh bỏ qua "Cáo trạng" và "Kết luận". Dòng đơn vị hành chính dò "tỉnh", "thành phố", "thị xã", "phường", "xã", "thị trấn", "quận", "huyện", "thôn", "xóm" và "ấp". Dòng "địa điểm bất kỳ" và dòng "dòng trống" dò danh sách từ chỉ địa điểm của `src.sentencing_facts` cùng "TP", không gồm "H." và "Q.". Ba dòng này chỉ tính chỗ ngắt ngay sau từ chỉ địa điểm viết đúng chính tả. Chúng không bắt tên viết thường, từ chỉ địa điểm ngoài danh sách, địa danh đứng một mình, hoặc chỗ ngắt giữa các từ trong tên. Dòng "H." và "Q." đếm phần pipeline cố ý giữ lại; phép dò không phân biệt chữ viết tắt tên người với tên huyện hoặc quận. Dòng "[ĐỊA DANH]" là phép dò gián tiếp cho phần tên còn lại sau chỗ đã che; nó cũng tính đầu câu mới không có dấu chấm phía trước.

**Địa danh có khoảng trắng thừa.** Dòng "quận" chỉ cho phép tối đa một khoảng trắng sau "q" và sau "u", và tính cả dạng viết đúng còn sót. Dòng "từ chỉ địa điểm" dò cùng danh sách trên, không gồm các dạng viết tắt "TP", "Q." và "H.", cho phép tối đa ba ký tự trắng giữa hai chữ cái trong một từ, và bỏ dạng viết đúng. Nó không bắt khoảng trắng thừa trong chính tên địa danh.

**Biển số.** Dòng "viết liền" dò hai chữ số, một hoặc hai chữ cái hoa (kể cả Đ), rồi 4–6 chữ số, hoặc 3–4 chữ số, dấu chấm và 2 chữ số. Dòng "nối bằng gạch" dò dạng không có khoảng trắng: hai chữ số, một hoặc hai chữ cái hoa, tối đa một chữ số, dấu gạch, rồi 3–6 chữ số. Mẫu rộng cho phép khoảng trắng, gạch hoặc chấm, chữ thường, và phần số bắt đầu bằng ba chữ số hoặc bị che bằng "x", "*" hay "…"; nó bỏ chuỗi đứng sau dấu gạch chéo. "Sau từ chỉ xe" nghĩa là "xe", "biển", "BKS" hoặc "BS" nằm trong 60 ký tự đứng trước. Mẫu rộng cũng khớp mã không phải biển số. Cả ba mẫu không bắt biển số chỉ có phần số, hoặc series viết cách nhau.

**Kết quả xét xử có khoảng trắng thừa.** Phép dò gồm "xử phạt", "tuyên phạt", "tuyên án", "phạt tù", "năm tù", "tháng tù", "ngày tù", "tù chung thân", "tử hình", "án treo", "mức án", "hình phạt chung", "thời gian chấp hành" và "thời gian thử thách", cho phép tối đa ba ký tự trắng giữa hai chữ cái trong một từ và bỏ dạng viết đúng. Nó không bắt ký tự lỗi hoặc cách diễn đạt khác.

Những dòng bằng 0 về địa danh, biển số và kết quả xét xử dò các dạng mà quy tắc hiện che hoặc loại, nên chủ yếu xác nhận quy tắc đã được áp dụng, không cho biết còn dạng rò rỉ khác hay không. Các chỗ khớp được đếm bằng máy và chưa đối chiếu từng đoạn. Việc che qua dòng cũng có thể che nhầm, chẳng hạn từ viết hoa mở đầu dòng sau một địa danh không có dấu chấm. Cần loại phần còn sót trước khi dùng văn bản để huấn luyện.

Ba đoạn dưới đây là kết quả đối chiếu thủ công trên các bản nháp trong `data/sentencing/drafts.jsonl` (12.023 dòng, tạo bằng mã ở commit `a81458a`). Chúng chưa được đo lại trên `drafts-closeout.jsonl`.

Trong mẫu đối chiếu 20 bản nháp từ cả chín năm, ngày ban hành, tỉnh tại thời điểm xét xử và tỉnh theo địa giới năm 2025 khớp với bản gốc ở cả 20. Mẫu chỉ lấy từ những bản nháp đã ánh xạ được tỉnh. Tất cả 20 đoạn tình tiết ban đầu vẫn chứa dấu hiệu địa lý cấp dưới tỉnh hoặc thông tin địa chỉ khác. Mười đoạn có tham chiếu giống biển số xe. Không phát hiện câu tuyên hoặc đề nghị mức án theo các mẫu câu được kiểm tra.

Trong cùng mẫu 20 bản nháp, đối chiếu với bản gốc xác nhận đúng bị cáo, thời hạn tù và tội danh ở 20/20. Có 19/20 bản nháp được xác nhận về điều và khoản. Một bản gốc ghi điều khoản khác nhau giữa phần nhận định và phần quyết định. Trong 9 bản có năm bộ luật ghi rõ tại đoạn áp dụng liên quan, bản nháp giữ được năm ở 5 bản.

Sau một lượt làm mờ địa chỉ, địa danh đã biết và biển số, bộ rà soát theo mẫu câu không còn gắn cờ địa lý ở 20 đoạn ban đầu hoặc 20 đoạn khác chưa dùng để sửa quy tắc. Một đoạn trong mẫu thứ hai vẫn có ngôn ngữ của giai đoạn truy tố, không kèm mức tù bằng số. Đánh giá theo mẫu câu có thể bỏ sót địa danh hoặc dấu hiệu gián tiếp. Các bản nháp vẫn cần đối chiếu trước khi dùng cho nghiên cứu.
