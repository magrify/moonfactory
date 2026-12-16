#!/usr/bin/env python3
"""Atomic worker claim keys. Local fixtures only, no Modal call.

The store stub models the one server primitive the code relies
on: Modal Dict put(skip_if_exists=True) is set if absent and
reports whether this caller created the key. Separate lock
registries below model separate containers, so no process lock
can be what makes these races pass.
"""
import ast, copy, threading, time
from pathlib import Path
ROOT=Path(__file__).parent.parent
SRC=(ROOT/"platform"/"app.py").read_text(); TREE=ast.parse(SRC)
NODES={}
for n in ast.walk(TREE):
    if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)): NODES.setdefault(n.name,n)
def src(name): return ast.get_source_segment(SRC,NODES[name])
failures=[]
def check(c,m):
    if not c: failures.append(m)
class Store(dict):
    def __init__(self,*a,**k):
        super().__init__(*a,**k); self.guard=threading.Lock()
    def get(self,k,d=None): return copy.deepcopy(super().get(k,d))
    def __setitem__(self,k,v): super().__setitem__(k,copy.deepcopy(v))
    def put(self,k,v,*,skip_if_exists=False):
        with self.guard:
            if skip_if_exists and k in self: return False
            super().__setitem__(k,copy.deepcopy(v)); return True
jobs=Store(); meta=Store()
def container():
    locks={}
    ns={"jobs":jobs,"meta":meta,"_now":lambda:4000000.0,
        "_user_lock":lambda u:locks.setdefault(u,threading.RLock()),
        "_WORKER_ACCOUNTING_FIELDS":("settled","hold_released","generation_restored","clone_charge_refunded","charged_cents")}
    for name in ("_claim_worker_job","_save_worker_job"): exec(src(name),ns)
    return ns
# Eight containers start one job: exactly one wins.
jobs["a"]={"id":"a","user_id":"u","kind":"clip_job","status":"queued"}
out=[]
ts=[threading.Thread(target=lambda:out.append(container()["_claim_worker_job"]("a","clip_job"))) for _ in range(8)]
[t.start() for t in ts]; [t.join() for t in ts]
check(sum(x is not None for x in out)==1,f"claim winners {sum(x is not None for x in out)}")
check(jobs["a"]["status"]=="running" and jobs["a"]["worker_attempts"]==1,"attempts stamped more than once")
# Claim key held while running, dropped on terminal save, and a
# delayed duplicate still cannot start the closed job.
winner=next(x for x in out if x); winner["status"]="done"
check(container()["_save_worker_job"](winner) and "worker-claim:a" not in meta,"terminal save kept claim key")
check(container()["_claim_worker_job"]("a","clip_job") is None,"closed job claimed after key drop")
# Refunded before claim: refused, no key consumed.
jobs["b"]={"id":"b","user_id":"u","kind":"short","status":"queued","hold_released":True}
check(container()["_claim_worker_job"]("b","short") is None and "worker-claim:b" not in meta,"refunded job claimed")
# Web bound closes the job between the checks: re-check refuses.
jobs["c"]={"id":"c","user_id":"u","kind":"assembly","status":"queued"}
real_put=meta.put
def closing_put(k,v,*,skip_if_exists=False):
    won=real_put(k,v,skip_if_exists=skip_if_exists)
    jobs["c"]={**jobs["c"],"status":"error"}
    return won
meta.put=closing_put
check(container()["_claim_worker_job"]("c","assembly") is None and jobs["c"]["status"]=="error","job started after web bound closed it")
meta.put=real_put
# Edit/Clone kinds claim through the tuple; wrong kind refused.
jobs["d"]={"id":"d","user_id":"u","kind":"ec_character","status":"queued"}
check(container()["_claim_worker_job"]("d","assembly") is None,"wrong kind claimed")
check(container()["_claim_worker_job"]("d",("edit_source","hook_clip","ec_character")) is not None,"editclone kind refused")
# Late worker write after refund still refused.
jobs["d"]={**jobs["d"],"status":"error","hold_released":True}
late={"id":"d","user_id":"u","kind":"ec_character","status":"done"}
check(not container()["_save_worker_job"](late) and jobs["d"]["status"]=="error","late delivery overwrote refund")
for name,kinds in (("process_editclone_job","ec_character"),("process_assembly_job",'"assembly"'),
                   ("process_clip_job","clip_job"),("process_short_job","short")):
    f=src(name)
    check("_claim_worker_job" in f and kinds in f,f"{name} does not claim")
    check("jobs[job_id] = job" not in f,f"{name} still writes the record directly")
check("skip_if_exists=True" in src("_claim_worker_job"),"claim is not set if absent")
check("max_containers=1" in SRC,"web container pin gone")
if failures:
    print("FAIL"); [print("-",x) for x in failures]; raise SystemExit(1)
print("cross container claims ok")
