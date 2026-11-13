from pathlib import Path
import json,csv,sys
from xml.sax.saxutils import escape
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.platypus import *
run=Path(sys.argv[1]);out=Path(sys.argv[2])
doc='src-bc709ad16c532acd';unit='main-art2-cl2-a';d=run/doc;e=run/'evaluation-17'
def read(p):return json.loads(p.read_bytes())
gold={u['unit_id']:u for u in read(run/'gold.json') if u['document_id']==doc}
u=gold[unit];source=(d/'canonical').read_bytes().decode();i,j=u['source_spans'][0];assert source[i:j]==u['quotes'][0]
cs={m:read(d/(m+'_common.json')) for m in 'AB'}
sel={m:next(c for c in rows if c['source_payload']==source[i:j]) for m,rows in cs.items()}
aud={(v['method'],v['metric']):v['verdict'] for v in read(run/'audit.json') if v['document_id']==doc and v['item']==unit and v['status']=='approved'}
lab={v['method']:v['label'] for v in read(run/'labels.json') if v['unit_id']==unit and v['document_id']==doc and v['status']=='approved'}
metrics={(r['method'],r['metric']):r for r in csv.DictReader((e/'metrics_by_document.csv').open(encoding='utf-8-sig')) if r['document_id']==doc}
def fraction(m,k):
 v=metrics[m,k];return v['numerator']+'/'+v['denominator']
for n,f in [('N','arial.ttf'),('B','arialbd.ttf')]:pdfmetrics.registerFont(TTFont(n,'C:/Windows/Fonts/'+f))
s=[]
def para(t,size=11,b=False):
 return Paragraph(escape(str(t)),ParagraphStyle('x',fontName='B' if b else 'N',fontSize=size,leading=size*1.45,textColor=colors.HexColor('#124c51' if b else '#233544')))
def add(t,size=11,b=False):s.extend([para(t,size,b),Spacer(1,9)])
def title(n,t):add(n,10,True);add(t,22,True)
def grid(rows,widths):
 tb=Table([[para(v,9,i==0) for v in row] for i,row in enumerate(rows)],colWidths=widths)
 tb.setStyle(TableStyle([('VALIGN',(0,0),(-1,-1),'TOP'),('BACKGROUND',(0,0),(-1,0),colors.HexColor('#daece8')),('LINEBELOW',(0,0),(-1,-1),.35,colors.lightgrey),('BOTTOMPADDING',(0,0),(-1,-1),6)]));s.extend([tb,Spacer(1,12)])
