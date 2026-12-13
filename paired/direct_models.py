"""Make reversible, local-only aliases for Qwen3's non-thinking mode."""
import json
from pathlib import Path
from urllib.request import urlopen

HERE = Path(__file__).resolve().parent

def api(path, **data):
    with urlopen('http://127.0.0.1:11439/api/' + path,
                 data=json.dumps(data).encode() if data else None, timeout=60) as response:
        return json.load(response)

def models():
    return {row['name']:row for row in api('tags')['models']}

def main():
    pinned = {row['name']:row['digest'] for row in json.loads((HERE/'models.json').read_text())}
    aliases = []
    for ctx in (24576,32768):
        source = f'sw403-{ctx}:latest'
        name = f'sw403-direct-{ctx}:latest'
        installed = models()
        if installed[source]['digest'] != pinned[source]:
            raise RuntimeError('Original alias changed')
        original = api('show',model=source)['template']
        marker = '<|im_start|>assistant\n<think>\n'
        if original.count(marker) != 1:
            raise RuntimeError('Unexpected assistant prefix; inspect original template')
        direct = original.replace(marker, marker + '\n</think>\n\n')
        if name not in installed:
            result = api('create', model=name, template=direct, stream=False, **{'from':source})
            if result.get('status') != 'success':
                raise RuntimeError(result)
        if api('show',model=name)['template'] != direct:
            raise RuntimeError('Direct template mismatch')
        aliases.append(models()[name])
        print(name,aliases[-1]['digest'])
    (HERE/'direct-models.json').write_text(json.dumps(aliases,indent=2),encoding='utf8')

if __name__=='__main__':
    main()
