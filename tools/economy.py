#!/usr/bin/env python3
"""Auction house economic history, one per rule set (user, 2026-12-08: "build tables to store a economic history
database to later be used in economic based addons, all information that can be stored from the auction house
should be, dated and timed, and separated by ruleset so isolated economies dont mix").

Input: DBCollectorData recordings (the PC sync's dbc- files and the ForeverDB Sync app's uploads) - their `ah`
(full auction house scans) and `ahsold` (finished auctions from the mailbox). Those two tables are never kept in
incoming/ (too big for git); this tool reads them straight from the uploads every data checkup.

Every house is "<ruleset>|<realm>|<realm id>|<side>" (Normal / PvP / Roleplay / RP-PvP / Hardcore ..., with
"+SF" self-found and "+S<n>" seasons) - nothing is ever mixed across houses, and the mailbox sales across rule
sets ("<ruleset>|<realm>|<realm id>"). Scans recorded before the collector knew the ruleset (v4) are filed
under "?|<realm>|?|<side>" - kept, never mixed into a known rule set.

Checks (like tools/comb.py): impossible numbers, items never in the game, a house key that doesn't match the
rules recorded with it, scans that are mostly junk, blocked senders (fixes.json combblock + comb.json). Daily
history ignores a scan whose price for an item is more than OUTLIER times off the day's other scans.

Archive (GitHub releases, so git doesn't grow; or a local folder with --store):
  economy-YYYY-MM / ah-YYYY-MM-DD.jsonl.gz   every scan and sale that day, raw, with time and sender (never
                                             changed once a scan is in; new scans of the day are added)
  economy / index.json                      houses: rule set, realm, side, first / last scan, scans, days, senders
  economy / history-<house slug>.json.gz    {item: {day: [min, median, mean, max, p25, p75, qty, auctions,
                                             minbid, bidonly, bidded, sellers, scans, first t, last t]}}
  economy / sold.json.gz                    {rules: {item: {day: [sold, sold auctions, copper, min unit,
                                             max unit, won, won copper]}}}
  economy / seen.json.gz                    scans / sales already archived
  economy / ingame.json.gz                  what ForeverDB_Full ships: ahhouse, ahprice, ahsales

  python tools/economy.py --recordings collected app-uploads --db forever.json.gz --fixes fixes.json \
      --repo owner/forever-db          (or --store econ-dir for a local archive)
"""
import argparse, datetime, gzip, hashlib, io, json, os, re, statistics, subprocess, sys, tempfile, time
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

MAX_ID = 9999999
MAX_UNIT = 100000000          # 10,000 gold for one item
MAX_QTY = 1000000
MAX_AUCTIONS = 100000
MAX_ROWS = 200000
BAD_SHARE = 0.3               # a scan with this share of bad rows is dropped whole
OUTLIER = 10                  # a scan's median this many times off the day's median of medians is ignored
EARLIEST = 1767225600         # 2026-01-01
SIDES = ("Alliance", "Horde", "Neutral", "?")
FIELDS = ("min", "median", "mean", "max", "p25", "p75", "qty", "auctions", "minbid", "bidonly", "bidded",
          "sellers", "scans", "first", "last")
SPAM = re.compile(r"https?:|www\.|\|[cHTKrA]|[<>{}\\]", re.I)


def norm_ruleset(rs):
    return re.sub(r"\+S0(?=\+|$)", "", rs) if isinstance(rs, str) else rs


def day_of(t):
    return datetime.datetime.fromtimestamp(int(t), datetime.timezone.utc).strftime("%Y-%m-%d")


def slug(house):
    return re.sub(r"[^A-Za-z0-9+.-]+", "_", house).strip("_") or "house"


def num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


