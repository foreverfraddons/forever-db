"""The WoW Forever client's spell, talent and item-set data -> source json for tools/merge.py.

Read from the client's own tables (wago.tools CSVs for the build, like tools/import_locales.py), so Forever's new and
reworked spells (the Banes, Drain Hope, the Incubus ...), its talent trees and its item-set bonuses come straight
from the game.

  spell[id] = {n = name, r = rank / subtext, d = description, ad = aura description, cast = ms, dur = ms (-1 = until
               cancelled), rng = {min, max} yards, cost = power cost, pct = % of base mana, ptype = power type
               (0 mana, 1 rage, 3 energy ...), cd = ms, ccd = category ms, gcd = ms, reag = {item: count},
               lvl = spell level, base = base level, max = max level, focus = spell focus (sfocus), school = mask}
  talent[id] = {tab = talent tab, tier, col, ranks = {spell, ...}, pre = {talent, rank}}
  ttab[id]   = {n = name, cls = class mask, pet = pet talent mask, order, icon}
  iset[id]   = {n = name, items = {item, ...}, bonus = {{pieces, spell}, ...}, skill, skillRank}
  sfocus[id] = name of a spell focus ("Moonwell", "Anvil", "Forge" ...)
  smake[spell] = the item the spell makes (SpellEffect CREATE_ITEM)
  lockpick[lock] = lockpicking skill the lock needs (Lock.db2)
  tcost["from>to"] = flight cost in copper (TaxiPath.db2, node ids as in taxi / spf.TaxiNodes)

Which spells: every spell the client names (SpellName), so also Forever's spells learned from books / runes; first of all
every spell in SkillLineAbility (class, race, profession, pet), the talents' ranks, the item sets'
bonus spells, the spells of --spells json files (ieff / seff / sla / tspell / trainer) and the spells they teach.

  python tools/import_spells.py <build> <cache> <out.json> [--english <csv folder>] [--files DIR] [--spells a.json,b.json]
"""
import argparse, json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from import_locales import Source  # noqa: E402


def num(v):
    try:
        f = float(v)
        return int(f) if f == int(f) else f
    except (TypeError, ValueError):
        return None


def cols(row, prefix):
    """values of prefix_0, prefix_1 ... in order"""
    out = []
    for i in range(32):
        k = "%s_%d" % (prefix, i)
        if k not in row:
            break
        out.append(row[k])
    return out


