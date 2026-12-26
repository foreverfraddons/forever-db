"""Farming routes testers changed in EyeKneed and Jeffrey approved in ForeverDB Sync (requests-sync-app.md R-8).

  EXPORT_KEY=... python tools/approved_routes.py https://<sync server> --db forever.json.gz --out combed/routes-approved.DBCollectorData.json

Runs in comb.yml after tools/comb.py: comb keeps `froute` only from the user's own accounts (OWN_ONLY), and testers' uploads
never get past it. Approved routes are a source of their own: the server's list (GET /v1/export/routes), written as one
combed recording that the build merges like any other (the newest `t` per key wins, tools/build.py).

`t`: the tester's own time where it can be. When the published data already holds a newer route for that key (Jeffrey's own),
his stays - unless he approved this one after it, then the approval's time is used. A route the data already holds with the same
points keeps its place (otherwise it would drop out and come back every other run). `n` goes out unchanged.
When the server can't be reached the file isn't written; the workflow keeps the last committed copy.
"""
import argparse
import gzip
import json
import os
import re
import sys
import urllib.request

KEY = re.compile(r"^\d{1,7}(\+\d{1,7}){0,15}:\d{1,7}:\d{1,4}$")


def load_db(path):
    if not path or not os.path.exists(path):
        return {}
    opener = gzip.open if path.endswith(".gz") else open
    with opener(path, "rt", encoding="utf-8") as f:
        return json.load(f)


def good(r):
    if not isinstance(r, dict):
        return False
    n = r.get("n")
    if any(isinstance(r.get(k), bool) for k in ("i", "t", "at")):     # (True is an int in Python)
        return False
    return ( KEY.match(str(r.get("key", ""))) and isinstance(r.get("i"), int) and isinstance(r.get("t"), int)
            and isinstance(r.get("at"), int) and isinstance(n, list) and 6 <= len(n) <= 450 and len(n) % 3 == 0
            and all(isinstance(v, (int, float)) and not isinstance(v, bool) and abs(v) < 20000 for v in n))


def pick(routes, published):
    """approved routes (oldest approval first) + the published froute -> {key: {i, n, t}}"""
    out = {}
    for r in sorted((r for r in routes if good(r)), key=lambda r: r["at"]):
        cur = published.get(r["key"]) if isinstance(published.get(r["key"]), dict) else None
        dbt = int(cur.get("t") or 0) if cur else 0
        if cur and not cur.get("del") and cur.get("n") == r["n"]:
            t = max(r["t"], dbt)                     # already in the data: keep it there
        elif r["t"] >= dbt:
            t = r["t"]                               # the tester's route is the newest
        elif r["at"] > dbt:
            t = r["at"]                              # Jeffrey's own was newer, but he approved this one after it
        else:
            continue                                 # Jeffrey changed it himself after approving: his stays
        prev = out.get(r["key"])
        if prev is not None:                         # two approvals for one key: the later approval always wins
            t = max(t, prev["t"], r["at"])
        out[r["key"]] = {"i": r["i"], "n": r["n"], "t": t}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("server")
    ap.add_argument("--db", default="forever.json.gz")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    key = os.environ.get("EXPORT_KEY", "")
    if not key:
        sys.exit("EXPORT_KEY is not set")
    req = urllib.request.Request(a.server.rstrip("/") + "/v1/export/routes", headers={"authorization": "Bearer " + key, "user-agent": "forever-db"})
    with urllib.request.urlopen(req, timeout=60) as res:
        routes = json.load(res).get("routes")
    if not isinstance(routes, list):
        sys.exit("the server's answer has no route list")
    published = (load_db(a.db).get("froute") or {})
    froute = pick(routes, published if isinstance(published, dict) else {})
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    if froute:
        with open(a.out, "w", encoding="utf-8") as f:
            json.dump({"v": 1, "id": "approved-routes", "froute": froute}, f, separators=(",", ":"), sort_keys=True)
    elif os.path.exists(a.out):
        os.remove(a.out)
    print("approved farming routes: %d of %d" % (len(froute), len(routes)))


if __name__ == "__main__":
    main()
