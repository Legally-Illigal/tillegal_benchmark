# Các báo cáo qua các lần triển khai

Thư mục này giữ nguyên 23 file trong reports trên máy chạy, gồm báo cáo lịch sử,
đối chiếu nguồn, gợi ý duyệt và các lần sửa scorer. Không phải tất cả đều là kết quả cuối.

- Kết quả online mới nhất (23/11/2026): [report.official.md](../results/reranking-20261123-161539/report.official.md).
- Lượt 20/11 đã chấm lại sau sửa phạm vi nguồn: `reranking-20261120-221804.source-scoped.official.md` và `.json`.
- Các bản `paired-audit`, `fixed-benchmark`, `per-metric-v2`, `reviewed`, `baseline`:
  lưu lịch sử trước sửa phạm vi nguồn; có thể chỉ chấm tập con hoặc còn UNKNOWN.
  Không dùng các điểm tập con này thay cho kết quả đủ 30 câu của lượt cuối.
- `alignment.baseline-01.json`, `source-identity.json`, `TL-17-01.review.json`:
  tài liệu đối chiếu/gợi ý duyệt, không phải bảng chất lượng cuối cùng.

File được giữ nguyên để truy vết. Tên `reviewed` không đồng nghĩa mọi chỉ tiêu đều đủ
điều kiện chấm chính thức. Các file có nội dung chunk và nguồn pilot, không chứa model
hoặc toàn bộ snapshot database.