def by(rows, key="ID"):
    out = {}
    for r in rows or []:
        k = num(r.get(key))
        if k is not None:
            out.setdefault(k, r)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("build")
    ap.add_argument("cache")
    ap.add_argument("out")
    ap.add_argument("--english")
    ap.add_argument("--files")
    ap.add_argument("--spells", help="json files whose spells are wanted too, comma separated")
    a = ap.parse_args()
    src = Source(a.build, a.cache, a.files, a.english)

    def T(name):
        rows = src.rows(name, "enUS") or []
        print("%s: %d rows%s" % (name, len(rows), (" " + ",".join(list(rows[0].keys())[:40])) if rows else ""), flush=True)
        return rows

    want = set()
    # --- talents
    talent, ttab = {}, {}
    for r in T("TalentTab"):
        i = num(r.get("ID"))
        if i is None:
            continue
        ttab[i] = {k: v for k, v in (("n", r.get("Name_lang")), ("cls", num(r.get("ClassMask"))), ("pet", num(r.get("PetTalentMask"))),
                                     ("order", num(r.get("OrderIndex"))), ("icon", num(r.get("SpellIconID")))) if v not in (None, "")}
    for r in T("Talent"):
        i = num(r.get("ID"))
        if i is None:
            continue
        ranks = [num(x) for x in cols(r, "SpellRank") if num(x)]
        if not ranks and num(r.get("SpellID")):
            ranks = [num(r.get("SpellID"))]
        pre = [[num(t_), num(rk) or 0] for t_, rk in zip(cols(r, "PrereqTalent"), cols(r, "PrereqRank")) if num(t_)]
        e = {"tab": num(r.get("TabID")), "tier": num(r.get("TierID")), "col": num(r.get("ColumnIndex")), "ranks": ranks}
        if pre:
            e["pre"] = pre[0] if len(pre) == 1 else pre
        talent[i] = e
        want.update(ranks)

    # --- item sets and their bonuses
    iset = {}
    for r in T("ItemSet"):
        i = num(r.get("ID"))
        if i is None:
            continue
        e = {"n": r.get("Name_lang") or "", "items": [num(x) for x in cols(r, "ItemID") if num(x)]}
        bon = [[num(th), num(sp)] for sp, th in zip(cols(r, "SetSpellID"), cols(r, "SetThreshold")) if num(sp)]
        if bon:
            e["bonus"] = bon
        if num(r.get("RequiredSkill")):
            e["skill"], e["skillRank"] = num(r.get("RequiredSkill")), num(r.get("RequiredSkillRank"))
        iset[i] = e
    for r in T("ItemSetSpell"):
        s, sp = num(r.get("ItemSetID")), num(r.get("SpellID"))
        if s in iset and sp:
            b = iset[s].setdefault("bonus", [])
            if [num(r.get("Threshold")), sp] not in b:
                b.append([num(r.get("Threshold")), sp])
    for e in iset.values():
        if "bonus" in e:
            e["bonus"].sort()
            want.update(sp for _, sp in e["bonus"])

    # --- which spells
    sla = T("SkillLineAbility")
    want.update(num(r.get("Spell")) for r in sla if num(r.get("Spell")))
    # sla from this build (the newest client on wago.tools): same row shape as import_client's, but only spells the
    # client still names - Forever removed spells (e.g. the old Alchemy healing potions) but kept their rows
    named = {num(r.get("ID")) for r in T("SpellName") if r.get("Name_lang")}
    sla_out = {}
    for r in sla:
        sp = num(r.get("Spell"))
        if sp and sp in named:
            sla_out.setdefault(sp, []).append([num(r.get("SkillLine")), num(r.get("MinSkillLineRank")), num(r.get("TrivialSkillLineRankLow")),
                                               num(r.get("TrivialSkillLineRankHigh")), num(r.get("AcquireMethod")), num(r.get("ClassMask")),
                                               num(r.get("NumSkillUps")), num(r.get("SupercedesSpell"))])
    sla_gone = sorted({num(r.get("Spell")) for r in sla if num(r.get("Spell")) and num(r.get("Spell")) not in named})
    for p in (a.spells or "").split(","):
        if p and os.path.exists(p):
            d = json.load(open(p, encoding="utf-8"))
            for k in list((d.get("seff") or {})) + list((d.get("sla") or {})) + list((d.get("tspell") or {})):
                if num(k):
                    want.add(num(k))
            for v in (d.get("tspell") or {}).values():
                if isinstance(v, dict) and v.get("learn"):
                    want.add(v["learn"])
            for tr in (d.get("trainer") or {}).values():
                for k in (tr.get("s") or {}) if isinstance(tr, dict) else ():
                    if num(k):
                        want.add(num(k))
            for spells in (d.get("nspell") or {}).values():      # what mobs cast: their names / school / cast time too
                for k in spells or {}:
                    if num(k):
                        want.add(num(k))
            for rows in (d.get("ieff") or {}).values():
                for e in rows or []:
                    if isinstance(e, list) and e and num(e[0]):
                        want.add(num(e[0]))
    want.discard(None)

    # --- the spell tables
    names = by(T("SpellName"))
    texts = by(T("Spell"))
    misc = {}
    for r in T("SpellMisc"):
        s = num(r.get("SpellID"))
        if s and (num(r.get("DifficultyID")) or 0) == 0:
            misc.setdefault(s, r)
    casts, durs, rngs = by(T("SpellCastTimes")), by(T("SpellDuration")), by(T("SpellRange"))
    power = {}
    for r in T("SpellPower"):
        s = num(r.get("SpellID"))
        if s and (num(r.get("OrderIndex")) or 0) == 0:
            power.setdefault(s, r)
    cds = {}
    for r in T("SpellCooldowns"):
        s = num(r.get("SpellID"))
        if s and (num(r.get("DifficultyID")) or 0) == 0:
            cds.setdefault(s, r)
    reag = {num(r.get("SpellID")): r for r in T("SpellReagents") if num(r.get("SpellID"))}
    lvls = {}
    for r in T("SpellLevels"):
        s = num(r.get("SpellID"))
        if s and (num(r.get("DifficultyID")) or 0) == 0:
            lvls.setdefault(s, r)
    req = {num(r.get("SpellID")): r for r in T("SpellCastingRequirements") if num(r.get("SpellID"))}
    sfocus = {num(r.get("ID")): r.get("Name_lang") for r in T("SpellFocusObject") if num(r.get("ID"))}

    # every spell the client names: Forever's new abilities aren't all in SkillLineAbility (learned from books,
    # talents, runes ...), so nothing is left out
    want.update(k for k, r in names.items() if r.get("Name_lang"))
    spell = {}
    for s in sorted(want):
        e = {}
        n = names.get(s)
        if n and n.get("Name_lang"):
            e["n"] = n["Name_lang"]
        t = texts.get(s) or {}
        for k, c in (("r", "NameSubtext_lang"), ("d", "Description_lang"), ("ad", "AuraDescription_lang")):
            if t.get(c):
                e[k] = t[c]
        m = misc.get(s)
        if m:
            ct = casts.get(num(m.get("CastingTimeIndex")))
            if ct and num(ct.get("Base")) is not None:
                e["cast"] = num(ct["Base"])
            du = durs.get(num(m.get("DurationIndex")))
            if du and num(du.get("Duration")) is not None:
                e["dur"] = num(du["Duration"])
            rg = rngs.get(num(m.get("RangeIndex")))
            if rg:
                e["rng"] = [num(rg.get("RangeMin_0")) or 0, num(rg.get("RangeMax_0")) or 0]
            if num(m.get("SchoolMask")):
                e["school"] = num(m["SchoolMask"])
        p = power.get(s)
        if p:
            for k, c in (("cost", "ManaCost"), ("pct", "PowerCostPct"), ("ptype", "PowerType")):
                if num(p.get(c)):
                    e[k] = num(p[c])
        c = cds.get(s)
        if c:
            for k, col in (("cd", "RecoveryTime"), ("ccd", "CategoryRecoveryTime"), ("gcd", "StartRecoveryTime")):
                if num(c.get(col)):
                    e[k] = num(c[col])
        rr = reag.get(s)
        if rr:
            items = {num(i): num(n_) for i, n_ in zip(cols(rr, "Reagent"), cols(rr, "ReagentCount")) if num(i) and num(i) > 0}
            if items:
                e["reag"] = items
        lv = lvls.get(s)
        if lv:
            for k, col in (("lvl", "SpellLevel"), ("base", "BaseLevel"), ("max", "MaxLevel")):
                if num(lv.get(col)):
                    e[k] = num(lv[col])
        q = req.get(s)
        if q and num(q.get("RequiresSpellFocus")):
            e["focus"] = num(q["RequiresSpellFocus"])
        if e:
            spell[s] = e
    # what a spell makes: SpellEffect CREATE_ITEM (24) -> smake[spell] = item (recipes, conjures, enchanting rods ...)
    smake = {}
    for r in T("SpellEffect"):
        sp, it = num(r.get("SpellID")), num(r.get("EffectItemType"))
        if sp and it and it > 0 and num(r.get("Effect")) == 24 and sp not in smake:
            smake[sp] = it
    # objects a spell puts down (camp features, campfires, ovens ...): SpellEffect 50 TRANS_DOOR / 76 SUMMON_OBJECT_WILD /
    # 104-107 summon object slot, MiscValue_0 = gameobject entry -> sobj[spell] = [object, ...]
    sobj, values = {}, {}
    for r in T("SpellEffect"):
        sp, ef = num(r.get("SpellID")), num(r.get("Effect"))
        if not sp or num(r.get("DifficultyID")):
            continue
        bp = r.get("EffectBasePointsF") or r.get("EffectBasePoints")
        try:
            values[(sp, (num(r.get("EffectIndex")) or 0) + 1)] = float(bp) if bp not in (None, "") else 0.0
        except ValueError:
            pass
        if ef in (50, 76, 104, 105, 106, 107) and num(r.get("EffectMiscValue_0")):
            lst = sobj.setdefault(sp, [])
            if num(r["EffectMiscValue_0"]) not in lst:
                lst.append(num(r["EffectMiscValue_0"]))

    # descriptions: fill in $s1 / $m1 (an effect's value), $d (duration) and $12345s1 (another spell's value), the way
    # the game's tooltip does - e.g. "the placement of up to $s1 additional camp features" -> "up to 3 ..."
    def dur_text(ms):
        if not ms or ms < 0:
            return None
        s_ = ms // 1000
        if s_ >= 3600 and s_ % 3600 == 0:
            return "%d hour%s" % (s_ // 3600, "" if s_ == 3600 else "s")
        if s_ >= 60 and s_ % 60 == 0:
            return "%d min" % (s_ // 60)
        return "%d sec" % s_

    def fill(text, sid):
        def val(m):
            other, kind, idx = m.group(1), m.group(2), m.group(3)
            src = int(other) if other else sid
            if kind == "d":
                t = dur_text((spell.get(src) or {}).get("dur"))
                return t if t else m.group(0)
            v = values.get((src, int(idx or 1)))
            if v is None:
                return m.group(0)
            v = abs(v)
            return str(int(v)) if v == int(v) else ("%.1f" % v).rstrip("0").rstrip(".")
        return re.sub(r"\$(\d+)?([smd])(\d)?(?![a-zA-Z])", val, text)
    filled = 0
    for sid, e in spell.items():
        for k in ("d", "ad"):
            if e.get(k) and "$" in e[k]:
                t = fill(e[k], sid)
                if t != e[k]:
                    e[k] = t
                    filled += 1

    # items from the newest client (ItemSparse): fills what older tables miss - Forever's new items (campfire kits,
    # blueprints, camp gear) had no quality, level, required skill or price
    isparse = {}
    for r in T("ItemSparse"):
        i = num(r.get("ID"))
        if i:
            isparse[i] = [r.get("Display_lang") or None, num(r.get("OverallQualityID")), num(r.get("RequiredLevel")),
                          num(r.get("ItemLevel")), num(r.get("AllowableClass")), num(r.get("RequiredSkill")),
                          num(r.get("RequiredSkillRank")), num(r.get("BuyPrice")), num(r.get("SellPrice")),
                          num(r.get("MinFactionID")), num(r.get("MinReputation"))]

    # reputation: FactionTemplate -> Faction; ftrep[template] = faction with a reputation bar, rfac[faction] = name
    # rfaci[faction] = [side "a" / "h" / "b", parent faction, description] (ReputationRaceMask: who has the bar)
    rfac, ftrep, rfaci = {}, {}, {}
    ALLI, HORDE = 1 | 4 | 8 | 64 | 1024, 2 | 16 | 32 | 128 | 512
    for r in T("Faction"):
        if num(r.get("ID")) and (num(r.get("ReputationIndex")) if r.get("ReputationIndex") not in (None, "") else -1) >= 0:
            rfac[num(r["ID"])] = r.get("Name_lang") or ""
            mask = 0
            for i in range(4):
                mask |= num(r.get("ReputationRaceMask_%d" % i)) or 0
            side = "b" if not mask or (mask & ALLI and mask & HORDE) else "a" if mask & ALLI else "h" if mask & HORDE else "b"
            rfaci[num(r["ID"])] = [side, num(r.get("ParentFactionID")) or None, r.get("Description_lang") or None]
    for r in T("FactionTemplate"):
        if num(r.get("ID")) and num(r.get("Faction")) in rfac:
            ftrep[num(r["ID"])] = num(r["Faction"])

    # disenchanting rules (ItemDisenchantLoot): which loot an item gets by class (2 weapon, 4 armor), sub class
    # (-1 any), quality and item level -> drule = [[class, sub class, quality, min ilvl, max ilvl, loot id, skill], ...]
    drule = sorted([[num(r.get("Class")), num(r.get("Subclass")), num(r.get("Quality")), num(r.get("MinLevel")),
                     num(r.get("MaxLevel")), num(r.get("ID")), num(r.get("SkillRequired")) or 0]
                    for r in T("ItemDisenchantLoot") if num(r.get("ID"))], key=lambda x: (x[0] or 0, x[2] or 0, x[3] or 0))

    # the newest client's item and quest data, so it replaces the Classic Era server databases field by field
    # (merge.py: this source wins every field it has; recordings still win in build.py):
    #   item[id]  = [name, quality, req level, ilvl, class, sub class, slot, icon, classes, skill, skill rank, races,
    #                min faction, min standing]  (ItemSparse + Item)
    #   iprice[id] = [buy, sell]   iinfo[id] = [bonding, stack, max count, bag slots, speed ms, item set, lock,
    #                starts quest, bag family, PvP rank, description, material, inventory time limit]
    #   qclient[quest] = 1 for every quest the client knows (QuestV2); creature rows for the few it has (Creature)
    icls = {num(r.get("ID")): r for r in T("Item") if num(r.get("ID"))}
    item_rows, iprice_c, iinfo = {}, {}, {}
    for r in T("ItemSparse"):
        i = num(r.get("ID"))
        if not i:
            continue
        c = icls.get(i) or {}
        race = num(r.get("AllowableRace_0"))
        item_rows[i] = [r.get("Display_lang") or None, num(r.get("OverallQualityID")), num(r.get("RequiredLevel")),
                        num(r.get("ItemLevel")), num(c.get("ClassID")), num(c.get("SubclassID")), num(r.get("InventoryType")),
                        num(c.get("IconFileDataID")), num(r.get("AllowableClass")), num(r.get("RequiredSkill")) or None,
                        num(r.get("RequiredSkillRank")) or None, race if race not in (None, -1, 0) else None,
                        num(r.get("MinFactionID")) or None, num(r.get("MinReputation")) if num(r.get("MinFactionID")) else None]
        if num(r.get("BuyPrice")) or num(r.get("SellPrice")):
            iprice_c[i] = [num(r.get("BuyPrice")) or 0, num(r.get("SellPrice")) or 0]
        iinfo[i] = [num(r.get("Bonding")), num(r.get("Stackable")), num(r.get("MaxCount")), num(r.get("ContainerSlots")),
                    num(r.get("ItemDelay")), num(r.get("ItemSet")) or None, num(r.get("LockID")) or None,
                    num(r.get("StartQuestID")) or None, num(r.get("BagFamily")) or None, num(r.get("RequiredPVPRank")) or None,
                    r.get("Description_lang") or None, num(r.get("Material")), num(r.get("DurationInInventory")) or None]
    qclient = {num(r.get("ID")): 1 for r in T("QuestV2") if num(r.get("ID"))}
    npc_rows = {}
    for r in T("Creature"):
        if num(r.get("ID")) and r.get("Name_lang"):
            npc_rows[num(r["ID"])] = [r["Name_lang"], r.get("Title_lang") or None, None, None, num(r.get("Classification"))]

    # locks: the lockpicking skill a lock asks for (Type 2 = lock type, Index 1 = Lockpicking)
    # ... and gathering: glock[lock] = ["h" Herbalism (Index 2) / "m" Mining (Index 3), skill] (Ivy #13)
    lockpick, glock = {}, {}
    for r in T("Lock"):
        i = num(r.get("ID"))
        for ty, ix, sk in zip(cols(r, "Type"), cols(r, "Index") or cols(r, "_Index"), cols(r, "Skill")):   # wago: _Index_n
            if i and num(ty) == 2 and num(ix) == 1 and i not in lockpick:
                lockpick[i] = num(sk) or 0
            elif i and num(ty) == 2 and num(ix) in (2, 3) and i not in glock:
                glock[i] = ["h" if num(ix) == 2 else "m", num(sk) or 0]
    # flight costs: TaxiPath -> tcost["from>to"] = copper
    tcost = {}
    for r in T("TaxiPath"):
        f_, t_, c = num(r.get("FromTaxiNode")), num(r.get("ToTaxiNode")), num(r.get("Cost"))
        if f_ and t_ and c is not None:
            tcost["%d>%d" % (f_, t_)] = c
    print("spells: %d of %d wanted, talents %d in %d tabs, item sets %d (%d with bonuses), spell focuses %d, "
          "spells that make an item %d, lockpicking locks %d, flight costs %d, skill line spells %d (%d removed from the client), "
          "descriptions filled in %d, spells that place objects %d, items from ItemSparse %d, reputation factions %d"
          % (len(spell), len(want), len(talent), len(ttab), len(iset), sum(1 for v in iset.values() if v.get("bonus")), len(sfocus),
             len(smake), len(lockpick), len(tcost), len(sla_out), len(sla_gone), filled, len(sobj), len(isparse), len(rfac)))
    if src.failed:
        # (audit 2026-12-13) a failed fetch used to give an empty import that the build then cached as good
        sys.exit("spells: %d tables could not be fetched (%s) - not written" % (len(src.failed), ", ".join(src.failed[:8])))
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump({"spell": spell, "talent": talent, "ttab": ttab, "iset": iset, "sfocus": sfocus,
                   "smake": smake, "lockpick": lockpick, "glock": glock, "tcost": tcost, "sla": sla_out,
                   "slagone": {str(x): 1 for x in sla_gone}, "sbuild": {"build": a.build},
                   "sobj": sobj, "isparse": isparse, "rfac": rfac, "ftrep": ftrep, "rfaci": rfaci,
                   "drule": {"rules": drule}, "item": item_rows, "iprice": iprice_c, "iinfo": iinfo, "qclient": qclient,
                   "npc": npc_rows}, f,
                  separators=(",", ":"), ensure_ascii=False)


if __name__ == "__main__":
    main()
