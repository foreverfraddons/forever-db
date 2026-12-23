-- DBCollector: ForeverDB's information collector. Ships with ForeverDB, so every addon that uses
-- ForeverDB has it. It quietly notes what the game shows while you play and ForeverDB doesn't know yet:
--   loot   ["c:npc" / "o:object" / "i:item"] = { n = times looted, i = { [item] = count } }
--   skinl  [npc] = { n = skinned, i = { [item] = count } }        skinning loot (never mixed into kill loot)
--   de     [item] = { n = disenchanted, i = { [result] = times }, q = { [result] = amount } }   disenchanting
--   ftime  ["from>to"] = { s = seconds, at = time() }               a flight ForeverDB has no measured time for
--   ah     [house] = { realm, side, rules, last, scans = { [unix time] = { by, v, n, a, q, rows } } }
--            the auction house, one entry per house; house = "<ruleset>|<realm>|<realm id>|<side>" so every rule
--            set (Normal / PvP / Roleplay / RP-PvP / Hardcore ...) keeps its own economy. Every full scan is kept
--            with its time (up to 4 a day, 3 h apart) for a rolling week (day 8 drops day 1) - and wiped as soon as the
--            sync tool says they reached the database (Sent.lua `ah` = uploaded up to that time), all but each house's
--            newest scan, which stays (sent = true) for addons to read: C:LatestAuction(house).
--            rows (v = 2) = "item[.suffix]:min:median:qty:auctions:mean:max:p25:p75:minbid:bidonly:bidded:sellers:tl"
--            (copper per one item; tl = "short.medium.long.verylong" auction counts; sellers = how many different
--            sellers, never who). v = 1 rows (EyeKneed's) = "item:min:median:qty:auctions".
--   ahsold [rules] = { [sig] = { t, k = "seller"/"buyer", name, c, p, b, dep, cut } } finished auctions from the
--            mailbox invoices (what really sold / was won, for how much); rules = "<ruleset>|<realm>|<realm id>".
--   nav    = { by, ver, at, walls, fpath, zbord, zcross, zcrossDel, ftime, ... }   EverArrow's pathing (state,
--            not a tally: the newest copy is the whole truth, never cleared after sending)
--   gold   [npc] = { n = corpses, c = copper, lo, hi }             money per kill
--   drun   ["<start time>-<map>"] = one dungeon / raid run (v6): { m = instance map id, n = name, d = difficulty,
--            t0 = start, t1 = last time inside, act = seconds inside, lv0 / lv1 = your level at start / end, g = most
--            group members, rk = rule set (C:RulesKey()), k = kills, xp = kill XP (rested bonus included), rb = rested
--            bonus, qxp / qc / q = quest XP / money / quests turned in inside, cp = coin looted, it = { [item] = count }
--            looted, dd = deaths, b = { [encounter id or "n:name"] = seconds after the start } boss kills, last = the
--            last boss killed }. A run ends 15 minutes after you leave (or when you enter another instance).
--   kxp    [npc] = { ["<your level>:<group size>"] = { n = kills, s = XP, r = rested bonus } }  XP per kill, anywhere
--   vend   [npc] = { [item] = { price, stack, limited }, t }       vendor rows ForeverDB lacks or has differently
--   svc    [npc] = "letters"   v vendor, r repairs, i innkeeper, t trainer, b banker, a auctioneer, s stable, f flights
--   qst    [quest] = { n = title, lv, g = givers, e = enders, r = rewards, c = reward choices }
--   npc    [id] = { name, min level, max level, rank, reaction }
--   obj    [id] = { name }        item [id] = { name, quality }
--   sp     ["c:id" / "o:id"] = { [uiMap] = { x, y, ... } }         map spots (0-1000)
-- Only game data. Never: your character or account name, other players, chat, gold you own, settings.
--
-- "Only new data": every fact is checked against the loaded ForeverDB first and skipped when the database
-- already has it. Kill / loot counts are the exception - each kill is a new observation (drop rates need them);
-- the same corpse is never counted twice.
--
-- How it leaves the PC (an addon can't upload):
--   * the sync tool (sync-recordings.ps1) reads DBCollectorData from SavedVariables and sends it. With its
--     "clear after sending" option it writes a receipt (Sent.lua); at the next login the collector drops what
--     was sent and starts a new batch (epoch), so nothing is ever sent or counted twice.
--   * in game: every collector shares with every other one (guild, group) in hidden addon messages, and
--     carries what it was given until it meets a collector whose PC runs the sync tool, which uploads it.
--     Findings travel under a random collector id, never a name. "/dbc hub off" stops taking others' findings.
--
-- Saved in DBCollectorData (account-wide). /dbc (or /dbcollector): status, on, off, hub on|off, ask.
local ADDON = ...
local VERSION = 8

local old = rawget(_G, "DBCollector")
if type(old) == "table" and (old.version or 0) >= VERSION then return end
if type(old) == "table" and old.frame then pcall(old.frame.UnregisterAllEvents, old.frame) end

local C = { version = VERSION, addon = ADDON, takeover = {} }
_G.DBCollector = C

local TABLES = { "loot", "skinl", "gold", "vend", "svc", "qst", "npc", "obj", "item", "sp", "de", "ftime", "ah", "ahsold",
  "drun", "kxp", "gift", "lootw" }
-- (v8) lootw[week][key] = { n, i }: the same loot tallies per week (time() / 604800), the last LOOTW_WEEKS weeks only,
-- so the database can give a recent drop rate beside the all-time one
local WEEK, LOOTW_WEEKS = 604800, 5
local STATE = { "recent", "pend", "rpend", "relay", "ahseen" }
local SPOT_NEAR, SPOT_MAX = 15, 40          -- 1.5% of a map = the same spot; spots kept per map
local WORLD_NEAR = 60                       -- yards: a known spawn this close = the same spot
local RECENT = 15 * 60

local floor, abs, min, max = math.floor, math.abs, math.min, math.max
local function now() return time and time() or 0 end
local function secret(v) return issecretvalue and issecretvalue(v) or false end
local function clean(v) if v == nil or secret(v) then return nil end return v end

---------------------------------------------------------------------------
-- Saved data
---------------------------------------------------------------------------
local function D()
  local d = rawget(_G, "DBCollectorData")
  if type(d) ~= "table" then d = {}; DBCollectorData = d end
  if d.v ~= VERSION or not d.id then
    d.v = VERSION
    d.epoch = tonumber(d.epoch) or 1
    -- v4 kept one scan a day in ah[house].days[day] = { t, by, n, rows } - move them to scans[t] (v = 1 rows)
    if type(d.ah) == "table" then
      for _, h in pairs(d.ah) do
        if type(h) == "table" and type(h.days) == "table" then
          h.scans = type(h.scans) == "table" and h.scans or {}
          for _, e in pairs(h.days) do
            if type(e) == "table" and tonumber(e.t) and type(e.rows) == "string" then
              h.scans[tonumber(e.t)] = { by = e.by, v = 1, n = e.n, rows = e.rows }
            end
          end
          h.days = nil
        end
      end
    end
    if type(d.id) ~= "string" then
      local s = ""
      for _ = 1, 12 do local k = math.random(1, 36); s = s .. ("0123456789abcdefghijklmnopqrstuvwxyz"):sub(k, k) end
      d.id = s
    end
  end
  for _, k in ipairs(TABLES) do if type(d[k]) ~= "table" then d[k] = {} end end
  for _, k in ipairs(STATE) do if type(d[k]) ~= "table" then d[k] = {} end end
  return d
end
C.Data = D

function C:Enabled() return D().on ~= false end
function C:SetEnabled(v) D().on = v and true or false end
function C:IsHub() return D().hub ~= false end
-- a "sink" uploads: the sync tool runs on this PC (it stamps DBCollectorSync into Sent.lua on every run)
local function isSink()
  local d = D()
  local s = tonumber(rawget(_G, "DBCollectorSync"))
  if s and s > (d.sink or 0) then d.sink = s end
  return d.sink ~= nil and now() - d.sink < 30 * 86400
end
function C:IsSink() return isSink() end

-- Other recorders. Until they hand over (C:TakeOver), the collector leaves their tables to them so
-- nothing is counted twice: Command Center's Collector (loot, vendors, npcs, quests, items, spots) and
-- Questicus' Record.lua (money, skinning; and the Command Center set when Command Center isn't there).
local function loaded(name)
  if C_AddOns and C_AddOns.IsAddOnLoaded then return C_AddOns.IsAddOnLoaded(name) and true or false end
  return IsAddOnLoaded and IsAddOnLoaded(name) and true or false
end
-- (active: optional function - while it answers false the collector does that job again itself)
function C:TakeOver(who, active) self.takeover[who] = type(active) == "function" and active or true end
local function taken(who)
  local t = C.takeover[who]
  if type(t) == "function" then local ok, v = pcall(t); return ok and v and true or false end
  return t and true or false
end
local function ccRecords()
  return not C.takeover.cc and loaded("CommandCenter") and type(rawget(_G, "CommandCenterCollect")) == "table"
end
local function qRecords()
  local q = rawget(_G, "Questicus")
  return not C.takeover.questicus and type(q) == "table" and type(q.Record) == "table"
end
local function coreOn() return C:Enabled() and not ccRecords() and not qRecords() end
local function extraOn() return C:Enabled() and not qRecords() end
C.CoreOn, C.ExtraOn = coreOn, extraOn

---------------------------------------------------------------------------
-- What ForeverDB already knows
---------------------------------------------------------------------------
local function FDB()
  local f = rawget(_G, "ForeverDB")
  return type(f) == "table" and f or nil
end
local K = {}
C.Known = K

-- Flight times (EyeKneed, EverArrow, any addon that times a flight): only trips ForeverDB has no measured time for,
-- the first time kept. from / to = taxi node ids as in ForeverDB.taxi / spf.TaxiNodes.
function C:Flight(from, to, secs)
  from, to, secs = tonumber(from), tonumber(to), tonumber(secs)
  if not (from and to and secs) or secs < 5 or secs > 1800 or not C:Enabled() then return false end
  local key = ("%d>%d"):format(from, to)
  local f = FDB()
  if f and type(f.ftime) == "table" and f.ftime[key] then return false end
  local d = D()
  d.ftime = d.ftime or {}
  if d.ftime[key] then return false end
  d.ftime[key] = { s = math.floor(secs + 0.5), at = time and time() or 0 }
  return true
end

-- EverArrow's pathing: it hands over its live tables; kept as one state block (DBCollectorData.nav).
-- (hz: where the player stood, and how high, to talk to / loot / use an NPC or object - EverArrow r62, request R-4;
-- dg: what rooms of a dungeon players saw what in, and how rooms join - EverArrow r83, request R-7;
-- froute: farming loops set by hand, EyeKneed r70; ship: when a boat / zeppelin was where in its round, EverArrow r92,
-- request R-12; npcok / npcmiss / nspawn: NPCs seen, not found at their spot, found at a new one, EverArrow r95,
-- request R-14; avoid / pathk / trail stay personal)
local NAV = { "walls", "fpath", "zbord", "zcross", "zcrossDel", "ftime", "floors", "links", "resp", "hz", "dg", "froute", "ship",
  "npcok", "npcmiss", "nspawn" }
function C:Nav(nav)
  if type(nav) ~= "table" or not C:Enabled() then return false end
  local d = D()
  local keep = { v = nav.v or 1, by = nav.by or "EverArrow", ver = nav.ver, at = nav.at or (time and time() or 0) }
  for _, t in ipairs(NAV) do
    if type(nav[t]) == "table" then keep[t] = nav[t] end
  end
  d.nav = keep
  return true
end
---------------------------------------------------------------------------
-- Auction house prices (an economic history per rule set)
---------------------------------------------------------------------------
local AH_DAYS, AH_FULL_DAYS, AH_PER_DAY, AH_APART = 7, 7, 4, 3 * 3600     -- a rolling week
-- one of the realm's game rules (WoW Forever: PvPRuleset / RPRuleset are 0 or 1)
local function gameRule(name)
  if not (C_GameRules and C_GameRules.GetGameRuleAsFloat and Enum and Enum.GameRule and Enum.GameRule[name]) then return nil end
  local ok, v = pcall(C_GameRules.GetGameRuleAsFloat, Enum.GameRule[name])
  if ok and type(v) == "number" and not secret(v) then return v end
end
-- what the game says about the realm's rules (kept with every scan so the database can tell rule sets apart)
function C:AuctionRules()
  local r = {}
  local function try(k, fn, ...)
    if type(fn) ~= "function" then return end
    local ok, v = pcall(fn, ...)
    if ok and v ~= nil and not secret(v) and type(v) ~= "table" then r[k] = v end
  end
  try("realm", GetRealmName)
  try("region", GetCurrentRegion)
  if C_GameRules then
    try("hardcore", C_GameRules.IsHardcoreActive)
    try("mode", C_GameRules.GetActiveGameMode)
    try("modeId", C_GameRules.GetCurrentGameModeRecordID)
    try("selfFound", C_GameRules.IsSelfFoundAllowed)
  end
  if r.modeId == nil then try("modeId", rawget(_G, "GetCurrentGameModeRecordID")) end
  if C_Seasons then try("season", C_Seasons.GetActiveSeason) end
  try("build", function() return (GetBuildInfo()) end)
  r.pvp, r.rp = gameRule("PvPRuleset"), gameRule("RPRuleset")
  local g = UnitGUID and clean(UnitGUID("player"))
  r.realmId = type(g) == "string" and tonumber(g:match("^Player%-(%d+)%-")) or nil
  if r.hardcore == true then r.ruleset = "Hardcore"
  elseif r.pvp ~= nil and r.rp ~= nil then
    r.ruleset = (r.pvp > 0 and r.rp > 0) and "RP-PvP" or r.pvp > 0 and "PvP" or r.rp > 0 and "Roleplay" or "Normal"
  else
    -- backup (as B.O.A.B. found): the Battle.net rich presence "Forever - Roleplay PvP - <zone>" (empty on Normal)
    local ok, info = pcall(function() return C_BattleNet.GetAccountInfoByGUID(UnitGUID("player")) end)
    local rp = ok and type(info) == "table" and info.gameAccountInfo and clean(info.gameAccountInfo.richPresence)
    if type(rp) == "string" and rp ~= "" then
      r.ruleset = rp:find("Roleplay PvP", 1, true) and "RP-PvP" or rp:find("Hardcore", 1, true) and "Hardcore"
        or rp:find("Roleplay", 1, true) and "Roleplay" or rp:find("PvP", 1, true) and "PvP" or nil
    end
  end
  if r.selfFound == true and r.ruleset then r.ruleset = r.ruleset .. "+SF" end
  -- season 0 / none = no season (some realms answer 0, others nothing - both the same economy)
  if r.season and r.season ~= 0 and r.ruleset then r.ruleset = r.ruleset .. "+S" .. tostring(r.season) end
  return r
