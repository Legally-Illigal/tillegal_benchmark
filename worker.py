import sys
import time
import uuid
from core import *

def main():
    method, repo, folder = sys.argv[1:]
    sys.path.insert(0,repo)
    d=Path(folder)
    r=read(d/"record.json")
    content=(d/method).read_bytes().decode()
    if digest(content.encode())!=r["input_hashes"][method]:
        raise ValueError("input hash mismatch")
    if method=="A":
        from src.applications.tillegal.ingestion.crawler.parsers.legal_markdown import parse_legal_markdown
        tok=tokenizer()
        def count(s): return len(tok.encode("passage: "+s,add_special_tokens=True).ids)
        start=time.perf_counter()
        obj=parse_legal_markdown(content,source_document_id=uuid.uuid5(uuid.NAMESPACE_URL,r["document_id"]),title=r["title"],token_counter=count)
        elapsed=time.perf_counter()-start
        raw=obj.model_dump(mode="json")
    else:
        from src.applications.tillegal.ingestion.data_contracts import NULLABLE_FIELDS, build_document
        from src.applications.tillegal.ingestion.legal_parser import parse_document
        fields=dict.fromkeys(NULLABLE_FIELDS)
        fields.update(title=r["title"],language="vi")
        doc=build_document(**fields,source_id="benchmark",source_record_id=r["document_id"],source_snapshot_id=r["document_version_id"],
            content=content,content_format="html",issues=[],processing_steps=["docx-body-v1"],
            raw_ref=dict(uri=Path(r["raw_file_paths"][0]).as_uri(),file_sha256=r["document_version_id"],record_key="id",record_value=r["document_id"]))
        save(d/"B_document.json",doc.to_dict())
        start=time.perf_counter()
        raw=parse_document(doc)
        elapsed=time.perf_counter()-start
    save(d/(method+"_native.json"),raw)
    print(elapsed)

if __name__=="__main__": main()

