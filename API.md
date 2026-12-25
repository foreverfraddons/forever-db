# ForeverDB API (`ForeverDBAPI`)

ForeverDB ships a small Lua API next to its data, for addon authors who'd rather not read the raw tables. It's the
file `ForeverDB_API.lua` in the `ForeverDB` folder, loaded after the data.

```lua
-- your .toc:  ## OptionalDeps: ForeverDB   (or RequiredDeps)
-- your .pkgmeta (CurseForge): required-dependencies: - forever-db
local load = (C_AddOns and C_AddOns.LoadAddOn) or LoadAddOn   -- ForeverDB is LoadOnDemand
if load then load("ForeverDB") end
local DB = ForeverDBAPI
if DB then
  local npc = DB.GetNPC(61)                 -- { id, name = "Thuros Lightfingers", minLevel = 11, ..., rare = {...} }
  for _, d in ipairs(DB.GetDrops(2589)) do  -- Linen Cloth: best chance first
    print(d.source, d.chance, d.looted, d.recent and d.recent.chance)
  end
end
```

Every function takes a number (or a numeric string) and returns a **copy** (change it as you like). The `Get...`
functions return `nil` when the database doesn't know the id; the list functions (`GetDrops`, `RecipesFor`, `...In`)
return an empty list, and `QuestFlags` returns `{ letters = "" }`. The raw tables stay in the `ForeverDB` global;
their layout is in the README.

## Versions

| | |
| --- | --- |
| `ForeverDBAPI.VERSION` | The API's version (1). A new function bumps the minor part of the documentation, never this number. |
| `ForeverDBAPI.SCHEMA` | The data's schema (`ForeverDB.meta.schema`, 1). |
| `ForeverDBAPI.Build()` | The day the data was built (`"2026-12-13"`). |

**Deprecation policy.** Within one schema, tables and API results only **gain** fields. Removing or renaming a field, or
changing what a field means, raises the schema; the old name then keeps working (and is listed below as deprecated)
for at least one more schema before it goes. Changes are announced in the release notes and in this file.

## Functions

| Function | Returns |
| --- | --- |
| `GetNPC(id)` | `{ id, name, sub, minLevel, maxLevel, rank, friendTo ("A" / "H" / "AH"), services (letters, see nsvc), rare (GetRare), gaps, note, secret }` |
| `GetObject(id)` | `{ id, name, gather (GetGatherNode), treasure (GetTreasure), lockpicking, gaps, note, secret }` |
| `GetItem(id)` | `{ id, name, quality, reqLevel, itemLevel, class, subclass, slot, icon }` |
| `GetQuest(id)` | `{ id, title, level, minLevel, givers, enders ("c123" / "o45"), preQuestSingle, preQuestGroup, exclusiveTo, breadcrumbFor, nextInChain, flags (QuestFlags), gaps, secret }` |
| `QuestFlags(id)` | `{ letters, breadcrumb, exclusive, unobtainable, noKnownStart, eventOnly, classOnly, allianceOnly, hordeOnly, repeatable }` - see `qflag` |
| `GetDrops(item)` | `{ { source = "c123" / "o45" / "i67", chance (0-1, nil = rate unknown), looted (corpses / opens behind the chance, nil for server-database rates), recent = { chance, looted } (the last 4 weeks, when players recorded it) }, ... }` best chance first. At most the 40 best creatures an item, plus every one recorded in game (all: `ForeverDBFull.drop`) |
| `GetSources(item)` | `{ drops (GetDrops), vendors {npc}, quests {quests that reward it}, recipes {spells that make it}, startsQuest }` |
| `GetRecipe(spell)` | `{ spell, skill (skill line), learnAt, yellow, green, grey, makes (item), reagents {[item] = count}, trainers {npc}, recipeItems {item} }` |
| `RecipesFor(item)` | `{ spell, ... }` the recipes that make the item |
| `GetGatherNode(object)` | `{ id, kind ("h" herb / "m" ore / "f" fishing pool), skill (nil = not known), zones {[uiMap] = spawns}, items }` |
| `GetRare(npc)` | `{ id, rank (2 rare elite / 4 rare), levels {min, max}, sightings, respawnHint (seconds), zones, items }` |
| `GetTreasure(object)` | `{ id, lockpicking (0 = no lock), zones, items }` |
| `RaresIn(uiMap)`, `TreasuresIn(uiMap)`, `GatherNodesIn(uiMap [, kind])` | sorted id lists for one map |
| `Spots(key)` | `{ map = {[uiMap] = {x, y, ...}} (0-1000), world = {{continent, x, y, ...}} }` for `"c123"` / `"o45"` - convert world points with `C_Map.GetMapPosFromWorldPos` |
| `Heights(key)` | `{ { i (continent), x, y, z, n (players) }, ... }` where players stood, and how high, to talk to / loot / use `"c123"` / `"o45"` (most players first), or nil - the exact floor to lead to |
| `Dungeon(instance)` | a copy of `{ at = {[room] = {[landmark] = n}}, go = {["Room A>Room B"] = n}, door = {[room] = n} }` for an instance map id: what players saw in which named room (landmarks `"c123"` / `"o45"` looted, `"n:<name>"` a boss fight / an NPC talked to, `"q:<objective>"`), how rooms join and which room is at the door; or nil (`idg`) |
| `FarSpawns(key)`, `IsFarSpawn(key, continent, x, y)` | spawn points of `"c123"` / `"o45"` far from every spawn the server databases have (an event's spawns, an old position): `{ { i, x, y }, ... }` or nil / true when a point is one of them (within 5 yd) - lead to the other spawns first (`spfar`) |
| `Gaps(key)` | letters for what the database still lacks for `"q123"` / `"c123"` / `"o45"`, or nil (see `gaps`) |
| `Secret(key)` | a hand-written secret (hidden object, secret chain) for the key, or nil |

## Where the data comes from

The WoW Forever client's own tables first, then players' recordings (other players' only after the 30-minute checkup),
the server databases (VMaNGOS, cMaNGOS), QuestieDB's Forever data, AllTheThings and Drop Tables. No website is scraped;
the one website source, Kovarel's reputation reference, is used with its author's permission. See [TRUST.md](TRUST.md)
and the README.

Questions and requests: open an issue on GitHub, or `/bug` in game (ForeverDB_Collector).
