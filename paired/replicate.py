"""Separate correction arm. Reuse the original runner (including grader) byte for byte."""
from pathlib import Path
import argparse,json,sys,subprocess as sp
import validate as v,decision,analyze,middleware,corrected
ROOT=Path(__file__).resolve().parent
WORK=ROOT/'replication'
OUT=WORK/'results/corrected'
FIX='3161ffe3f645195396f197b36c72740b84029082a97b1a161f4076eb0b95e98b'
DESIGN='c6398090f424f5bda3b8bea9fce48d4ab7c11031509252da808e25bcca4cdbb6'

def pending(folder):
    if (folder/'complete.json').is_file():return False
    if folder.exists():raise RuntimeError('Started attempt will not be replaced: '+str(folder))
    return True

def precheck():
    decision.verify()
    for name,digest in [('corrected.py',FIX),('REPLICATION.md',DESIGN)]:
        v.require(v.sha(v.read(ROOT/name))==digest,'Replication drift: '+name)
    for name,expected in [('original',[False,False]),('fixed',[False,True])]:
        log=analyze.events(ROOT/'diagnostics'/name/'proxy.jsonl')
        v.require([x['triggered'] for x in log]==expected and all(x['status']==200 and (x['request_sha256']!=x['forwarded_sha256'])==x['triggered'] for x in log),'Diagnostic gate')
    original=v.audit()
    v.require(v.accept(original,False),'Original evidence required')

def plan():
    return [(key,c) for phase,c,key in v.plan(v.inputs()[0]) if phase=='baseline']

def audit():
    precheck();rows,models=v.inputs();ids=set();end=0;count=0;hints=0;warnings=[]
    for phase,c,key in v.plan(rows):
        d=ROOT/'results'/phase/str(c)/key
        a=v.decode(v.read(d/'agent.json'));end=a['started']+a['agent_seconds']
        ids.update(t['response_id'] for t in v.decode(v.read(d/'usage.json'))['token_usages'])
    valid={OUT/str(c)/key for key,c in plan()}
    v.require(set(OUT.glob('*/*'))<=valid,'Unexpected corrected directory')
    for key,c in plan():
        d=OUT/str(c)/key
        if not (d/'complete.json').is_file():continue
        v.require((key,c)==plan()[count],'Out of order')
        a,seen,peak=v.episode(d,('corrected',c,key),rows[key],models)
        base=v.decode(v.read(ROOT/'results/baseline'/str(c)/key/'agent.json'))
        v.require(all(a[k]==base[k] for k in ('image','versions','ollama','python','base','prompt_sha','system_sha','runner_sha')),'Changed pair')
        v.require(a['started']>=end-0.1 and not seen.intersection(ids),'Overlap or response reuse')
        ids.update(seen);end=a['started']+a['agent_seconds']
        if peak>256:warnings.append((key,c,peak))
        wire=analyze.events(d/'proxy.jsonl')
        v.require(0<len(wire)<=6,'Request count')
        for s in wire:
            v.require(s['context']==c and s['status']==200 and s['max_completion_tokens']==256,'Relay configuration')
            v.require(s['triggered'] is (s['request_sha256']!=s['forwarded_sha256']),'Relay digest contradiction')
            hints+=int(s['triggered'])
        count+=1
    print(f'Validated {count}/16 corrected; {hints} changed requests; SDK peaks >256: {warnings}',flush=True)
    return count==16 and hints>0

def one(n):
    precheck();key,c=plan()[n];dest=OUT/str(c)/key
    if not pending(dest):return
    import run_eval as runner
    data=runner.lab.inventory()[key]
    # Only output paths change. The scorer entry point delegates to the original score.py.
    runner.lab.ROOT=WORK
    with corrected.active(),middleware.listen(dest/'proxy.jsonl',c) as url:
        runner.run(data,c,'corrected',url)

def queue():
    import queue_runs
    audit()
    for n,(key,c) in enumerate(plan()):
        folder=OUT/str(c)/key
        if not pending(folder):continue
        queue_runs.admission(c)
        print('START corrected',n+1,key,c,flush=True)
        sp.run([sys.executable,'-B','-X','utf8','-u',str(Path(__file__).resolve()),'--one',str(n)],cwd=ROOT.parent,check=True)
        print('FINISHED corrected',n+1,key,c,flush=True)
        if not v.decode(v.read(folder/'usage.json'))['token_usages']:raise RuntimeError('No inference')
    return audit()
if __name__=='__main__':
    parser=argparse.ArgumentParser();group=parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--audit',action='store_true');group.add_argument('--run',action='store_true');group.add_argument('--one',type=int,choices=range(16))
    args=parser.parse_args()
    if args.one is not None:one(args.one)
    else:sys.exit(0 if (queue() if args.run else audit()) else 1)
