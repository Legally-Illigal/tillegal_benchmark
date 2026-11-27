# Tiêu chí, nguồn chứng minh và giới hạn

## Khác biệt với benchmark theo ID

Chunk ID chỉ nối response với snapshot và để truy vết contributor/rank. Điều kiện đủ căn cứ là hợp các
**khoảng nguồn đã chứng minh** bao phủ segment gold, không phải membership ID trong gold.
Thay UUID giữ nội dung và provenance nguồn thì điểm không đổi; test có kiểm tra điều này.

## Nguồn nào, phiên bản nào?

Audit cũ chỉ so manifest Markdown với raw_file_sha256 DB nên không tìm thấy match. Snapshot thực cho thấy
raw_file_ref là origin.pdf, raw_content_sha256=null. Đây là hai representation khác nhau; không được kết luận
khác phiên bản chỉ do hash PDF khác hash Markdown.

Cả ba document_structures của DB có content_sha256 khớp SHA-256 Markdown pilot:

| Nguồn | source_document_id DB | parsed Markdown SHA-256 |
|---|---|---|
| 17 | b0b58841-01d1-4753-aeee-567b59bd9ba4 | 6ded6f4d2ca3cde02ba6a41dc575d9a017627c14039784d7a8150ab0c0b4e5f8 |
| 44 | c0885c9b-2f6a-44b9-a525-4c4a7024d987 | 9b966bf9d4af105f6600116deac0b92f059fb39b1c73f67200f5a9bbac7a361b |
| 9 | 085cf6d2-bff9-4120-85b9-d2f79c3bb2b1 | 0cbf89ffa2dbf40f53c524e58b81389a3dd4b16bcdf341ca9951aeebfb3aab00 |

Parser hiện tại trong branch `parse_legal_markdown()` ghi hash của markdown.encode('utf-8') vào structure.
DB ghi parser_version vbpl-markdown-v1; branch hiện tại vbpl-markdown-v7. Không giả định v1 có cùng mọi
chi tiết offset/chunking với v7. Dùng stored structure hash làm chứng cứ nguồn và exact body match trên
raw pilot đã hash để xác minh vị trí; không khẳng định đã khôi phục toàn bộ parser v1 hay kiểm toán DB.

Kết quả bind ghi method PARSED_MARKDOWN_SHA256_EXACT. Nếu có full raw_content khác byte nhưng normalized
toàn nguồn trùng thì FULL_NORMALIZED_SOURCE_EQUIVALENT (chỉ khác trình bày theo normalization v1).
Nếu hai normalized full source khác nhau thì không tự chấp nhận: có thể khác nội dung/phiên bản/OCR,
cần xem diff; similarity/title/record ID không phải bằng chứng đủ. Thiếu raw source và hash không khớp
là UNRESOLVED_SOURCE_VERSION. Các nguồn ngoài ba pilot hiện chưa được đăng ký bản nguồn canonical.

## Chuẩn hóa và offsets

Version vn-source-nfc-markdown-v1. Giữ chữ hoa/thường, dấu tiếng Việt, phủ định, số, dấu câu, điều kiện và ngoại lệ.
Xử lý NFC, HTML entities, các tag trình bày quen thuộc, Markdown emphasis/code/link/heading/list marker,
và collapse whitespace. Không sửa OCR hoặc nối từ bị OCR tách như “nhâ n” thành “nhân”.
Không loại table pipe hoặc đổi chữ để tăng similarity. Không chạy fuzzy/LLM để phán đủ căn cứ.

