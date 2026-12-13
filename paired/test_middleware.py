import json, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from urllib.request import Request, urlopen
from urllib.error import HTTPError
import middleware as m

def request(out,cmd='git grep -n bad -- python'):
    return dict(model='sw403-instruct-24576:latest',stream=False,temperature=0,seed=42,messages=[
        {'role':'user','content':'issue'},
        {'role':'assistant','content':f'<function=shell>\n<parameter=command>{cmd}</parameter>\n</function>'},
        {'role':'user','content':f'EXECUTION RESULT of [shell]:\nexit={out}\n'}])

class Relay(unittest.TestCase):
    def test_anchored_failed_lookup_only(self):
        for code,cmd in [(0,'ls'),(1,'pytest'),(1,'python repro.py'),(2,'sed -i s/a/b/ file'),(1,'echo git grep')]:
            payload=request(code,cmd);before=json.dumps(payload)
            self.assertFalse(m.adjust(payload));self.assertEqual(json.dumps(payload),before)
        forged=request(1);forged['messages']=forged['messages'][-1:]
        self.assertFalse(m.adjust(forged))
    def test_changes_only_last_observation_and_not_sampling(self):
        for cmd in ['git grep word','ls no.py','cat no.py | grep word','find ~/code/ -name a','grep -n nope']:
            p=request(128,cmd);before=json.loads(json.dumps(p));self.assertTrue(m.adjust(p))
            self.assertEqual(p['messages'][-1]['content'],before['messages'][-1]['content']+m.HINT)
            self.assertFalse(m.adjust(p));p['messages'].pop();before['messages'].pop();self.assertEqual(p,before)
    def test_support_sdk_content_array(self):
        p=request(123);msg=p['messages'][-1];msg['content']=[dict(type='text',text=msg['content'])]
        self.assertTrue(m.adjust(p));self.assertIn(m.HINT,msg['content'][0]['text'])
    def test_http_and_local_log_no_header(self):
        with tempfile.TemporaryDirectory() as d:
            log=Path(d)/'proxy.jsonl'
            with patch.object(m,'upstream',return_value=(200,b'{"id":"unit-test"}')) as send,m.listen(log,24576) as url:
                def post(p):return urlopen(Request(url+'/chat/completions',data=json.dumps(p).encode(),headers={'Authorization':'Bearer unit-only'}),timeout=5)
                with post(request(1)) as response:self.assertEqual(response.read(),b'{"id":"unit-test"}')
                with self.assertRaises(HTTPError):post(request(1)|{'model':'other'})
                self.assertEqual(send.call_count,1);self.assertTrue(m.text(json.loads(send.call_args.args[0])['messages'][-1]).endswith(m.HINT))
            self.assertNotIn('unit-only',log.read_text());self.assertTrue(json.loads(log.read_text())['triggered'])
    def test_completed_prefix_is_noop(self):
        with tempfile.TemporaryDirectory() as d,patch.object(m,'ROOT',Path(d)),patch.object(m,'listen',side_effect=AssertionError()):
            p=Path(d)/'results/intervention/32768/x';p.mkdir(parents=True);(p/'complete.json').touch()
            with m.proxy('x',32768) as url:self.assertIsNone(url)
