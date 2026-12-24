# Hand-made links (ForeverDB_Nav_Links.lua) - 2026-12-12

Ways the world's own geometry has but the walking map lost: narrow spiral / tower stairs, bridge ends and seams
that Recast's half-yard body radius and outline simplification cut off. Each link is a line of points
`x, y, z, x, y, z, ...` from a cut-off piece of the walking map to the reached walking map, walked either way.

    ForeverDBNav[0].links = { { x, y, z, x, y, z, ... }, ... }   -- 160 links (Eastern Kingdoms)
    ForeverDBNav[1].links = { ... }                              -- 165 links (Kalimdor)

## How they were made

1. `prep.py <lua> <map> <spwz>` - pieces of the walking map not joined to the big areas (200,000 yd2+) that carry
   NPC / object spawns (ForeverDB spwz dump) -> their polygons + the reached polygons within 40 yd.
   `bridges.py <lua> <map>` - pieces that look like bridge decks: over another floor, with reached floor within
   8 yd and 3 yd of height on two opposite sides.
2. `bfs.py <wow> <prep.json> <seconds>` (in the build VM, `BRIDGE=1` for decks: a way off at both ends 20+ yd
   apart, else nothing) - rasterises the tile's real geometry (the same triangles the navmesh is built from) at
   0.5 yd: floors (<= 50 deg), ceilings, steep faces. Walks from the piece to the reached map: steps <= 0.75 yd,
   head room 1.7 yd, nothing steep between knee and head, half a yard clear of walls. The way, simplified (0.3 yd),
   is the link. Geometry cached per tile in `~/work/nav/links/geo<map>/`.
3. `mklinks.py` -> `ForeverDB_Nav/ForeverDB_Nav_Links.lua`.

Result 2026-12-12: spawn pieces 43 linked of 150 searched (the rest are really closed: doors that are game
objects, ships, lifts, jumps, rooftops); bridge decks 214 of 992 (64 Eastern Kingdoms, 150 Kalimdor). Unlinked Undercity Trade Quarter ring
(z -43): checked by hand - no stair or bridge in the geometry joins it (decoration over the canal).

## Redone for v5 (2026-12-23) - after every rebuilt map
A rebuilt map moves floors a little: some links lose an end, and new pieces are cut off. With the old and the new map in two folders
(the three ForeverDB_Nav_*.lua files each):
1. `prepc.py <map> <old> <new>` -> `prepc<map>.json`: every place the old map reached that stands on another piece now.
2. `ways.py <wow> prepc<map>.json <seconds>` (build VM, in `~/work/nav/links`; first `g++ -O3 -march=native -shared -fPIC -o way.so way.cpp` there): bfs.py's search in C++ -> `par/way<map>_*.json`.
   Join them into one file `{ "0": {...}, "1": {...} }`.
3. `addways.py <links the prepc run used> <new> <ways.json> <out.lua>` (in the folder of that run's prepc files; it puts the first
   argument's links into `<new>`): each end seated on its own piece; links with an end off the floor go.
4. Again from 1 with the new links (a piece can hang on another piece): v5 took two rounds.
   Then `verify.py` on every link: a way that isn't in the game's geometry goes.
5. `lost.py <old> <new> <forever.json.gz>`: the creatures and objects that are cut off. `route.lua <nav folder> <map> <routes.txt> <EverArrow NavMesh.lua> [v]`:
   routes with EverArrow's reader.

## Readers

EverArrow's `NavMesh.lua` (r43+) reads them: each link end joins the polygon it stands on (nearest floor within
4 yd); A* crosses a link for its length; the path is pulled straight up to the link's near end, then the link's
points (`link = true`, with z), then on from its far end. The straight-walk check never crosses a link.
Copy `linkEnds` / `polyAt` / `linksOf` and the `e[8]` parts of `neighbours`, the A* loop and the path assembly.
