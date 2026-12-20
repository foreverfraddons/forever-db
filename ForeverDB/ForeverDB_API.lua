-- ForeverDB API (hand-written; loads after the data in the ForeverDB folder). Documented in API.md:
-- https://github.com/foreverfraddons/forever-db/blob/main/API.md
-- LoadAddOn("ForeverDB") first, then use the global ForeverDBAPI. Every function returns plain tables you may keep
-- or change (copies), or nil when the database doesn't know the id. The raw tables stay in ForeverDB.
local D = ForeverDB
if type(D) ~= "table" then return end

local API = { VERSION = 1 }
ForeverDBAPI = API

-- the data's schema (meta.schema): fields are only ever added within one schema; a removal or a change of meaning
-- bumps it, and the API keeps the old names working for one more schema
API.SCHEMA = (D.meta and D.meta.schema) or 1
function API.Build() return D.meta and D.meta.build end

local function t(name) local v = D[name]; return type(v) == "table" and v or nil end
local function row(name, id) local tb = t(name); return tb and tb[id] end
local function copy(v)
  if type(v) ~= "table" then return v end
  local o = {}
  for k, x in pairs(v) do o[k] = copy(x) end
  return o
end
local function list(v) local o = {}; for i, x in ipairs(type(v) == "table" and v or {}) do o[i] = x end; return o end
local function num(k)
  if type(k) == "number" then return k end
  local n = tonumber(k)
  return n
end

-- map spots: { [uiMap] = { x, y, ... } } (0-1000) from spm, and the server's world spawns { { map, x, y, ... } } (spw)
function API.Spots(key)
  local m, w = row("spm", key), row("spw", key)
  if not m and not w then return nil end
  return { map = copy(m) or {}, world = copy(w) or {} }
end

function API.GetNPC(id)
  id = num(id)
  local r = id and row("npc", id)
  if not r then return nil end
  return { id = id, name = r[1], sub = r[2], minLevel = r[3], maxLevel = r[4], rank = r[5],
    friendTo = row("nfac", id), services = row("nsvc", id), rare = API.GetRare(id), gaps = API.Gaps("c" .. id),
    note = row("note", "c" .. id), secret = API.Secret("c" .. id) }
end

function API.GetObject(id)
  id = num(id)
  local r = id and row("obj", id)
  if not r then return nil end
  return { id = id, name = r[1], gather = API.GetGatherNode(id), treasure = API.GetTreasure(id),
    lockpicking = row("lockpicking", id) or row("oskill", id), gaps = API.Gaps("o" .. id),
    note = row("note", "o" .. id), secret = API.Secret("o" .. id) }
end

function API.GetItem(id)
  id = num(id)
  local r = id and row("item", id)
  if not r then return nil end
  return { id = id, name = r[1], quality = r[2], reqLevel = r[3], itemLevel = r[4], class = r[5], subclass = r[6],
    slot = r[7], icon = r[8] }
end

-- quest flags (qflag): letters, and the same as booleans
local FLAG = { b = "breadcrumb", x = "exclusive", u = "unobtainable", n = "noKnownStart", e = "eventOnly", c = "classOnly",
  A = "allianceOnly", H = "hordeOnly", p = "repeatable" }
function API.QuestFlags(id)
  id = num(id)
  local s = id and row("qflag", id)
  local o = { letters = s or "" }
  for c in (s or ""):gmatch(".") do if FLAG[c] then o[FLAG[c]] = true end end
  return o
end

function API.GetQuest(id)
  id = num(id)
  local r = id and row("quest", id)
  if not r then return nil end
  local x = row("qx", id) or {}
  return { id = id, title = r[1], level = r[2], minLevel = r[3], givers = list(row("qg", id)), enders = list(row("qe", id)),
    preQuestSingle = copy(x[3]), preQuestGroup = copy(x[4]), exclusiveTo = copy(x[5]), breadcrumbFor = x[6], nextInChain = x[7],
    flags = API.QuestFlags(id), gaps = API.Gaps("q" .. id), secret = API.Secret("q" .. id) }
end

