# Chạy online và đọc kết quả

## Kết quả đã chạy

Chỉ lưu lượt chạy cuối: `results/reranking-20261123-161539/` (23/11/2026). Các báo cáo lượt cũ đã được gỡ khỏi nhánh hiện tại.
Mở `report.official.md` để xem bảng; `report.official.json` để xem từng câu.
Bốn file JSONL lưu response gốc, nội dung, thứ hạng, điểm và latency.
`manifest.json` ghi cấu hình, commit, model và warmup. `artifact-hashes.json` ghi hash file.

| Phương pháp | Coverage@5 | @10 | @20 | All-required@20 | p50 |
|---|---:|---:|---:|---:|---:|
| BM25 | 67,22% | 67,22% | 72,22% | 21/30 | 1,36 s |
| Dense | 58,89% | 62,22% | 65,56% | 18/30 | 0,74 s |
| Hybrid | 67,22% | 70,56% | 70,56% | 20/30 | 2,31 s |
| Hybrid + reranker | 65,56% | 65,56% | 70,56% | 20/30 | 3,75 s |

Cùng 30 câu cho mọi cột, 30 OK mỗi phương pháp, không FAILED/NO_MATCH.
Reranker 30 APPLIED, không fallback. BM25 tốt nhất về Coverage@20;
Hybrid tốt nhất @10; Dense nhanh nhất trong lượt này. Reranker chưa cải thiện tổng thể.
TL-44-01: căn cứ hoàn chỉnh từ hạng 7 xuống 15; TL-44-05: nhóm đầu từ 5 xuống 11.
Đây là pilot_dev, không phải test độc lập hoặc xác minh hiệu lực pháp luật.

## Chuẩn bị trên máy khác

1. Clone nhánh benchmark; `project-reranking` ở commit đã ghim đã nằm sẵn trong repo.
2. Dùng Python 3.12 và cài dependencies theo project retrieval.
3. Script tự tải checkpoint lần đầu nếu đã cài `huggingface_hub`; hoặc chuẩn bị checkpoint `intfloat/multilingual-e5-small` và
   `cross-encoder/mmarco-mMiniLMv2-L12-H384-v1`; model không được lưu trên Git.
   Revision E5: `614241f622f53c4eeff9890bdc4f31cfecc418b3`.
   Revision reranker: `1427fd652930e4ba29e8149678df786c240d8825`.
4. Đặt `BENCHMARK_PYTHON` nếu lệnh `python` không trỏ tới môi trường đã cài dependencies. Có thể đặt `BENCHMARK_E5_MODEL_PATH` và `BENCHMARK_RERANK_MODEL_PATH` để dùng model đã tải.
5. Supabase phải có schema/RPC tương thích, sparse index
   `vbpl-bm25-unicode-v1` và dense index `vbpl-multilingual-e5-small-v1` READY.
   Hai index phải có cùng corpus đủ điều kiện. Script không tự ingest hoặc backfill.

## Chạy một lượt online mới

Mở PowerShell tại thư mục `retrieval-content-benchmark-30`:

```powershell
.\run_benchmark.ps1
```

