-- minimal WoW mock to exercise ForeverDB_Collector/BugReport.lua (run: lua5.1 tests/bugreport_test.lua ForeverDB_Collector/BugReport.lua)
local path = arg[1] or "ForeverDB_Collector/BugReport.lua"
local T = 1000
function time() return 1800000000 + math.floor(T) end
function date(fmt, t) return os.date(fmt, t) end
local fails = 0
local function check(name, cond) if not cond then fails = fails + 1 end print((cond and "ok   " or "FAIL ") .. name) end

-- widgets that remember text / shown / checked; every other method does nothing
local frames = {}
local function widget(kind, name)
  local w = { kind = kind, name = name, shown = true, text = "", ev = {}, scripts = {} }
  local m = {
    SetText = function(self, t) self.text = t end, GetText = function(self) return self.text end,
    SetFrameStrata = function(self, v) self.strata = v end, SetToplevel = function(self, v) self.toplevel = v end,
    SetFrameLevel = function(self, v) self.level = v end, GetFrameLevel = function(self) return rawget(self, "level") or 5 end,
    Raise = function(self) self.raised = (rawget(self, "raised") or 0) + 1 end,
    Show = function(self) self.shown = true end, Hide = function(self) self.shown = false; if self.scripts.OnHide then self.scripts.OnHide(self) end end,
    IsShown = function(self) return self.shown end,
    SetChecked = function(self, v) self.checked = v end, GetChecked = function(self) return self.checked end,
    RegisterEvent = function(self, e) self.ev[e] = true end, UnregisterAllEvents = function(self) self.ev = {} end,
    SetScript = function(self, k, fn) self.scripts[k] = fn end,
    CreateFontString = function() return widget("FontString") end,
    GetStringHeight = function() return 40 end,
    GetVerticalScroll = function() return 0 end, GetHeight = function() return 100 end,
    Disable = function(self) self.disabled = true end, Enable = function(self) self.disabled = false end,
  }
  return setmetatable(w, { __index = function(_, k) return m[k] or function() end end })
