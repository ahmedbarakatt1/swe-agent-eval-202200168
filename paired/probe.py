"""Offline environment diagnostic only. Accepts no predictions and never runs an agent."""
from pathlib import Path
import hashlib, json, re, subprocess as sp, sys, time, uuid
import duckdb
from checks import assess

HERE = Path(__file__).resolve().parent
from bootstrap import CACHE as INPUT
PINS = json.loads((HERE/'pins.json').read_text())
DATA_SHA = '438e281d80587aa7be470896ce410557002fde02d2ceee3e099331d308f62dd3'
DOCKER = ['docker','--context','desktop-linux']
flags = ['--network=none','--read-only','--cap-drop=ALL','--security-opt=no-new-privileges',
         '--user=10001:10001','--pids-limit=128','--memory=2g','--memory-swap=2g','--cpus=2',
         '--tmpfs=/work:rw,nosuid,nodev,uid=10001,gid=10001,size=512m',
         '--tmpfs=/tmp:rw,nosuid,nodev,size=192m','--workdir=/work','--env=HOME=/tmp',
         '--env=PYTHONDONTWRITEBYTECODE=1','--env=OPENBLAS_NUM_THREADS=1',
         '--env=OMP_NUM_THREADS=1','--env=MPLBACKEND=Agg','--env=PIP_NO_INDEX=1',
         '--env=PYTHONPATH=/work','--env=LANG=C.UTF-8','--entrypoint=/bin/bash']


def digest(data):
    return hashlib.sha256(data).hexdigest()


def save(path, value):
    with path.open('x',encoding='utf8') as f:
        json.dump(value,f,indent=2)


def items():
    data = INPUT/'lite.parquet'
    if digest(data.read_bytes()) != DATA_SHA:
        raise ValueError('Not the pinned test split')
    chosen = json.loads((HERE/'assigned_instances.json').read_text('utf8'))['instances']
    if len(chosen)!=4 or {c['instance_id'] for c in chosen}!=set(PINS):
        raise ValueError('Selection mismatch')
    cases={}
    with duckdb.connect(config={'threads':1}) as db:
        for entry in chosen:
            key=entry['instance_id']
            q=db.execute('SELECT * FROM read_parquet(?) WHERE instance_id=?',[str(data),key])
            case=dict(zip([c[0] for c in q.description],q.fetchone()))
            if any(case[k]!=entry[k] for k in ('repo','base_commit','problem_statement')):
                raise ValueError('Base or prompt mismatch')
            if not case['test_patch'] or case['test_patch'] not in case['eval_script']:
                raise ValueError('Unexpected test patch')
            cases[key]=case
    return cases


def image_ref(case):
    return case['image'].split(':')[0]+'@'+PINS[case['instance_id']]


def test_command(case):
    command=case['eval_script'].split('>>>>> Start Test Output')[1].splitlines()[1]
    prefixes={'parse_log_sphinx':'tox --current-env ', 'parse_log_seaborn':'pytest --no-header ',
              'parse_log_sympy':"PYTHONWARNINGS='ignore::UserWarning,ignore::SyntaxWarning' bin/test ",
              'parse_log_django':'./tests/runtests.py '}
    if not command.startswith(prefixes[case['log_parser']]) or re.search(r'[;&|`$<>]',command):
        raise ValueError('Unexpected test command')
    return command


def patches(case, mode):
    if mode=='pristine':return '',''
    if mode=='base':return '',case['test_patch']
    if mode=='known':return case['patch'],case['test_patch']
    raise ValueError(mode)


