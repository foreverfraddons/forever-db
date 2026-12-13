"""Download what players sent with ForeverDB Sync (server/, a Cloudflare Worker) so the build can read it.

  EXPORT_KEY=... python tools/fetch_uploads.py https://<server> app-uploads [folders with our own dbc files ...]

Each upload becomes app-uploads/dbc-u<user>x<collector>-e<batch>.lua. They are DBCollectorData recordings, so
build.py keeps them in incoming/ and only the weekly checkup (tools/comb.py) lets them into a release.
A batch that our own sync already put into one of the given folders (same collector id and batch number) is
skipped, so a PC that runs both tools isn't counted twice.
"""
import glob, json, os, re, sys, urllib.request, urllib.parse


def get(url, key):
    req = urllib.request.Request(url, headers={"Authorization": "Bearer " + key, "User-Agent": "forever-db-build"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read().decode("utf-8")


def batches_in(folders):
    """(collector id, batch) -> the newest "saved" stamp our own PC sync has of it"""
    have = {}
    for folder in folders:
        for path in glob.glob(os.path.join(folder, "**", "dbc-*.lua"), recursive=True):
            with open(path, encoding="utf-8-sig", errors="replace") as f:
                text = f.read()
            cid = re.search(r'\["id"\] = "([0-9a-z]{12})"', text)
            epoch = re.search(r'\["epoch"\] = (\d+)', text)
            saved = re.search(r'\["saved"\] = (\d+)', text)
            if cid and epoch:
                k = (cid.group(1), int(epoch.group(1)))
                have[k] = max(have.get(k, 0), int(saved.group(1)) if saved else 0)
    return have


def other_blocks(text):
    """another top-level assignment after DBCollectorData's block (e.g. CommandCenterCollect = {...}): an upload is
    one DBCollectorData block, nothing else (audit 2026-12-13)"""
    return re.search(r"^(?!DBCollectorData\b)[A-Za-z_][A-Za-z0-9_]*\s*=", text, re.M) is not None


def trust_tag(user, prefixes, full):
    """file names keep the first 12 characters of the user id ("u..."), which the checkup's combtrust matches.
    When fixes.json lists the trusted users' full ids (combtrustFull), an upload whose first 12 characters match a
    trusted one but whose full id isn't listed is named "v..." instead, so it gets no trust; until then the full id
    is printed once so it can be added (audit 2026-12-13: 12 characters can be matched by brute force)."""
    if not any(("u" + user).startswith(p) for p in prefixes):
        return "u"
    if not full:
        print("::notice::trusted sync-app user u%s... full id: u%s (add it to fixes.json combtrustFull)" % (user[:12], user))
        return "u"
    return "u" if ("u" + user) in full else "v"


def main():
    base, out, own = sys.argv[1].rstrip("/"), sys.argv[2], sys.argv[3:]
    fx = {}
    if os.path.exists("fixes.json"):
        with open("fixes.json", encoding="utf-8") as f:
            fx = json.load(f)
    trust_prefixes = [t for t in map(str, fx.get("combtrust") or []) if t.startswith("u") and len(t) >= 9]
    trust_full = set(map(str, fx.get("combtrustFull") or []))
    key = os.environ.get("EXPORT_KEY", "")
    if not key:
        sys.exit("EXPORT_KEY is not set")
    os.makedirs(out, exist_ok=True)
    have = batches_in(own)
    uploads = json.loads(get(base + "/v1/export", key))["uploads"]
    n = skipped = 0
    for u in uploads:
        user, cid, epoch = str(u["user"]), str(u["cid"]), int(u["epoch"])
        if not (re.fullmatch(r"[0-9a-f]{20}", user) and re.fullmatch(r"[0-9a-z]{12}", cid)):
            continue
        # our own PC sync has this batch: skip it unless the app's copy is newer (2026-12-09: the user's auction
        # scan was in the app's upload only, the PC copy of the same batch was from before it)
        if (cid, epoch) in have and int(u.get("saved") or 0) <= have[(cid, epoch)]:
            skipped += 1
            continue
        try:
            text = get(base + "/v1/export?" + urllib.parse.urlencode({"user": user, "id": cid, "epoch": epoch}), key)
        except Exception as e:                 # one timeout doesn't lose the rest
            print("::warning::upload %s/%s/%d not fetched: %s" % (user[:6], cid[:6], epoch, str(e)[:80]))
            continue
        if not re.match(r"DBCollectorData\s*=\s*\{", text) or other_blocks(text):
            print("::warning::upload %s/%s/%d left out: not a single DBCollectorData block" % (user[:6], cid[:6], epoch))
            continue
        tag = trust_tag(user, trust_prefixes, trust_full)
        with open(os.path.join(out, "dbc-%s%sx%s-e%d.lua" % (tag, user[:12], cid[:6], epoch)), "w", encoding="utf-8") as f:
            f.write(text)
        n += 1
    print("sync app uploads: %d fetched, %d already sent by our own sync" % (n, skipped))


if __name__ == "__main__":
    main()
