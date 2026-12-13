"""Freeze one feedback policy only if the complete baseline supports it."""
from collections import Counter
from pathlib import Path
import json,sys
import analyze,validate,middleware
ROOT=Path(__file__).resolve().parent
FILE=ROOT/'decision.json'
SEAL=ROOT/'decision.sha256'

def lookup_errors(events):
    actions={e['id']:e for e in events if e['kind']=='ActionEvent'}
    lines=[]
    for n,e in enumerate(events,1):
        if e['kind']!='ObservationEvent' or not e['observation'].get('is_error'):continue
        a=actions[e['action_id']]
        if a['tool_name']=='shell' and middleware.LOOKUP.match(a['action']['command'].strip()):lines.append(n)
    return lines

def eligible(rows,hits):
    counts=Counter(r['failure'] for r in rows if not r['resolved'])
    dominant=counts.pop('shell_error_no_diff',0)
    covered=sum(bool(hit) and row['failure']=='shell_error_no_diff' for row,hit in zip(rows,hits,strict=True))
    return dominant>max(counts.values(),default=0) and 2*covered>dominant

def build(rows):
    baseline=[r for r in rows if r['phase']=='baseline']
    analyze.require_phase(baseline,'baseline')
    links={r['trajectory']:lookup_errors(analyze.events(ROOT/r['trajectory'])) for r in baseline}
    if not eligible(baseline,list(links.values())):
        raise ValueError('Lookup feedback not supported by complete baseline; review instead of launching')
    frozen=[ROOT/name for name in ('middleware.py','decision.py','queue_runs.py','analyze.py')]
    frozen.extend(sorted(f for f in (ROOT/'results/baseline').rglob('*') if f.is_file()))
    return dict(policy='lookup-recovery-v1',selection='Shell errors with no final diff are the unique modal failure; more than half of that group includes a failed lookup. A lookup miss does not prove a bad path.',
        mechanism='Only append a path-discovery reminder to the latest failed shell lookup. Do not change sampling, actions, iteration limit or grading.',
        hypothesis='Fewer empty candidates and fewer failed lookups per episode; task resolution is the primary outcome.',
        exploratory=True,development='Candidate designed after inspecting a partial baseline. Final selection is conditional on all baseline episodes; no intervention outcomes used.',
        baseline=analyze.summary(baseline),lookup_error_lines=links,hint=middleware.HINT,
        sha256={f.relative_to(ROOT).as_posix():validate.sha(f.read_bytes()) for f in frozen})

def encode(data):return (json.dumps(data,sort_keys=True,indent=2)+'\n').encode()

def verify():
    raw=FILE.read_bytes()
    if validate.sha(raw)!=SEAL.read_text().strip():raise ValueError('Decision seal changed')
    rows,audit=analyze.collect()
    if raw!=encode(build(rows)):raise ValueError('Decision disagrees with baseline, queue or policy')
    return validate.sha(raw)

def freeze():
    if (ROOT/'results/intervention').exists():raise ValueError('Decision must precede intervention')
    rows,audit=analyze.collect();raw=encode(build(rows))
    with FILE.open('xb') as f:f.write(raw)
    with SEAL.open('xb') as f:f.write((validate.sha(raw)+'\n').encode())
    return verify()

if __name__=='__main__':print(verify() if '--verify' in sys.argv else freeze())
