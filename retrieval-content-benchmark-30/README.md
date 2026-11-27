# Benchmark retrieval theo nội dung và vị trí nguồn

Gói mới: `D:\Trang\TilLegal (Legal AI)\retrieval-content-benchmark-30`.
Không sửa repo, pilot gốc hoặc `retrieval-benchmark` cũ. Ngày lập 16/11/2026, Asia/Saigon.

## Trạng thái dữ liệu thực

- 30 câu, **41 nhóm căn cứ**, tất cả `pilot_dev`, ngày giả lập `2026-12-18`.
- Gold mới có 40 đoạn exact tại một vị trí; 1 đoạn có 2 vị trí (TL-9-08, group TL-9-08-9-1-a).
- Dataset mới chưa tự chuyển dấu duyệt từ gold theo UUID: **0/41 group approved**.
  Xác nhận nội dung TL-17-01 trước đây được ghi trong báo cáo nguồn gốc, không tự coi là duyệt toàn bộ schema mới.
- Có bản sao run thật cũ `imports/baseline-01`, không phải chạy mới: BM25 30 OK, Dense 16 OK/14 FAILED,
  Hybrid 15 OK/15 FAILED. Các FAILED là MODEL_BUSY; warmup Dense cũ timeout encoding.
- Không có điểm chất lượng chính thức. Reports mặc định có n=0 khi gold chưa duyệt; mean=null.

## File và luồng thực hiện

1. `pilot_original/`: sao chép nguyên dataset và nguồn; không sửa.
2. `sources/{17,44,9}.json`: raw Markdown, canonical text, raw_sha256/normalized_sha256,
   raw_map ánh xạ từng ký tự canonical về khoảng ký tự raw, provenance nguồn.
3. `dataset.json`: câu hỏi + group + alternatives OR + segments AND. Mỗi segment có text nguyên văn,
   nguồn/hash, locator, span [start,end), trạng thái exact/ambiguous và review. **Không có gold chunk UUID.**
4. `content_core.py`: chuẩn hóa, bind phiên bản nguồn, alignment, hợp span, xác định group và metric.
5. `content_bench.py`: check / align / review / set-span / approve / run / export / score.
6. `legacy_support.py`: bản sao không sửa `bench.py` cũ. Chỉ tái sử dụng client, export/verify snapshot,
   config, audit index/filter, validate_run, percentile và redaction. **Không gọi scorer theo ID cũ.**
7. `project/`: code feature ở commit `9a990378dd53ee7affe023eb5a24e2984b3f2bc4`, trích Git archive.
   Remote-tracking ref đã kiểm tra lại, chưa fetch mạng. Retrieval dùng service/contract của bản này.
8. `reports/`: alignment, nguồn, review ứng viên và báo cáo thử trên run thật đã import.
9. `demo/`: kết quả giả lập được gắn nhãn riêng; không nhập vào dataset hoặc kết quả thực nghiệm.

## Chạy offline ngay

```powershell
Set-Location 'D:\Trang\TilLegal (Legal AI)\retrieval-content-benchmark-30'
$py = 'D:\Trang\TilLegal (Legal AI)\tillegal-ai\.venv\Scripts\python.exe'

& $py content_bench.py check
& $py -m pytest test_content.py -q
& $py demo_offline.py

& $py content_bench.py align `
  --snapshot imports\baseline-01\snapshot.before.json `
  --out reports\alignment.baseline-01.json

& $py content_bench.py score --run-dir imports\baseline-01 `
  --out reports\baseline-01.provisional.json
```

`score --run-dir` là chế độ đọc kết quả export offline; không kết nối DB. Folder cần có manifest.json,
snapshot.before.json, snapshot.after.json nếu complete, bm25.jsonl/dense.jsonl/hybrid.jsonl theo contract
runner. Có thể trỏ thẳng một run mới hoặc một bản export ở nơi khác. Input thiếu câu, duplicate/rank sai,
query/filter lệch, evidence khác snapshot bị từ chối. Không tự đoán cấu trúc log không có contract.

## Duyệt thử TL-17-01

```powershell
& $py content_bench.py review `
  --snapshot imports\baseline-01\snapshot.before.json `
  --run-dir imports\baseline-01 --question-id TL-17-01 `
  --out reports\TL-17-01.review.json
```