Offsets [start,end) là chỉ số codepoint của Python trong sources/*.json.text, không phải bytes/UTF-16.
raw_map[i] = [a,b) là khoảng trong sources/*.json.raw phát sinh ký tự canonical thứ i. Khi collapse
whitespace/entity/NFC nhiều ký tự có thể cùng một raw interval. Không dùng offsets của text với raw source.
Gold có text nguyên văn và một hay nhiều segment; mỗi segment có source key + raw/normalized hash.

Code parser cho thấy offsets chunk có thể là start/end của **block đầu/cuối**, chứ không chính xác
phần split body; table chunk có thể lặp header và offset toàn block. Breadcrumb và context được chèn.
Do vậy align_chunk không tin start_offset/end_offset của chunk để cấp chứng cứ.

Alignment v1 chỉ chấp nhận:

1. Loại đúng prefix `metadata.breadcrumb + ' > '`; nếu prefix không khớp hoặc có delimiter mà không khai báo,
   đánh UNKNOWN. Không coi title/breadcrumb là nguồn đã bao phủ.
2. Body chuẩn hóa khớp exact một lần trong nguồn đã bind hash thì VERIFIED.
3. Nếu lặp, chỉ chọn vị trí khi block_id/structure đúng và raw source slice tại block offsets normalize
   đúng bằng stored block.content, rồi chứa body duy nhất trong bounds đó. Chunk offsets không được dùng.
4. Không match, OCR/fuzzy hoặc vẫn nhiều vị trí: UNKNOWN; candidate spans và reason được lưu để rà.

Không tùy ý nối các chunk để tìm một câu: từng body phải exact align riêng; sau đó mới hợp spans theo
cùng source key/version. Breadcrumb tự chứa gold không tạo bằng chứng. Một chunk chỉ có heading nguồn
thật có thể align, nhưng chỉ bao phủ chính heading đó. Context thật được chèn nhưng không liên tục có thể
khiến body không exact; v1 chủ động đưa UNKNOWN, chưa tận dụng mọi block_spans của parser v7.

Hai chunk có thể đủ một segment khi hợp span bao phủ đủ [start,end). Overlap/duplicate không cộng thêm
diện tích. Các khoảng trống chỉ gồm whitespace canonical ở biên chunk được ghi rõ ignored_whitespace_gaps và không làm thiếu căn cứ.
Không bắc cầu qua bất kỳ chữ, số, dấu câu, điều kiện hay ngoại lệ bị thiếu. Không nối nội dung để tìm match giả;
mỗi chunk vẫn phải exact align riêng. covered_character_fraction vẫn tính phần khoảng trắng chưa được trả về,
nên có thể dưới 1 dù group đủ theo quy ước trình bày. Báo missing_spans/missing_text để đọc rõ.

## Ba trạng thái, bốn metric

VERIFIED_SUFFICIENT: toàn bộ đoạn bắt buộc trong một alternative đã được bao phủ. INSUFFICIENT: biết
chưa đủ. UNKNOWN: thiếu approval, nguồn/version/alignment chưa chứng minh hoặc rank sớm có thể chứa
group nhưng chưa xác định. FAILED là trạng thái vận hành riêng, không phải INSUFFICIENT/NO_MATCH.

OR giữa alternatives; AND giữa segments. Mỗi segment kiểm tra trên source/hash riêng; chỉ đa nguồn khi
gold khai báo tường minh. Một group đủ một lần, dù nhiều chunk hay alternatives cùng bao phủ.

- Coverage(q,k) = số group đủ / tổng group bắt buộc của câu. Không có nửa điểm khi thiếu điều kiện.
- All-required(q,k) = 1 khi mọi group đủ; ngược lại 0 nếu đã xác định được.
- Hit(q,k) = 1 khi có ít nhất một group đủ.
- RR_group(q,k) = 1 / vị trí tiền tố đầu tiên hoàn chỉnh ít nhất một group; 0 nếu không có.
  Không gọi là standard chunk MRR. Nếu alignment mơ hồ ở rank trước có thể thay đổi thời điểm group đầu,
  báo UNKNOWN thay vì khẳng định một RR chính xác giả.

Tính @5/@10/@20. Mean macro theo câu; per_source theo nguồn khai báo trong gold. Không gọi Coverage là
recall đầy đủ mọi căn cứ hợp lệ. Không có precision/nDCG chính thức, significance test hay LLM judge.

## Mẫu số và báo cáo

Mỗi mode có 30 câu; statuses/rates dùng mẫu 30. JSON có từng câu, từng nguồn, từng group/alternative/segment,
missing spans/text, contributing chunk ID/rank/span và covered_character_fraction. Tỷ lệ ký tự là chỉ số
chẩn đoán riêng, không phải mức đủ căn cứ pháp lý.

Metric bounds coverage/all_required/hit tính với **toàn bộ số group**, không chỉ nhóm biết được.
UNKNOWN không thành 0. FAILED không thành NO_MATCH. Các câu resolved chung giữa ba mode mới có
provisional_paired_mean, kèm scope_count/scored_count/unknown_count/failed_count và danh sách qid.
Không coi mean trên mẫu nhỏ là điểm tổng thể; full_scope_mean=null cho báo cáo provisional.
Official yêu cầu đủ 30 câu ở cả ba mode, mọi k, gold approved, corpus pre/post bằng nhau; thiếu một điều kiện
thì từ chối. Vì vậy run cũ lỗi nhiều chưa thể cho điểm official dù duyệt hết nhãn.

p50/p95 nội suy tại h=(n-1)*p. Tách latency_all_ms (cả lỗi) và latency_success_ms (OK+NO_MATCH).
Run import giữ latency thật của runner cũ; warmup cũ bị lỗi nên chưa chắc loại hết cold start.
Runner mới preload model riêng, warmup fail thì dừng; không tạo 90 kết quả giả. Một lần 30 câu không phải load test.

So retrieval giữ chung chunking khác với so pipeline đổi chunking. Context report có số chunk, ký tự
toàn payload và body sau bỏ breadcrumb; tokens=null vì chưa instrument tokenizer đo thật.
Không bịa token count. Cùng top_k không đảm bảo cùng lượng nội dung; chưa có scorer theo ngân sách token.

## Phần người duyệt làm

Kiểm tra câu rõ/có thể trả lời; gold đủ hỗ trợ câu hỏi; đúng phần văn bản/phiên bản; locator; điều kiện,
ngoại lệ/dẫn chiếu; alternative hợp lệ; lỗi OCR/parse; metadata date/policy. Metadata null đi qua SQL không
chứng minh hiệu lực. Ngày 2026-12-18 là giả lập. Chưa có xác minh pháp luật hiện hành độc lập.

Nếu bất đồng, giữ pending, ghi lý do trong file ghi chú review và nhờ người phụ trách phân xử; chưa có
workflow nhiều reviewer tự động. approve ghi attestation và digest, không tự đánh giá lập luận người duyệt.
Tuning dùng pilot_dev; sau đó tăng distractor và tạo test mới độc lập.

## Tái lập và các giới hạn còn lại

Snapshot có raw source metadata/parse/chunks/postings/vectors/index và hash; mạnh hơn chỉ index metadata,
nhưng REST phân trang không atomic, chỉ thấy RLS-visible rows. Pre/post bằng nhau vẫn có thể thay đổi
giữa chừng rồi hoàn tác. Ghi parser/structure/model files/config/dependencies không thay thế DB clone
bất biến, DB/extensions/HNSW version và nguồn model corpus embeddings. Checkpoint local khớp tên/dimension
không chứng minh revision weights lịch sử giống nhau.

Một chunk ở nguồn ngoài registry có alignment UNKNOWN; điều này có thể làm RR của câu chưa xác định
nếu đứng trước căn cứ đã chứng minh. Cần đăng ký nguồn/version đó để tăng phạm vi xác minh, không âm thầm
loại UNKNOWN hay coi nguồn lạ chắc chắn không liên quan. Chưa có manual fuzzy alignment override; không
có auto fetch file Storage hay tự sửa DB để làm điểm tốt hơn.
