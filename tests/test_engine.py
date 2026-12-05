import unittest, tempfile, sqlite3
from pathlib import Path
from evolution.domain import Config, Policy, Task, Metrics
from evolution.store import Store
from evolution.provider import Local, Budget, BudgetExceeded, Foundry
from evolution.engine import evolve, evaluate
from evolution.cli import load

ROOT=Path(__file__).resolve().parents[1]
class EngineTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.store=Store(Path(self.tmp.name)/"test.db")
        self.store.bootstrap(Config("local"))
        self.dev=load(ROOT/"datasets/dev.json")
        self.holdout=load(ROOT/"datasets/holdout.json")
    def tearDown(self):
        self.store.close();self.tmp.cleanup()
    def test_full_cycle(self):
        baseline=self.store.active().id
        r=evolve(self.store,Local(),self.dev,self.holdout,["local"])
        self.assertEqual(r["status"],"pending_approval")
        self.assertEqual(self.store.active().id,baseline)
        self.assertGreater(r["report"]["candidate"]["accuracy"],r["report"]["baseline"]["accuracy"])
        self.store.promote(r["release"],"test-operator")
        self.assertNotEqual(self.store.active().id,baseline)
        self.store.rollback(r["release"],"test-operator")
        self.assertEqual(self.store.active().id,baseline)
        self.assertTrue(self.store.verify())
        with self.assertRaises(ValueError): self.store.promote(r["release"],"test")
    def test_overlap(self):
        with self.assertRaises(ValueError):
            evolve(self.store,Local(),self.dev,self.dev,["local"])
    def test_holdout_replay(self):
        evolve(self.store,Local(),self.dev,self.holdout,["local"])
        with self.assertRaises(sqlite3.IntegrityError):
            evolve(self.store,Local(),self.dev,self.holdout,["local"])
    def test_budget(self):
        with self.assertRaises(BudgetExceeded):
            evaluate(Config("local"),self.dev,Local(),Budget(1))
    def test_no_remote_destination(self):
        with self.assertRaises(ValueError):
            Foundry("https://example.com/openai/v1",api_key="secret")
    def test_gate(self):
        baseline=Metrics(8,10,100,10,1,0,{"a":[8,10]})
        worse=Metrics(7,10,200,10,1,0,{"a":[7,10]})
        self.assertTrue(Policy().gate(baseline,worse))
    def test_audit_tamper(self):
        self.store.db.execute("UPDATE audit SET body='tampered'")
        self.assertFalse(self.store.verify())
    def test_graph(self):
        r=evolve(self.store,Local(),self.dev,self.holdout,["local"])
        nodes=self.store.neighbors(self.store.active().id)
        self.assertTrue(any(n["kind"]=="experiment" for n in nodes))
        self.assertNotIn("Subscription charged twice",str(nodes))
if __name__=="__main__": unittest.main()
