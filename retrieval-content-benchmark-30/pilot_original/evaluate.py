"""Score ranked chunk IDs against manually verified evidence mappings. Standard library only."""
import json, sys, pathlib
root=pathlib.Path(__file__).parent
gold=[json.loads(x) for x in (root/'gold.jsonl').read_text(encoding='utf-8').splitlines()]
runs=[json.loads(x) for x in pathlib.Path(sys.argv[1]).read_text(encoding='utf-8').splitlines()]
assert len({r['question_id'] for r in runs})==len(runs),'Duplicate question IDs'
byid={r['question_id']:r for r in runs}
assert set(byid)=={g['question_id'] for g in gold},'Run must contain all 30 questions exactly once'
for g in gold:
 for e in g['required_evidence_groups']:
  assert e['acceptable_chunk_sets'] and all(s for s in e['acceptable_chunk_sets']),f"Map evidence first: {e['group_id']}"
out={}
for k in (5,10,20):
 rows=[]
 for g in gold:
  ids=byid[g['question_id']]['ranked_chunk_ids']; assert len(ids)==len(set(ids)),'Duplicate chunk IDs'
  def covered(e,n): return any(set(s)<=set(ids[:n]) for s in e['acceptable_chunk_sets'])
  count=sum(covered(e,k) for e in g['required_evidence_groups'])
  first=next((n for n in range(1,min(k,len(ids))+1) if any(covered(e,n) for e in g['required_evidence_groups'])),None)
  rows.append({'question_id':g['question_id'],'coverage':count/len(g['required_evidence_groups']),'all_required':int(count==len(g['required_evidence_groups'])),'hit':int(count>0),'reciprocal_first_complete_group_rank':1/first if first else 0})
 out[str(k)]={'mean':{key:sum(r[key] for r in rows)/len(rows) for key in rows[0] if key!='question_id'},'per_question':rows}
print(json.dumps(out,ensure_ascii=False,indent=2))