title('TILLEGAL   /   KIỂM THỬ PARSER   /   FOLDER 17','Điểm a khoản 2 Điều 2')
add('Nguồn số 02 trong pilot 20 DOCX   •   Run '+run.name)
add('Hai phương pháp đều giữ trọn chữ của Điểm a. Cả hai đều bỏ sót cấu trúc Điểm → Khoản → Điều trong metadata. Khi đọc riêng mảnh, người dùng thấy tên quyết định nhưng cần câu dẫn mới biết quyết định đó hết hiệu lực.')
add('Đáp án dùng để đối chiếu',15,True)
for uid in ['main-art2-cl1','main-art2-cl2-lead',unit]:add(gold[uid]['quotes'][0])
add(f'Địa chỉ theo gold: văn bản chính / Điều 2 / Khoản 2 / Điểm a. Cha trực tiếp là Khoản 2. Khoảng canonical [{i}, {j}) chứa {j-i} ký tự Unicode, gồm khoảng trắng và dấu chấm phẩy cuối Điểm.')
add('Điều kiện chấm ngữ cảnh',15,True)
add('Gold của mẫu này yêu cầu cả câu dẫn Khoản 2 và Khoản 1. Câu dẫn xác định việc hết hiệu lực; Khoản 1 xác định ngày cụ thể. Điểm b là mục khác trong cùng danh sách.')
s.append(PageBreak());title('01   /   THIẾT KẾ','Kiểm tra tự động')
add('DOCX → phần thân canonical → Markdown cho A và HTML cho B → parser gốc trong hai tiến trình → native.json → common.json → so với span gold. Benchmark đếm nội dung nguồn sau khi tách breadcrumb. Vị trí bắt đầu từ 0 và bỏ mốc cuối.')
grid([['Phép kiểm','A','B'],['Chunk chứa Điểm a (ordinal)',sel['A']['ordinal'],sel['B']['ordinal']],['Tổng chunk của riêng nguồn 17',len(cs['A']),len(cs['B'])],['Span xác minh trong canonical',sel['A']['verified_canonical_spans'],sel['B']['verified_canonical_spans']],['Locator của block trong input riêng',sel['A']['declared_source_locator'],sel['B']['declared_source_locator']],['Điểm nằm trọn trong một chunk',fraction('A','intact_point'),fraction('B','intact_point')],['Coverage toàn nguồn, ký tự khác khoảng trắng',fraction('A','coverage'),fraction('B','coverage')],['Ranh giới bị đánh dấu / đủ điều kiện, toàn nguồn',fraction('A','sentence_cut_heuristic'),fraction('B','sentence_cut_heuristic')]], [230,112,112])
add('Cách kiểm tra',15,True)
add('Tìm đúng payload bắt đầu bằng “a) Quyết định số 01/2023/QĐ-UBND”. So nguyên payload với canonical[i:j]; cả A và B khớp. Locator A dùng tọa độ Markdown, locator B dùng tọa độ HTML. Source map quy cả hai về cùng đoạn canonical.')
add('Coverage và cờ dấu câu ở hai dòng cuối có mẫu số trên toàn văn bản. Riêng Điểm a đã xác minh đầy đủ ở cả hai bên. Ranh giới gây hại vẫn chờ phán định riêng.')
info=read(run/'run.json')
for m in 'AB':add(m+' • '+info['checkouts'][m]['commit']+' • '+('480 token E5, kể cả breadcrumb' if m=='A' else '1.800 ký tự mỗi mảnh'),9)
add('Kiểm chứng nguồn code: lần tái chạy folder 17 đã cho bốn tệp native/common của A và B khớp từng byte với output lưu trong run.')
s.append(PageBreak());title('02   /   PHIẾU AUDIT','Kiểm tra cấu trúc bằng tay')
add('Lọc audit.csv theo item = main-art2-cl2-a và document_id = '+doc+'. Ba tiêu chí được chấm độc lập cho từng phương pháp: 1 = đúng, 0 = sai. Sáu dòng đã nhập có trạng thái approved và người duyệt Trang.')
grid([['Tiêu chí và điều kiện đạt','A','B'],*[[t,aud['A',k],aud['B',k]] for k,t in [('recognition','Nhận diện loại Điểm và ký hiệu a'),('address','Đúng địa chỉ trong component chính'),('parent','Cha trực tiếp đúng Khoản 2')]]],[300,76,78])
add('A • đọc chunk 26',15,True)
add('Trong A_common.json, tìm ordinal 26. Chữ “a)” có trong payload, nhưng native_metadata.chunk_type là paragraph. Node là document, đường dẫn chỉ ghi “ỦY BAN NHÂN DÂN”, parent_node_id rỗng. Kiểm tra lại nodes trong A_native.json cho thấy mảnh gắn ở cấp văn bản.')
add('B • đọc chunk 22',15,True)
add('Trong B_common.json, tìm ordinal 22. Các trường article, clause và point đều rỗng. Scope là preamble, có cờ UNRESOLVED_NUMBERED_TEXT. Lần theo node trong B_native.json cho thấy cha của node phần mở đầu là node văn bản. Chuỗi cha không xác định được Khoản 2.')
add('Đọc kết quả',15,True)
add('Cả hai giữ nguyên chuỗi ký tự “a)” nhưng cấu trúc mà parser khai báo chưa biểu đạt được địa chỉ. Ba điểm 0 là phán định cho đúng một đơn vị gold. Tỷ lệ cấu trúc tổng của nguồn còn thiếu đối soát các đơn vị khác.')
s.append(PageBreak());title('03   /   PHIẾU NGỮ CẢNH','Lần theo liên kết và kết luận')
add('Đọc riêng chunk, rồi so với hai ngữ cảnh mà gold yêu cầu. Nhãn 1 khi chunk tự đủ. Nhãn 2 khi cần đọc thêm và liên kết native xác định được đúng đoạn. Nhãn 3 khi còn thiếu và liên kết không xác định được đủ ngữ cảnh.')
grid([['Kiểm tra khi bắt đầu từ Điểm a','A','B'],['Chunk chứa tên quyết định','26','22'],['Chunk liền trước chứa câu dẫn','25','21'],['Lùi thêm một chunk thấy ngày hiệu lực','24','20'],['Đích do cấu trúc khai báo','document','preamble'],['Nhãn đã duyệt cho Điểm a',lab['A'],lab['B']]],[244,105,105])
add('Vì sao nhãn 3 dù đọc lùi được?',15,True)
add('Khi người đọc có toàn bộ output theo thứ tự, cả hai phương pháp đều cho phép tìm đủ thông tin bằng cách lùi hai mảnh. Nhưng từ metadata riêng của Điểm a, A chỉ về toàn văn bản và B chỉ về phần mở đầu. Thứ tự vật lý giúp tìm thủ công; rubric nhãn 2 đòi hỏi một liên kết xác định được đúng ngữ cảnh thiếu.')
add('Kết luận so sánh A và B trên Điểm a',15,True)
add('A và B ngang nhau trên các tiêu chí đã chấm cho Điểm a Khoản 2 Điều 2. Cả hai giữ nguyên Điểm a trong một chunk (1/1), nhưng A xếp đoạn vào cấp văn bản, còn B gắn đoạn vào phần mở đầu. Vì vậy cả hai cùng nhận 0 ở ba tiêu chí nhận diện Điểm, xác định địa chỉ và xác định cha trực tiếp.')
add('Đọc riêng từng chunk chỉ biết quyết định nào được nêu. Muốn hiểu quyết định đó hết hiệu lực từ ngày nào, người đọc cần câu dẫn ở Khoản 2 và ngày ở Khoản 1. Cả hai nhận nhãn 3 vì liên kết chưa chỉ đúng hai đoạn này. Kết quả của riêng mẫu này chưa đủ để ưu tiên A hoặc B.')
add('Giới hạn và dấu vết để kiểm lại',15,True)
add('Đây là một ca kiểm thử đã duyệt cho mỗi phương pháp. Gốc lỗi nhận dạng chưa được cô lập bằng thử nghiệm thay đổi đầu vào. Không suy rộng kết quả này cho mọi Điểm a hoặc cho retrieval. Việc chunk còn nguyên, đúng cấu trúc và đủ ngữ cảnh được chấm bằng ba phép riêng.')
add('Trong evaluation-17, xem audit.csv (lọc main-art2-cl2-a), manual_review.csv (lọc source bắt đầu bằng nguyên Điểm a) và metrics_by_document.csv. Tại run cha, gold.json lưu đáp án, audit.json và labels.json lưu nhãn nhập. Thư mục '+doc+' chứa canonical, map.json và output A/B. DATA_SOURCES_20.md ở gốc project trỏ đến DOCX của folder 17.',10)
for method in 'AB':
    chunk=sel[method]
    native=chunk['native_metadata']
    raw=read(d/(method+'_native.json'))
    node=next(n for n in raw['nodes'] if n['node_id']==chunk['node_id'])
    shared=sum(b['node_id']==chunk['node_id'] for b in raw['blocks'])
    s.append(PageBreak())
    title('04   /   ĐỐI CHIẾU TỪNG ĐIỀU KIỆN',f'Vì sao chunk {method}{chunk["ordinal"]} nhận nhãn {lab[method]}?')
    add('Nguyên văn chunk mà người tra cứu nhận được',14,True)
    add(chunk['native_text'])
    add('Điều kiện 1 • Đọc riêng chunk có đủ nghĩa?',13,True)
    add(('“ỦY BAN NHÂN DÂN” là breadcrumb duy nhất. ' if method=='A' else '')+'Điểm a cho biết tên và nội dung của Quyết định 01/2023/QĐ-UBND. Ngày 04/01/2023 trong chunk là ngày ban hành quyết định được liệt kê. Để kết luận quyết định này hết hiệu lực khi nào, còn thiếu cụm “hết hiệu lực” ở câu dẫn Khoản 2 và ngày 16/11/2026 ở Khoản 1. Vì thiếu hai thông tin gold yêu cầu, chunk chưa đạt nhãn 1.')
    add('Điều kiện 2 • Theo liên kết có tìm đúng hai đoạn?',13,True)
    if method=='A':
        add(f'node_id = document, parent_node_id rỗng. Có {shared} block cùng gắn vào node này. block_id của chunk chỉ về block chứa Điểm a. Breadcrumb và các ID ấy chưa xác định được block câu dẫn hay block chứa ngày hiệu lực. Vì vậy chưa đạt nhãn 2.')
    else:
        add(f'Node của Điểm a có kind = {node["kind"]}, với {shared} block cùng gắn vào đó. Theo cây tổ tiên chỉ lên đến node văn bản. Các trường article, clause, point đều rỗng. Locator xác định vị trí của chính Điểm a; không có đích liên kết riêng tới câu dẫn và ngày hiệu lực. Vì vậy chưa đạt nhãn 2.')
    add('Quyết định duyệt • Nhãn 3',13,True)
    add('Thiếu ngữ cảnh trong chunk và liên kết chưa xác định được đủ hai đoạn cần đọc. Người kiểm tra tìm thấy chúng bằng cách đọc lùi hai mảnh trong thứ tự nguồn. Phép đọc lùi đó được ghi nhận riêng.')
    add('Đối chiếu phiếu cấu trúc',13,True)
    add(('chunk_type = paragraph và node_id = document' if method=='A' else 'point = null, article = null, clause = null và scope = preamble')+' giải thích các verdict về nhận diện và địa chỉ. Điểm 0 ở cột parent do cha trực tiếp chưa trỏ đúng Khoản 2. Riêng nhãn ngữ cảnh 3 ở trên dựa vào nội dung thực đọc được và đích liên kết đã kiểm tra.')
def footer(c,d):
 c.setFont('N',8);c.drawString(50,29,'TilLegal   /   Folder 17   /   '+unit);c.drawRightString(545,29,str(d.page))
SimpleDocTemplate(str(out),pagesize=A4,leftMargin=54,rightMargin=54,topMargin=48,bottomMargin=50,title='Kiểm thử Điểm a Khoản 2 Điều 2 – Folder 17').build(s,onFirstPage=footer,onLaterPages=footer)
