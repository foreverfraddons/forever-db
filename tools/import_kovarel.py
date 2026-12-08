#!/usr/bin/env python3
"""Kovarel's WoW Forever reputation reference (https://kovarel.com/wow-forever/factions) -> kovarel/kovarel.json

Used with permission (Kovarel, 2026-12-07: "you're welcome to use the Forever reputation data from Kovarel",
credit Kovarel with a link back; the underlying game facts are Blizzard's). Fetched politely (one page every
2 s, our own user agent, only the faction pages robots.txt allows) by the weekly workflow kovarel.yml, never by
the build itself. The build only fills gaps with it: the Forever client and our recordings still win.

Output:
  {"fetched": unix time, "source": url,
   "factions": {faction: {"name", "side": "a"/"h"/"", "qm": [npc, ...],
                          "rewards": [[standing 4-7, item, vendor npc or 0], ...],
                          "quests": [[quest, reputation], ...]}}}

  python tools/import_kovarel.py kovarel/kovarel.json            (fetch from the site)
  python tools/import_kovarel.py out.json --files DIR            (parse saved pages: factions.html, f<id>.html)
"""
import argparse
import html as H
import json
import os
import re
import sys
import time
import urllib.request

SITE = "https://kovarel.com"
LIST = SITE + "/wow-forever/factions"
UA = "ForeverDB-importer/1.0 (+https://github.com/foreverfraddons/forever-db; used with Kovarel's permission)"
DELAY = 2.0


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    for attempt in range(3):
        try:
            return urllib.request.urlopen(req, timeout=60).read().decode("utf-8", "replace")
        except Exception as e:      # noqa: BLE001 - retry, then give up on this page
            print("  %s: %s" % (url, e), file=sys.stderr)
            time.sleep(5 * (attempt + 1))
    return None


def faction_links(page):
    out = {}
    for fid, slug in re.findall(r'href="/wow-forever/factions/(\d+)-([a-z0-9-]+)"', page):
        out.setdefault(int(fid), slug)
    return out


def text(s):
    return H.unescape(re.sub(r"<[^>]+>", " ", s or "")).strip()


def parse_faction(fid, page):
    f = {"name": "", "side": "", "qm": [], "rewards": [], "quests": []}
    m = re.search(r"<h1[^>]*>(.*?)</h1>", page, re.S)
    f["name"] = re.sub(r"\s+", " ", text(m.group(1))) if m else ""
    # quick facts: side + quartermasters (npc links inside the fact list)
    m = re.search(r'class="wow-classic-fact-list"(.*?)</(?:dl|ul|section)>', page, re.S)
    facts = m.group(1) if m else ""
    side = re.search(r"Side:?\s*(?:</[^>]+>\s*)*(?:<[^>]+>\s*)*(Alliance|Horde|Both)", facts or page)
    if side:
        f["side"] = {"Alliance": "a", "Horde": "h"}.get(side.group(1), "")
    qm_part = re.search(r"Quartermasters?(.*?)(?:Side|Reputation quests|Starting standing|</(?:dl|ul|section)>)", facts, re.S)
    if qm_part:
        f["qm"] = sorted({int(n) for n in re.findall(r'/wow-forever/npcs/(\d+)-', qm_part.group(1))})
    # rewards: <tr data-wow-reputation-reward-row="wow-forever:faction:F:STANDING:wow-forever:item:ITEM"> ... vendor npc link
    for row in re.finditer(r'<tr[^>]*data-wow-reputation-reward-row="wow-forever:faction:(\d+):(\d+):wow-forever:(\w+):(\d+)"[^>]*>(.*?)</tr>',
                           page, re.S):
        if int(row.group(1)) != fid or row.group(3) != "item":
            continue
        src = re.search(r'data-col="source"[^>]*>(.*?)</td>', row.group(5), re.S)
        npc = re.search(r'/wow-forever/npcs/(\d+)-', src.group(1)) if src else None
        f["rewards"].append([int(row.group(2)), int(row.group(4)), int(npc.group(1)) if npc else 0])
    # quests: <tr data-faction-quest-row="wow-forever:quest:Q"> ... <td data-col="reputation">+150</td>
    for row in re.finditer(r'<tr[^>]*data-faction-quest-row="wow-forever:quest:(\d+)"[^>]*>(.*?)</tr>', page, re.S):
        rep = re.search(r'data-col="reputation"[^>]*>\s*([+-]?[\d,]+)', row.group(2))
        if rep:
            f["quests"].append([int(row.group(1)), int(rep.group(1).replace(",", ""))])
    f["qm"] = sorted(set(f["qm"]) | {r[2] for r in f["rewards"] if r[2]}) if not f["qm"] else f["qm"]
    return f


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--files", help="folder with factions.html and f<id>.html (tests)")
    a = ap.parse_args()
    get = (lambda name, url: open(os.path.join(a.files, name), encoding="utf-8").read()
           if os.path.exists(os.path.join(a.files, name)) else None) if a.files else (lambda name, url: fetch(url))
    listing = get("factions.html", LIST)
    if not listing:
        sys.exit("kovarel: the faction list could not be read")
    links = faction_links(listing)
    out = {"fetched": int(time.time()), "source": LIST, "factions": {}}
    for i, (fid, slug) in enumerate(sorted(links.items())):
        if not a.files and i:
            time.sleep(DELAY)
        page = get("f%d.html" % fid, "%s/%d-%s" % (LIST, fid, slug))
        if not page:
            continue
        f = parse_faction(fid, page)
        if f["rewards"] or f["quests"] or f["qm"]:
            out["factions"][str(fid)] = f
    if not out["factions"]:
        sys.exit("kovarel: no factions read - page layout changed?")
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    with open(a.out, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=0, sort_keys=True)
    n = out["factions"].values()
    print("kovarel: %d factions, %d rewards, %d quests, %d quartermasters" % (
        len(out["factions"]), sum(len(f["rewards"]) for f in n), sum(len(f["quests"]) for f in n), sum(len(f["qm"]) for f in n)))


if __name__ == "__main__":
    main()
