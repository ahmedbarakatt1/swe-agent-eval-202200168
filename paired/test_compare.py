import unittest
import compare as c

class Comparisons(unittest.TestCase):
    def test_header_matches_frozen_protocol(self):
        rows,_=c.analyze.collect()
        baseline=[r for r in rows if r['phase']=='baseline']
        c.analyze.require_phase(baseline,'baseline')
        book=c.notes('baseline')
        self.assertEqual(len(book),len(baseline))
        for r in baseline:
            meta=c.enrich(r,book)
            self.assertIn('#L',meta['reference']);self.assertEqual(meta['hints'],0)
            self.assertNotIn('hints',r)
    def test_bad_line_reference_is_not_evidence(self):
        rows,_=c.analyze.collect();r=rows[0];book=c.notes('baseline')
        book[(r['context'],r['task'])]['lines']='9000'
        with self.assertRaises(ValueError):c.enrich(r,book)
    def test_supplied_proxy_log_needs_actual_response_and_consistent_trigger(self):
        event=dict(id='one',context=24576,status=200,triggered=False,request_sha256='a'*64,forwarded_sha256='a'*64,response_sha256='c'*64)
        self.assertEqual(c.check_proxy([event],['one'],24576),(0,'exact_id'))
        for patch in ({'id':'two'},{'context':32768},{'status':400},{'triggered':True},{'response_sha256':'x'}):
            with self.assertRaises(ValueError):c.check_proxy([event|patch],['one'],24576)
    def test_real_wire_and_sdk_ids_are_separate(self):
        folder=c.ROOT/'results/intervention/24576/sphinx-doc__sphinx-10451'
        if not (folder/'complete.json').exists():self.skipTest('No completed intervention fixture')
        receipts=c.analyze.events(folder/'proxy.jsonl')
        ids=[t['response_id'] for t in c.json.loads((folder/'usage.json').read_bytes())['token_usages']]
        self.assertTrue(set(ids).isdisjoint(r['id'] for r in receipts))
        self.assertEqual(c.check_proxy(receipts,ids,24576),(sum(r['triggered'] for r in receipts),'episode_order_only'))
        for invalid in (receipts[:-1],receipts[::-1],[receipts[0],*receipts[:-1]],
                        [receipts[0]|{'id':ids[0]},*receipts[1:]]):
            with self.assertRaises(ValueError):c.check_proxy(invalid,ids,24576)
    def test_truncation_requires_recorded_feedback(self):
        folder=c.ROOT/'results/intervention/32768/sphinx-doc__sphinx-10451'
        if not (folder/'complete.json').exists():self.skipTest('No completed intervention fixture')
        records=c.analyze.events(folder/'proxy.jsonl')
        events=c.analyze.events(folder/'events.jsonl')
        ids=[t['response_id'] for t in c.json.loads((folder/'usage.json').read_bytes())['token_usages']]
        self.assertEqual((len(records),len(ids)),(6,5))
        with self.assertRaises(ValueError):c.check_proxy(records,ids,32768)
        self.assertEqual(c.check_proxy(records,ids,32768,events),(0,'episode_only_usage_gap'))
        records[3]['finish_reason']='stop'
        with self.assertRaises(ValueError):c.check_proxy(records,ids,32768,events)
    def test_pairs_cannot_be_silently_dropped(self):
        with self.assertRaises(ValueError):c.pairs([])
