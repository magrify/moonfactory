#!/usr/bin/env python3
"""Provider poll/webhook serialization. Local fixtures only."""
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
    def get(self,k,d=None): return copy.deepcopy(super().get(k,d))
    def __setitem__(self,k,v): super().__setitem__(k,copy.deepcopy(v))
jobs=Store(); locks={}; calls=[]; settles=[]; releases=[]
def mirror_api_status(job):
    calls.append(job["id"]); time.sleep(.05)
    job["status"]="done"; job["result_url"]="https://example.invalid/v.mp4"; jobs[job["id"]]=job; return job
ns={"jobs":jobs,"_user_lock":lambda u:locks.setdefault(u,threading.RLock()),"_now":lambda:4000000.0,
"_poll_limit_for":lambda j:999999,"API_POLL_PROVIDERS":{"kie"},"mirror_api_status":mirror_api_status,
"MODEL_UNAVAILABLE":"unavailable","settle_fal_job":lambda j:settles.append(j["id"]),
"release_hold":lambda j:(releases.append(j["id"]),j.__setitem__("hold_released",True),jobs.__setitem__(j["id"],j))}
for name in ("_poll_bound_start","_poll_final_signature","mirror_status","_poll_done","fail_fal_job"): exec(src(name),ns)
job={"id":"a","user_id":"u","status":"running","provider":"kie","created_at":3999999.0}
jobs["a"]=job; out=[]
threads=[threading.Thread(target=lambda:out.append(ns["mirror_status"](dict(job)))) for _ in range(2)]
[t.start() for t in threads]; [t.join() for t in threads]
check(calls==["a"],f"concurrent polls called provider {calls}")
check(all(x["status"]=="done" for x in out),"stale poll did not see stored delivery")
# Stale running copy after refund: no provider call.
jobs["b"]={"id":"b","user_id":"u","status":"error","provider":"kie","created_at":3999999.0,"hold_released":True}
check(ns["mirror_status"]({"id":"b","user_id":"u","status":"running","provider":"kie","created_at":3999999.0})["status"]=="error","refund overwritten")
check(calls==["a"],"refunded job polled again")
# Late provider result cannot deliver refunded ordinary work.
stale={"id":"b","user_id":"u","status":"running","provider":"kie"}
ns["_poll_done"](stale,"https://example.invalid/late.mp4")
check(stale["status"]=="error" and not settles,"late result delivered after refund")
# Drama retake cost-only exception still records.
jobs["c"]={"id":"c","user_id":"u","status":"error","kind":"drama_retake","hold_released":True}
late={"id":"c","user_id":"u","status":"running","kind":"drama_retake","hold_released":True}
ns["_poll_done"](late,"https://example.invalid/shot.mp4")
check(late["status"]=="done" and settles==["c"],"Drama late cost path broken")
# Stale failure cannot unpublish delivery or refund again.
stale={"id":"a","user_id":"u","status":"running","provider":"kie"}
ns["fail_fal_job"](stale)
check(stale["status"]=="done" and not releases,"stale failure overwrote delivery")
hook=src("fal_webhook")
check("_user_lock" in hook and "job = jobs.get(job_id)" in hook,"webhook not serialized on stored record")
check(hook.index("_user_lock") < hook.index("_poll_done"),"webhook finishes before lock")
check("_user_lock" in src("list_characters"),"training refresh not serialized")
if failures:
    print("FAIL"); [print("-",x) for x in failures]; raise SystemExit(1)
print("poll serialization ok")
