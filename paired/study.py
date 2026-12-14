"""Offline synthesis. Count each task once per context and arm; never pool reruns."""
from collections import Counter
from pathlib import Path
from statistics import mean, median
import argparse, csv, io, json, sys
import analyze, compare, decision, middleware, replicate, validate

ROOT = Path(__file__).resolve().parent
OUT = ROOT.parent / 'analysis'
PHASES = ('baseline', 'intervention', 'corrected')
MIRROR = dict(baseline='baseline', intervention='inactive', corrected='intervention')
CONTEXTS = (24576, 32768)
WEAK = {'django__django-14672', 'sympy__sympy-21171'}
SEAL = ROOT / 'evidence-sha256.json'


def exposure(wire, misses):
    """Match by serial message count, not the unrelated SDK and Ollama IDs."""
    candidates = [s['turns_in_request'] for s in wire if s['turns_in_request'] in misses]
    changed = [s['turns_in_request'] for s in wire if s['triggered']]
    if not set(changed).issubset(candidates):
        raise ValueError('Hint not accounted for by a failed lookup')
    return len(candidates), ';'.join(map(str, changed))


def phase_rows(phase):
    if phase not in PHASES:
        raise ValueError('Unknown arm')
    base = replicate.OUT if phase == 'corrected' else ROOT / 'results' / phase
    book = compare.notes(phase)
    plan = replicate.plan()
    if set(book) != {(c, key) for key, c in plan}:
        raise ValueError('Unpaired annotations')
    output = []
    for key, c in plan:
        folder = base / str(c) / key
        r = compare.enrich(analyze.measures(folder), book)
        if (r['phase'], r['context'], r['task']) != (phase, c, key):
            raise ValueError('Mislabeled cell')
        events = analyze.events(folder / 'events.jsonl')
        shell = [e['action']['command'].strip() for e in events
                 if e['kind'] == 'ActionEvent' and e['tool_name'] == 'shell']
        wire = analyze.events(folder / 'proxy.jsonl') if phase != 'baseline' else []
        if not wire:
            r.update(proxy_link='not_applicable', relay_calls=None, usage_gap=None)
        eligible, lines = exposure(wire,decision.lookup_errors(events))
        r.update(eligible=eligible if wire else None, hint_after_lines=lines)
        r.update(shell=len(shell), lookups=sum(bool(middleware.LOOKUP.match(x)) for x in shell),
                 feedback=sum(e['source'] == 'user' for e in events) - 1,
                 limits=int(any(e.get('code') == 'MaxIterationsReached' for e in events)),
                 length_finishes=sum(w['finish_reason'] == 'length' for w in wire) if wire else None,
                 length_calls=';'.join(str(i) for i,w in enumerate(wire,1) if w['finish_reason']=='length'),
                 hint_calls=';'.join(str(i) for i,w in enumerate(wire,1) if w['triggered']),
                 exposed=int(r['hints'] > 0), over_256=int(r['peak_completion'] > 256),
                 modal_with_miss=int(r['failure'] == 'shell_error_no_diff' and r['lookup_errors'] > 0))
        r['trajectory'] = 'paired/' + r['trajectory']
        r['reference'] = '../' + r['trajectory'] + '#L' + r['review_lines'].split(';')[0]
        r['action_indices'] = ';'.join(str(sum(e['kind']=='ActionEvent' for e in events[:int(n)]))
                                       for n in r['review_lines'].split(';'))
        output.append(r)
    return output


def group(rows):
    if len({r['phase'] for r in rows}) != 1:
        raise ValueError('Do not pool phases')
    result = analyze.summary(rows)
    for field in ('shell','lookups','limits','feedback','lookup_errors','modal_with_miss',
                  'actions','observations','calls','hints','exposed','over_256','empty',
                  'length_finishes','relay_calls','usage_gap','eligible'):
        values = [r[field] for r in rows]
        result[field] = None if None in values else sum(values)
    result.update(miss_per_shell=result['lookup_errors']/result['shell'] if result['shell'] else None,
                  miss_per_lookup=result['lookup_errors']/result['lookups'] if result['lookups'] else None,
                  with_misses=sum(r['lookup_errors'] > 0 for r in rows),
                  seconds=round(sum(r['agent_seconds'] for r in rows),4),
                  tested=sum(r['exit'] is not None for r in rows),
                  interpretations=dict(Counter(r['interpretation'] for r in rows)))
    return result


def delta(a,b):
    fields=('resolved','actions','agent_seconds','prompt','completion','lookup_errors','empty','shell','lookups')
    return dict(task=a['task'],track=a['track'],before=a['failure'],after=b['failure'],
                **{'delta_'+k:round(b[k]-a[k],4) for k in fields})


def contrasts(rows):
    plan=replicate.plan()
    expected=[(arm,key,c) for arm in PHASES for key,c in plan]
    observed=[(r['phase'],r['task'],r['context']) for r in rows]
    if observed != expected:
        raise ValueError('Missing, substituted or disordered trial')
    lookup=dict(zip(observed,rows,strict=True))
    pairs=[dict(context=c,**delta(lookup['baseline',key,c],lookup['corrected',key,c])) for key,c in plan]
    contexts=[dict(phase=arm,**delta(lookup[arm,key,24576],lookup[arm,key,32768]))
              for arm in PHASES for key,c in plan if c==24576]
    return pairs,contexts


