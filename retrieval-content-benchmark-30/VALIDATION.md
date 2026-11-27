# Kiểm tra và trạng thái bàn giao

Ngày 16/11/2026, Asia/Saigon. Code retrieval pin commit 9a990378dd53ee7affe023eb5a24e2984b3f2bc4.

## Đã kiểm tra

- 21 tests trong test_content.py: UUID invariance, một chunk đủ, hai chunk hợp span mới đủ,
  thiếu ngoại lệ, nguồn/version khác, đoạn lặp, validated block bounds, overlap, breadcrumb,
  Markdown/whitespace/NFC/raw trace, fuzzy/OCR không được chấp nhận, OR/AND/đa nguồn,
  FAILED/NO_MATCH/UNKNOWN, rank mơ hồ sớm, approval digest, ambiguity resolution không dùng UUID,
  run import thật, official gate và runner 1 preload + 3 warmup + 90 measured requests không có gold input.
- Ruff check và format theo project/pyproject.toml cho bốn file code mới: PASS.
- Demo offline chạy và tự assert phần thiếu chưa đạt, hai chunk đủ đạt. Có nhãn
  SYNTHETIC_DEMO_NOT_RETRIEVAL_EXPERIMENT, tách riêng demo/output.synthetic.json.
- Import baseline-01 thật: validate 30 record/mode, snapshot hash/content, input query/filter/rank.
  Báo cáo PROVISIONAL_CONTENT_SPAN_PILOT_DEV; 0 câu được chấm vì chưa duyệt source-span gold.
- 40/41 gold exact unique; 1 ambiguous là TL-9-08-9-1-a tại [13323,13396) hoặc [20127,20200).
- Cả 3 parsed-source Markdown hash khớp nguồn pilot. Raw PDF hash khác Markdown hash là khác loại
  representation, chưa phải chứng cứ khác nội dung/phiên bản. Không xác minh pháp lý hiện hành.
- 466 chunk của ba nguồn pilot exact align được; 3523 chunk khác registry nguồn còn UNKNOWN.
- TL-17-01 gold span [2043,2256), source pilot-17; candidate thật UUID f2b7c118-32b2-47b0-b1df-d8d21f392d4d.
  UUID chỉ để truy vết; dataset mới không chứa UUID đó trong điều kiện chấm.
- Run cũ: BM25 30 OK/0 FAILED; Dense 16 OK/14 FAILED; Hybrid 15 OK/15 FAILED.
  MODEL_BUSY giữ nguyên trong bản import; không sửa hoặc chấm lỗi thành rỗng.

## Chưa thực hiện / giới hạn

- Chưa chạy online runner mới với model/DB thật; đã kiểm tra orchestration bằng mock ngoài service boundary.
  Chưa khẳng định lỗi warmup được giải quyết trên môi trường thật, chỉ đã sửa vòng đời tải model/preflight.
- Model preload ngoài deadline dùng private methods của branch đã pin; cần kiểm tra lại khi đổi contract.
- Gold chưa duyệt; không có điểm chất lượng official. Không tự chuyển xác nhận theo UUID cũ sang full approval mới.
- Không có manual fuzzy chunk-alignment override; mơ hồ giữ UNKNOWN. Chưa khai thác hết table/context block_spans.
- Không đo token thật, không chấm cùng token budget, không dùng LLM judge, không có precision/nDCG chính thức.
- Snapshot REST pre/post không chứng minh DB bất biến tuyệt đối; chưa tạo DB clone hay khóa ghi.

## Bảo toàn

Repo, pilot và bộ benchmark cũ chỉ đọc. Bản sao source retrieval từ Git archive; legacy_support.py nguyên
byte của bench.py cũ. Bản import lưu đầy đủ response/snapshot/manifest, không viết vào folder run cũ.
input-hashes.json ghi hashes input; delivery-hashes.json ghi hashes code/dataset/docs mới.
