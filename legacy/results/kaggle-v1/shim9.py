"""Track B intervention: a proxy between OpenHands and Ollama.

OpenHands asks Ollama for tool calls and Ollama answers with text. This proxy sits in the
Action-Observation loop and repairs that: it parses a JSON tool call out of the model's reply and
re-emits it as a real OpenAI `tool_calls` entry, so OpenHands executes it instead of ending the
episode. It also appends an output contract to the system message (the strict-contract variant
used for the ablation) and logs every request and response so a failure can be read back later.

Run it with:
    uvicorn intervention.ollama_tool_shim:app --host 127.0.0.1 --port 4011
and point the harness at it:
    python harness/run_eval.py ... --base-url http://127.0.0.1:4011/v1

This is the exact code that produced the shim_log.jsonl lines quoted in the report. It ran as a
single file (shim6.py) inside the Kaggle session; only the import path changed here.
"""

import json, os, re, uuid, time
from fastapi import FastAPI, Request
import httpx
app = FastAPI()
LOG = os.environ.get('SHIM_LOG', '/kaggle/working/shim_log.jsonl')
OLLAMA = 'http://127.0.0.1:11434/v1/chat/completions'
CONTRACT = ' Reply with exactly one JSON object {"name": "<tool>", "arguments": {<args>}} and nothing else.'

def log(d):
    d['ts'] = time.time()
    with open(LOG, 'a') as f:
        f.write(json.dumps(d) + '\n')

def extract(text):
    if not text or not isinstance(text, str): return None
    t = text.strip()
    m = re.search(r'```(?:json)?\s*(\{.*?\})\s*```', t, re.S)
    if m: t = m.group(1)
    i = t.find('{')
    if i < 0: return None
    t = t[i:]
    for end in range(len(t), 0, -1):
        if t[end-1] != '}': continue
        try:
            obj = json.loads(t[:end])
        except Exception:
            continue
        if isinstance(obj, dict):
            name = obj.get('name') or obj.get('tool') or obj.get('tool_name')
            args = obj.get('arguments') or obj.get('parameters') or obj.get('args') or obj.get('input')
            if isinstance(args, str):
                try: args = json.loads(args)
                except Exception: pass
            if isinstance(name, str) and isinstance(args, dict):
                return name, args
        return None
    return None

async def handle(req):
    body = await req.json()
    rec = {'n_tools': len(body.get('tools') or []), 'n_msgs': len(body.get('messages') or []),
           'mt': repr(body.get('max_tokens'))[:20]}
    raw_model = body.get('model')
    rec['model_in'] = raw_model
    if isinstance(raw_model, str):
        for prefix in ('openai/', 'litellm_proxy/', 'ollama/'):
            if raw_model.startswith(prefix):
                raw_model = raw_model[len(prefix):]
        body['model'] = raw_model
    rec['model_out'] = body.get('model')
    # Ollama rejects unknown request fields on models that have no thinking mode
    # ("does not support thinking"), so drop anything the upstream model cannot honour.
    dropped = [k for k in list(body) if 'think' in k.lower() or 'reason' in k.lower()]
    for k in dropped:
        body.pop(k, None)
    rec['dropped'] = dropped
    log(dict(rec, phase='recv'))
    try:
        for m in body.get('messages') or []:
            if m.get('role') == 'system' and isinstance(m.get('content'), str):
                m['content'] = m['content'] + CONTRACT
                break
        else:
            body['messages'] = [{'role': 'system', 'content': CONTRACT.strip()}] + (body.get('messages') or [])
    except Exception as e:
        rec['strict_err'] = repr(e)[:200]
    try:
        body['max_tokens'] = max(int(body.get('max_tokens') or 0), 2048)
    except Exception as e:
        body['max_tokens'] = 2048
        rec['mt_err'] = repr(e)[:100]
    t0 = time.time()
    async with httpx.AsyncClient(timeout=900) as c:
        r = await c.post(OLLAMA, json=body, headers={'Authorization': 'Bearer ollama'})
    rec['latency_s'] = round(time.time() - t0, 2)
    rec['http_status'] = r.status_code
    if r.status_code != 200:
        rec['err_body'] = r.text[:300]
    try: resp = r.json()
    except Exception:
        rec['ollama_nonjson'] = r.text[:200]
        log(dict(rec, phase='bad'))
        return {'error': 'non-json'}
    usage = resp.get('usage') or {}
    rec['prompt_tokens'] = usage.get('prompt_tokens') or resp.get('prompt_eval_count')
    rec['completion_tokens'] = usage.get('completion_tokens') or resp.get('eval_count')
    rec['total_tokens'] = usage.get('total_tokens') or (
        (rec['prompt_tokens'] or 0) + (rec['completion_tokens'] or 0) or None)
    ch = resp.get('choices') or []
    if ch:
        msg = ch[0].get('message') or {}
        rec['finish'] = ch[0].get('finish_reason')
        rec['head'] = (msg.get('content') or '')[:200]
        if msg.get('tool_calls'):
            rec['converted'] = 'native'
        else:
            got = extract(msg.get('content'))
            if got:
                msg['tool_calls'] = [{'id': 'call_'+uuid.uuid4().hex[:10], 'type': 'function',
                                      'function': {'name': got[0], 'arguments': json.dumps(got[1])}}]
                msg['content'] = None
                ch[0]['finish_reason'] = 'tool_calls'
                rec['converted'] = got[0]
            else:
                rec['converted'] = None
    log(dict(rec, phase='done'))
    return resp

@app.post('/v1/chat/completions')
async def chat(req: Request):
    try:
        return await handle(req)
    except Exception as e:
        log({'phase': 'fatal', 'err': repr(e)[:400]})
        raise
