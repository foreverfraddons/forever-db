-- ForeverDBAPI (slices/ForeverDB_API.lua) on a small database.
-- Run: lua5.1 tests/api_test.lua slices/ForeverDB_API.lua [folder with a built ForeverDB to load too]
local path, built = arg[1], arg[2]
local fails = 0
local function check(name, ok) print((ok and "ok   " or "FAIL ") .. name); if not ok then fails = fails + 1 end end

ForeverDB = {
  meta = { build = "2026-12-13", schema = 1 },
  npc = { [61] = { "Thuros Lightfingers", nil, 11, 11, 4 }, [6] = { "Kobold Vermin", nil, 1, 2, 0 } },
  obj = { [1731] = { "Copper Vein" }, [2846] = { "Tattered Chest" } },
  item = { [2770] = { "Copper Ore", 1, 0, 10, 7, 7, 0, 134566 }, [2302] = { "Handstitched Leather Boots", 1, 3, 8, 4, 2, 8, 1 } },
  quest = { [7] = { "Kobold Camp Cleanup", 2, 1 } },
  qg = { [7] = { "c197" } }, qe = { [7] = { "c197" } },
  qx = { [7] = { 77, nil, { 783 }, nil, nil, nil, 15 } },
  qflag = { [7] = "Ap" },
  gaps = { q7 = "s" },
  drop = { [2770] = { 6, 1500, 61, 0 } },
  odrop = { [2770] = { 1731, 10000 } },
  seen = { c6 = { [2770] = { 3, 20 } } },
  seenr = { c6 = { [2770] = { 1, 5 } } },
  vend = { [2770] = { 54 } }, rew = { [2770] = { 7 } },
  recipe = { [2149] = { s = 165, l = 1, y = 40, g = 55, r = 70, m = 2302, re = { [2318] = 2, [2320] = 1 }, t = { 223 }, i = { 5083 } } },
  rmade = { [2302] = { 2149 } },
  gnode = { [1731] = { k = "m", sk = 1, z = { [1429] = 40, [1411] = 3 }, i = { 2770, 2835 } } },
  rarenpc = { [61] = { r = 4, lv = { 11, 11 }, z = { [1429] = 5 }, n = 2, gap = 891, i = { 6202 } } },
  treasure = { [2846] = { lp = 0, z = { [1429] = 2 }, i = { 118 } } },
  spm = { c61 = { [1429] = { 450, 661 } } },
  secret = { o2846 = "Behind the waterfall" },
  ihz = { c61 = { { 0, -9460.2, 62.8, 56.1, 3 } } },
  idg = { [36] = { at = { ["Mast Room"] = { c657 = 3 } }, go = { ["A>B"] = 2 } } },
  spfar = { c436 = { { 0, -8719, -2342, -8696, -2349 } } },
}
assert(loadfile(path))()
local A = ForeverDBAPI
check("loaded, with version and schema", A and A.VERSION == 1 and A.SCHEMA == 1 and A.Build() == "2026-12-13")
local n = A.GetNPC(61)
check("GetNPC: name, levels, rank, its rare entry", n.name == "Thuros Lightfingers" and n.minLevel == 11 and n.rank == 4 and n.rare.sightings == 2
  and n.rare.respawnHint == 891 and n.rare.levels[1] == 11)
check("unknown ids give nil", A.GetNPC(999) == nil and A.GetItem(999) == nil and A.GetQuest(999) == nil and A.GetRecipe(1) == nil)
local q = A.GetQuest(7)
check("GetQuest: givers, prerequisites, flags, gaps", q.title == "Kobold Camp Cleanup" and q.givers[1] == "c197" and q.preQuestSingle[1] == 783
  and q.nextInChain == 15 and q.flags.allianceOnly and q.flags.repeatable and not q.flags.breadcrumb and q.gaps == "s")
local d = A.GetDrops(2770)
check("GetDrops: best first, unknown rate = nil chance, sample sizes and the recent rate",
  d[1].source == "o1731" and d[1].chance == 1 and d[2].source == "c6" and d[2].chance == 0.15 and d[2].looted == 20
  and d[2].recent.looted == 5 and d[2].recent.chance == 0.2 and d[3].source == "c61" and d[3].chance == nil)
local s = A.GetSources(2770)
check("GetSources: drops, vendors, quest rewards", #s.drops == 3 and s.vendors[1] == 54 and s.quests[1] == 7)
local r = A.GetRecipe(2149)
check("GetRecipe: skill, colours, item, reagents, trainers, recipe items", r.skill == 165 and r.learnAt == 1 and r.yellow == 40 and r.grey == 70
  and r.makes == 2302 and r.reagents[2318] == 2 and r.trainers[1] == 223 and r.recipeItems[1] == 5083)
check("RecipesFor: what makes an item", A.RecipesFor(2302)[1] == 2149)
local g = A.GetGatherNode(1731)
check("GetGatherNode: kind, skill, zones, items", g.kind == "m" and g.skill == 1 and g.zones[1429] == 40 and g.items[1] == 2770)
check("GetObject: its gathering node", A.GetObject(1731).gather.kind == "m" and A.GetObject(2846).treasure.lockpicking == 0)
check("in a zone: rares, treasures, nodes (and by kind)", A.RaresIn(1429)[1] == 61 and A.TreasuresIn(1429)[1] == 2846
  and A.GatherNodesIn(1429)[1] == 1731 and #A.GatherNodesIn(1429, "h") == 0)
local copy = A.GetGatherNode(1731); copy.zones[1429] = 0
check("results are copies (changing one leaves the database alone)", ForeverDB.gnode[1731].z[1429] == 40)
check("Secret: a hand-written secret shows on the object", A.GetObject(2846).secret == "Behind the waterfall" and A.Secret("o1") == nil)
check("Heights: where players stood", A.Heights("c61")[1].z == 56.1 and A.Heights("c61")[1].n == 3 and A.Heights("c1") == nil)
check("Dungeon: rooms players learned, a copy", A.Dungeon(36).at["Mast Room"].c657 == 3 and A.Dungeon("36").go["A>B"] == 2
  and A.Dungeon(1) == nil and (function() A.Dungeon(36).at["Mast Room"].c657 = 9; return ForeverDB.idg[36].at["Mast Room"].c657 == 3 end)())
check("FarSpawns / IsFarSpawn", #A.FarSpawns("c436") == 2 and A.FarSpawns("c436")[2].x == -8696 and A.FarSpawns("c1") == nil
  and A.IsFarSpawn("c436", 0, -8716, -2340) and not A.IsFarSpawn("c436", 1, -8719, -2342) and not A.IsFarSpawn("c436", 0, -9000, -2342)
  and not A.IsFarSpawn("c1", 0, 1, 1))
check("Spots", A.Spots("c61").map[1429][1] == 450 and A.Spots("c999") == nil)
check("string ids work too", A.GetNPC("61").id == 61)

if built then
  ForeverDB, ForeverDBAPI = nil, nil
  local toc = io.open(built .. "/ForeverDB.toc")
  local files = {}
  for l in toc:lines() do if l:match("%.lua$") then files[#files + 1] = l end end
  toc:close()
  for _, f in ipairs(files) do assert(loadfile(built .. "/" .. f))() end
  local B = ForeverDBAPI
  check("real build: the API loads after the data", B and B.GetItem(2589) and B.GetItem(2589).name == "Linen Cloth")
  check("real build: Linen Cloth drops", #B.GetDrops(2589) > 10)
end
if fails > 0 then print(fails .. " FAILED"); os.exit(1) end
print("ALL OK")