def changes(pairs):
    result={}
    for k in pairs[0]:
        if k.startswith('delta_'):
            v=[r[k] for r in pairs]
            result[k]=dict(lower=sum(x<0 for x in v),same=v.count(0),higher=sum(x>0 for x in v),
                           mean=round(mean(v),6),median=round(median(v),6),total=round(sum(v),4))
    return result


def inventory(root=ROOT):
    trees=('results','replication','diagnostics','controls')
    paths={f for folder in trees for f in (root/folder).rglob('*') if f.is_file() and '__pycache__' not in f.parts}
    paths.update(f for f in root.iterdir() if f.is_file() and f.name not in {SEAL.name,'REPRODUCE.md'})
    if any(f.is_symlink() for f in paths):raise ValueError('Links in evidence')
    return {f.relative_to(root).as_posix():validate.sha(f.read_bytes()) for f in sorted(paths,key=lambda p:p.as_posix())}


def encoded(obj):
    return (json.dumps(obj,sort_keys=True,indent=2,allow_nan=False)+'\n').encode()


def table(rows, fields):
    stream=io.StringIO(newline='')
    writer=csv.DictWriter(stream,fieldnames=list(fields),lineterminator='\n',extrasaction='ignore')
    writer.writeheader();writer.writerows(rows)
    return stream.getvalue().encode()


def index(rows):
    text=['# Evidence by episode', '', 'Each entry links a first attempt, not a new task. These are exact copies, not extra trials. The analysis reads `paired/`. **intervention** here means the corrected, active implementation (`phase=corrected`). **inactive** is the earlier attempted relay (`phase=intervention`), which changed no requests. A zero-byte patch means no edit survived; a policy rejection has a grade but no test log. Numbers link to JSONL lines, starting at 1. Notes are AI-assisted readings for student review, not claims of human sign-off.', '', '[Metrics](../analysis/metrics.csv) · [Failure classifications](../analysis/failure_taxonomy.csv) · [Controls](../paired/controls/) · [Checksums of original files](../paired/evidence-sha256.json)', '']
    for arm in PHASES:
        label=MIRROR[arm]
        text.extend([f'## {label.title()}','', '|Window|Issue|Evidence lines|Patch|Grade|Suite|Relay calls changed|Interpretation|','|---:|---|---|---:|---|---|---|---|'])
        for r in rows:
            if r['phase']!=arm:continue
            path=f"{label}/{r['context']}/{r['task']}"
            refs=' '.join(f'[{n}]({path}/events.jsonl#L{n})' for n in r['review_lines'].split(';'))
            test=f'[log]({path}/grader/tests.log)' if r['exit'] is not None else 'not run'
            hint=f"[{r['hint_calls'] or 'none'}]({path}/proxy.jsonl)" if arm!='baseline' else '—'
            note=r['observation'].replace('|','&#124;')
            text.append(f"|{r['context']}|[{r['task']}]({path}/)|{refs}|[{r['candidate_bytes']} B]({path}/candidate.patch)|[{r['failure']}]({path}/complete.json)|{test}|{hint}|{note}|")
        text.append('')
    return ('\n'.join(text)+'\n').encode()


def exports(rows):
    pairs,contexts=contrasts(rows)
    summary={'arms':{},'corrected_minus_baseline':changes(pairs),'32768_minus_24576':{}}
    for arm in PHASES:
        subset=[r for r in rows if r['phase']==arm]
        summary['arms'][arm]=dict(all=group(subset),
            by_context={str(c):group([r for r in subset if r['context']==c]) for c in CONTEXTS},
            by_track={t:group([r for r in subset if r['track']==t]) for t in ('live','lite')},
            without_django_sympy=group([r for r in subset if r['task'] not in WEAK]))
        summary['32768_minus_24576'][arm]=changes([r for r in contexts if r['phase']==arm])
    taxonomy='phase context task track failure evidence lines interpretation observation review_lines action_indices trajectory reference lookup_lines hint_calls hint_after_lines length_calls grader exit candidate_bytes'.split()
    return {OUT/'metrics.csv':table(rows,rows[0]),
            OUT/'failure_taxonomy.csv':table([r for r in rows if not r['resolved']],taxonomy),
            OUT/'paired_deltas.csv':table(pairs,pairs[0]), OUT/'context_deltas.csv':table(contexts,contexts[0]),
            OUT/'summary.json':encoded(summary), ROOT.parent/'results/README.md':index(rows)}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    flags=parser.add_mutually_exclusive_group()
    for mode in ('check','write','seal'):flags.add_argument('--'+mode,action='store_true')
    options=parser.parse_args()
    sys.path.insert(0,str(OUT))
    import layout
    files=inventory()
    if not options.seal and SEAL.read_bytes()!=encoded(files):
        raise ValueError('Evidence inventory changed; use an unmodified checkout')
    if not replicate.audit():raise ValueError('Correction incomplete or inactive')
    rows=[row for arm in PHASES for row in phase_rows(arm)]
    layout.verify()
    outputs=exports(rows)
    if options.seal:
        with SEAL.open('xb') as f:f.write(encoded(files))
    for path,content in outputs.items():
        if options.write or options.seal:path.write_bytes(content)
        elif path.read_bytes()!=content:raise ValueError('Derived file changed: '+str(path))
    print(f'Verified {len(files)} sealed files; {len(rows)} episodes; {len(outputs)} deterministic outputs.')


if __name__=='__main__':main()