# ------------------------------------------------------------------ the archive (GitHub releases or a folder)
class Store:
    def __init__(self, folder=None, repo=None):
        self.folder, self.repo = folder, repo
        self.tmp = tempfile.mkdtemp(prefix="economy-")
        self.tags = None

    def _gh(self, *a, check=True):
        return subprocess.run(["gh", *a], capture_output=True, text=True, check=check)

    def get(self, tag, name):
        if self.folder:
            p = os.path.join(self.folder, tag, name)
            return open(p, "rb").read() if os.path.exists(p) else None
        d = os.path.join(self.tmp, tag)
        os.makedirs(d, exist_ok=True)
        r = self._gh("release", "download", tag, "-R", self.repo, "-p", name, "-D", d, "--clobber", check=False)
        p = os.path.join(d, name)
        if r.returncode == 0 and os.path.exists(p):
            return open(p, "rb").read()
        # only "not there" means an empty start; any other failure (network, rate limit, auth) stops the run, or
        # the next put() would overwrite the real history with an empty one (audit 2026-12-13)
        err = (r.stderr or "") + (r.stdout or "")
        if r.returncode == 0 or re.search(r"no assets? match|release not found|not found|HTTP 404", err, re.I):
            return None
        raise RuntimeError("could not download %s/%s: %s" % (tag, name, err.strip()[:200]))

    def put(self, tag, name, data):
        if self.folder:
            os.makedirs(os.path.join(self.folder, tag), exist_ok=True)
            with open(os.path.join(self.folder, tag, name), "wb") as f:
                f.write(data)
            return
        if self.tags is None:
            r = self._gh("release", "list", "-R", self.repo, "-L", "200", "--json", "tagName", check=False)
            self.tags = {x["tagName"] for x in json.loads(r.stdout or "[]")} if r.returncode == 0 else set()
        if tag not in self.tags:
            self._gh("release", "create", tag, "-R", self.repo, "--title", "Auction house history " + tag,
                     "--notes", "Auction house economic history for WoW Forever, one per rule set - see "
                     "tools/economy.py in the repo for the file formats. Gathered by ForeverDB's collector.",
                     "--latest=false", check=False)
            self.tags.add(tag)
        d = os.path.join(self.tmp, "up-" + tag)
        os.makedirs(d, exist_ok=True)
        p = os.path.join(d, name)
        with open(p, "wb") as f:
            f.write(data)
        self._gh("release", "upload", tag, p, "-R", self.repo, "--clobber")

    def get_json(self, tag, name, default):
        b = self.get(tag, name)
        if b is None:
            return default
        if name.endswith(".gz"):
            b = gzip.decompress(b)
        return json.loads(b.decode("utf-8"))

    def put_json(self, tag, name, obj):
        b = json.dumps(obj, separators=(",", ":"), sort_keys=True, ensure_ascii=False).encode("utf-8")
        self.put(tag, name, gzip.compress(b, 9, mtime=0) if name.endswith(".gz") else b)


