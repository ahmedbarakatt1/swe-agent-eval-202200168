import unittest
import lab
class Lab(unittest.TestCase):
    def test_inventory(self):
        rows=lab.inventory();self.assertEqual(len(rows),8)
        self.assertEqual(sum(lab.live(i) for i in rows.values()),4)
        self.assertEqual(len(lab.plan(rows)),16)
    def test_isolation(self):
        for i in lab.inventory().values():
            with self.subTest(task=i['instance_id']),lab.box(i) as c:
                self.assertEqual(lab.cmd(c,'test ! -e /testbed/.git && test ! -S /var/run/docker.sock && test "$(id -u)" = 10001 && test "$(git rev-list --count HEAD)" = 1').returncode,0)
                self.assertFalse(lab.diff(c))
    def test_policy(self):
        self.assertFalse(lab.allowed('django/tests/test_x.py','django'))
        self.assertFalse(lab.allowed('tests/foo.py','sqlglot'))
        self.assertTrue(lab.allowed('sympy/printing/latex.py','sympy'))
        self.assertFalse(lab.allowed('sqlglot/../test.py','sqlglot'))
        self.assertFalse(lab.allowed('mytools.py','sqlglot'))
