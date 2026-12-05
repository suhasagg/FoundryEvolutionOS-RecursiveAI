"""Autonomous synthesis of bounded, pure application source; no arbitrary execution."""
import ast
import itertools
import json
import re
import uuid
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path
from .domain import canonical, digest
from .provider import Budget
from .store import now

FEATURES = ("billing", "access", "outage", "billing_hint", "access_hint", "outage_hint")
LABELS = ("billing", "access", "outage", "other")
BASELINE = "'billing' if billing else 'access' if access else 'outage' if outage else 'other'"
POLICY = "pure-route-v1"

def parse(expression):
    if not isinstance(expression,str) or not 0<len(expression)<=2048:
        raise ValueError("expression size")
    tree=ast.parse(expression.strip(),mode="eval")
    if sum(1 for _ in ast.walk(tree))>96:
        raise ValueError("expression complexity")
    def check(n,kind,depth=0):
        if depth>18: raise ValueError("expression depth")
        if kind=="label":
            if isinstance(n,ast.Constant) and type(n.value) is str and n.value in LABELS: return
            if isinstance(n,ast.IfExp):
                check(n.test,"bool",depth+1)
                check(n.body,"label",depth+1)
                check(n.orelse,"label",depth+1)
                return
        else:
            if isinstance(n,ast.Name) and n.id in FEATURES: return
            if isinstance(n,ast.BoolOp) and isinstance(n.op,(ast.And,ast.Or)) and 2<=len(n.values)<=6:
                for v in n.values: check(v,"bool",depth+1)
                return
            if isinstance(n,ast.UnaryOp) and isinstance(n.op,ast.Not):
                check(n.operand,"bool",depth+1)
                return
        raise ValueError("forbidden syntax or type: "+type(n).__name__)
    check(tree.body,"label")
    return tree.body

def interpret(n,values):
    if isinstance(n,ast.Constant): return n.value
    if isinstance(n,ast.Name): return values[n.id]
    if isinstance(n,ast.IfExp): return interpret(n.body if interpret(n.test,values) else n.orelse,values)
    if isinstance(n,ast.UnaryOp): return not interpret(n.operand,values)
    if isinstance(n,ast.BoolOp):
        seq=(interpret(v,values) for v in n.values)
        return all(seq) if isinstance(n.op,ast.And) else any(seq)
    raise ValueError("invalid node")

def normalize(expr): return ast.unparse(parse(expr))

def source(expr):
    return ('"""Generated pure application function; review before integration."""\n\n'
            +"def route("+", ".join(FEATURES)+"):\n    return "+normalize(expr)+"\n")

def artifact_id(expr): return sha256(source(expr).encode()).hexdigest()

def truth_table(expr):
    node=parse(expr)
    return [interpret(node,dict(zip(FEATURES,bits))) for bits in itertools.product((False,True),repeat=6)]

def features(text):
    if not isinstance(text,str) or not 0<len(text)<=2000: raise ValueError("invalid ticket")
    patterns={"billing":("invoice","refund","payment"),"access":("login","password","permission"),
        "outage":("down","unavailable","error"),"billing_hint":("charged","receipt","subscription"),
        "access_hint":("locked","sign in","authorization"),"outage_hint":("503","offline","timeout")}
    return {k:any(re.search(r"(?<!\w)"+re.escape(v)+r"(?!\w)",text.lower()) for v in words) for k,words in patterns.items()}

def classify(expr,text): return interpret(parse(expr),features(text))

def evaluate(expr,tasks):
    node=parse(expr);groups={};correct=0
    for t in tasks:
        row=groups.setdefault(t.cohort,[0,0])
        ok=int(interpret(node,features(t.text))==t.expected)
        row[0]+=ok;row[1]+=1;correct+=ok
    return {"correct":correct,"count":len(tasks),"accuracy":correct/len(tasks),"cohorts":groups}

def gate(base,candidate):
    reasons=[]
    if candidate["count"]<8 or candidate["count"]!=base["count"]: reasons.append("insufficient matched evaluation")
    if candidate["correct"]<=base["correct"]: reasons.append("no holdout gain")
    if set(base["cohorts"])!=set(candidate["cohorts"]): reasons.append("cohort mismatch")
    for k,(c,n) in base["cohorts"].items():
        c2,n2=candidate["cohorts"].get(k,(0,0))
        if n2!=n or c2<c: reasons.append("cohort regression: "+k)
    return reasons