# ------------------------------------------------------------------ reading and checking what players sent
class Checker:
    def __init__(self, db, fixes, blocked):
        self.items = db.get("item") or {}
        self.nyi = {str(k) for k in (db.get("nyi") or {})} | {str(k) for k in ((fixes or {}).get("nyi") or [])}
        self.block = set((fixes or {}).get("combblock") or []) | set(blocked or [])
        self.names = {}
        for iid, row in self.items.items():
            if isinstance(row, list) and row and isinstance(row[0], str):
                self.names.setdefault(row[0].lower(), str(iid))
        self.log = defaultdict(int)

    def house_key(self, key, h):
        """v5: ruleset|realm|realm id|side. v4 (realm|side[|hc][|s<n>][|m<mode>]) -> ?|realm|?|side"""
        parts = str(key).split("|")
        rules = h.get("rules") if isinstance(h.get("rules"), dict) else {}
        if len(parts) == 4 and parts[3] in SIDES:
            # collector v5 before 2026-12-09 added "+S0" for season 0 = no season: the same economy
            parts[0] = norm_ruleset(parts[0])
            key = "|".join(parts)
            rs = norm_ruleset(rules.get("ruleset"))
            if rs and rs != parts[0]:
                return None, "house %s doesn't match its rules (%s)" % (key, rs)
            rid = rules.get("realmId")
            if rid is not None and str(rid) != parts[2]:
                return None, "house %s doesn't match its realm id (%s)" % (key, rid)
            return key, None
        if len(parts) >= 2 and parts[1] in SIDES:
            ruleset = "Hardcore" if "hc" in parts[2:] else "?"
            return "%s|%s|?|%s" % (ruleset, parts[0], parts[1]), None
        return None, "bad house key %r" % (key,)

    def row(self, r, v):
        f = r.split(":")
        if len(f) < 5:
            return None
        iid = f[0]
        if not re.fullmatch(r"\d+(\.-?\d+)?", iid) or not 0 < int(iid.split(".")[0]) <= MAX_ID:
            return None
        if "i" + iid.split(".")[0] in self.nyi or iid.split(".")[0] in self.nyi:
            return None
        try:
            n = [int(x) for x in f[1:13]]
        except ValueError:
            return None
        lo, med, qty, auc = n[0], n[1], n[2], n[3]
        if not (0 < lo <= MAX_UNIT and lo <= med <= MAX_UNIT and 1 <= qty <= MAX_QTY and 1 <= auc <= MAX_AUCTIONS):
            return None
        if len(f) >= 14:
            mean, mx, p25, p75, minbid, bidonly, bidded, sellers = n[4:12]
            if not (lo <= mx <= MAX_UNIT and med <= mx and lo <= p25 <= p75 <= mx and 0 <= mean <= MAX_UNIT
                    and 0 <= minbid <= MAX_UNIT and 0 <= bidonly <= MAX_AUCTIONS and 0 <= bidded <= MAX_AUCTIONS
                    and 0 <= sellers <= auc + bidonly):
                return None
            tl = f[13].split(".")
            if len(tl) != 4 or not all(x.isdigit() for x in tl):
                return None
            return [iid] + n[:12] + [".".join(tl)]
        return [iid, lo, med, qty, auc]

    def scans(self, sender, data):
        """-> [(house, rules, t, scan dict with rows as lists)] that passed"""
        out = []
        now = time.time()
        for key, h in (data.get("ah") or {}).items():
            if not isinstance(h, dict):
                continue
            house, why = self.house_key(key, h)
            if not house:
                self.log["removed: " + why] += 1
                continue
            raw = dict(h.get("scans") or {}) if isinstance(h.get("scans"), dict) else {}
            for e in (h.get("days") or {}).values() if isinstance(h.get("days"), dict) else ():
                if isinstance(e, dict) and num(e.get("t")):
                    raw.setdefault(str(int(e["t"])), dict(e, v=1))
            for t, sc in raw.items():
                try:
                    t = int(float(t))
                except ValueError:
                    continue
                if not isinstance(sc, dict) or not EARLIEST <= t <= now + 86400 or not isinstance(sc.get("rows"), str):
                    self.log["removed: bad scan"] += 1
                    continue
                rows_in = [r for r in sc["rows"].split(",") if r]
                if not rows_in or len(rows_in) > MAX_ROWS:
                    self.log["removed: empty or oversized scan"] += 1
                    continue
                rows = [self.row(r, sc.get("v")) for r in rows_in]
                good = [r for r in rows if r]
                if len(good) < (1 - BAD_SHARE) * len(rows_in):
                    self.log["removed: scan mostly junk (%s)" % sender] += 1
                    continue
                self.log["rows dropped"] += len(rows_in) - len(good)
                out.append((house, h.get("rules") if isinstance(h.get("rules"), dict) else {}, t, {
                    "by": str(sc.get("by") or "?")[:20], "v": 2 if good and len(good[0]) > 5 else 1, "rows": good}))
        return out

    def sales(self, sender, data):
        out = []
        now = time.time()
        for rk, lst in (data.get("ahsold") or {}).items():
            parts = str(rk).split("|")
            if len(parts) == 3:
                parts[0] = norm_ruleset(parts[0])
                rk = "|".join(parts)
            if len(parts) != 3 or not isinstance(lst, dict):
                self.log["removed: bad sales key"] += 1
                continue
            for sig, e in lst.items():
                if not isinstance(e, dict):
                    continue
                k, name, c, p, t = e.get("k"), e.get("name"), e.get("c"), e.get("p"), e.get("t")
                if k not in ("seller", "buyer") or not isinstance(name, str) or not name or len(name) > 80 \
                        or SPAM.search(name) or not num(c) or not 1 <= c <= 1000 or not num(p) \
                        or not 0 <= p <= MAX_UNIT * c or not num(t) or not EARLIEST <= t <= now + 86400:
                    self.log["removed: bad sale"] += 1
                    continue
                out.append((rk, str(sig), {"t": int(t), "k": k, "name": name, "item": self.names.get(name.lower()),
                                           "c": int(c), "p": int(p), "b": int(e.get("b") or 0) if num(e.get("b")) else 0,
                                           "dep": int(e.get("dep") or 0) if num(e.get("dep")) else 0,
                                           "cut": int(e.get("cut") or 0) if num(e.get("cut")) else 0}))
        return out


