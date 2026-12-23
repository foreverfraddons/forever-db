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
-- the guild's roster as the game lists it (independent review 2026-12-13: guild members are known from the roster,
-- not from having heard them first)
GUILD = { "Sender-Realm", "Carrier-Realm", "Kay-Realm", "Alice-Realm" }
function GetNumGuildMembers() return #GUILD end
function GetGuildRosterInfo(i) return GUILD[i] end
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
C_GossipInfo = { SelectOption = function() end }
LOOT_ITEM_PUSHED_SELF = "You receive item: %s."
LOOT_ITEM_PUSHED_SELF_MULTIPLE = "You receive item: %sx%d."
LOOT_ITEM_SELF_MULTIPLE = "You receive loot: %sx%d."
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
local wk = math.floor(time() / 604800)
check("v8: the same loot in this week's tally (recent drop rates)", DBCollectorData.lootw[wk] and DBCollectorData.lootw[wk]["c:6"].n == 1
  and DBCollectorData.lootw[wk]["c:6"].i[9001] == 1)
check("known item not stored, new one is", DBCollectorData.item[25] == nil and DBCollectorData.item[9001][1] == "Forever Thing")
check("money per kill", DBCollectorData.gold[6].c == 105 and DBCollectorData.gold[6].n == 1)
check("known spot skipped", DBCollectorData.sp["c:6"] == nil)
-- skinning goes to skinl, not loot
fire("UNIT_SPELLCAST_SUCCEEDED", "player", nil, 8613)
loot = { { link = link(2318, "Light Leather"), guid = cguid(6, "B1") } }
fire("LOOT_OPENED"); fire("LOOT_CLOSED")
check("skinning separate", DBCollectorData.skinl[6].n == 1 and DBCollectorData.loot["c:6"].n == 1 and DBCollectorData.loot["c:6"].i[2318] == nil)
-- (audit 2026-12-13) a fresh corpse looted right after skinning is kill loot, not skinning
fire("UNIT_SPELLCAST_SUCCEEDED", "player", nil, 8613)
loot = { { link = link(2318, "Light Leather"), guid = cguid(6, "B1") } }
fire("LOOT_OPENED"); fire("LOOT_CLOSED")                       -- (the same corpse again: counted once)
loot = { { link = link(25, "Worn Shortsword"), guid = cguid(8888, "B9") } }
fire("LOOT_OPENED"); fire("LOOT_CLOSED")
check("loot right after a skin is kill loot", DBCollectorData.loot["c:8888"] and DBCollectorData.loot["c:8888"].n == 1 and DBCollectorData.skinl[8888] == nil)
DBCollectorData.loot["c:8888"], DBCollectorData.gold[8888], DBCollectorData.sp["c:8888"] = nil, nil, nil
for k in pairs(DBCollectorData.pend) do if k:find("8888", 1, true) then DBCollectorData.pend[k] = nil end end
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
check("R-4: where the player stood (hz) is kept for the upload",
  DBCollector:Nav({ v = 1, by = "EverArrow", walls = {}, hz = { c6 = { { i = 0, x = 1, y = 2, z = 3, n = 1 } } }, avoid = { 1 } }) == true
  and DBCollectorData.nav.hz.c6[1].z == 3 and DBCollectorData.nav.avoid == nil)
check("farming loops set by hand (froute) are kept for the upload",
  DBCollector:Nav({ v = 1, by = "EverArrow", froute = { ["2770:85:1"] = { i = 0, n = { 1, 2, 0 }, t = 1 } } }) == true
  and DBCollectorData.nav.froute["2770:85:1"].t == 1)
check("R-14: NPCs seen / not found / at a new spot are kept for the upload",
  DBCollector:Nav({ v = 1, by = "EverArrow", npcok = { c5 = { { 0, 1, 2, 1 } } }, npcmiss = { c6 = { ["0:5:5"] = { abcdef0123 = 1798000000 } } },
    nspawn = { c7 = { { i = 0, x = 1, y = 2 } } } }) == true
  and DBCollectorData.nav.npcok.c5[1][4] == 1 and DBCollectorData.nav.npcmiss.c6["0:5:5"].abcdef0123 and DBCollectorData.nav.nspawn.c7[1].y == 2)
check("R-12: timed boat rides (ship) are kept for the upload",
  DBCollector:Nav({ v = 1, by = "EverArrow", ship = { ["302"] = { { s = 1798000000000, w = 1200, m = 3, realm = "R", at = 1798000100 } } } }) == true
  and DBCollectorData.nav.ship["302"][1].m == 3)
