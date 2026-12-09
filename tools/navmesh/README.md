# ForeverDB_Nav - the walking map (navmesh)

Built on a PC that has the WoW Forever client (the game's world files are read straight from its CASC storage),
with [Recast](https://github.com/recastnavigation/recastnavigation) (zlib licence; not shipped, only used to build).
Not built in GitHub Actions: it needs the client's files. **Rebuild when Forever ships a new client build** - the
toc's `X-Client-Build` says which build it came from (1.60.1.71346 now).

## What's in it
`ForeverDBNav[mapID] = { v = 1, o = 17066.67, tile = 533.333, tiles = { ["tx_ty"] = "<string>" } }` - Kalimdor (1)
and the Eastern Kingdoms (0), one string per ADT tile (533 yd). The format, and a reader with A* and string pulling,
are in `NavMesh_reference.lua` (EyeKneed's NavMesh.lua - copy it freely).
- Ground: terrain heights (holes cut), buildings' collision (WMO faces flagged collision or render-not-detail;
  faces with the 0x40 flag are walk-through), objects' collision meshes (M2s 4 yd across or more).
- Placement: world X = 32 x 533.333 - pos.z, Y = 32 x 533.333 - pos.x, Z = pos.y; turned by rot.y + 180 degrees
  (checked against Orgrimmar's vendors).
- Areas: 1 ground, 2 deep water (over 1.5 yd: you swim), 3 road (ground textures whose names say road, cobble,
  path, street, trail, brick, walkway, pave, flagstone - `roadfids.txt`, from the community listfile).
- Recast: cell 1 yd, height 0.25 yd, slope 50 degrees, head room 1.6 yd, step 1.6 yd, radius 0.5 yd, outline error
  3 cells, islands under 12 yd across dropped, polygons up to 6 corners.
- Checked: paths between vendors connect in Stormwind 20/20, Orgrimmar 20/20, Thunder Bluff 18/18, Darnassus
  19/20, Undercity 18/20, **Ironforge 7/20** (its shop floors break into pieces - open).
- Not in it: lifts / boats / zeppelins / portals (the path planners' own links), doodads inside buildings
  (furniture), buildings' own water, other maps (dungeons, Zephras Isle ...).

## Building (on the PC's Linux VM)
1. CascLib (`~/work/CascLib/build/libcasc.so`, the `casc.py` wrapper) and Recast (`~/work/recastnavigation`).
2. `g++ -O2 -std=c++11 -I$R/Recast/Include $R/Recast/Source/*.cpp navtile.cpp -o navtile`
3. `python3 batch.py "<WoW folder>" 1 160` (and `0`) - repeat until nothing is left (it builds what isn't done yet;
   about 10 minutes a continent). Output: `out<map>/<tx>_<ty>.txt` (vertices + polygons).
4. `python3 encode.py out1 1 ForeverDB_Nav_Kalimdor.lua`, `... out0 0 ForeverDB_Nav_EasternKingdoms.lua`.
Sizes: Kalimdor 8.9 MB, Eastern Kingdoms 7.6 MB of Lua (strings).
