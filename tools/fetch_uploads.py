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
    have = set()
    for folder in folders:
        for path in glob.glob(os.path.join(folder, "**", "dbc-*.lua"), recursive=True):
            with open(path, encoding="utf-8-sig", errors="replace") as f:
                head = f.read(4000)
            cid = re.search(r'\["id"\] = "([0-9a-z]{12})"', head)
            epoch = re.search(r'\["epoch"\] = (\d+)', head)
            if cid and epoch:
                have.add((cid.group(1), int(epoch.group(1))))
    return have


def main():
    base, out, own = sys.argv[1].rstrip("/"), sys.argv[2], sys.argv[3:]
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
        if (cid, epoch) in have:
            skipped += 1
            continue
        text = get(base + "/v1/export?" + urllib.parse.urlencode({"user": user, "id": cid, "epoch": epoch}), key)
        if not re.match(r"DBCollectorData\s*=\s*\{", text):
            continue
        with open(os.path.join(out, "dbc-u%sx%s-e%d.lua" % (user[:12], cid[:6], epoch)), "w", encoding="utf-8") as f:
            f.write(text)
        n += 1
    print("sync app uploads: %d fetched, %d already sent by our own sync" % (n, skipped))


if __name__ == "__main__":
    main()
