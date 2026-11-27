import pathlib, re, json, hashlib, shutil
ROOT=pathlib.Path(__file__).parent
DATA=pathlib.Path(r'D:\Trang\TilLegal (Legal AI)\DATA CRAWL 10.11')
# Each reference is article/clause/point in the attached regulation for folder 44.
items={
'17':[
('Nhà tôi ở Cần Thơ gần bờ sông đã được cảnh báo sạt lở. Có được xây nhà tại đó không?', ['4/1']),
('Xây nhà trong vùng thường xuyên ngập ở Cần Thơ thì cao độ sàn phải dựa trên số liệu theo dõi trong bao nhiêu năm?', ['4/2']),
('Bồn nước và cục nóng điều hòa đặt trên cao ở nhà tại Cần Thơ cần được cố định thế nào để chống thiên tai?', ['4/3']),
('Nhà đang thi công ở Cần Thơ phải bảo đảm an toàn giàn giáo và các công trình bên cạnh như thế nào khi có thiên tai?', ['4/4']),
('Nhà cũ tại Cần Thơ chưa có chống sét nhưng được yêu cầu lắp bổ sung thì phải làm gì, và hệ thống phải có những bộ phận nào?', ['5/1','5/3']),
('Nhà hiện hữu ở Cần Thơ có cửa dễ bị nước tràn vào thì chủ nhà có thể thực hiện những biện pháp chống ngập nào?', ['6/1']),
('Tôi xây nhà mới ven rạch ở Cần Thơ, ngoài đê bao và nơi chưa có quy hoạch. Cao độ nền đất dân dụng phải cao hơn mực nước ngập tính toán bao nhiêu?', ['6/2/b']),
('Nhà ở Cần Thơ có dấu hiệu sụt lún gây mất an toàn có được ở tiếp không, và việc gia cố bị giới hạn thế nào?', ['7/2','7/3']),
('Ở Cần Thơ, đơn vị nào biên soạn tài liệu hướng dẫn tiêu chí phòng chống thiên tai cho nhà ở và tổ chức bồi dưỡng kỹ năng đánh giá?', ['8/2/b','8/2/c']),
('Chủ nhà ở Cần Thơ phải làm gì trước mùa mưa bão và sau mỗi đợt thiên tai?', ['10/5'])],
'44':[
('Tại Đồng Tháp, cơ quan nào tiếp nhận và thẩm tra hồ sơ xin văn bản cho phép doanh nhân sử dụng thẻ APEC?', ['3/1']),
('Hồ sơ thẻ ABTC tại Đồng Tháp thuộc điểm d khoản 1 Điều 9 Quyết định 28/2026/QĐ-TTg được Sở Công Thương xử lý trong bao nhiêu ngày làm việc khi đã hợp lệ?', ['3/1/a']),
('Với hồ sơ ABTC thuộc điểm d, đ khoản 2 Điều 9 Quyết định 28/2026/QĐ-TTg ở Đồng Tháp, thời hạn gửi lấy ý kiến và thời hạn xem xét trên cơ sở xác minh là bao lâu?', ['3/1/b']),
('Cơ quan nào ở Đồng Tháp kiểm tra tình trạng pháp lý và thời gian hoạt động liên tục của doanh nghiệp xin thẻ APEC?', ['4/1']),
('Khi xét thẻ APEC tại Đồng Tháp, cơ quan nào cung cấp thông tin xuất nhập cảnh của doanh nhân và phối hợp kiểm tra việc sử dụng thẻ?', ['4/2/a','4/2/b']),
('Để xét thẻ ABTC tại Đồng Tháp, bảo hiểm xã hội kiểm tra nghĩa vụ của doanh nghiệp trong khoảng thời gian nào và thời gian đóng của doanh nhân theo chức vụ tối thiểu bao lâu?', ['4/3']),
('Hồ sơ APEC ở Đồng Tháp cần xác minh việc chấp hành thuế và hải quan của doanh nghiệp. Hai cơ quan nào cung cấp và khoảng thời gian xem xét là bao lâu?', ['4/4','4/5']),
('Văn phòng UBND tỉnh Đồng Tháp nhận đủ hồ sơ APEC do Sở Công Thương trình thì có bao nhiêu ngày làm việc để tham mưu, và nếu từ chối phải làm gì?', ['4/6']),
('Cơ quan được hỏi ý kiến về hồ sơ ABTC ở Đồng Tháp phải trả lời trong bao lâu và được gia hạn tối đa bao nhiêu ngày nếu cần xác minh nhiều nơi?', ['5']),
('Cơ quan phối hợp phát hiện doanh nghiệp khai không chính xác khi xin thẻ ABTC tại Đồng Tháp thì gửi thông tin đến đâu để xử lý?', ['6/2'])],
'9':[
('Người được cử làm Hội thẩm quân nhân phải còn ít nhất bao nhiêu năm công tác trong Quân đội?', ['4/1/b']),
('Ngưỡng quân hàm hoặc mức lương để được cử làm Hội thẩm quân nhân ở tòa khu vực và tòa cấp quân khu khác nhau thế nào?', ['4/2']),
('Trong thời gian được Chánh án phân công làm nhiệm vụ Hội thẩm quân nhân, có thể yêu cầu đơn vị không giao việc khác không và có ngoại lệ không?', ['5/3']),
('Hội thẩm quân nhân muốn sao chép hồ sơ vụ án thì phải được ai đồng ý và phải ghi nhận việc sao chép thế nào?', ['6/3']),
('Nhiệm kỳ cử Hội thẩm quân nhân kéo dài bao lâu, và việc chuẩn bị nhân sự ở tòa cấp quân khu bắt đầu trước khi kết thúc nhiệm kỳ bao lâu?', ['8/1','8/2/a']),
('Nhân sự được giới thiệu làm Hội thẩm quân nhân cấp quân khu phải đạt tỷ lệ phiếu tín nhiệm nào, và nếu không đạt thì xử lý ra sao?', ['8/2/b']),
('Ảnh dùng làm giấy chứng minh trong hồ sơ cử Hội thẩm quân nhân cấp quân khu phải đáp ứng những yêu cầu nào?', ['9/1/đ']),
('Hồ sơ cử Hội thẩm quân nhân tòa khu vực phải có những tài liệu nào được dẫn chiếu từ hồ sơ cấp quân khu và tờ trình riêng nào?', ['9/2/a','9/1/a','9/1/b','9/1/c','9/1/đ','9/2/b']),
('Khi Hội thẩm quân nhân chuyển đơn vị ra ngoài địa bàn xét xử, lãnh đạo đơn vị phải thông báo cho ai và bằng hình thức nào?', ['18/2']),
('Hội thẩm quân nhân từ chối xét xử không có lý do chính đáng thì Chánh án đề nghị cơ quan nào xem xét xử lý?', ['20/2'])]}
manifest=[]; gold=[]; queries=[]
for folder,rows in items.items():
 p=next((DATA/folder).rglob('origin.md')); raw=p.read_text(encoding='utf-8-sig')
 (ROOT/'sources').mkdir(exist_ok=True); shutil.copyfile(p,ROOT/'sources'/f'{folder}.md')
 text=raw.replace('*',''); text=re.sub(r'<br\s*/?>','\n',text)
 # For decision + attachment, use last occurrence of each article before annex forms.
 if folder=='9': text=text.split('\nPHỤ LỤC')[0]
 matches=list(re.finditer(r'(?m)^\s*(?:#+\s*)?Điều\s*(\d+)\s*\.',text))
 articles={m[1]:text[m.end():matches[i+1].start() if i+1<len(matches) else len(text)].strip() for i,m in enumerate(matches)}
 manifest.append({'document_key':folder,'original_path':str(p),'sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'database_document_id':None,'legal_status':'not_independently_verified','scope':'Quy chế kèm theo' if folder=='44' else 'Văn bản crawl'})
 for n,(q,refs) in enumerate(rows,1):
  qid=f'TL-{folder}-{n:02}'; groups=[]
  for ref in refs:
   parts=ref.split('/'); passage=articles[parts[0]]
   if len(parts)>1:
    ms=list(re.finditer(r'(?m)^\s*(\d+)\.\s+',passage)); found=[(i,m) for i,m in enumerate(ms) if m[1]==parts[1]]; assert found,ref
    i,m=found[0]; passage=passage[m.start():ms[i+1].start() if i+1<len(ms) else len(passage)].strip()
   if len(parts)>2:
    ms=list(re.finditer(r'(?m)^\s*([a-zđ])\)\s+',passage)); i,m=next((i,m) for i,m in enumerate(ms) if m[1]==parts[2]); passage=passage[m.start():ms[i+1].start() if i+1<len(ms) else len(passage)].strip()
   groups.append({'group_id':qid+'-'+ref.replace('/','-'),'document_key':folder,'locator':ref,'gold_passage':passage,'acceptable_chunk_sets':[]})
  queries.append({'question_id':qid,'question':q,'as_of_date':'2026-12-18','split':'pilot_dev'})
  gold.append({'question_id':qid,'required_evidence_groups':groups,'review_status':'source_checked_needs_team_review'})
def write(name,obj): (ROOT/name).write_text(json.dumps(obj,ensure_ascii=False,indent=2),encoding='utf-8')
write('manifest.json',manifest)
for name,rows in [('questions.jsonl',queries),('gold.jsonl',gold)]: (ROOT/name).write_text('\n'.join(json.dumps(x,ensure_ascii=False) for x in rows)+'\n',encoding='utf-8')
md=['# TilLegal — 30 câu pilot retrieval','Căn cứ theo bản crawl; chưa xác minh hiệu lực pháp lý ngoài dữ liệu. Locator: Điều/Khoản/Điểm. Folder 44: Quy chế kèm theo, không phải phần Quyết định.']
for q,g in zip(queries,gold):
 md += [f"\n## {q['question_id']}\n{q['question']}"]
 for e in g['required_evidence_groups']: md += [f"\n**Căn cứ {e['locator']}**\n\n{e['gold_passage']}"]
(ROOT/'PILOT_30.md').write_text('\n'.join(md),encoding='utf-8')
assert len(queries)==30
print('Built 30 questions and',sum(len(x['required_evidence_groups']) for x in gold),'evidence groups')