# ------------------------------------------------------------------ daily history
def day_rows(scans):
    """scans = [(t, sender, rows)] of one house and one day -> {item: [FIELDS...]}"""
    per = defaultdict(list)
    for t, sender, rows in scans:
        for r in rows:
            per[r[0]].append((t, r))
    out = {}
    for item, obs in per.items():
        meds = [r[2] for _, r in obs]
        mm = statistics.median(meds)
        if len(obs) >= 3:
            obs = [(t, r) for t, r in obs if mm / OUTLIER <= r[2] <= mm * OUTLIER] or obs
        rs = [r for _, r in obs]
        full = [r for r in rs if len(r) > 5]
        med = lambda xs: int(statistics.median(xs)) if xs else 0
        out[item] = [
            min(r[1] for r in rs), med([r[2] for r in rs]),
            med([r[5] for r in full]) if full else 0, max(r[6] for r in full) if full else 0,
            med([r[7] for r in full]) if full else 0, med([r[8] for r in full]) if full else 0,
            med([r[3] for r in rs]), med([r[4] for r in rs]),
            min((r[9] for r in full if r[9] > 0), default=0), med([r[10] for r in full]) if full else 0,
            med([r[11] for r in full]) if full else 0, max((r[12] for r in full), default=0),
            len(rs), min(t for t, _ in obs), max(t for t, _ in obs)]
    return out


def ingame(index, histories, sold, days_back=30):
    """ForeverDB_Full: ahhouse = {house: {ruleset, realm, realmId, side, first, last, scans, days}},
    ahprice = {house: {item: [day, median, min, qty, median 7 days, median 30 days, days seen in 30]}},
    ahsales = {rules: {item: [sold items, median unit price, last day]}} (last 30 days)"""
    ahhouse = {h: {k: v for k, v in e.items() if k != "senders"} for h, e in index.get("houses", {}).items()}
    ahprice = {}
    for house, hist in histories.items():
        last = index.get("houses", {}).get(house, {}).get("lastDay")
        if not last:
            continue
        cut30 = (datetime.date.fromisoformat(last) - datetime.timedelta(days=days_back)).isoformat()
        cut7 = (datetime.date.fromisoformat(last) - datetime.timedelta(days=7)).isoformat()
        prices = {}
        for item, byday in hist.items():
            ds = sorted(d for d in byday if d > cut30)
            if not ds:
                continue
            latest = byday[ds[-1]]
            m7 = [byday[d][1] for d in ds if d > cut7]
            m30 = [byday[d][1] for d in ds]
            prices[item] = [ds[-1], latest[1], latest[0], latest[6],
                            int(statistics.median(m7)) if m7 else 0, int(statistics.median(m30)), len(ds)]
        if prices:
            ahprice[house] = prices
    ahsales = {}
    for rk, items in sold.items():
        out = {}
        for item, byday in items.items():
            ds = sorted(byday)[-days_back:]
            n = sum(byday[d][0] for d in ds)
            if n:
                units = [byday[d][2] / max(1, byday[d][0]) for d in ds if byday[d][0]]
                out[item] = [n, int(statistics.median(units)), ds[-1]]
        if out:
            ahsales[rk] = out
    return {"ahhouse": ahhouse, "ahprice": ahprice, "ahsales": ahsales}