Đọc `question`, `groups[].candidates`: có text chunk thật, nguồn, rank theo mode và alignment spans.
Gợi ý luôn là SUGGESTED_NOT_APPROVED; similarity chỉ để sắp xếp. Không tự dùng similarity/fuzzy/OCR làm đủ căn cứ.

Trong `dataset.json`, tìm question_id TL-17-01 → required_evidence_groups → group_id TL-17-01-4-1.
Rà `gold_passage`, `locator`, `alternatives[].segments[]`: text, source_key, source hashes, span.
Đọc `sources/17.json` để đối chiếu raw và text; offsets thuộc trường text canonical.
Đoạn này có span exact duy nhất; nếu nội dung đúng thì không cần nhập UUID nào.

Sau khi tự đối chiếu nguồn/phần đính kèm, nội dung điều kiện/ngoại lệ và vị trí:

```powershell
& $py content_bench.py approve --question-id TL-17-01 `
  --reviewer 'Ten-nguoi-duyet' `
  --reason 'Ghi ro nguon/phien ban, Dieu 4 khoan 1, span va noi dung du can cu' `
  --confirm-reviewed
& $py content_bench.py check
& $py content_bench.py score --run-dir imports\baseline-01 `
  --out reports\baseline-01.after-review.json
```

approve ghi reviewer/reviewed_at/rationale/digest của payload căn cứ, sao lưu dataset vào reviews/.
Digest **không gắn với chunk ID hay corpus chunk snapshot**. Vì thế đổi UUID/chunking không bắt duyệt lại
gold nếu cùng bản nguồn/hash/normalization. Nếu sửa span/text/alternative/source thì approval cũ mất hiệu lực.
Đây là attestation của người chạy lệnh, không xác minh danh tính hoặc hiệu lực pháp lý tự động.

### Đoạn lặp: chọn vị trí, không chọn ID chunk

TL-9-08-9-1-a có cùng câu tại [13323,13396) và [20127,20200) trong sources/9.json.text.
Chưa tự chọn vì cùng chữ không đủ xác định locator. Mở ngữ cảnh từng vị trí:

```powershell
@'
import json
s = json.load(open('sources/9.json', encoding='utf-8'))['text']
for a,b in [(13323,13396),(20127,20200)]:
    print(a,b,repr(s[max(0,a-350):b+350]))
'@ | & $py -X utf8 -
```

Sau khi chọn đúng vị trí, dùng start/end THẬT đã duyệt; ví dụ lệnh dưới là mẫu với vị trí đầu,
**không phải lời khẳng định vị trí đầu là đúng**:

```powershell
& $py content_bench.py set-span --question-id TL-9-08 `
  --group-id TL-9-08-9-1-a --start 13323 --end 13396 `
  --reviewer 'Ten-ban' --reason 'Ghi ngữ cảnh chứng minh đúng điểm a khoản 1 Điều 9'
```

set-span yêu cầu nội dung tại vị trí đó khớp exact với segment; chỉ ghi HUMAN_VERIFIED cho alignment,
reset review về pending. Cần approve cả câu sau khi rà các group. Không auto approve fuzzy.

### Thêm phương án hợp lệ

Mỗi `alternatives` là OR; `segments` trong một alternative là AND. Mỗi đoạn có source key/hash/text/span riêng;
đa nguồn chỉ hợp lệ khi gold khai báo rõ từng source. Đừng nối chunk khác nguồn để lấp đoạn còn thiếu.
Có thể thêm alternative/segment bằng sửa dataset.json rồi check và approve lại; chưa có UI quản lý nhãn.
Giữ group gốc để truy vết pilot. Nếu sửa yêu cầu câu hỏi hoặc gold gốc, tạo version dataset mới với lý do.

## Chạy online

Cần cấu hình Supabase trong process; không tự nạp .env và không in keys. Cửa sổ PowerShell cũ có env vẫn
dùng được, chỉ đổi Set-Location sang folder mới. Nếu mở terminal mới:

```powershell
$env:SUPABASE_URL = 'https://womfcryezvntkpdxmird.supabase.co'
$env:SUPABASE_AUTO_MIGRATE = 'false'
$contentSecret = Read-Host 'Nhap service_role key' -AsSecureString
$contentCredential = [System.Net.NetworkCredential]::new('', $contentSecret)
$env:SUPABASE_SERVICE_ROLE_KEY = $contentCredential.Password

$model = 'C:\Users\THINKBOOK\.cache\huggingface\hub\models--intfloat--multilingual-e5-small\snapshots\614241f622f53c4eeff9890bdc4f31cfecc418b3'
& $py content_bench.py run --config config.json --model $model `
  --out runs\content-baseline-01
```

- top_k=20, Hybrid BM25/Dense 20 ứng viên mỗi nhánh, RRF k=60; policy EXPERIMENTAL_ONLY theo export thật.
- Không lọc nguồn đáp án; query chỉ là câu hỏi, mode, k, ngày và policy.
- Service một lần; model local được preload ngoài deadline search trước warmup, dùng lại đúng instance encoder.
  Vì branch không có public preload/injection setter, runner dùng `_get_model()` và `_query_embedder` của
  commit đã pin; không sửa thuật toán. Nếu đổi contract nhánh cần kiểm tra adapter này.
- Model preload có timing riêng; warmup ba mode lưu response/timing riêng. Warmup FAILED dừng run,
  tránh phát sinh hàng loạt MODEL_BUSY như baseline cũ. Không tự retry hoặc giả lập kết quả khi thiếu model.
- Đo latency quanh search + validation/serialization; không gồm ghi file/export. Model preload không có
  deadline riêng và có thể chậm; không có timing riêng DB/encode. SDK/service vẫn có timeout của nhánh.
- Lưu toàn bộ structured response/evidence/rank/content/hash/source/chunk UUID/warnings/fusion/error.
- Manifest ghi commit, hashes model/code, dependencies, normalization version, chunking parser versions,
  config, snapshot trước/sau. Chưa tự tạo DB clone bất biến hoặc khóa ghi DB.

Kết quả đi vào `runs/content-baseline-01`; auto tạo report provisional. Không sửa DB/source metadata.
Export dùng các read adapters hiện có. Chỉ runner retrieval mới chạy mạng khi gọi run/export.

```powershell
& $py content_bench.py export --out exports\snapshot-new.json
& $py content_bench.py align --snapshot exports\snapshot-new.json `
  --out reports\alignment-new.json
& $py content_bench.py score --run-dir runs\content-baseline-01 `
  --out reports\content-baseline-01.provisional.json

# Chỉ sau khi đủ cả 30 câu/3 mode/3 mức k đều xác định và gold đã duyệt:
& $py content_bench.py score --run-dir runs\content-baseline-01 `
  --out reports\content-baseline-01.official.json --official
```

`--official` từ chối nếu phạm vi thiếu xác minh, FAILED, unknown hoặc pre/post corpus khác.
Không tự coi phần còn lại đã được đánh giá đủ sau khi loại câu lỗi/mơ hồ.

## Chuyển sang chunking mới

Giữ dataset.json và sources/*.json; chạy pipeline chunking/index mới ở môi trường phù hợp; export snapshot
mới, chạy alignment và retrieval trên cùng cấu hình so sánh, rồi score với dataset nguồn cũ.
Không chỉnh danh sách UUID trong gold. Score tự tính alignment từ snapshot mỗi lần, không tin cache alignment cũ.
Nếu chunk body mới không exact hoặc lặp không xác định, nó vào UNKNOWN và queue review. Hiện chưa có
CLI duyệt alignment chunk fuzzy: cần cải thiện parser provenance hoặc bổ sung adapter được kiểm thử;
không được đổi UNKNOWN thành VERIFIED bằng sửa JSON report. Gold span mơ hồ có set-span như trên.

Xem `TIEU_CHI_VA_GIOI_HAN.md` để hiểu công thức, nguồn hash, tri-state và giới hạn công bằng.
