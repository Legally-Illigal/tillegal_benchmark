# Reranking benchmark - 17/11/2026

Repo chính đã fetch/switch sang feature/retrieval-bm25-dense-hybrid, commit
641cbbc5c89c28513f3359de00a33662e58a11a1. Checkout trước sạch, ở main.

Benchmark dùng bản archive của commit mới trong **project-reranking/**.
project/ cũ, dataset đã duyệt, nguồn, các run/report lịch sử được giữ nguyên.
Không dùng thuật toán reranking mới tự viết: gọi create_retrieval_service(rerank_config=...)
và RerankedHybridRetrievalResponse của nhánh.

## Bốn cấu hình cùng lượt chạy

- bm25, dense, hybrid: baseline nhánh mới, reranking disabled.
- hybrid_reranked: request.mode=hybrid; CE sau Hybrid. Tên variant chỉ phục vụ file/report.
- Kết quả cuối top_k=20; BM25/Dense branch budgets 20/20; RRF k=60; CE candidate_pool=20.
- Điểm @5/@10/@20 dùng thứ tự evidence/rank cuối, tuyệt đối không sort lại raw_score (vẫn là RRF).
- Với cùng tập 20 ứng viên, rerank chỉ đổi thứ tự nên mức đủ căn cứ @20 phải giữ nguyên nếu
  index và các candidate IDs thực tế giống nhau. Có thể khác ở @5/@10 và RR.
- Raw response lưu CE scores/original_rank/final_rank, timing diagnostics, truncated flags,
  APPLIED/FALLBACK/SKIPPED_EMPTY/FAILED. report modes[].reranking_counts thống kê từng trạng thái.
- FALLBACK là lấy lại RRF, KHÔNG được diễn giải như CE đã chạy thành công. Official bị chặn nếu có FALLBACK.
  Warmup reranked phải APPLIED, nếu không dừng trước measured calls.
- Khởi tạo hai service (baseline và reranked), dùng chung E5 đã preload. CE preload ngoài deadline,
  model_preload_ms và reranker_preload_ms riêng; measured latency reranked bao gồm retrieval+CE+checks.
- Mô hình input có thể bị truncation theo max_length=512; nội dung evidence lưu vẫn nguyên.
  Phải xem diagnostics.truncated, không nói model đã đọc toàn bộ chunk khi bị cắt.

## Mô hình bắt buộc

cross-encoder/mmarco-mMiniLMv2-L12-H384-v1
revision 1427fd652930e4ba29e8149678df786c240d8825.
Tại thời điểm triển khai chưa có cache mô hình này. Không suy ra một model khác cùng kích thước là tương đương.

Tải public checkpoint vào folder benchmark (lệnh có mạng; không cần gửi credentials):

```powershell
Set-Location 'D:\Trang\TilLegal (Legal AI)\retrieval-content-benchmark-30'
$py = 'D:\Trang\TilLegal (Legal AI)\tillegal-ai\.venv\Scripts\python.exe'

@'
from huggingface_hub import snapshot_download
snapshot_download(
    repo_id="cross-encoder/mmarco-mMiniLMv2-L12-H384-v1",
    revision="1427fd652930e4ba29e8149678df786c240d8825",
    local_dir="models/mmarco-mMiniLMv2-L12-H384-v1",
    allow_patterns=["*.json", "*.txt", "*.model", "*.safetensors", "pytorch_model.bin"]
)
'@ | & $py -
```

## Kết nối và chạy online

```powershell
$env:SUPABASE_URL = 'https://womfcryezvntkpdxmird.supabase.co'
$env:SUPABASE_AUTO_MIGRATE = 'false'
$rerankSecret = Read-Host 'Dan service_role key roi Enter' -AsSecureString
$rerankCredential = [System.Net.NetworkCredential]::new('', $rerankSecret)
$env:SUPABASE_SERVICE_ROLE_KEY = $rerankCredential.Password

& $py diagnose_connection.py
$model = 'C:\Users\THINKBOOK\.cache\huggingface\hub\models--intfloat--multilingual-e5-small\snapshots\614241f622f53c4eeff9890bdc4f31cfecc418b3'
$reranker = Join-Path (Get-Location) 'models\mmarco-mMiniLMv2-L12-H384-v1'
$runDir = 'runs\reranking-' + (Get-Date -Format 'yyyyMMdd-HHmmss')

& $py content_bench.py run --config config.json --model $model --rerank-model $reranker --out $runDir
if ($LASTEXITCODE -eq 0) {
    & $py content_bench.py score --run-dir $runDir --out "$runDir\report.reviewed-v2.json"
}
Write-Host "THU MUC RUN: $runDir"
```

Mặc định timeouts CE 10s và toàn reranked pipeline 40s theo nhánh. Có thể thay bằng
--rerank-timeout / --rerank-total-timeout nếu CPU cần hơn, phải ghi rõ cấu hình khi so sánh.
Runner local-only khi inference; không tự tải model. Chưa thay schema/metadata DB, không cần re-chunk
hoặc re-index chỉ để bật CE. Có thêm 30 lượt hybrid_reranked: tổng 120 measured calls + 4 warmups.

## Cách đánh giá

So hybrid với hybrid_reranked trong CÙNG run, cùng corpus và candidate budgets. Đọc reranking_counts trước,
chỉ gọi là kết quả CE khi APPLIED. So Coverage/All-required/Hit/RR ở @5/@10, kèm latency và truncation.
@20 chủ yếu làm kiểm tra bảo toàn candidate set. Không so CE mới với baseline lịch sử rồi mặc định
mọi khác biệt do CE, vì commit/thời điểm/corpus có thể khác.

Scorer vẫn source-span v2; unknown alignment và mẫu số từng metric được báo rõ. Chưa có @3,
precision/nDCG chính thức hay test độc lập. Không thay gold để làm điểm CE tốt hơn.

## Kiểm thử

214 retrieval branch tests PASS; benchmark suite kiểm tra ba và bốn variants, một preload E5,
4 warmups + 120 requests khi bật CE, query không chứa gold, fourth variant request mode đúng hybrid.
Chưa chạy CE online thật trên máy, chưa có checkpoint nên chưa có điểm reranking thực nghiệm.
Model loader/preload dùng private adapter của commit pin; cập nhật branch phải kiểm tra lại.

legacy_support.py chỉ đổi import path project → project-reranking để mọi helper dùng cùng code nhánh mới; không đổi thuật toán helper.
