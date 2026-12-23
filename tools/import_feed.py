#!/usr/bin/env python3
"""Questicus' daily Economy posts and Blue notes (request R-10): foreverfraddons/Questicus feed/feed.json -> feed/feed.json
here, shipped as ForeverDB.feed = {date, blue, eco} (the shape of Questicus' Feed.lua).

  python tools/import_feed.py <Questicus' feed.json> <feed/feed.json>

Questicus' own tools/feed.py checks kinds, classes and lengths first (build.yml). This is the last look before every player
gets it: plain text only (no "|" codes, no control characters), https links, bounded sizes, a real date that isn't ahead.
Anything else, or a file older than the one here, keeps the last good one. Never fails the build."""
import datetime, json, os, re, sys

MAX_BYTES, MAX_ROWS, MAX_TEXT = 400000, 60, 400       # (Questicus' own limits come to about 105,000 bytes)
LUA_WORDS = set("and break do else elseif end false for function goto if in local nil not or repeat return then true until while".split())
DAY = re.compile(r"\d{4}-\d\d-\d\d")
BAD_TEXT = re.compile(r"[|\\\x00-\x1f\x7f\u2028\u2029]")


def clean(v, depth=0):
    """problem with a value, or None"""
    if v is None or depth > 6:
        return "empty or too deep"
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return None if abs(v) < 1e12 else "a number out of range"
    if isinstance(v, str):
        return "a text that is too long or has codes in it: %r" % v[:60] if len(v) > MAX_TEXT or BAD_TEXT.search(v) else None
    if isinstance(v, list):
        return next((p for p in (clean(x, depth + 1) for x in v[:MAX_ROWS + 1]) if p), None) if len(v) <= MAX_ROWS else "a list that is too long"
    if isinstance(v, dict):
        for k, x in v.items():
            if not re.fullmatch(r"[a-z][a-z0-9]{0,15}", str(k)) or k in LUA_WORDS:
                return "a field named %r" % str(k)[:30]
            p = clean(x, depth + 1)
            if p:
                return p
        return None
    return "an unknown value"


def problem(f, today=None):
    if not isinstance(f, dict) or set(f) != {"date", "blue", "eco"}:
        return "not {date, blue, eco}"
    today = today or datetime.datetime.now(datetime.timezone.utc).date()
    try:
        if not DAY.fullmatch(f["date"]):
            raise ValueError
        day = datetime.date.fromisoformat(f["date"])
    except (TypeError, ValueError):
        return "date %r" % (f["date"],)
    if day > today + datetime.timedelta(days=2):
        return "date %s is ahead" % day
    for part in ("blue", "eco"):
        if not isinstance(f[part], list):
            return "%s isn't a list" % part
        for e in f[part]:
            if not isinstance(e, dict) or not all(isinstance(e.get(k), str) and e[k] for k in ("id", "date", "title", "url")):
                return "%s: an entry without id / date / title / url" % part
            if not DAY.fullmatch(e["date"]):
                return "%s %s: date" % (part, e["id"][:20])
            if not re.fullmatch(r"https://[\w./%~+-]+", e["url"]):
                return "%s %s: url" % (part, e["id"][:20])
    return clean(f)


def load(path):
    """the feed at path, None (with a warning) when it isn't sound"""
    try:
        if os.path.getsize(path) > MAX_BYTES:
            raise ValueError("%d bytes" % os.path.getsize(path))
        with open(path, encoding="utf-8") as fh:
            f = json.load(fh)
        p = problem(f)
    except (OSError, ValueError, RecursionError) as e:
        p = str(e)
    if p:
        print("::warning::feed %s left out: %s" % (path, p))
        return None
    return {"date": f["date"], **{t: sorted(f[t], key=lambda e: e["date"], reverse=True) for t in ("blue", "eco")}}


def main():
    src, dst = sys.argv[1], sys.argv[2]
    new, old = load(src), load(dst) if os.path.exists(dst) else None
    if not new or (old and old["date"] > new["date"]):
        print("feed: the last good one stays (%s)" % (old["date"] if old else "none"))
        return
    if new != old:
        os.makedirs(os.path.dirname(dst) or ".", exist_ok=True)
        text = (json.dumps(new, ensure_ascii=False, indent=1) + "\n").encode("utf-8")     # (fails before anything is written)
        with open(dst + ".tmp", "wb") as fh:
            fh.write(text)
        os.replace(dst + ".tmp", dst)
    print("feed %s: %d blue notes, %d economy posts" % (new["date"], len(new["blue"]), len(new["eco"])))


if __name__ == "__main__":
    main()
