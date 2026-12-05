"""Bounded beam search with independently scored, one-shot holdout."""
from dataclasses import asdict, replace
from collections import defaultdict
import uuid
from .domain import Config, Policy, PROMPTS, Metrics, digest
from .provider import Budget, BudgetExceeded

LABELS={"billing","access","outage","other"}
def run_task(config,task,provider,budget,context):
    system=PROMPTS[config.prompt]
    if config.memory and context:
        # Only aggregate experiment scores; never insert raw or untrusted graph text.
        system += " Prior development experiment accuracy: "+",".join(f'{n["body"]["accuracy"]:.2f}' for n in context)
    budget.consume()
    r=provider.complete(config.model,system,task.text)
    tokens,latency=r.tokens,r.latency_ms
    label=r.text.strip().lower()
    if config.review:
        budget.consume()
        r=provider.complete(config.model,PROMPTS["review"],task.text+"\nPrevious classification: "+(label if label in LABELS else "invalid"))
        label=r.text.strip().lower()
        tokens+=r.tokens;latency+=r.latency_ms
    if label not in LABELS: raise ValueError("invalid output")
    return label,tokens,latency

def evaluate(config,tasks,provider,budget,context=()):
    correct=tokens=errors=0
    latency=0.0
    calls=budget.calls
    groups=defaultdict(lambda:[0,0])
    for task in tasks:
        groups[task.cohort][1]+=1
        # Fail closed on provider errors: do not hide unknown token usage.
        label,t,l=run_task(config,task,provider,budget,context)
        tokens+=t;latency+=l
        if label==task.expected:
            correct+=1;groups[task.cohort][0]+=1
    return Metrics(correct,len(tasks),tokens,budget.calls-calls,latency,errors,dict(groups))

def mutations(config,models):
    for p in PROMPTS:
        if p!=config.prompt: yield replace(config,prompt=p)
    for m in models:
        if m!=config.model: yield replace(config,model=m)
    yield replace(config,review=not config.review)
    yield replace(config,memory=not config.memory)
    for m in models:
        if m!=config.model:
            for p in PROMPTS:
                if p!=config.prompt: yield replace(config,model=m,prompt=p)

def evolve(store,provider,dev,holdout,models,policy=Policy()):
    if not dev or len(holdout)<policy.min_holdout: raise ValueError("invalid data splits")
    ids=[t.id for t in dev+holdout]
    texts=[" ".join(t.text.lower().split()) for t in dev+holdout]
    if len(set(ids))!=len(ids) or len(set(texts))!=len(texts): raise ValueError("duplicate/overlapping tasks")
    if not models or len(models)>4 or len(set(models))!=len(models): raise ValueError("1-4 distinct models required")
    baseline=store.active()
    if baseline is None or baseline.model not in models: raise ValueError("bootstrap an allowed baseline")
    budget=Budget(policy.max_calls)
    # Freeze context before search; never leak development measurements into holdout labels.
    contexts={}
    def context(c):
        if c.id not in contexts: contexts[c.id]=store.retrieve(c.id) if c.memory else []
        return contexts[c.id]
    # Baseline and candidate use the same predeclared evaluation policy.
    base_dev=evaluate(baseline,dev,provider,budget,context(baseline))
    scores={baseline.id:base_dev}
    frontier=[baseline];best=baseline
    run=uuid.uuid4().hex
    for generation in range(1,policy.max_generations+1):
        evaluated=[]
        for parent in frontier:
            for candidate in mutations(parent,models):
                if candidate.id in scores: continue
                worst=len(dev)*(2 if candidate.review else 1)
                reserve=len(holdout)*4
                if budget.calls+worst+reserve>budget.maximum: continue
                metrics=evaluate(candidate,dev,provider,budget,context(candidate))
                scores[candidate.id]=metrics
                store.experiment(digest([run,generation,candidate.id]),parent,candidate,generation,"dev",metrics.record())
                evaluated.append(candidate)
                if metrics.utility>scores[best.id].utility: best=candidate
        frontier=sorted(evaluated,key=lambda c:(-scores[c.id].utility,c.id))[:2]
        if not frontier: break
    if best.id==baseline.id: return {"status":"no_improvement","evaluated":len(scores),"calls":budget.calls}
    # A holdout is consumed even when the evaluation subsequently fails.
    # Use text identity, not mutable IDs or labels, to prevent easy accidental reuse.
    holdout_id=digest(sorted(" ".join(t.text.lower().split()) for t in holdout))
    store.claim_holdout(holdout_id)
    base=evaluate(baseline,holdout,provider,budget,context(baseline))
    candidate=evaluate(best,holdout,provider,budget,context(best))
    report={"run":run,"holdout":holdout_id,"baseline":base.record(),"candidate":candidate.record(),
      "policy":asdict(policy),"reasons":policy.gate(base,candidate),"evaluated":len(scores),"calls":budget.calls,
      "dev_digest":digest([asdict(t) for t in dev]),"baseline_context":context(baseline),"candidate_context":context(best)}
    release=store.stage(baseline,best,report)
    return {"status":"rejected" if report["reasons"] else "pending_approval","release":release,"report":report}
