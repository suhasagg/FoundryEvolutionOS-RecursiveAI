import argparse, json, os
from dataclasses import asdict
from pathlib import Path
from .domain import Config, Task, Policy
from .store import Store
from .provider import Local, from_env
from .engine import evolve
from .rewrite import RewriteStore, evolve_source, classify

def load(path):
    raw=json.loads(Path(path).read_text())
    if not isinstance(raw,list) or len(raw)>200: raise ValueError("dataset must contain up to 200 tasks")
    return [Task(**row) for row in raw]

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--db",default="evolution.db")
    sub=p.add_subparsers(dest="command",required=True)
    init=sub.add_parser("init");init.add_argument("--model",default="local")
    run=sub.add_parser("evolve")
    run.add_argument("--dev",required=True);run.add_argument("--holdout",required=True)
    run.add_argument("--models",nargs="+",default=["local"])
    run.add_argument("--provider",choices=["local","foundry"],default="local")
    run.add_argument("--max-calls",type=int,default=500);run.add_argument("--generations",type=int,default=3)
    for name in ("promote","rollback"):
        q=sub.add_parser(name);q.add_argument("release");q.add_argument("--actor",required=True)
    sub.add_parser("status");sub.add_parser("verify")
    graph=sub.add_parser("graph");graph.add_argument("config")
    sub.add_parser("rewrite-init")
    sub.add_parser("rewrite-status")
    rw=sub.add_parser("rewrite-evolve")
    rw.add_argument("--dev",required=True);rw.add_argument("--holdout",required=True)
    rw.add_argument("--provider",choices=["local","foundry"],default="local")
    rw.add_argument("--model");rw.add_argument("--generations",type=int,default=3)
    rw.add_argument("--max-candidates",type=int,default=48)
    rw.add_argument("--max-model-calls",type=int,default=3)
    for name in ("rewrite-approve","rewrite-rollback"):
        q=sub.add_parser(name);q.add_argument("release");q.add_argument("--actor",required=True)
    export=sub.add_parser("rewrite-export");export.add_argument("--directory",required=True)
    inspect=sub.add_parser("rewrite-inspect");inspect.add_argument("artifact")
    classify_cmd=sub.add_parser("rewrite-classify");classify_cmd.add_argument("ticket")
    args=p.parse_args()
    store=Store(args.db)
    try:
        if args.command.startswith("rewrite-"):
            rw=RewriteStore(store)
            if args.command=="rewrite-init": result={"active":rw.init()}
            elif args.command=="rewrite-status":
                id=rw.active_id();result={"active":id,"expression":rw.get(id)}
            elif args.command=="rewrite-evolve":
                result=evolve_source(rw,load(args.dev),load(args.holdout),
                  from_env() if args.provider=="foundry" else None,args.model,
                  args.generations,args.max_candidates,args.max_model_calls)
            elif args.command=="rewrite-approve": result={"active":rw.approve(args.release,args.actor)}
            elif args.command=="rewrite-rollback": result={"active":rw.rollback(args.release,args.actor)}
            elif args.command=="rewrite-export": result={"path":rw.export(args.directory)}
            elif args.command=="rewrite-inspect": result=rw.inspect(args.artifact)
            elif args.command=="rewrite-classify": result={"label":classify(rw.get(rw.active_id()),args.ticket)}
        elif args.command=="init":
            store.bootstrap(Config(args.model));result={"active":asdict(store.active()),"id":store.active().id}
        elif args.command=="evolve":
            result=evolve(store,Local() if args.provider=="local" else from_env(),load(args.dev),load(args.holdout),args.models,
              Policy(max_calls=args.max_calls,max_generations=args.generations))
        elif args.command in ("promote","rollback"):
            getattr(store,args.command)(args.release,args.actor);result={"active":store.active().id}
        elif args.command=="graph": result=store.neighbors(args.config)
        elif args.command=="verify":
            result={"audit_valid":store.verify()}
            if not result["audit_valid"]: raise SystemExit(1)
        else:
            active=store.active();result={"active":asdict(active) if active else None,"id":active.id if active else None}
        print(json.dumps(result,indent=2,sort_keys=True))
    finally: store.close()
if __name__=="__main__": main()