Nếu bị execution policy chặn:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\run_benchmark.ps1
```

Dán service_role key khi được hỏi (nhập ẩn). Không đưa key vào Git hoặc chat.
Script dùng project Supabase đã cấu hình; kiểm tra project trước khi chạy.
Nó kiểm tra dataset/kết nối, export snapshot, tải model cục bộ, warmup,
chạy BM25/Dense/Hybrid/Hybrid+reranker trực tiếp với Supabase và chấm.
Snapshot/model startup có thể mất vài phút và chưa có log tiến độ chi tiết.
Mỗi lượt tạo `runs/reranking-YYYYMMDD-HHMMSS`, không ghi đè lượt trước.

Cấu hình: top_k=20, BM25/Dense candidates=20/20, RRF k=60,
as_of_date giả lập 2026-12-18 và policy EXPERIMENTAL_ONLY.
Chỉ câu hỏi và filter vào retrieval; gold dùng riêng khi chấm.

## Đọc báo cáo

- `metric_results`: trạng thái/điểm riêng của từng metric, ưu tiên hơn status gộp.
- Coverage: số nhóm căn cứ đầy đủ / tổng nhóm, rồi trung bình theo câu.
- All-required: tỷ lệ câu đủ toàn bộ nhóm; Hit: tỷ lệ câu đủ ít nhất một nhóm.
- Reciprocal rank nhóm: 1/hạng prefix đầu tiên hoàn thành một nhóm; không phải chunk MRR.
- @5/@10/@20 là prefix của cùng danh sách trả về 20 chunk.
- UNKNOWN không phải 0; FAILED không phải NO_MATCH. Nếu chưa chấm đủ, không gọi điểm tập con là điểm 30 câu.
- p50/p95 đo lời gọi retrieval và xử lý contract; loại tải model, export snapshot và ghi file.
- `--official` chỉ cho phép chấm khi các điều kiện của benchmark đều đạt.

Chấm lại offline một lượt trên máy đang giữ snapshot:

```powershell
$py = 'DUONG_DAN_PYTHON_CUA_BAN'
& $py content_bench.py score --run-dir runs\TEN_LUOT_CHAY --out runs\TEN_LUOT_CHAY\report.official.json --official
```

## Giới hạn tái lập của gói kết quả trên Git

Hai snapshot database lớn không được đưa lên Git; chỉ lưu hash và kích thước trong
`artifact-hashes.json`. Vì vậy gói này đủ đọc/audit response và điểm đã xuất,
nhưng chưa đủ để chạy lại scorer độc lập: cần hai snapshot gốc ở máy chạy.
Chạy online mới sẽ lấy trạng thái database hiện tại, không đảm bảo trùng corpus lịch sử.
Hash snapshot trước/sau bằng nhau chỉ xác nhận hai lần export bằng nhau;
export REST phân trang không phải transaction snapshot nguyên tử.
## Dùng Supabase của thành viên khác

Script đọc `SUPABASE_URL` từ biến môi trường hoặc hỏi khi chạy. Có thể đặt
`BENCHMARK_EXPECTED_PROJECT_REF` để chặn nhầm project. Người chạy đặt đường dẫn
Python/model của **máy họ**:

```powershell
$env:BENCHMARK_PYTHON = 'python'
$env:BENCHMARK_E5_MODEL_PATH = 'C:\models\multilingual-e5-small'
$env:BENCHMARK_RERANK_MODEL_PATH = 'C:\models\mmarco-mMiniLMv2-L12-H384-v1'
$env:SUPABASE_URL = 'https://PROJECT_REF.supabase.co'
$env:BENCHMARK_EXPECTED_PROJECT_REF = 'PROJECT_REF'
.\run_benchmark.ps1
```

Script hỏi key ẩn nếu chưa có trong process. Đừng chia sẻ service_role key: nó có
quyền cao và bypass RLS. Mời thành viên vào Dashboard chỉ cấp quyền Dashboard,
không tự cấp credential API cho script. Muốn chạy cùng project một cách kiểm soát,
hãy chuẩn bị credential riêng có quyền đọc bảng/index và EXECUTE RPC cần thiết;
kiểm tra toàn bộ RPC không có side effect trước khi cấp. Cách đơn giản hơn cho
nhóm là tạo project benchmark riêng chứa corpus/index tương đương.

Project khác phải có cùng nguồn/phiên bản, schema/RPC, index READY, model embedding
và policy/date tương thích. Scorer từ chối kết quả nếu corpus/filter hoặc source
binding không đủ điều kiện. URL/key đúng chỉ chứng minh kết nối, không chứng minh
benchmark tương đương; so hash snapshot và manifest từng lượt.