def templates():
    for order in itertools.permutations(LABELS[:3]):
        for hints in itertools.product((False,True),repeat=3):
            expr="'other'"
            for label,hint in reversed(tuple(zip(order,hints))):
                expr=repr(label)+" if "+label+(" or "+label+"_hint" if hint else "")+" else "+expr
            yield normalize(expr)

def model_proposal(provider,model,current,metrics,budget):
    budget.consume()
    instruction=("Return exactly one Python conditional expression. Six Boolean inputs: "+", ".join(FEATURES)
      +". Return only string literals billing, access, outage or other. Use if/else, and/or/not only. "
       "No calls, attributes, imports, markdown or explanations. Improve the current expression using development aggregates.")
    result=provider.complete(model,instruction,canonical({"expression":current,"metrics":metrics}))
    return result.text,result.tokens

SCHEMA="""
CREATE TABLE IF NOT EXISTS source_artifacts(id TEXT PRIMARY KEY, expression TEXT NOT NULL, source TEXT NOT NULL, created TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS source_active(slot INTEGER PRIMARY KEY CHECK(slot=1), artifact TEXT NOT NULL REFERENCES source_artifacts(id));
CREATE TABLE IF NOT EXISTS source_trials(run TEXT NOT NULL, generation INTEGER NOT NULL, artifact TEXT NOT NULL REFERENCES source_artifacts(id), metrics TEXT NOT NULL, PRIMARY KEY(run,artifact));
CREATE TABLE IF NOT EXISTS source_releases(id TEXT PRIMARY KEY, baseline TEXT NOT NULL REFERENCES source_artifacts(id), candidate TEXT NOT NULL REFERENCES source_artifacts(id), report TEXT NOT NULL, state TEXT NOT NULL CHECK(state IN ('pending','rejected','approved','rolled_back')));
CREATE TABLE IF NOT EXISTS source_holdout_tasks(fingerprint TEXT PRIMARY KEY, run TEXT NOT NULL);
"""

class RewriteStore:
    def __init__(self,store):
        self.store=store;self.db=store.db
        self.db.executescript(SCHEMA)
    def put(self,expr):
        expr=normalize(expr);id=artifact_id(expr)
        self.db.execute("INSERT OR IGNORE INTO source_artifacts VALUES(?,?,?,?)",(id,expr,source(expr),now()))
        self.get(id)
        return id
    def get(self,id):
        row=self.db.execute("SELECT expression,source FROM source_artifacts WHERE id=?",(id,)).fetchone()
        if not row: raise KeyError(id)
        if row[1]!=source(row[0]) or id!=artifact_id(row[0]): raise ValueError("artifact integrity failure")
        return row[0]
    def active_id(self):
        row=self.db.execute("SELECT artifact FROM source_active WHERE slot=1").fetchone()
        if not row: raise ValueError("run rewrite-init first")
        return row[0]
    def init(self):
        with self.store.tx():
            id=self.put(BASELINE)
            cur=self.db.execute("INSERT OR IGNORE INTO source_active VALUES(1,?)",(id,))
            if cur.rowcount: self.store.audit({"action":"source_init","artifact":id})
        return self.active_id()
    def trial(self,run,generation,expr,metrics):
        with self.store.tx():
            id=self.put(expr)
            self.db.execute("INSERT INTO source_trials VALUES(?,?,?,?)",(run,generation,id,canonical(metrics)))
        return id
    def claim(self,run,fingerprints):
        with self.store.tx():
            self.db.executemany("INSERT INTO source_holdout_tasks VALUES(?,?)",[(f,run) for f in fingerprints])
            self.store.audit({"action":"source_holdout_claim","run":run,"count":len(fingerprints)})
    def stage(self,baseline,candidate,report):
        id=digest([baseline,candidate,report])
        with self.store.tx():
            self.get(baseline);self.get(candidate)
            self.db.execute("INSERT INTO source_releases VALUES(?,?,?,?,?)",
                (id,baseline,candidate,canonical(report),"rejected" if report["reasons"] else "pending"))
            self.store.audit({"action":"source_stage","release":id,"reasons":report["reasons"]})
        return id
    def approve(self,id,actor):
        if not actor.strip(): raise ValueError("operator label required")
        with self.store.tx():
            row=self.db.execute("SELECT baseline,candidate,report,state FROM source_releases WHERE id=?",(id,)).fetchone()
            if not row or row[3]!="pending" or self.active_id()!=row[0]:
                raise ValueError("not pending or stale baseline")
            report=json.loads(row[2])
            if digest([row[0],row[1],report])!=id or report["policy"]!=POLICY or report["reasons"] or gate(report["baseline"],report["candidate"]):
                raise ValueError("invalid release evidence")
            self.get(row[0]);self.get(row[1])
            self.db.execute("UPDATE source_active SET artifact=? WHERE slot=1",(row[1],))
            self.db.execute("UPDATE source_releases SET state='approved' WHERE id=?",(id,))
            self.store.audit({"action":"source_approve","release":id,"actor":actor})
        return self.active_id()
    def rollback(self,id,actor):
        if not actor.strip(): raise ValueError("operator label required")
        with self.store.tx():
            row=self.db.execute("SELECT baseline,candidate,state FROM source_releases WHERE id=?",(id,)).fetchone()
            if not row or row[2]!="approved" or self.active_id()!=row[1]: raise ValueError("not active release")
            self.get(row[0]);self.get(row[1])
            self.db.execute("UPDATE source_active SET artifact=? WHERE slot=1",(row[0],))
            self.db.execute("UPDATE source_releases SET state='rolled_back' WHERE id=?",(id,))
            self.store.audit({"action":"source_rollback","release":id,"actor":actor})
        return self.active_id()
    def inspect(self,id):
        return {"artifact":id,"source":source(self.get(id))}
    def export(self,directory):
        id=self.active_id();body=source(self.get(id))
        root=Path(directory);root.mkdir(parents=True,exist_ok=True)
        path=root/(id+".py")
        with path.open("x",encoding="utf-8",newline="\n") as f: f.write(body)
        return str(path)

