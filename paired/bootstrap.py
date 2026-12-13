"""Resolve the study inputs once. No issue text is sourced from PR solutions."""
import os,sys,json,subprocess as sp,hashlib,random,shutil
from pathlib import Path
import duckdb
ROOT=Path(__file__).resolve().parent
CACHE=Path(os.getenv('SW403_CACHE','D:/SW403-lab/inputs'))
SQL=CACHE/'sqlglot.git'
SEED='202200168'
SHA='438e281d80587aa7be470896ce410557002fde02d2ceee3e099331d308f62dd3'
REV='b0dde1093fe417d83b7184254edf8199c1f0dff5'
def sha(b):return hashlib.sha256(b).hexdigest()
def git(*args):return sp.check_output(['git','-c','core.autocrlf=false','-C',str(SQL),*args],timeout=300)
def save(name,data):
 f=ROOT/name;raw=(json.dumps(data,indent=2,ensure_ascii=False)+'\n').encode()
 if f.exists() and f.read_bytes()!=raw:raise ValueError('Input drift: '+name)
 if not f.exists():f.write_bytes(raw)
def sample():
 file=CACHE/'lite.parquet';assert sha(file.read_bytes())==SHA and sys.version_info[:3]==(3,12,13)
 with duckdb.connect(config={'threads':1}) as db:
  rows=db.execute('SELECT instance_id,repo,base_commit,problem_statement FROM read_parquet(?) ORDER BY instance_id',[str(file)]).fetchall()
 assert len(rows)==len(set(r[0] for r in rows))==300
 selected=[dict(zip(('instance_id','repo','base_commit','problem_statement'),r)) for r in random.Random(SEED).sample(rows,4)]
 save('assigned_instances.json',dict(seed=SEED,revision=REV,source='SWE-bench/SWE-bench_Lite',split='test',sha256=SHA,python='3.12.13',population=len(rows),instances=selected))
 print([x['instance_id'] for x in selected])
def live():
 records=[]
 for t in json.loads((ROOT.parent/'manifests/live_repo_manifest.json').read_bytes())['tasks']:
  pr=t['pr'];issue={9494:9486,9591:9581,9568:9553,9584:9564}[pr]
  data=json.loads(sp.check_output(['gh','api',f'repos/tobymao/sqlglot/issues/{issue}']))
  merge=git('rev-parse',t['merge_commit']+'^{commit}').decode().strip();base=git('rev-parse',merge+'^1').decode().strip();assert base==t['base_commit']
  patch=git('diff','--binary',base,merge,'--','tests/');assert patch and b'diff --git a/tests/' in patch
  records.append(dict(instance_id=t['id'],repo='tobymao/sqlglot',pr_url=t['pr_url'],merged_at=t['merged_at'],base_commit=base,merge_commit=merge,issue_url=data['html_url'],problem_statement=data['title']+'\n\n'+data['body'],test_patch_sha256=sha(patch),test_command=t['test_command']))
  print(pr,base,sha(patch),flush=True)
 save('live_repo_manifest.json',dict(repo='https://github.com/tobymao/sqlglot',stars_observed=9867,claim='not independently confirmed',instances=records))
 for row in records:
  tree=git('archive','--format=tar',row['base_commit']);print(row['instance_id'],len(tree),flush=True)
if __name__=='__main__':
 sample();sample()
 if '--live' in sys.argv:live()
