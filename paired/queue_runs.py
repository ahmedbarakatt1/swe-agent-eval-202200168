"""Serial host admission. Never retry a started episode or change an inference setting."""
from pathlib import Path
import argparse,sys,time,json,subprocess,os
import lab,check_ram
from direct_models import api
from instruct import alias
ROOT=Path(__file__).resolve().parent

def admission(ctx):
    models=api('ps')['models']
    if len(models)==1 and models[0]['name']==alias(ctx):return
    for model in models:
        if model['name'] not in (alias(24576),alias(32768)):raise RuntimeError('Unexpected model in dedicated Ollama')
        api('generate',model=model['name'],keep_alive=0,stream=False)
    # GPU and Windows memory counters lag behind the Ollama unload acknowledgement.
    for delay in (0,5,10,15,30,60,120,180,300):
        time.sleep(delay); stats=check_ram.resources()
        print('Host admission',ctx,stats,flush=True)
        # Keep 512 MiB above the runner's floor while the child imports the SDK.
        if not api('ps')['models'] and check_ram.safe(stats) and stats['available_mib'] >= 2560:return
    raise RuntimeError('Insufficient resources; halted before a new attempt')

def main(phase):
    rows=lab.inventory();plan=lab.plan(rows)
    if phase=='intervention':
        from decision import verify
        print('Checked decision SHA-256',verify(),flush=True)
    for n,(key,ctx) in enumerate(plan,1):
        dest=ROOT/'results'/phase/str(ctx)/key
        if (dest/'complete.json').exists():continue
        if dest.exists():raise RuntimeError('Manual evidence check required: '+str(dest))
        admission(ctx)
        print('START',phase,n,key,ctx,flush=True)
        subprocess.run([sys.executable,'-B','-X','utf8','-u',str(ROOT/'run_eval.py'),phase,'--limit',str(n)],check=True,cwd=ROOT.parent)
        status=json.loads((dest/'complete.json').read_bytes())
        if not json.loads((dest/'usage.json').read_bytes()).get('token_usages'):raise RuntimeError('No inference metrics; inspect attempt')
        print('DONE',phase,n,key,ctx,status['grade']['status'],flush=True)
    print('Study phase complete:',phase,len(plan),flush=True)
if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('phase',choices=['baseline','intervention']);main(parser.parse_args().phase)
