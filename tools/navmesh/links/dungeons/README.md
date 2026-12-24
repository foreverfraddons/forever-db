# How the dungeons' links were made (2026-12-24)
Working scripts, as they were run: they expect their files in the current folder (instB.lua = built with WALL40=0, instC.lua = as shipped,
`sp/spwz<map>.txt` creature spots, `navcmp.py`'s class D as `dn.py`). Order:
1. `gen.py` + `rt.lua`: 100 routes per map on both builds; `gaps2.py`: where the build without walls goes through and the other doesn't.
2. `cross.json` -> `res.py`-style list `open.json` of the doorways that are open in the game -> `mkd.py`: links seated on the new map's own pieces.
3. `prepd.py <map> <old> <new>` (what the new map still cuts off, with the links so far) -> `../ways.py` on the build VM (`waysd.json`) -> `seat3.py`.
4. `prep2.py` per map (like prepc.py) -> `../ways.py` -> `build.py <map> 1`; once more with those links -> `build.py <map> 2`.
5. `vlist.py` -> `../verify.py`: is each link's way really there. `spawn.py`: a loose link only where a creature or object is cut off otherwise.
Steps 2 and 3 were the first round (12-24); for a new rebuild 1, 4 and 5 are enough.