end
-- the rule set alone (finished auctions from the mail don't say which house): "<ruleset>|<realm>|<realm id>"
function C:RulesKey(rules)
  rules = rules or C:AuctionRules()
  return table.concat({ rules.ruleset or "?", rules.realm or "?", tostring(rules.realmId or "?") }, "|")
end
-- which house: "<ruleset>|<realm>|<realm id>|<side>". side = the auctioneer's (ForeverDB nfac with A and H =
-- Neutral), else yours
function C:AuctionHouseKey(npc)
  local rules = C:AuctionRules()
  local side
  local f = FDB()
  local fac = npc and f and type(f.nfac) == "table" and f.nfac[npc]
  if type(fac) == "string" and fac:find("A", 1, true) and fac:find("H", 1, true) then side = "Neutral" end
  if not side then
    local mine = UnitFactionGroup and clean(UnitFactionGroup("player"))
    side = type(mine) == "string" and mine or "?"
  end
  return C:RulesKey(rules) .. "|" .. side, rules.realm, side, rules
end
local ahHouse, ahLastOwn            -- the house open right now; when the collector last stored its own scan
-- keep a scan: up to AH_PER_DAY a day at least AH_APART apart (a closer one replaces it), the day's newest
-- only after AH_FULL_DAYS, nothing older than AH_DAYS (all of it only while it waits for the sync tool)
local function keepScan(h, t, scan)
  h.scans = type(h.scans) == "table" and h.scans or {}
  local day = floor(t / 86400)
  for k in pairs(h.scans) do
    if floor(k / 86400) == day and abs(k - t) < AH_APART then h.scans[k] = nil end
  end
  h.scans[t] = scan
  local byDay = {}
  for k in pairs(h.scans) do local dd = floor(k / 86400); byDay[dd] = byDay[dd] or {}; table.insert(byDay[dd], k) end
  local today = floor(now() / 86400)
  for dd, list in pairs(byDay) do
    table.sort(list)
    local keep = today - dd >= AH_DAYS and 0 or today - dd >= AH_FULL_DAYS and 1 or AH_PER_DAY
    for i = 1, #list - keep do h.scans[list[i]] = nil end
  end
  h.last = math.max(h.last or 0, t)
