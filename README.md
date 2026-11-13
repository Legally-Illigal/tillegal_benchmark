# TilLegal • benchmark parser/chunker offline

Bản pilot sử dụng phần thân DOCX. Mỗi tài liệu chạy hai subprocess độc lập, import trực tiếp code của checkout. A dùng model Pydantic gốc (module import supabase nhưng không kết nối). B dùng build_document và parse_document nguyên bản. Không gọi embedding.

## Cài đặt độc lập bằng PowerShell

Chỉ cần Python 3.12, Git và Internet cho lần cài đầu. Mã A/B được tải đúng commit vào vendor/tillegal-a và vendor/tillegal-b; tokenizer nằm ở vendor/e5-tokenizer.json. Sau cài đặt có thể chạy offline.

```powershell
Set-Location 'D:\Trang\TilLegal (Legal AI)\tillegal-chunking-benchmark'
py -3.12 -m venv .venv
$py='.\.venv\Scripts\python.exe'
& $py -m pip install -r requirements.txt
# Xóa cấu hình tùy chọn từ các lần chạy cũ trong phiên shell này
Remove-Item Env:BENCH_A,Env:BENCH_B,Env:BENCH_CHECKOUTS,Env:BENCH_TOKENIZER,Env:BENCH_REPORT_PYTHON -ErrorAction SilentlyContinue
$env:PYTHONUTF8='1'
& $py setup_sources.py
& $py bench.py doctor
& $py -m unittest -v
$r="runs/pilot-$(Get-Date -Format yyyyMMdd-HHmmss)"
& $py bench.py pilot --count 6 --run $r
```

BENCH_DATA có thể trỏ corpus ở vị trí khác. BENCH_A/B là override checkout tùy chọn. BENCH_TOKENIZER là override tokenizer tùy chọn. Mặc định mọi code và tokenizer đều nằm trong project. PDF dùng Arial của Windows. Run mới lưu đường dẫn vendor thực tế. Run pilot-1011 cũ giữ nguyên manifest lịch sử dùng checkout ổ C:.

Lượt tham chiếu A 78708bfb302b9e5db207360341599929a233913e, B adcc686481bad28db9ac3d98885fdcb3080909dd. setup_sources.py từ chối checkout đã tồn tại khác commit hoặc dirty, giữ nguyên để người dùng kiểm tra.

## Tách các stage

```powershell
$r="runs/smoke-$(Get-Date -Format yyyyMMdd-HHmmss)"
& $py bench.py inventory --run $r
& $py bench.py prepare --run $r --count 1
& $py bench.py run --run $r --method A
& $py bench.py run --run $r --method B
& $py bench.py evaluate --run $r
& $py bench.py report --run $r
```

report tạo evaluation mới bao gồm PDF, HTML, SVG độc lập và CSV. Nguồn biên soạn là publish.py. Tái tạo riêng PDF từ bộ CSV đã lưu bằng `& $py publish.py $r $thuMucEvaluation` (ghi lại PDF/HTML/SVG trong thư mục đó). Kết quả mẫu nằm ở runs/pilot-1011. Chọn evaluation mới nhất theo tên.

## Duyệt dữ liệu

inventory.json gom đúng hash byte. archives.json ghi từng member và khớp với tệp ngoài. Khi member chỉ có trong ZIP cần duyệt riêng. Folder là ứng viên family; hai hash khác nhau có thể là bản sao khác định dạng, phiên bản sửa đổi hoặc thành phần ban hành kèm. Chưa có số văn bản pháp lý duy nhất đã duyệt. Không tách tập kiểm tra chính thức trước khi khóa family. Lịch pilot chỉ lấy DOCX, chia tầng dung lượng, chọn seed 1011, một thư mục mỗi lần. DOC/PDF/Markdown/HTML hiện chỉ kiểm kê. Có thể kiểm tra từng đường dẫn trong manifest; các định dạng ngoài khung DOCX không thuộc mẫu số pilot.

map.json có vị trí mỗi đoạn/ô trong body OOXML, canonical, A và B. Đối chiếu tài liệu gốc để kiểm tra bảng gộp, numbering tự động, header/footer, trường và hình ảnh. Tiêu đề gửi cho parser lấy dòng đầu có chữ, là đại diện kỹ thuật, cần người xác nhận. Dấu phân cách bảng ở input A/B có thể khác. Kiểm tra phần thân, heading, quy định kèm, phụ lục và chữ ký. Không suy diễn thay đổi hiệu lực pháp luật từ khác biệt định dạng.

## Gold và nhãn

1. Đọc canonical và đối chiếu file gốc trước khi xem native. Mỗi dòng JSONL là một đơn vị. Chọn ID duy nhất trong tài liệu, ghi component riêng cho văn bản chính và từng phụ lục. Sao chép document_id, version_id (= document_version_id) và canonical_hash (= canonical_text_hash) từ scheduled.json. Thêm reviewer_id và trạng thái draft, disputed hoặc approved. Hai người ghi file riêng; đối soát bất đồng rồi nhập bản thống nhất. Lưu cả bản bất đồng.
2. Dùng mẫu dưới đây, thay mọi placeholder. source_spans là danh sách [đầu,cuối) theo Unicode code point; quotes phải khớp từng đoạn chính xác. Không dùng offset UTF-16 của JavaScript.
3. kind nhận article, clause, point, heading, lead_list, subject_duty, rule_condition, rule_exception, scope_heading. parent_unit_id là ID cha hoặc null. required_context_ids là danh sách đơn vị cần đọc cùng. legal_address là danh sách nhãn từ trên xuống trong component.
4. Duyệt từng nhóm như một mẫu. Với nhiều chunk, nhãn 1 nếu có một chunk đủ; 2 nếu chunk thiếu nhưng liên kết native xác định đúng target và nội dung cần đọc; 3 nếu không có cách xác định. Tra cây và block liên quan để kiểm tra đích. Không chạy retrieval. Tách blind_key.json khỏi người chấm. Dấu hiệu văn phong/breadcrumb có thể làm lộ phương pháp.

