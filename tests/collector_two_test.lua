-- Two collectors on a message bus (from the independent review of 2026-12-13): findings must reach a guildmate who
-- uploads, whichever of the two logs in first, and never a player who isn't in the guild / group.
-- Run: lua5.1 tests/collector_two_test.lua ForeverDB_Collector/DBCollector.lua
local path = arg[1]
local T = 1000
local bus = {}
local envs = {}
ROSTER = { "Alice-Realm", "Kay-Realm" }
math.randomseed(tonumber(os.getenv("SEED") or "") or 7)   -- the collectors' random delays and ids: the same every run
local function mk(name, sink)
  local env = setmetatable({}, { __index = _G })
  env._G = env
  env.time = function() return 1800000000 + math.floor(T) end
  env.GetTime = function() return T end
  env.CreateFrame = function() local f = setmetatable({ ev = {} }, { __index = function() return function() end end })
    function f:RegisterEvent(e) self.ev[e] = true end
    function f:SetScript(k, fn) self[k] = fn end
    env.frames = env.frames or {}; env.frames[#env.frames + 1] = f; return f end
  env.UIParent = setmetatable({}, { __index = function() return function() end end })
  env.timers = {}
  env.C_Timer = { After = function(d, fn) env.timers[#env.timers + 1] = { T + d, fn } end }
  env.DEFAULT_CHAT_FRAME = { AddMessage = function() end }
  env.StaticPopupDialogs = {}; env.SlashCmdList = {}
  env.ChatFrame_AddMessageEventFilter = function() end
  env.GetBuildInfo = function() return "1.60.1", "71037" end
  env.InCombatLockdown = function() return false end
  env.IsInGuild = function() return true end
  local G = ROSTER
  env.GetNumGuildMembers = function() if ROSTER_FROM and T < ROSTER_FROM then return 0 end return #G end
  env.GetNormalizedRealmName = function() return REALM end
  env.GetGuildRosterInfo = function(i) return G[i] end
  env.IsInGroup = function() return false end
  env.IsInRaid = function() return false end
  env.UnitExists = function() return false end
  env.UnitName = function(u) if u == "player" then return name end end
  env.UnitGUID = function() end
  env.C_ChatInfo = { RegisterAddonMessagePrefix = function() end,
    SendAddonMessage = function(p, t, ch, to) bus[#bus + 1] = { from = name .. "-Realm", p = p, t = t, ch = ch, to = to } end }
  env.ForeverDB = { npc = {}, item = {}, vp = {}, nsvc = {}, spm = {}, qg = {}, qe = {}, quest = {}, rew = {}, obj = {}, spw = {} }
  env.DBCollectorData = { asked = 1, on = true }
  if sink then env.DBCollectorSync = 1800000000 + T end
  env.name = name
  local chunk
  if setfenv then chunk = assert(loadfile(path)); setfenv(chunk, env)       -- Lua 5.1 (CI)
  else chunk = assert(loadfile(path, "t", env)) end
  chunk("ForeverDB_Collector", {})
  envs[name .. "-Realm"] = env
  return env
end
local function fire(env, ev, ...) for _, f in ipairs(env.frames) do if f.ev[ev] and f.OnEvent then f.OnEvent(f, ev, ...) end end end
local function inGuild(n) for _, g in ipairs(ROSTER) do if g == n then return true end end return false end
local function deliver()
  while #bus > 0 do
    local m = table.remove(bus, 1); if os.getenv("V") then print(string.format("%7.1f %s -> %s [%s] %s", T, m.from, tostring(m.to), m.ch, m.t:sub(1,40))) end
    for n, e in pairs(envs) do
      if n ~= m.from and (m.ch ~= "WHISPER" or m.to == n) and (m.ch ~= "GUILD" or (inGuild(n) and inGuild(m.from))) then fire(e, "CHAT_MSG_ADDON", m.p, m.t, m.ch, m.from) end
    end
  end
end
local function advance(dt)
  local step = 0.5
  for _ = 1, math.floor(dt / step) do
    T = T + step
    for _, e in pairs(envs) do
      local i = 1
      while i <= #e.timers do if e.timers[i][1] <= T then local fn = e.timers[i][2]; table.remove(e.timers, i); fn() else i = i + 1 end end
      for _, f in ipairs(e.frames) do if f.OnUpdate then f.OnUpdate(f, step) end end
    end
    deliver()
  end
end
local function count(t) local n = 0 for _ in pairs(t or {}) do n = n + 1 end return n end
local fails = 0
local function check(name, ok) print((ok and "ok   " or "FAIL ") .. name); if not ok then fails = fails + 1 end end
local function find(A)
  A.DBCollectorData.npc[777] = { "Sea Crawler", 10, 10, 0, 2 }
  A.DBCollectorData.pend["n|777"] = 1
  A.DBCollectorData.item[901] = { "Thing", 1 }
  A.DBCollectorData.pend["i|901"] = 2
end
local function reset() for k in pairs(envs) do envs[k] = nil end; bus = {} end

-- 1. the uploader logs in while the finder is already online (the finder's hello went out before)
local A = mk("Alice", false); fire(A, "PLAYER_LOGIN"); advance(100); find(A)
local K = mk("Kay", true); fire(K, "PLAYER_LOGIN"); advance(120)
check("uploader logs in last: the findings arrive within 2 minutes", count(K.DBCollectorData.relay) == 1 and count(A.DBCollectorData.pend) == 0)

-- 2. the uploader is online first, the finder logs in and asks
reset()
K = mk("Kay", true); fire(K, "PLAYER_LOGIN"); advance(700)
A = mk("Alice", false); fire(A, "PLAYER_LOGIN"); find(A); advance(120)
check("finder logs in last: the findings arrive within 2 minutes", count(K.DBCollectorData.relay) == 1 and count(A.DBCollectorData.pend) == 0)

-- 3. someone who isn't in the guild never gets them, and can't make the finder drop them
reset()
ROSTER = { "Alice-Realm" }
A = mk("Alice", false); fire(A, "PLAYER_LOGIN"); advance(100); find(A)
K = mk("Kay", true); fire(K, "PLAYER_LOGIN"); advance(120)
check("not a guildmate: nothing is taken and nothing is dropped", count(K.DBCollectorData.relay) == 0 and count(A.DBCollectorData.pend) == 2)

-- 4. (independent review 2) the uploader's guild roster arrives a minute after login: findings it threw away
--    are sent again when they aren't acknowledged
reset()
ROSTER = { "Alice-Realm", "Kay-Realm" }
A = mk("Alice", false); fire(A, "PLAYER_LOGIN"); advance(100); find(A)
ROSTER_FROM = T + 60
K = mk("Kay", true); fire(K, "PLAYER_LOGIN"); advance(30); fire(K, "GUILD_ROSTER_UPDATE"); advance(300)
check("roster late: the findings still arrive within minutes", count(K.DBCollectorData.relay) == 1 and count(A.DBCollectorData.pend) == 0)
ROSTER_FROM = nil

-- 5. a bare roster name is a player of my realm: the same name from another realm isn't a guildmate
reset()
ROSTER, REALM = { "Bob", "Kay" }, "Realm"
K = mk("Kay", true); fire(K, "PLAYER_LOGIN"); fire(K, "GUILD_ROSTER_UPDATE")
check("same name, other realm: not a guildmate", K.DBCollector.Relay.Member("Bob-OtherRealm") == false
  and K.DBCollector.Relay.Member("Bob-Realm") == true and K.DBCollector.Relay.Member("Bob") == true)
REALM = nil

-- 6. an uploader with clear-after-sending off keeps taking a guildmate's findings past the row caps
local took = 0
for i = 1, 3500 do if K.DBCollector.Relay.Store("abcdefghijkl", "x|" .. i .. "|v") then took = took + 1 end end
check("an uploader isn't stopped by the row caps", took == 3500)

-- 7. (independent review 3) a guildmate whose store is full never acknowledges: resends stop after 2 tries, so an
--    uploader logging in later still gets everything
reset()
ROSTER = { "Alice-Realm", "Bob-Realm", "Kay-Realm" }
A = mk("Alice", false); fire(A, "PLAYER_LOGIN"); advance(100)
for i = 1, 40 do A.DBCollectorData.npc[7000 + i] = { "Crawler " .. i, 10, 10, 0, 2 }; A.DBCollectorData.pend["n|" .. (7000 + i)] = i end
local Bf = mk("Bob", false)
Bf.DBCollectorData.relay = {}
for i = 1, 200 do Bf.DBCollectorData.relay[("o%011d"):format(i)] = { t = 1800000000 + T, npc = { [1] = { "x" } } } end
fire(Bf, "PLAYER_LOGIN"); advance(60)
local sentA, real = 0, A.C_ChatInfo.SendAddonMessage
A.C_ChatInfo.SendAddonMessage = function(p, t, ch, to) if ch == "WHISPER" and to == "Bob-Realm" then sentA = sentA + 1 end return real(p, t, ch, to) end
advance(1800)
K = mk("Kay", true); fire(K, "PLAYER_LOGIN"); advance(300)
check("a full guildmate gets each finding at most 3 times; a later uploader still gets them all",
  sentA <= 3 * 40 and count(K.DBCollectorData.relay) == 1 and count(A.DBCollectorData.pend) == 0)

if fails > 0 then print(fails .. " FAILED"); os.exit(1) end
print("ALL OK")
