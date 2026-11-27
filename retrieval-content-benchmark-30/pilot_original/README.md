# Cách sử dụng pilot TilLegal

## Phạm vi và trạng thái

30 câu, mỗi văn bản 10 câu; 41 nhóm căn cứ được trích từ Markdown người dùng cung cấp. Bộ này là pilot/development, không phải test độc lập hay tư vấn pháp luật hiện hành. Chưa chạy retrieval trên Supabase, chưa có điểm thực nghiệm. Nhóm cần duyệt lại nhãn và ánh xạ chunk trước khi chấm. Không đưa gold_passage hoặc locator vào đầu vào tìm kiếm.

Đã đối chiếu main ngày 15/11/2026, commit 7ff0a90bd6c5ced477d2eb9218af62729c6d6338 của https://github.com/Legally-Illigal/tillegal-ai .

## Ba văn bản

- Folder 17: Quy định tiêu chí phòng, chống thiên tai trong sử dụng công trình, nhà ở của hộ gia đình, cá nhân tại Cần Thơ, kèm Quyết định 103/2026/QĐ-UBND.
- Folder 44: Quy chế phối hợp xét, cho phép sử dụng thẻ đi lại doanh nhân APEC tại Đồng Tháp, kèm Quyết định 125/2026/QĐ-CTUBND. Căn cứ của 10 câu nằm trong QUY CHẾ đính kèm; không nhầm số Điều với phần Quyết định phía trước.
- Folder 9: Thông tư 178/2026/TT-BQP về Hội thẩm quân nhân. Có Điều/Khoản/Điểm, dẫn chiếu nội bộ, điều kiện và ngoại lệ. Câu 8 kiểm tra khả năng tìm cả phần dẫn chiếu và nội dung được dẫn chiếu.

Folder 40 và 53 không được chọn vì Markdown đã đọc chỉ chứa phần Quyết định ban hành, chưa có nội dung quy định/quy chế đủ để làm 10 câu đa dạng.

Tên/số văn bản lấy từ bản crawl, chưa xác minh độc lập trên nguồn chính thức. Một số lỗi OCR khoảng trắng vẫn được giữ trong đoạn căn cứ. sources/ giữ nguyên file gốc; manifest ghi đường dẫn và SHA-256. gold_passage chỉ bỏ ký hiệu nhấn mạnh Markdown và đổi br thành xuống dòng, không tự sửa nội dung pháp lý.

## 1. Đọc và duyệt

Mở PILOT_30.md: mỗi câu có đủ đoạn căn cứ. Nhóm kiểm tra câu hỏi, phạm vi căn cứ, lỗi crawl. Sửa nhãn trước khi công bố điểm. questions.jsonl chỉ chứa đầu vào; gold.jsonl chứa nhãn riêng. Toàn bộ 30 câu thuộc pilot_dev; cần xây test mới sau khi tối ưu.

## 2. Chuẩn bị corpus và ngày

