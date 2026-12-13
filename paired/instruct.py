"""Pair local Instruct aliases, pinning the public upstream manifest and derived digests."""
import json
from pathlib import Path
from direct_models import api, models

ROOT = Path(__file__).resolve().parent
UPSTREAM = 'qwen3:4b-instruct-2507-q4_K_M'
DIGEST = '0edcdef34593eac1aa2be9c7d06c432dcf81945adca5eca2f27662c18f168ba0'
MANIFEST = ROOT / 'instruct-models.json'


def alias(ctx):
    if ctx not in (24576, 32768):
        raise ValueError(ctx)
    return f'sw403-instruct-{ctx}:latest'


def main():
    installed = models()
    base = next((m for n,m in installed.items() if n.lower() == UPSTREAM.lower()),None)
    if not base or base['digest'] != DIGEST:
        raise RuntimeError('Missing or changed upstream Qwen3 Instruct. Verify ollama list before continuing.')
    original = api('show',model=base['name'])
    if 'tools' not in original['capabilities'] or original['model_info'].get('general.finetune','').lower() != 'instruct':
        raise RuntimeError('Expected Instruct weights and native tools')
    rows = [base]
    for ctx, suffix in ((24576,''),(32768,'.32k')):
        name = alias(ctx)
        file = ROOT / ('Modelfile.instruct'+suffix)
        lines = file.read_text().splitlines()
        assert lines[0] == 'FROM '+UPSTREAM
        params = {k:int(v) for op,k,v in (line.split() for line in lines[1:]) if op=='PARAMETER'}
        assert params == dict(num_ctx=ctx,temperature=0,seed=42,num_predict=512)
        if name not in installed:
            result = api('create',model=name,stream=False,parameters=params,**{'from':base['name']})
            if result.get('status') != 'success':raise RuntimeError(result)
        show=api('show',model=name)
        actual=dict(line.split(None,1) for line in show['parameters'].splitlines() if line.strip())
        if not all(float(actual[k])==v for k,v in params.items()):raise RuntimeError('Parameters differ')
        if show['template']!=original['template'] or show['model_info']!=original['model_info']:
            raise RuntimeError('Not the same model and template')
        row=models()[name]
        if row['details'].get('parent_model','').lower()!=base['name'].lower():raise RuntimeError('Wrong parent model')
        rows.append(row)
        print(name,row['digest'],flush=True)
    if MANIFEST.exists():
        assert {m['name']:m['digest'] for m in json.loads(MANIFEST.read_text())}=={m['name']:m['digest'] for m in rows},'Refusing to overwrite pins'
    else:
        with MANIFEST.open('x',encoding='utf8') as f:json.dump(rows,f,indent=2)


if __name__=='__main__':main()
