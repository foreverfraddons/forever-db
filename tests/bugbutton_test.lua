-- minimal WoW mock to exercise ForeverDB_BugButton/BugButton.lua (run: lua5.1 tests/bugbutton_test.lua ForeverDB_BugButton/BugButton.lua)
local path = arg[1] or "ForeverDB_BugButton/BugButton.lua"
local T = 1000
function time() return 1800000000 + math.floor(T) end
local fails = 0
local function check(name, cond) if not cond then fails = fails + 1 end print((cond and "ok   " or "FAIL ") .. name) end

local frames = {}
local function widget(kind, name)
  local w = { kind = kind, name = name, shown = true, text = "", ev = {}, scripts = {}, points = {} }
  local m = {
    SetText = function(self, t) self.text = t end, GetText = function(self) return self.text end,
    SetFrameStrata = function(self, v) self.strata = v end, SetToplevel = function(self, v) self.toplevel = v end,
    SetFrameLevel = function(self, v) self.level = v end, GetFrameLevel = function(self) return rawget(self, "level") or 5 end,
    Raise = function(self) self.raised = (rawget(self, "raised") or 0) + 1 end,
    Show = function(self) self.shown = true end, Hide = function(self) self.shown = false end,
    IsShown = function(self) return self.shown end,
    RegisterEvent = function(self, e) self.ev[e] = true end, SetScript = function(self, k, fn) self.scripts[k] = fn end,
    CreateFontString = function() return widget("FontString") end, CreateTexture = function() return widget("Texture") end,
    SetTexture = function(self, t) self.texture = t end,
    SetPoint = function(self, ...) self.points[#self.points + 1] = { ... } end, ClearAllPoints = function(self) self.points = {} end,
    GetPoint = function(self) local p = self.points[1] or {}; return p[1], p[2], p[3], p[4], p[5] end,
    StartMoving = function(self) self.points = { { "TOPLEFT", UIParent, "TOPLEFT", 300.4, -200.6 } } end,
  }
  return setmetatable(w, { __index = function(_, k) return m[k] or function() end end })
end
UIParent = widget("Frame")
function CreateFrame(kind, name) local f = widget(kind, name); if name then _G[name] = f end; frames[#frames + 1] = f; return f end
local timers = {}
C_Timer = { After = function(d, fn) timers[#timers + 1] = { T + d, fn } end }
local function advance(dt) T = T + dt
  local i = 1
  while i <= #timers do if timers[i][1] <= T then local fn = timers[i][2]; table.remove(timers, i); fn() else i = i + 1 end end
end
local function fire(ev, ...) for _, f in ipairs(frames) do if f.ev[ev] and f.scripts.OnEvent then f.scripts.OnEvent(f, ev, ...) end end end
local chat = {}
DEFAULT_CHAT_FRAME = { AddMessage = function(_, m) chat[#chat + 1] = m; print("  [chat] " .. m) end }
local tip = {}
GameTooltip = { SetOwner = function() end, AddLine = function(_, t) tip[#tip + 1] = t end, AddDoubleLine = function(_, a, b) tip[#tip + 1] = a .. ": " .. b end, Show = function() end, Hide = function() end }
function InCombatLockdown() return false end
local opened = 0
ForeverDBBugReport = { Open = function() opened = opened + 1 end }

local function load() frames = {}; timers = {}; ForeverDBBugButtonFrame, ForeverDBBugButtonAsk = nil, nil; assert(loadfile(path))("ForeverDB_BugButton", {}) end

-- first login: nothing on screen, asks after a while (waits while the collector's own question shows)
load()
local BB = ForeverDBBugButton
check("global API", type(BB) == "table" and BB.Command and BB.SetOn)
DBCollectorWindow = widget("Frame"); DBCollectorWindow.shown = true
fire("PLAYER_LOGIN")
check("no bug before the player says yes", not (ForeverDBBugButtonFrame and ForeverDBBugButtonFrame.shown))
advance(26)
check("waits while the collector's question is on screen", not ForeverDBBugButtonAsk)
DBCollectorWindow.shown = false
advance(11)
check("then asks once", ForeverDBBugButtonAsk and ForeverDBBugButtonAsk.shown and ForeverDBBugButtonAsk.text.text:find("AddOns list"))
check("the first-launch question sits on the top layer, brought to the front", ForeverDBBugButtonAsk.strata == "TOOLTIP" and ForeverDBBugButtonAsk.toplevel == true and (rawget(ForeverDBBugButtonAsk, "raised") or 0) >= 1)
ForeverDBBugButtonAsk.yes.scripts.OnClick()
local b = ForeverDBBugButtonFrame
check("yes: the bug shows, top centre, with its art", b and b.shown and not ForeverDBBugButtonAsk.shown and b.points[1][1] == "TOP" and b.icon.texture:find("ForeverDB_BugButton\\Media\\bug", 1, true))
check("choice saved", ForeverDBBugButtonDB.on == true and ForeverDBBugButtonDB.asked)
b.scripts.OnEnter(b)
check("tooltip says what it does and how to turn it off", table.concat(tip, "\n"):find("Report a bug") and table.concat(tip, "\n"):find("AddOns list"))
b.scripts.OnClick(b, "LeftButton")
check("click opens the bug report window", opened == 1)
b.scripts.OnDragStart(b); b.scripts.OnDragStop(b)
check("dragging saves where it is", ForeverDBBugButtonDB.pos[1] == "TOPLEFT" and ForeverDBBugButtonDB.pos[3] == 300 and ForeverDBBugButtonDB.pos[4] == -201)
b.scripts.OnClick(b, "RightButton")
check("right-click hides it for now, setting kept", not b.shown and ForeverDBBugButtonDB.on == true)

-- next login: shows straight away where it was left, no question
load()
fire("PLAYER_LOGIN")
b = ForeverDBBugButtonFrame
check("next login: shown at once at its saved spot", b and b.shown and b.points[1][1] == "TOPLEFT" and b.points[1][4] == 300)
advance(60)
check("no second question", not ForeverDBBugButtonAsk)
ForeverDBBugButton:Command("off")
check("/bug button off", not b.shown and ForeverDBBugButtonDB.on == false)
ForeverDBBugButton:Command("")
check("/bug button toggles it back on", b.shown and ForeverDBBugButtonDB.on == true)
ForeverDBBugButton:Command("reset")
check("/bug button reset: back to the top", ForeverDBBugButtonDB.pos == nil and b.points[1][1] == "TOP")

-- the number of new answers (1, 2, 3 ...) on the bug (2026-12-12)
ForeverDBBugButton:SetCount(2)
check("number on the bug", b.badge.shown and b.badge.text.text == "2")
tip = {}; b.scripts.OnEnter(b)
check("tooltip says there are updates", table.concat(tip, "\n"):find("2 updates on your bug reports"))
ForeverDBBugButton:SetCount(14)
check("more than 9: 9+", b.badge.text.text == "9+")
ForeverDBBugButton:SetCount(0)
check("none: no number", not b.badge.shown)
ForeverDBBugButton:SetCount("junk")
check("bad input: no number, no error", not b.badge.shown and ForeverDBBugButton.count == 0)
-- at login it asks the report window for the number (the collector loads first)
ForeverDBBugReport.Unread = function() return 3 end
load(); fire("PLAYER_LOGIN")
check("login: number from the report window", ForeverDBBugButtonFrame.badge.shown and ForeverDBBugButtonFrame.badge.text.text == "3")
ForeverDBBugReport.Unread = function() error("broken") end
load(); fire("PLAYER_LOGIN")
check("login: a failing report window doesn't break the bug", ForeverDBBugButtonFrame.shown and not ForeverDBBugButtonFrame.badge.shown)
ForeverDBBugReport.Unread = nil
b = ForeverDBBugButtonFrame

-- "No thanks" on a fresh install
ForeverDBBugButtonDB = nil
load()
fire("PLAYER_LOGIN")
advance(26)
ForeverDBBugButtonAsk.no.scripts.OnClick()
check("no thanks: nothing shows, never asked again", not (ForeverDBBugButtonFrame and ForeverDBBugButtonFrame.shown) and ForeverDBBugButtonDB.on == false and ForeverDBBugButtonDB.asked)
load(); fire("PLAYER_LOGIN"); advance(60)
check("still nothing after the next login", not ForeverDBBugButtonAsk and not (ForeverDBBugButtonFrame and ForeverDBBugButtonFrame.shown))

print(fails == 0 and "all bug button checks passed" or (fails .. " FAILED"))
os.exit(fails == 0 and 0 or 1)
