import csv
import hashlib
import html
import json
import os
import random
import re
import subprocess
import sys
import zipfile
from collections import defaultdict
from pathlib import Path
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parent
DATA = Path(os.getenv("BENCH_DATA", "D:/Trang/TilLegal (Legal AI)/DATA CRAWL 10.11"))
BASE = ROOT / "vendor"
REF = {"A":"78708bfb302b9e5db207360341599929a233913e","B":"adcc686481bad28db9ac3d98885fdcb3080909dd"}
SEED = 1011

def save(p, obj):
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")

def read(p):
    return json.loads(p.read_text(encoding="utf-8"))

def digest(data):
    return hashlib.sha256(data).hexdigest()

def table(p, rows, fields=None):
    with p.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields or list(rows[0]))
        w.writeheader()
        w.writerows(rows)

def checkout(method):
    return Path(os.getenv("BENCH_"+method, str(BASE / ("tillegal-"+method.lower())))).resolve()

def revision(method):
    repo = checkout(method)
    def git(*args):
        return subprocess.check_output(["git","-c","safe.directory="+repo.as_posix(),"-C",str(repo),*args],encoding="utf8").strip()
    return dict(path=str(repo), commit=git("rev-parse","HEAD"), dirty=git("status","--porcelain"), remote=git("remote","get-url","origin"))

def tokenizer_path():
    return Path(os.getenv("BENCH_TOKENIZER", str(ROOT / "vendor" / "e5-tokenizer.json")))

def tokenizer():
    from tokenizers import Tokenizer
    path = tokenizer_path()
    tok = Tokenizer.from_file(str(path))
    tok.no_truncation()
    tok.no_padding()
    return tok

def inventory(run):
    records = {}
    archives = []
    for p in sorted(DATA.rglob("*")):
        if not p.is_file():
            continue
        h = digest(p.read_bytes())
        folder = p.relative_to(DATA).parts[0]
        if p.suffix.lower()==".zip":
            with zipfile.ZipFile(p) as z:
                members=[dict(name=i.filename, size=i.file_size,sha256=digest(z.read(i))) for i in z.infolist() if not i.is_dir()]
            archives.append(dict(path=str(p),sha256=h,members=members))
            continue
        r = records.setdefault(h,dict(document_id="src-"+h[:16],document_family_id=folder,document_version_id=h,
            title=p.stem, document_number=None,source_url=None, raw_file_paths=[],raw_file_hashes=[h],
            canonical_text_path=None,canonical_text_hash=None,document_type=None,has_appendix=None,has_table=None,
            extraction_issues=[],review_status="proposed",folders=[],format=p.suffix.lower()))
        r["raw_file_paths"].append(str(p))
        if folder not in r["folders"]:
            r["folders"].append(folder)
        if r["format"]!=".docx":
            r["extraction_issues"]=["Chưa chuyển đổi định dạng này trong pilot DOCX"]
    for a in archives:
        for m in a["members"]:
            m["matches_loose_file"]=m["sha256"] in records
    save(run/"archives.json",archives)
    save(run/"inventory.json",list(records.values()))

W="{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
def paragraph(p):
    return "".join((x.text or "") if x.tag==W+"t" else "\t" if x.tag==W+"tab" else "\n" for x in p.iter() if x.tag in {W+"t",W+"tab",W+"br",W+"cr"})

def convert(r, dest):
    path=Path(r["raw_file_paths"][0])
    if digest(path.read_bytes())!=r["document_version_id"]:
        raise ValueError("raw hash changed")
    with zipfile.ZipFile(path) as z:
        body=ET.fromstring(z.read("word/document.xml")).find(W+"body")
        extras=[n for n in z.namelist() if re.match(r"word/(header|footer|footnotes|endnotes|media)",n)]
    pieces={"canonical":"","A":"","B":""}
    mapping=[]
    def add(c,a,b):
        for key,value in zip(pieces,(c,a,b)):
            pieces[key]+=value
    def segment(s,address):
        starts={k:len(v) for k,v in pieces.items()}
        add(s,s,html.escape(s,quote=False))
        mapping.append(dict(xml=address,**{k:[starts[k],len(v)] for k,v in pieces.items()}))
    issues=list(extras)
    for i,e in enumerate(body):
        addr=f"word/document.xml/body/{i}"
        if e.tag==W+"p":
            add("","","<p>")
            segment(paragraph(e),addr)
            add("\n\n","\n\n","</p>\n")
        elif e.tag==W+"tbl":
            add("","","<table>")
            for j,row in enumerate(e.findall(W+"tr")):
                add("","| ","<tr>")
                cells=row.findall(W+"tc")
                for k,cell in enumerate(cells):
                    add("","","<td>")
                    for l,p in enumerate(cell.findall(W+"p")):
                        if l: add("\n","<br>","<br>")
                        segment(paragraph(p),f"{addr}/tr/{j}/tc/{k}/p/{l}")
                    add("\t" if k<len(cells)-1 else "", " | ","</td>")
                add("\n","\n","</tr>")
                if j==0: add("","|"+" --- |"*len(cells)+"\n","")
            add("\n","\n","</table>\n")
        elif e.tag!=W+"sectPr":
            issues.append(e.tag)
    for tag in ("drawing","del","ins","fldChar","txbxContent","gridSpan","vMerge","numPr","tbl"):
        count=len(body.findall(".//"+W+tag))
        if count: issues.append(f"{tag}={count}; kiểm tra biểu diễn OOXML")
    for key,v in pieces.items():
        (dest/key).write_bytes(v.encode())
    save(dest/"map.json",mapping)
    r.update(canonical_text_hash=digest(pieces["canonical"].encode()), canonical_text_path=str(dest.name+"/canonical"),
        input_hashes={k:digest(pieces[k].encode()) for k in "AB"},has_table="<table>" in pieces["B"],
        has_appendix=bool(re.search("phụ lục",pieces["canonical"],re.I)),extraction_issues=issues,
        title=next((s.strip() for s in pieces["canonical"].splitlines() if s.strip()),r["title"])[:100])

def prepare(run,n):
    records=read(run/"inventory.json")
    eligible=[r for r in records if r["format"]==".docx"]
    rng=random.Random(SEED)
    rng.shuffle(eligible)
    eligible.sort(key=lambda r:Path(r["raw_file_paths"][0]).stat().st_size)
    selected=[]
    families=set()
    for i in range(n):
        bucket=eligible[i*len(eligible)//n:(i+1)*len(eligible)//n]
        rng.shuffle(bucket)
        for r in bucket:
            if families.isdisjoint(r["folders"]):
                families.update(r["folders"])
                selected.append(r)
                break
    for r in selected:
        d=run/r["document_id"]
        d.mkdir()
        try: convert(r,d)
        except Exception as exc: r["conversion_error"]=repr(exc)
    save(run/"scheduled.json",selected)
    save(run/"manifest.json",records)

