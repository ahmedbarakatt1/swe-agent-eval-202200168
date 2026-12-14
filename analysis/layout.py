"""Materialize or verify the rubric-facing copies. Never modify a recorded episode."""
import argparse
import json
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
P = BASE / 'paired'


def mirrors(raw=True):
    for target, name in {
        'manifests/assigned_instances.json':'assigned_instances.json',
        'harness/docker-compose.yml':'docker-compose.yml',
        'harness/Modelfile':'Modelfile.instruct',
        'harness/Modelfile.32k':'Modelfile.instruct.32k',
        'harness/Dockerfile':'Dockerfile',
        'intervention/middleware.py':'middleware.py',
        'intervention/corrected.py':'corrected.py',
    }.items():
        yield target, (P/name).read_bytes()
    data = json.loads((P/'live_repo_manifest.json').read_bytes())
    # The original acquisition script reads tasks, while the runner consumes instances.
    cols = ('pr_url','base_commit','merge_commit','merged_at','test_command')
    data['tasks'] = [dict(id=i['instance_id'],pr=int(i['pr_url'].split('/')[-1]),
                          **{k:i[k] for k in cols}) for i in data['instances']]
    yield 'manifests/live_repo_manifest.json', (json.dumps(data,ensure_ascii=False,indent=2)+'\n').encode()
    if raw:
        for folder,target in [('results/baseline','baseline'),('results/intervention','inactive'),
                              ('replication/results/corrected','intervention')]:
            source=P/folder
            if len(list(source.glob('*/*/complete.json'))) != 16:
                raise ValueError('Incomplete phase: '+folder)
            for f in sorted(source.rglob('*')):
                if f.is_file():
                    yield 'results/'+target+'/'+f.relative_to(source).as_posix(), f.read_bytes()


def verify(create=False,raw=True):
    expected=set()
    for name,content in mirrors(raw):
        f=BASE/name
        if name.startswith('results/'):expected.add(f)
        if create and not f.exists():
            f.parent.mkdir(parents=True,exist_ok=True)
            with f.open('xb') as sink:sink.write(content)
        if not f.is_file() or f.read_bytes()!=content:
            raise ValueError('Missing or changed mirror: '+name)
    if raw:
        actual={f for f in (BASE/'results').rglob('*') if f.is_file() and f!=BASE/'results/README.md'}
        if actual!=expected:raise ValueError('Unexpected results files: '+str(actual-expected))
        print('Byte-identical episode files in results/:',len(expected))


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--create',action='store_true')
    ap.add_argument('--setup-only',action='store_true')
    args=ap.parse_args()
    verify(args.create,not args.setup_only)
