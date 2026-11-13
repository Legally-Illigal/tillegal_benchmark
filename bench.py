import argparse
import datetime as dt
import platform
import time
from core import *
from reviews import validate, export
from score import project,evaluate

def stamp(): return dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
def operate(run,methods):
    tok=tokenizer()
    info=read(run/"run.json")
    for m in methods:
        if revision(m)!=info["checkouts"][m]: raise ValueError("Checkout đã đổi sau inventory")
    for r in read(run/"scheduled.json"):
        d=run/r["document_id"]
        save(d/"record.json",r)
        states=read(d/"stages.json") if (d/"stages.json").exists() else {}
        for m in methods:
            if m in states: raise ValueError("Stage đã tồn tại")
            phase="conversion"
            start=time.perf_counter()
            try:
                if "conversion_error" in r: raise ValueError(r["conversion_error"])
                phase="parser"
                result=subprocess.run([sys.executable,"-B",str(ROOT/"worker.py"),m,str(checkout(m)),str(d)],capture_output=True,encoding="utf8",errors="replace")
                if result.returncode: raise RuntimeError(result.stderr)
                native=float(result.stdout.strip().splitlines()[-1])
                phase="normalization"
                if not project(d,r,m,run.name,tok): raise ValueError("empty chunk list")
                states[m]=dict(status="ok",parser_seconds=native,overhead_seconds=time.perf_counter()-start-native)
            except Exception as exc: states[m]=dict(status="error",phase=phase,error=str(exc),seconds=time.perf_counter()-start)
            save(d/"stages.json",states)
            print(r["document_id"],m,states[m]["status"],flush=True)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("command",choices="doctor inventory prepare run export-review validate-gold import-gold import-review import-audit evaluate report pilot show".split())
    p.add_argument("--run",type=Path)
    p.add_argument("--file",type=Path)
    p.add_argument("--method",choices=["A","B","AB"],default="AB")
    p.add_argument("--count",type=int,choices=range(1,11),default=6)
    p.add_argument("--document");p.add_argument("--start",type=int);p.add_argument("--end",type=int)
    p.add_argument("--allow-other-commit",action="store_true")
    args=p.parse_args()
    cmd=args.command
    if cmd in {"doctor","inventory","pilot"}:
        info=dict(checkouts={m:revision(m) for m in "AB"},python=sys.version,executable=sys.executable,os=platform.platform(),cpu=platform.processor(),seed=SEED,
            code={f.name:digest(f.read_bytes()) for f in ROOT.glob("*.py")},data=str(DATA),native=dict(A="480; E5 passage: + special tokens, untruncated",B="1800 chars"),
            tokenizer=digest(tokenizer_path().read_bytes()),measurement="E5 without special tokens or prefix",
            dependencies=subprocess.check_output([sys.executable,"-m","pip","freeze"],encoding="utf8").splitlines(),exclusions="Whitespace only after DOCX body extraction; all scheduled attempts retained")
        if not args.allow_other_commit and any(info["checkouts"][m]["commit"]!=REF[m] or info["checkouts"][m]["dirty"] for m in "AB"): raise ValueError("Reference requires clean pinned commits")
        tokenizer()
        if cmd=="doctor": print(json.dumps(info,ensure_ascii=False,indent=1));return
        run=(args.run or ROOT/"runs"/stamp()).resolve()
        run.mkdir(parents=True,exist_ok=False)
        info.update(run_id=run.name,time=stamp())
        save(run/"run.json",info)
        inventory(run)
    else:
        if not args.run: p.error("--run requis")
        run=args.run.resolve()
    if cmd in {"prepare","pilot"}:
        if (run/"scheduled.json").exists(): raise ValueError("Already prepared")
        prepare(run,args.count)
    if cmd in {"run","pilot"}: operate(run,args.method)
    if cmd in {"validate-gold","import-gold"}:
        units=[json.loads(line) for line in args.file.read_text(encoding="utf-8-sig").splitlines() if line.strip()]
        validate(run,units)
        if cmd=="import-gold":
            if (run/"gold.json").exists(): (run/"gold.json").rename(run/("gold-"+stamp()+".json"))
            save(run/"gold.json",units)
    if cmd=="show": print((run/args.document/"canonical").read_bytes().decode()[args.start:args.end])
    if cmd=="import-review":
        key=read(args.file.parent/"blind_key.json")
        labels=[]
        for row in csv.DictReader(args.file.open(encoding="utf-8-sig")):
            if row["status"]=="draft": continue
            if row["blind_id"] not in key or row["label"] not in {"1","2","3"} or row["status"] not in {"approved","disputed"} or not row["reviewer_id"]: raise ValueError("invalid label")
            labels.append(dict(**row,**key[row["blind_id"]]))
        if len({l["blind_id"] for l in labels})!=len(labels): raise ValueError("Résoudre les désaccords avant import")
        if (run/"labels.json").exists(): (run/"labels.json").rename(run/("labels-"+stamp()+".json"))
        save(run/"labels.json",labels)
    if cmd=="import-audit":
        from audit import import_audit
        verdicts=import_audit(run,args.file)
        if (run/"audit.json").exists(): (run/"audit.json").rename(run/("audit-"+stamp()+".json"))
        save(run/"audit.json",verdicts)
    if cmd in {"evaluate","pilot","export-review","report"}:
        out=run/("evaluation-"+stamp())
        out.mkdir()
        evaluate(run,out)
        export(run,out)
        from audit import worksheets
        worksheets(run,out)
        save(out/"inputs.json",{p.name:digest(p.read_bytes()) for p in [run/"gold.json",run/"labels.json",run/"manifest.json"] if p.exists()})
        if cmd in {"pilot","report"}:
            subprocess.run([os.getenv("BENCH_REPORT_PYTHON",sys.executable),str(ROOT/"publish.py"),str(run),str(out)],check=True)
        print(out)
    print(run)
if __name__=="__main__": main()

