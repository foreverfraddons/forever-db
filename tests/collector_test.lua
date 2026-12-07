-- minimal WoW mock to exercise DBCollector.lua
local path = arg[1]
local T = 1000
function time() return 1800000000 + math.floor(T) end
function GetTime() return T end
function strsplit(sep, s) local out = {} for p in (s .. sep):gmatch("(.-)%" .. sep) do out[#out + 1] = p end return (table.unpack or unpack)(out) end
local frames = {}
-- widgets: any method exists and does nothing (enough to run the window-building code)
local function widget() return setmetatable({}, { __index = function() return function() end end }) end
UIParent = widget()
local built = {}
function CreateFrame(kind, name) local f = setmetatable({ ev = {} }, { __index = function(_, k)
    if k == "CreateFontString" then return function() return widget() end end
    return function() end end })
  built[#built + 1] = kind .. (name and (":" .. name) or "")
  function f:RegisterEvent(e) self.ev[e] = true end
  function f:UnregisterAllEvents() self.ev = {} end
  function f:SetScript(k, fn) self[k] = fn end
  frames[#frames + 1] = f; return f end
local timers = {}
C_Timer = { After = function(d, fn) timers[#timers + 1] = { T + d, fn } end }
local function advance(dt) T = T + dt
  local i = 1
  while i <= #timers do if timers[i][1] <= T then local fn = timers[i][2]; table.remove(timers, i); fn() else i = i + 1 end end
  for _, f in ipairs(frames) do if f.OnUpdate then for _ = 1, math.floor(dt / 0.5) do f.OnUpdate(f, 0.5) end end end
end
local function fire(ev, ...) for _, f in ipairs(frames) do if f.ev[ev] and f.OnEvent then f.OnEvent(f, ev, ...) end end end
DEFAULT_CHAT_FRAME = { AddMessage = function(_, m) print("  [chat] " .. m) end }
StaticPopupDialogs = {}
SLASH_TABLE = {}
SlashCmdList = SLASH_TABLE
local popup
function StaticPopup_Show(n) popup = StaticPopupDialogs[n] end
UNKNOWNOBJECT = "Unknown"
ERR_CHAT_PLAYER_NOT_FOUND_S = "No player named '%s' is currently playing."
function ChatFrame_AddMessageEventFilter() end
function GetBuildInfo() return "1.60.1", "71037" end
function InCombatLockdown() return false end
function IsInGuild() return true end
function IsInGroup() return false end
function IsInRaid() return false end
local units = {}
function UnitExists(u) return units[u] ~= nil end
function UnitIsPlayer() return false end
function UnitGUID(u) return units[u] and units[u].guid end
function UnitName(u) if u == "player" then return ME end return units[u] and units[u].name end
function UnitLevel(u) return units[u] and units[u].lvl end
function UnitClassification(u) return units[u] and units[u].cls or "normal" end
function UnitReaction() return 4 end
function UnitPosition() return 100, 200, 0, 1 end
C_Map = { GetBestMapForUnit = function() return 1411 end,
  GetPlayerMapPosition = function() return { GetXY = function() return POSX or 0.5, 0.25 end } end }
C_Item = { GetItemQualityByID = function() return 1 end }
local sentMsgs = {}
C_ChatInfo = { RegisterAddonMessagePrefix = function() end,
  SendAddonMessage = function(p, t, ch, to) sentMsgs[#sentMsgs + 1] = { p, t, ch, to } end }
local loot = {}
function GetNumLootItems() return #loot end
function GetLootSlotLink(i) return loot[i].link end
function GetLootSlotType(i) return loot[i].money and 2 or 1 end
function GetLootSlotInfo(i) return nil, loot[i].txt end
function GetLootSourceInfo(i) return loot[i].guid, loot[i].qty or 1 end
function GetSpellInfo(id) return id == 8613 and "Skinning" or id == 13262 and "Disenchant" or "Other" end
local bags, targeting = { [0] = { [1] = { itemID = 15253, hyperlink = "|cff1eff00|Hitem:15253::::|h[Beautiful Diamond Gemstone]|h|r" } } }, false
function SpellIsTargeting() return targeting end
local hooks = {}
function hooksecurefunc(t, name, fn) hooks[name] = fn end
C_Container = { GetContainerItemInfo = function(b, sl) return bags[b] and bags[b][sl] end,
  UseContainerItem = function(b, sl) if hooks.UseContainerItem then hooks.UseContainerItem(b, sl) end end }
local merch = {}
function GetMerchantNumItems() return #merch end
function GetMerchantItemLink(i) return merch[i].link end
function GetMerchantItemInfo(i) return nil, nil, merch[i].price, merch[i].stack, -1 end
function CanMerchantRepair() return true end
MerchantFrame = { IsShown = function() return false end }
function GetQuestID() return 50001 end
function GetTitleText() return "Skyborne Welcome" end
function GetNumQuestRewards() return 0 end
function GetNumQuestChoices() return 0 end
local function link(id, name) return "|cffffffff|Hitem:" .. id .. "::::|h[" .. name .. "]|h|r" end
local function cguid(id, n) return "Creature-0-1-2-3-" .. id .. "-" .. n end
local fails = 0
local function check(name, cond) if not cond then fails = fails + 1 end print((cond and "ok   " or "FAIL ") .. name) end

-- ForeverDB knows: npc 6 (Kobold Vermin 1-2), item 25, vendor 54 sells 25 at 100, spot of c6 here
ForeverDB = { npc = { [6] = { "Kobold Vermin", nil, 1, 2, 0 } }, item = { [25] = { "Worn Shortsword", 1 } },
  vp = { [54] = { [25] = { 100, 1 } } }, nsvc = { [54] = "v" }, spm = { c6 = { [1411] = { 500, 250 } } }, qg = {}, qe = {}, quest = {}, rew = {}, obj = {}, spw = {} }

ME = "Sender"
local function load() local chunk = assert(loadfile(path)); chunk("ForeverDB_Collector", {}) end
load()
local C = DBCollector
fire("PLAYER_LOGIN"); advance(13)
check("asks on first launch, in its own window", C.dialog and C.dialog.kind == "ask" and DBCollectorData.asked == nil)
check("its window was built without an error", C.windowError == nil and table.concat(built, " "):find("Frame:DBCollectorWindow") and table.concat(built, " "):find("EditBox"))
check("no game pop-up dialog is used (it would taint the game's own)", popup == nil and next(StaticPopupDialogs) == nil)
check("the game's slash-command table is not replaced", SlashCmdList == SLASH_TABLE and type(SlashCmdList.DBCOLLECTOR) == "function")
check("recording on before answering", C:Enabled())
C.dialog.accept(); check("yes keeps it on", C:Enabled() and DBCollectorData.asked)
check("yes: a thank-you with the two ways to help", C.dialog and C.dialog.kind == "thanks"
  and C.dialog.text:find("Thank you") and C.dialog.text:find("In game") and C.dialog.text:find("ForeverDB Sync"))
check("thank-you: GitHub link first, the other button offers CurseForge", C.dialog.link:find("github.com/foreverfraddons/forever%-db") and C.dialog.button2 == "CurseForge link")
C.dialog.cancel()
check("thank-you: second button swaps to the CurseForge link and stays open", C.dialog and C.dialog.link:find("curseforge.com") and C.dialog.button2 == "GitHub link")
C.dialog.accept()
check("thank-you: Done closes it", C.dialog == nil)
C.Command("help"); check("/dbc help shows it again", C.dialog and C.dialog.kind == "thanks"); C.dialog.accept()

-- known npc: nothing recorded; unknown npc recorded
units.target = { guid = cguid(6, "A1"), name = "Kobold Vermin", lvl = 2 }
fire("PLAYER_TARGET_CHANGED")
check("known npc not recorded", DBCollectorData.npc[6] == nil)
units.target = { guid = cguid(777, "A2"), name = "Sea Crawler", lvl = 14, cls = "elite" }
fire("PLAYER_TARGET_CHANGED")
check("new npc recorded", DBCollectorData.npc[777] and DBCollectorData.npc[777][1] == "Sea Crawler" and DBCollectorData.npc[777][4] == 1)

-- loot: counted once per corpse, known item name not stored, new item stored, known spot skipped
loot = { { link = link(25, "Worn Shortsword"), guid = cguid(6, "B1") }, { link = link(9001, "Forever Thing"), guid = cguid(6, "B1") },
  { money = true, txt = "1 Silver 5 Copper", guid = cguid(6, "B1") } }
fire("LOOT_OPENED"); fire("LOOT_CLOSED"); fire("LOOT_OPENED"); fire("LOOT_CLOSED")
local l = DBCollectorData.loot["c:6"]
check("loot counted once", l and l.n == 1 and l.i[25] == 1 and l.i[9001] == 1)
check("known item not stored, new one is", DBCollectorData.item[25] == nil and DBCollectorData.item[9001][1] == "Forever Thing")
check("money per kill", DBCollectorData.gold[6].c == 105 and DBCollectorData.gold[6].n == 1)
check("known spot skipped", DBCollectorData.sp["c:6"] == nil)
-- skinning goes to skinl, not loot
fire("UNIT_SPELLCAST_SUCCEEDED", "player", nil, 8613)
loot = { { link = link(2318, "Light Leather"), guid = cguid(6, "B1") } }
fire("LOOT_OPENED"); fire("LOOT_CLOSED")
check("skinning separate", DBCollectorData.skinl[6].n == 1 and DBCollectorData.loot["c:6"].n == 1 and DBCollectorData.loot["c:6"].i[2318] == nil)
advance(10)
-- disenchanting: Disenchant waits for a target, the item is clicked, the cast succeeds, its loot window opens
targeting = true
C_Container.UseContainerItem(0, 1)
targeting = false
fire("UNIT_SPELLCAST_SUCCEEDED", "player", nil, 13262)
loot = { { link = link(10940, "Strange Dust"), guid = "Item-0-0-0-AB", qty = 2 }, { link = link(10938, "Lesser Magic Essence"), guid = "Item-0-0-0-AB" } }
fire("LOOT_OPENED"); fire("LOOT_CLOSED")
local de = DBCollectorData.de[15253]
check("disenchanting recorded by the item, with amounts", de and de.n == 1 and de.i[10940] == 1 and de.q[10940] == 2 and de.i[10938] == 1
  and DBCollectorData.loot["i:15253"] == nil)
local enc = DBCollector.Relay and DBCollector.Relay.Encode and DBCollector.Relay.Encode("d|15253") or nil
check("disenchanting shared in game (d|item|n|result:times:amount)", enc ~= nil and (enc[1]:match("^d|15253|1|") and enc[1]:find("10940:1:2", 1, true)))
-- flight times (EyeKneed / EverArrow call DBCollector:Flight) and EverArrow's pathing (DBCollector:Nav)
check("a flight time is kept once, impossible ones aren't", DBCollector:Flight(23, 40, 417.4) == true
  and DBCollectorData.ftime["23>40"].s == 417 and DBCollector:Flight(23, 40, 300) == false and DBCollector:Flight(1, 2, 2) == false)
check("EverArrow's pathing kept as one block, personal learning left out",
  DBCollector:Nav({ v = 1, by = "EverArrow", ver = "0.4.8", walls = { [0] = { w1 = { n = { 1, 2, 3, 4 }, t = 5 } } }, trail = { 1 } }) == true
  and DBCollectorData.nav.walls[0].w1 and DBCollectorData.nav.trail == nil)
-- an item opened without Disenchant stays a container
advance(10)
loot = { { link = link(10940, "Strange Dust"), guid = "Item-0-0-0-AC" } }
fire("LOOT_OPENED"); fire("LOOT_CLOSED")
check("no disenchant without the cast", DBCollectorData.de[15253].n == 1)
advance(10)
-- new spot elsewhere
POSX = 0.9
loot = { { link = link(25, "Worn Shortsword"), guid = cguid(6, "B2") } }
fire("LOOT_OPENED"); fire("LOOT_CLOSED")
check("new spot recorded", DBCollectorData.sp["c:6"][1411][1] == 900 and DBCollectorData.loot["c:6"].n == 2)

-- vendor: known row skipped, changed price + new row kept, repair service new
units.npc = { guid = cguid(54, "V"), name = "Vendor Guy", lvl = 10 }
merch = { { link = link(25, "Worn Shortsword"), price = 100, stack = 1 }, { link = link(9001, "Forever Thing"), price = 7, stack = 5 } }
fire("MERCHANT_SHOW"); advance(1)
local v = DBCollectorData.vend[54]
check("vendor: only the new row", v and v[25] == nil and v[9001][1] == 7 and v[9001][2] == 5)
check("service: repair new, vendor known", DBCollectorData.svc[54] == "r")
fire("QUEST_DETAIL")
check("quest giver recorded", DBCollectorData.qst[50001].g[1] == "c54" and DBCollectorData.qst[50001].n == "Skyborne Welcome")

-- sharing: everyone is a hub. Sender -> Carrier (an ordinary player) -> Sink (its PC runs the sync tool)
local function count(tb) local n = 0 for _ in pairs(tb) do n = n + 1 end return n end
local function whispers() local w = {} for _, m in ipairs(sentMsgs) do if m[3] == "WHISPER" and m[2]:sub(1, 2) ~= "A|" and not m[2]:match("^C[01]$") then w[#w + 1] = m end end return w end
local function ackLines() local a = {} for _, m in ipairs(sentMsgs) do if m[2]:sub(1, 2) == "A|" then a[#a + 1] = m[2] end end return a end
local pend = count(DBCollectorData.pend)
check("findings pending", pend >= 8)
check("hub by default", C:IsHub() and not C:IsSink())
sentMsgs = {}
fire("CHAT_MSG_ADDON", "DBCollector", "C0", "GUILD", "Carrier-Realm")
advance(11); advance(60)
local w1 = whispers()
check("own findings whispered to any collector", #w1 >= pend and w1[1][4] == "Carrier-Realm")
local long = 0 for _, m in ipairs(w1) do if #m[2] > 255 then long = long + 1 end end
check("messages fit", long == 0)
local senderData = DBCollectorData
local sid = senderData.id

-- the carrier takes them, acknowledges, and keeps them to pass on
DBCollectorData = { asked = 1 }; ME = "Carrier"
sentMsgs = {}
for _, m in ipairs(w1) do fire("CHAT_MSG_ADDON", "DBCollector", m[2], "WHISPER", "Sender-Realm") end
advance(5)
local carrierAcks = ackLines()
local r = DBCollectorData.relay[sid]
check("carrier stored loot under the collector id", r and r.loot["c:6"].n == 2 and r.loot["c:6"].i[9001] == 1)
check("carrier stored the rest", r.npc[777][1] == "Sea Crawler" and r.vend[54][9001][1] == 7 and r.svc[54] == "r" and r.sp["c:6"][1411][1] == 900
  and r.qst[50001].g[1] == "c54" and r.item[9001][1] == "Forever Thing" and r.gold[6].c == 105 and r.skinl[6].i[2318] == 1)
check("no character name kept", DBCollectorData.relay["Sender-Realm"] == nil and count(DBCollectorData.relay) == 1)
check("junk refused", C.Relay.Store("abcdefghijkl", "l|c:6|abc|") == false and C.Relay.Store("abcdefghijkl", "z|1") == false)
check("carrier acknowledges", #carrierAcks >= 1)
check("carrier queues them for a sink", count(DBCollectorData.rpend) >= pend)
-- the same findings arriving again change nothing (whole tallies)
for _, m in ipairs(w1) do fire("CHAT_MSG_ADDON", "DBCollector", m[2], "WHISPER", "Sender-Realm") end
check("arriving twice counts once", DBCollectorData.relay[sid].loot["c:6"].n == 2 and #DBCollectorData.relay[sid].sp["c:6"][1411] == 2)
-- carrier meets a sink: passes on what it carries
sentMsgs = {}
fire("CHAT_MSG_ADDON", "DBCollector", "C1", "GUILD", "Sinky-Realm")
advance(11); advance(60)
local w2 = whispers()
check("carried findings go to the sink, with the first collector's id", #w2 >= pend and w2[1][4] == "Sinky-Realm" and w2[1][2]:find(";" .. sid .. ";", 1, true) ~= nil)
local carrierData = DBCollectorData

-- the sink
DBCollectorData = { asked = 1 }; DBCollectorSync = time(); ME = "Sinky"
check("sync tool seen: this collector uploads", C:IsSink())
sentMsgs = {}
for _, m in ipairs(w2) do fire("CHAT_MSG_ADDON", "DBCollector", m[2], "WHISPER", "Carrier-Realm") end
advance(5)
local sinkAcks = ackLines()
local rs = DBCollectorData.relay[sid]
check("sink has the first collector's findings", rs and rs.loot["c:6"].n == 2 and rs.npc[777][1] == "Sea Crawler" and count(DBCollectorData.relay) == 1)
check("sink carries nothing onward", count(DBCollectorData.rpend) == 0)
units.target = { guid = cguid(999, "S1"), name = "Sink Mob", lvl = 5 }
fire("PLAYER_TARGET_CHANGED")
check("sink's own findings aren't queued for sharing", DBCollectorData.npc[999] ~= nil and count(DBCollectorData.pend) == 0)
DBCollectorSync = nil

-- back on the carrier: the sink's acknowledgement lets go of what it carried
DBCollectorData = carrierData; ME = "Carrier"
for _, a in ipairs(sinkAcks) do fire("CHAT_MSG_ADDON", "DBCollector", a, "WHISPER", "Sinky-Realm") end
check("carrier lets go after the sink confirmed", count(DBCollectorData.rpend) == 0 and DBCollectorData.relay[sid] == nil)

-- back on the sender: an ordinary collector's acknowledgement keeps the findings queued, a sink's clears them
DBCollectorData = senderData; ME = "Sender"
units.target = { guid = cguid(777, "A2"), name = "Sea Crawler", lvl = 14, cls = "elite" }
for _, a in ipairs(carrierAcks) do fire("CHAT_MSG_ADDON", "DBCollector", a, "WHISPER", "Carrier-Realm") end
check("still queued until a sink has them", count(DBCollectorData.pend) == pend)
sentMsgs = {}
fire("CHAT_MSG_ADDON", "DBCollector", "C1", "GUILD", "Sinky-Realm")
advance(11); advance(60)
local w3 = whispers()
DBCollectorData = { asked = 1 }; DBCollectorSync = time(); ME = "Sinky"
sentMsgs = {}
for _, m in ipairs(w3) do fire("CHAT_MSG_ADDON", "DBCollector", m[2], "WHISPER", "Sender-Realm") end
advance(5)
local acks3 = ackLines()
DBCollectorSync = nil
DBCollectorData = senderData; ME = "Sender"
for _, a in ipairs(acks3) do fire("CHAT_MSG_ADDON", "DBCollector", a, "WHISPER", "Sinky-Realm") end
check("a sink's acknowledgement clears the queue", count(DBCollectorData.pend) == 0)
C.Command("hub off"); check("hub off", not C:IsHub()); C.Command("hub on"); check("hub on again", C:IsHub())

-- off switch
C:SetEnabled(false)
units.target = { guid = cguid(888, "A3"), name = "Other", lvl = 3 }
fire("PLAYER_TARGET_CHANGED")
check("off: nothing recorded", DBCollectorData.npc[888] == nil)
C:SetEnabled(true)

-- another recorder present: stand down, then take over
CommandCenterCollect = {}
C_AddOns = { IsAddOnLoaded = function(n) return n == "CommandCenter" end }
fire("PLAYER_TARGET_CHANGED")
check("Command Center records: collector stands down", DBCollectorData.npc[888] == nil)
C:TakeOver("cc"); fire("PLAYER_TARGET_CHANGED")
check("after hand-over it records", DBCollectorData.npc[888] ~= nil)

-- receipt: clear after sending
fire("PLAYER_LOGOUT")
local d = DBCollectorData
DBCollectorSent = { [d.id] = { e = d.epoch, s = d.saved - 5, clear = true } }
check("stale receipt ignored", C.ApplyReceipt() == false and next(d.loot) ~= nil)
DBCollectorSent = { [d.id] = { e = d.epoch, s = d.saved, clear = true } }
fire("PLAYER_LOGIN")
check("receipt clears the batch", next(d.loot) == nil and next(d.npc) == nil and d.epoch == 2)
check("no error inside handlers", C.lastError == nil)
if C.lastError then print(C.lastError) end
C.Command("")
-- a second, same-version copy must not replace the first
load(); check("second copy steps aside", DBCollector == C)
print(fails == 0 and "ALL OK" or (fails .. " FAILED")); os.exit(fails == 0 and 0 or 1)
