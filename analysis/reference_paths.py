"""Build a post-hoc localization key strictly from the already scored control patches.
No code in the inference or grading path imports this module or reads its output.
"""
from pathlib import Path
import hashlib,json,re,sys
ROOT=Path(__file__).resolve().parents[1]
PAIR=ROOT/'paired'
OUT=ROOT/'analysis'/'reference_paths.json'


def build():
    sys.path.insert(0,str(PAIR))
    import bootstrap as b
    import duckdb
    parquet=b.CACHE/'lite.parquet'
    if b.sha(parquet.read_bytes())!=b.SHA:raise ValueError('Parquet drift')
    with duckdb.connect(config={'threads':1}) as db:
        lite=dict(db.execute('SELECT instance_id,patch FROM read_parquet(?)',[str(parquet)]).fetchall())
    table={}
    for file in ('assigned_instances','live_repo_manifest'):
        for row in json.loads((PAIR/(file+'.json')).read_bytes())['instances']:
            key=row['instance_id'];controls=PAIR/'controls'/key
            if file=='assigned_instances':
                patch=lite[key].encode()
                expected=json.loads((controls/'known/input.json').read_bytes())['source_sha256']
            else:
                patch=b.git('diff','--binary',row['base_commit'],row['merge_commit'],'--','sqlglot/')
                expected=json.loads((controls/'positive/grade.json').read_bytes())['patch_sha256']
            paths=re.findall(r'^\+\+\+ b/(.+)$',patch.decode(),re.MULTILINE)
            if hashlib.sha256(patch).hexdigest()!=expected or not paths or key in table:
                raise ValueError('Unexpected control: '+key)
            table[key]=dict(control_sha256=expected,paths=paths)
    if len(table)!=8:raise ValueError('Expected exactly eight tasks')
    return (json.dumps(table,sort_keys=True,indent=2)+'\n').encode()

if __name__=='__main__':
    data=build()
    if '--create' in sys.argv:
        with OUT.open('xb') as f:f.write(data)
    if OUT.read_bytes()!=data:raise ValueError('Post-hoc reference key drift')
    print('Matched all eight reference source SHA-256 values and path sets.')
