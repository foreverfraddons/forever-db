-- InFlight's built-in flight times for WoW Forever (github.com/LudiusMaximus/InFlight, MIT) as JSON.
-- Loads its Defaults.lua outside the game the way the addon does on WoW Forever (Classic Era times, then the
-- Forever table on top) and writes {"Horde": {"from>to": seconds}, "Alliance": {...}}. Node ids = TaxiNodes ids.
-- Times are for the whole trip the game flies from one flight master to another (multi-hop included), without
-- speed bonuses (InFlight stores them that way).
--
--   lua tools/lua/inflight.lua <InFlight folder> <out.json>

local folder, out = arg[1], arg[2]
local load_chunk = loadstring or load

local function lib() return setmetatable({}, { __index = function() return function() return nil end end }) end
InFlight = {}
LibStub = function() return lib() end
WOW_PROJECT_CAMELOT, WOW_PROJECT_ID = 99, 99           -- WoW Forever
GetBuildInfo = function() return "1.60.1", "71037", "", 16001 end

local f = assert(io.open(folder .. "/Defaults.lua", "rb"))
local src = f:read("*a")
f:close()
local chunk = assert(load_chunk(src, "@Defaults.lua"))
chunk("InFlight", {})

local g = assert(InFlight.defaults and InFlight.defaults.global, "no InFlight.defaults.global")
local parts, n = {}, 0
for _, faction in ipairs({ "Horde", "Alliance" }) do
  local rows = {}
  for from, dests in pairs(g[faction] or {}) do
    if type(from) == "number" and type(dests) == "table" then
      for to, sec in pairs(dests) do
        if type(to) == "number" and type(sec) == "number" and sec > 0 then
          rows[#rows + 1] = string.format('"%d>%d":%d', from, to, sec)
          n = n + 1
        end
      end
    end
  end
  table.sort(rows)
  parts[#parts + 1] = string.format('"%s":{%s}', faction, table.concat(rows, ","))
end
local o = assert(io.open(out, "w"))
o:write("{" .. table.concat(parts, ",") .. "}\n")
o:close()
print("inflight: " .. n .. " flight times")