Import ba sources/*.md qua pipeline parse/index hiện có của dự án vào database thử nghiệm. Không dùng nguyên văn bản làm một chunk. Có thể thêm toàn bộ corpus làm tài liệu gây nhiễu sau khi kiểm tra pilot ba văn bản. Trong mỗi lần chạy, tìm trên toàn corpus đã chọn, không lọc theo document_key của câu.

Giữ cùng cấu hình chunking, corpus, usage policy và ngày cho BM25/dense. Ghi số văn bản, số chunk, hash và trạng thái index. Manifest database_document_id để null có chủ ý: UUID trong đường dẫn crawl không được giả định là source_document_id thực tế.

Ngày 2026-12-18 trong questions là mốc thử nghiệm giả lập cố định, vì folder 9 ghi hiệu lực từ ngày đó; không có nghĩa văn bản đã có hiệu lực hôm nay. Folder 17 thiếu ngày hiệu lực trong Markdown: phải kiểm tra metadata từ bản gốc/database. RPC lọc effective_from/effective_to; null vẫn có thể đi qua. Trước khi tính điểm, xác nhận cả ba nguồn đủ điều kiện tại mốc thử nghiệm theo metadata thực tế. Nếu không đủ, điều chỉnh cấu hình pilot và ghi rõ; không tự sửa metadata sản xuất hay coi việc bị lọc là lỗi ranking. Bộ này không đánh giá tính đúng pháp lý theo thời gian.

## 3. Ánh xạ căn cứ sang chunk thật

Dùng ChunkRepository.list_for_document(UUID(source_document_id)) trong src/integrations/database/repositories/chunk_repository.py để lấy chunk của từng nguồn. Đối chiếu nguồn, phiên bản/snapshot, Điều/Khoản/Điểm và NỘI DUNG với gold_passage.

Điền acceptable_chunk_sets trong gold.jsonl:

```json
"acceptable_chunk_sets": [["chunk-A"], ["chunk-B", "chunk-C"]]
```

Nghĩa là A đủ căn cứ; hoặc cần cả B và C. Danh sách ngoài là OR, mỗi danh sách trong là AND. Không điền chỉ vì chunk có cùng số điều. Khi nội dung một khoản chứa nhiều điểm, chọn chunk thực sự bao phủ phần trả lời cần thiết. Mỗi group là một yêu cầu bắt buộc. Đánh giá này dùng bộ căn cứ đã xác định, không coi nhãn là đầy đủ tuyệt đối: kiểm tra thêm top 20 của cả hai retriever để bổ sung nguồn/chunk thay thế hợp lệ.

## 4. Chạy retrieval theo code

Chạy trong môi trường dependency của repo, credentials từ cấu hình an toàn của dự án. Không ghi service-role key vào file benchmark.

BM25: gọi tokenize_sparse_text(question) từ src/application/services/vbpl_markdown_indexing_service.py; tạo SparseSearchRequest(sparse_index_name='vbpl-bm25-unicode-v1', terms=..., top_k=20, as_of_date=..., allowed_usage_policies=...). Gọi SparseRetrievalRepository(client).search(request). Giữ thứ tự kết quả. Dùng ChunkRepository.get_by_ids nếu cần nội dung để rà soát; không dùng thứ tự trả về từ get_by_ids thay thế ranking.

Dense: model intfloat/multilingual-e5-small, encode 'query: ' + question với normalize_embeddings=True, vector 384 chiều. Passage trong index dùng 'passage: '. Tạo VectorSearchRequest(dense_index_name='vbpl-multilingual-e5-small-v1', query_embedding=tuple(...), top_k=20, as_of_date=..., allowed_usage_policies=...). Gọi SupabaseVectorRepository(client).search(request). Chỉ dùng tên index trên nếu thực tế đúng model/config đó; index cần READY và embeddings INDEXED.

Hai request model ở src/integrations/database/repositories/sparse_retrieval_repository.py và src/applications/tillegal/retrieval/document_models.py. Các repositories nhận Supabase Client. Lấy usage policy đúng giá trị có trong corpus; không tự đặt một giá trị giả. Bước tạo query embedding và vòng lặp benchmark cần nối vào môi trường của nhóm; gói này cung cấp dữ liệu và scorer, chưa phải runner Supabase tự cấu hình.

Lưu riêng bm25.jsonl và dense.jsonl, mỗi file đúng 30 dòng dạng:

```json
{"question_id":"TL-17-01","ranked_chunk_ids":["uuid-1","uuid-2"],"latency_ms":35.2}
```

Danh sách theo thứ hạng giảm dần, tối đa 20, không trùng. Không tìm thấy thì danh sách rỗng. Lỗi kết nối phải xử lý/chạy lại và ghi log, không âm thầm biến thành kết quả rỗng. Lưu thêm run config và corpus snapshot bên cạnh. Đo query encoding và DB riêng, tải model trước khi đo latency; scorer hiện chỉ chấm chất lượng, latency tổng hợp riêng.

## 5. Tính điểm

Từ thư mục gói, sau khi đã ánh xạ nhãn và xuất kết quả thực:

```powershell
py evaluate.py bm25.jsonl > bm25.metrics.json
py evaluate.py dense.jsonl > dense.metrics.json
```

Scorer chỉ dùng Python standard library. Nó cố ý từ chối gold chưa mapping và run thiếu câu.

- Coverage@k: số nhóm căn cứ tìm đủ / tổng nhóm của câu; lấy trung bình 30 câu.
- All-required@k: tỷ lệ câu tìm đủ mọi nhóm.
- Hit@k: tỷ lệ câu tìm đủ ít nhất một nhóm.
- reciprocal_first_complete_group_rank: nghịch đảo thứ hạng sớm nhất có một nhóm hoàn chỉnh. Khi nhóm cần nhiều chunk, đây là biến thể theo nhóm, không gọi là MRR chunk tiêu chuẩn.
- Chấm k=5,10,20; xem per_question để tìm lỗi. Điểm 0 có thể do parse/index/filter/gold, cần phân tích trước khi kết luận retriever yếu.

Ví dụ câu có 2 nhóm, chỉ tìm đủ 1 nhóm trong top 10: coverage=0.5, all_required=0, hit=1. Một chunk có thể đáp ứng nhiều nhóm nếu thực sự chứa đủ nội dung; nhiều chunk lặp cùng nhóm không tăng coverage.

## 6. Báo cáo

So sánh BM25 và Dense trên cùng corpus, k và filters; báo cáo Coverage, All-required, Hit và latency. Báo thêm điểm riêng 10 câu mỗi nguồn và những lỗi cụ thể. Ba lĩnh vực rất khác nhau nên điểm chọn đúng văn bản có thể dễ; độ chính xác điều/khoản/điểm mới là trọng tâm. 30 câu chỉ đủ pilot, không suy rộng toàn bộ pháp luật Việt Nam. Sau pilot, tăng distractors và tạo test độc lập; khi đổi chunking phải map lại gold.
