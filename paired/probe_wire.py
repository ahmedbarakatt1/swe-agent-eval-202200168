"""Unscored integration test: two turns through the actual SDK, Docker and Ollama."""
from pathlib import Path
import json,sys,tempfile
from unittest.mock import patch
import run_eval as r, middleware as m
from openhands.sdk.tool import Tool

def main(folder):
    ctx=24576
    folder.mkdir(parents=True,exist_ok=False)
    if not r.api('ps')['models'] and not r.check_ram.safe(r.check_ram.resources()):raise RuntimeError('Low headroom')
    r.api('generate',model=r.alias(ctx),prompt='',keep_alive='10m',stream=False)
    r.loaded(ctx)
    fixture=r.lab.inventory()['sqlglot-9494']
    orig=m.adjust
    def trace(body):
        pair=body['messages'][-2:]
        if len(body['messages'])>2:
            print('WIRE',json.dumps(pair,ensure_ascii=False)[:1800],flush=True)
            r.write(folder/'wire.json',pair)
        did=orig(body)
        print('adjusted',did,flush=True)
        return did
    with patch.object(m,'adjust',trace),m.listen(folder/'proxy.jsonl',ctx) as url,r.lab.box(fixture) as cid,tempfile.TemporaryDirectory() as workspace:
        call=r.LLM(model='openai/'+r.alias(ctx),usage_id='agent',api_key=r.SecretStr('local-only'),base_url=url,api_mode='chat',temperature=0,seed=42,max_input_tokens=ctx-r.TOKENS,max_output_tokens=r.TOKENS,native_tool_calling=False,stream=False,num_retries=0,timeout=240,disable_vision=True,litellm_extra_body={'reasoning_effort':'none'})
        agent=r.Agent(llm=call,tools=[Tool(name=r.ShellTool.name,params={'cid':cid})],include_default_tools=['FinishTool'],system_prompt=r.SYSTEM,tool_concurrency_limit=1)
        def log(e):
            with (folder/'events.jsonl').open('ab') as fp:fp.write(e.model_dump_json().encode()+b'\n')
        conv=r.Conversation(agent=agent,workspace=workspace,callbacks=[log],visualizer=None,max_iteration_per_run=2)
        try:
            conv.send_message('Unscored shell diagnostic. First run exactly git grep -n -F -e SW403_MISSING_PROBE_771 -- sqlglot. Then finish. No edits.')
            conv.run()
        finally:conv.close()
    events=[json.loads(l) for l in (folder/'proxy.jsonl').read_bytes().splitlines()]
    assert [e['triggered'] for e in events]==[False,True], 'Required a single observed lookup recovery on call 2'
    print('PASS: live SDK recovery, not an assignment score')
if __name__=='__main__':
    if '--corrected' in sys.argv:
        from corrected import active
        with active():main(Path(sys.argv[1]))
    else:main(Path(sys.argv[1]))
