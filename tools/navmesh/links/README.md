# Hand-made links (ForeverDB_Nav_Links.lua) - 2026-12-12

Ways the world's own geometry has but the walking map lost: narrow spiral / tower stairs, bridge ends and seams
that Recast's half-yard body radius and outline simplification cut off. Each link is a line of points
`x, y, z, x, y, z, ...` from a cut-off piece of the walking map to the reached walking map, walked either way.

    ForeverDBNav[0].links = { { x, y, z, x, y, z, ... }, ... }   -- 141 links (Eastern Kingdoms)
    ForeverDBNav[1].links = { ... }                              -- 320 links (Kalimdor)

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

## Readers

EverArrow's `NavMesh.lua` (r43+) reads them: each link end joins the polygon it stands on (nearest floor within
4 yd); A* crosses a link for its length; the path is pulled straight up to the link's near end, then the link's
points (`link = true`, with z), then on from its far end. The straight-walk check never crosses a link.
Copy `linkEnds` / `polyAt` / `linksOf` and the `e[8]` parts of `neighbours`, the A* loop and the path assembly.