end
-- a finished full scan: snap = { key, realm, side, rules, t, by, rows = { { item, min, median, qty, auctions,
-- [mean, max, p25, p75, minbid, bidonly, bidded, sellers, tl] }, ... } } - EyeKneed hands its scans in here
-- (v = 1 rows); the collector's own reading of the same house is richer, so a hand-in within 5 minutes of the
-- collector's own scan of that house is not kept.
function C:Auction(snap)
  if type(snap) ~= "table" or type(snap.rows) ~= "table" or not C:Enabled() then return false end
  local key, realm, side, rules = snap.key, snap.realm, snap.side, snap.rules
  local house = type(snap.house) == "table" and snap.house or ahHouse      -- the house scanned / open right now
  if house then key, realm, side, rules = house[1], house[2], house[3], house[4] end
  if type(key) ~= "string" then return false end
  local t = tonumber(snap.t) or now()
  if snap.by ~= "DBCollector" and ahLastOwn and ahLastOwn[1] == key and abs(t - ahLastOwn[2]) < 300 then return false end
  local rows, v, a, q = {}, 1, 0, 0
  for _, r in ipairs(snap.rows) do
    local id, lo = r[1], tonumber(r[2])
    if (tonumber(id) or (type(id) == "string" and id:match("^%d+%.%-?%d+$"))) and lo and lo > 0 and lo < 1e10 then
      local row = { tostring(id), floor(lo), floor(tonumber(r[3]) or lo), floor(tonumber(r[4]) or 1), floor(tonumber(r[5]) or 1) }
      if r[6] ~= nil then
        v = 2
        for i = 6, 13 do row[i] = floor(tonumber(r[i]) or 0) end
        row[14] = type(r[14]) == "string" and r[14] or "0.0.0.0"
      end
      a, q = a + row[5], q + row[4]
      rows[#rows + 1] = row
    end
  end
  if #rows == 0 then return false end
  table.sort(rows, function(x, y)
    local xi, yi = tonumber((x[1]:match("^%d+"))), tonumber((y[1]:match("^%d+")))
    if xi ~= yi then return xi < yi end
    return x[1] < y[1]
  end)
  local parts = {}
  for i, r in ipairs(rows) do parts[i] = table.concat(r, ":") end
  local d = D()
  local h = d.ah[key]
  if type(h) ~= "table" then h = {}; d.ah[key] = h end
  h.realm, h.side = realm or h.realm, side or h.side
  if type(rules) == "table" then h.rules = rules end
  keepScan(h, t, { by = type(snap.by) == "string" and snap.by or "?", v = v, n = #rows, a = a, q = q, rows = table.concat(parts, ",") })
  if snap.by == "DBCollector" then ahLastOwn = { key, t } end
  return true
end
-- finished auctions from the mailbox (seller: sold, buyer: won) - what really changed hands
local function noteInvoices()
  if not (C:Enabled() and D().ahscan ~= false and GetInboxNumItems and GetInboxInvoiceInfo) then return end
  local ok, n = pcall(GetInboxNumItems)
  if not ok or type(n) ~= "number" or n == 0 then return end
  local d, rk, t0 = D(), C:RulesKey(), now()
  for i = 1, n do
    local okI, kind, name, _, bid, buyout, deposit, cut, _, _, _, count = pcall(GetInboxInvoiceInfo, i)
    if okI and (kind == "seller" or kind == "buyer") and type(name) == "string" and not secret(name) and type(bid) == "number" then
      local days = GetInboxHeaderInfo and select(8, pcall(GetInboxHeaderInfo, i))   -- ok + 7th value = daysLeft
      local sent = type(days) == "number" and floor((t0 - (30 - days) * 86400) / 600) * 600 or floor(t0 / 600) * 600
      local sig = table.concat({ kind, name, bid, count or 1, sent }, "|")
      if not d.ahseen[sig] then
        d.ahseen[sig] = t0
        d.ahsold[rk] = type(d.ahsold[rk]) == "table" and d.ahsold[rk] or {}
        d.ahsold[rk][sig] = { t = sent, at = t0, k = kind, name = name, c = tonumber(count) or 1, p = bid,
          b = tonumber(buyout) or 0, dep = tonumber(deposit) or 0, cut = tonumber(cut) or 0 }
      end
    end
  end
  for sig, at in pairs(d.ahseen) do if t0 - (tonumber(at) or 0) > 31 * 86400 then d.ahseen[sig] = nil end end
  -- finished auctions not yet sent keep a rolling week too
  for _, lst in pairs(d.ahsold) do
    if type(lst) == "table" then
      for sig, e in pairs(lst) do
        if type(e) ~= "table" or t0 - (tonumber(e.at or e.t) or 0) > AH_DAYS * 86400 then lst[sig] = nil end
      end
    end
  end
end
C.NoteInvoices = noteInvoices
function K.npc(id, name, lvl, rank)
  local f = FDB(); local r = f and f.npc and f.npc[id]
  if type(r) ~= "table" or r[1] ~= name then return false end
  if lvl and lvl > 0 and not ((r[3] or 0) <= lvl and lvl <= (r[4] or 0)) then return false end
  if rank and (r[5] or 0) ~= rank then return false end
  return true
end
function K.obj(id, name)
  local f = FDB(); local r = f and f.obj and f.obj[id]
  return type(r) == "table" and r[1] == name
end
function K.item(id, name, quality)
  local f = FDB(); local r = f and f.item and f.item[id]
  return type(r) == "table" and r[1] == name and (quality == nil or r[2] == quality)
end
function K.vend(npc, item, price, stack)
  local f = FDB(); local r = f and f.vp and f.vp[npc] and f.vp[npc][item]
  return type(r) == "table" and r[1] == price and (r[2] or 1) == stack
end
function K.svc(npc, letter)
  local f = FDB(); local s = f and f.nsvc and f.nsvc[npc]
  return type(s) == "string" and s:find(letter, 1, true) ~= nil
end
local function inList(l, v)
  if type(l) ~= "table" then return false end
  for i = 1, #l do if l[i] == v then return true end end
  return false
end
function K.giver(q, who) local f = FDB(); return f and f.qg and inList(f.qg[q], who) or false end
function K.ender(q, who) local f = FDB(); return f and f.qe and inList(f.qe[q], who) or false end
function K.quest(q, title, lvl)
  local f = FDB(); local r = f and f.quest and f.quest[q]
  return type(r) == "table" and (title == nil or r[1] == title) and (lvl == nil or r[2] == lvl)
end
function K.reward(q, item)
  local f = FDB(); return f and f.rew and inList(f.rew[item], q) or false
end
-- a spot: near a known map spot, or (world coordinates) near a known spawn
function K.spot(key, m, x, y, wm, wx, wy)
  local f = FDB()
  if not f then return false end
  local k = key:gsub(":", "")
  local pts = f.spm and f.spm[k] and f.spm[k][m]
  if type(pts) == "table" then
    for j = 1, #pts - 1, 2 do
      if abs(pts[j] - x) <= SPOT_NEAR and abs(pts[j + 1] - y) <= SPOT_NEAR then return true end
    end
  end
  local groups = wx and f.spw and f.spw[k]
  if type(groups) == "table" then
    for _, g in ipairs(groups) do
      if type(g) == "table" and g[1] == wm then
        for j = 2, #g - 1, 2 do
          if abs(g[j] - wx) <= WORLD_NEAR and abs(g[j + 1] - wy) <= WORLD_NEAR then return true end
        end
      end
    end
  end
  return false
end

---------------------------------------------------------------------------
-- Changed entries wait in pend until a hub confirms them (in-game sharing)
---------------------------------------------------------------------------
local seq = 0
local function mark(kind, key)
  local d = D()
  if isSink() then return end                 -- this PC uploads itself: nothing to pass on in game
  seq = seq + 1
  d.pend[kind .. "|" .. tostring(key)] = seq
end

---------------------------------------------------------------------------
-- Helpers
---------------------------------------------------------------------------
local function parseGUID(guid)
  guid = clean(guid)
  if type(guid) ~= "string" then return nil end
  local typ, _, _, _, _, id = strsplit("-", guid)
  if typ == "Creature" or typ == "Vehicle" then return "c", tonumber(id) end
  if typ == "GameObject" then return "o", tonumber(id) end
  if typ == "Item" then return "i", nil end
end
C.ParseGUID = parseGUID

local function here()
  if not (C_Map and C_Map.GetBestMapForUnit) then return nil end
  local ok, m = pcall(C_Map.GetBestMapForUnit, "player")
  m = ok and clean(m) or nil
  if not m then return nil end
  local ok2, pos = pcall(C_Map.GetPlayerMapPosition, m, "player")
  if not ok2 or not pos or not pos.GetXY then return m end
  local x, y = pos:GetXY()
  if secret(x) or not x or not y or (x <= 0 and y <= 0) then return m end
  return m, floor(x * 1000 + 0.5), floor(y * 1000 + 0.5)
end
local function world()
  if not UnitPosition then return nil end
  local ok, y, x, _, inst = pcall(UnitPosition, "player")
  if not ok or not x or secret(x) or secret(inst) then return nil end
  return inst, x, y
end

local function noteSpot(kind, id)
  if not id then return end
  local m, x, y = here()
  if not (m and x) then return end
  local key = kind .. ":" .. id
  local d = D()
  local list = d.sp[key] and d.sp[key][m]
  if list then
    for k = 1, #list - 1, 2 do
      if abs(list[k] - x) <= SPOT_NEAR and abs(list[k + 1] - y) <= SPOT_NEAR then return end
    end
    if #list >= SPOT_MAX * 2 then return end
  end
  local wm, wx, wy = world()
  if K.spot(key, m, x, y, wm, wx, wy) then return end
  d.sp[key] = d.sp[key] or {}
  list = d.sp[key][m] or {}
  d.sp[key][m] = list
  list[#list + 1] = x; list[#list + 1] = y
  mark("s", key .. "|" .. m)
end

local function noteItem(link)
  link = clean(link)
  if type(link) ~= "string" then return nil end
  local id = tonumber(link:match("item:(%d+)"))
  if not id then return nil end
  if not coreOn() then return id end
  local name = link:match("%[(.-)%]")
  if not name or name == "" then return id end
  local q
  if C_Item and C_Item.GetItemQualityByID then
    local ok, v = pcall(C_Item.GetItemQualityByID, id)
    if ok then q = clean(v) end
  end
  if K.item(id, name, q) then return id end
  local d = D()
  local e = d.item[id]
  if not e or e[1] ~= name or (q and e[2] ~= q) then
    d.item[id] = { name, q or (e and e[2]) }
    mark("i", id)
  end
  return id
end

local CLS = { worldboss = 3, rareelite = 2, elite = 1, rare = 4, normal = 0, trivial = 0, minus = 0 }
local function noteUnit(unit)
  if not UnitExists(unit) or UnitIsPlayer(unit) then return nil end
  local kind, id = parseGUID(UnitGUID(unit))
  if kind ~= "c" or not id then return nil end
  if not coreOn() then return id end
  local name, lvl = clean(UnitName(unit)), clean(UnitLevel(unit))
  if not name or name == "" or name == UNKNOWNOBJECT then return id end
  local c = clean(UnitClassification(unit))
  local rank = c and CLS[c] or nil
  if K.npc(id, name, lvl, rank) then return id end
  local d = D()
  local e = d.npc[id] or {}
  local before = table.concat({ tostring(e[1]), tostring(e[2]), tostring(e[3]), tostring(e[4]) }, "/")
  e[1] = name
  if lvl and lvl > 0 then
    e[2] = (e[2] and e[2] > 0 and min(e[2], lvl)) or lvl
    e[3] = (e[3] and max(e[3], lvl)) or lvl
  elseif lvl == -1 then e[2], e[3] = e[2] or -1, e[3] or -1 end
  if rank then e[4] = rank end
  local r = clean(UnitReaction(unit, "player")); if r then e[5] = r end
  d.npc[id] = e
  if before ~= table.concat({ tostring(e[1]), tostring(e[2]), tostring(e[3]), tostring(e[4]) }, "/") then mark("n", id) end
  return id
end

local function noteSvc(unit, letter)
  if not C:Enabled() or not UnitExists(unit) or UnitIsPlayer(unit) then return end
  local kind, id = parseGUID(UnitGUID(unit))
  if kind ~= "c" or not id or K.svc(id, letter) then return end
  local d = D()
  local s = d.svc[id] or ""
  if s:find(letter, 1, true) then return end
  d.svc[id] = s .. letter
  mark("x", id)
end

-- the same corpse / chest is only counted once (also across a /reload)
local function seen(guid)
  local d = D()
  local t = now()
  if d.recent[guid] and t - d.recent[guid] < RECENT then return true end
  d.recent[guid] = t
  return false
end
local function pruneRecent()
  local d = D(); local t = now()
  for g, at in pairs(d.recent) do if t - at >= RECENT then d.recent[g] = nil end end
end

---------------------------------------------------------------------------
-- Loot (kill loot, skinning, money)
---------------------------------------------------------------------------
local GATHER = { Skinning = "skin", ["Herb Gathering"] = "herb", Mining = "mine", Disenchant = "dis", Fishing = "fish" }
local lastSpell, lastSpellAt = nil, 0
-- disenchanting: the item clicked while Disenchant waits for a target, then the cast, then its loot window
local DE_SPELL = 13262
local deTarget, deTargetAt, deItem, deItemAt = nil, 0, nil, 0
local function onCast(unit, _, spellID)
  if unit ~= "player" or not spellID or secret(spellID) then return end
  local nm = (C_Spell and C_Spell.GetSpellName and C_Spell.GetSpellName(spellID)) or (GetSpellInfo and GetSpellInfo(spellID))
  if nm and GATHER[nm] then lastSpell, lastSpellAt = GATHER[nm], GetTime() end
  if spellID == DE_SPELL or (nm and GATHER[nm] == "dis") then
    lastSpell, lastSpellAt = "dis", GetTime()
    if deTarget and GetTime() - deTargetAt < 15 then deItem, deItemAt = deTarget, GetTime() end
    deTarget = nil
  end
end
local lastContainer, lastContainerAt = nil, 0
if C_Container and C_Container.UseContainerItem and hooksecurefunc then
  hooksecurefunc(C_Container, "UseContainerItem", function(bag, slot)
    if rawget(_G, "DBCollector") ~= C then return end
    local ok, i = pcall(C_Container.GetContainerItemInfo, bag, slot)
    if ok and type(i) == "table" and clean(i.itemID) and SpellIsTargeting and SpellIsTargeting() then
      deTarget, deTargetAt = i.itemID, GetTime()          -- a spell waiting for an item: Disenchant if it's cast next
      if i.hyperlink then noteItem(i.hyperlink) end
    end
    if ok and type(i) == "table" and clean(i.hasLoot) and clean(i.itemID) then
      lastContainer, lastContainerAt = i.itemID, GetTime()
      if i.hyperlink then noteItem(i.hyperlink) end
    end
  end)
end

local function moneyOf(slot)
  local ok, _, txt = pcall(GetLootSlotInfo, slot)
  txt = ok and clean(txt) or nil
  if type(txt) ~= "string" then return nil end
  local function n(word) return tonumber(txt:match("(%d+)%s*" .. word)) or 0 end
  local g = n("Gold") * 10000 + n("Silver") * 100 + n("Copper")
  return g > 0 and g or nil
end

local function onLoot()
  local core, extra = coreOn(), extraOn()
  if not (core or extra) or not GetNumLootItems then return end
  local n = GetNumLootItems() or 0
  if n == 0 or (IsFishingLoot and IsFishingLoot()) then return end
  local spell = (GetTime() - lastSpellAt < 4) and lastSpell or nil
  lastSpell = nil      -- (audit 2026-12-13) one gather cast = one loot window, not every corpse looted in the next 4 s
  local guids, copper, items, amounts = {}, {}, {}, {}
  for slot = 1, n do
    local id = noteItem(GetLootSlotLink and GetLootSlotLink(slot))
    local typ = GetLootSlotType and GetLootSlotType(slot)
    local src = GetLootSourceInfo and { pcall(GetLootSourceInfo, slot) } or { false }
    if src[1] then
      for k = 2, #src, 2 do
        local guid, qty = clean(src[k]), clean(src[k + 1])
        if type(guid) == "string" then
          guids[guid] = true
          if typ == 2 or (LOOT_SLOT_MONEY and typ == LOOT_SLOT_MONEY) then
            copper[guid] = (copper[guid] or 0) + (moneyOf(slot) or 0)
          elseif id then
            items[guid] = items[guid] or {}
            items[guid][id] = (items[guid][id] or 0) + 1
            amounts[guid] = amounts[guid] or {}
            amounts[guid][id] = (amounts[guid][id] or 0) + (tonumber(qty) or 1)
          end
        end
      end
    end
  end
  local d = D()
  for guid in pairs(guids) do
    local kind, sid = parseGUID(guid)
    local once = guid .. (spell or "")
    local disenchanted = false
    if kind == "i" then
      if spell == "dis" and deItem and GetTime() - deItemAt < 8 then
        sid, disenchanted, deItem = deItem, true, nil
      else
        sid = (lastContainer and GetTime() - lastContainerAt < 5) and lastContainer or nil
      end
      once = guid .. tostring(GetTime())
    end
    if kind and sid and not seen(once) then
      if disenchanted then
        if core then
          local e = d.de[sid] or { n = 0, i = {}, q = {} }
          e.q = e.q or {}
          e.n = e.n + 1
          for it, c in pairs(items[guid] or {}) do e.i[it] = (e.i[it] or 0) + c end
          for it, c in pairs(amounts[guid] or {}) do e.q[it] = (e.q[it] or 0) + c end
          d.de[sid] = e
          mark("d", sid)
        end
      elseif kind == "c" and spell == "skin" then
        if extra then
          local e = d.skinl[sid] or { n = 0, i = {} }
          e.n = e.n + 1
          for it, c in pairs(items[guid] or {}) do e.i[it] = (e.i[it] or 0) + c end
          d.skinl[sid] = e
          mark("k", sid)
        end
      elseif kind == "c" and spell then
        -- mining / herbing a corpse: not kill loot, and not a table the database has yet
      else
        if kind == "c" and extra then
          local g = d.gold[sid] or { n = 0, c = 0 }
          g.n = g.n + 1
          local cp = copper[guid]
          if cp and cp > 0 then
            g.c = g.c + cp
            g.lo = g.lo and min(g.lo, cp) or cp
            g.hi = g.hi and max(g.hi, cp) or cp
          end
          d.gold[sid] = g
          mark("g", sid)
        end
        if core then
          local key = kind .. ":" .. sid
          local e = d.loot[key] or { n = 0, i = {} }
          e.n = e.n + 1
          for it, c in pairs(items[guid] or {}) do e.i[it] = (e.i[it] or 0) + c end
          d.loot[key] = e
          mark("l", key)
          local wk = floor(now() / WEEK)
          d.lootw[wk] = d.lootw[wk] or {}
          local w = d.lootw[wk][key] or { n = 0, i = {} }
          w.n = w.n + 1
          for it, c in pairs(items[guid] or {}) do w.i[it] = (w.i[it] or 0) + c end
          d.lootw[wk][key] = w
          if kind ~= "i" then noteSpot(kind, sid) end
          if kind == "o" then
            local name = GameTooltipTextLeft1 and GameTooltip and GameTooltip:IsShown() and clean(GameTooltipTextLeft1:GetText())
            if name and name ~= "" and not K.obj(sid, name) and not (d.obj[sid] and d.obj[sid][1] == name) then
              d.obj[sid] = { name }
              mark("o", sid)
            end
          end
        end
      end
    end
  end
end

---------------------------------------------------------------------------
-- Dungeon / raid runs and XP per kill (v6) - for Crawler Compendium and any addon that wants run statistics
---------------------------------------------------------------------------
local RUN_GAP = 15 * 60          -- out of the instance this long = the run is over
local function instanceNow()
  if not (IsInInstance and GetInstanceInfo) then return nil end
  local inside, typ = IsInInstance()
  if not clean(inside) or (typ ~= "party" and typ ~= "raid") then return nil end
  local name, _, diff, _, _, _, _, mapId = GetInstanceInfo()
  mapId = tonumber(clean(mapId))
  if not mapId then return nil end
  return { m = mapId, n = clean(name), d = tonumber(clean(diff)) or 0 }
end
local function myLevel() return tonumber(clean(UnitLevel and UnitLevel("player"))) or 0 end
local function groupSize()
  local n = GetNumGroupMembers and tonumber(clean(GetNumGroupMembers())) or 0
  return n > 0 and n or 1
end
local function runFinish(r)
  local d = D()
  d.runCur = nil
  if type(r) ~= "table" or not r.t0 then return end
  if r.inAt then r.act = (r.act or 0) + max(0, (r.t1 or now()) - r.inAt); r.inAt = nil end
  r.out = nil
  if (r.act or 0) < 60 or ((r.k or 0) == 0 and not next(r.b or {})) then return end   -- walked in and out
  d.drun[("%d-%d"):format(r.t0, r.m)] = r
end
-- called on entering the world / changing zone and once a minute: start, continue or end the run
local function runTick()
  if not C:Enabled() then return end
  local d = D()
  local r, inst, t = d.runCur, instanceNow(), now()
  if r and (not inst or inst.m ~= r.m) then
    if r.inAt then r.act = (r.act or 0) + max(0, t - r.inAt); r.inAt, r.out = nil, t end
    if inst or t - (r.out or t) >= RUN_GAP then runFinish(r); r = nil end
  end
  if inst then
    if not r then
      r = { m = inst.m, n = inst.n, d = inst.d, t0 = t, act = 0, lv0 = myLevel(), g = groupSize(), k = 0, xp = 0, rb = 0,
            cp = 0, it = {}, b = {}, rk = C.RulesKey and select(2, pcall(C.RulesKey, C)) or nil }
      if type(r.rk) ~= "string" then r.rk = nil end
      d.runCur = r
    end
    if not r.inAt then r.inAt, r.out = t, nil end
    r.t1, r.lv1 = t, myLevel()
    r.g = max(r.g or 1, groupSize())
  end
end
C.RunTick = runTick
-- for addons: the run you're in (or nil), and every recorded run not yet sent
function C:CurrentRun() local r = D().runCur; return type(r) == "table" and r or nil end
function C:Runs() return D().drun end

-- who died: names of creatures you've seen lately (target, mouseover, name plates) -> creature id
local seenName = {}
local function noteName(unit)
  if not (UnitExists and UnitExists(unit)) or UnitIsPlayer(unit) then return end
  local kind, id = parseGUID(UnitGUID(unit))
  local name = clean(UnitName(unit))
  if kind == "c" and id and type(name) == "string" and name ~= "" then seenName[name] = { id, GetTime() } end
end
C.NoteName = noteName
local function npcByName(name)
  local e = seenName[name]
  if e and GetTime() - e[2] < 600 then return e[1] end
end
-- "X dies, you gain N experience. (+M exp Rested bonus)" - pattern from the client's own (localized) text
local xpPat
local function xpPattern()
  if xpPat ~= nil then return xpPat end
  local f = rawget(_G, "COMBATLOG_XPGAIN_FIRSTPERSON")
  if type(f) ~= "string" then xpPat = false return false end
  local p = f:gsub("([%(%)%.%%%+%-%*%?%[%]%^%$])", "%%%1"):gsub("%%%%s", "(.+)"):gsub("%%%%d", "(%%d+)")
  xpPat = "^" .. p
  return xpPat
end
local restedBefore = 0
local function onXP(text)
  if not C:Enabled() or type(text) ~= "string" or secret(text) then return end
  local pat = xpPattern()
  local name, xp
  if pat then name, xp = text:match(pat) end
  if not name then name, xp = text:match("^(.+) dies, you gain (%d+) experience") end
  xp = tonumber(xp)
  if not name or not xp or xp <= 0 then return end
  local bonus = tonumber(text:match("%(%+(%d+)")) or 0
  local rested = 0
  local pool = max(restedBefore, tonumber(clean(GetXPExhaustion and GetXPExhaustion())) or 0)
  if bonus > 0 and pool > 0 and not text:lower():find("group", 1, true) then rested = bonus end
  local d, lvl, g = D(), myLevel(), groupSize()
  local id = npcByName(name)
  if id and lvl > 0 then
    local e = d.kxp[id] or {}
    local key = lvl .. ":" .. g
    local o = e[key] or { n = 0, s = 0 }
    o.n, o.s = o.n + 1, o.s + xp
    if rested > 0 then o.r = (o.r or 0) + rested end
    e[key] = o
    d.kxp[id] = e
  end
  local r = d.runCur
  if r and r.inAt then r.k, r.xp, r.rb = (r.k or 0) + 1, (r.xp or 0) + xp, (r.rb or 0) + rested end
end
local function onBoss(id, name, success)
  if not C:Enabled() then return end
  local r = D().runCur
  if not (r and r.inAt) then return end
  if success ~= nil and success ~= 1 and success ~= true then return end
  local key = tonumber(clean(id)) or (clean(name) and "n:" .. clean(name))
  if not key then return end
  r.b = r.b or {}
  if not r.b[key] then r.b[key] = now() - r.t0 end
  r.last = key
end
local function onQuestDone(quest, xp, money)
  local r = D().runCur
  if not (C:Enabled() and r and r.inAt) then return end
  r.qxp, r.qc = (r.qxp or 0) + (tonumber(clean(xp)) or 0), (r.qc or 0) + (tonumber(clean(money)) or 0)
  r.q = r.q or {}
  local q = tonumber(clean(quest))
  if q then r.q[#r.q + 1] = q end
end
-- what you looted inside (corpses and chests): coin and items, each loot window once
local runSeen = {}
local function runLoot()
  local r = D().runCur
  if not (C:Enabled() and r and r.inAt and GetNumLootItems) then return end
  if IsFishingLoot and IsFishingLoot() then return end
  for slot = 1, GetNumLootItems() or 0 do
    local srcs = GetLootSourceInfo and { GetLootSourceInfo(slot) } or {}
    local guid = clean(srcs[1]) or ("slot" .. slot .. "@" .. tostring(GetTime()))
    local key = guid .. "#" .. slot
    if not runSeen[key] then
      runSeen[key] = GetTime()
      local typ = GetLootSlotType and GetLootSlotType(slot)
      if typ == 2 or (LOOT_SLOT_MONEY and typ == LOOT_SLOT_MONEY) then
        r.cp = (r.cp or 0) + (moneyOf(slot) or 0)
      else
        local link = GetLootSlotLink and clean(GetLootSlotLink(slot))
        local id = type(link) == "string" and tonumber(link:match("item:(%d+)"))
        if id then
          local _, _, qty = GetLootSlotInfo(slot)
          r.it = r.it or {}
          r.it[id] = (r.it[id] or 0) + (tonumber(clean(qty)) or 1)
        end
      end
    end
  end
end
C.RunLoot = runLoot

---------------------------------------------------------------------------
-- Vendors and other services
---------------------------------------------------------------------------
local function merchantItem(i)
  if C_MerchantFrame and C_MerchantFrame.GetItemInfo then
    local ok, t = pcall(C_MerchantFrame.GetItemInfo, i)
    if ok and type(t) == "table" then return t.price, t.stackCount, t.numAvailable end
  end
  if GetMerchantItemInfo then
    local _, _, price, stack, avail = GetMerchantItemInfo(i)
    return price, stack, avail
  end
end
local function onMerchant()
  if not C:Enabled() then return end
  noteSvc("npc", "v")
  if CanMerchantRepair and clean(CanMerchantRepair()) then noteSvc("npc", "r") end
  if not coreOn() then return end
  local id = noteUnit("npc")
  if not id then return end
  noteSpot("c", id)
  local d = D()
  local changed = false
  local list = d.vend[id] or {}
  for i = 1, (GetMerchantNumItems and GetMerchantNumItems() or 0) do
    local item = noteItem(GetMerchantItemLink and GetMerchantItemLink(i))
    if item then
      local price, stack, avail = merchantItem(i)
      price, stack, avail = clean(price) or 0, clean(stack) or 1, clean(avail) or -1
      local lim = avail > 0 and avail or nil
      local cur = list[item]
      local same = type(cur) == "table" and cur[1] == price and cur[2] == stack
      if not same and not (lim == nil and K.vend(id, item, price, stack)) then
        list[item] = { price, stack, lim }
        changed = true
      end
    end
  end
  if changed then list.t = now(); d.vend[id] = list; mark("v", id) end
end

---------------------------------------------------------------------------
-- Quests
---------------------------------------------------------------------------
local function questNPC()
  for _, u in ipairs({ "questnpc", "npc" }) do
    if UnitExists(u) then
      local kind, id = parseGUID(UnitGUID(u))
      if kind == "c" then noteUnit(u) end
      if kind and id and kind ~= "i" then return kind .. id, kind, id end
    end
  end
end
local function addTo(e, field, v)
  local l = e[field] or {}
  for _, x in ipairs(l) do if x == v then return false end end
  l[#l + 1] = v
  e[field] = l
  return true
end
local function onQuest(ending)
  if not coreOn() then return end
  local qid = clean(GetQuestID and GetQuestID())
  if not qid or qid == 0 then return end
  local d = D()
  local e = d.qst[qid] or {}
  local changed = false
  local title = clean(GetTitleText and GetTitleText())
  if title and title ~= "" and e.n ~= title and not K.quest(qid, title) then e.n = title; changed = true end
  local who, kind, id = questNPC()
  if who then
    noteSpot(kind, id)
    if ending then
      if not K.ender(qid, who) and addTo(e, "e", who) then changed = true end
    elseif not K.giver(qid, who) and addTo(e, "g", who) then changed = true end
  end
  if ending then
    for i = 1, (GetNumQuestRewards and GetNumQuestRewards() or 0) do
      local it = noteItem(GetQuestItemLink("reward", i))
      if it and not K.reward(qid, it) and addTo(e, "r", it) then changed = true end
    end
    for i = 1, (GetNumQuestChoices and GetNumQuestChoices() or 0) do
      local it = noteItem(GetQuestItemLink("choice", i))
      if it and not K.reward(qid, it) and addTo(e, "c", it) then changed = true end
    end
  else
    local lvl = C_QuestLog and C_QuestLog.GetQuestDifficultyLevel and clean(C_QuestLog.GetQuestDifficultyLevel(qid))
    if lvl and lvl > 0 and e.lv ~= lvl and not K.quest(qid, nil, lvl) then e.lv = lvl; changed = true end
  end
  if changed then d.qst[qid] = e; mark("q", qid) end
end

---------------------------------------------------------------------------
-- In-game sharing: everyone shares with everyone
--   * Every collector is a hub by default: it says "I'm here" in guild / group, takes what other collectors
--     found and carries it. A collector whose PC runs the sync tool is a "sink": it uploads, so what reaches
--     it reaches ForeverDB.
--   * Everyone else whispers its own new findings to every collector it meets, and what it carries for
--     others to every sink. Its own findings stay queued until a sink confirms them.
--   * Findings travel under the collector's random id (DBCollectorData.id), never a name. Counts are whole
--     tallies ("looted 8 times so far"), so the same finding arriving twice, by two routes or through
--     three players, is still counted once by the build.
---------------------------------------------------------------------------
local PREFIX = "DBCollector"
local HELLO_EVERY, PEER_FRESH, GAP, PER_SESSION = 600, 900, 0.5, 400
-- (audit 2026-12-13) caps on what others' findings can take in saved data: collectors per carrier / uploader,
-- rows under one collector id (the biggest real batch had ~1,200 rows), rows for every relayed collector together
local MAX_ORIGINS, MAX_ORIGINS_SINK = 200, 1000
local MAX_ROWS_ORIGIN = 3000
local MAX_RELAY_ROWS = 200000
local RELAY_DAYS = 30                 -- a relayed collector not heard from for this long is dropped
local R = {}
C.Relay = R

local function hash(s)
  local h = 5381
  for i = 1, #s do h = (h * 33 + s:byte(i)) % 4294967296 end
  local out, chars = "", "0123456789abcdefghijklmnopqrstuvwxyz"
  for _ = 1, 7 do local k = h % 36; out = out .. chars:sub(k + 1, k + 1); h = floor(h / 36) end
  return out
end
R.Hash = hash

local function canSend()
  if not (C_ChatInfo and C_ChatInfo.SendAddonMessage) then return false end
  if InCombatLockdown and InCombatLockdown() then return false end
  if C_ChatInfo.InChatMessagingLockdown then
    local ok, locked = pcall(C_ChatInfo.InChatMessagingLockdown)
    if ok and locked then return false end
  end
  return true
end
local queue, sentN = {}, 0
local peers = {}                 -- [name] = { at = last heard, sink = uploads }
local told = {}                  -- [name] = { [entry] = seq }   what each collector was sent this session
local pending = {}               -- [name .. "/" .. id] = { "o" own / "r" carried, entry key, seq }
local lastTo, lastWhisper = nil, 0
local function push(text, channel, target)
  if #queue < 800 then queue[#queue + 1] = { text, channel, target } end
end
local function sendOne()
  if #queue == 0 or not canSend() then return false end
  local m = table.remove(queue, 1)
  if m[2] == "WHISPER" then
    if not peers[m[3]] then return true end           -- (went offline meanwhile)
    lastTo, lastWhisper = m[3], GetTime()
  end
  pcall(C_ChatInfo.SendAddonMessage, PREFIX, m[1], m[2], m[3])
  return true
end
R.SendOne = sendOne
-- (audit 2026-12-13) a guild member or a member of our group / raid, by the game's own lists (not by what we
-- happened to hear): only they may whisper findings to us, and only they get ours
local roster, rosterShort, rosterAt = {}, {}, -1
local function short(name) return (tostring(name or ""):match("^([^%-]+)")) end
local function realmOf(name) return (tostring(name or ""):match("^[^%-]+%-(.+)$")) end
local function myRealm()
  local ok, r = pcall(function() return GetNormalizedRealmName and GetNormalizedRealmName() end)
  r = ok and clean(r)
  return type(r) == "string" and r or ""
end
local function readRoster()
  roster, rosterShort, rosterAt = {}, {}, GetTime()
  if not (IsInGuild and IsInGuild() and GetNumGuildMembers and GetGuildRosterInfo) then return end
  local n = tonumber(clean(GetNumGuildMembers())) or 0
  for i = 1, math.min(n, 2000) do
    local name = clean(GetGuildRosterInfo(i))
    if type(name) == "string" and name ~= "" then
      roster[name] = true
      if not realmOf(name) then rosterShort[name] = true end
    end
  end
end
R.ReadRoster = readRoster
-- a bare name stands for "on my realm": it only matches a sender from my realm (or when the game won't say the realm)
local function sameRealm(sender)
  local r, mine = realmOf(sender), myRealm()
  return not r or mine == "" or r:gsub("[%s%-]", "") == mine:gsub("[%s%-]", "")
end
local function member(sender)
  local s = short(sender)
  if not s then return false end
  local names = { sender }
  if s ~= sender and sameRealm(sender) then names[2] = s end
  for _, who in ipairs(names) do
    for _, f in pairs({ raid = UnitInRaid, party = UnitInParty }) do      -- (pairs: either may be missing)
      if type(f) == "function" then
        local ok, v = pcall(f, who)
        v = ok and clean(v)
        if v and v ~= 0 then return true end
      end
    end
  end
  -- (read again when it was empty - the guild list arrives a moment after login - or older than 5 minutes)
  if rosterAt < 0 or not next(roster) or GetTime() - rosterAt > 300 then readRoster() end
  if roster[sender] then return true end
  return rosterShort[s] and sameRealm(sender) or false
end
R.Member = member
local function dropPeer(name)
  peers[name], told[name] = nil, nil
  for k in pairs(pending) do if k:sub(1, #name + 1) == name .. "/" then pending[k] = nil end end
end
local function text(s)          -- a name safe to put in a message / keep from one
  s = tostring(s or ""):gsub("[%c|;]", " ")
  return s:sub(1, 80)
end

-- an entry as message bodies (every body stands on its own; with the id and origin in front a message
-- stays under the game's 255 bytes)
local BODY = 215
local function chunks(head, parts)
  local out, line = {}, ""
  for _, p in ipairs(parts) do
    if #head + #line + #p + 1 > BODY and line ~= "" then out[#out + 1] = head .. line; line = "" end
    line = line == "" and p or (line .. "," .. p)
  end
  out[#out + 1] = head .. line
  return out
end
local function encode(pk, d)
  d = d or D()
  local kind, key, sub = pk:match("^(%a)|([^|]+)|?(.*)$")
  if not kind then return nil end
  local nkey = tonumber(key)
  local function tb(name) return type(d[name]) == "table" and d[name] or {} end
  if kind == "l" or kind == "k" or kind == "d" then
    local e = kind == "l" and tb("loot")[key] or kind == "k" and tb("skinl")[nkey] or kind == "d" and tb("de")[nkey] or nil
    if type(e) ~= "table" then return nil end
    local parts = {}
    for it, c in pairs(e.i or {}) do
      parts[#parts + 1] = kind == "d" and (it .. ":" .. c .. ":" .. ((e.q or {})[it] or c)) or (it .. ":" .. c)
    end
    return chunks(("%s|%s|%d|"):format(kind, key, e.n or 0), parts)
  elseif kind == "g" then
    local e = tb("gold")[nkey]
    if type(e) ~= "table" then return nil end
    return { ("g|%d|%d|%d|%d|%d"):format(nkey, e.n or 0, e.c or 0, e.lo or 0, e.hi or 0) }
  elseif kind == "v" then
    local e = tb("vend")[nkey]
    if type(e) ~= "table" then return nil end
    local parts = {}
    for it, r in pairs(e) do
      if type(r) == "table" then parts[#parts + 1] = ("%d:%d:%d:%d"):format(it, r[1] or 0, r[2] or 1, r[3] or 0) end
    end
    return chunks(("v|%d|"):format(nkey), parts)
  elseif kind == "x" then
    return tb("svc")[nkey] and { ("x|%d|%s"):format(nkey, tb("svc")[nkey]) } or nil
  elseif kind == "n" then
    local e = tb("npc")[nkey]
    if type(e) ~= "table" or not e[1] then return nil end
    return { ("n|%d|%d|%d|%d|%d|%s"):format(nkey, e[2] or 0, e[3] or 0, e[4] or -1, e[5] or 0, text(e[1])) }
  elseif kind == "o" then
    local e = tb("obj")[nkey]
    return type(e) == "table" and e[1] and { ("o|%d|%s"):format(nkey, text(e[1])) } or nil
  elseif kind == "i" then
    local e = tb("item")[nkey]
    return type(e) == "table" and e[1] and { ("i|%d|%d|%s"):format(nkey, e[2] or -1, text(e[1])) } or nil
  elseif kind == "s" then
    local m = tonumber(sub)
    local l = m and tb("sp")[key] and tb("sp")[key][m]
    if type(l) ~= "table" then return nil end
    local parts = {}
    for j = 1, #l - 1, 2 do parts[#parts + 1] = l[j] .. ":" .. l[j + 1] end
    return chunks(("s|%s|%d|"):format(key, m), parts)
  elseif kind == "q" then
    local e = tb("qst")[nkey]
    if type(e) ~= "table" then return nil end
    local function j(l) return table.concat(type(l) == "table" and l or {}, ",") end
    local s = ("q|%d|%d|%s|%s|%s|%s|%s"):format(nkey, e.lv or 0, j(e.g), j(e.e), j(e.r), j(e.c), text(e.n))
    return #s <= BODY and { s } or nil
  end
end
R.Encode = encode

-- send a collector what it hasn't had from us this session
function R.SendTo(name)
  local d = D()
  local p = peers[name]
  if not C:Enabled() or not p or now() - p.at > PEER_FRESH or isSink() then return 0 end
  told[name] = told[name] or {}
  local t, n = told[name], 0
  local function send(tag, origin, entry, pk, s, src)
    if sentN >= PER_SESSION or t[tag .. entry] == s then return true end
    local bodies = encode(pk, src)
    if not bodies then return false end
    local id = tag .. hash(entry)
    pending[name .. "/" .. id] = { tag, entry, s, GetTime() }
    t[tag .. entry] = s
    for i, b in ipairs(bodies) do
      push((i == #bodies and id or "-") .. ";" .. origin .. ";" .. b, "WHISPER", name)
      sentN, n = sentN + 1, n + 1
    end
    return true
  end
  for pk, s in pairs(d.pend) do
    if not send("o", d.id, pk, pk, s, d) then d.pend[pk] = nil end
  end
  if p.sink then                               -- what we carry for others: only to someone who uploads
    for rk, s in pairs(d.rpend) do
      local origin, pk = rk:match("^(%w+)|(.+)$")
      local src = origin and d.relay[origin]
      if not src or not send("r", origin, rk, pk, s, src) then d.rpend[rk] = nil end
    end
  end
  return n
end

-- keep what another collector found, under its id
local function num(s, lo, hi)
  local v = tonumber(s)
  if not v or v ~= floor(v) or v < (lo or 0) or v > (hi or 2000000000) then return nil end
  return v
end
local function store(origin, body)
  local d = D()
  local r = d.relay[origin]
  if not r then
    local n = 0
    for _ in pairs(d.relay) do n = n + 1 end
    if n >= (isSink() and MAX_ORIGINS_SINK or MAX_ORIGINS) then return false end
    if not isSink() and (R.rows or 0) >= MAX_RELAY_ROWS then return false end
    r = {}
    d.relay[origin] = r
  end
  -- (audit 2026-12-13) a cap per origin: a flood under one made-up id can't grow SavedVariables without end
  r.c = (r.c or 0) + 1
  if not r.k or r.c >= 100 then
    local k = 0
    for name, t in pairs(r) do if type(t) == "table" then for _ in pairs(t) do k = k + 1 end end end
    R.rows = math.max(0, (R.rows or 0) - (r.k or 0) + k)
    r.k, r.c = k, 0
  end
  -- (an uploader keeps what it carries until its batch is cleared, which is off by default in the app: the row caps
  -- would stall a guildmate's findings for a month there, so it only has the collector cap; independent review 2)
  if not isSink() and (r.k >= MAX_ROWS_ORIGIN or (R.rows or 0) >= MAX_RELAY_ROWS) then return false end
  r.t = now()
  local kind, rest = body:match("^(%a)|(.*)$")
  local function tbl(name) r[name] = r[name] or {}; return r[name] end
  local pk
  if kind == "l" or kind == "k" or kind == "d" then
    local key, n, list = rest:match("^([%w:]+)|(%d+)|([%d:,]*)$")
    n = num(n, 0, 1000000)
    if not key or not n then return false end
    local e
    if kind == "l" then
      if not key:match("^[coi]:%d+$") then return false end
      e = tbl("loot")[key] or { n = 0, i = {} }; r.loot[key] = e
    elseif kind == "k" then
      key = num(key, 1); if not key then return false end
      e = tbl("skinl")[key] or { n = 0, i = {} }; r.skinl[key] = e
    else
      key = num(key, 1); if not key then return false end
      e = tbl("de")[key] or { n = 0, i = {}, q = {} }; r.de[key] = e
    end
    e.n = max(e.n, n)                              -- whole tallies: they only ever grow
    for part in list:gmatch("[^,]+") do
      local it, c, q = part:match("^(%d+):(%d+):?(%d*)$")
      it, c, q = num(it, 1), num(c, 0, 10000000), num(q, 0, 10000000)
      if it and c then
        e.i[it] = max(e.i[it] or 0, c)
        if kind == "d" and q then e.q = e.q or {}; e.q[it] = max(e.q[it] or 0, q) end
      end
    end
    pk = kind .. "|" .. key
  elseif kind == "g" then
    local id, n, c, lo, hi = rest:match("^(%d+)|(%d+)|(%d+)|(%d+)|(%d+)$")
    id, n, c, lo, hi = num(id, 1), num(n, 0, 1000000), num(c), num(lo), num(hi)
    if not (id and n and c and lo and hi) then return false end
    local cur = tbl("gold")[id]
    if not cur or n >= (cur.n or 0) then r.gold[id] = { n = n, c = c, lo = lo > 0 and lo or nil, hi = hi > 0 and hi or nil } end
    pk = "g|" .. id
  elseif kind == "v" then
    local id, list = rest:match("^(%d+)|([%d:,]*)$")
    id = num(id, 1)
    if not id then return false end
    local e = tbl("vend")[id] or {}
    r.vend[id] = e
    for it, p, s, a in list:gmatch("(%d+):(%d+):(%d+):(%d+)") do
      it, p, s, a = num(it, 1), num(p), num(s, 1, 10000), num(a, 0, 100000)
      if it and p and s and a then e[it] = { p, s, a > 0 and a or nil } end
    end
    e.t = now()
    pk = "v|" .. id
  elseif kind == "x" then
    local id, s = rest:match("^(%d+)|([vritbasf]+)$")
    id = num(id, 1)
    if not id or #s > 8 then return false end
    tbl("svc")[id] = s
    pk = "x|" .. id
  elseif kind == "n" then
    local id, lo, hi, rank, react, name = rest:match("^(%d+)|(%-?%d+)|(%-?%d+)|(%-?%d+)|(%d+)|(.+)$")
    id = num(id, 1)
    lo, hi, rank, react = tonumber(lo), tonumber(hi), tonumber(rank), tonumber(react)
    if not id or not name or abs(lo) > 100 or abs(hi) > 100 then return false end
    tbl("npc")[id] = { text(name), lo ~= 0 and lo or nil, hi ~= 0 and hi or nil, (rank >= 0 and rank <= 4) and rank or nil,
      (react >= 1 and react <= 8) and react or nil }
    pk = "n|" .. id
  elseif kind == "o" then
    local id, name = rest:match("^(%d+)|(.+)$")
    id = num(id, 1)
    if not id then return false end
    tbl("obj")[id] = { text(name) }
    pk = "o|" .. id
  elseif kind == "i" then
    local id, q, name = rest:match("^(%d+)|(%-?%d+)|(.+)$")
    id, q = num(id, 1), tonumber(q)
    if not id then return false end
    tbl("item")[id] = { text(name), (q and q >= 0 and q <= 8) and q or nil }
    pk = "i|" .. id
  elseif kind == "s" then
    local key, m, list = rest:match("^([co]:%d+)|(%d+)|([%d:,]*)$")
    m = num(m, 1)
    if not key or not m then return false end
    local maps = tbl("sp")[key] or {}
    r.sp[key] = maps
    local l = maps[m] or {}
    maps[m] = l
    for x, y in list:gmatch("(%d+):(%d+)") do
      x, y = num(x, 0, 1000), num(y, 0, 1000)
      if x and y and #l < SPOT_MAX * 2 then
        local dup = false
        for j = 1, #l - 1, 2 do if abs(l[j] - x) <= SPOT_NEAR and abs(l[j + 1] - y) <= SPOT_NEAR then dup = true break end end
        if not dup then l[#l + 1] = x; l[#l + 1] = y end
      end
    end
    pk = "s|" .. key .. "|" .. m
  elseif kind == "q" then
    local id, lv, g, e, rw, ch, name = rest:match("^(%d+)|(%d+)|([co%d,]*)|([co%d,]*)|([%d,]*)|([%d,]*)|(.*)$")
    id, lv = num(id, 1), num(lv, 0, 100)
    if not id or not lv then return false end
    local q = { n = name ~= "" and text(name) or nil, lv = lv > 0 and lv or nil }
    local function who(s) local l = {}; for w in s:gmatch("[co]%d+") do l[#l + 1] = w end; return #l > 0 and l or nil end
    local function ids(s) local l = {}; for w in s:gmatch("%d+") do l[#l + 1] = tonumber(w) end; return #l > 0 and l or nil end
    q.g, q.e, q.r, q.c = who(g), who(e), ids(rw), ids(ch)
    tbl("qst")[id] = q
    pk = "q|" .. id
  else
    return false
  end
  return true, pk
end
R.Store = store
-- a carried entry reached a sink: no need to keep it
local FIELD = { l = "loot", k = "skinl", g = "gold", v = "vend", x = "svc", n = "npc", o = "obj", i = "item", q = "qst", d = "de" }
local function forget(origin, pk)
  local r = D().relay[origin]
  if type(r) ~= "table" then return end
  local kind, key, sub = pk:match("^(%a)|([^|]+)|?(.*)$")
  if kind == "s" then
    if r.sp and r.sp[key] then r.sp[key][tonumber(sub) or 0] = nil; if not next(r.sp[key]) then r.sp[key] = nil end end
  elseif FIELD[kind] and r[FIELD[kind]] then
    r[FIELD[kind]][kind == "l" and key or tonumber(key)] = nil
  end
  if r.k and r.k > 0 then r.k = r.k - 1; R.rows = math.max(0, (R.rows or 0) - 1) end   -- (keeps the row caps honest)
  for _, name in pairs(FIELD) do if r[name] and next(r[name]) then return end end
  if r.sp and next(r.sp) then return end
  R.rows = math.max(0, (R.rows or 0) - (r.k or 0))
  D().relay[origin] = nil
end

local acks = {}                  -- [name] = { id, ... }
local function flushAcks()
  for name, ids in pairs(acks) do
    local line = ""
    for _, id in ipairs(ids) do
      if #line + #id + 1 > 230 then push("A|" .. line, "WHISPER", name); line = "" end
      line = line == "" and id or (line .. ";" .. id)
    end
    if line ~= "" then push("A|" .. line, "WHISPER", name) end
  end
  acks = {}
end
local function me() return UnitName and clean(UnitName("player")) or nil end
local function helloText() return isSink() and "C1" or "C0" end
function R.Hello()
  if not (C:IsHub() and C:Enabled() and canSend()) then return end
  if IsInGuild and IsInGuild() then push(helloText(), "GUILD") end
  if IsInRaid and IsInRaid() then push(helloText(), "RAID") elseif IsInGroup and IsInGroup() then push(helloText(), "PARTY") end
end
function R.Ask()
  if not C:Enabled() or isSink() or not canSend() or not next(D().pend) then return end
  if IsInGuild and IsInGuild() then push("?", "GUILD") end
end
function R.OnMessage(prefix, msg, channel, sender)
  if prefix ~= PREFIX or type(msg) ~= "string" or secret(msg) or type(sender) ~= "string" or secret(sender) then return end
  if (sender:match("^([^%-]+)") or sender) == me() or not C:Enabled() then return end
  local d = D()
  local flag = msg:match("^C([01])$")
  -- (audit 2026-12-13) only players heard on the guild / group channels are peers: a whisper from anyone on the realm
  -- could otherwise fill this player's saved data, or claim to upload and make it drop its own findings
  local was = peers[sender] and peers[sender].grouped
  local grouped = channel ~= "WHISPER" or was or member(sender) or false
  -- a collector that just became one of ours gets everything again (anything sent before was thrown away)
  if grouped and not was then told[sender] = nil end
  if msg == "?" then
    if C:IsHub() and channel ~= "WHISPER" then
      peers[sender] = peers[sender] or { at = now() }; peers[sender].grouped = true
      push(helloText(), "WHISPER", sender)
    end
  elseif flag then
    peers[sender] = { at = now(), sink = flag == "1" and grouped, grouped = grouped }
    if grouped then      -- our findings go to guild / group collectors only
      if C_Timer and C_Timer.After then C_Timer.After(2 + math.random() * 8, function() R.SendTo(sender) end) else R.SendTo(sender) end
    end
  elseif msg == "B" then
    dropPeer(sender)
  elseif msg:sub(1, 2) == "A|" then
    local p = peers[sender]
    for id in msg:sub(3):gmatch("[^;]+") do
      local e = pending[sender .. "/" .. id]
      if e then
        pending[sender .. "/" .. id] = nil
        if p and p.sink then                       -- it uploads: this finding is on its way to ForeverDB
          if e[1] == "o" then
            if d.pend[e[2]] == e[3] then d.pend[e[2]] = nil end
          elseif d.rpend[e[2]] == e[3] then
            d.rpend[e[2]] = nil
            local origin, pk = e[2]:match("^(%w+)|(.+)$")
            if origin then forget(origin, pk) end
          end
        end
      end
    end
  elseif channel == "WHISPER" and C:IsHub() and grouped then
    local id, origin, body = msg:match("^([%w%-]+);(%w+);(.+)$")
    if not id or #origin ~= 12 or origin == d.id then return end
    local ok, pk = store(origin, body)
    if ok then
      if not isSink() then seq = seq + 1; d.rpend[origin .. "|" .. pk] = seq end
      R.got = (R.got or 0) + 1
      if id ~= "-" then
        acks[sender] = acks[sender] or {}
        table.insert(acks[sender], id)
        peers[sender] = peers[sender] or { at = now(), grouped = true }
        R.ackAt = GetTime() + 1.5
      end
    end
  end
end
-- someone we were whispering to went offline: stop, and keep the game's "no player named" line out of chat
local function hubGone(_, _, sysmsg)
  if lastTo and type(sysmsg) == "string" and not secret(sysmsg) and GetTime() - lastWhisper < 5 and ERR_CHAT_PLAYER_NOT_FOUND_S then
    local short = lastTo:match("^([^%-]+)") or lastTo
    if sysmsg == ERR_CHAT_PLAYER_NOT_FOUND_S:format(lastTo) or sysmsg == ERR_CHAT_PLAYER_NOT_FOUND_S:format(short) then
      dropPeer(lastTo)
      return true
    end
  end
  return false
end

---------------------------------------------------------------------------
-- Sent receipts (sync tool, "clear after sending"), first-launch question, commands
---------------------------------------------------------------------------
local function count(t) local n = 0; for _ in pairs(t) do n = n + 1 end; return n end
function C:Stats()
  local d = D()
  local s = {}
  for _, k in ipairs(TABLES) do s[k] = count(d[k]) end
  s.pending, s.senders, s.epoch = count(d.pend), count(d.relay), d.epoch
  return s
end
-- the sync tool wrote "this batch arrived, clear it": drop what was sent and start the next batch
-- auction house data only waits to be delivered: once the sync tool says the server has it (Sent.lua
-- ah = newest scan / sale time it uploaded), it is wiped here - whether or not "clear after sending" is on
local function dropSentAuctions(upTo)
  upTo = tonumber(upTo)
  if not upTo then return 0 end
  local d, n = D(), 0
  for key, h in pairs(d.ah) do
    if type(h) == "table" and type(h.scans) == "table" then
      -- the house's newest scan stays (user: "it can clear everything before the last one so it hold the most recent
      -- for them locally to use with addons"); marked sent so it isn't counted as waiting
      local newest
      for t in pairs(h.scans) do if tonumber(t) and (not newest or tonumber(t) > newest) then newest = tonumber(t) end end
      for t in pairs(h.scans) do
        if tonumber(t) and tonumber(t) <= upTo and tonumber(t) ~= newest then h.scans[t] = nil; n = n + 1 end
      end
      if newest and newest <= upTo and type(h.scans[newest]) == "table" then h.scans[newest].sent = true end
      if not next(h.scans) then d.ah[key] = nil end
    end
  end
  for rk, lst in pairs(d.ahsold) do
    if type(lst) == "table" then
      for sig, e in pairs(lst) do
        if type(e) == "table" and (tonumber(e.at or e.t) or 0) <= upTo then lst[sig] = nil; n = n + 1 end
      end
      if not next(lst) then d.ahsold[rk] = nil end
    end
  end
  return n
end
C.DropSentAuctions = dropSentAuctions
-- the newest scan of a house (default: the one open / the player's own side), parsed:
-- { t = time, house = key, items = { [item or "item.suffix"] = { min, median, qty, auctions, ... } } }
function C:LatestAuction(house)
  local d = D()
  if not house then
    local _, _, side = C:AuctionHouseKey()
    house = C:RulesKey() .. "|" .. (side or "?")
  end
  local h = d.ah[house]
  if type(h) ~= "table" or type(h.scans) ~= "table" then return nil end
  local newest
  for t in pairs(h.scans) do if tonumber(t) and (not newest or tonumber(t) > newest) then newest = tonumber(t) end end
  local sc = newest and h.scans[newest]
  if type(sc) ~= "table" or type(sc.rows) ~= "string" then return nil end
  local items = {}
  for row in sc.rows:gmatch("[^,]+") do
    local f, id = {}, nil
    for v in row:gmatch("[^:]+") do if not id then id = v else f[#f + 1] = tonumber(v) or v end end
    if id then items[id:find("^%d+$") and tonumber(id) or id] = f end      -- "15210.1017" stays a string
  end
  return { t = newest, house = house, v = sc.v, items = items }
end

local function applyReceipt()
  local d = D()
  local sent = rawget(_G, "DBCollectorSent")
  local r = type(sent) == "table" and sent[d.id]
  if type(r) ~= "table" then return false end
  if not r.clear then return false end
  if tonumber(r.e) ~= d.epoch or tonumber(r.s) ~= d.saved or not d.saved then return false end
  -- (independent review 2026-12-13) auction scans go only together with the clear: dropped before this check, a
  -- /reload after the upload lost them while the batch went on (the next copy then replaced the server's)
  if r.ah then
    local n = dropSentAuctions(r.ah)
    if n > 0 then C.ahWiped = n end
  end
  for _, k in ipairs(TABLES) do if k ~= "ah" then d[k] = {} end end   -- (audit) auction scans: dropSentAuctions keeps the newest
  d.pend, d.rpend, d.relay = {}, {}, {}
  R.rows = 0
  d.epoch = d.epoch + 1
  d.cleared = now()
  return true
end
C.ApplyReceipt = applyReceipt

local function say(msg) if DEFAULT_CHAT_FRAME then DEFAULT_CHAT_FRAME:AddMessage("|cff4fd1c5ForeverDB|r: " .. msg) end end
-- after "Yes, help": thank them and show the two ways to help, with copyable links (the game can't open links)
C.LINKS = {
  { "GitHub", "https://github.com/foreverfraddons/forever-db/releases?q=sync-app" },
  { "CurseForge", "https://www.curseforge.com/wow/addons/forever-db" },
}
-- The collector's own little window. It must NOT use the game's StaticPopup dialogs: an addon that shows
-- one taints those shared frames, and the game then blocks its own protected pop-ups ("ForeverDB_Collector has
-- been blocked from an action only available to the Blizzard UI"). So: a plain frame of our own.
-- C.dialog always says what is showing ({ kind, text, link, accept, cancel }), with or without a real frame.
local win
local function buildWindow()
  if win or not CreateFrame or not UIParent then return win end
  local f = CreateFrame("Frame", "DBCollectorWindow", UIParent, BackdropTemplateMixin and "BackdropTemplate" or nil)
  f:SetSize(460, 200)
  f:SetPoint("CENTER", 0, 120)
  f:SetFrameStrata("DIALOG")
  f:EnableMouse(true)
  f:SetMovable(true)
  f:RegisterForDrag("LeftButton")
  f:SetScript("OnDragStart", f.StartMoving)
  f:SetScript("OnDragStop", f.StopMovingOrSizing)
  if f.SetBackdrop then
    f:SetBackdrop({ bgFile = "Interface\\Buttons\\WHITE8x8", edgeFile = "Interface\\Tooltips\\UI-Tooltip-Border", edgeSize = 14,
      insets = { left = 3, right = 3, top = 3, bottom = 3 } })
    f:SetBackdropColor(0.04, 0.08, 0.08, 0.96)
    f:SetBackdropBorderColor(0.31, 0.82, 0.77, 0.9)
  end
  f.title = f:CreateFontString(nil, "OVERLAY", "GameFontNormalLarge")
  f.title:SetPoint("TOP", 0, -14)
  f.title:SetText("|cff4fd1c5ForeverDB|r")
  f.text = f:CreateFontString(nil, "OVERLAY", "GameFontHighlight")
  f.text:SetPoint("TOP", f.title, "BOTTOM", 0, -10)
  f.text:SetWidth(420)
  f.text:SetJustifyH("LEFT")
  f.box = CreateFrame("EditBox", nil, f, "InputBoxTemplate")
  f.box:SetSize(400, 22)
  f.box:SetAutoFocus(false)
  f.box:SetScript("OnEscapePressed", function(self) self:ClearFocus() end)
  f.box:SetScript("OnTextChanged", function(self)       -- a link to copy, not to edit
    if f.link and self:GetText() ~= f.link then self:SetText(f.link); self:HighlightText() end
  end)
  f.box:SetScript("OnEditFocusGained", function(self) self:HighlightText() end)
  f.b1 = CreateFrame("Button", nil, f, "UIPanelButtonTemplate")
  f.b1:SetSize(150, 24)
  f.b2 = CreateFrame("Button", nil, f, "UIPanelButtonTemplate")
  f.b2:SetSize(150, 24)
  f.b1:SetScript("OnClick", function() if C.dialog and C.dialog.accept then C.dialog.accept() end end)
  f.b2:SetScript("OnClick", function() if C.dialog and C.dialog.cancel then C.dialog.cancel() end end)
  f:Hide()
  win = f
  return f
end
local function closeWindow()
  C.dialog = nil
  if win then win:Hide() end
end
local function showWindow(d)
  C.dialog = d
  local ok, err = pcall(function()
    local f = buildWindow()
    if not f then return end
    f.text:SetText(d.text)
    f.link = d.link
    local h = 44 + (f.text:GetStringHeight() or 100)
    f.box:ClearAllPoints(); f.b1:ClearAllPoints(); f.b2:ClearAllPoints()
    if d.link then
      f.box:SetPoint("TOP", f.text, "BOTTOM", 2, -12)
      f.box:SetText(d.link); f.box:Show(); f.box:SetFocus(); f.box:HighlightText()
      h = h + 36
    else
      f.box:Hide()
    end
    f.b1:SetText(d.button1); f.b2:SetText(d.button2)
    f.b1:SetPoint("BOTTOMRIGHT", f, "BOTTOM", -6, 14)
    f.b2:SetPoint("BOTTOMLEFT", f, "BOTTOM", 6, 14)
    f:SetHeight(h + 52)
    f:Show()
  end)
  C.windowError = (not ok) and tostring(err) or nil
  if not ok and win then pcall(win.Hide, win) end
end

local function showHelp(which)
  which = which or 1
  local link = C.LINKS[which]
  showWindow({
    kind = "thanks", link = link[2], linkName = link[1],
    text = "Thank you for helping build ForeverDB!\n\nThere are two ways to help:\n\n"
      .. "|cff4fd1c51. In game|r - nothing else to do, just play. What you find is passed to other ForeverDB players in "
      .. "your guild and group, and reaches the database through anyone who uses the sync app.\n\n"
      .. "|cff4fd1c52. ForeverDB Sync|r (Windows app) - sends what you find straight to the database and shows how much "
      .. "you've added. Get it from GitHub or the ForeverDB page on CurseForge: copy the " .. link[1] .. " link below with Ctrl+C.",
    button1 = "Done", button2 = C.LINKS[which % #C.LINKS + 1][1] .. " link",
    accept = function() closeWindow(); say("thank you for helping! /dbc help shows the ways to help and the links again.") end,
    cancel = function() showHelp(which % #C.LINKS + 1) end,          -- stay open, swap the link
  })
end
C.ShowHelp = showHelp

local function ask()
  showWindow({
    kind = "ask",
    text = "ForeverDB is built from what players see in the game.\n\nMay it note game data you come across that the database doesn't have yet - loot, vendors, quest givers, NPCs and where they are?\n\nNever your character, account, chat or settings. Change it any time with /dbc.",
    button1 = "Yes, help", button2 = "No thanks",
    accept = function() C:SetEnabled(true); D().asked = now(); showHelp(1) end,
    cancel = function() C:SetEnabled(false); D().asked = now(); closeWindow(); say("recording is off. /dbc on turns it back on.") end,
  })
end
local function askWhenQuiet()
  if D().asked then return end
  if InCombatLockdown and InCombatLockdown() then
    if C_Timer and C_Timer.After then C_Timer.After(15, askWhenQuiet) end
    return
  end
  ask()
end

---------------------------------------------------------------------------
-- Install check (Ivy #10): the wrong game, a missing / switched-off / older ForeverDB folder, or a ForeverDB
-- folder another addon needs that isn't there. Said once a session (only when something is wrong), /dbc check
---------------------------------------------------------------------------
local function addon(name)
  local get = (C_AddOns and C_AddOns.GetAddOnInfo) or rawget(_G, "GetAddOnInfo")
  if not get then return { on = true, unknown = true } end            -- (no API: nothing to say)
  local ok, n, _, _, loadable, reason = pcall(get, name)
  if not ok or not n then return nil end
  local state = (C_AddOns and C_AddOns.GetAddOnEnableState) or rawget(_G, "GetAddOnEnableState")
  local on = true
  if state then
    -- C_AddOns takes (addon, character), the older global (character, addon): either answering "on" is enough
    local me_ = UnitName and UnitName("player")
    local ok1, v1 = pcall(state, name, me_)
    local ok2, v2 = pcall(state, me_, name)
    v1, v2 = ok1 and tonumber(v1), ok2 and tonumber(v2)
    if v1 or v2 then on = (v1 or 0) > 0 or (v2 or 0) > 0 end
  end
  return { on = on, missing = reason == "MISSING" }
end
local function meta(name, field)
  local get = (C_AddOns and C_AddOns.GetAddOnMetadata) or rawget(_G, "GetAddOnMetadata")
  if not get then return nil end
  local ok, v = pcall(get, name, field)
  return ok and clean(v) or nil
end
C.FOLDERS = { "ForeverDB_Full", "ForeverDB_Locales", "ForeverDB_Nav", "ForeverDB_Nav_Instances" }
function C:CheckInstall(quiet)
  local issues = {}
  local v = GetBuildInfo and clean((GetBuildInfo()))
  if type(v) == "string" and not v:match("^1%.60") then
    issues[#issues + 1] = ("this game client is %s - ForeverDB's data is for WoW Forever (1.60). Install it in the _forever_ folder's AddOns."):format(v)
  end
  local db = addon("ForeverDB")
  if not db or db.missing then
    issues[#issues + 1] = "the ForeverDB folder isn't installed - addons that use the database can't find anything. Install the whole ForeverDB package (CurseForge or ForeverDB Sync)."
  elseif not db.on then
    issues[#issues + 1] = "the ForeverDB folder is switched off in the AddOns list - switch it on (it only loads when an addon asks for it)."
  else
    local mine, theirs = meta("ForeverDB_Collector", "Version"), meta("ForeverDB", "Version")
    if mine and theirs and mine ~= theirs and mine ~= "0" and theirs ~= "0" then
      issues[#issues + 1] = ("ForeverDB (%s) and ForeverDB_Collector (%s) come from different builds - update the whole package so they match."):format(theirs, mine)
    end
  end
  local n = (C_AddOns and C_AddOns.GetNumAddOns or rawget(_G, "GetNumAddOns") or function() return 0 end)()
  -- (only required folders: an addon that can use ForeverDB_Full when it's there must not nag the players without it)
  local deps = (C_AddOns and C_AddOns.GetAddOnDependencies) or rawget(_G, "GetAddOnDependencies")
  local want = {}
  for i = 1, tonumber(n) or 0 do
    local info = (C_AddOns and C_AddOns.GetAddOnInfo or rawget(_G, "GetAddOnInfo"))
    local ok, name = pcall(info, i)
    local a = ok and name and addon(name)
    if a and a.on and not tostring(name):match("^ForeverDB") then
      if deps then
        local list = { pcall(deps, i) }
        for j = 2, #list do
          for _, folder in ipairs(C.FOLDERS) do if list[j] == folder then want[folder] = want[folder] or name end end
        end
      end
    end
  end
  for _, folder in ipairs(C.FOLDERS) do
    local a = want[folder] and addon(folder)
    if want[folder] and (not a or a.missing) then
      issues[#issues + 1] = ("%s uses %s, which isn't installed - it comes with the ForeverDB package."):format(want[folder], folder)
    elseif want[folder] and not a.on then
      issues[#issues + 1] = ("%s uses %s, which is switched off in the AddOns list."):format(want[folder], folder)
    end
  end
  C.installIssues = issues
  -- at login: said once a day for the same problems (PLAYER_LOGIN also fires on every /reload)
  -- (kept in its own saved variable, never in the uploaded DBCollectorData - review 2: it named the player's addons
  -- and the checkup counted the unknown keys as junk)
  local sig = table.concat(issues, "|")
  local d = rawget(_G, "DBCollectorLocal")
  if type(d) ~= "table" then d = {}; DBCollectorLocal = d end
  if quiet and #issues > 0 and d.installSaid == sig and now() - (tonumber(d.installAt) or 0) < 86400 then return issues end
  if #issues > 0 then d.installSaid, d.installAt = sig, now() else d.installSaid, d.installAt = nil, nil end
  if #issues > 0 then
    say("install check - " .. #issues .. (#issues == 1 and " thing" or " things") .. " to fix (/dbc check):")
    for _, s in ipairs(issues) do say("  " .. s) end
  elseif not quiet then
    say("install check: everything is in place.")
  end
  return issues
end

local function command(msg)
  msg = (msg or ""):lower():gsub("^%s+", ""):gsub("%s+$", "")
  local d = D()
  if msg == "on" then C:SetEnabled(true); d.asked = d.asked or now(); say("recording is on.")
  elseif msg == "off" then C:SetEnabled(false); d.asked = d.asked or now(); say("recording is off.")
  elseif msg == "ask" then ask()
  elseif msg == "check" then C:CheckInstall(false)
  elseif msg == "help" or msg == "sync" then
    showHelp()
    for _, l in ipairs(C.LINKS) do say(l[1] .. ": " .. l[2]) end
  elseif msg == "ah on" then d.ahscan = nil; say("auction house prices are gathered again when you open an auction house.")
  elseif msg == "ah off" then d.ahscan = false; say("auction house prices are no longer gathered.")
  elseif msg == "hub on" then d.hub = nil; say("sharing is on: this collector takes other players' findings and passes them on.")
  elseif msg == "hub off" then d.hub = false; d.rpend, d.relay = {}, {}; say("this collector no longer takes other players' findings (its own are still shared).")
  else
    local s = C:Stats()
    say(("recording is %s (batch %d). New to the database: %d loot sources, %d vendors, %d quests, %d NPCs, %d items, %d spots, %d services, %d disenchanted items."):format(
      C:Enabled() and "on" or "off", s.epoch, s.loot, s.vend, s.qst, s.npc, s.item, s.sp, s.svc, s.de or 0))
    if ccRecords() or qRecords() then
      say((ccRecords() and "Command Center" or "Questicus") .. " records loot, vendors and NPCs itself on this PC.")
    end
    if isSink() then say(("this PC uploads to ForeverDB (sync tool). Carrying %d other collectors' findings."):format(s.senders))
    else say(("%d of your findings wait for a collector that uploads. Carrying %d other collectors' findings%s."):format(s.pending, s.senders,
      C:IsHub() and "" or " (taking new ones is off)")) end
    local houses, days = 0, 0
    for _, h in pairs(d.ah) do
      houses = houses + 1
      if type(h.scans) == "table" then for _, sc in pairs(h.scans) do if type(sc) ~= "table" or not sc.sent then days = days + 1 end end end
    end
    say(("auction house prices: %s, %d scans of %d houses waiting to be sent%s."):format(d.ahscan == false and "off" or "on", days, houses,
      taken("ah") and " (EyeKneed scans and hands them in)" or ""))
    say("/dbc on | off | ask | check | help | hub on | hub off | ah on | ah off")
  end
end

---------------------------------------------------------------------------
-- The collector's own auction house scan (when no addon does it - EyeKneed scans and hands its scans in)
---------------------------------------------------------------------------
local AH_COOLDOWN, AH_PER_FRAME = 15 * 60, 1000
local ahScan
local ahWorker = CreateFrame("Frame")
ahWorker:Hide()
local function pct(p, f) local i = math.max(1, math.min(#p, floor(#p * f + 0.5))) return p[i] end
local function ahFinish(s)
  local rows = {}
  for id, e in pairs(s.items) do
    table.sort(e.p)
    local n = #e.p
    local med = n % 2 == 1 and e.p[(n + 1) / 2] or floor((e.p[n / 2] + e.p[n / 2 + 1]) / 2)
    local sellers = 0
    for _ in pairs(e.who) do sellers = sellers + 1 end
    rows[#rows + 1] = { id, e.p[1], med, e.qty, n, floor(e.sum / e.qty), e.p[n], pct(e.p, 0.25), pct(e.p, 0.75),
      e.bid or 0, e.bidonly, e.bidded, sellers, table.concat(e.tl, ".") }
  end
  -- auctions with a bid and no buyout only
  for id, e in pairs(s.bidOnly) do
    if not s.items[id] then
      rows[#rows + 1] = { id, e.bid, e.bid, e.qty, e.n, e.bid, e.bid, e.bid, e.bid, e.bid, e.n, e.bidded, 0, table.concat(e.tl, ".") }
    end
  end
  C:Auction({ house = s.house, t = s.t, by = "DBCollector", rows = rows })
end
-- item[.suffix] from an auction's link (random "of the Bear" items sell at their own prices)
local function variant(i, itemID)
  if not C_AuctionHouse.GetReplicateItemLink then return itemID end
  local ok, link = pcall(C_AuctionHouse.GetReplicateItemLink, i)
  if not ok or type(link) ~= "string" or secret(link) then return itemID end
  local fields = link:match("item:([%-%d:]+)")
  if not fields then return itemID end
  local n, suffix = 0, nil
  for v in (fields .. ":"):gmatch("([%-%d]*):") do
    n = n + 1
    if n == 7 then suffix = tonumber(v) break end
  end
  return (suffix and suffix ~= 0) and (itemID .. "." .. suffix) or itemID
end
ahWorker:SetScript("OnUpdate", function(self)
  local s = ahScan
  if not s then self:Hide() return end
  if not s.n then return end                        -- still waiting for the game's list
  local last = min(s.n - 1, s.i + AH_PER_FRAME - 1)
  for i = s.i, last do
    local ok, _, _, count, _, _, _, _, minBid, _, buyout, bidAmount, _, _, owner, ownerFull, _, itemID =
      pcall(C_AuctionHouse.GetReplicateItemInfo, i)
    if ok and type(itemID) == "number" and not secret(itemID) then
      count = (type(count) == "number" and not secret(count) and count > 0) and count or 1
      local key = variant(i, itemID)
      local okT, tl = false, nil
      if C_AuctionHouse.GetReplicateItemTimeLeft then okT, tl = pcall(C_AuctionHouse.GetReplicateItemTimeLeft, i) end
      tl = (okT and type(tl) == "number" and not secret(tl)) and tl or nil
      local bid = type(bidAmount) == "number" and not secret(bidAmount) and bidAmount > 0 and bidAmount
        or type(minBid) == "number" and not secret(minBid) and minBid or 0
      local bidded = type(bidAmount) == "number" and not secret(bidAmount) and bidAmount > 0
      local who = clean(ownerFull) or clean(owner)
      if type(buyout) == "number" and not secret(buyout) and buyout > 0 then
        local e = s.items[key]
        if not e then e = { p = {}, qty = 0, sum = 0, bidonly = 0, bidded = 0, who = {}, tl = { 0, 0, 0, 0 } }; s.items[key] = e end
        local unit = floor(buyout / count)
        e.p[#e.p + 1] = unit
        e.qty, e.sum = e.qty + count, e.sum + buyout
        if bid > 0 then local ub = floor(bid / count); if not e.bid or ub < e.bid then e.bid = ub end end
        if bidded then e.bidded = e.bidded + 1 end
        if type(who) == "string" then e.who[who] = true end
        if tl and e.tl[tl] then e.tl[tl] = e.tl[tl] + 1 end
      elseif bid > 0 then
        local e = s.bidOnly[key]
        if not e then e = { qty = 0, n = 0, bidded = 0, tl = { 0, 0, 0, 0 } }; s.bidOnly[key] = e end
        local ub = floor(bid / count)
        if not e.bid or ub < e.bid then e.bid = ub end
        e.qty, e.n = e.qty + count, e.n + 1
        if bidded then e.bidded = e.bidded + 1 end
        if tl and e.tl[tl] then e.tl[tl] = e.tl[tl] + 1 end
        local b = s.items[key]
        if b then b.bidonly = b.bidonly + 1 end
      end
    end
  end
  s.i = last + 1
  if s.i >= s.n then ahScan = nil; self:Hide(); pcall(ahFinish, s) end
end)
local function ahOn() return C:Enabled() and D().ahscan ~= false end
local function recent(key)
  local h = D().ah[key]
  return type(h) == "table" and h.last and now() - h.last < AH_COOLDOWN
end
-- the collector asks the game for the whole house only when no other addon does (EyeKneed: TakeOver("ah"));
-- whoever asked, the collector reads the list when it arrives (REPLICATE_ITEM_LIST_UPDATE)
local function ahStart()
  if not (ahHouse and ahOn() and not taken("ah") and not ahScan and C_AuctionHouse and C_AuctionHouse.ReplicateItems
    and C_AuctionHouse.GetReplicateItemInfo) or recent(ahHouse[1]) then return end
  ahScan = { house = ahHouse, items = {}, bidOnly = {}, waiting = true, t = now() }
  if not pcall(C_AuctionHouse.ReplicateItems) then ahScan = nil return end
  if C_Timer and C_Timer.After then C_Timer.After(60, function() if ahScan and ahScan.waiting then ahScan = nil end end) end
end
C.AuctionScanning = function() return ahScan ~= nil end

---------------------------------------------------------------------------
-- Events
---------------------------------------------------------------------------
local f = CreateFrame("Frame")
C.frame = f
---------------------------------------------------------------------------
-- v7: what guides can't fill in, picked up as players do it
--  * gift: an item that arrives right after picking a gossip option (a secret's hand-over that isn't a
--    quest, e.g. Onu's Befouled Water Globe, Rethiel's Malignant Root): gift["c123" / "o456"][item] = times
--  * objects the player walks up to (soft interact): their id, name and spot - switches, shrines, gongs,
--    leyline foci that are clicked without a loot window; gossip objects too
---------------------------------------------------------------------------
local gossipKey, gossipAt = nil, 0
local GIFT_WINDOW = 5                  -- seconds after the gossip pick
local function gossipClear() gossipKey = nil end
-- (audit 2026-12-13) the window closing ends it soon after (the hand-over's chat line can come just after the close)
local function gossipClosed() if gossipKey then gossipAt = min(gossipAt, GetTime() - GIFT_WINDOW + 1.5) end end
local function onGossipPick()
  if not coreOn() or not UnitExists or not UnitExists("npc") then return end
  local kind, id = parseGUID(UnitGUID("npc"))
  if (kind == "c" or kind == "o") and id then gossipKey, gossipAt = kind .. id, GetTime() end
end
if hooksecurefunc then
  local function hook(tbl, fn)
    if tbl and type(tbl[fn]) == "function" then
      hooksecurefunc(tbl, fn, function() if rawget(_G, "DBCollector") == C then pcall(onGossipPick) end end)
    end
  end
  hook(rawget(_G, "C_GossipInfo"), "SelectOption")
  hook(rawget(_G, "C_GossipInfo"), "SelectOptionByIndex")
  hook(_G, "SelectGossipOption")
end
local SELF_PATS
local function selfPats()
  if SELF_PATS then return SELF_PATS end
  SELF_PATS = {}
  for _, g in ipairs({ "LOOT_ITEM_PUSHED_SELF_MULTIPLE", "LOOT_ITEM_PUSHED_SELF" }) do   -- "You receive item", not "loot"
    local f = rawget(_G, g)
    if type(f) == "string" then
      f = f:gsub("([%(%)%.%+%-%*%?%[%]%^%$])", "%%%1"):gsub("%%s", "(.+)"):gsub("%%d", "(%%d+)")
      SELF_PATS[#SELF_PATS + 1] = "^" .. f .. "$"
    end
  end
  return SELF_PATS
end
local function onLootMsg(text, lootOpen)
  if not gossipKey or lootOpen or GetTime() - gossipAt > GIFT_WINDOW then return end
  text = clean(text)
  if type(text) ~= "string" then return end
  for _, p in ipairs(selfPats()) do
    local link, count = text:match(p)
    if link then
      local item = noteItem(link)
      if item then
        local d = D()
        local g = d.gift[gossipKey] or {}
        d.gift[gossipKey] = g
        g[item] = (g[item] or 0) + max(1, tonumber(count) or 1)
      end
      return
    end
  end
end
C.OnLootMessage = onLootMsg            -- for tests
local function noteSoftObject(guid, unit)
  if not coreOn() then return end
  local kind, id = parseGUID(guid)
  if kind ~= "o" or not id then return end
  noteSpot("o", id)
  -- the name of that very object (audit 2026-12-13: a gossip object was saved as "Mailbox", the soft target's name)
  local name
  if UnitGUID and clean(UnitGUID(unit)) == guid then name = clean(UnitName and UnitName(unit)) end
  local d = D()
  if name and name ~= "" and name ~= UNKNOWNOBJECT and not K.obj(id, name) and not (d.obj[id] and d.obj[id][1] == name) then
    d.obj[id] = { name }
    mark("o", id)
  end
end
C.NoteSoftObject = noteSoftObject

local lootDone, lastMo = false, 0
local H = {}
H.LOOT_OPENED = function() gossipClear(); pcall(runLoot); if lootDone then return end lootDone = true; onLoot() end
H.LOOT_CLOSED = function() lootDone = false end
H.PLAYER_ENTERING_WORLD = function() lootDone = false; runTick() end
H.ZONE_CHANGED_NEW_AREA = function() runTick() end
H.CHAT_MSG_COMBAT_XP_GAIN = function(text) onXP(text) end
H.PLAYER_XP_UPDATE = function() restedBefore = tonumber(clean(GetXPExhaustion and GetXPExhaustion())) or 0 end
H.ENCOUNTER_END = function(id, name, _, _, success) onBoss(id, name, success) end
H.BOSS_KILL = function(id, name) onBoss(id, name) end
H.QUEST_TURNED_IN = function(quest, xp, money) onQuestDone(quest, xp, money) end
H.PLAYER_DEAD = function() local r = D().runCur; if r and r.inAt then r.dd = (r.dd or 0) + 1 end end
H.NAME_PLATE_UNIT_ADDED = function(unit) noteName(unit) end
H.UNIT_SPELLCAST_SUCCEEDED = onCast
H.MERCHANT_SHOW = function() gossipClear(); if C_Timer and C_Timer.After then C_Timer.After(0.3, function() pcall(onMerchant) end) else onMerchant() end end
H.MERCHANT_UPDATE = function() if MerchantFrame and MerchantFrame:IsShown() then onMerchant() end end
H.QUEST_DETAIL = function() gossipClear(); onQuest(false) end
H.QUEST_COMPLETE = function() gossipClear(); onQuest(true) end
H.QUEST_PROGRESS = function() if coreOn() then local _, kind, id = questNPC(); if id then noteSpot(kind, id) end end end
H.GOSSIP_SHOW = function()
  if not coreOn() then return end
  local id = noteUnit("npc"); if id then noteSpot("c", id) end
  if UnitExists and UnitExists("npc") then local g = clean(UnitGUID("npc")); if parseGUID(g) == "o" then noteSoftObject(g, "npc") end end
end
H.GOSSIP_CLOSED = gossipClosed
H.CHAT_MSG_LOOT = function(text) onLootMsg(text, lootDone) end
H.PLAYER_SOFT_INTERACT_CHANGED = function(_, new) noteSoftObject(clean(new), "softinteract") end
H.QUEST_FINISHED = gossipClear
H.PLAYER_TARGET_CHANGED = function() noteName("target"); if coreOn() then noteUnit("target") end end
H.UPDATE_MOUSEOVER_UNIT = function()
  if GetTime() - lastMo < 0.25 then return end
  noteName("mouseover")
  if not coreOn() then return end
  lastMo = GetTime()
  noteUnit("mouseover")
end
H.TRAINER_SHOW = function() gossipClear(); noteSvc("npc", "t") end
H.TAXIMAP_OPENED = function() gossipClear(); noteSvc("npc", "f") end
H.BANKFRAME_OPENED = function() gossipClear(); noteSvc("npc", "b") end
H.AUCTION_HOUSE_SHOW = function()
  pcall(noteSvc, "npc", "a")
  local g = UnitGUID and clean(UnitGUID("npc"))
  local kind, id                                    -- (not "g and parseGUID(g)": that keeps only one value)
  if g then kind, id = parseGUID(g) end
  ahHouse = { C:AuctionHouseKey(kind == "c" and id or nil) }
  if C_Timer and C_Timer.After then C_Timer.After(3, function() pcall(ahStart) end) end
end
H.AUCTION_HOUSE_CLOSED = function() ahHouse = nil end
H.MAIL_INBOX_UPDATE = function() pcall(noteInvoices) end
H.REPLICATE_ITEM_LIST_UPDATE = function()
  local s = ahScan
  if not s then
    -- another addon (EyeKneed) asked for the list: read it too
    if not (ahHouse and ahOn() and C_AuctionHouse and C_AuctionHouse.GetReplicateItemInfo) or recent(ahHouse[1]) then return end
    s = { house = ahHouse, items = {}, bidOnly = {}, t = now() }
    ahScan = s
  elseif not s.waiting then return end
  s.waiting = nil
  local ok, n = pcall(C_AuctionHouse.GetNumReplicateItems)
  s.n = (ok and type(n) == "number" and not secret(n)) and n or 0
  s.i = 0
  if s.n == 0 then ahScan = nil return end
  ahWorker:Show()
end
H.PET_STABLE_SHOW = function() gossipClear(); noteSvc("npc", "s") end
H.CONFIRM_BINDER = function() gossipClear(); noteSvc("npc", "i") end
H.CHAT_MSG_ADDON = function(...) R.OnMessage(...) end
H.GROUP_ROSTER_UPDATE = function() R.helloAt = GetTime() + 10 end
H.GUILD_ROSTER_UPDATE = function() rosterAt = -1 end       -- read again the next time it's needed
H.PLAYER_LOGOUT = function()
  local d = D()
  d.saved = now()
  if C:IsHub() and C:Enabled() and canSend() and IsInGuild and IsInGuild() then
    pcall(C_ChatInfo.SendAddonMessage, PREFIX, "B", "GUILD")
  end
end
H.PLAYER_LOGIN = function()
  local d = D()
  if applyReceipt() then say("your last batch reached ForeverDB - cleared, recording only new data from here.")
  elseif C.ahWiped then say("your auction house scans reached ForeverDB - cleared them here to keep your saved data small.") end
  local v, b = GetBuildInfo and GetBuildInfo()
  d.build = tostring(v or "") .. "-" .. tostring(b or "")
  pruneRecent()
  local wk = floor(now() / WEEK)
  for w in pairs(d.lootw) do if not tonumber(w) or tonumber(w) <= wk - LOOTW_WEEKS then d.lootw[w] = nil end end
  if C_Timer and C_Timer.After then C_Timer.After(20, function() C:CheckInstall(true) end) end
  -- (audit 2026-12-13) relayed collectors not heard from in RELAY_DAYS are dropped (r.t was written, never read)
  local cut, gone = now() - RELAY_DAYS * 86400, {}
  R.rows = 0
  for origin, r in pairs(d.relay) do
    if type(r) ~= "table" or (tonumber(r.t) or 0) < cut then
      d.relay[origin], gone[origin] = nil, true
    else
      local k = 0
      for _, t in pairs(r) do if type(t) == "table" then for _ in pairs(t) do k = k + 1 end end end
      r.k, r.c, R.rows = k, 0, R.rows + k
    end
  end
  if next(gone) then
    for k in pairs(d.rpend) do if gone[k:match("^(%w+)|") or ""] then d.rpend[k] = nil end end
  end
  if IsInGuild and IsInGuild() then
    if C_GuildInfo and C_GuildInfo.GuildRoster then pcall(C_GuildInfo.GuildRoster) elseif GuildRoster then pcall(GuildRoster) end
  end
  restedBefore = tonumber(clean(GetXPExhaustion and GetXPExhaustion())) or 0
  pcall(runTick)
  if C_ChatInfo and C_ChatInfo.RegisterAddonMessagePrefix then pcall(C_ChatInfo.RegisterAddonMessagePrefix, PREFIX) end
  if ChatFrame_AddMessageEventFilter then ChatFrame_AddMessageEventFilter("CHAT_MSG_SYSTEM", hubGone) end
  if C_Timer and C_Timer.After then
    -- checking against the database needs it loaded (addons that use it load it anyway)
    C_Timer.After(6, function()
      if not FDB() and C:Enabled() then
        if C_AddOns and C_AddOns.LoadAddOn then pcall(C_AddOns.LoadAddOn, "ForeverDB") elseif LoadAddOn then pcall(LoadAddOn, "ForeverDB") end
      end
    end)
    C_Timer.After(12, askWhenQuiet)
    C_Timer.After(20, R.Hello)
    C_Timer.After(45, R.Ask)
  end
end
for ev in pairs(H) do pcall(f.RegisterEvent, f, ev) end
f:SetScript("OnEvent", function(_, ev, ...)
  local h = H[ev]
  if h then
    local ok, err = pcall(h, ...)
    if not ok then C.lastError = tostring(err) end
  end
end)
local gapAcc, helloAcc, runAcc, retryAcc = 0, 0, 0, 0
-- (independent review 2) findings a collector never acknowledged (its guild roster wasn't loaded yet, a whisper
-- was lost) are sent again: after RETRY_AFTER seconds they're no longer "told"
local RETRY_AFTER, RETRIES = 90, 2
local retried = {}                -- [name .. "/" .. tag .. entry] = times sent again this session
function R.Retry()
  local t, again = GetTime(), {}
  for k, e in pairs(pending) do
    if t - (e[4] or t) >= RETRY_AFTER then
      local name = k:match("^(.*)/[^/]+$")
      pending[k] = nil
      -- (independent review 3) at most RETRIES times per collector and finding: one that never acknowledges (its
      -- store is full) must not eat the session's message budget an uploader logging in later needs
      local rk = name and (name .. "/" .. e[1] .. e[2])
      if rk and (retried[rk] or 0) < RETRIES then
        retried[rk] = (retried[rk] or 0) + 1
        if told[name] then told[name][e[1] .. e[2]] = nil end
        again[name] = true
      end
    end
  end
  for name in pairs(again) do if peers[name] and peers[name].grouped then R.SendTo(name) end end
end
f:SetScript("OnUpdate", function(_, el)
  gapAcc, helloAcc, retryAcc = gapAcc + el, helloAcc + el, retryAcc + el
  if retryAcc >= 30 then retryAcc = 0; R.Retry() end
  runAcc = runAcc + el
  if runAcc >= 60 then
    runAcc = 0
    pcall(runTick)
    local t = GetTime()
    for k, at in pairs(runSeen) do if t - at > 600 then runSeen[k] = nil end end
  end
  if gapAcc >= GAP then
    gapAcc = 0
    if R.ackAt and GetTime() >= R.ackAt then R.ackAt = nil; flushAcks() end
    if R.helloAt and GetTime() >= R.helloAt then R.helloAt = nil; R.Hello() end
    if #queue > 0 then sendOne() end
  end
  if helloAcc >= HELLO_EVERY then
    helloAcc = 0
    R.Hello()
    for name, p in pairs(peers) do if p.grouped then R.SendTo(name) end end
  end
end)

SLASH_DBCOLLECTOR1, SLASH_DBCOLLECTOR2 = "/dbcollector", "/dbc"
-- (only ever add our own key: assigning the global SlashCmdList itself - even "SlashCmdList = SlashCmdList or {}" -
-- taints it, and the game then blocks protected slash commands like /target and blames this addon)
if type(rawget(_G, "SlashCmdList")) == "table" then SlashCmdList["DBCOLLECTOR"] = command end
C.Command = command