check("R-7: dungeon rooms (dg) are kept for the upload",
  DBCollector:Nav({ v = 1, by = "EverArrow", dg = { [36] = { at = { ["Mast Room"] = { c657 = 2 } }, go = { ["A>B"] = 1 } } }, trail = { 1 } }) == true
  and DBCollectorData.nav.dg[36].at["Mast Room"].c657 == 2 and DBCollectorData.nav.trail == nil)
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
-- (audit 2026-12-13) a whisperer who claims to upload ("C1") and acks doesn't make us drop our findings
sentMsgs = {}
fire("CHAT_MSG_ADDON", "DBCollector", "C1", "WHISPER", "Evil-Realm")
advance(11); advance(60)
local evilIds = {}
for _, m in ipairs(sentMsgs) do if m[3] == "WHISPER" and m[4] == "Evil-Realm" and m[2]:match("^[%w%-]+;") then evilIds[#evilIds + 1] = m[2]:match("^([%w%-]+);") end end
if #evilIds > 0 then fire("CHAT_MSG_ADDON", "DBCollector", "A|" .. table.concat(evilIds, ";"), "WHISPER", "Evil-Realm") end
check("a whispered 'I upload' + acks doesn't drop pending findings", count(DBCollectorData.pend) == pend)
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
-- (audit 2026-12-13) a whisper from someone never heard in the guild / group is not taken
for _, m in ipairs(w1) do fire("CHAT_MSG_ADDON", "DBCollector", m[2], "WHISPER", "Stranger-Realm") end
check("a stranger's whispered findings are not taken", next(DBCollectorData.relay or {}) == nil)
-- Sender is never heard on the guild channel here (logged in earlier): the roster says it's a guildmate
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
-- (audit 2026-12-13) a flood under one made-up id stops at the cap
local before = 0 for _, t in pairs(DBCollectorData.relay) do before = before + 1 end
local stored = 0
for i = 1, 3300 do if C.Relay.Store("floodfloodfl", "x|" .. i .. "|v") then stored = stored + 1 end end
check("one relayed id keeps at most 3000 rows", stored > 2800 and stored <= 3100 and C.Relay.Store("floodfloodfl", "x|99999|v") == false)
DBCollectorData.relay.floodfloodfl = nil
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

-- auction house: ruleset in the house key, every auction detail, scans kept with their time, sold auctions from mail
do
  Enum = { GameRule = { PvPRuleset = 1, RPRuleset = 2 } }
  local rules = { [1] = 1, [2] = 1 }                       -- RP-PvP
  C_GameRules = { GetGameRuleAsFloat = function(k) return rules[k] end, IsHardcoreActive = function() return false end }
  GetRealmName = function() return "Forever" end
  UnitFactionGroup = function() return "Horde" end
  local oldGUID = UnitGUID
  UnitGUID = function(u) if u == "player" then return "Player-6936-0A1B2C3D" end
    if u == "npc" then return "Creature-0-1-1-1-8661-0000000001" end return oldGUID(u) end
  ForeverDB = ForeverDB or {}; ForeverDB.nfac = { [8661] = "AH" }
  -- three auctions of item 2589 (one random-suffix variant), one bid-only auction of 2592
  local list = {
    { count = 5, minBid = 400, buyout = 500, bid = 0, owner = "Ann", item = 2589, tl = 4, link = "|Hitem:2589::::::::60|h" },
    { count = 1, minBid = 90, buyout = 120, bid = 100, owner = "Bob", item = 2589, tl = 2, link = "|Hitem:2589::::::::60|h" },
    { count = 2, minBid = 300, buyout = 400, bid = 0, owner = "Ann", item = 2589, tl = 3, link = "|Hitem:2589::::::::60|h" },
    { count = 1, minBid = 5000, buyout = 9000, bid = 0, owner = "Cy", item = 15210, tl = 1, link = "|Hitem:15210::::::1017::60|h" },
    { count = 1, minBid = 70, buyout = 0, bid = 0, owner = "Dee", item = 2592, tl = 2, link = "|Hitem:2592::::::::60|h" },
  }
  local asked = 0
  C_AuctionHouse = {
    ReplicateItems = function() asked = asked + 1 end,
    GetNumReplicateItems = function() return #list end,
    GetReplicateItemInfo = function(i) local a = list[i + 1]
      return "x", 1, a.count, 1, true, 1, 0, a.minBid, 1, a.buyout, a.bid, false, nil, a.owner, a.owner .. "-Forever", 0, a.item, true end,
    GetReplicateItemLink = function(i) return list[i + 1].link end,
    GetReplicateItemTimeLeft = function(i) return list[i + 1].tl end,
  }
  local C = DBCollector
  check("ah: ruleset read from the game rules", C:AuctionRules().ruleset == "RP-PvP" and C:AuctionRules().realmId == 6936)
  units.npc = { guid = "Creature-0-1-1-1-8661-0000000001" }
  fire("AUCTION_HOUSE_SHOW"); advance(4)
  check("ah: the collector asks for the house itself", asked == 1)
  fire("REPLICATE_ITEM_LIST_UPDATE"); advance(2)
  local key = "RP-PvP|Forever|6936|Neutral"
  local h = DBCollectorData.ah[key]
  local scan = h and h.scans and select(2, next(h.scans))
  check("ah: house key = ruleset | realm | realm id | side (goblin auctioneer = Neutral)", scan ~= nil)
  local rows = {}
  for r in (scan and scan.rows or ""):gmatch("[^,]+") do local f = {} for v in r:gmatch("[^:]+") do f[#f + 1] = v end rows[f[1]] = f end
  local r = rows["2589"]
  check("ah: per item min / median / qty / auctions / mean / max (per one item)", r and r[2] == "100" and r[3] == "120" and r[4] == "8"
    and r[5] == "3" and r[6] == tostring(math.floor(1020 / 8)) and r[7] == "200")
  check("ah: lowest bid, bid-only, bidded, sellers counted (names never kept), time left", r and r[10] == "80" and r[11] == "0"
    and r[12] == "1" and r[13] == "2" and r[14] == "0.1.1.1" and not (scan.rows:find("Ann") or scan.rows:find("Bob")))
  check("ah: random-suffix variants apart", rows["15210.1017"] ~= nil and rows["15210"] == nil)
  check("ah: bid-only auctions kept", rows["2592"] and rows["2592"][2] == "70" and rows["2592"][11] == "1")
  check("ah: scan carries version, row and auction counts", scan.v == 2 and scan.n == 3 and scan.a == 5)
  -- EyeKneed's hand-in right after the collector's own reading is not kept twice
  check("ah: EyeKneed's copy of the same scan skipped", C:Auction({ key = key, t = time(), by = "EyeKneed", rows = { { 2589, 100, 120, 8, 3 } } }) == false)
  -- another addon asks the game (EyeKneed's own scan) 4 h later: the collector reads that list too
  advance(4 * 3600); C:TakeOver("ah", function() return true end); asked = 0
  fire("AUCTION_HOUSE_SHOW"); advance(4)
  check("ah: with EyeKneed scanning the collector doesn't ask", asked == 0)
  fire("REPLICATE_ITEM_LIST_UPDATE"); advance(2)
  local n = 0 for _ in pairs(h.scans) do n = n + 1 end
  check("ah: reads EyeKneed's list too; both scans kept with their times", n == 2)
  -- a different rule set never shares a house
  rules[1], rules[2] = 0, 0
  check("ah: Normal realm = another house", select(1, C:AuctionHouseKey(8661)) == "Normal|Forever|6936|Neutral")
  C.takeover.ah = nil
  -- finished auctions from the mailbox
  GetInboxNumItems = function() return 2 end
  GetInboxInvoiceInfo = function(i) if i == 1 then return "seller", "Copper Bar", "Zed", 4500, 5000, 120, 225, 0, 0, 0, 20 end
    return "buyer", "Linen Cloth", "Ann", 300, 300, 0, 0, 0, 0, 0, 10 end
  GetInboxHeaderInfo = function() return nil, nil, "Auction House", "x", 0, 0, 29.5 end
  fire("MAIL_INBOX_UPDATE"); fire("MAIL_INBOX_UPDATE")
  local sold = DBCollectorData.ahsold["Normal|Forever|6936"]
  local m = 0 for _, e in pairs(sold or {}) do m = m + 1 end
  check("ah: sold / won auctions from mail, once each, buyer / seller names not kept", m == 2
    and not (function() for _, e in pairs(sold) do if e.name == "Zed" or e.who then return true end end end)())
  -- the sync tool's receipt wipes what reached the server (scans + sales up to that time) - only together with a clear
  -- (independent review 2026-12-13: without one, or with a copy saved after the upload, the scans stay)
  local h2 = DBCollectorData.ah["RP-PvP|Forever|6936|Neutral"]
  local newest = 0 for t in pairs(h2.scans) do if t > newest then newest = t end end
  local oldest = newest for t in pairs(h2.scans) do if t < oldest then oldest = t end end
  local all = 0 for _ in pairs(h2.scans) do all = all + 1 end
  local saveD = {} for k, v in pairs(DBCollectorData) do saveD[k] = v end
  DBCollectorData.saved = DBCollectorData.saved or 12345
  DBCollectorSent = { [DBCollectorData.id] = { e = DBCollectorData.epoch, ah = oldest } }
  C.ApplyReceipt()
  local left = 0 for _ in pairs(h2.scans) do left = left + 1 end
  check("ah: a receipt without clear keeps the scans", left == all and all >= 2)
  DBCollectorSent = { [DBCollectorData.id] = { e = DBCollectorData.epoch, s = DBCollectorData.saved - 1, clear = true, ah = time() + 10 } }
  C.ApplyReceipt()
  left = 0 for _ in pairs(h2.scans) do left = left + 1 end
  check("ah: a /reload after the upload (another copy) keeps the scans and the batch", left == all and DBCollectorData.epoch == saveD.epoch)
  DBCollectorSent = { [DBCollectorData.id] = { e = DBCollectorData.epoch, s = DBCollectorData.saved, clear = true, ah = time() + 10 } }
  C.ApplyReceipt()
  left = 0 for _ in pairs(h2.scans) do left = left + 1 end
  check("ah: everything uploaded = sales gone, only each house's newest scan stays (marked sent) for addons",
    left == 1 and h2.scans[newest] and h2.scans[newest].sent == true and next(DBCollectorData.ahsold) == nil and DBCollectorData.epoch == saveD.epoch + 1)
  for k, v in pairs(saveD) do if k ~= "ah" and k ~= "ahsold" then DBCollectorData[k] = v end end    -- the rest of the tests go on
  DBCollectorData.cleared = nil
  local latest = C:LatestAuction("RP-PvP|Forever|6936|Neutral")
  check("ah: LatestAuction parses the newest scan", latest and latest.t == newest and latest.items[2589] and latest.items[2589][1] == 100
    and latest.items["15210.1017"] ~= nil)
  DBCollectorSent = nil
  AUCTION_DONE = true
end

-- dungeon runs + XP per kill (v6)
do
  local C = DBCollector
  INST = nil
  function IsInInstance() if INST then return true, "party" end return false, "none" end
  function GetInstanceInfo() return "Wailing Caverns", "party", 1, "Normal", 5, 0, false, 43 end
  function GetNumGroupMembers() return 3 end
  local rested = 400
  function GetXPExhaustion() return rested end
  COMBATLOG_XPGAIN_FIRSTPERSON = "%s dies, you gain %d experience."
  units.target = { guid = "Creature-0-1-43-1-3840-0000AA", name = "Druid of the Fang", lvl = 19 }
  fire("PLAYER_TARGET_CHANGED")
  units.player = { lvl = 20 }
  INST = true
  fire("PLAYER_ENTERING_WORLD")
  local r = C:CurrentRun()
  check("run: starts on entering a dungeon (map, name, level, group)", r and r.m == 43 and r.n == "Wailing Caverns" and r.g == 3 and r.inAt)
  advance(90)
  fire("CHAT_MSG_COMBAT_XP_GAIN", "Druid of the Fang dies, you gain 120 experience. (+40 exp Rested bonus)")
  rested = 0
  fire("CHAT_MSG_COMBAT_XP_GAIN", "Druid of the Fang dies, you gain 80 experience.")
  local kx = DBCollectorData.kxp[3840]
  check("kxp: XP per kill by level:group, rested bonus kept apart", kx and kx["20:3"] and kx["20:3"].n == 2 and kx["20:3"].s == 200 and kx["20:3"].r == 40)
  loot = { { guid = "Creature-0-1-43-1-3840-0000AA", money = true, txt = "1 Silver 5 Copper" },
           { guid = "Creature-0-1-43-1-3840-0000AA", link = link(6446, "Snakeskin Bag"), qty = 1 } }
  fire("LOOT_OPENED"); fire("LOOT_CLOSED"); fire("LOOT_OPENED"); fire("LOOT_CLOSED")
  check("run: coin + items looted inside, each slot once", r.cp == 105 and r.it[6446] == 1)
  fire("ENCOUNTER_END", 585, "Lady Anacondra", 1, 3, 1)
  fire("ENCOUNTER_END", 586, "Lord Cobrahn", 1, 3, 0)
  fire("BOSS_KILL", 585, "Lady Anacondra")
  fire("QUEST_TURNED_IN", 914, 2500, 1500)
  fire("PLAYER_DEAD")
  check("run: boss kills with time (wipes ignored), quests, deaths", r.b[585] and r.b[586] == nil and r.last == 585 and r.qxp == 2500 and r.qc == 1500 and r.dd == 1)
  check("run: kills + XP", r.k == 2 and r.xp == 200 and r.rb == 40)
  INST = nil
  fire("ZONE_CHANGED_NEW_AREA")
  check("run: still open right after leaving", C:CurrentRun() == r and r.out ~= nil)
  advance(16 * 60)
  local key
  for k in pairs(DBCollectorData.drun) do key = k end
  check("run: closed 15 min after leaving, saved in drun", C:CurrentRun() == nil and key and DBCollectorData.drun[key].act >= 90 and DBCollectorData.drun[key].lv0 == 20 and DBCollectorData.drun[key].inAt == nil)
  units.target, units.player = nil, nil
end

-- v7: gossip gifts + soft-interact objects
do
  local oldG = UnitGUID
  UnitGUID = function(u) if u == "npc" then return "Creature-0-1-1-1-3616-0" end return oldG(u) end
  units.npc = { guid = "Creature-0-1-1-1-3616-0", name = "Onu", lvl = 55 }
  fire("GOSSIP_SHOW")
  hooks.SelectOption(1)
  fire("CHAT_MSG_LOOT", "You receive item: |cffffffff|Hitem:282337::::::::55:::::|h[Befouled Water Globe]|h|r.")
  check("gift: item after a gossip pick", DBCollectorData.gift.c3616 and DBCollectorData.gift.c3616[282337] == 1)
  hooks.SelectOption(1); fire("MERCHANT_SHOW")
  fire("CHAT_MSG_LOOT", "You receive item: |cffffffff|Hitem:159::::::::55:::::|h[Refreshing Spring Water]|h|r.")
  check("gift: a purchase after opening the shop is not a gift", DBCollectorData.gift.c3616[159] == nil)
  hooks.SelectOption(1); advance(10)
  fire("CHAT_MSG_LOOT", "You receive item: |cffffffff|Hitem:160::::::::55:::::|h[Something]|h|r.")
  check("gift: too late is not a gift", DBCollectorData.gift.c3616[160] == nil)
  units.softinteract = { guid = "GameObject-0-1-1-1-700001-0", name = "Shen'dralar Vault Switch" }
  fire("PLAYER_SOFT_INTERACT_CHANGED", nil, "GameObject-0-1-1-1-700001-0")
  check("soft interact: object spot + name", DBCollectorData.sp["o:700001"] and DBCollectorData.obj[700001] and DBCollectorData.obj[700001][1] == "Shen'dralar Vault Switch")
  -- (audit 2026-12-13) a gossip object is named by its own name, not by whatever the soft target is
  units.softinteract = { guid = "GameObject-0-1-1-1-700009-0", name = "Mailbox" }
  UnitGUID = function(u) if u == "npc" then return "GameObject-0-1-1-1-700002-0" end return oldG(u) end
  units.npc = { guid = "GameObject-0-1-1-1-700002-0", name = "Ancient Shrine" }
  fire("GOSSIP_SHOW")
  check("gossip object keeps its own name", DBCollectorData.obj[700002] and DBCollectorData.obj[700002][1] == "Ancient Shrine")
  -- an innkeeper's gossip, then corpse loot / a roll: not a gift; a "x5" hand-over counts 5
  UnitGUID = function(u) if u == "npc" then return "Creature-0-1-1-1-6929-0" end return oldG(u) end
  units.npc = { guid = "Creature-0-1-1-1-6929-0", name = "Innkeeper Gryshka", lvl = 30 }
  fire("GOSSIP_SHOW"); hooks.SelectOption(1); fire("CONFIRM_BINDER")
  fire("CHAT_MSG_LOOT", "You receive item: |cffffffff|Hitem:4306::::::::55:::::|h[Silk Cloth]|h|r.")
  check("gift: setting your hearthstone isn't a hand-over", not (DBCollectorData.gift.c6929 or {})[4306])
  hooks.SelectOption(1); fire("LOOT_OPENED"); fire("LOOT_CLOSED")
  fire("CHAT_MSG_LOOT", "You receive item: |cffffffff|Hitem:4306::::::::55:::::|h[Silk Cloth]|h|r.")
  check("gift: an item after a loot window isn't a hand-over", not (DBCollectorData.gift.c6929 or {})[4306])
  hooks.SelectOption(1)
  fire("CHAT_MSG_LOOT", "You receive loot: |cffffffff|Hitem:4306::::::::55:::::|h[Silk Cloth]|h|r.")
  check("gift: a 'You receive loot' line (corpse, roll) isn't a hand-over", not (DBCollectorData.gift.c6929 or {})[4306])
  hooks.SelectOption(1)
  fire("CHAT_MSG_LOOT", "You receive item: |cffffffff|Hitem:4306::::::::55:::::|h[Silk Cloth]|h|rx5.")
  check("gift: a stack counts its size", (DBCollectorData.gift.c6929 or {})[4306] == 5)
  units.npc = nil; UnitGUID = oldG
  units.softinteract = nil
end

-- (Ivy #10) install check
do
  local addons = { ForeverDB = { v = "2026.12.13.300", on = 1 }, ForeverDB_Collector = { v = "2026.12.13.300", on = 1 },
    Questicus = { v = "1", on = 1, deps = { "ForeverDB" }, opt = { "ForeverDB_Nav" } } }
  local order = { "ForeverDB", "ForeverDB_Collector", "Questicus" }
  local oldBuild = GetBuildInfo
  GetNumAddOns = function() return #order end
  GetAddOnInfo = function(x)
    local name = type(x) == "number" and order[x] or x
    if not addons[name] then return name, name, "", false, "MISSING" end
    return name, name, "", true, nil
  end
  GetAddOnEnableState = function(_, name) return addons[name] and addons[name].on * 2 or 0 end
  GetAddOnMetadata = function(name, f) return f == "Version" and addons[name] and addons[name].v or nil end
  GetAddOnDependencies = function(i) local a = addons[order[i]]; return unpack(a.deps or {}) end
  GetAddOnOptionalDependencies = function(i) local a = addons[order[i]]; return unpack(a.opt or {}) end
  local iss = C:CheckInstall(true)
  check("install check: an optional folder that isn't installed is fine", #iss == 0)
  addons.Questicus.deps = { "ForeverDB", "ForeverDB_Nav" }
  iss = C:CheckInstall(true)
  check("install check: a missing ForeverDB_Nav another addon requires is named", #iss == 1 and iss[1]:find("Questicus uses ForeverDB_Nav"))
  local said = 0
  local real = DEFAULT_CHAT_FRAME.AddMessage
  DEFAULT_CHAT_FRAME.AddMessage = function(self, m) said = said + 1; return real(self, m) end
  C:CheckInstall(true)
  DEFAULT_CHAT_FRAME.AddMessage = real
  check("install check: the same problems aren't said again at the next /reload", said == 0)
  check("install check: its memory isn't in the uploaded data", DBCollectorData.installSaid == nil and DBCollectorData.installAt == nil
    and type(DBCollectorLocal) == "table" and DBCollectorLocal.installSaid)
  addons.ForeverDB_Nav = { v = "x", on = 1 }
  check("install check: all in place = nothing said", #C:CheckInstall(true) == 0)
  addons.ForeverDB.v = "2026.12.12.200"
  iss = C:CheckInstall(true)
  check("install check: folders from different builds", #iss == 1 and iss[1]:find("different builds"))
  addons.ForeverDB.v = "2026.12.13.300"; addons.ForeverDB.on = 0
  iss = C:CheckInstall(true)
  check("install check: ForeverDB switched off", #iss == 1 and iss[1]:find("switched off"))
  addons.ForeverDB = nil
  GetBuildInfo = function() return "1.15.7", "1" end
  iss = C:CheckInstall(true)
  check("install check: the wrong game and a missing ForeverDB", #iss == 2 and iss[1]:find("1.15.7") and iss[2]:find("isn't installed"))
  GetBuildInfo = oldBuild
  GetNumAddOns, GetAddOnInfo, GetAddOnEnableState, GetAddOnMetadata, GetAddOnDependencies, GetAddOnOptionalDependencies = nil, nil, nil, nil, nil, nil
end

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
