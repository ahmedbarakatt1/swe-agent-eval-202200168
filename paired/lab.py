"""Fresh unprivileged, offline and mount-free (except tmpfs) worktrees for both tracks."""
from contextlib import contextmanager
import json,re,shlex,subprocess as sp,time,uuid
from pathlib import Path
from bootstrap import ROOT,git,sha
import probe
D=probe.DOCKER
SQL_IMAGE='sw403-click:grader-v3'
SNAP={}
PATH='export PATH=/opt/miniconda3/envs/testbed/bin:/opt/miniconda3/bin:$PATH PYTHONPATH=/work; '

def live(i):return i['repo']=='tobymao/sqlglot'
def module(i):return i['repo'].split('/')[-1]
def inventory():
    cases=probe.items()
    for t in json.loads((ROOT/'live_repo_manifest.json').read_bytes())['instances']:cases[t['instance_id']]=t
    if len(cases)!=8:raise ValueError('Need eight unique IDs')
    return cases

def plan(rows):
    keys=list(rows); order=[x for pair in zip(keys[:4],keys[4:]) for x in pair]
    return [(k,c) for j,k in enumerate(order) for c in ((24576,32768) if j%2==0 else (32768,24576))]

def image(i):return SQL_IMAGE if live(i) else probe.image_ref(i)
def cmd(cid,script,data=b'',limit=60,check=True):
    x=sp.run(D+['exec','-i',cid,'timeout','-k','4',str(limit),'bash','-c',PATH+script],input=data,stdout=sp.PIPE,stderr=sp.STDOUT,timeout=limit+20)
    if check and x.returncode:raise RuntimeError(x.stdout[-1500:].decode('utf8','replace'))
    return x

def source(i):
    base=i['base_commit'];assert re.fullmatch('[0-9a-f]{40}',base)
    if live(i):return git('archive','--format=tar',base),git('rev-parse',base+'^{tree}').strip().decode()
    # A separate read-only exporter sees upstream history. Agent and grader do not.
    script=f'''set -eo pipefail
    export GIT_INDEX_FILE=/tmp/export
    git -c safe.directory=/testbed -C /testbed read-tree {base}
    git -c safe.directory=/testbed -C /testbed checkout-index --prefix=/work/ -a
    git -c safe.directory=/testbed -C /testbed rev-parse {base}^{{tree}} >&2
    tar -cf - -C /work .'''
    r=sp.run(D+['run','--rm','--pull=never',*probe.flags,image(i),'-c',script],capture_output=True,timeout=120)
    if r.returncode:raise RuntimeError(r.stderr[-1200:])
    return r.stdout,r.stderr.decode().strip().splitlines()[-1]

@contextmanager
def box(i):
    data,expected=source(i)
    extra=[] if live(i) else ['--tmpfs=/testbed:rw,nosuid,nodev,uid=10001,gid=10001,size=8m']
    cid=sp.check_output(D+['run','--pull=never','-d','--name','sw403-pair-'+uuid.uuid4().hex,*probe.flags,*extra,image(i),'-c','exec sleep 3600'],text=True,timeout=60).strip()
    try:
        cmd(cid,'tar --no-same-owner -xf -',data,120)
        # An uninitialized submodule is an empty directory plus a Git index entry.
        restore=':'
        if live(i):
            entry=git('ls-tree',i['base_commit'],'--','sqlglot-integration-tests').decode().strip()
            if not re.fullmatch(r'160000 commit [a-f0-9]{40}\tsqlglot-integration-tests',entry):raise ValueError(entry)
            restore='git update-index --add --cacheinfo 160000,'+entry.split()[2]+',sqlglot-integration-tests'
        out=cmd(cid,f'''set -e; test ! -e /testbed/.git; test ! -S /var/run/docker.sock; test "$(id -u)" = 10001
        git init -q; git add -f -A; {restore}; git write-tree; git -c user.name=fixture -c user.email=fixture@invalid.local commit -qm base; git rev-parse HEAD''',limit=120).stdout.decode().splitlines()
        if out[-2]!=expected:raise ValueError((i['instance_id'],expected,out[-2]))
        SNAP[cid]=out[-1];yield cid
    finally:
        SNAP.pop(cid,None);sp.run(D+['rm','-f',cid],stdout=sp.DEVNULL,check=True,timeout=45)

