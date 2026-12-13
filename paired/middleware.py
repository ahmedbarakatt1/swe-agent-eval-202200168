"""Loopback-only OpenAI chat relay. One intervention: feedback after failed source lookups."""
from contextlib import contextmanager
from hashlib import sha256
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from threading import Thread
import json, re

ROOT = Path(__file__).resolve().parent
HINT = ('\n[Lookup recovery] The last lookup returned nonzero. The path or search may be wrong. '
        'Work from /work, not paths in the issue. Discover tracked paths with git ls-files, '
        "or search a short identifier with git grep -inF -e 'identifier' -- '*.py'. "
        'Use only an observed package path for the edit.')
LOOKUP = re.compile(r'^(?:git\s+(?:grep|ls-files)|grep|rg|find|ls|cat|head|tail|awk|less)(?:\s|$)')
CALL = re.compile(r'<function=shell>.*?<parameter=command>(.*?)</parameter>',re.S)
RESULT = re.compile(r'^EXECUTION RESULT of \[(?:shell|function)\]:\s*exit=([1-9]\d*)\b')


def text(message):
    c=message.get('content')
    if isinstance(c,str):return c
    if isinstance(c,list):return '\n'.join(p['text'] for p in c if p.get('type')=='text')
    return ''


def adjust(body):
    """Only annotate the current observation, not the issue or older history."""
    messages=body['messages']
    if len(messages)<3:return False
    prev,last=messages[-2:]
    if prev['role']!='assistant' or last['role']!='user':return False
    match=CALL.search(text(prev)); obs=text(last)
    if not match or not LOOKUP.match(match[1].strip()) or not RESULT.match(obs) or HINT in obs:return False
    if isinstance(last['content'],str):last['content']+=HINT
    else:next(p for p in reversed(last['content']) if p.get('type')=='text')['text']+=HINT
    return True


def upstream(data):
    # Never forward the client's headers, URL or credentials. No redirects or retries.
    conn=HTTPConnection('127.0.0.1',11439,timeout=235)
    try:
        conn.request('POST','/v1/chat/completions',data,{'Content-Type':'application/json'})
        reply=conn.getresponse();return reply.status,reply.read()
    finally:conn.close()


def digest(b):return sha256(b).hexdigest()


@contextmanager
def listen(log,ctx):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,format,*args):pass
        def do_POST(self):
            if self.path!='/v1/chat/completions':return self.send_error(404)
            try:
                length=int(self.headers.get('Content-Length','0'))
                if not 0<length<=4_194_304 or self.headers.get('Transfer-Encoding'):return self.send_error(413)
                raw=self.rfile.read(length);body=json.loads(raw)
                if body.get('stream') or body['model']!=f'sw403-instruct-{ctx}:latest':return self.send_error(400)
                changed=adjust(body)
                sent=json.dumps(body,ensure_ascii=False,separators=(',',':')).encode() if changed else raw
            except (ValueError,TypeError,AttributeError,KeyError,IndexError):return self.send_error(400)
            code,reply=upstream(sent)
            result=json.loads(reply) if code==200 else {}
            event={'context':ctx,'status':code,'triggered':changed,'request_sha256':digest(raw),
                   'forwarded_sha256':digest(sent),'response_sha256':digest(reply),'id':result.get('id'),
                   'turns_in_request':len(body['messages']),'last_role':body['messages'][-1]['role'],
                   'finish_reason':(result.get('choices') or [{}])[0].get('finish_reason'),
                   'max_tokens':body.get('max_tokens'),'max_completion_tokens':body.get('max_completion_tokens')}
            with log.open('ab') as f:f.write((json.dumps(event)+'\n').encode())
            self.send_response(code);self.send_header('Content-Type','application/json')
            self.send_header('Content-Length',str(len(reply)));self.end_headers();self.wfile.write(reply)
    with HTTPServer(('127.0.0.1',0),Handler) as server:
        thread=Thread(target=server.serve_forever,args=(0.05,),daemon=True);thread.start()
        try:yield f'http://127.0.0.1:{server.server_port}/v1'
        finally:server.shutdown();thread.join()


@contextmanager
def proxy(key,ctx):
    folder=ROOT/'results'/'intervention'/str(ctx)/key
    if (folder/'complete.json').exists():
        yield None  # the immutable runner skips this prefix before opening the endpoint
        return
    if folder.exists():raise RuntimeError('Interrupted attempt; do not overwrite it')
    from decision import verify
    verify()
    with listen(folder/'proxy.jsonl',ctx) as address:yield address
