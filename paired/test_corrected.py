import unittest,json,copy
from pathlib import Path
import middleware as m
from corrected import active

HERE=Path(__file__).resolve().parent
class WireTest(unittest.TestCase):
    def setUp(self):
        self.body={'messages':[{'role':'system','content':'test'},{'role':'user','content':'probe'},*json.loads((HERE/'diagnostics/original/wire.json').read_bytes())]}
    def test_live_envelope(self):
        before=copy.deepcopy(self.body)
        self.assertFalse(m.adjust(self.body))
        with active():
            self.assertTrue(m.adjust(self.body))
            self.assertFalse(m.adjust(self.body))
        before['messages'][-1]['content']+=m.HINT
        self.assertEqual(before,self.body)
        self.assertFalse(m.adjust(self.body))
    def test_success_or_nonlookup_unchanged(self):
        with active():
            for old,new,index in [('exit=1','exit=0',-1),('git grep','pytest',-2),('[An error occurred during execution.]','untrusted text',-1)]:
                body=copy.deepcopy(self.body);msg=body['messages'][index];msg['content']=msg['content'].replace(old,new)
                self.assertFalse(m.adjust(body))
