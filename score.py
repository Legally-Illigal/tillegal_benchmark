import math
import statistics
from core import *

def union(spans):
    out=[]
    for a,b in sorted(spans):
        if out and a<=out[-1][1]: out[-1][1]=max(b,out[-1][1])
        else: out.append([a,b])
    return out

def align(payload,canonical,window,cursor):
    # Only whitespace may vary. Require uniqueness inside the declared block, after previous verified fragment.
    words=re.findall(r"\S+",payload)
    if not words: return []
    expr=r"\s+".join(map(re.escape,words))
    pattern=re.compile(expr)
    lo,hi=window
    match=pattern.search(canonical,max(cursor,lo),hi)
    if not match or pattern.search(canonical,match.start()+1,hi): return []
    return [list(match.span())]

def project(d,r,m,runid,tok):
    raw=read(d/(m+"_native.json"))
    canonical=(d/"canonical").read_bytes().decode()
    maps=read(d/"map.json")
    nodes={n["node_id"]:n for n in raw["nodes"]}
    rows=[]
    cursor=0
    for i,ch in enumerate(raw["chunks"]):
        if m=="A":
            text=ch["content"]
            prefix=ch["metadata"]["breadcrumb"]+" > "
            if not text.startswith(prefix): raise ValueError("unexpected breadcrumb")
            payload=text[len(prefix):]
            loc=[ch["start_offset"],ch["end_offset"]]
        else:
            text=payload=ch["text"]
            prefix=""
            locator=ch["source_locator"]
            loc=[locator["block_source_start"],locator["block_source_end"]]
        candidates=[v["canonical"] for v in maps if v[m][0]<loc[1] and loc[0]<v[m][1]]
        window=[candidates[0][0],candidates[-1][1]] if candidates else [0,0]
        spans=align(payload,canonical,window,cursor)
        if spans: cursor=spans[-1][1]
        node=nodes[ch["node_id"]]
        ancestors=[]
        n=node
        while n:
            ancestors.insert(0,n["node_id"])
            n=nodes.get(n.get("parent_node_id",n.get("parent_id")))
        rows.append(dict(method=m,run_id=runid,document_id=r["document_id"],document_version_id=r["document_version_id"],
            native_chunk_id=ch.get("chunk_id",ch.get("chunk_key")),ordinal=i,native_text=text,source_payload=payload,
            added_context=prefix,native_metadata=ch,legal_address=[nodes[key].get("label") for key in ancestors],
            address_provenance="native node labels along native parent references",scope=node.get("scope"),node_id=node["node_id"],
            parent_node_id=node.get("parent_node_id",node.get("parent_id")),ancestor_ids=ancestors[:-1],
            declared_source_locator=loc,locator_extent="block",verified_canonical_spans=spans,alignment_status="verified" if spans else "unverified",
            alignment_method="ordered block-constrained unique whitespace-equivalent text",alignment_confidence=1 if spans else None,
            tokens=len(tok.encode(text,add_special_tokens=False).ids),payload_tokens=len(tok.encode(payload,add_special_tokens=False).ids),
            context_tokens=len(tok.encode(prefix,add_special_tokens=False).ids)))
    save(d/(m+"_common.json"),rows)
    return rows

