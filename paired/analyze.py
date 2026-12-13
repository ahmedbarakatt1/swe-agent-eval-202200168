"""Read first-attempt logs only. No model or grader is called here."""
from pathlib import Path
from collections import Counter
from statistics import mean
import json, csv, re, sys, hashlib
import validate
ROOT=Path(__file__).resolve().parent

def events(path):
    return [json.loads(l) for l in path.read_bytes().splitlines()]

def diagnostic(ev,grade):
    acts=[(n,e) for n,e in enumerate(ev,1) if e.get('kind')=='ActionEvent']
    commands=[(n,e.get('action',{}).get('command','').strip()) for n,e in acts if e.get('tool_name')=='shell']
    repeated=[n for j,(n,c) in enumerate(commands) if c and c in [x for _,x in commands[:j]]]
    failed=[n for n,e in enumerate(ev,1) if e.get('kind')=='ObservationEvent' and e.get('observation',{}).get('is_error')]
    evidence=[n for n,_ in acts]; reason='';label=''
    if grade['resolved']:return 'resolved','',[]
    if grade['status'] in ('source policy','file mode policy'):
        label='out_of_scope';reason='Rejected file path or mode; inspect candidate.patch'
    elif grade['status']=='apply rejected':
        label='apply_error';reason='Grader could not apply candidate.patch'
    elif grade.get('exit')==124:
        label='grader_timeout';reason='Independent tests exceeded timeout'
    elif grade.get('candidate_bytes'):
        label='import_failed' if grade.get('import_exit') else ('tests_failed' if grade.get('exit') else 'verification_incomplete')
        reason='Check grader/import.log, grader/tests.log and named verdict where available'
    elif not acts:
        label='no_action';reason='No typed ActionEvent';evidence=[len(ev)]
    elif repeated:
        label='repeat_no_diff';reason='Shell command repeated literally without a final diff';evidence=repeated
    elif failed:
        label='shell_error_no_diff';reason='Shell observation marked as error and no final diff; may include expected reproduction failures';evidence=failed
    elif any(e.get('code')=='MaxIterationsReached' for e in ev):
        label='budget_no_diff';reason='Iteration limit, empty diff';evidence=[len(ev)]
    else:
        label='ended_no_diff';reason='Episode ended without a captured patch'
    return label,reason,evidence

def measures(folder):
    info=json.loads((folder/'complete.json').read_bytes());g=info['grade'];usage=json.loads((folder/'usage.json').read_bytes());totals=usage['accumulated_token_usage']
    ev=events(folder/'events.jsonl');kind,detail,lines=diagnostic(ev,g)
    return dict(phase=info['phase'],context=info['context'],task=info['key'],track='live' if info['key'].startswith('sqlglot-') else 'lite',resolved=int(g['resolved']),actions=info['actions'],observations=info['observations'],agent_seconds=round(info['agent_seconds'],4),prompt=totals['prompt_tokens'],completion=totals['completion_tokens'],peak_prompt=max(x['prompt_tokens'] for x in usage['token_usages']),peak_completion=max(x['completion_tokens'] for x in usage['token_usages']),candidate_bytes=g['candidate_bytes'],status=info['status'],grader=g['status'],exit=g.get('exit'),failure=kind,evidence=detail,lines=';'.join(map(str,lines)),trajectory=(folder/'events.jsonl').relative_to(ROOT).as_posix())

def summary(rows):
    if not rows:raise ValueError('No episodes')
    success=[r for r in rows if r['resolved']]
    return dict(n=len(rows),solved=len(success),pass_at_1=len(success)/len(rows),mean_actions=mean(r['actions'] for r in rows),mean_steps_to_completion=mean(r['actions'] for r in success) if success else None,prompt=sum(r['prompt'] for r in rows),completion=sum(r['completion'] for r in rows),mean_seconds=mean(r['agent_seconds'] for r in rows),max_prompt=max(r['peak_prompt'] for r in rows),max_completion=max(r['peak_completion'] for r in rows),failures=dict(Counter(r['failure'] for r in rows if not r['resolved'])))

def collect():
    audit=validate.audit()
    if audit['invalid']:raise ValueError(audit['invalid'])
    cells=validate.plan(validate.inputs()[0]);folders=[ROOT/'results'/a/str(c)/k for a,c,k in cells]
    rows=[measures(f) for f in folders if (f/'complete.json').is_file()]
    if len(rows)!=audit['valid']:raise RuntimeError('Concurrent write; retry when idle')
    return rows,audit

def require_phase(rows,phase):
    expected=[(c,k) for p,c,k in validate.plan(validate.inputs()[0]) if p==phase]
    actual=[(r.get('context'),r.get('task')) for r in rows if r.get('phase')==phase]
    if not expected or actual!=expected:raise ValueError('Incomplete, repeated or out-of-order '+phase)

def save(rows,where,audit):
    where.mkdir(parents=True,exist_ok=True)
    for name,group in [('metrics',rows),('failure_taxonomy',[r for r in rows if not r['resolved']])]:
        with (where/(name+'.csv')).open('w',encoding='utf8',newline='') as f:
            out=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n');out.writeheader();out.writerows(group)
    stats={}
    for phase in ('baseline','intervention'):
        for c in (24576,32768):
            group=[r for r in rows if r['phase']==phase and r['context']==c]
            if group:stats[phase+'_'+str(c)]=summary(group)
    if audit['valid']!=len(rows) or audit['invalid']:raise ValueError('Invalid export')
    report=dict(audit,partial=len(rows)!=audit['expected'],groups=stats)
    (where/'summary.json').write_bytes((json.dumps(report,indent=2)+'\n').encode())
    return stats
if __name__=='__main__':
    rows,audit=collect();print('Validated',len(rows),'of',audit['expected'],'in progress',audit['incomplete'])
    for r in rows:print(r['phase'],r['context'],r['task'],r['actions'],r['failure'],r['lines'],r['agent_seconds'])
    if '--show' in sys.argv:
        for r in rows:
            print(r['trajectory'])
            for n,e in enumerate(events(ROOT/r['trajectory']),1):
                if e['kind']=='ActionEvent':print(n,e.get('tool_name'),str(e['action'].get('command',''))[:110].replace('\n',' '))
    if '--write' in sys.argv:
        if len(rows) not in (16,32):raise SystemExit('Incomplete phase')
        require_phase(rows,'baseline')
        if len(rows)==32:require_phase(rows,'intervention')
        print(save(rows,ROOT/'analysis',audit))