def run(case, mode, folder):
    folder.mkdir()
    key=case['instance_id']
    ref=image_ref(case)
    image=json.loads(sp.check_output(DOCKER+['image','inspect',ref],timeout=20))[0]
    if ref not in image['RepoDigests'] or image['Config'].get('Volumes'):
        raise ValueError('Unexpected image or volume configuration')
    source,test=patches(case,mode)
    original=test_command(case)
    cmd=original.replace(' bin/test ', ' python bin/test ').replace('./tests/runtests.py ', 'python ./tests/runtests.py ')
    if case['log_parser']=='parse_log_sphinx':
        cmd=cmd.replace(' -v -- ', ' -v -- -rA --color=no ')
    base=case['base_commit']
    if not re.fullmatch('[0-9a-f]{40}',base):
        raise ValueError('Not a commit')
    name='lite-control-'+uuid.uuid4().hex
    meta=dict(control=True,mode=mode,instance=key,base=base,ref=ref,image_id=image['Id'],flags=flags,
              source_sha256=digest(source.encode()),test_sha256=digest(test.encode()),dataset_sha256=DATA_SHA,command=cmd)
    meta.update(original_command=original,driver_sha256=digest(Path(__file__).read_bytes()),checks_sha256=digest((HERE/'checks.py').read_bytes()))
    save(folder/'input.json',meta)
    def inside(label, command, data=b'', test_run=False):
        call=DOCKER+['exec','-i',cid,'timeout','-k','5','240','bash','-c',
                     'export PATH=/opt/miniconda3/envs/testbed/bin:/opt/miniconda3/bin:$PATH\n'+command]
        res=sp.run(call,input=data,stdout=sp.PIPE,stderr=sp.STDOUT,timeout=260)
        (folder/(label+'.log')).write_bytes(res.stdout)
        if res.returncode and not test_run:
            raise RuntimeError(f'{label} exit={res.returncode}: '+res.stdout[-750:].decode('utf8','replace'))
        return res
    cid=sp.check_output(DOCKER+['run','-d','--pull=never','--name',name,*flags,ref,'-c','exec sleep 600'],text=True,timeout=60).strip()
    try:
        inside('prepare',f'''set -eo pipefail
id; test "$(id -u)" = 10001; test ! -S /var/run/docker.sock
python -V
git -c safe.directory=/testbed -C /testbed rev-parse HEAD
expected=$(git -c safe.directory=/testbed -C /testbed rev-parse {base}^{{tree}})
GIT_INDEX_FILE=/tmp/original-index git -c safe.directory=/testbed -C /testbed read-tree {base}
GIT_INDEX_FILE=/tmp/original-index git -c safe.directory=/testbed -C /testbed checkout-index --prefix=/work/ -a
git init -q; git add -f -A; actual=$(git write-tree); printf '%s %s\\n' "$expected" "$actual"; test "$expected" = "$actual"
git -c user.name=control -c user.email=control@invalid.local commit -qm fixture
git rev-list --count HEAD''')
        if source:
            inside('source','git apply --whitespace=nowarn -',source.encode())
        if test:
            inside('test-patch','git apply --whitespace=nowarn -',test.encode())
        module=case['repo'].split('/')[1]
        inside('imports',f'''python -c 'import {module} as m; print(m.__file__); assert m.__file__.startswith("/work/")' ''')
        started=time.monotonic()
        result=inside('tests',cmd,test_run=True)
        save(folder/'exit.json',dict(code=result.returncode,seconds=time.monotonic()-started,sha256=digest(result.stdout)))
        print(key,mode,result.returncode,result.stdout[-290:].decode('utf8','replace'),flush=True)
    finally:
        sp.run(DOCKER+['rm','-f',cid],stdout=sp.DEVNULL,timeout=30,check=True)


def audit(case, root):
    from swebench.harness.log_parsers import PARSER_REGISTRY
    from swebench.harness.grading import _resolve_case
    from swebench.types import TestSpec
    from swebench import __version__
    if __version__!='5.0.2':raise RuntimeError(__version__)
    spec=TestSpec(**{k:case[k] for k in ('instance_id','image','repo','version','FAIL_TO_PASS','PASS_TO_PASS','log_parser')},eval_script_list=[])
    maps=[];codes=[]
    for mode in ('base','known'):
        folder=root/mode
        raw=(folder/'tests.log').read_bytes()
        status=json.loads((folder/'exit.json').read_text())
        if status['sha256']!=digest(raw):raise ValueError('Test log changed')
        parsed=PARSER_REGISTRY[spec.log_parser](raw.decode('utf8','replace'),spec)
        matched={n:parsed.get(_resolve_case(n,parsed),'MISSING') for n in spec.FAIL_TO_PASS+spec.PASS_TO_PASS}
        maps.append(matched);codes.append(status['code'])
        save(folder/'parsed.json',parsed)
    report=assess(spec.FAIL_TO_PASS,spec.PASS_TO_PASS,*maps,*codes)
    report.update(instance=spec.instance_id,parser=spec.log_parser,swebench=__version__,control=True)
    save(root/'comparison.json',report)
    print({k:v for k,v in report.items() if not isinstance(v,(list,dict)) or k.startswith(('targets','guards'))},flush=True)
    return report['accepted']


def check(case):
    parent=HERE/'evidence'/case['instance_id']/(time.strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex[:6])
    parent.mkdir(parents=True);print('Unscored:',parent,flush=True)
    modes=('pristine','base','known') if case['log_parser'] in ('parse_log_sympy','parse_log_django') else ('base','known')
    for mode in modes:
        run(case,mode,parent/mode)
    return audit(case,parent)

if __name__=='__main__':
    selected=items()
    if len(sys.argv)!=2 or sys.argv[1] not in selected:raise SystemExit('Supply one selected instance ID')
    if not check(selected[sys.argv[1]]):raise SystemExit('Control not confirmed. Inspect raw logs.')