def diff(cid):
    return cmd(cid,'git add -N . && git --no-pager diff --no-ext-diff --no-textconv --binary '+SNAP[cid]+' --').stdout

def allowed(path,package):
    return bool(re.fullmatch(re.escape(package)+r'/(?:[a-zA-Z_0-9]+/)*[a-zA-Z_0-9]+\.py',path)) and not any(s in ('tests','test') or s.startswith('test_') for s in path.split('/'))

def hidden(i):
    if not live(i):return i['test_patch'].encode()
    b=git('diff','--binary',i['base_commit'],i['merge_commit'],'--','tests/')
    if sha(b)!=i['test_patch_sha256']:raise ValueError('Withheld patch changed')
    return b

def command(i):
    if live(i):
        path=shlex.split(i['test_command'])[3];assert re.fullmatch(r'tests/[\w/]+\.py',path)
        return 'python -m pytest -q -rA --color=no --tb=short '+path
    return probe.test_command(i).replace(' bin/test ',' python bin/test ').replace('./tests/runtests.py ','python ./tests/runtests.py ').replace(' -v -- ',' -v -- -rA --color=no ')

def grade(i,patch,dest,control=False):
    dest.mkdir(parents=True,exist_ok=True);start=time.monotonic();package=module(i)
    meta={'control':control,'resolved':False,'candidate_bytes':len(patch),'patch_sha256':sha(patch),'command':command(i),'test_sha256':sha(hidden(i))}
    with box(i) as cid:
        if patch:
            r=cmd(cid,'git apply --index --whitespace=nowarn -',patch,check=False);(dest/'apply.log').write_bytes(r.stdout)
            if r.returncode:return dict(meta,status='apply rejected')
            files=cmd(cid,'git diff --cached --name-only -z').stdout.decode().rstrip('\0').split('\0')
            if not all(allowed(p,package) for p in files):return dict(meta,status='source policy')
            modes=cmd(cid,'git ls-files -s -- '+shlex.join(files)).stdout.splitlines()
            if len(modes)!=len(files) or not all(m.startswith(b'100644 ') for m in modes):return dict(meta,status='file mode policy')
        cmd(cid,'git apply --whitespace=nowarn -',hidden(i))
        imp=cmd(cid,f'''python -c 'import {package} as m; print(m.__file__); assert m.__file__.startswith("/work/")' ''',check=False)
        (dest/'import.log').write_bytes(imp.stdout)
        r=cmd(cid,meta['command'],limit=240,check=False);(dest/'tests.log').write_bytes(r.stdout)
        ok=imp.returncode==0 and r.returncode==0
        if live(i):ok=ok and bool(re.search(rb'\b[1-9]\d* passed',r.stdout[-500:]))
        meta.update(exit=r.returncode,import_exit=imp.returncode,seconds=time.monotonic()-start,tests_sha256=sha(r.stdout),status='tested' if patch else 'empty patch; tested base',resolved=bool(ok and patch and not control and live(i)))
        return meta

if __name__=='__main__':
    for k,i in inventory().items():
        if not live(i):continue
        for label,patch in [('base',b''),('positive',git('diff','--binary',i['base_commit'],i['merge_commit'],'--','sqlglot/'))]:
            folder=ROOT/'controls'/k/label
            if (folder/'grade.json').exists():continue
            result=grade(i,patch,folder,True);probe.save(folder/'grade.json',result)
            print(k,label,result,flush=True)
            if result.get('exit')!=(1 if label=='base' else 0):raise RuntimeError('Inspect control')
