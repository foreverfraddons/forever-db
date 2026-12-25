# forever-db

A World of Warcraft: Forever database that rebuilds itself and feeds any number of addons.

**Sources** (a "hive": every source adds what the others are missing, and they are cross-checked)

| Source | What it brings | Licence |
|---|---|---|
| WoW Forever client tables (wago.tools CSV exports, shipped by AllTheThings) | Exact game data: every item (name, quality, item level, required level, class, slot, icon), flight masters, UI maps and their world bounds, zones, achievements and criteria, holidays, recipes/skill spells, item use effects, transmog sets, battle pets | Blizzard Entertainment's game data |
| [AllTheThings](https://github.com/ATTWoWAddon/AllTheThings) (its WoW Forever database, run with `tools/att`) | Hand-curated Forever quests: givers, levels, positions on Forever's maps, rewards, vendors, drops | MIT |
| [QuestieDB](https://github.com/Questie/QuestieDB) (Forever flavor + its Forever corrections) | The only open data with **WoW Forever** content: Forever-only quests, NPCs, items and objects, new zones (Zephras Isle, Riverglades, Mount Hyjal...), Forever map positions, links from player traces | GPL-3.0 (see LICENSE-DATA.txt) |
| [VMaNGOS](https://github.com/vmangos/core) nightly dump | Very accurate 1.12 drop rates, vendors, quests, spawns | GPL-2.0-or-later |
| [cMaNGOS classic-db](https://github.com/cmangos/classic-db) | Same kinds of data, independently maintained | GPL-3.0 |
| [pfQuest](https://github.com/shagu/pfQuest) | Drop rates, map positions, names in 9 languages | MIT |
| [LegacyForever](https://github.com/cjber/legacy-forever) | Forever's Legacy challenges, exploration area outlines, where each criterion happens | GPL-3.0-or-later |
| [Shortest Path Forever](https://github.com/cjber/shortest-path-forever) | Travel network: flight paths and times, boats/zeppelins with timetables, portals, teleports, dungeon entrances, trainers, food/drink vendors, town areas | GPL-3.0-or-later |
| [Drop Tables](https://github.com/valcheffnet/DropTables) | Real WoW Forever loot counts (players' shares + Blackthornes Farmer, EG Link, Everloot): drop chances per kill, gold per kill, skinning, kill spots. Counted like our own recordings: after 20 kills the Forever rate replaces the base rate | data CC BY-SA 4.0 |
| [Kovarel](https://kovarel.com/wow-forever/factions) (used with permission) | WoW Forever reputation reference: every faction's rewards by standing, the quartermasters selling them, the quests and the reputation they give. Fills gaps only (fetched weekly by `kovarel.yml` into `kovarel/kovarel.json`) | compiled by Kovarel; game facts are Blizzard's |
| Command Center + Questicus recordings (`CommandCenterCollect`, `QuesticusCollect`) | What players actually see in Forever; replaces a drop rate once something was looted 20+ times | - |

Left out on purpose: MaNGOS Zero (CC BY-NC-SA, not compatible with GPL or CurseForge rewards), and every addon or
website that does not allow reuse (all-rights-reserved addons such as Blackthornes Farmer,
ForeverGold and GatherMate2; addons without a licence; data websites such as metaforge.app).
Wowhead is **not** scraped (their terms forbid it). Note: QuestieDB's *generated delta-base*
was built by the Questie team from Wowhead's Forever pages; set the repository variable
`QUESTIE_GENERATED` to `off` to leave that part out (traces and hand-written fixes stay).

**The rule: WoW Forever's own data and what players record in game always win, and are never overwritten.**
- The Forever client tables win every field they have; then the other Forever sources (QuestieDB Forever, AllTheThings); the 1.12 server databases only fill what's missing.
- Recordings (Command Center's Collector, Questicus) replace the sources and Drop Tables for everything they cover, from the first loot: names, levels, drop chances, money, skinning, fishing, quest rewards, givers, map spots. Drop Tables (other players' counts) replaces a base rate after 20 kills.
- Recordings are kept for good in `recorded/` (one JSON per recording file): counts only go up, spots and entries are only added, so a reset SavedVariables or a deleted file never takes recorded data out. An empty table in a new recording takes nothing out either. Character names don't stay in them: Questicus' `route` log is kept under a number made of the name.
- **Other players' data is combed before it's released.** DBCollector recordings and anything relayed in game from another player are kept in `incoming/` and never go into the database directly. Every Sunday (`.github/workflows/comb.yml`, or by hand) `tools/comb.py` checks them against the published database: junk and fakes are removed (spam or links in names, test names, impossible levels / counts / prices / money, never-in-game items, spots off the map, unknown tables), unusual entries are held until a second player sends the same thing (a renamed creature, item or quest, an item far above the creature's level, a vendor price far from the item's price, an object named like a creature, an unknown vendor or item), and a sender whose data is mostly junk is blocked whole. What passed is committed to `combed/` with the report `COMB.md`; only `combed/` is used by the build, so nothing reaches CurseForge uncombed. `incoming/` is never edited. `fixes.json`: `combtrust` (senders whose held entries pass - your own accounts), `combblock` (always left out).
- `fixes.json` (hand-checked in game) corrects the sources, but recorded spots stay next to the corrected ones. The size caps in the slices never cut a recorded drop.

**How sources are combined** (`tools/merge.py`, report in `REPORT.md` and the release):
- Every entry any source has is kept.
- Names, levels, ranks, quality: Forever data wins any field it has; otherwise the value most
  sources agree on (ties: VMaNGOS > cMaNGOS > pfQuest).
- Quest givers/enders, vendors, rewards: union of all sources.
- Drop rates: median of the sources that give one; `0` = known to drop there, rate unknown.
- Map positions: world coordinates from the server databases, Forever map positions from
  QuestieDB/pfQuest (Classic positions moved onto Forever's redrawn maps with QuestieDB's
  conversion factors).
- The report lists, per source, how many entries it has and how many only it has, plus every
  field where sources disagree, with examples.

## Hand-checked corrections

`fixes.json` is applied last and wins over every source and recording: `spm` replaces an npc's or object's
map spots (`"c257001": {"2548": [771, 728]}`, uiMap with 0-1000 coordinates, i.e. map % x 10), `qg` / `qe` add
quest givers / enders, `note` adds a short tip, `pre` / `races` / `classes` set a quest's prerequisites / race mask /
class mask (qx 3 / 1 / 2), `qgDrop` / `qeDrop` remove wrong givers / enders, `qgone` removes quests gone from WoW Forever
(listed in `qgone` like the confirmed-deleted ones), `ind` puts a creature / object inside a dungeon (`{key: [area id]}`),
`nyi` / `dropnpc` mark items / quests never in the game and remove creatures that aren't real, `secret` adds a hidden
object / secret chain (kept only with its own `_about_secret_<key>` source line), `spdel` drops spawn points checked as
wrong (`{key: [{i, x, y} | {m, mx, my}]}`, 12 yd / 15 map units; kept only with its own `_about_spdel_<key>` source line,
and a spawn point within 30 yd / 25 map units of a spot a player saw it at stays), `qrw` gives quest rewards no source
has (`{quest: [copper, XP, choices, items]}`, only while there is no row; a recording replaces it), `nfacDrop` takes a wrong
side off wild creatures (`{npc: that side}`), `spf` replaces a Shortest Path
Forever row checked as wrong (`{table: {key: row}}`, only keys spf has, each with its own `_about_spf_<table>_<key>`;
COVERAGE.md lists dungeon entrances 1000+ yd from QuestieDB's spot). Every entry has an
`_about_*` line saying where it was checked. Add a line there whenever something is confirmed in game.
Also at build time: a breadcrumb is never its target's prerequisite (QuestieDB lists some in the target's qx 3; the
build drops qx 3 entries that are the quest's own breadcrumbs - qx 20 - or whose breadcrumbFor - qx 6 - is the quest).

## How it updates

1. Twice a day (07:17 and 19:17 UTC), and whenever new recordings arrive, `Build database`:
   - fetches the newest version of **every** source (QuestieDB, VMaNGOS, cMaNGOS, pfQuest);
   - re-imports only the sources that changed (cached by their version);
   - merges and cross-checks them (`dist/report.md`), then adds every recording;
   - and, only when the data's hash changed (or when run by hand with *force*):
     - rebuilds the **ForeverDB** addon in `ForeverDB/`;
     - commits it with `REPORT.md`, tags it `vYYYY.MM.DD.N`;
     - uploads it to CurseForge (project 1807282);
     - refreshes the `latest` GitHub release (full `forever.json.gz` with translations, the report, slices).
2. Your PC's scheduled task pushes new recordings to the addon repo (`collected/`), which pings this repo.
   Other players' Questicus findings (respawn times, new spawn points, zone border crossings, objects that
   appear on a kill) reach it in game: Questicus' relay whispers them to a collector (the author's
   Questicus with its local dev tools), which keeps them in `QuesticusCollect.relay[<sender hash>]`. The
   build reads each sender as a recording of its own (`<file>-relay-<hash>`).
3. Repos listed in `DB_CONSUMERS` get a `db-updated` ping.

The **ForeverDB** CurseForge package holds three LoadOnDemand addon folders:

| Folder | Global | What |
|---|---|---|
| `ForeverDB` | `ForeverDB` | everything addons use: all entities and relations, quest details, the client tables, Legacy and travel data (`drop` capped at the best 40 creatures per item, plus every one recorded in game; nothing else is capped) |
| `ForeverDB_Full` | `ForeverDBFull` | uncapped `drop` lists, every world and map position, and `src` (which source has each entry) |
| `ForeverDB_Locales` | `ForeverDBLocale` | names in 9 languages: `loc[locale][npc/obj/item/quest][id]` |

The **ForeverDB** addon is published on its own. Addons that use it list it as a required dependency on CurseForge, and the CurseForge app installs it for players. It is LoadOnDemand: an addon calls `C_AddOns.LoadAddOn("ForeverDB")`, then reads the global `ForeverDB`. Command Center does this.

## Layout

```
tools/import_base.py   MaNGOS-family SQL dump (cMaNGOS, VMaNGOS) -> source json
tools/lua/export.lua   loads pfQuest / QuestieDB Lua data (+ QuestieDB's Forever corrections) -> json
tools/import_addons.py pfQuest / QuestieDB json -> source json (Forever map positions)
tools/merge.py         all source jsons -> base.json + cross-check report
tools/build.py         base + recordings -> master forever.json (+ meta.hash)
tools/slice.py         master -> Lua data files for one addon (spec in slices/)
tools/sqldump.py       dump reader (no MySQL needed)
tools/luatable.py      SavedVariables reader
slices/<name>.json     what each addon gets; slices/<name>.toc = its data addon's toc
tests/run_tests.py     end-to-end test on a tiny sample
ForeverDB/             the shared data addon (generated - do not edit; uploaded to CurseForge)
.pkgmeta               CurseForge packaging for ForeverDB/
```

## Using it in another addon

**Easiest:** use the shared **ForeverDB** addon.
1. Add it as a required dependency in your `.pkgmeta` (`required-dependencies`).
2. Load it when you need it: `C_AddOns.LoadAddOn("ForeverDB")`.
3. Read the global `ForeverDB` (tables below). `ForeverDB.meta` has the build date, hash, counts and `schema`.
4. Or use the **API**, `ForeverDBAPI` (GetNPC, GetQuest, GetDrops with sample sizes, GetSources, GetRecipe,
   GetGatherNode, GetRare, GetTreasure, QuestFlags ...): **[API.md](API.md)**, with its version and deprecation policy.

How the data is checked, tested and reviewed: **[TRUST.md](TRUST.md)**. What it still lacks, per zone: **COVERAGE.md**
(and `coverage.json` on the `latest` release).

**Own slice** (other tables or limits, shipped inside your addon):
1. Add `slices/myaddon.json`, for example:
   ```json
   {"global": "MyAddon_DB", "files": "Data", "target": "MyAddon_Data", "toc": "MyAddon_Data.toc",
    "tables": ["npc", "quest", "qg", "spw", "spm"], "prune": false}
   ```
   Optionally add `slices/myaddon.toc` if the slice should be its own LoadOnDemand addon.
2. Every slice is attached to the `latest` release as `myaddon.zip`.
3. Add your repo to `DB_CONSUMERS` and download that asset on the `db-updated` ping.

Tables:

| Table | Contents |
|---|---|
| `npc` | name, sub, minLv, maxLv, rank |
| `obj` | name |
| `item` | name, quality, reqLevel, itemLevel, class, subclass, inventoryType, icon, allowableClass, requiredSkill, requiredSkillRank, allowableRaces, minFaction, minReputation (reputation needed to buy / use it: faction id + standing 0 Hated ... 7 Exalted) |
| `quest` | title, level, minLevel |
| `qg` / `qe` | quest givers / enders ("c123" creature, "o45" object) |
| `drop` / `odrop` / `idrop` | per item: {source, chance per 10000, ...} (0 = rate unknown; armour and weapons a recipe makes that have no rate anywhere are left out) |
| `vend` | per item: vendor ids, every one (until 2026-12-25 cut at 30 per item, lowest ids first) |
| `vp` | prices seen |
| `vlim` | `{npc: {item: [how many the vendor has, seconds until one more comes back]}}` limited-stock (restocking) items: recipes, rare materials ... (VMaNGOS / cMaNGOS `npc_vendor` maxcount / incrtime; the count seen in game wins). `vendx[npc][item].n` is the count players saw |
| `trainer` | `{npc: {t = type (0 class, 1 mounts, 2 professions, 3 pets), cl = class, need = spell you must know, s = {spell: [cost copper, needed skill, needed skill value, needed level]}}}` everything a trainer teaches (VMaNGOS / cMaNGOS `npc_trainer` + templates) |
| `tspell` | `{spell: {n = name, learn = spell it teaches, skill = skill line, step = 1 Apprentice / 2 Journeyman / 3 Expert / 4 Artisan}}` for the spells trainers teach |
| `prank` | `{skill line: {step: {npc, ...}}}` which trainers teach each profession rank, e.g. `prank[164][3]` = the Expert Blacksmithing trainers (server data + trainers players opened in WoW Forever, `trn`) |
| `rew` | quest rewards |
| `qrw` | quest rewards in detail (MaNGOS dumps): [quest] = {money in copper, full XP (classic formula from RewMoneyMaxLevel, before the grey-quest penalty), {choice items}, {fixed items}} |
| `start` | item starts a quest |
| `world` | world drops (minimum level) |
| `taxi` | flight masters: name, continent, x, y, z, flags, Horde/Alliance mount |
| `umap` / `umaa` | UI maps (name, parent, type) / their placement in the world (bounds) |
| `area` | zones: name, continent, parent, exploration level, faction mask, flags |
| `ach` / `ctree` / `crit` / `mtree` | achievements and Legacy challenges, criteria trees, criteria, modifier trees |
| `hol` | holidays: name, looping, region, priority, filter, flags, durations, dates |
| `sla` / `ieff` / `seff` | skill line spells (recipes) / item use effects / spell effects |
| `tset` / `bpet` / `ctun` / `wmo` | transmog sets / battle pet species / content tuning (levels) / map overlays |
| `legacy` / `lcrit` / `explore` | LegacyForever: challenge data, criterion locations, exploration areas |
| `qtext` | `{quest: {d = details (the offer), o = objectives, p = progress ("have you got them?"), c = completion (turn-in text), e = end text, ot = {objective lines}, rec = 1 when recorded in game}}` quest dialog: what players recorded in WoW Forever (Questicus) wins, then QuestieDB's Forever objective lines, then VMaNGOS / cMaNGOS / pfQuest (ForeverDB_Full). Texts keep the game's $N / $C / $R / $B tokens |
| `qgreet` | `{"c<npc>" / "o<object>": greeting}` the text above a quest giver's quest list (recorded in game, then MaNGOS) (ForeverDB_Full) |
| `loc[lang]` | every language the game supports - deDE, esES, esMX, frFR, itIT, koKR, ptBR, ruRU, zhCN, zhTW (English is the base tables). Per language: `npc`, `npcsub` (titles), `obj`, `item`, `quest`, `qtext` and the client's own `itemdesc`, `area`, `map`, `uimap`, `taxi`, `faction`, `ach` / `achdesc` / `achrew`, `ctree`, `class`, `race`, `skill`, `tset`, `holname`, `qsort`, `qinfoname`, `ctypename`, `cfamily`, `spell`. Priority: the WoW Forever client's own texts (wago.tools, per build) > QuestieDB's Forever translations (l10n/Forever + traces) > pfQuest. ForeverDB_Locales only keeps the game's own language in memory (esMX also esES, enGB = English: `meta.locFallback`); `ForeverDBLocaleAll = true` before loading keeps all |
| `loc[lang].qtext` | quest details and objectives in 8 more languages (pfQuest) (ForeverDB_Locales) |
| (left out) | test / placeholder creatures from the server databases - "World X Trainer", [UNUSED], [PH], Placeholder, "Test ...", Test Dummies, Debug, "Only GM can see it", DNT - with their spots, quest links, vendor, drop, trainer and translation rows. A creature players met in WoW Forever (recorded) always stays |
| `spell` | `{spell: {n, r = rank, d = description, ad = aura text, cast ms, dur ms (-1 until cancelled), rng = {min, max} yd, cost, pct = % base mana, ptype (0 mana, 1 rage, 3 energy), cd ms, ccd = category cd ms, gcd ms, reag = {item: count}, lvl, base, max, focus = spell focus, school}}` from the WoW Forever client's own tables (SpellName / Spell / SpellMisc / SpellCastTimes / SpellDuration / SpellRange / SpellPower / SpellCooldowns / SpellReagents / SpellLevels / SpellCastingRequirements): every class / race / profession / pet spell (SkillLineAbility), the talents' ranks, item-set bonuses, item effects and what trainers teach (ForeverDB_Full) |
| `talent` / `ttab` | `{talent: {tab, tier, col, ranks = {spell, ...}, pre = {talent, rank}}}` and `{tab: {n, cls = class mask, pet = pet mask, order, icon}}` the client's talent trees (Forever's reworked trees) |
| `iset` | `{set: {n, items = {item, ...}, bonus = {{pieces, spell}, ...}, skill, skillRank}}` item sets with their bonuses (ItemSet / ItemSetSpell); the bonus text is `spell[bonus spell].d` |
| `sfocus` / `sfobj` | `{focus: name}` spell focuses (SpellFocusObject) and `{focus: {object, ...}}` where they are - e.g. the moonwells transmutes need (`spell[id].focus`); spots in `spw` / `spm` (`o<object>`) |
| `petstats` | `{creature: {level: [hp, mana, armor, str, agi, sta, int, spi]}}` warlock demons' and hunter pets' stats by level (MaNGOS pet_levelstats) |
| `iprice` | `{item: [buy copper, sell copper]}` vendor prices (MaNGOS item_template; `vp` has the prices seen in game) |
| `nsvc` | `{npc: "letters"}` what an NPC does, from the server databases' npcflag: `v` vendor, `r` repairs, `i` innkeeper, `t` trainer, `b` banker, `a` auctioneer, `s` stable master, `f` flight master, `q` quest giver |
| `nevent` / `gevent` | `{npc: {event, ...}}` creatures that only spawn during a game event (every spawn is in game_event_creature: Winter Veil, Hallow's End, Darkmoon Faire, Children's Week ...); `gevent = {event: description}` |
| `nspell` | `{npc: {spell: [when, repeat min s, repeat max s]}}` what a creature casts, from the server databases (VMaNGOS `creature_spells` + its AI scripts, else cMaNGOS `creature_spell_list` + EventAI; base + Full). when = letters: `c` in a fight, `a` when it pulls, `h` at low health of its own, `i` when its target casts (interrupts), `f` heals / buffs a friend, `o` out of a fight / on itself (buffs, on spawn), `d` when it dies, `x` other scripted casts. Repeat 0 / 0 = once. The spell's name, school, cast time, range and text are in ForeverDB_Full `spell` (from the Forever client), or `C_Spell.GetSpellInfo` in game. Bosses scripted in the servers' C++ code (Onyxia, Ragnaros ...) and Forever's own mobs aren't listed |
| `ptrn` | `{npc: {rank: [copper, skill needed, level needed]}}` profession trainers, rank 1 Apprentice .. 4 Artisan (server data; trainers opened in WoW Forever win) |
| `fvend` | `{npc: "f" / "d" / "fd"}` sells food / drink (`spf.Food` / `spf.Drink` items), every vendor |
| `mside` | `{mailbox id (spf.Mailboxes .id): "a" / "h" / ""}` whose ground a mailbox stands on: the zone's faction (zone borders), in a contested zone the innkeepers / bankers / flight masters within 300 yd if they're all on one side, else "" |
| `spf.Mailboxes` extra fields | each mailbox row `{id, map, x, y}` (world position) also has `z` = its height (server databases), and `ui` / `ux` / `uy` = the in-game map (UiMap id) it belongs on and its position there in percent - the smallest map holding it, so city mailboxes get the city map. **Undercity is under Tirisfal Glades' ruins with the same x / y; only the height tells them apart**, so place icons with `ui` / `ux` / `uy` (or check `z`), not x / y on the zone map. 3 mailboxes on maps with no world map (Deeprun Tram ...) have no `ui` |
| `ftime` | `{"from>to": seconds}` whole-trip flight times (node ids as in `taxi` / `spf.TaxiNodes`, stops included): timed in WoW Forever by Questicus first (they also replace `spf.TaxiPaths[n].seconds`, marked `rec = 1`), then InFlight's built-in WoW Forever + Classic Era times (MIT) |
| `ftimeEst` | `{"from>to": seconds}` every other trip between a faction's flight masters, estimated: the direct legs (`spf.TaxiPaths` seconds) along the quickest chain + the median extra time per stop measured from `ftime` |
| `skt` | `{spell: [skill line, learnable at, yellow at, green at, grey at]}` profession skill thresholds (when a recipe turns yellow / green / grey) from the newest Forever client's SkillLineAbility; "learnable at" = the trainer's requirement when known |
| `smake` | `{spell: item}` what a spell makes: CREATE_ITEM from the client / server spells, else the one item with exactly the spell's name (Forever's new recipes) |
| `sla` | `{spell: [[skill line, min rank, yellow, grey, acquire method, class mask, skill-ups, supersedes], ...]}` from the newest Forever client on wago.tools; recipes the client removed (e.g. the old Alchemy healing potions - First Aid makes them on Forever) are left out |
| `slaold` | `{old spell: Forever's spell}` old recipes Forever replaced with its own of the same name (the old one can't be learned, AcquireMethod 3) - e.g. Basic Campfire 818 → 1229737; the old one is left out of `sla` / `skt` / `smake` |
| `sobj` | `{spell: [gameobject, ...]}` objects a spell puts down (campfires, camp features, ovens ...), from the client's SpellEffect (Full) |
| `sfitem` | `{spell focus: [item, ...]}` items that put down a crafting spot: Campfire Kits → Cooking Fire (4), Iron Oven → Iron Oven (2257) |
| `rdisc` | `{standing: % off}` reputation discount at a faction's vendors / trainers, standing 4 Friendly, 5 Honored, 6 Revered, 7 Exalted: WoW Forever follows Classic Era, 10% from Honored on (fixes.json `repdisc` overrides) |
| `nrep` | `{npc: faction}` vendors / trainers / flight masters / repairers whose prices follow your reputation with that faction (creature faction template → FactionTemplate → Faction with a reputation bar) |
| `rprice` | `{item: [base, Friendly, Honored, Revered, Exalted]}` buy price in copper at each standing, for every item a reputation vendor sells (rounded down as the game does) |
| `rfac` | `{faction: name}` the factions you can have reputation with (newest client) |
| `idis` | `{item: disenchant loot id}`: the server's DisenchantID, else the newest client's ItemDisenchantLoot rule (class / sub class / quality / item level - covers Forever's new green / blue / purple items) |
| `dloot` | `{loot id: [[result item, chance x100 (percent), min, max], ...]}` what a disenchant gives (server disenchant_loot_template) |
| `dis` | `{item: {n = times disenchanted, r = [[result, chance x10000, average amount x100], ...]}}` disenchanting seen in game (DBCollector, combed) - use before `dloot` |
| `drule` | `{n: [class, sub class, quality, min ilvl, max ilvl, loot id, skill]}` the client's disenchant rules |
| `deskill` | `{up to item level: enchanting skill}` skill needed to disenchant (Classic Era rule) |
| `iinfo` | `{item: [bonding, stack size, max count, bag slots, weapon speed ms, item set, lock, starts quest, bag family, PvP rank, description, material, time limit]}` from the newest Forever client's ItemSparse (Full) |
| `qnoclient` | `{quest: 1}` quests in the database the newest Forever client doesn't know (QuestV2) - mostly Classic quests Forever removed; kept, only listed |
| `qgone` | `{quest: 1}` quests confirmed deleted from WoW Forever and removed from every quest table: the client doesn't know them, no Forever source (QuestieDB Forever, AllTheThings Forever, client tables) has them, and nobody met them in game - only the Classic servers list them |
| `rfaci` | `{faction: [side "a" / "h" / "b", parent faction, description]}` (Faction.db2; side = which races have the bar) |
| `repitem` | `{faction: {standing: [items]}}` items that need a standing with the faction to buy / use (ItemSparse MinFactionID / MinReputation, newest client) - the reputation rewards, recipes included |
| `repnpc` | `{faction: {"q": [quartermasters: vendors selling its reward items], "d": [vendors / trainers whose prices follow it]}}` |
| `qrep` | `{quest: {faction: value}}` reputation a quest gives: server databases, then what Questicus saw in game |
| `krep` | `{npc: [[faction, value, up to standing], ...]}` reputation for a kill (creature_onkill_reputation) |
| `kovrep` | `{faction: {standing: [items]}}` reputation rewards by standing as [Kovarel](https://kovarel.com/wow-forever/factions) lists them (Full). Kovarel also fills `vend` (a quartermaster's reward items no vendor list had), `qrep` (quest reputation not known otherwise), `repitem` / `repnpc` gaps and the faction's side |
| `repquest` / `repkill` | `{faction: [quests / creatures that give it]}` (Full) |
| `toy` | `{item: 1}` the client's toy list (Toy.db2), when the client has one |
| `bpet` | `{species: [creature, summon spell, icon, pet type, flags, source type]}` battle pet species (BattlePetSpecies.db2) - [1] is the companion's creature, not an item; `bpitem = {species: {item, ...}}` the items that teach it (an item whose use spell is the summon spell) |
| `qreplaced` | `{old quest: new quest}` older versions the game replaced (no quest details while a quest with the same title has them, and never met in game): left out of `quest` / `qg` / `qe` / `qtext` / `qrw` / `qwk`, `start` points to the new one |
| `nyi` | `{"i<item>" / "q<quest>": 1}` never implemented in WoW Forever (AllTheThings), e.g. the Beta Event's Molten Core look-alikes (Earthshaker 288900, Band of Sulfuras 288929, the "Endless" elixirs ...) that low-level creatures dropped on the beta's last day. The sources' drop / vendor / container rows for them are left out; a drop our own recorders see on the live servers still counts |
| `zbord` | `{zone areaID: {c = continent mapID, ui = uiMapID, n = map chunks, w = {{x, y, x, y, ...}, ...} world-yard loops (outlines and holes), m = the same loops on the zone's map, 0-1000}}` zone borders from the WoW Forever client's own terrain (every ADT map chunk's area) |
| `tgrid` | `{continent mapID: {o = 17066.67, c = 16.667, t = {row: "type*count,..."}}}` ground you can't simply walk over, from the WoW Forever client's own terrain (ADT heights + liquid), on a half-chunk grid (rows / cols as `agrid`: world X = o - (row + 0.5) * c, Y = o - (col + 0.5) * c): **1 = steep** (slopes over 50 degrees, the game's walkable limit: cliffs, mountain sides, ravine walls - treat as a wall), **2 = deep water** (over 1.5 yd: you swim), 0 / missing = walkable. For route and path planners (EyeKneed's farming routes; EverArrow / Questicus pathing). Buildings, trees and rocks placed on the ground (WMOs, doodads) aren't in it. |
| `abord` | the same for every sub-zone (towns, camps, ...), plus `z` = its zone (ForeverDB_Full) |
| `agrid` | `{continent: {o, c, z = {row: "zoneID*count,..."}}}` which zone each 33-yard map chunk belongs to (world X = o - (row + 0.5) * c, Y = o - (col + 0.5) * c), for point-in-zone lookups (ForeverDB_Full) |
| `zcross` | `{continent: {"zoneA-zoneB": {x, y, ...}}}` world points where players really walked from one zone into the next (Questicus records them; points within 40 yards merged, most walked first, 12 per zone pair): the passes through zone borders, for pathing and travel times |
| (recordings) `nspawn` | Questicus: quest mobs / objects seen standing (out of combat, next to the player) more than 30 yards from every known spawn - merged into `spw` (or `spm` when only map spots are known), 30 yards apart |
| `skin` | `{item: {npc, chance per 10000, npc, chance, ...}}` (flat like drop) what skinning a mob gives (Drop Tables, 3+ skinned corpses) |
| `gold` | `{npc: [average copper per kill, smallest pile, largest pile, kills]}` (Drop Tables) |
| `spf` | Shortest Path Forever travel data (TaxiNodes, TaxiPaths, Docks, Routes, Portals, Teleports, Entrances, trainers, Food, Drink, TownAreas, Zones, Walks) |
| `spw` | spawn world coordinates per map. Convert in game with `C_Map.GetMapPosFromWorldPos` |
| `qe` | quest enders (same keys as `qg`) |
| `qx` | quest details from QuestieDB, per quest: 1 races mask, 2 classes mask, 3 preQuestSingle, 4 preQuestGroup, 5 exclusiveTo, 6 breadcrumbFor, 7 nextInChain, 8 creature objectives, 9 object objectives, 10 item objectives, 11 zoneOrSort, 12 questFlags, 13 specialFlags, 14 requiredSkill {id, value}, 15 reputation rewards {faction, value, ...}, 16 exploration spots {[uiMap] = {x, y, ...}}, 17 parentQuest, 18 sourceItem, 19 requiredMinRep, 20 breadcrumbs, 21 requiredSourceItems, 22 extra objective spots {[uiMap] = {x, y, ...}}, 23 extra objective targets {"c123", "o45"} |
| `nfac` | NPC friendly to: "A", "H" or "AH" |
| `dng` | dungeon entrances (QuestieDB): [areaId] = {name, parentArea, {uiMap, x, y, ...}} (also under alternative area ids) |
| `ind` | npcs / objects that live inside a dungeon: ["c123"] = {areaId, ...} (route to its `dng` entrance) |
| `ptl` | patrol paths of moving mobs, recorded in game with Questicus `/qc patrol` (the longest recording wins): ["c123"] = {[uiMap] = {x, y, ...} in walking order} |
| (recordings) `removed` | spots players Ctrl-clicked away in Questicus ("nothing here"): the matching `spw` / `spm` points of that npc / object are deleted at build time (12 yd / 15 map units); fixes.json still wins |
| `qwk` | how long quests really take (active time while working on them, averaged over everyone's runs, Questicus): [quest] = {seconds, runs} |
| `qsp` | quest objective areas players made progress in (Questicus recordings): [quest] = {[uiMap] = {x, y, ...}} |
| `note` | short hand-written tips for npcs / objects (from `fixes.json`): ["c257001"] = "Stands in a murloc hut..." |
| `qsrc` | what players looted right before a quest objective counted up (Questicus recordings): [quest] = {"o645516", ...} |
| `spm` | map spots (uiMap, 0-1000): Forever positions for things without world coordinates + recordings |
| `seen` | `{"c123" / "o45" / "i67": {item: [drops, looted corpses / opens]}}` the **sample size** behind every recorded drop rate (Drop Tables + the collector): a rate from 3 corpses and one from 3,000 look the same in `drop` - check here |
| `seenr` | the same, for the **last 4 weeks** only (ForeverDB_Collector v8's weekly tallies): a recent rate beside the all-time one |
| `qflag` | `{quest: letters}` b breadcrumb, x part of an exclusive group (`qx[5]` lists the others), u unobtainable (marked never implemented in fixes.json, a `<UNUSED>` / `<NYI>` / `<TEST>` / `<TXT>` title, or no title and nothing gives it (no giver, no item - `start` or the client's own item field - and no reputation reward) - only what's certain; `qnoclient` is not used for it), n no known way to start yet (no giver, no item starts it - a data gap), e only during a game event (every giver is an event NPC), c class-only, A / H one faction's races only, p repeatable |
| `gaps` | `{"q<quest>" / "c<npc>" / "o<object>": letters}` what the database still lacks - quests: g giver, e ender, s a giver's spot, t an ender's spot, x details (`qx`), n title; quest givers / enders, vendors, trainers: n name, s spot. Per zone in COVERAGE.md |
| `recipe` | `{spell: {s = skill line, l = learnable at, y / g / r = yellow / green / grey at, m = item made, re = {reagent item: count}, t = {trainer npc, ...}, i = {recipe item that teaches it, ...}}}` every profession recipe that makes an item or uses reagents (the client's SkillLineAbility + spells, the servers' trainers, recipe items' "teaches" effect); not the rank / ability spells, nor recipes for items the database has no name for |
| `rmade` | `{item: {recipe spell, ...}}` what makes an item |
| `gnode` | `{object: {k = "h" herb / "m" ore / "f" fishing pool, sk = skill needed (nil = not known), z = {uiMap: spawns}, i = {items it gives}}}` gathering nodes: the skill from the client's locks, fishing pools from the server databases, else (no lock) by what it gives; spots in `spw` / `spm` (servers + recordings). Left out: developer test objects, quest objects on a gathering lock (skill 0), nodes with no known spawn. A missing skill (or a stray 1 among twins that need more) is taken from the same-name nodes, marked `sks = 1` |
| `ihz` | `{"c<npc>" / "o<object>": [[continent, x, y, z, players], ...]}` where players stood - and how high - to talk to, loot or use it (EverArrow r62 records it, ForeverDB_Collector passes it on in `nav.hz`, the checkup holds a spot 60+ yd from every known spawn until a second player confirms it). Spots within 3 yd and 2 yd of height merged; the 4 most players saw, most first. COVERAGE.md lists spots far from the known spawns or a floor off their height Heights come from the walking map, not from the game: a spot whose known spawns within 10 yd (`spwz`) are all more than 6 yd higher or lower is left out here (R-16); `npcok` still has the sighting |
| `idg` | `{instance: {at: {room: {landmark: n}}, go: {"Room A>Room B": n}, door: {room: n}}}` a dungeon's rooms as players learned them (EverArrow r83 records them - inside instances the game gives no position - ForeverDB_Collector passes them on in `nav.dg`): landmarks `c<npc>` / `o<object>` looted, `n:<name>` a boss fight / an NPC talked to, `q:<objective>`; n = players' counts added up (one player's copies: the highest). An entry ships when 2+ players saw it, or when n >= 3 and every text in it (room names, a `n:` / `q:` landmark) is a name the game has (an NPC, object or area, any locale) - so one player can't put a name or a message in the release. Room names are the game's own, in the player's language |
| `spfar` | `{"c<npc>" / "o<object>": [[continent, x, y, ...], ...]}` spawn points 250+ yd from every spawn the server databases have on that map (when they have 5+ there and there are no more than 3 such points) - an event's spawns (an escort's ambushers, a summon) or an old position. Flagged, not dropped; a point within 30 yd of a spot a player saw it at is never flagged. Checked ones are dropped by hand (fixes.json `spdel`) |
| `npcgone` | `{"c<npc>" / "f<flight node>": [[continent, x, y], ...]}` spots of the database where nobody stands: marked by 3+ different characters of 2+ players in the last 60 days (30 s beside it, able to see him; EverArrow r95 `nav.npcmiss`) and never seen there by anyone - one sighting, also a later one, takes it off again. Event NPCs never. The spot stays in `spw` / `spm` |
| `npcok` | `{"c<npc>": [[continent, x, y], ...]}` spots of the database where a player saw the NPC (EverArrow r95 `nav.npcok`, new spawns, recorded map spots, shops / trainers with a single spot), when `ihz` has none within 40 yd; NPCs with up to 30 spots. NPCs talked to more than 30 yd from every known spot (`nav.nspawn`) become one more spot in `spw` / `spm`; far from the known ones only when a second player found it too |
| `feed` | `{date, blue: [...], eco: [...]}` Questicus' Blue notes and Economy posts of the day, in our own words with a link to each source (taken from the Questicus repository in every build, checked by tools/import_feed.py; the last good one stays when it can't be read) |
| `shipobs` | (forever.json only, not in the addon) `{"<spf.Routes id>": [[s, w, marks, realm code, at], ...]}` (realm code: tells realms apart without their name) boat / zeppelin rides timed by players with EverArrow r92+ (`nav.ship`): s = server time in ms a round started, w = give or take ms, at = when (s). Kept to find out whether ships keep the same time on every realm and through restarts |
| `rarenpc` | rares you can fight (NPCs friendly to only one side - guards, officers - are left out): `{npc: {r = 2 rare elite / 4 rare, lv = {min, max}, z = {uiMap: spawns}, n = sightings recorded, gap = shortest gap between two sightings in seconds (a respawn hint), i = {items it drops}}}` |
| `treasure` | `{object: {lp = lockpicking skill (0 = none), z = {uiMap: spawns}, i = {items}}}` lootable objects with a known spot that aren't gathering nodes, quest givers / objectives, crafting spots or containers whose most likely item is a quest item or key (chests, footlockers, clams ...) |
| `secret` | `{"o<object>" / "c<npc>" / "q<quest>" / "i<item>": text}` hidden objects and secret chains, entered by hand in `fixes.json` with the source of each |

The master `forever.json` (release asset) also has `spz` (all Forever map positions), `loc`
(names in 9 languages) and `src` (which sources have each entry, bit k = k-th source).

## Settings (repository → Settings → Secrets and variables → Actions)

- **Variable `ADDON_REPO`:** `owner/CommandCenter`, the repo holding `collected/`.
- **Variable `DB_CONSUMERS`** (optional): other addon repos to ping.
- **Secret `PIPELINE_TOKEN`:** a fine-grained GitHub token with Contents (read/write) and Actions (read/write) on both repos.
- **Variable `QUESTIE_GENERATED`** (optional): `off` leaves out QuestieDB's Wowhead-derived delta-base.
- **Secret `CF_API_KEY`:** CurseForge API token (https://legacy.curseforge.com/account/api-tokens), used to upload ForeverDB.

## Licence

The merged data is GPL-3.0. Every slice ships `LICENSE-DATA.txt` (sources and their licences),
`LICENSE-GPL.txt` and `LICENSE-pfQuest.txt` (MIT notice).

## Bug reports: `/bug` (in the `ForeverDB_Collector` folder)

`ForeverDB_Collector/BugReport.lua` gives every ForeverDB player `/bug` (also `/bugreport`, `/fdbbug`; `/bug` only when no
other addon uses it): a small window to report a bug in any of Fatedfr's addons - Command Center and its modules,
Questicus, EyeKneed, EverArrow, ForeverDB ... (found by their toc: Author Fatedfr, a foreverfraddons link, or a Command
Center module) - or one the player isn't sure about. Other addons can open it pre-filled: `ForeverDBBugReport:Open("Questicus")`.

- A report holds the addon picked, a title, what happened, how bad (small thing / gets in the way / broken), up to 3
  screenshots (taken from the window as JPG, or the ones taken with Print Screen in the last 15 minutes) and, so the bug
  can be found: game version, zone and map position, class / race / level, the loaded addons with versions, and the Lua
  errors caught this session and the last one (its own error catcher wraps the game's error handler; BugGrabber's list is
  read when it's installed; blocked / forbidden actions too). The character name only when the player ticks the box.
- It waits in `ForeverDBBugs` (saved variable) until the game saves (`/reload`, logout). **ForeverDB Sync** sends it with
  the screenshots (found in the game's Screenshots folder by the time in their name, sent as JPEG of about 1 MB at most)
  to the sync server (`POST /v1/bugs`), and writes the ticket number into `Sent.lua` (`DBCollectorBugsSent`); at the next
  login the player is told it arrived. `/bug status` lists reports waiting and arrived.
- **The blue bug button** (`ForeverDB_BugButton`, its own folder in the package so it can be unticked in the AddOns
  list): a little blue bug at the top of the screen, like the WoW Forever beta's bug reporter. Click = the report
  window, drag = move (saved), right-click = hide until the next login. Opt in: asked once, ~25 s after the first login
  (after the collector's own question). `/bug button` (on / off / reset). Saved variable `ForeverDBBugButtonDB`.
  Its art (`icon.tga`, `Media/bug.tga`, `Media/bug_glow.tga`, original drawings) is listed in its toc as
  `## X-Extra-Files`, which the sync app's addon updater downloads along with the Lua files.
- The player sees each report's status and the developer's reply on the app's "Bug reports" page (and gets a Windows
  notification when it changes).
- **Only the owner reads the tickets:** his app install is unlocked once with the admin key (dev portal,
  Ctrl+Alt+Shift+D -> "Bug tickets"); the server marks that install, the app never keeps the key. The "Bug tickets" tab
  lists them (open / new / ... filters, search), shows screenshots, errors and addon list, sets the status, a private
  note, a reply to the player and the addon it belongs to, and **Export for Claude** writes
  `Documents\ForeverDB Bug Tickets\T-<n> <title>\ticket.md` + the screenshots and copies the text. New tickets raise a
  Windows notification (checked every 30 seconds). Server: `server/src/bugs.js` (10 reports a day per player, JPEG only).
- **Send to Claude** (ticket page, sync app 1.0.20): the app works out which chats fix the bug - from the fresh Lua errors
  (where an error happens counts 3x, the rest of its stack 1x; Command Center errors go to the chat that owns the file:
  UnitFrames.lua -> Unit Frames, ...), the addon the owner set, the player's pick - ticks the best one, and the owner
  can tick more or add any chat. Pressing **Send to Claude** (the owner's approval) exports the ticket and writes a job
  into the shared folder `Documents\ForeverDB Bug Tickets\_Chat Jobs\jobs-<chat>.md` (newest first, never twice),
  which every Claude chat reads when it starts working; the ticket goes to "Looking into it". The chats' answers
  (Status, Done, "Player line:") show on the ticket, with a button to use the player lines as the reply.
- **Stale errors:** reports mark errors from an earlier BugGrabber session (`old`, with its time), from an addon updated
  since (`vOld`, both versions) or switched off now (`off`); they're listed apart ("Older errors - probably fixed
  already") and never decide the suspected addon or the chat.

## DBCollector (the `ForeverDB_Collector` folder)

ForeverDB's own information collector. It is a small always-loaded addon in the same CurseForge package, so
every player of an addon that uses ForeverDB has it. Hand-written (`ForeverDB_Collector/DBCollector.lua`) -
the build only stamps its version.

- **What it notes:** loot counts per creature / object / container, skinning loot, money per kill, vendor rows,
  NPC services (vendor, repairs, innkeeper, trainer, banker, auctioneer, stable, flights), quest givers / enders /
  rewards, NPC names / levels / ranks, object and item names, map spots. Game data only - never a character or
  account name, other players, chat or settings.
- **Only new data:** every fact is checked against the loaded ForeverDB and skipped when the database already has
  it. Kills are counted (drop rates need them); the same corpse is never counted twice.
- **Consent:** recording is on; the first login asks "Yes, help / No thanks". `/dbc on`, `/dbc off`, `/dbc` (status).
- **Install check (v8):** 20 s after login it says (only when something is wrong; the same problems once a day) if this isn't the WoW Forever
  1.60 client, if the ForeverDB folder is missing, switched off or from another build than the collector, or if an
  addon that requires ForeverDB_Full / _Locales / _Nav / _Nav_Instances (RequiredDeps) finds that folder missing or switched off.
  `/dbc check` runs it any time. `DBCollector:CheckInstall()` returns the list. What it last said is kept in its own
  saved variable, `DBCollectorLocal`, never in the uploaded `DBCollectorData`.
- **Recent loot (v8):** `lootw[week][key] = { n, i }` - the same loot tallies per week (`time() / 604800`), the last 5
  weeks kept; the database turns them into `seenr` (the last 4 weeks). Not shared in game, not counted separately by
  the sync app (it mirrors `loot`).
- **Other recorders:** Command Center's Collector hands over to it. While Questicus' Record.lua records the same
  tables it stands down for those (until Questicus calls `DBCollector:TakeOver("questicus")`).
- **Leaving the PC:** saved in `DBCollectorData` (SavedVariables\ForeverDB_Collector.lua).
  - The sync tool (CommandCenter repo, `sync/sync-recordings.ps1`) sends it as `collected/dbc-<account>-e<batch>.lua`.
    With *clear after sending* (`-SetClear on`) it writes a receipt to `ForeverDB_Collector/Sent.lua`; at the next
    login the collector drops that batch and starts the next one (`epoch`), so batches add up and nothing is sent twice.
  - In game, everyone shares with everyone: every collector is a hub by default (`/dbc hub off` to stop taking
    others' findings). It says "I'm here" in guild / group, takes what other collectors found
    (`DBCollectorData.relay[collector id]`) and carries it until it meets a **sink** - a collector whose PC runs the
    sync tool (the tool stamps `DBCollectorSync` into `Sent.lua`) - which uploads it. Findings travel under the
    collector's random id, never a name, as whole tallies; the build files every copy of one collector as one
    recording (`dbc-relay-<id>`, high-water mark), so a finding that arrives twice counts once. A collector that
    uploads itself is left out of what others carried for it.
- **Build:** `tools/build.py` reads `DBCollectorData` like the other recordings (tables loot, skinl, gold, vend, svc,
  qst, npc, obj, item, sp). Vendor rows are merged per item; `svc` letters are added to `nsvc`.
- **Tests:** `tests/collector_test.lua` (a mock of the game: recording, the database check, sharing, clearing).
| `lockpicking` | `{object: Lockpicking skill needed}` every chest / lockbox you can pick and the skill it needs (Forever client locks; opened in game wins). Same data as the old name `oskill`, kept for older addons |
| `lockpickingByLock` | `{lock id: Lockpicking skill}` every lock the client says Lockpicking opens (Full; old name `lockpick`) |
| `chestLock` | `{object: lock id}` which lock a chest has (Full; old name `golock`) |

### Pathing and flight times from players (2026-12-07)
EverArrow hands its pathing to the collector (`DBCollector:Nav(nav)` / `DBCollectorData.nav`) and EyeKneed / EverArrow time flights (`DBCollector:Flight(from, to, seconds)` → `DBCollectorData.ftime`). The data checkup (tools/comb.py) lifts `nav`'s `walls`, `fpath`, `zbord`, `zcross`, `zcrossDel`, `ftime` (personal `avoid` / `pathk` / `trail` are not used): walls, flight paths, zone borders and removed crossings only from the user's own accounts (fixes.json `combtrust`, a sync-app user hash covers all its collector ids); crossings and flight times from anyone (a stranger's flight time must be within 25% of the database's `ftime` / `ftimeEst` or be confirmed by a second player within ~10 s). `hz` (where the player stood, and how high, to talk to / loot / use an NPC or object; EverArrow r62) from anyone: real keys, world coordinates and heights in range, at most 16 spots a key; a spot 60+ yd from every known spawn waits for a second player. It becomes `ihz`. `dg` (a dungeon's named rooms: what was looted / fought / talked to / counted in each, rooms walked between, the room at the door; EverArrow r83) from anyone: real map ids, room names the game could show (1-64 characters, no control characters or `|` escapes), landmark keys `c` / `o` / `n:` / `q:`, counts 1-100000, capped sizes. It becomes `idg`. What passes is merged like QuesticusCollect's tables (newest wall wins, `ftime` measured times).

### Spawn points and redrawn zone outlines (2026-12-07)
- `spw` keeps up to 5,000 points per creature / object (was 120, which cut common ore / herb nodes and mobs short). cMaNGOS spawns with id 0 (random mining / herb nodes, mixed camps) are read from `gameobject_spawn_entry` / `creature_spawn_entry` and given to every entry listed for that spawn.
- A zone outline redrawn in game (`zbordEd`) now gets its map loops `m` again, worked out from the zone's `umaa` placement (before, `m` was dropped).
- Some objects have no spawn source at all (e.g. Copper Vein 103714 / 181248, Tin Vein 103709 / 181249, Iron Deposit 103710 / 103712, Rich Thorium Vein 176644, Ooze Covered Iron Deposit 73939, Spectral Iron Deposit 613761 / 613764, Blindweed 183046, Obsidian Chunks 181068 / 181069): none of the open databases spawns them. They fill in from players' recordings (DBCollector `sp`).

### Auction house history - one economy per rule set (2026-12-08)
Every auction house scan players' collectors make is kept, with its date and time, and **never mixed across rule sets**: a house is `<ruleset>|<realm>|<realm id>|<side>` (ruleset = Normal / PvP / Roleplay / RP-PvP / Hardcore, read from the game's rules, `+SF` self-found, `+S<n>` seasons; side = Alliance / Horde / Neutral for the goblin houses). Scans from before the collector knew the ruleset are filed as `?|<realm>|?|<side>`.

**What a scan holds** (DBCollector v5; EyeKneed's scans add to the same history): per item - and per random-suffix variant `item.suffix` - lowest buyout, median, mean, highest, 25th / 75th percentile (copper per one item), items listed, auctions, lowest bid, bid-only auctions, auctions with a bid, how many different sellers (never who), and the time-left mix (short / medium / long / very long). Up to 4 scans a day (3 h apart) for a rolling week (day 8 drops day 1); the sync app's receipt (Sent.lua `ah` = uploaded up to that time) wipes them from the player's PC at the next login or /reload, with or without "clear after sending" - all but each house's newest scan, which stays for addons (`DBCollector:LatestAuction(house)` returns it parsed). **Finished auctions** from the mailbox invoices (sold / won, count, price, deposit, cut - no names) per rule set.

**Where it goes:** the data checkup (`comb.yml`) checks and archives it with `tools/economy.py` - not in git, in GitHub releases:
| Release / file | What |
| --- | --- |
| `economy-YYYY-MM` / `ah-YYYY-MM-DD.jsonl.gz` | every scan and finished auction of the day, raw: `{"type":"scan","house","t","sender","by","v","rules","rows":["item:min:median:qty:auctions:mean:max:p25:p75:minbid:bidonly:bidded:sellers:tl", ...]}` / `{"type":"sold","rules","t","k","name","item","c","p","b","dep","cut","sender"}` |
| `economy` / `index.json` | every house: ruleset, realm, realm id, side, first / last scan, scans, days, senders |
| `economy` / `history-<house>.json.gz` | `{item: {"YYYY-MM-DD": [min, median, mean, max, p25, p75, qty, auctions, minbid, bidonly, bidded, sellers, scans, first t, last t]}}` (a scan whose price is 10x off the day's other scans is left out) |
| `economy` / `sold.json.gz` | `{rules: {item: {"YYYY-MM-DD": [sold, sold auctions, copper, min unit, max unit, won, won copper]}}}` |

**In the addon (ForeverDB_Full):** `ahhouse = {house: {ruleset, realm, realmId, side, first, last, firstDay, lastDay, scans, days}}`, `ahprice = {house: {item: [last day, median, min, qty, median 7 days, median 30 days, days seen in 30]}}`, `ahsales = {rules: {item: [sold items, median unit price, last day]}}` (last 30 days). Pick the house of the player's own rule set - `DBCollector:AuctionHouseKey(auctioneer)` / `DBCollector:RulesKey()` give the keys.

### EverArrow floors, ways between floors and respawn times (2026-12-08, request 20)
`DBCollector:Nav` keeps `floors`, `links` and `resp` too. The checkup takes floors / links (and walls) only from the user's own accounts; respawn timings from anyone (10-3600 s; a stranger's needs 3 timings, a value within 50% of the database's, or a second player). Shipped: `walls[cont][id].f` (`"*"` = a wall on every floor, `"<area>:<n>"` = that floor's; none = ground), `floors = {cont: {area: {name, f = {[n] = {name, o = outline}}}}}`, `links = {cont: {id: {a = area, lo, hi, n = {x1, y1, x2, y2}}}}` (stairs / ramp / ladder / lift between floor lo and hi); EverArrow's timings join `resp` like Questicus' (`{s = sum, n = count}` -> seconds).

### Farming loops set by hand (2026-12-23, EyeKneed r70)
`DBCollector:Nav` keeps `froute`; the checkup takes it only from the user's own accounts, like walls. Shipped: `froute["<item+item>:<area>:<part>"] = { i = continent, n = { x, y, kind, ... }, t = when }`, kind 0 = a stop, 1 = a bend on the way; `{ del = true, t }` = back to the loop EyeKneed works out itself. EyeKneed shows such a loop in place of its own.

### Dungeon runs and XP per kill (2026-12-10, collector v6)
Asked for Crawler Compendium (and any addon): XP per mob, time to clear, gold per run. **ForeverDB_Collector v6 records, for everyone who has ForeverDB:**
- **every dungeon / raid run** (`DBCollectorData.drun`): instance map id + name + difficulty, time inside, each boss kill (encounter id, seconds after the start; wipes don't count), kills, kill XP and the rested part, quest XP / money turned in inside, coin and items looted inside, deaths, level at start / end, group size, rule set. A run starts when you enter and ends 15 minutes after you leave (or when you enter another instance); under 60 s inside or nothing killed = not a run. Never names - not yours, not your group's. `DBCollector:CurrentRun()` / `:Runs()` for addons.
- **XP of every kill, anywhere** (`DBCollectorData.kxp[npc]["<level>:<group size>"] = {n, s, r}`), from the game's own "X dies, you gain N experience" line (its localized text) and the creature you saw with that name.
The data checkup checks them (bounded numbers; the build uses medians, so one odd run can't move a figure) and the build publishes (base + Full):
- **`dstat["<instance map id>"]`** (or `"<map>:<difficulty>"` for difficulties other than normal) = `{ n = name, runs, clr = cleared runs, most = most bosses killed in one run, t = minutes to clear (to the last boss, cleared runs), ta = minutes inside, k = kills, xp = kill XP, qxp = quest XP, cp = coin looted, vv = vendor value of items looted, qc = quest money, dd = deaths per run, lv = level, g = group size, boss = { [encounter id or "n:name"] = { kills, minute } }, last = the usual last boss, bylv = { [level at start] = { runs, xp, cp, vv, t, ta, ... } } }` - medians (copper / XP / minutes). "Cleared" = killed as many bosses as the most anyone killed there (no boss list is assumed).
- **`kxp[npc] = { [player level] = XP }`** - what one kill gives a player of that level solo, rested bonus left out (solo kills when there are any, else group kills scaled back with the classic group bonus 1 / 1 / 1.166 / 1.3 / 1.4).
Both are empty until players' runs come in (sync app 1.0.19+ / the PC sync).

### Gossip hand-overs and walked-up objects (2026-12-13, collector v7)
For guides (Questicus' Secrets mode) that route steps the sources don't have yet. **ForeverDB_Collector v7 also records:**
- **items handed over in a conversation** (`DBCollectorData.gift["c<npc>" / "o<object>"][item] = times`): an item that arrives within 8 s of picking a gossip option, when no loot window, shop, trainer, flight map, bank or quest window came in between (e.g. Onu's Befouled Water Globe, Rethiel the Greenwarden's Malignant Root).
- **objects you walk up to** (soft interact, `PLAYER_SOFT_INTERACT_CHANGED`) and **gossip objects**: their id, name and spot go into the normal `obj` / `sp` tables - switches, shrines, gongs, leyline foci that are clicked without a loot window. (Only when the game's soft-interact targeting is on, the default on gamepad and an option in Interface > Combat.)
The data checkup checks `gift` (creature / object keys, real item ids, at most 20 items per hand-over) and the build publishes **`gift[key] = {item, ...}`** (base + Full) for npcs / objects / items it knows. Sync app 1.0.25+ / the PC sync.

### ForeverDB_Nav - the walking map (navmesh) and spawn heights (2026-12-09/10, requests 22 + 24)
- **`ForeverDB_Nav`** (LoadOnDemand, ships in the ForeverDB package since this build; `LoadAddOn("ForeverDB_Nav")`): `ForeverDBNav[mapID] = { v = 1, o = 17066.67, tile = 533.333, tiles = { ["tx_ty"] = "<string>" } }` for Kalimdor (1) and the Eastern Kingdoms (0), one string per ADT tile, decoded on demand. Built on a PC from the WoW Forever client's world files with Recast (terrain, buildings' collision, large objects; areas 1 ground, 2 deep water, 3 road) - **format, reader (A*, string pulling, roads, floors) and how to rebuild: `tools/navmesh/README.md`, `tools/navmesh/NavMesh_reference.lua`.** The toc's `X-Client-Build` says which client it came from; the build warns when Forever's newest client differs. **ForeverDB_Nav_Instances** (LoadOnDemand, `ForeverDBNav[<instance map id>]`, same format, 53 dungeons / raids / battlegrounds / Forever instances - EverArrow chat, B-2) and **`ForeverDB_Nav_Links.lua`** (hand-made links, B-3) ship the same way. **How players get it:** in the CurseForge ForeverDB package (every upload), and the ForeverDB Sync app installs / updates it for every sync user (1.0.16+). Its `## Version` is its own - a build stamps it only when the map files change (`## X-Data-Hash`), so the app downloads the ~16 MB map only when there is a new one. Addons that use it (EverArrow, EyeKneed, Questicus) should list `forever-db` under `required-dependencies` in their `.pkgmeta`. Player-drawn walls / floors / links (`walls`, `floors`, `links`) are applied over it by the planners, not merged in. **v2 (35a0714, ships from .160):** 0.5 yd cells (narrow stairs such as Andorhal's now join), terrain holes read per map chunk (v1 sealed the doors of buildings dug into the ground, caves and mines), and **tiles with more than 4,095 vertices write vertex indices with 3 characters** (`NavMesh_reference.lua` line `iw`) - a reader from before 2026-12-10 misreads those tiles. Kalimdor 13.2 MB, Eastern Kingdoms 11.0 MB. Floors no path reaches (boats, zeppelins, spiral towers, rooftops): `tools/navmesh/ISLANDS.md`.
- **`spwz`** (base): `{key: [[map, x, y, z, x, y, z, ...], ...]}` - where the server databases (VMaNGOS, else cMaNGOS) put a creature / object, **with its height**, for everything with 30 spawns or fewer (quest givers, vendors, trainers, quest objects ...; 14.5k keys). Match `spw`'s point to the nearest triple and pick the navmesh floor at that z (Chromie c10667: z 69 = the upper floor at Andorhal).
- **`wpath`** (base): `{"c123": [[map, loop, x, y, z, x, y, z, ...], ...]}` - the route a creature patrols in the open world, in walking order with heights, one row per spawn (cMaNGOS `creature_movement`, else `creature_movement_template`; simplified to 5 yd). `loop` 0 = there and back between the first and the last point (for a few one-way lists - Rippa, Antonio Perelli - the way back is assumed), 1 = a round (the first point isn't repeated). Each point's z is right to the yard; between points it isn't. Walks that end in wandering for good (the Silithus colossi) are left out. Only routes 80+ yd across, creatures with 3 spawns or fewer (318 of them: Rexxar, Fozruk, Slark ...). A `ptl` recording from the game beats it. Used by EverArrow to walk you along the route.

