from core import *

KINDS={"article","clause","point","heading","lead_list","subject_duty","rule_condition","rule_exception","scope_heading"}
def validate(run,units):
    docs={r["document_id"]:r for r in read(run/"scheduled.json")}
    ids={}
    for u in units:
        r=docs[u["document_id"]]
        s=(run/r["document_id"]/"canonical").read_bytes().decode()
        if u["version_id"]!=r["document_version_id"] or u["canonical_hash"]!=digest(s.encode()): raise ValueError("version/hash")
        key=(u["document_id"],u["unit_id"])
        if key in ids or not u["component_id"] or not u["unit_id"] or u["kind"] not in KINDS: raise ValueError("unit identity")
        if not isinstance(u["legal_address"],list) or not isinstance(u["required_context_ids"],list): raise ValueError("address/context")
        if not u["reviewer_id"] or u["status"] not in {"approved","draft","disputed"}: raise ValueError("reviewer/status")
        spans=u["source_spans"]
        if not spans or any(type(i)!=int or type(j)!=int or not 0<=i<j<=len(s) for i,j in spans): raise ValueError("offset")
        if u["quotes"]!=[s[i:j] for i,j in spans]: raise ValueError("quote mismatch")
        ids[key]=u
    for (doc,uid),u in ids.items():
        for link in [u["parent_unit_id"],*u["required_context_ids"]]:
            if link and (doc,link) not in ids: raise ValueError("unknown target")
        seen={uid}
        parent=u["parent_unit_id"]
        while parent:
            target=ids[doc,parent]
            if parent in seen or target["component_id"]!=u["component_id"]: raise ValueError("invalid hierarchy")
            seen.add(parent)
            parent=target["parent_unit_id"]

def approved_metrics(run,r,m,chunks,source):
    gold=read(run/"gold.json") if (run/"gold.json").exists() else []
    units=[u for u in gold if u["document_id"]==r["document_id"] and u["status"]=="approved"]
    labels=read(run/"labels.json") if (run/"labels.json").exists() else []
    for kind in sorted(KINDS):
        subset=[u for u in units if u["kind"]==kind]
        intact=sum(any(all(any(a<=i and j<=b for a,b in c["verified_canonical_spans"]) for i,j in u["source_spans"]) for c in chunks) for u in subset)
        yield ("intact_"+kind,intact if subset else None,len(subset),"gold_unit","lower_bound","" if subset else "Chưa có gold đã duyệt")
    from audit import audit_metrics
    yield from audit_metrics(run,r,m,units)
    for i in range(1,4):
        applicable=[l for l in labels if l["method"]==m and l["document_id"]==r["document_id"] and l["status"]=="approved"]
        yield(f"context_{i}",sum(int(l["label"])==i for l in applicable) if applicable else None,len(applicable),"gold_group","ok","" if applicable else "Chưa có nhãn")

def export(run,out):
    groups=read(run/"gold.json") if (run/"gold.json").exists() else []
    reviews=[]
    key={}
    rng=random.Random(SEED)
    for u in groups:
        if u["status"]!="approved": continue
        for m in "AB":
            d=run/u["document_id"]
            chunks=read(d/(m+"_common.json")) if (d/(m+"_common.json")).exists() else []
            relevant=[c for c in chunks if any(a<j and i<b for a,b in c["verified_canonical_spans"] for i,j in u["source_spans"])]
            blind=f"{rng.getrandbits(80):020x}"
            key[blind]=dict(method=m,document_id=u["document_id"],unit_id=u["unit_id"],canonical_hash=u["canonical_hash"])
            reviews.append(dict(blind_id=blind,source="\n".join(u["quotes"]),outputs=json.dumps([dict(text=c["native_text"],node=c["node_id"],ancestors=c["ancestor_ids"]) for c in relevant],ensure_ascii=False),label="",reviewer_id="",status="draft"))
    rng.shuffle(reviews)
    table(out/"manual_review.csv",reviews,["blind_id","source","outputs","label","reviewer_id","status"])
    save(out/"blind_key.json",key)