end
UIParent = widget("Frame")
function CreateFrame(kind, name) local f = widget(kind, name); if name then _G[name] = f end; frames[#frames + 1] = f; return f end
UISpecialFrames = {}
local timers = {}
C_Timer = { After = function(d, fn) timers[#timers + 1] = { T + d, fn } end }
local function advance(dt) T = T + dt
  local i = 1
  while i <= #timers do if timers[i][1] <= T then local fn = timers[i][2]; table.remove(timers, i); fn() else i = i + 1 end end
end
local function fire(ev, ...) for _, f in ipairs(frames) do if f.ev[ev] and f.scripts.OnEvent then f.scripts.OnEvent(f, ev, ...) end end end
local chat = {}
DEFAULT_CHAT_FRAME = { AddMessage = function(_, m) chat[#chat + 1] = m; print("  [chat] " .. m) end }
SlashCmdList = {}
function GetBuildInfo() return "1.60.1", "71309", "Dec 1 2026", 11507 end
function GetLocale() return "enUS" end
function GetRealmName() return "Forever" end
function UnitClass() return "Warrior", "WARRIOR" end
function UnitRace() return "Orc", "Orc" end
function UnitLevel() return 23 end
function UnitName() return "Grimtusk" end
function UnitFactionGroup() return "Horde" end
function InCombatLockdown() return false end
function IsInRaid() return false end
function IsInGroup() return true end
function GetFramerate() return 60.4 end
function GetRealZoneText() return "The Barrens" end
function GetSubZoneText() return "Crossroads" end
C_Map = { GetBestMapForUnit = function() return 1413 end, GetPlayerMapPosition = function() return { GetXY = function() return 0.5212, 0.3004 end } end }
local addons = {
  { "Questicus", "|cff4fd1c5Questicus|r", { Version = "0.9.41", Author = "Fatedfr" } },
  { "Questicus_deDE", "Questicus - German", { Author = "Fatedfr" } },
  { "Details", "Details!", { Version = "1.2", Author = "Tercio" } },
  { "CCPlates", "CCPlates", { Version = "r38", ["X-CommandCenter-Module"] = "1" } },
  { "Bartender4", "Bartender4", { Version = "4.1" }, false },
}
C_AddOns = {
  GetNumAddOns = function() return #addons end,
  GetAddOnInfo = function(i) return addons[i][1], addons[i][2] end,
  GetAddOnMetadata = function(name, f) for _, a in ipairs(addons) do if a[1] == name then return a[3][f] end end end,
  IsAddOnLoaded = function(name) for _, a in ipairs(addons) do if a[1] == name then return a[4] ~= false end end end,
}
local cvars = { screenshotFormat = "tga" }
C_CVar = { GetCVar = function(k) return cvars[k] end, SetCVar = function(k, v) cvars[k] = v end }
local snapped = 0
function Screenshot() snapped = snapped + 1 end
local handler = function(msg) return "default:" .. tostring(msg) end
function geterrorhandler() return handler end
function seterrorhandler(fn) handler = fn end
function debugstack() return "Interface/AddOns/Questicus/Arrow.lua:120: in function <...>\n[C]: ?" end
local reloaded = false
function ReloadUI() reloaded = true end

-- load as the game does
assert(loadfile(path))("ForeverDB_Collector", {})
local B = ForeverDBBugReport
check("global API", type(B) == "table" and type(B.Open) == "function" and B.version == 2)
check("slash commands /fdbbug and /bugreport", SLASH_FDBBUG1 == "/fdbbug" and SLASH_FDBBUG2 == "/bugreport" and type(SlashCmdList.FDBBUG) == "function")
fire("ADDON_LOADED", "ForeverDB_Collector")
check("saved variable made", type(ForeverDBBugs) == "table" and type(ForeverDBBugs.reports) == "table")

-- errors are noted and still reach the previous handler
local passed = handler("Interface/AddOns/Questicus/Arrow.lua:120: attempt to index nil")
check("error handler wrapped, previous one still runs", passed == "default:Interface/AddOns/Questicus/Arrow.lua:120: attempt to index nil")
handler("Interface/AddOns/Questicus/Arrow.lua:120: attempt to index nil")
check("same error counted, not repeated", #B.errors == 1 and B.errors[1].n == 2 and B.errors[1].a == "Questicus")
fire("ADDON_ACTION_BLOCKED", "CCPlates", "SetAttribute()")
check("blocked actions noted with the addon", #B.errors == 2 and B.errors[2].a == "CCPlates" and B.errors[2].k == "blocked")

-- the addon list: Fatedfr's addons to pick from, every loaded one in the report
local all, family = B.AddonList()
local names = {}
for _, a in ipairs(family) do names[#names + 1] = a.folder end
check("picker lists Fatedfr's addons only (no language packs, no others)", table.concat(names, ",") == "CCPlates,Questicus")
check("picker shows titles without colour codes", family[2].title == "Questicus")
check("report's addon list: loaded addons with versions, Fatedfr's marked", table.concat(all, "|") == "Questicus 0.9.41 *|Questicus_deDE *|Details 1.2|CCPlates r38 *")

-- login: /bug only when free
fire("PLAYER_LOGIN")
advance(3)
check("/bug taken when no other addon has it", SLASH_FDBBUG3 == "/bug")

-- open, screenshot, a Print Screen picture, submit
B:Open("questicus")
local win = ForeverDBBugWindow
check("window opens with the addon picked (any letter case)", win.shown and win.addonBtn.text == "Questicus")
check("window sits on the top layer, above other addons' windows, and comes to the front", win.strata == "TOOLTIP" and win.toplevel == true and (rawget(win, "raised") or 0) >= 1)
win.addonBtn.scripts.OnClick()
check("addon picker list on the top layer too, above the window", ForeverDBBugReport.picker.strata == "TOOLTIP" and ForeverDBBugReport.picker.level > win.level and ForeverDBBugReport.picker.shown)
ForeverDBBugReport.picker:Hide()
win.titleBox:SetText("Arr")
B:Submit()
check("too short a title is refused", #ForeverDBBugs.reports == 0 and win.status.text:find("title"))
win.titleBox:SetText("Arrow points through the wall")
win.textBox:SetText("In Ragefire the arrow points into the rock wall instead of the tunnel.")
B:Snap()
check("window hides for the screenshot, format switched to JPG", not win.shown and cvars.screenshotFormat == "jpg")
advance(0.2)
check("screenshot taken", snapped == 1)
fire("SCREENSHOT_SUCCEEDED")
check("window back, format put back, picture in the report", win.shown and cvars.screenshotFormat == "tga" and win.shotLabel.text == "Screenshots: 1 of 3")
T = T + 30
fire("SCREENSHOT_SUCCEEDED")            -- the player pressed Print Screen
check("a Print Screen picture can be added", win.lastBtn.shown and win.lastBtn.text:find("just took"))
win.lastBtn.scripts.OnClick()
check("added", win.shotLabel.text == "Screenshots: 2 of 3")
win.sevBtns[3].scripts.OnClick()
win.nameCheck:SetChecked(true)
B:Submit()
local r = ForeverDBBugs.reports[1]
check("report saved", r and #r.id == 12 and r.addon == "Questicus" and r.sev == 3 and r.title == "Arrow points through the wall")
check("two screenshots with their file times", #r.shots == 2 and r.shots[1].name:match("^%d%d%d%d%d%d_%d%d%d%d%d%d$") and r.shots[2].t > r.shots[1].t)
check("context: game, place, character", r.ctx.game:find("1.60.1") and r.ctx.zone == "The Barrens" and r.ctx.x == 52.1 and r.ctx.map == 1413 and r.ctx.class == "WARRIOR" and r.ctx.level == 23)
check("character name only when ticked", r.ctx.character == "Grimtusk")
check("errors in the report, newest first", #r.ctx.errors == 2 and r.ctx.errors[1].k == "blocked" and r.ctx.errors[2].a == "Questicus")
check("done page says how it goes out (no sync app yet: link)", win.done.shown and win.doneText.text:find("ForeverDB Sync") and win.link.shown)

-- receipts from ForeverDB Sync
DBCollectorBugsSent = { [r.id] = 42 }
B.ApplyReceipts()
check("receipt: report moved to arrived with its ticket", #ForeverDBBugs.reports == 0 and ForeverDBBugs.done[1].ticket == 42 and chat[#chat]:find("ticket #42"))

-- a second report without the name; errors from the last session ride along after logout
fire("PLAYER_LOGOUT")
check("this session's errors kept for the next, with their addon's version", #ForeverDBBugs.lastErrors == 2 and ForeverDBBugs.lastErrors[2].v == "0.9.41")
for i = #B.errors, 1, -1 do table.remove(B.errors, i) end         -- a new session
addons[1][3].Version = "0.9.42"                                    -- Questicus was updated since
addons[4][4] = false                                               -- CCPlates is switched off now
-- BugGrabber: one error from this session, one from 3 days ago
BugGrabber = { GetSessionId = function() return 7 end, GetDB = function() return {
  { message = "Interface/AddOns/EverArrow/Nav.lua:12: old one", stack = "", counter = 1077, session = 4, time = "2026/12/07 07:06:00" },
  { message = "Interface/AddOns/Questicus/Route.lua:5: new one", stack = "", counter = 2, session = 7, time = "2026/12/10 17:00:00" } } end }
B:Open()
check("/bug without an addon opens the start page: My reports / Report a bug", win.home.shown and not win.page.shown and win.mineBtn.shown and win.newBtn.text == "Report a bug" and not win.back.shown)
win.newBtn.scripts.OnClick()
check("Report a bug: the form, empty, with a Back button", win.page.shown and not win.home.shown and win.back.shown and win.titleBox.text == "" and win.addonBtn.text == "Not sure / other")
win.titleBox:SetText("Bags don't open")
win.textBox:SetText("Pressing B does nothing after a /reload.")
B:Submit()
local r2 = ForeverDBBugs.reports[1]
check("second report: no addon picked, no name", r2.addon == "" and r2.ctx.character == nil and r2.sev == 2)
local byA = {}
for _, e in ipairs(r2.ctx.errors) do byA[(e.a or "?") .. (e.old and ":old" or "")] = e end
check("last session's errors marked", byA.Questicus.prev == true and byA.CCPlates.prev == true)
check("an addon updated since the error: flagged with both versions", byA.Questicus.vOld == true and byA.Questicus.v == "0.9.41" and byA.Questicus.vNow == "0.9.42")
check("an addon switched off now: flagged", byA.CCPlates.off == true)
check("BugGrabber: this session's error is fresh, an earlier session's is old with its time", byA["?"] == nil
  and r2.ctx.errors[1].m:find("new one") and not r2.ctx.errors[1].old and byA["EverArrow:old"].when == "2026/12/07 07:06:00")
check("old errors come last", r2.ctx.errors[#r2.ctx.errors].old == true)
BugGrabber = nil
win.reload.scripts.OnClick()
check("reload button", reloaded)

-- My reports (2026-12-12): news from ForeverDB Sync (BugNews.lua), answers / thanks / read queued for it
local d = ForeverDBBugs
DBCollectorBugNewsAt = time() - 5
DBCollectorBugNews = {
  [42] = { s = "need-info", u = 2, t = "Arrow points through the wall", r = d.done[1].id, th = false, up = time() - 600, m = {
    { w = "d", k = "status", x = "need-info", at = time() - 600, f = 0 },
    { w = "d", k = "msg", x = "Which floor? |cffff0000red|r |TInterface\\Icons\\x:0|t", at = time() - 600, f = 0 } } },
  [17] = { s = "fixed", u = 0, t = "Old tooltip bug", r = "", th = false, up = time() - 86400 * 3, m = { { w = "d", k = "msg", x = "Fixed!", at = time() - 86400 * 3, f = 0 } } },
}
check("unread answers counted from the news", B:Unread() == 2 and B.UnreadOf(42) == 2 and B.UnreadOf(17) == 0)
local count
ForeverDBBugButton = { SetCount = function(_, n) count = n end }
B.NotifyCount()
check("the blue bug gets the number", count == 2)
B:Open()
check("start page: My reports shows the number, a note says there's news", win.mineBtn.text:find("2 new") and win.homeNote.text:find("news on your reports"))
win.mineBtn.scripts.OnClick()
check("My reports: every report with its status and new answers", win.mine.shown and win.rows[1].shown and win.rows[1].left.text:find("Bags don't open") and win.rows[1].right.text:find("Waiting")
  and win.rows[2].left.text:find("#42") and win.rows[2].right.text:find("Need more info") and win.rows[2].right.text:find("2 new")
  and win.rows[3].left.text:find("#17") and win.rows[3].right.text:find("Fixed") and not win.rows[4].shown)
check("a waiting report can't be opened (no ticket yet)", rawget(win.rows[1], "ticket") == nil and rawget(win.rows[2], "ticket") == 42)
win.rows[2].scripts.OnClick(win.rows[2])
check("a report: its conversation and the ask for more info", win.view.shown and win.title.text:find("#42") and win.vStatus.text:find("needs more info") and win.vConvo.text:find("Which floor"))
DBCollectorBugNews[99] = { s = "|cffff0000odd|r", u = 0, t = "Odd status", m = {} }
B:Mine()
local oddRow
for i = 1, 12 do if win.rows[i].shown and win.rows[i].left.text:find("#99") then oddRow = win.rows[i] end end
check("a status from the news can't colour the list either", oddRow and oddRow.right.text:find("||cffff0000odd||r"))
DBCollectorBugNews[99] = nil
B:View(42)
check("others' text can't colour / draw in the window (| doubled)", win.vConvo.text:find("||cffff0000red||r") and win.vConvo.text:find("||TInterface"))
check("read: its number goes at once, the read goes to the app, the bug's number follows", B:Unread() == 0 and count == 0 and #d.out == 1 and d.out[1].k == "seen" and d.out[1].t == 42)
check("the read carries the time of the newest message shown (m), queued now (at)", d.out[1].m == time() - 600 and d.out[1].at == time())
check("read time here is at least the newest message's (a PC clock behind the server's still counts it read)", d.seen[42] >= time())
check("no Thanks on a report that isn't fixed", not win.vThanks.shown)
B:Answer()
check("an empty answer is refused", #d.out == 1 and win.vMsg.text:find("Write your answer"))
win.answerBox:SetText("The bottom floor, right after the lift.")
B:Snap()
advance(0.2)
fire("SCREENSHOT_SUCCEEDED")
check("a screenshot for the answer (window back on the report); an older screenshot's 4-second timer doesn't cancel it", win.view.shown and win.vShotLabel.text == "Screenshots: 1 of 3" and #ForeverDBBugs.reports == 1)
B:Answer()
local o = d.out[2]
check("answer queued for ForeverDB Sync with its screenshot", o and o.k == "reply" and o.t == 42 and o.x == "The bottom floor, right after the lift." and #o.shots == 1 and #o.id == 12)
check("answer shown as waiting, box emptied, reload offered", win.vConvo.text:find("on its way") and win.answerBox.text == "" and win.vReload.shown and not win.vStatus.text:find("needs more info"))
win.back.scripts.OnClick()
check("Back from a report: My reports", win.mine.shown and not win.view.shown)
win.rows[3].scripts.OnClick(win.rows[3])
check("a fixed report: Say thanks", win.view.shown and win.vThanks.shown)
B:Thanks(); B:Thanks()
local th = 0
for _, x in ipairs(d.out) do if x.k == "thanks" then th = th + 1 end end
check("thanks queued once, button gone", th == 1 and not win.vThanks.shown)
check("reading a report with nothing new queues nothing", #d.out == 3)
-- the app sent them: they leave the queue at the next login
DBCollectorBugsOutDone = { [d.out[1].id] = true, [d.out[2].id] = true }
B.ApplyOutDone()
check("sent items leave the queue, the rest wait", #d.out == 1 and d.out[1].k == "thanks")
-- /reload before the server heard about the read: the app wrote the file again, still with u = 2 (review-1 #4)
DBCollectorBugNewsAt = time() + 50; T = T + 60
check("after a /reload with the same messages, a report you read stays read", B:Unread() == 0)
-- a later news file without new answers: still read
DBCollectorBugNews[42].u = 0
check("nothing new after the app caught up", B:Unread() == 0)
-- newer news (the developer answered again after you read it)
T = T + 200; DBCollectorBugNewsAt = time()
DBCollectorBugNews[42].u = 1
table.insert(DBCollectorBugNews[42].m, { w = "d", k = "msg", x = "Thanks - fixed in the next update.", at = time() - 10, f = 0 })
check("a newer answer counts again", B:Unread() == 1)
-- /bug mine, /bug new
SlashCmdList.FDBBUG("mine")
check("/bug mine opens My reports", win.mine.shown)
SlashCmdList.FDBBUG("new")
check("/bug new opens the form", win.page.shown)
-- the login line
chat = {}
fire("PLAYER_LOGIN"); advance(13)
check("login: says there's news", table.concat(chat, "\n"):find("news on your bug reports") or table.concat(chat, "\n"):find("needs more info"))
check("login: no old-app line while the app is new", not table.concat(chat, "\n"):find("older than 1.0.26"))
-- an addon update reset BugNews.lua, but a new app wrote news here before: not "older" (review-2 #4)
local savedAt, savedSync = DBCollectorBugNewsAt, DBCollectorSync
DBCollectorBugNewsAt, DBCollectorSync = 0, time()
check("BugNews.lua reset by an addon update after a new app wrote it: not called old", not B.OldApp())
-- an older ForeverDB Sync (no BugNews.lua from it ever) can't send answers: the game says so (user, 2026-12-12)
ForeverDBBugs.newApp = nil
DBCollectorBugNewsAt = nil
DBCollectorBugNews[42].u = 0                 -- (news would come first on the start page)
B:Open()
check("old app: the start page says answers wait for its update", B.OldApp() and win.homeNote.text:find("older than 1.0.26"))
chat = {}
fire("PLAYER_LOGIN"); advance(13)
check("old app: a line in chat at login", table.concat(chat, "\n"):find("older than 1.0.26"))
DBCollectorBugNewsAt, DBCollectorSync = savedAt, savedSync
ForeverDBBugButton = nil
DBCollectorBugNews = nil

-- combat: opens after the fight
InCombatLockdown = function() return true end
win:Hide()
B:Open()
check("not in combat", not win.shown)
InCombatLockdown = function() return false end
fire("PLAYER_REGEN_ENABLED")
check("opens when the fight ends", win.shown)

-- audit 2026-12-13 fixes
-- #8: a repeated blocked action marks its own entry, not the newest error
local function findErr(pat) for _, e in ipairs(B.errors) do if e.m:find(pat, 1, true) then return e end end end
fire("ADDON_ACTION_BLOCKED", "HealAssist", "CastSpellByName()")
local blocked = findErr("HealAssist tried to call")
B.NoteError('[string "Ticker"]:1: attempt to call a nil value', "", "error")    -- an error with no addon folder anywhere
local plain = findErr('[string "Ticker"]')
local before8 = blocked and blocked.n
fire("ADDON_ACTION_BLOCKED", "HealAssist", "CastSpellByName()")
check("#8 a repeated blocked action counts on its own entry, the newest error keeps no addon", plain and plain.a == nil and blocked and blocked.a == "HealAssist" and blocked.n == before8 + 1)
-- #14: the error catcher is ours
check("#14 errorsHooked only when our handler is the game's", B.hooked == true)
-- eviction past 40: the list and its index stay in step
for i = 1, 45 do handler("Interface/AddOns/Questicus/Spam.lua:" .. i .. ": e" .. i) end
check("more than 40 errors: the oldest go, 40 kept", #B.errors == 40)
handler("Interface/AddOns/Questicus/Spam.lua:45: e45")
local last45 = B.errors[#B.errors]
check("... a kept one still counts on its entry", last45.n == 2 and #B.errors == 40)
handler("Interface/AddOns/Questicus/Spam.lua:1: e1")
check("... an evicted one comes back as new", B.errors[#B.errors].n == 1 and B.errors[#B.errors].m:find("e1$") and #B.errors == 40)
-- #15: /bug of another addon is found without walking _G
SlashCmdList.OTHERBUG = function() end
SLASH_OTHERBUG1 = "/bug"
check("#15 /bug of another addon seen (its SLASH_ name)", B.SlashTaken("/bug") == true and B.SlashTaken("/nobodyhasthis") == false)
hash_SlashCmdList = { ["/BUG"] = SlashCmdList.OTHERBUG }
check("#15 ... and through the game's slash table", B.SlashTaken("/bug") == true)
hash_SlashCmdList = { ["/BUG"] = SlashCmdList.FDBBUG }
check("#15 our own /bug isn't 'taken'", B.SlashTaken("/bug") == false)
hash_SlashCmdList, SlashCmdList.OTHERBUG, SLASH_OTHERBUG1 = nil, nil, nil
-- #13: asking five times in a fight opens the window once
win:Hide()
local framesBefore, saidBefore = #frames, #chat
InCombatLockdown = function() return true end
for i = 1, 5 do B:Open() end
local said = 0
for i = saidBefore + 1, #chat do if chat[i]:find("when the fight is over") then said = said + 1 end end
check("#13 five clicks in a fight: one waiting frame, said once", #frames - framesBefore <= 1 and said == 1 and not win.shown)
InCombatLockdown = function() return false end
fire("PLAYER_REGEN_ENABLED")
local openedOnce = win.shown
win:Hide()
fire("PLAYER_REGEN_ENABLED")                 -- a second "fight over": nothing more queued
check("#13 ... and it opens once when the fight ends", openedOnce and not win.shown)
-- #9: the form lists what goes with a report (the label's text, read from the file)
do
  local fh = io.open(path, "r"); local src = fh and fh:read("*a") or ""; if fh then fh:close() end
  local note = src:match('local info = label%(page, (.-)"GameFontDisableSmall"%)') or ""
  check("#9 the form names every field sent (realm, language, faction, group, combat, fps, other addons' text)",
    note:find("realm") and note:find("language") and note:find("faction") and note:find("group") and note:find("combat") and note:find("fps") and note:find("other addons' text") and note:find("errors are caught") and note:find("bug%-fixing chats") and not note:find("Nothing else") and #(note:gsub('"%s*%.%.%s*"', ""):gsub('^%s*"', ""):gsub('",%s*$', "")) <= 240)
end
-- MAX_OUT: at most 30 waiting to go back
local dq = ForeverDBBugs
local keepOut = dq.out
dq.out = {}
for i = 1, 30 do dq.out[i] = { id = string.format("q%011d", i), k = "thanks", t = 1000 + i, at = time() } end
local okq, errq = B.Queue("reply", 42, "one more", {})
check("MAX_OUT: a 31st waiting item is refused with a message", okq == nil and tostring(errq):find("waiting to be sent"))
-- the 30-day drop in applyOutDone
dq.out = { { id = "q00000000old", k = "thanks", t = 5, at = time() - 31 * 86400 }, { id = "q00000000new", k = "thanks", t = 6, at = time() } }
DBCollectorBugsOutDone = {}
B.ApplyOutDone()
check("waiting items older than 30 days are dropped, newer ones kept", #dq.out == 1 and dq.out[1].id == "q00000000new")
dq.out = keepOut

-- /bug button goes to the bug button addon (or says how to turn it on)
local got
ForeverDBBugButton = { Command = function(_, rest) got = rest end }
SlashCmdList.FDBBUG("button off")
check("/bug button off reaches the bug button", got == " off")
ForeverDBBugButton = nil
SlashCmdList.FDBBUG("button")
check("/bug button without the addon says how to turn it on", chat[#chat]:find("AddOns list"))

-- /bug status
SlashCmdList.FDBBUG("status")
check("/bug status lists waiting and arrived", table.concat(chat, "\n"):find("waiting") and table.concat(chat, "\n"):find("arrived"))

-- "Send now" and the status after a reload (user 2026-12-13): a report saved by the last reload has gone to ForeverDB Sync,
-- but its receipt only comes with the reload after - it must not say "Waiting to be sent" then
do
  local keep = { reports = ForeverDBBugs.reports, out = ForeverDBBugs.out, sync = DBCollectorSync, every = DBCollectorSyncEvery,
    failed = DBCollectorBugsFailed, retry = DBCollectorBugsRetry, sent = DBCollectorBugsSent, news = DBCollectorBugNews }
  local function rep(id, title) return { id = id, title = title, addon = "Questicus", at = time(), shots = {}, ctx = {} } end
  local made = rep("aaaaaaaaaaaa", "Made this session")
  ForeverDBBugs.reports = { made }
  ForeverDBBugs.out = {}
  DBCollectorBugNews, DBCollectorBugsSent, DBCollectorBugsFailed, DBCollectorBugsRetry, DBCollectorSyncEvery = {}, {}, nil, nil, 30
  DBCollectorSync = time() - 60
  check("send-now: a report made this session waits, and Send now shows", B.WaitState(made) == "new" and B.Sendable() == 1)
  B:Open()
  check("send-now: the start page shows Send now and says to press it", win.homeSend.shown and win.homeNote.text:find("press Send now"))
  B:Mine()
  check("send-now: My reports says waiting and shows Send now beside Report a bug", win.rows[1].right.text:find("Waiting to be sent") and win.mineSend.shown)
  reloaded = false
  InCombatLockdown = function() return true end
  local n0 = #chat
  win.homeSend.scripts.OnClick()
  check("send-now: not in a fight (says so, doesn't reload)", not reloaded and #chat == n0 + 1 and chat[#chat]:find("after the fight"))
  InCombatLockdown = function() return false end
  win.homeSend.scripts.OnClick()
  check("send-now: the button reloads the UI", reloaded)
  -- the reload: the report is in the saved file now; the app ran (Sent.lua 1 minute old) but hasn't written its receipt yet
  B.MarkOnDisk()
  check("send-now: after the reload it says Sent (number at the next reload), no Send now", B.WaitState(made) == "sent" and B.Sendable() == 0)
  B:Open()
  check("send-now: start page says it was sent, no button", not win.homeSend.shown and win.homeNote.text:find("1 report sent") and not win.homeNote.text:find("waiting to be sent"))
  B:Mine()
  check("send-now: My reports row says Sent", win.rows[1].right.text:find("Sent %- number after next /reload") and not win.mineSend.shown)
  -- the login line no longer promises a reload that already happened
  n0 = #chat
  fire("PLAYER_LOGIN"); advance(16)
  local said = table.concat(chat, "\n", n0 + 1)
  check("send-now: the login line says sent, not \"after your next /reload or logout\"", said:find("sent to ForeverDB Sync") and not said:find("will be sent by ForeverDB Sync after"))
  -- the server refused it (the app says why): never "Sent"
  DBCollectorBugsFailed = { aaaaaaaaaaaa = "Too many reports today|cffff0000 - try tomorrow" }
  check("send-now: a refused report says so, with the reason (no colour codes from it)", B.WaitState(made) == "refused" and B:WaitingText():find("couldn't be sent") and B:WaitingText():find("Too many reports today||cff"))
  n0 = #chat
  SlashCmdList.FDBBUG("status")
  check("send-now: /bug status gives the reason", table.concat(chat, "\n", n0 + 1):find("the server said: Too many reports today"))
  DBCollectorBugsFailed = nil
  -- the app's last try got no clear answer (offline, a server error): "not sent yet - trying again", never "Sent" (review S1)
  DBCollectorBugsRetry = { aaaaaaaaaaaa = "The server answered 502" }
  check("send-now: a report the app couldn't send yet says so, not Sent", B.WaitState(made) == "retry" and B:WaitingText():find("not sent yet|r %(The server answered 502%) %- ForeverDB Sync tries again") and not B:WaitingText():find(" sent|r"))
  B:Mine()
  check("send-now: ... and its row says trying again", win.rows[1].right.text:find("trying again"))
  -- ... but if the app hasn't run since (closed after the failed try), it asks for the app, not "trying again" (review T1)
  DBCollectorSync = time() - 5 * 86400
  check("send-now: a failed try with the app closed since -> waiting for ForeverDB Sync", B.WaitState(made) == "noapp" and B:WaitingText():find("hasn't run on this PC lately"))
  DBCollectorSync = time() - 60
  DBCollectorBugsRetry = nil
  -- an app older than 1.0.30 (no DBCollectorSyncEvery) can't say when a send fails: "on its way", not "Sent"
  DBCollectorSyncEvery = nil
  check("send-now: an older app -> on its way, not Sent", B.WaitState(made) == "wait" and B:WaitingText():find("1 report is on its way"))
  ForeverDBBugs.reports = { made, rep("cccccccccccc", "Two") }; B.MarkOnDisk()
  check("send-now: ... two of them: \"on their way\"", B:WaitingText():find("2 reports are on their way"))
  ForeverDBBugs.reports = { made }
  DBCollectorSyncEvery = 30
  -- the app hasn't run around the last reload: waiting for ForeverDB Sync, not Sent
  DBCollectorSync = time() - 3 * 3600
  check("send-now: app not running lately -> waiting for ForeverDB Sync", B.WaitState(made) == "noapp" and B:WaitingText():find("hasn't run on this PC lately"))
  -- a longer sync interval counts (the app writes it into Sent.lua)
  DBCollectorSyncEvery = 240
  check("send-now: the app's own sync interval is used", B.WaitState(made) == "sent")
  -- an answer written this session needs a reload too; one already on disk doesn't
  local o = { id = "bbbbbbbbbbbb", k = "reply", t = 42, x = "more", at = time() }
  ForeverDBBugs.out = { o }
  check("send-now: a new answer shows Send now", B.Sendable() == 1)
  B.MarkOnDisk()
  check("send-now: ... not after the reload", B.Sendable() == 0)
  ForeverDBBugs.reports, ForeverDBBugs.out = keep.reports, keep.out
  DBCollectorSync, DBCollectorSyncEvery, DBCollectorBugsFailed, DBCollectorBugsRetry, DBCollectorBugsSent, DBCollectorBugNews = keep.sync, keep.every, keep.failed, keep.retry, keep.sent, keep.news
end

-- optional: write ForeverDBBugs the way the game saves it (for the sync app's end-to-end check)
if arg[2] then
  local out = {}
  local function ser(v, ind)
    if type(v) == "string" then return string.format("%q", v):gsub("\\\n", "\\n") end
    if type(v) ~= "table" then return tostring(v) end
    local lines, n = { "{" }, #v
    for i = 1, n do lines[#lines + 1] = ind .. "\t" .. ser(v[i], ind .. "\t") .. ", -- [" .. i .. "]" end
    for k, x in pairs(v) do
      if not (type(k) == "number" and k >= 1 and k <= n) then
        lines[#lines + 1] = ind .. "\t[" .. (type(k) == "string" and string.format("%q", k) or tostring(k)) .. "] = " .. ser(x, ind .. "\t") .. ","
      end
    end
    lines[#lines + 1] = ind .. "}"
    return table.concat(lines, "\n")
  end
  local f = assert(io.open(arg[2], "w"))
  f:write("DBCollectorData = {\n\t[\"id\"] = \"abc123abc123\",\n}\nForeverDBBugs = " .. ser(ForeverDBBugs, "") .. "\n")
  f:close()
end
print(fails == 0 and "all bug report checks passed" or (fails .. " FAILED"))
os.exit(fails == 0 and 0 or 1)