def evaluate(run,out):
    from reviews import approved_metrics
    rows=[]
    issues=[]
    errors=[]
    samples=[]
    for r in read(run/"scheduled.json"):
        did=r["document_id"]
        d=run/did
        canonical=(d/"canonical").read_bytes().decode() if (d/"canonical").exists() else ""
        for m,stage in read(d/"stages.json").items():
            def metric(name,num,den,unit,status="ok",reason="",limit="",value=None):
                rows.append(dict(document_id=did,method=m,metric=name,value=value if value is not None else num/den if den else None,
                    numerator=num,denominator=den,unit_of_analysis=unit,sample_count=den,status=status if den or value is not None else "N/A",exclusion_reason=reason,limitations=limit))
            ok=stage["status"]=="ok"
            metric("success",int(ok),1,"document")
            if not ok:
                errors.append(dict(document_id=did,method=m,**stage))
                continue
            chunks=read(d/(m+"_common.json"))
            for c in chunks: samples.append(dict(document_id=did,method=m,tokens=c["tokens"]))
            spans=union(s for c in chunks for s in c["verified_canonical_spans"])
            kept=sum(not ch.isspace() for ch in canonical)
            matched=sum(sum(not ch.isspace() for ch in canonical[a:b]) for a,b in spans)
            metric("coverage",matched,kept,"nonwhite_codepoint","lower_bound" if matched<kept else "ok",limit="Whitespace excluded; gaps unverified")
            last=0
            for a,b in spans+[[len(canonical),len(canonical)]]:
                if canonical[last:a].strip():
                    issues.append(dict(document_id=did,method=m,span=[last,a],source=canonical[last:a],status="unverified gap"))
                last=b
            for c in chunks:
                if not c["verified_canonical_spans"]:
                    issues.append(dict(document_id=did,method=m,status="unverified chunk",**{k:c[k] for k in ("source_payload","added_context","native_metadata","declared_source_locator")}))
            sizes=[c["tokens"] for c in chunks]
            blocks={v["block_id"]:v for v in read(d/(m+"_native.json"))["blocks"]}
            native_input=(d/m).read_bytes().decode()
            fields=0
            block_ok=0
            fragment_ok=0
            for c in chunks:
                ch=c["native_metadata"]
                lo,hi=c["declared_source_locator"]
                block=blocks.get(ch["block_id"])
                in_range=isinstance(lo,int) and isinstance(hi,int) and 0<=lo<hi<=len(native_input)
                fields+=int(bool(c["node_id"]))+int(block is not None)+int(in_range)
                block_ok+=int(in_range and bool(c["verified_canonical_spans"]))
                if m=="B" and block:
                    fragment_ok+=int(block["text"][ch["text_start"]:ch["text_end"]]==c["source_payload"])
            metric("metadata_completeness",fields,3*len(chunks),"required_field",limit="Native node reference, block reference, in-range block locator")
            metric("block_locator_verified",block_ok,len(chunks),"chunk","lower_bound",limit="Payload verified inside projected block")
            metric("fragment_locator_verified",fragment_ok if m=="B" else None,len(chunks) if m=="B" else 0,"chunk",reason="" if m=="B" else "Chỉ khai báo locator block",limit="B offsets refer to parsed block text")
            for k,v in dict(chunks=len(chunks),tokens=sum(sizes),payload_tokens=sum(c["payload_tokens"] for c in chunks),
                context_tokens=sum(c["context_tokens"] for c in chunks),median_tokens=statistics.median(sizes),p95_tokens=sorted(sizes)[math.ceil(.95*len(sizes))-1],
                max_tokens=max(sizes),parser_seconds=stage["parser_seconds"],overhead_seconds=stage["overhead_seconds"],output_bytes=(d/(m+"_native.json")).stat().st_size).items():
                metric(k,None,None,"document","ok",value=v)
            cuts=[]
            for left,right in zip(chunks,chunks[1:]):
                ls,rs=left["verified_canonical_spans"],right["verified_canonical_spans"]
                if ls and rs and not canonical[ls[-1][1]:rs[0][0]].strip():
                    cuts.append(left["source_payload"].rstrip()[-1] not in ".!?;:")
            metric("sentence_cut_heuristic",sum(cuts),len(cuts),"verified_adjacent_boundary",limit="Heuristic only")
            for args in approved_metrics(run,r,m,chunks,canonical): metric(*args)
    table(out/"metrics_by_document.csv",rows)
    summary=[]
    for m,k in sorted({(r["method"],r["metric"]) for r in rows}):
        group=[r for r in rows if r["method"]==m and r["metric"]==k]
        valid=[r for r in group if r["value"] is not None]
        den=sum(r["denominator"] or 0 for r in valid)
        num=sum(r["numerator"] or 0 for r in valid)
        summary.append(dict(method=m,metric=k,macro=statistics.mean(r["value"] for r in valid) if valid else None,
            micro=num/den if den else None,numerator=num if den else None,denominator=den or None,documents=len(valid),scheduled=len(read(run/"scheduled.json")),unit=group[0]["unit_of_analysis"],
            status="lower_bound" if any(r["status"]=="lower_bound" for r in valid) else "ok" if valid else "N/A"))
    table(out/"metrics_summary.csv",summary)
    table(out/"sizes.csv",samples,["document_id","method","tokens"])
    for name,data in [("errors",errors),("alignment_issues",issues)]:
        (out/(name+".jsonl")).write_text("".join(json.dumps(row,ensure_ascii=False)+"\n" for row in data),encoding="utf8")