def fingerprint(task): return digest(" ".join(task.text.lower().split()))

def evolve_source(store,dev,holdout,provider=None,model=None,generations=3,max_candidates=48,max_model_calls=3):
    if not 1<=generations<=5 or not 1<=max_candidates<=64 or not 0<=max_model_calls<=5:
        raise ValueError("rewrite budget out of range")
    if not dev or len(holdout)<8 or len(dev)>200 or len(holdout)>200: raise ValueError("invalid splits")
    tasks=dev+holdout;ids=[t.id for t in tasks];fps=[fingerprint(t) for t in tasks]
    if len(set(ids))!=len(ids) or len(set(fps))!=len(fps): raise ValueError("overlapping tasks")
    if provider is not None and not model: raise ValueError("model required")
    baseline=store.active_id();best=store.get(baseline);best_score=evaluate(best,dev)
    seen={baseline};run=uuid.uuid4().hex;tokens=0;invalid=0
    budget=Budget(max_model_calls);candidates=iter(templates())
    for generation in range(1,generations+1):
        slots=min(max_candidates-len(seen)+1,max(1,(max_candidates+generations-1)//generations))
        if slots<=0: break
        batch=[]
        if provider is not None and budget.calls<budget.maximum:
            raw,used=model_proposal(provider,model,best,best_score,budget)
            tokens+=used
            try: batch.append(normalize(raw))
            except (ValueError,SyntaxError,RecursionError): invalid+=1
        batch.extend(itertools.islice(candidates,slots-len(batch)))
        for expr in batch:
            if len(seen)-1>=max_candidates: break
            id=artifact_id(expr)
            if id in seen: continue
            seen.add(id)
            if any(v not in LABELS for v in truth_table(expr)): raise ValueError("not total")
            score=evaluate(expr,dev);store.trial(run,generation,expr,score)
            if score["correct"]>best_score["correct"]: best,best_score=expr,score
    candidate=artifact_id(best)
    if candidate==baseline: return {"status":"no_improvement","run":run,"candidates":len(seen)-1,"model_calls":budget.calls,"model_tokens":tokens,"invalid_proposals":invalid}
    store.claim(run,[fingerprint(t) for t in holdout])
    base=evaluate(store.get(baseline),holdout);cand=evaluate(best,holdout)
    report={"run":run,"policy":POLICY,"baseline":base,"candidate":cand,"reasons":gate(base,cand),
      "dev_digest":digest([asdict(t) for t in dev]),"holdout_digest":digest(sorted(fingerprint(t) for t in holdout)),
      "candidates":len(seen)-1,"model_calls":budget.calls,"model_tokens":tokens,"invalid_proposals":invalid}
    release=store.stage(baseline,candidate,report)
    return {"status":"rejected" if report["reasons"] else "pending_approval","release":release,"artifact":candidate,"report":report}
