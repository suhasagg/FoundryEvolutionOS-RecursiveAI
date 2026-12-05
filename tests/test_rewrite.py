import ast
import sqlite3
import tempfile
import unittest
from pathlib import Path
from evolution.cli import load
from evolution.store import Store
from evolution.rewrite import RewriteStore, BASELINE, parse, source, truth_table, evolve_source, classify, gate, templates
ROOT=Path(__file__).resolve().parents[1]

class RewriteTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.db=Store(Path(self.tmp.name)/"test.db")
        self.store=RewriteStore(self.db)
        self.base=self.store.init()
        self.dev=load(ROOT/"datasets/dev.json")
        self.holdout=load(ROOT/"datasets/holdout.json")
    def tearDown(self):
        self.db.close();self.tmp.cleanup()
    def test_cycle(self):
        r=evolve_source(self.store,self.dev,self.holdout)
        self.assertEqual(r["status"],"pending_approval")
        self.assertEqual(self.store.active_id(),self.base)
        self.assertGreater(r["report"]["candidate"]["correct"],r["report"]["baseline"]["correct"])
        self.assertNotEqual(r["artifact"],self.base)
        self.store.approve(r["release"],"operator")
        path=Path(self.store.export(Path(self.tmp.name)/"artifacts"))
        self.assertEqual(path.read_text(),source(self.store.get(self.store.active_id())))
        ast.parse(path.read_text())
        with self.assertRaises(FileExistsError): self.store.export(path.parent)
        self.store.rollback(r["release"],"operator")
        self.assertEqual(self.store.active_id(),self.base)
        self.assertTrue(self.db.verify())
    def test_reject_syntax(self):
        for expr in ("__import__('os')","billing.__class__","'billing' if open('x') else 'other'","'unknown'","'billing' if x else 'other'","[x for x in []]","lambda: 'other'","'billing' if True else 'other'"):
            with self.subTest(expr=expr):
                with self.assertRaises((SyntaxError,ValueError)): parse(expr)
    def test_totality(self):
        for expr in templates():
            self.assertEqual(len(truth_table(expr)),64)
            self.assertTrue(set(truth_table(expr)) <= {"billing","access","outage","other"})
    def test_routing(self):
        self.assertEqual(classify(BASELINE,"Receipt request"),"other")
        self.assertEqual(classify("'billing' if billing_hint else 'other'","Receipt request"),"billing")
    def test_holdout_reuse(self):
        evolve_source(self.store,self.dev,self.holdout)
        with self.assertRaises(sqlite3.IntegrityError): evolve_source(self.store,self.dev,self.holdout)
    def test_stale_release(self):
        r=evolve_source(self.store,self.dev,self.holdout)
        self.store.approve(r["release"],"operator")
        with self.assertRaises(ValueError): self.store.approve(r["release"],"operator")
    def test_artifact_tampering(self):
        self.db.db.execute("UPDATE source_artifacts SET source='bad'")
        with self.assertRaises(ValueError): self.store.get(self.base)
    def test_gate_regression(self):
        a={"count":8,"correct":4,"cohorts":{"a":[2,4],"b":[2,4]}}
        b={"count":8,"correct":5,"cohorts":{"a":[1,4],"b":[4,4]}}
        self.assertIn("cohort regression: a",gate(a,b))
    def test_invalid_model_proposal(self):
        from evolution.provider import Response
        class Fake:
            def complete(self,*args): return Response("__import__('os')",12,0)
        r=evolve_source(self.store,self.dev,self.holdout,Fake(),"test")
        self.assertEqual(r["report"]["invalid_proposals"],3)
        self.assertEqual(r["report"]["model_tokens"],36)
if __name__=="__main__": unittest.main()
