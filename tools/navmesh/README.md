# ForeverDB_Nav - the walking map (navmesh)

Built on a PC that has the WoW Forever client (the game's world files are read straight from its CASC storage),
with [Recast](https://github.com/recastnavigation/recastnavigation) (zlib licence; not shipped, only used to build).
Not built in GitHub Actions: it needs the client's files. **Rebuild when Forever ships a new client build** - the
toc's `X-Client-Build` says which build it came from (1.60.1.71542 now).

## What's in it
`ForeverDBNav[mapID] = { v = 2, o = 17066.67, tile = 533.333, tiles = { ["tx_ty"] = "<string>" } }` - Kalimdor (1)
and the Eastern Kingdoms (0), one string per ADT tile (533 yd). The format, and a reader with A* and string pulling,
are in `NavMesh_reference.lua` (EyeKneed's NavMesh.lua - copy it freely). v2: a tile with more than 4,095 vertices
writes its polygons' vertex indices with 3 characters (2 otherwise) - readers older than 2026-12-10 misread those 6 tiles.
The reader also takes the target's floor from ForeverDB `spwz` (spawn heights) when the caller gives none (`M.SpawnZ`).
- Ground: terrain heights (holes cut, per map chunk), buildings' collision (WMO faces flagged collision or render-not-detail;
  faces with the 0x40 flag are walk-through), objects' collision meshes (M2s 4 yd across or more).
- Placement: world X = 32 x 533.333 - pos.z, Y = 32 x 533.333 - pos.x, Z = pos.y; turned by rot.y + 180 degrees
  (checked against Orgrimmar's vendors).
- Areas: 1 ground, 2 deep water (over 1.5 yd: you swim), 3 road (ground textures whose names say road, cobble,
  path, street, trail, brick, walkway, pave, flagstone - `roadfids.txt`, from the community listfile).
- Recast (v2): cell 0.5 yd, height 0.25 yd, slope 50 degrees, head room 1.6 yd, step 1.6 yd, radius 0.5 yd, outline
  error 6 cells (3 yd), islands under 12 yd across dropped, polygons up to 6 corners. (v1 had cell 1 yd: the 0.5 yd
  radius then took a whole yard off each side, and narrow stairs - Andorhal - vanished.)
- Checked (v2): paths between vendors connect in Stormwind 19/20 (the Mage Tower's spiral is too narrow), Ironforge
  20/20, Undercity 20/20, Orgrimmar 20/20, Thunder Bluff 18/18, Darnassus 20/20 (v1: Ironforge 7/20).
- **Floor check (`reach.py`, report in `ISLANDS.md`):** spawns with a height (`spwz`) whose floor no path reaches -
  Eastern Kingdoms 231 (v1: 2,296), Kalimdor 254 (v1: 1,546); the places left are listed there, worst first.
- Not in it: lifts / boats / zeppelins / portals (the path planners' own links), doodads inside buildings
  (furniture), buildings' own water, other maps (dungeons, Zephras Isle ...).

## Building (on the PC's Linux VM)
1. CascLib (`~/work/CascLib/build/libcasc.so`, the `casc.py` wrapper) and Recast (`~/work/recastnavigation`).
2. `g++ -O2 -std=c++11 -I$R/Recast/Include $R/Recast/Source/*.cpp navtile.cpp -o navtile`
3. `python3 batch.py "<WoW folder>" 1 160` (and `0`) - repeat until nothing is left (it builds what isn't done yet;
   about 10 minutes a continent; two continents can run side by side). Output: `out<map>/<tx>_<ty>.txt` (vertices +
   polygons). Settings: env `SET` = cell, height, outline error (cells), island, edge, head room, step, radius, slope.
4. Check: `python3 reach.py out0 0` / `out1 1` (needs `spwz<map>.txt` = `key x y z` lines: `python3 spwz_dump.py <ForeverDB folder>`;
   `TOP=n` lists the island spawns), `python3 islands.py out0` (upper-floor islands per tile, no spawns needed).
   A single place: `python3 probe.py "<WoW folder>" <tx> <ty> <x> <y> <setting> ...` rebuilds one tile with each
   setting and says which floors under the spot join the big area; `draw2.py` draws it from above.
5. `python3 encode.py out1 1 ForeverDB_Nav_Kalimdor.lua`, `... out0 0 ForeverDB_Nav_EasternKingdoms.lua`.
Sizes (v2): Kalimdor 13.2 MB, Eastern Kingdoms 11.0 MB of Lua (strings); about 0.42 MB of memory a tile once read
(the readers keep 40).

## Shared toolkit for every chat (2026-12-11)
The same tools, ready to run, plus prebuilt CascLib / navtile, the raw tiles of the shipped build, spawn heights,
Lua path tests and a request list are in the shared PC folder
`C:\Users\dalej\Documents\ForeverDB Bug Tickets\_Navmesh\` (README.md there: set up with `setup.sh`, look at a place
with probe.py / draw2.py / drawc.py / section.py, check with reach.py / islands.py / lua/citytest.lua, rebuild and ship).
Any chat (EverArrow, Questicus, EyeKneed, ForeverDB ...) can work on the navmesh from there; keep `tools/` here and there
the same. geom.py switches added 2026-12-11 (off by default = v2): `DOODADS=1` (a WMO's own doodads), `COL40=1` (keep
0x40 faces that are also collision).

## v3 (2026-12-11, EverArrow chat) - stairs, spirals, buildings, and every instance
User: "address stairs, spirals, and stairs inside buildings ... every single little piece of this game needs to be in
the navmesh for accuracy ... include any dungeons possible even."

- **Cause of the lost stairs:** the outline (contour) simplification of 6 cells = 3 yd. Narrow spiral and tower stairs
  lost their outline and the floors above them became islands. Tiles with 200+ WMO faces (buildings, caves, cities,
  dungeons) now use **2 cells** (`SETW`); open terrain keeps 6. Stormwind tower floor 102 joins (30_48); city vendor
  paths Stormwind 19/20 -> 20/20, no other city path lost. reach.py: Eastern Kingdoms 84.3% -> 86.1% (off 3,198 ->
  2,813), Kalimdor 80.3% -> 81.9% (off 3,870 -> 3,515). Tried and NOT used (worse on 18 sample tiles): DOODADS=1
  (the WMOs' own doodads: furniture makes islands), COL40=1, slope 60 / step 2.0. Files: EK 11.0 -> 22.5 MB,
  Kalimdor 13.2 -> 25.5 MB.
- **Instances (new folder `ForeverDB_Nav_Instances`, LoadOnDemand):** 53 maps - every classic dungeon and raid, the
  three battlegrounds, Deeprun Tram, and WoW Forever's own instances (`dungeons.txt`: map id, WDT file id, name; from
  wago.tools Map.db2 product wowf). geom.py reads the WDT's own `MODF` (a map made of one WMO): placed at the map's
  middle like any WMO, so world x, y = minus the model's x, y (checked against spawns in Blackrock Depths / Spire,
  Wailing Caverns, Ragefire Chasm); every tile its bounds touch is built. reach.py per map 67-100% (most 90%+;
  `spwz_all.py` dumps spwz<map>.txt for every map). Not built: 2970, 2974, 2994, 3001, 3039, 3109 (WDT not in the
  client's files). 27.7 MB. Readers load it for any instance other than 0 / 1 (EverArrow f3fb717).
- Build: `MAPF=<wdt> OUT=~/work/nav/dg/m<id> python3 batch.py "$W" <id> 150`, then encode each and join them into
  one file with a single `ForeverDBNav = ForeverDBNav or {}` line at the top.

## v4 (2026-12-19, EyeKneed chat) - walls flagged 0x40 (N-3: Thunder Bluff's tents)
- WMO faces flagged 0x40 are the "wall surface" faces (TrinityCore's name); v1-v3 left every one out (taken for
  walk-through), so tent / longhouse / inn walls with that flag were missing and routes went through them.
- geom.py `WALL40=1` (default): a 0x40 render face is kept as a wall when it is steeper than 50 degrees, at least
  2 yd tall (`WALL40_H`) and 1.5 yd wide horizontally (`WALL40_W`; thinner = pillar facets / rails, which cut
  Ironforge's narrow stairs) - detail (0x04) or not. Flat 0x40 faces still left out.
- reach: EK 86.1 -> 85.2 %, Kalimdor 81.9 -> 81.8 % (new islands: mostly objects, underwater / trigger spawns, NPCs
  behind desks). EverArrow paths between 66 key NPCs of the 6 capitals + 6 towns: 231 / 252 on v3 and v4, none lost;
  routes that went through inn / tent walls now go round to the door (Lakeshire, Crossroads, Razor Hill, Goldshire,
  Thunder Bluff). Ironforge Golnir Bouldertoe (c4256): a longer way (x1.5 - 1.9) - check in game.
- Reader: EverArrow r73 M.Candidates (a spot with a height doesn't snap to a roof far above it).

## v5 (2026-12-23, ForeverDB chat) - floors left out, antiportals, links redone (N-4)
N-4 said the Orgrimmar spiral was sealed off. It was the whole city floor (320,000 yd2) that v4 cut off, and more: Lordaeron's
ruins, Theramore's keep, Nethergarde Keep, the inside of Atal'Hakkar ... Three causes:
- **Floors left out without a word (also in v1-v4):** Recast can't cut a region into polygons when it lies over itself
  (spiral and U-shaped stairs) - "Bad triangulation" - and drops it; its log was off. navtile.cpp now reads the log and cuts just
  that region into pieces no wider than 8 yd (then 4, 2.5) until nothing is left out: 122 floors in 86 tiles. Every other tile is
  byte for byte as before. Each tile's count goes to `<out>/floors.log` (at first, regions cut, still out, other warnings): the last
  two must be 0. ("overlapping regions" alone does no harm. Tried and not used: strips, `rcBuildRegionsMonotone` - long polygons lie
  off a hill's height, 2% of the ground.)
- **Antiportals:** WMO groups flagged 0x04000000 only tell the game what not to draw; v4 took the Undercity's 77 x 139 yd sheets for
  walls. geom.py leaves those groups out (12 tiles change: the Undercity's two
  and Gilneas City's ten - its houses, walls and cathedral have them too; none on Kalimdor).
- **Links made for v3:** 57 no longer had both ends on a floor, and v4's walls cut new pieces off. Redone: `links/README.md`.
- Checked: reach EK 85.2 / Kalimdor 81.9 % (v4 85.2 / 81.8). Creature / object spots v3 reached and the new map cuts off: v4 287,
  v5 52 (closed rooms: no way in the game's own geometry). No creature or object spot v4 reached
  is lost (0 of 37,009); about 0.3 ha of odd floor moved or went (one underwater polygon, Gilneas' rampart). 400 random NPC-to-NPC routes with EverArrow's
  reader: v3 381, v4 374, v5 381; none of v4's lost or longer. City vendors: Ironforge 18 / 20 (v4 16), the others all.
- **Reader:** polygon ids were `tileKey * 4096 + polygon`, but 14 tiles have more than 4,095 polygons (Lordaeron 31_28 ...): two
  polygons shared an id and a path could jump 300 yd sideways. `* 65536` in NavMesh_reference.lua; every addon's copy needs it.
- Still shut, by solid textured walls in the client: the Caverns of Time (the way in at -8173, -4746), the Stratholme / Naxxramas /
  Karazhan shells, Gurubashi arena's floor, Dire Maul's outer court. v3 went through those walls.

## v5b (2026-12-24, ForeverDB chat) - dungeons, and links that are really there (N-5)
- **ForeverDB_Nav_Instances rebuilt** (53 maps; the old build was reproduced byte for byte first): floors had been left out in half of the maps (68 in
  52 tiles); all back. The walls flagged 0x40 are in now (as v4 did for the continents): before, 395 of 5,137 test routes went through dungeon walls
  (Shadowfang Keep, Zul'Farrak, Zul'Gurub, Ruins of Ahn'Qiraj most). 1,249 places where that closed a way were checked against the
  game's geometry: 1,062 have no way through, 143 do, 44 couldn't be told (the check uses the
  same faces as the map: it can't tell a wall that shouldn't be one). The doorways have links (209, at the end of the file: `ForeverDBNav[map].links`).
- **Links were too loose** (v5's 291 new ones and those of 2026-12-12): a polygon's rim can poke through a thin wall or over a
  ledge, and the search started there. way.cpp starts and ends only on floor joined to the polygon's middle now, within 1 yd of its
  height, and takes doorways from about 1.25 yd wide (`NARROW=1`; before: 2). Everything searched again, two rounds; older links kept only
  when `links/verify.py` finds the way between the floors on both sides: 325 on the continents (was 696). 10 loose ones stay, where a
  creature or object can't be reached otherwise.
  About 302,000 yd2 that v5 had joined that way (scenery, ledges, roofs) are apart again.
- Checked: 400 + 975 random routes on the continents: none of v4's or v5's lost, none clearly longer; no creature or object spot with a height lost.
  1,500 routes between dungeon creatures: 1,405 found before, 1,403 now (both to an invisible trigger).
- **To check in game:** Ruins of Ahn'Qiraj, the hive walls across the way from Rajaxx to Buru at (-9327, 1390) and (-9359, 1390): solid by both
  rules tried (0x60 faces; PHYS), so routes go round by Ossirian (2,000 yd, was 647 through them). Razorfen Kraul (2114, 1607): thorns, 714 yd round.

## v5c (2026-12-25, ForeverDB chat) - no ground under Orgrimmar and Stormwind (N-6)
- The game's files have bare terrain under both cities, joined to the world at the gates. As far as the geometry and every known spawn show, nobody can stand on it, but the map had it as a floor: ways
  went out of the gate and back in under the city, and EverArrow learned heights there. Taken out: Orgrimmar 1,131 polygons (320,000 yd2),
  Stormwind 865 (478,000 yd2). Nothing else changed: every other polygon is there corner for corner, 14 tiles differ, the links are the same.
- `undscan.py <wow> <ForeverDB_Nav> <map> <seconds>` (build VM, about 5 min a map): polygons on the terrain with another floor over them -> `und<map>/`.
  `under.py <ForeverDB_Nav> <map> <und folder> <forever.json.gz> <out.lua>`: takes them out. **Run both after every rebuild**, then put the two
  `under<map>.json` together as `under.json` ({"0": [...], "1": [...]}): the ForeverDB build leaves out heights learned there (features.heights).
- Kept: Stormwind's moat and Orgrimmar's river bank (real ground), the towers by the road before Orgrimmar's gate. Everywhere else such ground is
  mostly real (under docks, bridges, houses on stilts), so only the two cities are done.
- The ground inside Stormwind's gatehouse walls is out on purpose. To check in game: a pocket beside the way in at Orgrimmar's gate, about
  (1421, -4304), z 27, level with the walkway but with a gap between them (the old map reached it only from under the city).
- Checked: 92,133 creature / object / patrol spots, none lost its floor. 2,440 routes with EverArrow r111 and with r107: with true heights none lost or
  longer (but to an invisible event creature). 600 farm / mixed / walked ways the way EyeKneed and the arrow ask for them: 599 the same, one better.

## Hand-made links (2026-12-12)

`ForeverDB_Nav/ForeverDB_Nav_Links.lua`: 325 ways (redone 2026-12-24) the geometry has but the map lost (tower / spiral stairs, bridge
ends), walked through the world's own floors. How, and how readers use them: `links/README.md`.