```json
{"unit_id":"main-art1","document_id":"<id>","version_id":"<hash raw>","canonical_hash":"<hash canonical>","component_id":"main","kind":"article","source_spans":[[0,6]],"quotes":["Điều 1"],"legal_address":["Điều 1"],"parent_unit_id":null,"required_context_ids":[],"reviewer_id":"<người duyệt>","status":"draft"}
```

```powershell
$r='runs/pilot-1011'
& $py bench.py show --run $r --document src-77ae89fe91be94d3 --start 0 --end 400
& $py bench.py validate-gold --run $r --file .\gold.jsonl
& $py bench.py import-gold --run $r --file .\gold.jsonl
& $py bench.py export-review --run $r
$e=(Get-ChildItem $r -Directory -Filter evaluation-* | Sort-Object Name | Select-Object -Last 1).FullName
# Điền manual_review.csv và audit.csv trước khi nhập
& $py bench.py import-review --run $r --file "$e/manual_review.csv"
& $py bench.py import-audit --run $r --file "$e/audit.csv"
& $py bench.py report --run $r
```

audit.csv dùng verdict 1/0 (đúng/sai với metadata và cấu trúc, có hại/không có hại với ranh giới); NA khi không áp dụng, ghi người duyệt và approved. Với đơn vị không nhận diện, ghi 0 cho nhận diện và địa chỉ, không bỏ dòng. Kiểm tra cả scope, label và cha trong native. Metadata chỉ kiểm chứng giá trị được cung cấp; bỏ NA khi tính accuracy. Completeness tự động dùng schema tối thiểu gồm node, block và khoảng block hợp lệ; không chấm các ID kỹ thuật. Ngữ cảnh/harmful boundary chỉ tính trên mục đã duyệt. Dữ liệu synthetic chỉ có trong test_bench.py.

## Diễn giải và giới hạn

Coverage loại tất cả whitespace khỏi mẫu số; dùng hợp vị trí payload. Chỉ xác nhận khớp duy nhất trong phần canonical ứng với locator block và đúng thứ tự. Nếu mơ hồ, ghi alignment_issues.jsonl. Khoảng trống, khác markup, lặp ngoài chủ đích hay đổi nội dung cần duyệt; chưa có bộ phân loại tự động tin cậy cho các dạng đó. Native và common lưu tách. B có offset mảnh trong text block; source_locator vẫn ở cấp block. Intact là cận dưới theo span xác minh. Macro cost là trung bình theo tài liệu; P95 theo tài liệu là nearest-rank. Hiện chưa có phân tầng intact theo ngân sách và số mảnh tối thiểu, chưa có kiểm định thống kê. CSV có đầy đủ hơn PDF tóm tắt. Tỷ lệ không có mẫu là trống. Đọc errors.jsonl để biết stage bị lỗi.

## Mở rộng sau pilot

Khi crawl-data có luồng truy vấn hoàn chỉnh, cố định corpus, embedding, retriever và ngân sách, đo evidence recall, đủ bộ căn cứ và chi phí. Khi Judge/Summary hoàn thiện, dùng gold độc lập đánh giá đủ/thiếu evidence, false sufficient, độ đúng/đủ và citation. Kết quả hiện tại chưa chứng minh hiệu quả ở hai tầng này.


## Pilot mở rộng 20 nguồn
Xem DATA_SOURCES_20.md hoặc data_source_mapping_20.csv ngay trong thư mục project để biết từng nguồn ứng với đường dẫn nào trong DATA CRAWL 10.11.
Run dùng kết quả: runs/pilot-20-ready. Sáu nguồn đầu được giữ từ pilot-1011, thêm 14 DOCX với seed 1011 và tránh lặp nhóm thư mục đề xuất. Run pilot-20 lưu lần lỗi import A do thiếu psycopg; dependency đã được bổ sung trong requirements.txt và chạy lại ở run mới. Quan hệ pháp lý của các nguồn vẫn chờ duyệt.
Lệnh tái lập với tên run mới:
python extend_pilot.py --previous runs/pilot-1011 --run runs/pilot-20-new --total 20
python bench.py evaluate --run runs/pilot-20-new

### Đợt duyệt theo số thư mục crawl
Tên evaluation-N dùng số thư mục gốc trong DATA CRAWL 10.11 (cột crawl_folder của data_source_mapping_20.csv). Đợt duyệt nguồn số 02, thư mục crawl 17: [evaluation-17](runs/pilot-20-ready/evaluation-17/), [báo cáo](runs/pilot-20-ready/evaluation-17/evaluation-17.pdf). Đây là lối vào cùng thư mục evaluation-20261113T155053231811Z chứa hai phiếu đã chấm. Thống kê tự động vẫn bao gồm cả 20 nguồn pilot.

## Kết quả đi kèm bản Git
Báo cáo pilot 20 nguồn nằm trong benchmark_report_20.pdf. Các bảng metric, biểu đồ và báo cáo được lưu trong results/. Báo cáo chuyên đề cùng gold và phán định đã nhập cho Điểm a nằm trong [evaluation-17](results/pilot-20-ready/evaluation-17/). Các đường dẫn runs/ trong hướng dẫn thao tác là thư mục sinh khi chạy trên máy có corpus. DATA_SOURCES_20.md và CSV ánh xạ mô tả vị trí trên máy chạy tham chiếu. Dùng setup_sources.py để dựng lại vendor.
