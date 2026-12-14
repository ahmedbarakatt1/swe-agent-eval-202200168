import json,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'analysis'))

class Diagnostic(unittest.TestCase):
    def test_elapsed_actions_not_lines_or_filename_lists(self):
        import recovery
        folder=Path(__file__).parent/'replication/results/corrected/24576/sqlglot-9591'
        ev=recovery.analyze.events(folder/'events.jsonl')
        miss,elapsed,line,source=recovery.latency(ev,['sqlglot/parsers/snowflake.py'])
        self.assertEqual((miss,elapsed,line,source),(1,4,12,'sqlglot/parsers/snowflake.py'))
        self.assertEqual(recovery.latency(ev[:10],['sqlglot/parsers/snowflake.py']), (1,None,None,''))
        self.assertEqual(recovery.latency(ev[:2],[]),(None,None,None,''))

    def test_pair_outcomes(self):
        import recovery
        for a,b,result in [((1,None),(1,None),'tie_unrecovered'),((1,1),(1,1),'tie_recovered'),
                           ((1,None),(2,4),'faster'),((1,1),(2,None),'slower'),
                           ((6,None),(4,1),'terminal'),((None,None),(1,1),'asymmetric'),
                           ((None,None),(None,None),'neither'),((3,3),(1,2),'faster')]:
            with self.subTest(a=a,b=b):self.assertEqual(recovery.compare_latency(a,b),result)

    def test_error_followed_by_lookup_of_reference(self):
        import recovery
        folder=Path(__file__).resolve().parent/'replication/results/corrected/24576/mwaskom__seaborn-3190'
        ev=[json.loads(x) for x in (folder/'events.jsonl').read_bytes().splitlines()]
        self.assertEqual(recovery.next_outcome(ev,12,['seaborn/_core/scales.py'])['outcome'],'reference_hit')
        self.assertNotEqual(recovery.next_outcome(ev,4,['seaborn/_core/scales.py'])['outcome'],'miss')

    def test_terminal_and_false_recovery(self):
        import recovery
        def events(cmd,text,failed=False):
            return [{},{},{},{},{'kind':'ActionEvent','tool_name':'shell','id':'a','action':{'command':cmd}},
                    {'kind':'ObservationEvent','action_id':'a','observation':{'is_error':failed,'content':[{'text':text}]}}]
        tests=[('git grep abc','exit=0\nfoo.py:1:abc',False,'reference_hit'),
               ('git grep abc','exit=0\nother/foo.py:1:abc',False,'other_success'),
               ('git grep abc','exit=1\nfoo.py:No file',True,'miss'),
               ('git ls-files','exit=0\nfoo.py',False,'other_success'),
               ('ls foo.py','exit=0\nfoo.py',False,'other_success'),
               ('git diff','exit=0\nfoo.py',False,'nonlookup'),
               ('cat foo.py','exit=0\nclass A:',False,'reference_hit')]
        for cmd,text,failed,out in tests:
            with self.subTest(cmd=cmd,text=text):
                self.assertEqual(recovery.next_outcome(events(cmd,text,failed),4,['foo.py'])['outcome'],out)
        self.assertEqual(recovery.next_outcome([{}]*4,4,['foo.py'])['outcome'],'terminal')

    def test_listing_and_masked_errors_are_not_source_readings(self):
        import recovery
        for cmd,text in [('cat foo.py | echo ok','ok'),('grep foo.py','unrelated match'),
                         ('git grep -l term','foo.py'),('grep -n term foo.py || echo OK','OK'),
                         ('cat foo.py | head','cat: foo.py: No such file or directory'),
                         ('grep foo.py bar.py','bar.py:3:foo.py'),('git grep -n abc','foo.py:1:')]:
            ev=[{'kind':'ActionEvent','tool_name':'shell','id':'a','action':{'command':cmd}},
                {'kind':'ObservationEvent','action_id':'a','observation':{'is_error':False,'content':[{'text':'exit=0\n'+text}]}}]
            with self.subTest(cmd=cmd):self.assertEqual(recovery.next_outcome(ev,0,['foo.py'])['outcome'],'other_success')
