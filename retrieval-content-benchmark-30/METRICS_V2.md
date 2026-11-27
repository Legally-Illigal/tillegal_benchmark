# Sửa tổng hợp metric v2 - 16/11/2026

## Phát hiện

Scorer cũ cắt evidence[:k] đúng. Tuy nhiên metrics chỉ được tạo khi cả bốn chỉ số xác định;
report lấy giao câu có cả bốn chỉ số ở ba mode. Mẫu 20 câu cũ giống nhau tại @5/@10/@20 và
không thay đổi điểm, trong khi các câu có tăng mức căn cứ được xác minh ở rank 6-20 bị loại.
Vì vậy không được kết luận toàn bộ pilot có căn cứ đủ ngay top 5.

Ví dụ thật TL-44-01: đủ căn cứ được chứng minh tại rank 12 BM25, rank 7 Dense/Hybrid.
@5 Coverage chưa xác định (không phải chắc chắn 0); @20 Coverage xác định 1, dù RR còn mơ hồ.
TL-44-10 Coverage=1 ở cả ba mức nhưng RR mơ hồ. Đây là hai metric khác nhau.

## Thay đổi

- `score_question().metric_results`: từng Coverage/All-required/Hit/RR có KNOWN/UNKNOWN/FAILED,
  value và bounds riêng. RR bounds dựa rank sớm nhất có thể đủ và rank sớm nhất đã chứng minh đủ.
- `at_k[k].metric_summary`: từng metric có số known, unknown, failed, paired_count/mean và qid.
- `fixed_across_k_paired_mean`: giữ cùng tập câu qua cả ba mode và cả ba k cho metric đó.
  Khi so mức k, không so mean trên các tập câu khác nhau mà bỏ qua thay đổi mẫu.
- `full_scope_bounds`: khoảng giá trị có thể của mean trên toàn bộ 30 câu, dựa trên phần đã chứng minh.
  Đây không phải confidence interval thống kê. Không có point estimate toàn bộ nếu vẫn UNKNOWN.
  Nếu có FAILED thì full-scope bounds=null, không điền lỗi vận hành thành điểm ranking.
- Các trường `metrics` và `provisional_paired_mean` cũ được giữ để tương thích, không phải output
  ưu tiên nữa. Markdown v2 in từng metric; dùng `metric_summary` để đọc JSON v2.
- `--official` vẫn yêu cầu đủ phạm vi đã xác minh; provisional không tự chuyển thành official.

## Kết quả kiểm tra

24 tests PASS, Ruff PASS. Thêm regression chứng minh gold hoàn chỉnh tại rank 7 tạo
Coverage@5=0, @10=@20=1 trên fixture exact; Coverage/Hit biết được vẫn giữ khi RR UNKNOWN;
All-required có thể biết là 0 dù một group khác UNKNOWN.

Đã chấm lại run thật online-20261116-185149 từ file đã lưu, không gọi DB/model lại.
File mới `reports/online-20261116-185149.per-metric-v2.json` và `.md`.
Không ghi đè báo cáo cũ, không đổi dataset, source, response, index hay thuật toán retrieval.
