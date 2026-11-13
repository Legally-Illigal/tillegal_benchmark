"""Nguồn biên soạn báo cáo. Đọc CSV và JSON của một run."""
import datetime
from collections import Counter
from xml.sax.saxutils import escape
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak
from reportlab.graphics.shapes import Drawing,String,Rect
from reportlab.graphics import renderSVG
from core import *

def publish(run,out):
    fontdir=Path(os.getenv("BENCH_FONTS","C:/Windows/Fonts"))
    for name,file in [("Body","arial.ttf"),("Bold","arialbd.ttf")]: pdfmetrics.registerFont(TTFont(name,str(fontdir/file)))
    story=[]
    web=[]
    def para(text,size=11,font="Body",color="#20384a"):
        return Paragraph(escape(str(text)),ParagraphStyle("v",fontName=font,fontSize=size,leading=size*1.42,textColor=colors.HexColor(color),splitLongWords=True))
    def title(t):
        story.extend([para(t,22,"Bold","#115e59"),Spacer(1,16)])
        web.append("<h2>"+escape(t)+"</h2>")
    def body(t):
        story.extend([para(t),Spacer(1,10)])
        web.append("<p>"+escape(str(t))+"</p>")
    def grid(rows,widths):
        t=Table([[para(v,9,"Bold" if i==0 else "Body") for v in row] for i,row in enumerate(rows)],colWidths=widths,repeatRows=1)
        t.setStyle(TableStyle([("VALIGN",(0,0),(-1,-1),"TOP"),("BACKGROUND",(0,0),(-1,0),colors.HexColor("#dbedea")),("LINEBELOW",(0,0),(-1,-1),.3,colors.lightgrey)]))
        story.extend([t,Spacer(1,12)])
        web.append("<table>"+"".join("<tr>"+"".join("<td>"+escape(str(v))+"</td>" for v in row)+"</tr>" for row in rows)+"</table>")
    def page(): story.append(PageBreak())
    def chart(name,caption,series):
        if not series:return
        height=38+len(series)*17
        drawing=Drawing(474,height)
        drawing.add(String(0,height-13,caption,fontName="Bold",fontSize=9))
        peak=max(v for _,v in series) or 1
        for i,(label,val) in enumerate(series):
            y=height-32-i*17
            drawing.add(String(0,y,label,fontName="Body",fontSize=8))
            drawing.add(Rect(127,y,255*val/peak,7,fillColor=colors.HexColor("#087e80" if label.startswith("A") else "#bf702e"),strokeColor=None))
            drawing.add(String(390,y,f"{val:,.3f}".rstrip("0").rstrip("."),fontName="Body",fontSize=8))
        renderSVG.drawToFile(drawing,str(out/(name+".svg")))
        story.extend([drawing,Spacer(1,12)])
        web.append(f'<img src="{name}.svg">')
    def csvrows(name):return list(csv.DictReader((out/name).open(encoding="utf-8-sig")))
    manifest=read(run/"run.json")
    docs=read(run/"scheduled.json")
    inv=read(run/"inventory.json")
    archives=read(run/"archives.json")
    summary=csvrows("metrics_summary.csv")
    detail=csvrows("metrics_by_document.csv")
    def summaryrow(m,k):return next((r for r in summary if r["method"]==m and r["metric"]==k),{})
    def fmt(m,k,field="macro"):
        v=summaryrow(m,k).get(field)
        return f"{float(v):,.3f}" if v else "N/A"
    title("TilLegal | Benchmark parser và chunker")
    body("Báo cáo kỹ thuật • Kết quả sơ bộ")
    body("Hai parser gốc xử lý cùng nội dung trích xuất. Bản pilot đo khả năng chạy offline, phần văn bản chứng minh được vị trí và chi phí đầu ra. Việc chọn phương pháp cho dữ liệu pháp luật cần gold độc lập.")
    grid([["Chỉ số","A","B"]]+[[label,fmt("A",k,f),fmt("B",k,f)] for label,k,f in [("Xử lý thành công / lịch","success","micro"),("Coverage đã xác minh / ký tự","coverage","micro"),("Chunk trung bình / tài liệu thành công","chunks","macro"),("Giây parser / tài liệu thành công","parser_seconds","macro")]], [257,96,96])
    body(f"Run {run.name} • {len(docs)} nguồn DOCX được lên lịch • seed {SEED}. Tạo báo cáo {datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='minutes')}.")
    body("Nội dung • Thiết kế và parser • Corpus • Quy tắc đo • Coverage • Chi phí • Ví dụ đối chiếu • Kết luận • Phụ lục tái lập • Ba pipeline • Đọc kết quả • Tra cứu metric và tệp")
    page();title("Thiết kế và hai parser")
    body("Bốn câu hỏi chi phối lựa chọn: nội dung nào được giữ, địa chỉ và quan hệ cha–con nào đúng, quan hệ ý nghĩa nào còn đọc được cùng nhau, và khả năng truy nguyên đạt được với chi phí nào?")
    body("Nguồn DOCX → phần thân OOXML → canonical và source map → Markdown / HTML → hai tiến trình parser → output native → xác minh vị trí → bảng đo và duyệt thủ công.")
    grid([["Thuộc tính","A • legal_markdown","B • legal_parser"],["Input","Markdown, UUID, tiêu đề, token_counter","DocumentVersion với HTML và hash"],["Phân cấp","Nhận dạng heading, Điều, Khoản và Điểm bằng mẫu trên dòng","Tạo block từ HTML, cây node, scope và ancestry"],["Chia dài","480 token E5 gồm breadcrumb, passage: và token đặc biệt. Tách theo từ.","1.800 ký tự mỗi mảnh, ưu tiên ranh giới dấu câu."],["Đầu ra","Thêm breadcrumb, bỏ block heading khi phát chunk. Offset thuộc block.","Mảnh có khoảng ký tự trong text của block và locator về block HTML."]],[80,185,185])
    for m in "AB":body(f'{m} • {manifest["checkouts"][m]["commit"]} • dirty={bool(manifest["checkouts"][m]["dirty"])}')
    body("Văn bản có thể chứa hai Điều 1 trong hai component. ID của node chỉ chứng minh quan hệ trong cây parser. Người duyệt xác định component, số Điều và cha pháp lý từ nguồn trước khi xem chunk.")
    page();title("Corpus và chuẩn hóa")
    counts=Counter()
    for r in inv: counts[r["format"]]+=len(r["raw_file_paths"])
    body(f'{len({f for r in inv for f in r["folders"]})} thư mục có tệp rời. {sum(counts.values())} tệp rời, {len(inv)} hash khác nhau, {len(archives)} ZIP. Số văn bản pháp lý duy nhất đang chờ duyệt.')
    grid([["Định dạng","Tệp","Xử lý"]]+[[k,v,"Khung chọn pilot" if k==".docx" else "Đã kiểm kê; chưa chuyển đổi"] for k,v in sorted(counts.items())], [95,65,290])
    body("Chia ứng viên DOCX theo phân vị dung lượng, rút trong mỗi tầng bằng seed cố định, tránh lặp thư mục đã chọn. Nhóm thư mục chỉ là đề xuất family. So sánh phiên bản, bản kèm theo và trùng byte trước khi khóa tập kiểm tra.")
    body("Giữ chuỗi w:t, tab, ngắt dòng, thứ tự đoạn và ô; lưu tọa độ đoạn/ô trong word/document.xml. Bảng có dấu phân cách Markdown và thẻ HTML. Heading, chữ ký, phụ lục trong thân tài liệu nằm trong mẫu số. Đầu/chân trang, hình ảnh, đánh số tự động và ô gộp cần đối chiếu nguồn.")
    body("Số nguồn có cảnh báo trích xuất trong lịch: "+str(sum(bool(r["extraction_issues"]) for r in docs))+". Danh sách cụ thể nằm trong manifest.json. Coverage chỉ áp dụng cho canonical.")
    page();title("Metric và cách diễn giải")
    grid([["Chỉ số","Cách tính và giới hạn"],["Thành công ↑","Số nguồn có chunk hợp lệ / số nguồn lên lịch. Lỗi có stage và thông báo."],["Coverage ↑","Hợp các vị trí payload đã xác minh / toàn bộ vị trí khác whitespace. Thiếu ánh xạ cho cận dưới. Breadcrumb đo riêng."],["Sai khác","Khoảng trống là ứng viên kiểm tra mất/đổi nội dung. Bản đồ theo vị trí giữ nguyên chữ số, phủ định và dấu câu."],["Cấu trúc ↑","Số đơn vị đúng địa chỉ hoặc cha / toàn bộ đơn vị gold áp dụng. Phải ghép đúng component."],["Intact ↑","Đơn vị gold có tất cả span trong một chunk / số đơn vị đã chấm. Điều dài có thể cần nhiều mảnh hợp lý."],["Ranh giới ↓","Heuristic kiểm tra dấu kết câu giữa hai mảnh liền nhau đã xác minh. Cắt có hại cần số ranh giới phá nghĩa / ranh giới được người chấm."],["Ngữ cảnh","Mỗi nhóm gold một phiếu mỗi phương pháp, xét tập chunk cùng ánh xạ. Ba nhãn: đủ trong chunk, cần liên kết đúng, thiếu liên kết."],["Metadata và locator","Completeness tính trường hợp lệ / trường bắt buộc áp dụng. Accuracy tính đúng / đã kiểm chứng. ID benchmark không tham gia. Locator block và mảnh cần kiểm tra riêng."],["Chi phí","Số chunk, phân vị và tổng token E5 không prefix, byte JSON và thời gian. So sánh mô tả; ít chunk chưa chứng minh tốt hơn."]],[105,345])
    body("Macro lấy trung bình các tài liệu có số liệu; micro cộng tử số và mẫu số cùng đơn vị. Tỷ lệ với mẫu số rỗng trả N/A. Số giây và số chunk trong bảng tóm tắt là trung bình theo tài liệu.")
    page();title("Kết quả theo tài liệu")
    lookup={r["document_id"]:r for r in docs}
    cov=[r for r in detail if r["metric"]=="coverage" and r["value"]]
    for start in range(0,len(cov),20):
        if start: page();title("Coverage theo tài liệu (tiếp)")
        chart("coverage" + (str(start//20+1) if start else ""),"Coverage đã xác minh (%) • mỗi cặp thanh là một nguồn",[(r["method"]+" / thư mục "+lookup[r["document_id"]]["document_family_id"],float(r["value"])*100) for r in cov[start:start+20]])
    grid([["Phương pháp","Thành công / lịch","Ký tự khớp / cần giữ"]]+[[m,summaryrow(m,"success").get("numerator","")+"/"+summaryrow(m,"success").get("denominator",""),summaryrow(m,"coverage").get("numerator","")+"/"+summaryrow(m,"coverage").get("denominator","")] for m in "AB"],[105,135,210])
    body("Phân tích coverage chỉ bao gồm lần chạy có output. Tỷ lệ xử lý tính cả lần lỗi. Tệp errors.jsonl ghi chi tiết. Khác biệt nhỏ giữa hai tỷ lệ chưa được kiểm định.")
    page();title("Kích thước và chi phí")
    sizes=csvrows("sizes.csv")
    hist=[]
    for m in "AB":
        vals=[int(r["tokens"]) for r in sizes if r["method"]==m]
        for lo,hi in [(0,64),(65,128),(129,256),(257,480),(481,10**9)]:
            hist.append((m+" / "+(f"{lo}–{hi}" if hi<10**9 else ">480"),sum(lo<=v<=hi for v in vals)))
    chart("sizes",f"Phân bố token E5 • số chunk (n={len(sizes)})",hist)
    for k,name,label in [("parser_seconds","time","Thời gian parser trung bình (giây/tài liệu)"),("output_bytes","bytes","Dung lượng JSON native trung bình (byte/tài liệu)")]:
        chart(name,label,[(m,float(fmt(m,k).replace(",",""))) for m in "AB" if fmt(m,k)!="N/A"])
    page();title("Đối chiếu một vị trí nguồn")
    candidates=[json.loads(line) for line in (out/"alignment_issues.jsonl").read_text(encoding="utf8").splitlines()]
    example=next((v for v in candidates if "span" in v),None)
    if example:
        doc=example["document_id"];pos=example["span"][0]
        body(f'{doc} • vị trí {example["span"]} • ứng viên tự động của {example["method"]}.')
        body("Canonical: "+example["source"][:340])
        for m in "AB":
            file=run/doc/(m+"_common.json")
            if file.exists():
                chunks=read(file)
                c=min(chunks,key=lambda x:min((abs(a-pos) for a,b in x["verified_canonical_spans"]),default=10**20))
                body(f'{m} • chunk có điểm bắt đầu đã xác minh gần nhất: '+c["source_payload"][:260])
                body("Breadcrumb: "+(c["added_context"][:145] or "∅")+f' • node {c["node_id"]} • locator block {c["declared_source_locator"]}')
        body("Các mảnh lân cận giúp định vị để duyệt. Riêng khoảng chưa xác minh chưa đủ căn cứ kết luận mất hoặc đổi nội dung. Xem block native, source map và file DOCX.")
    else:body("Không có ứng viên khoảng trống.")
    page();title("Kết luận và câu hỏi trình bày")
    body("Coverage cho biết phần có thể truy về nguồn. Về cấu trúc, ngữ cảnh và độ đúng metadata, cần người duyệt đơn vị pháp lý và đích liên kết. Số token và thời gian mới trả lời phần chi phí của câu hỏi thứ tư.")
    for q,a in [("Vì sao chạy B offline?","Hàm parse_document chỉ cần DocumentVersion đã validate."),("Vì sao khác định dạng?","Mỗi parser có contract riêng; hai serializer đọc cùng đoạn và ô."),("Vì sao không lấy A làm gold?","Lỗi của A sẽ trở thành nhãn đúng khi chấm B."),("Vì sao cần người chấm?","Điều kiện, ngoại lệ và phạm vi hiệu lực phụ thuộc nghĩa."),("Vì sao đếm token hoặc coverage chưa đủ?","Hai mảnh vẫn có thể giữ từng chữ nhưng tách điều kiện khỏi nghĩa vụ."),("Vì sao cho phép chia Điều?","Điều dài hơn ngân sách; chấm theo Khoản, Điểm và nhóm ý nghĩa."),("Có suy được chất lượng Agent?","Pilot chưa chạy truy vấn, thu hồi căn cứ hay tạo kết luận."),("Khi nào có thể chọn?","Duyệt family, khóa ngân sách và tiêu chí, đối soát nhãn, chấm tập kiểm tra tách family.")]:
        body(q+" "+a)
    body("Rủi ro: thiên lệch DOCX và dung lượng; phiên bản liên quan; cấu trúc bảng chưa tái hiện trọn; ánh xạ bảo thủ; thiếu gold; ngân sách khác đơn vị; thời gian phụ thuộc máy. Không tinh chỉnh trên tập kiểm tra.")
    page();title("Phụ lục tái lập")
    body("Thực hiện các lệnh PowerShell trong README.md. Chạy doctor rồi pilot để lập run mới. Dùng validate-gold, import-gold, export-review, import-review và report cho các lần đánh giá tiếp theo.")
    body("Artifact: inventory.json và archives.json kiểm kê byte; manifest.json lưu trạng thái chuyển đổi; scheduled.json khóa lịch; từng thư mục nguồn chứa canonical, A, B, map.json, native, common và stages.json. CSV chi tiết lưu cả mẫu số và trạng thái.")
    body("Gold JSONL: unit_id, document_id, version_id, canonical_hash, component_id, kind, source_spans, quotes, legal_address, parent_unit_id, required_context_ids, reviewer_id, status. Vị trí Unicode code point từ 0, cuối mở.")
    body("Môi trường: "+manifest["os"]+" • "+manifest["cpu"]+" • Python "+manifest["python"].split()[0]+". Dependency và SHA-256 tokenizer, phiên bản code ở run.json.")
    for m,path in [("A","src/applications/tillegal/ingestion/crawler/parsers/legal_markdown.py"),("B","src/applications/tillegal/ingestion/legal_parser.py")]:
        url="https://github.com/Legally-Illigal/tillegal-ai/blob/"+manifest["checkouts"][m]["commit"]+"/"+path
        story.append(Paragraph(f'<link href="{url}" color="#087e80">Mã nguồn parser {m} tại commit đã chạy</link>',ParagraphStyle("link",fontName="Body",fontSize=11,leading=20)))
        web.append(f'<a href="{url}">Parser {m}</a>')
    page();title("Ba pipeline trong mã nguồn")
    body("A • worker.py gọi parse_legal_markdown trong legal_markdown.py. Parser đọc từng nhóm dòng Markdown, nhận dạng heading và các cấp pháp lý, tạo node và block. _make_chunks lần theo cha của block để dựng breadcrumb, bỏ qua block heading đứng riêng. _split_content chia block dài theo từ và đếm lại cả tiền tố theo ngân sách 480 token. Mỗi mảnh vẫn trỏ về khoảng offset của block ban đầu.")
    body("B • worker.py dùng build_document để đóng gói HTML và hash nguồn. parse_document trong legal_parser.py gọi extract_blocks để đọc HTML và ghi vị trí, build_structure để gắn block vào cây theo scope, rồi make_chunks gọi split_text với ngưỡng 1.800 ký tự. Mỗi mảnh có vị trí trong text block, danh sách tổ tiên và locator về HTML. validate_result kiểm tra tính nhất quán trước khi trả kết quả.")
    body("Benchmark • core.inventory băm tệp và thành viên ZIP. core.convert trích thân DOCX một lần và tạo ba biểu diễn cùng source map. bench.operate gọi worker trong tiến trình riêng cho từng cặp nguồn–phương pháp. score.project tách payload, dò vị trí theo thứ tự và đo token. score.evaluate tổng hợp CSV. reviews và audit nhập kết quả đối soát. publish.publish đọc artifact của run để xuất báo cáo.")
    if manifest.get("selection"):
        sel=manifest["selection"]
        body(f'Lịch thực tế do extend_pilot.py lập: giữ {sel["retained"]} nguồn của pilot đầu, bổ sung {sel["total"]-sel["retained"]} DOCX theo seed {sel["seed"]}, tránh lặp nhóm thư mục đề xuất. Chia tầng dung lượng áp dụng cho đợt đầu.')
    page();title("Đọc kết quả A/B")
    def ratio(m,k):
        r=summaryrow(m,k)
        return (f'{float(r["micro"])*100:.2f}% ({r["numerator"]}/{r["denominator"]})' if r.get("micro") else "N/A")
    grid([["Chỉ số trên tập đã chạy","A","B"]]+[[label,ratio("A",k),ratio("B",k)] for label,k in [("Coverage micro","coverage"),("Ba trường metadata hợp lệ","metadata_completeness"),("Locator mức block đã đối chiếu","block_locator_verified"),("Offset mảnh trong text block","fragment_locator_verified"),("Cắt trong câu (heuristic)","sentence_cut_heuristic")]], [153,150,150])
    for m in "AB":
        counts=[r for r in detail if r["method"]==m]
        def total(k):return int(sum(float(r["value"]) for r in counts if r["metric"]==k and r["value"]))
        body(f'{m} tạo {total("chunks"):,} chunk với {total("tokens"):,} token đầu ra. Đo riêng chuỗi breadcrumb được {total("context_tokens"):,} token. Coverage macro theo tài liệu đạt {100*float(summaryrow(m,"coverage")["macro"]):.2f}% trên các vị trí đã xác minh.')
    body("Coverage của A là cận dưới khi còn khoảng chưa khớp. So sánh tỷ lệ cắt cần đọc cả mẫu số: chỉ các cặp mảnh liên tiếp có vị trí xác minh mới được chấm. Số lần khớp locator và sự hiện diện của metadata cho biết khả năng truy nguyên kỹ thuật. Độ đúng của địa chỉ pháp lý, đích liên kết và tác hại của ranh giới cần gold đã duyệt.")
    page();title("Từ tiêu chí đến dòng dữ liệu")
    grid([["Câu hỏi","Nơi thực hiện và cách kiểm tra"],["Parser chạy được?","bench.operate ghi stages.json. score.evaluate xuất success cho từng cặp đã lên lịch, kể cả khi lỗi."],["Giữ bao nhiêu nội dung?","score.project tách breadcrumb. score.align tìm payload duy nhất theo thứ tự trong cửa sổ block. score.union hợp khoảng trước khi tính coverage trong evaluate. Tra đoạn chưa khớp ở alignment_issues.jsonl."],["Đúng cấu trúc pháp lý?","audit.worksheets tạo các mục recognition, address và parent theo unit gold. audit.audit_metrics yêu cầu đối soát đủ tập áp dụng trước khi tính tỷ lệ."],["Đơn vị còn nguyên?","reviews.approved_metrics kiểm tra tất cả source_spans của một đơn vị gold có cùng nằm trong một chunk. Các dòng intact_* phân theo loại."],["Ranh giới có hại?","score.evaluate tính sentence_cut_heuristic trên cặp chunk đã ánh xạ. Người duyệt điền harmful_boundary trong audit.csv để xác nhận phá nghĩa."],["Đủ ngữ cảnh?","reviews.export xuất phiếu theo đơn vị gold và phương pháp. approved_metrics tính context_1/2/3 từ nhãn approved."],["Metadata, locator đúng?","score.evaluate kiểm tra node, block và khoảng khai báo. Với B, code cắt text block theo offset mảnh rồi so với payload. metadata_accuracy lấy từ audit đã duyệt."],["Chi phí?","worker.main đo riêng thời gian parser. score.project đếm token E5; evaluate thống kê median, P95, max, byte output và thời gian overhead."]],[130,320])
    page();title("Tra cứu tệp trong project")
    grid([["Tệp","Vai trò"],["bench.py / core.py","Điều phối CLI và tiến trình / kiểm kê, chuyển đổi, hashing, tokenizer và thao tác tệp."],["worker.py / score.py","Gọi parser gốc với đúng interface / chiếu output và chấm metric."],["reviews.py / audit.py","Validate gold, xuất phiếu ngữ cảnh / tạo và nhập phiếu đối soát cấu trúc, metadata, ranh giới."],["extend_pilot.py / setup_sources.py","Mở rộng lịch từ pilot cũ / chuẩn bị checkout ghim commit và tokenizer trong vendor."],["publish.py / test_bench.py","Nguồn biên soạn PDF, HTML, SVG / test synthetic cho các rủi ro ánh xạ và gold."],["requirements.txt / README.md / .gitignore","Dependency cho venv / lệnh chạy và quy tắc duyệt / loại run, corpus và vendor khỏi Git."],["DATA_SOURCES_20.md / data_source_mapping_20.csv","Tra từng số thứ tự pilot về đường dẫn DOCX và thư mục output. Bản trong run có tên DATA_SOURCES.md và data_source_mapping.csv."],["vendor/tillegal-a, tillegal-b / e5-tokenizer.json","Hai checkout chứa parser gốc / bộ từ vựng và cấu hình đếm token."]],[166,284])
    page();title("Tra cứu artifact của một run")
    grid([["Tệp","Ý nghĩa và cách sử dụng"],["run.json / inventory.json / archives.json","Commit, môi trường và chính sách / tệp rời gom theo hash / thành viên ZIP và kết quả khớp byte."],["manifest.json / scheduled.json","Manifest sau chuẩn bị / các nguồn thực tế trong mẫu số."],["record.json / canonical / map.json","Metadata nguồn / văn bản chuẩn / tọa độ đoạn và ô qua các biểu diễn."],["A / B / B_document.json","Markdown cho A / HTML cho B / DocumentVersion thực tế gửi vào B."],["A_native.json / B_native.json","Toàn bộ cây node, block và chunk do parser gốc trả về."],["A_common.json / B_common.json / stages.json","Chunk quy đổi có payload, breadcrumb, locator và span xác minh / trạng thái và thời gian từng parser."],["metrics_by_document.csv / metrics_summary.csv / sizes.csv","Từng metric theo nguồn và phương pháp / macro và micro / từng kích thước chunk để vẽ phân bố."],["errors.jsonl / alignment_issues.jsonl / inputs.json","Lỗi stage / đoạn cần đối chiếu khi ánh xạ / hash các đầu vào đánh giá được ghi nhận."],["manual_review.csv / blind_key.json / audit.csv","Phiếu ngữ cảnh / khóa giải mã lưu riêng / phiếu đối soát các trường và ranh giới."],["gold.json / labels.json / audit.json","Xuất hiện sau khi nhập đơn vị gold, nhãn ngữ cảnh và phán định đối soát."],["report.html / benchmark_report.pdf / *.svg","Bản đọc trên trình duyệt / bản trình bày / hình độc lập dùng cho slide."]],[171,279])
    page();title("Ba ví dụ để đọc đúng số liệu")
    body("Các ví dụ dưới đây minh họa cách tính. Bảng kết quả thực nghiệm của pilot nằm ở phần Đọc kết quả A/B.")
    body("1. Coverage • Giả sử canonical là “Nộp đủ hồ sơ.”, gồm 10 ký tự khác khoảng trắng, kể cả dấu chấm. Chunk đầu chứa “Điều 5 > Nộp đủ”. Sau khi bỏ breadcrumb “Điều 5 > ”, phần “Nộp đủ” khớp 5 ký tự. Chunk sau chứa “hồ sơ.” và khớp 5 ký tự còn lại. Coverage đạt 10/10 dù câu đã bị chia đôi. Mỗi vị trí nguồn chỉ được tính một lần, kể cả khi nhiều chunk cùng chứa nó.")
    body("2. Metadata và vị trí mảnh • Giả sử chunk ghi node N7, block B3 và khoảng nguồn. Ba phép kiểm completeness xác nhận trường node có giá trị, tìm thấy B3 và khoảng khai báo nằm trong input. Độ đúng pháp lý của N7 cần đối chiếu gold. Với B, nếu text của B3 là “Nộp đủ hồ sơ.” và chunk ghi [7, 13), code lấy từ ký tự số 7 đến trước số 13, đếm từ 0. Lấy được đúng payload “hồ sơ.” thì locator mảnh đạt. A khai báo vị trí của cả block.")
    body("3. Ranh giới • Trong “Người nộp hồ sơ phải | xuất trình bản chính.”, dấu | minh họa chỗ tách chunk. Chữ cuối bên trái là i nên heuristic đánh dấu. Với “Hồ sơ gồm: | a) Bản sao giấy phép.”, dấu hai chấm khiến heuristic bỏ qua chỗ nối, dù người đọc có thể cần câu dẫn. Mẫu số chỉ gồm các cặp chunk liên tiếp có vị trí đã xác minh và phần giữa rỗng hoặc chỉ có khoảng trắng. Muốn biết vết cắt có phá nghĩa hay không, người duyệt đọc cả hai mảnh.")
    def footer(canvas,doc):
        canvas.setFont("Body",8);canvas.drawString(54,29,"TilLegal  /  "+run.name);canvas.drawRightString(540,29,str(doc.page))
    SimpleDocTemplate(str(out/"benchmark_report.pdf"),pagesize=A4,leftMargin=54,rightMargin=54,topMargin=47,bottomMargin=52).build(story,onFirstPage=footer,onLaterPages=footer)
    (out/"report.html").write_text('<meta charset="utf-8"><style>body{max-width:850px;margin:3rem auto;font:17px/1.55 Arial}h2{color:#115e59}td{padding:6px;border-bottom:1px solid #ccc}img{display:block;width:80%}</style>'+"\n".join(web),encoding="utf8")

if __name__=="__main__":publish(*map(Path,sys.argv[1:]))

