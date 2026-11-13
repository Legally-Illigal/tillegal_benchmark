"""Phiếu đối soát độc lập theo đơn vị gold, ranh giới và giá trị native."""
from core import *

def worksheets(run,out):
    units=read(run/"gold.json") if (run/"gold.json").exists() else []
    forms=[]
    def append(doc,method,metric,item,evidence):
        forms.append(dict(document_id=doc,method=method,metric=metric,item=item,evidence=evidence,
            verdict="",reviewer_id="",status="draft",run_id=run.name))
    for r in read(run/"scheduled.json"):
        doc=r["document_id"]
        for m in "AB":
            path=run/doc/(m+"_common.json")
            chunks=read(path) if path.exists() else []
            for u in units:
                if u["document_id"]!=doc or u["status"]!="approved":continue
                if u["kind"] in {"article","clause","point","heading"}:
                    for metric in ["recognition","address"]+(["parent"] if u["parent_unit_id"] else []):
                        append(doc,m,metric,u["unit_id"],json.dumps([u["component_id"],u["legal_address"],u["parent_unit_id"]],ensure_ascii=False))
            for c in chunks:
                for key in ("node_id","scope","declared_source_locator"):
                    append(doc,m,"metadata_accuracy",c["native_chunk_id"]+"/"+key,json.dumps(c[key],ensure_ascii=False))
            src=(run/doc/"canonical").read_bytes().decode() if path.exists() else ""
            for lft,rgt in zip(chunks,chunks[1:]):
                a,b=lft["verified_canonical_spans"],rgt["verified_canonical_spans"]
                if a and b and a[-1][1]<=b[0][0] and not src[a[-1][1]:b[0][0]].strip():
                    append(doc,m,"harmful_boundary",str(a[-1][1]),lft["source_payload"][-160:]+" | "+rgt["source_payload"][:160])
    table(out/"audit.csv",forms,["document_id","method","metric","item","evidence","verdict","reviewer_id","status","run_id"])
    return forms

def import_audit(run,path):
    import tempfile
    with tempfile.TemporaryDirectory() as folder:
        expected=worksheets(run,Path(folder))
    def key(r):return tuple(r[k] for k in ("document_id","method","metric","item","evidence","run_id"))
    allowed={key(r) for r in expected}
    seen=set()
    rows=[]
    for row in csv.DictReader(path.open(encoding="utf-8-sig")):
        if row["status"]=="draft":continue
        k=key(row)
        if k not in allowed or k in seen or not row["reviewer_id"] or row["status"] not in {"approved","disputed"} or row["verdict"] not in {"0","1","NA"}:raise ValueError("Phiếu không hợp lệ")
        seen.add(k)
        rows.append(row)
    return rows

def audit_metrics(run,r,m,units):
    audit=read(run/"audit.json") if (run/"audit.json").exists() else []
    for k in ("address","parent","recognition","metadata_accuracy","harmful_boundary"):
        labels=[v for v in audit if v["method"]==m and v["document_id"]==r["document_id"] and v["metric"]==k and v["status"]=="approved" and v["verdict"]!="NA"]
        den=len(labels)
        if k in {"address","parent","recognition"}:
            target={u["unit_id"] for u in units if u["kind"] in {"article","clause","point","heading"} and (k!="parent" or u["parent_unit_id"])}
            if target!={l["item"] for l in labels}:
                yield(k,None,None,"gold_unit","N/A",f"Còn thiếu đối soát; đã duyệt {den}/{len(target)}")
                continue
        yield(k,sum(int(l["verdict"]) for l in labels) if den else None,den,"reviewed_item","ok","" if den else "Chưa duyệt")