-- every known source of an item dropping it: { { source = "c123" / "o45" / "i67", chance = 0-1 or nil (unknown),
-- looted = corpses / opens behind the chance (nil: from the server databases), recent = { chance, looted } over the last
-- 4 weeks when players recorded it }, ... } best chance first
local KIND = { drop = "c", odrop = "o", idrop = "i" }
function API.GetDrops(item)
  item = num(item)
  if not item then return nil end
  local out = {}
  for tname, kind in pairs(KIND) do
    local r = row(tname, item)
    if type(r) == "table" then
      for i = 1, #r - 1, 2 do
        local key = kind .. r[i]
        local e = { source = key, chance = (r[i + 1] or 0) > 0 and r[i + 1] / 10000 or nil }
        local s = row("seen", key)
        if s and s[item] then e.looted = s[item][2] end
        local sr = row("seenr", key)
        if sr and sr[item] and sr[item][2] > 0 then
          e.recent = { chance = math.min(1, sr[item][1] / sr[item][2]), looted = sr[item][2] }
        end
        out[#out + 1] = e
      end
    end
  end
  table.sort(out, function(a, b) return (a.chance or -1) > (b.chance or -1) end)
  return out
end

-- everything that gives an item: drops, vendors (npc ids), quests that reward it, recipes that make it, the quest it starts
function API.GetSources(item)
  item = num(item)
  if not item or not row("item", item) then return nil end
  return { drops = API.GetDrops(item), vendors = list(row("vend", item)), quests = list(row("rew", item)),
    recipes = list(row("rmade", item)), startsQuest = row("start", item) }
end

-- a profession recipe: { spell, skill (skill line), learnAt, yellow, green, grey, makes (item), reagents = { [item] = count },
-- trainers = { npc, ... }, recipeItems = { item, ... } }
function API.GetRecipe(spell)
  spell = num(spell)
  local r = spell and row("recipe", spell)
  if not r then return nil end
  return { spell = spell, skill = r.s, learnAt = r.l, yellow = r.y, green = r.g, grey = r.r, makes = r.m,
    reagents = copy(r.re) or {}, trainers = list(r.t), recipeItems = list(r.i) }
end
function API.RecipesFor(item) item = num(item); return list(item and row("rmade", item)) end

local function zoned(name, id, fields)
  id = num(id)
  local r = id and row(name, id)
  if not r then return nil end
  local o = { id = id, zones = copy(r.z) or {}, items = list(r.i) }
  for k, v in pairs(fields) do o[k] = r[v] end
  return o
end
-- gathering node: { id, kind = "h" herb / "m" ore / "f" fishing pool, skill (nil = not known), zones = { [uiMap] = spawns }, items }
function API.GetGatherNode(id) return zoned("gnode", id, { kind = "k", skill = "sk" }) end
-- rare: { id, rank (2 rare elite, 4 rare), levels = { min, max }, sightings, respawnHint (seconds), zones, items }
function API.GetRare(id)
  local o = zoned("rarenpc", id, { rank = "r", sightings = "n", respawnHint = "gap" })
  if o then o.levels = copy(row("rarenpc", num(id)).lv) end
  return o
end
-- treasure: { id, lockpicking (0 = none), zones, items }
function API.GetTreasure(id) return zoned("treasure", id, { lockpicking = "lp" }) end

local function inZone(name, uiMap, test)
  local out, tb = {}, t(name)
  uiMap = num(uiMap)
  if not tb or not uiMap then return out end
  for id, r in pairs(tb) do
    if type(r) == "table" and r.z and r.z[uiMap] and (not test or test(r)) then out[#out + 1] = id end
  end
  table.sort(out)
  return out
end
function API.RaresIn(uiMap) return inZone("rarenpc", uiMap) end
function API.TreasuresIn(uiMap) return inZone("treasure", uiMap) end
function API.GatherNodesIn(uiMap, kind) return inZone("gnode", uiMap, kind and function(r) return r.k == kind end) end

-- a hand-written secret (hidden object, secret chain) with its source in the repo's fixes.json, or nil
function API.Secret(key) return row("secret", key) end

-- where players stood (and how high) to talk to / loot / use "c<npc>" / "o<object>": { { i = continent, x, y, z, n = players }, ... }
-- most players first, or nil (EverArrow r62 recordings, merged across players)
function API.Heights(key)
  local r = row("ihz", key)
  if not r then return nil end
  local o = {}
  for k, s in ipairs(r) do o[k] = { i = s[1], x = s[2], y = s[3], z = s[4], n = s[5] } end
  return o
end

-- a dungeon's rooms as players learned them (EverArrow r83 recordings, request R-7), instance map id ->
-- { at = { [room] = { [landmark] = n } }, go = { ["Room A>Room B"] = n }, door = { [room] = n } } (a copy), or nil.
-- landmarks: "c<npc>" / "o<object>" looted there, "n:<name>" a boss fight / an NPC talked to, "q:<objective>"
function API.Dungeon(inst)
  local tb = t("idg")
  local r = tb and (tb[num(inst) or inst] or tb[tostring(inst)])
  return r and copy(r) or nil
end

-- spawn points of "c<npc>" / "o<object>" far from every spawn the server databases have (an event's spawns or an
-- old position; request R-6): { { i = continent, x, y }, ... }, or nil. Lead to the other spawns first.
function API.FarSpawns(key)
  local r = row("spfar", key)
  if not r then return nil end
  local o = {}
  for _, g in ipairs(r) do
    for k = 2, #g - 1, 2 do o[#o + 1] = { i = g[1], x = g[k], y = g[k + 1] } end
  end
  return o
end

-- true when continent i, world x, y is one of "c<npc>" / "o<object>"'s far spawn points (within 5 yd)
function API.IsFarSpawn(key, i, x, y)
  local r = row("spfar", key)
  if not (r and i and x and y) then return false end
  for _, g in ipairs(r) do
    if g[1] == i then
      for k = 2, #g - 1, 2 do
        if math.abs(g[k] - x) <= 5 and math.abs(g[k + 1] - y) <= 5 then return true end
      end
    end
  end
  return false
end

-- what the database still lacks for "q<quest>" / "c<npc>" / "o<object>" (letters, see API.md), or nil
function API.Gaps(key) return row("gaps", key) end
