"""SQLite lineage, graph and release ledger. One database per security boundary."""
from contextlib import contextmanager
from dataclasses import asdict
from datetime import datetime, timezone
import sqlite3, json, re
from .domain import canonical, digest, Config

SCHEMA = """
CREATE TABLE IF NOT EXISTS configs(id TEXT PRIMARY KEY, body TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS experiments(id TEXT PRIMARY KEY, parent TEXT NOT NULL REFERENCES configs(id),
 candidate TEXT NOT NULL REFERENCES configs(id), generation INTEGER NOT NULL, split TEXT NOT NULL,
 metrics TEXT NOT NULL, created TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS nodes(id TEXT PRIMARY KEY, kind TEXT NOT NULL, body TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS edges(src TEXT REFERENCES nodes(id), dst TEXT REFERENCES nodes(id),
 relation TEXT NOT NULL, PRIMARY KEY(src,dst,relation));
CREATE TABLE IF NOT EXISTS releases(id TEXT PRIMARY KEY, baseline TEXT NOT NULL REFERENCES configs(id),
 candidate TEXT NOT NULL REFERENCES configs(id), report TEXT NOT NULL, state TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS active(slot INTEGER PRIMARY KEY CHECK(slot=1), config TEXT NOT NULL REFERENCES configs(id));
CREATE TABLE IF NOT EXISTS audit(seq INTEGER PRIMARY KEY, previous TEXT NOT NULL, body TEXT NOT NULL, hash TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS holdouts(id TEXT PRIMARY KEY, created TEXT NOT NULL);
"""
def now(): return datetime.now(timezone.utc).isoformat()

class Store:
    def __init__(self,path):
        self.db=sqlite3.connect(path,timeout=10,isolation_level=None)
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript(SCHEMA)
    def close(self): self.db.close()
    @contextmanager
    def tx(self):
        self.db.execute("BEGIN IMMEDIATE")
        try:
            yield
            self.db.execute("COMMIT")
        except BaseException:
            self.db.execute("ROLLBACK")
            raise
    def config(self,c):
        self.db.execute("INSERT OR IGNORE INTO configs VALUES(?,?)",(c.id,canonical(asdict(c))))
        return c.id
    def get(self,id):
        r=self.db.execute("SELECT body FROM configs WHERE id=?",(id,)).fetchone()
        if not r: raise KeyError(id)
        return Config(**json.loads(r[0]))
    def active(self):
        r=self.db.execute("SELECT config FROM active WHERE slot=1").fetchone()
        return self.get(r[0]) if r else None
    def audit(self,event):
        prev=self.db.execute("SELECT hash FROM audit ORDER BY seq DESC LIMIT 1").fetchone()
        prev=prev[0] if prev else "GENESIS"
        body=canonical({"time":now(),**event})
        h=digest([prev,body])
        self.db.execute("INSERT INTO audit(previous,body,hash) VALUES(?,?,?)",(prev,body,h))
    def verify(self):
        prev="GENESIS"
        for p,b,h in self.db.execute("SELECT previous,body,hash FROM audit ORDER BY seq"):
            if p!=prev or h!=digest([prev,b]): return False
            prev=h
        return True
    def bootstrap(self,c):
        with self.tx():
            self.config(c)
            if self.active() is None:
                self.db.execute("INSERT INTO active VALUES(1,?)",(c.id,))
                self.audit({"action":"bootstrap","config":c.id})
    def node(self,id,kind,body):
        self.db.execute("INSERT OR IGNORE INTO nodes VALUES(?,?,?)",(id,kind,canonical(body)))
    def edge(self,src,dst,relation):
        self.db.execute("INSERT OR IGNORE INTO edges VALUES(?,?,?)",(src,dst,relation))
    def experiment(self,id,parent,candidate,generation,split,metrics):
        with self.tx():
            self.config(parent);self.config(candidate)
            self.db.execute("INSERT INTO experiments VALUES(?,?,?,?,?,?,?)",
                (id,parent.id,candidate.id,generation,split,canonical(metrics),now()))
            # Only development aggregates enter the research graph. No task text, labels or holdout results.
            if split=="dev":
                self.node(parent.id,"config",asdict(parent))
                self.node(candidate.id,"config",asdict(candidate))
                self.node(id,"experiment",{"utility":metrics["utility"],"accuracy":metrics["accuracy"],"errors":metrics["errors"]})
                self.edge(candidate.id,id,"evaluated_by")
                self.edge(parent.id,candidate.id,"proposed")
                self.edge(id,parent.id,"compares_to")
    def neighbors(self,seed,limit=32):
        rows=self.db.execute("""WITH RECURSIVE walk(id,depth) AS (
          SELECT ?,0 UNION SELECT e.dst,w.depth+1 FROM edges e JOIN walk w ON e.src=w.id WHERE w.depth<2
          UNION SELECT e.src,w.depth+1 FROM edges e JOIN walk w ON e.dst=w.id WHERE w.depth<2)
          SELECT DISTINCT n.id,n.kind,n.body FROM walk JOIN nodes n ON n.id=walk.id
          ORDER BY n.id LIMIT ?""",(seed,limit)).fetchall()
        return [{"id":i,"kind":k,"body":json.loads(b)} for i,k,b in rows]
    def retrieve(self,seed,limit=3):
        nodes=self.neighbors(seed)
        experiments=[n for n in nodes if n["kind"]=="experiment"]
        experiments.sort(key=lambda n:(-n["body"]["utility"],n["id"]))
        return experiments[:limit]
    def claim_holdout(self,id):
        with self.tx():
            self.db.execute("INSERT INTO holdouts VALUES(?,?)",(id,now()))
    def stage(self,baseline,candidate,report):
        id=digest([baseline.id,candidate.id,report])
        with self.tx():
            self.config(baseline);self.config(candidate)
            self.db.execute("INSERT INTO releases VALUES(?,?,?,?,?)",
              (id,baseline.id,candidate.id,canonical(report),"pending" if not report["reasons"] else "rejected"))
            self.audit({"action":"stage","release":id,"reasons":report["reasons"]})
        return id
    def promote(self,id,actor):
        if not actor.strip(): raise ValueError("operator identity required")
        with self.tx():
            row=self.db.execute("SELECT baseline,candidate,state,report FROM releases WHERE id=?",(id,)).fetchone()
            if not row or row[2]!="pending" or json.loads(row[3])["reasons"]: raise ValueError("release not approved by evaluation")
            if self.active().id!=row[0]: raise ValueError("stale baseline")
            self.db.execute("UPDATE active SET config=? WHERE slot=1",(row[1],))
            self.db.execute("UPDATE releases SET state='promoted' WHERE id=?",(id,))
            self.audit({"action":"promote","release":id,"actor":actor})
    def rollback(self,id,actor):
        if not actor.strip(): raise ValueError("operator identity required")
        with self.tx():
            row=self.db.execute("SELECT baseline,candidate,state FROM releases WHERE id=?",(id,)).fetchone()
            if not row or row[2]!="promoted" or self.active().id!=row[1]: raise ValueError("not current release")
            self.db.execute("UPDATE active SET config=? WHERE slot=1",(row[0],))
            self.db.execute("UPDATE releases SET state='rolled_back' WHERE id=?",(id,))
            self.audit({"action":"rollback","release":id,"actor":actor})
