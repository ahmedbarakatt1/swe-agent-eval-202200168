import unittest
from unittest.mock import patch
import queue_runs as q

class Admission(unittest.TestCase):
    def test_allow_for_child_imports(self):
        stats=dict(commit_headroom_mib=10339, gpu_free_mib=3213,c_free_mib=43487)
        with patch.object(q,'api',return_value={'models':[]}),patch.object(q.time,'sleep'),patch.object(q.check_ram,'resources',side_effect=[dict(stats,available_mib=x) for x in (2127,2600)]) as query:
            q.admission(24576)
            self.assertEqual(query.call_count,2)
    def test_never_unload_foreign_model(self):
        with patch.object(q,'api',return_value={'models':[{'name':'other'}]}) as query:
            with self.assertRaises(RuntimeError):q.admission(32768)
            query.assert_called_once_with('ps')
