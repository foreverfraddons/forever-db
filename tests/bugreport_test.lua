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
check("global API", type(B) == "table" and type(B.Open) == "function" and B.version == 1)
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
check("addon picker list on the top layer too, above the window", ForeverDBBugPicker.strata == "TOOLTIP" and ForeverDBBugPicker.level > win.level and ForeverDBBugPicker.shown)
ForeverDBBugPicker:Hide()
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

-- combat: opens after the fight
InCombatLockdown = function() return true end
win:Hide()
B:Open()
check("not in combat", not win.shown)
InCombatLockdown = function() return false end
fire("PLAYER_REGEN_ENABLED")
check("opens when the fight ends", win.shown)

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
check("/bug status lists waiting and arrived", table.concat(chat, "\n"):find("waiting to be sent") and table.concat(chat, "\n"):find("arrived"))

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
