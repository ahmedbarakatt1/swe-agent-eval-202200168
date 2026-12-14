"""Join case-by-case trace readings and proxy records. Reject any unpaired row."""
import csv,json,re,sys
from collections import Counter
from pathlib import Path
import analyze,validate,decision
ROOT=Path(__file__).resolve().parent
OUT=ROOT/'analysis'

def notes(phase):
    with (ROOT/f'review-{phase}.tsv').open(encoding='utf8',newline='') as f:items=list(csv.DictReader(f,delimiter='\t'))
    indexed={(int(r['context']),r['task']):r for r in items}
    if len(indexed)!=len(items):raise ValueError('Duplicate review')
    return indexed

def proxy_link(records,ids,events=()):
    """The serial relay logs Ollama IDs; SDK metrics can use different IDs."""
    wire=[r['id'] for r in records]
    if not wire or not ids or len(set(wire))!=len(wire) or len(set(ids))!=len(ids):
        raise ValueError('Missing or duplicate response')
    if not all(isinstance(i,str) and i for i in wire+ids):raise ValueError('Empty response ID')
    if wire==ids:return 'exact_id'
    if set(wire).intersection(ids):raise ValueError('Partial or reordered ID match')
    # Only admit the observed, disjoint wire/SDK formats. No per-call identity claim.
    if not all(re.fullmatch(r'chatcmpl-[A-Z2-7]{26}',i) for i in wire):raise ValueError('Unknown relay IDs')
    if not all(re.fullmatch(r'chatcmpl-[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}',i) for i in ids):
        raise ValueError('Unknown SDK IDs')
    turns=[r['turns_in_request'] for r in records]
    if turns[0]!=2 or any(a>=b for a,b in zip(turns,turns[1:])):raise ValueError('Invalid relay order')
    if len(wire)!=len(ids):
        # Count only explicit parser feedback immediately after a truncated request.
        feedback=[i for i,e in enumerate(events) if i>=2 and e['kind']=='MessageEvent'
                  and e['source']=='user' and e.get('llm_response_id') is None
                  and e['llm_message']['content'][0]['text']=="Missing required parameters for function 'shell': {'command'}"]
        gaps=[a for a,b,r in zip(turns,turns[1:],records) if b==a+1 and r['finish_reason']=='length']
        if not gaps or gaps!=feedback or len(wire)-len(ids)!=len(gaps):
            raise ValueError('Unexplained proxy / SDK count discrepancy')
        return 'episode_only_usage_gap'
    return 'episode_order_only'

def check_proxy(records,ids,ctx,events=()):
    link=proxy_link(records,ids,events)
    for s in records:
        changed=s['request_sha256']!=s['forwarded_sha256']
        if s['triggered'] is not changed or s['status']!=200 or s['context']!=ctx:raise ValueError('Inconsistent proxy receipt')
        if not all(re.fullmatch('[a-f0-9]{64}',s[k+'_sha256']) for k in ('request','forwarded','response')):raise ValueError('Digest format')
    return sum(s['triggered'] for s in records),link

def enrich(row,book):
    path=ROOT/row['trajectory'];events=analyze.events(path)
    note=book[(row['context'],row['task'])];lines=list(map(int,note['lines'].split(';')))
    if not lines or min(lines)<3 or max(lines)>len(events) or not note['observation']:raise ValueError('Invalid annotation')
    turns=json.loads(path.with_name('usage.json').read_bytes())['token_usages']
    hints=0
    extra={}
    if row['phase'] in ('intervention','corrected'):
        receipts=analyze.events(path.with_name('proxy.jsonl'))
        ids=[u['response_id'] for u in turns]
        hints,extra['proxy_link']=check_proxy(receipts,ids,row['context'],events)
        extra.update(relay_calls=len(receipts),usage_gap=len(receipts)-len(ids))
    errors=decision.lookup_errors(events)
    return dict(row,interpretation=note['interpretation'],observation=note['observation'],review_lines=note['lines'],
                reference='../'+row['trajectory']+'#L'+str(lines[0]),lookup_errors=len(errors),lookup_lines=';'.join(map(str,errors)),hints=hints,
                calls=len(turns),empty=int(row['candidate_bytes']==0),**extra)

def pairs(rows):
    for phase in validate.PHASES:analyze.require_phase(rows,phase)
    after={(r['task'],r['context']):r for r in rows if r['phase']=='intervention'}
    changes=[]
    for r in rows:
        if r['phase']!='baseline':continue
        other=after[(r['task'],r['context'])]
        changes.append(dict(task=r['task'],context=r['context'],track=r['track'],before=r['failure'],after=other['failure'],
            **{'delta_'+f:round(other[f]-r[f],4) for f in ('resolved','actions','agent_seconds','prompt','completion','lookup_errors','empty')}))
    return changes

def table(path,rows,fields):
    with path.open('w',encoding='utf8',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(fields),lineterminator='\n');writer.writeheader();writer.writerows(rows)

def main(baseline_only):
    rows,audit=analyze.collect();analyze.require_phase(rows,'baseline')
    if baseline_only and len(rows)!=16:raise ValueError('Baseline-only export is for the pre-intervention checkpoint')
    if not baseline_only:analyze.require_phase(rows,'intervention')
    seal=decision.verify()
    books={phase:notes(phase) for phase in sorted(set(r['phase'] for r in rows))}
    if any(len(b)!=16 for b in books.values()):raise ValueError('Review coverage')
    data=[enrich(row,books[row['phase']]) for row in rows]
    if not baseline_only:
        for row in data:
            if row['phase']=='baseline':row.update(proxy_link='not_applicable',relay_calls=None,usage_gap=None)
    groups=[]
    for phase in books:
        for context in (24576,32768,'both'):
            for track in ('lite','live','both'):
                subset=[r for r in data if r['phase']==phase and context in (r['context'],'both') and track in (r['track'],'both')]
                summary=analyze.summary(subset)
                for key in ('empty','lookup_errors','hints','calls','actions','observations'):summary[key]=sum(r[key] for r in subset)
                summary['hints_received']=sum(r['hints']>0 for r in subset)
                summary['over_256']=sum(r['peak_completion']>256 for r in subset)
                summary['episodes_with_lookup_error']=sum(r['lookup_errors']>0 for r in subset)
                summary['review']=dict(Counter(r['interpretation'] for r in subset))
                groups.append(dict(phase=phase,context=context,track=track,**summary))
    out=ROOT/'baseline-audit' if baseline_only else OUT
    out.mkdir(exist_ok=True)
    table(out/'metrics.csv',data,data[0]);table(out/'failure_taxonomy.csv',[r for r in data if not r['resolved']],data[0])
    if not baseline_only:
        changes=pairs(data);table(out/'paired_deltas.csv',changes,changes[0])
    report=dict(audit,partial=bool(audit['missing']),decision_sha256=seal,groups=groups)
    (out/'summary.json').write_bytes((json.dumps(report,indent=2)+'\n').encode())
    for group in groups:
        if group['track']=='both':print(group)
if __name__=='__main__':main('--baseline' in sys.argv)
