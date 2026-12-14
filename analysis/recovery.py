"""Retrospective diagnostic only. This code never supplies information to the agent."""
from pathlib import Path
from collections import Counter
import argparse,json,re,shlex,sys
HERE=Path(__file__).resolve().parent
PAIR=HERE.parent/'paired'
sys.path.insert(0,str(PAIR))
import analyze, decision, middleware, replicate, validate


def next_outcome(events,line,paths):
    """One-based physical observation line -> next action and its matching observation."""
    next_steps=[(i,e) for i,e in enumerate(events,1) if i>line and e.get('kind')=='ActionEvent']
    r:dict=dict(action_line=None,observation_line=None,outcome='terminal',reference='')
    if not next_steps:return r
    i,a=next_steps[0];r['action_line']=i
    matched=[(n,e) for n,e in enumerate(events,1) if n>i and e.get('kind')=='ObservationEvent'
             and e['action_id']==a['id'] and a.get('tool_call_id')==e.get('tool_call_id')]
    if len(matched)!=1:raise ValueError('Unmatched action')
    n,e=matched[0];r['observation_line']=n
    command=a['action'].get('command','').strip()
    obs=e['observation'];r['outcome']='nonlookup'
    if a['tool_name']!='shell' or not middleware.LOOKUP.match(command):return r
    if obs['is_error']:
        r['outcome']='miss';return r
    r['outcome']='other_success'
    body='\n'.join(p.get('text','') for p in obs['content']).partition('\n')[2].strip()
    if not body or not re.match(r'^(?:(?:git\s+)?grep|rg|cat|head|tail)\s',command):return r
    if any(x in command for x in ('||','&&',';','`','$(','>','\n')):return r
    if re.search(r'^(?:cat|grep|rg|head|tail|fatal|error):',body,re.M):return r
    if re.search(r'\s-(?:[a-zA-Z]*[lLcq]|-files-with(?:out)?-match)(?:\s|$)',command):return r
    # This is a conservative recognizer for the stored traces, not a shell interpreter.
    try:
        lexer=shlex.shlex(command,posix=True,punctuation_chars='|')
        lexer.whitespace_split=True;lexer.commenters=''
        tokens=list(lexer)
    except ValueError:return r
    cuts=[i for i,t in enumerate(tokens) if t=='|']
    if any(i+1>=len(tokens) or tokens[i+1] not in ('grep','head','tail') for i in cuts):return r
    words=tokens[:cuts[0]] if cuts else tokens
    first=shlex.join(words)
    if words[0]=='git':words=words[1:]
    args=[w for w in words[1:] if not w.startswith('-')]
    has_file=len(args)>=(2 if words[0] in ('grep','rg') else 1)
    for path in paths:
        literal=r'(?:/work/|\./)?'+re.escape(path)
        direct=re.search(r'''\s['"]?'''+literal+r'''['"]?$''',first)
        printed=re.search(r'^'+literal+r':\d+:[^\n]*[a-zA-Z_]',body,re.M)
        # Plain filename lists, an echoed path and empty grep results are insufficient.
        if printed or (has_file and direct and re.search('[a-zA-Z_]',body) and body!=path):
            r.update(outcome='reference_hit',reference=path);break
    return r


def latency(events,paths):
    """Elapsed typed actions, first failed lookup to first observed reference read."""
    misses=decision.lookup_errors(events)
    if not misses:return None,None,None,''
    start=misses[0]
    step=sum(e['kind']=='ActionEvent' for e in events[:start])
    cursor=start
    for elapsed in range(1,7):
        row=next_outcome(events,cursor,paths)
        if row['outcome']=='terminal':break
        cursor=row['observation_line']
        if row['outcome']=='reference_hit':return step,elapsed,cursor,row['reference']
    return step,None,None,''


def compare_latency(a,b):
    """Positive direction is faster with correction; no p-values in this design."""
    if a[0] is None and b[0] is None:return 'neither'
    if a[0] is None or b[0] is None:return 'asymmetric'
    if max(a[0],b[0])>=6:return 'terminal'
    if a[1]==b[1]:return 'tie_unrecovered' if a[1] is None else 'tie_recovered'
    if a[1] is None or (b[1] is not None and b[1]<a[1]):return 'faster'
    return 'slower'


def collect():
    if not validate.accept(validate.audit(),False):raise ValueError('Incomplete original study')
    raw=(HERE/'reference_paths.json').read_bytes()
    if validate.sha(raw)!='4c71a015883118b6e9d5ef05c2ae707681f8f8dec2d71cbe1e72e79717229211':
        raise ValueError('Retrospective reference changed')
    refs=json.loads(raw);out=[];pairs=[]
    for key,c in replicate.plan():
        corrected=replicate.OUT/str(c)/key
        if not (corrected/'complete.json').exists():break
        pair={'task':key,'context':c};times={}
        for phase in ('baseline','intervention','corrected'):
            folder=corrected if phase=='corrected' else PAIR/'results'/phase/str(c)/key
            ev=analyze.events(folder/'events.jsonl')
            proxy=analyze.events(folder/'proxy.jsonl') if phase!='baseline' else []
            hit={w['turns_in_request'] for w in proxy if w['triggered']}
            misses=decision.lookup_errors(ev)
            if not hit.issubset(misses):raise ValueError('Inconsistent exposure')
            times[phase]=latency(ev,refs[key]['paths'])
            for label,value in zip(('miss_step','elapsed','read_line','source'),times[phase],strict=True):
                pair[phase+'_'+label]=value
            for i,line in enumerate(misses or [None]):
                data=next_outcome(ev,line,refs[key]['paths']) if line else dict(action_line=None,observation_line=None,outcome='no_miss',reference='')
                out.append(dict(task=key,context=c,phase=phase,miss_number=i+1 if line else 0,
                    miss_line=line,changed=int(line in hit),**data))
        pair['corrected_vs_baseline']=compare_latency(times['baseline'],times['corrected'])
        pairs.append(pair)
    return out,pairs


def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--write',action='store_true');ap.add_argument('--preview',action='store_true')
    args=ap.parse_args();rows,pairs=collect()
    if not rows:raise ValueError('No completed pairs')
    n=sum(r['phase']=='corrected' and r['miss_number']<=1 for r in rows)
    print('Matched cells:',n,'of 16. Exploratory, not part of scoring.')
    for arm in ('baseline','intervention','corrected'):
        data=[r for r in rows if r['phase']==arm]
        print(arm,'first',dict(Counter(r['outcome'] for r in data if r['miss_number']<=1)),
              'all',dict(Counter(r['outcome'] for r in data if r['miss_number'])))
    for c in (24576,32768):
        print(c,dict(Counter(p['corrected_vs_baseline'] for p in pairs if p['context']==c)))
    if args.preview:return
    if n!=16 or not replicate.audit():raise ValueError('Refusing partial export')
    import study
    if study.SEAL.read_bytes()!=study.encoded(study.inventory()):raise ValueError('Evidence inventory changed')
    for name,data in [('recovery.csv',rows),('recovery_pairs.csv',pairs)]:
        dest=HERE/name;raw=study.table(data,data[0])
        if args.write:dest.write_bytes(raw)
        if dest.read_bytes()!=raw:raise ValueError('Recovery analysis drift: '+name)

if __name__=='__main__':main()
