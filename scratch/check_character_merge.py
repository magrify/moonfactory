"""Character list merge and committed sign-in indexes.

The Clone character worker and the training reconciler write
the account from their own containers, outside the web lock.
A changed characters list used to win whole at the store, and
a stale worker copy could go back under the email index that
sign-in checks. The real store machinery is exec'd against a
dict with Modal Dict copy semantics. No Modal, no network.
"""
import ast
import copy as _copy
import sys
import threading
from pathlib import Path

ROOT = Path(__file__).parent.parent
SRC = (ROOT / "platform" / "app.py").read_text()
TREE = ast.parse(SRC)
failures = []


def check(cond, msg):
    if not cond:
        failures.append(msg)


def src_of(name, kind=ast.FunctionDef):
    for node in ast.walk(TREE):
        if isinstance(node, kind) and node.name == name:
            return ast.get_source_segment(SRC, node) or ""
    raise AssertionError(name)


class FakeDict(dict):
    def get(self, key, default=None):
        return _copy.deepcopy(super().get(key, default))

    def __setitem__(self, key, value):
        super().__setitem__(key, _copy.deepcopy(value))


ns = {"threading": threading, "_copy": _copy, "MAX_CHARACTERS": 5,
      "_USER_DELTA_FIELDS": ("balance_cents",),
      "_USER_LOCKS": {}, "_USER_LOCKS_GUARD": threading.Lock()}
for name in ("_user_lock", "_user_snapshot", "_merge_characters",
             "_merge_user_record"):
    exec(src_of(name), ns)  # noqa: S102
exec(src_of("_UsersStore", ast.ClassDef), ns)  # noqa: S102


def store(chars):
    raw = FakeDict()
    raw["id:u"] = {"id": "u", "email": "u@example.com", "pw": "old",
                   "session_epoch": 1, "balance_cents": 1000,
                   "characters": chars}
    return raw, ns["_UsersStore"](raw)


def ids(raw):
    return [c["id"] for c in raw["id:u"]["characters"]]


mia = {"id": "mia", "name": "Mia", "train_status": "training",
       "train_charge_cents": 50}

# Worker appends while the web edits: both land.
raw, users = store([dict(mia)])
worker, web = users.get("id:u"), users.get("id:u")
web["characters"][0]["name"] = "Mia Renamed"
users["id:u"] = web
worker["characters"] = worker["characters"] + [
    {"id": "clone1", "name": "Clone"}]
users["id:u"] = worker
check(ids(raw) == ["mia", "clone1"]
      and raw["id:u"]["characters"][0]["name"] == "Mia Renamed",
      f"worker append lost the web edit {raw['id:u']['characters']}")

# Two containers add different characters: neither is lost.
raw, users = store([dict(mia)])
a, b = users.get("id:u"), users.get("id:u")
a["characters"] += [{"id": "a1", "name": "A"}]
users["id:u"] = a
b["characters"] += [{"id": "b1", "name": "B"}]
users["id:u"] = b
check(ids(raw) == ["mia", "a1", "b1"], f"simultaneous adds {ids(raw)}")

# The last place goes once. The later addition is not stored,
# so its caller re-reads and refuses instead of naming it.
raw, users = store([{"id": f"c{i}"} for i in range(4)])
a, b = users.get("id:u"), users.get("id:u")
a["characters"] += [{"id": "fifth"}]
users["id:u"] = a
b["characters"] += [{"id": "sixth"}]
users["id:u"] = b
check(ids(raw) == ["c0", "c1", "c2", "c3", "fifth"],
      f"cap broke in the merge {ids(raw)}")

# Deletion either side made stays deleted, edits do not revive it.
raw, users = store([dict(mia), {"id": "keep", "name": "Keep"}])
stale, deleter = users.get("id:u"), users.get("id:u")
deleter["characters"] = [c for c in deleter["characters"]
                         if c["id"] != "mia"]
users["id:u"] = deleter
stale["characters"][0]["train_status"] = "failed"
stale["balance_cents"] += 50
users["id:u"] = stale
check(ids(raw) == ["keep"] and raw["id:u"]["balance_cents"] == 1050,
      "a deleted character came back, or its refund was lost")

raw, users = store([dict(mia), {"id": "keep"}])
editor, deleter = users.get("id:u"), users.get("id:u")
editor["characters"][0]["name"] = "Edited"
users["id:u"] = editor
deleter["characters"] = [c for c in deleter["characters"]
                         if c["id"] != "mia"]
users["id:u"] = deleter
check(ids(raw) == ["keep"], "caller deletion lost to a stored edit")

# One character, two containers: training stamp and profile
# edit compose, and a field the caller removed stays removed.
raw, users = store([{**mia, "voice": "af", "sheet": "x"}])
recon, web = users.get("id:u"), users.get("id:u")
web["characters"][0]["name"] = "New Name"
users["id:u"] = web
recon["characters"][0]["train_status"] = "ready"
recon["characters"][0]["train_charge_cents"] = 0
recon["characters"][0].pop("sheet")
users["id:u"] = recon
c = raw["id:u"]["characters"][0]
check(c["name"] == "New Name" and c["train_status"] == "ready"
      and c["train_charge_cents"] == 0 and "sheet" not in c
      and c["voice"] == "af", f"character fields did not compose {c}")

# An account with no characters field yet still merges.
raw = FakeDict()
raw["id:u"] = {"id": "u", "balance_cents": 0}
users = ns["_UsersStore"](raw)
a, b = users.get("id:u"), users.get("id:u")
a["characters"] = [{"id": "a1"}]
users["id:u"] = a
b["characters"] = [{"id": "b1"}]
users["id:u"] = b
check(ids(raw) == ["a1", "b1"], f"first characters raced {ids(raw)}")

# Malformed lists keep the old whole-value behaviour.
check(ns["_merge_characters"]([{"id": "x"}], [{"id": "x"}],
                              [{"name": "no id"}])
      == [{"name": "no id"}], "malformed list changed shape")

# A stale worker save cannot put an old password or session
# epoch back under the email index sign-in checks.
raw, users = store([dict(mia)])
worker, web = users.get("id:u"), users.get("id:u")
web["pw"] = "new"
web["session_epoch"] = 2
users["id:u"] = web
users["email:u@example.com"] = web
worker["characters"] += [{"id": "clone1"}]
users["id:u"] = worker
users["email:u@example.com"] = worker  # the stale copy
index = raw["email:u@example.com"]
check(index["pw"] == "new" and index["session_epoch"] == 2
      and [c["id"] for c in index["characters"]] == ["mia", "clone1"],
      f"stale copy reached the sign-in index {index}")

# A brand new account index, written before any committed
# record exists, still stores what the caller gave.
raw, users = store([])
users["email:n@example.com"] = {"id": "n", "email": "n@example.com"}
check(raw["email:n@example.com"]["id"] == "n",
      "new account index was dropped")

# Callers verify the merge kept their character.
for frag in ("another container took the last place while",
             "A worker took the last place first"):
    check(frag.lower() in SRC.lower(), f"missing caller check {frag}")
delete = src_of("delete_character")
check("_user_lock" in delete and 'users.get(f"id:' in delete,
      "delete is not fresh under the account lock")

if failures:
    print("FAIL")
    for f in failures:
        print(" -", f)
    sys.exit(1)
print("check_character_merge: all checks passed")