# ------------------------------------------------------------------ main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--recordings", nargs="*", default=[], help="folders with dbc- recordings / sync-app uploads")
    ap.add_argument("--db", help="published forever.json(.gz) - item names, nyi")
    ap.add_argument("--fixes", help="fixes.json (combblock, nyi)")
    ap.add_argument("--comb-json", help="comb.json (blocked senders)")
    ap.add_argument("--store", help="local archive folder (tests); else --repo's releases")
    ap.add_argument("--repo", help="owner/name for the release archive")
    ap.add_argument("--report", help="write a short markdown report")
    ap.add_argument("--rebuild", action="store_true",
                    help="start the archive over from what the uploads hold (old day files / histories replaced)")
    a = ap.parse_args()
    if not a.store and not a.repo:
        sys.exit("economy: --store or --repo needed")

    import build, comb
    db = comb.load_db(a.db) if a.db and os.path.exists(a.db) else {}
    fixes = json.load(open(a.fixes, encoding="utf-8")) if a.fixes and os.path.exists(a.fixes) else {}
    blocked = []
    if a.comb_json and os.path.exists(a.comb_json):
        blocked = (json.load(open(a.comb_json, encoding="utf-8")) or {}).get("blocked") or []
    chk = Checker(db, fixes, blocked)
    recs = build.load_recordings(a.recordings) if a.recordings else []
    store = Store(a.store, a.repo)

    seen = set() if a.rebuild else set(store.get_json("economy", "seen.json.gz", []))
    index = {"houses": {}, "rules": {}} if a.rebuild else store.get_json("economy", "index.json", {"houses": {}, "rules": {}})
    new_days = defaultdict(list)                  # day -> [archive lines]
    added_scans = added_sales = 0
    house_new = defaultdict(int)
    for path, var, data in recs:
        if var != "DBCollectorData" or not isinstance(data, dict):
            continue
        sender = comb.sender_of(os.path.basename(str(path)))
        if sender in chk.block:
            chk.log["skipped: blocked sender %s" % sender] += 1
            continue
        for house, rules, t, sc in chk.scans(sender, data):
            # the same scan can come twice (the PC sync and the sync app, under different sender names): the scan's
            # own content identifies it too
            sid = "%s|%d|%s" % (house, t, sender)
            did = "%s|%d|#%s" % (house, t, hashlib.md5(",".join(":".join(map(str, r)) for r in sc["rows"]).encode()).hexdigest()[:16])
            if sid in seen or did in seen:
                continue
            seen.add(sid)
            seen.add(did)
            new_days[day_of(t)].append({"type": "scan", "house": house, "t": t, "sender": sender, "by": sc["by"],
                                        "v": sc["v"], "rules": rules, "rows": [":".join(map(str, r)) for r in sc["rows"]]})
            added_scans += 1
            house_new[house] += 1
        for rk, sig, e in chk.sales(sender, data):
            sid = "sold|%s|%s" % (rk, sig)
            if sid in seen:
                continue
            seen.add(sid)
            new_days[day_of(e["t"])].append(dict(e, type="sold", rules=rk, sender=sender))
            added_sales += 1

    touched_houses, touched_rules = set(), set()
    day_lines = {}
    for d, lines in sorted(new_days.items()):
        tag, name = "economy-" + d[:7], "ah-%s.jsonl.gz" % d
        old = None if a.rebuild else store.get(tag, name)
        old_lines = gzip.decompress(old).decode("utf-8").splitlines() if old else []
        allj = [json.loads(x) for x in old_lines if x.strip()] + lines
        allj.sort(key=lambda e: (e.get("type"), e.get("house") or e.get("rules"), e.get("t")))
        store.put(tag, name, gzip.compress("\n".join(json.dumps(e, separators=(",", ":"), ensure_ascii=False)
                                                     for e in allj).encode("utf-8"), 9, mtime=0))
        day_lines[d] = allj
        touched_houses |= {e["house"] for e in lines if e["type"] == "scan"}
        touched_rules |= {e["rules"] for e in lines if e["type"] == "sold"}

    # daily history of each touched house (re-made for the touched days from that day's whole archive file)
    histories = {}
    for house in sorted(touched_houses):
        hist = {} if a.rebuild else store.get_json("economy", "history-%s.json.gz" % slug(house), {})
        e = index["houses"].setdefault(house, {"scans": 0, "days": 0, "senders": []})
        ruleset, realm, rid, side = house.split("|")
        e.update(ruleset=ruleset, realm=realm, realmId=None if rid == "?" else int(rid) if rid.isdigit() else rid, side=side)
        for d, allj in day_lines.items():
            scans = [(x["t"], x["sender"], [[r.split(":")[0]] + [int(v) for v in r.split(":")[1:13]] +
                                            (r.split(":")[13:14] or []) for r in x["rows"]])
                     for x in allj if x["type"] == "scan" and x["house"] == house]
            if not scans:
                continue
            for item, vals in day_rows(scans).items():
                hist.setdefault(item, {})[d] = vals
        days = sorted({d for byday in hist.values() for d in byday})
        e["days"] = len(days)
        e["firstDay"], e["lastDay"] = (days[0], days[-1]) if days else (None, None)
        allscans = [x for allj in day_lines.values() for x in allj if x["type"] == "scan" and x["house"] == house]
        e["scans"] = e.get("scans", 0) + house_new[house]
        e["senders"] = sorted(set(e.get("senders", [])) | {x["sender"] for x in allscans})
        e["first"] = min([e.get("first") or 10 ** 12] + [x["t"] for x in allscans])
        e["last"] = max([e.get("last") or 0] + [x["t"] for x in allscans])
        store.put_json("economy", "history-%s.json.gz" % slug(house), hist)
        histories[house] = hist

    sold = {} if a.rebuild else store.get_json("economy", "sold.json.gz", {})
    if touched_rules:
        for d, allj in day_lines.items():
            per = defaultdict(lambda: defaultdict(lambda: [0, 0, 0, None, 0, 0, 0]))
            for x in allj:
                if x["type"] != "sold":
                    continue
                item = x.get("item") or "n:" + x["name"]
                v = per[x["rules"]][item]
                unit = x["p"] // max(1, x["c"])
                if x["k"] == "seller":
                    v[0] += x["c"]; v[1] += 1; v[2] += x["p"]
                    v[3] = unit if v[3] is None else min(v[3], unit); v[4] = max(v[4], unit)
                else:
                    v[5] += x["c"]; v[6] += x["p"]
            for rk, items in per.items():
                for item, v in items.items():
                    v[3] = v[3] or 0
                    sold.setdefault(rk, {}).setdefault(item, {})[d] = v
        for rk in touched_rules:
            index["rules"][rk] = {"days": len({d for it in sold.get(rk, {}).values() for d in it})}
        store.put_json("economy", "sold.json.gz", sold)

    if a.rebuild and store.repo:
        # histories of houses that no longer exist (renamed keys) go
        keep = {"history-%s.json.gz" % slug(h) for h in index["houses"]}
        r = store._gh("release", "view", "economy", "-R", store.repo, "--json", "assets", "--jq", ".assets[].name", check=False)
        for name in (r.stdout or "").split():
            if name.startswith("history-") and name not in keep:
                store._gh("release", "delete-asset", "economy", name, "-R", store.repo, "-y", check=False)
                print("removed old", name)
    if new_days:
        index["updated"] = int(time.time())
        store.put_json("economy", "index.json", index)
        store.put_json("economy", "seen.json.gz", sorted(seen))
        # what the addon ships: every house's latest prices (histories of untouched houses fetched once)
        for house in index["houses"]:
            if house not in histories:
                histories[house] = store.get_json("economy", "history-%s.json.gz" % slug(house), {})
        store.put_json("economy", "ingame.json.gz", ingame(index, histories, sold))

    lines = ["## Auction house history", "",
             "%d new scans, %d new finished auctions, %d houses in the archive." % (added_scans, added_sales, len(index["houses"]))]
    for k, n in sorted(chk.log.items()):
        lines.append("- %s: %d" % (k, n))
    rep = "\n".join(lines) + "\n"
    print(rep)
    if a.report:
        with open(a.report, "w", encoding="utf-8") as f:
            f.write(rep)


if __name__ == "__main__":
    main()
