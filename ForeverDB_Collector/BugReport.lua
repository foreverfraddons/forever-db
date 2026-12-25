-- ForeverDB bug reporter: /bug (also /bugreport, /fdbbug) opens a small window to report a bug in any of
-- Fatedfr's addons (Command Center and its modules, Questicus, EyeKneed, EverArrow, ForeverDB ...) or one
-- you're not sure about. It ships inside ForeverDB_Collector, so every ForeverDB player has it.
--
-- An addon can't send anything over the internet, so a report waits in ForeverDBBugs (SavedVariables, this
-- folder's saved file) until the game writes it (/reload or logout). ForeverDB Sync (the Windows app) then
-- sends it to the ForeverDB server with the screenshots, and writes a receipt into Sent.lua
-- (DBCollectorBugsSent = { [report id] = ticket number }); at the next login the report is marked as arrived.
--
-- What a report holds: the addon you picked, your title and description, how bad it is, up to 3 screenshots
-- (taken from here, or the ones you took with Print Screen in the last 15 minutes), and - so the bug can be
-- found - the game version, zone / map position, class / race / level, your addon list with versions, and Lua
-- errors caught this session (and the last one). Your character name only when you tick the box.
--
-- Other addons can open it pre-filled: ForeverDBBugReport:Open("Questicus").
--
-- My reports (2026-12-12): /bug opens on "My reports" / "Report a bug". ForeverDB Sync writes BugNews.lua
-- (DBCollectorBugNews = { [ticket] = { s = status, u = unread answers, t = title, th = thanked, m = last messages } });
-- answering the developer (text + screenshots), Thanks on a fixed report and "read it" wait in ForeverDBBugs.out until
-- the app sends them (it lists what it sent in DBCollectorBugsOutDone). The blue bug shows the number of new answers.
local ADDON = ...
local VERSION = 2

local old = rawget(_G, "ForeverDBBugReport")
if type(old) == "table" and (old.version or 0) >= VERSION then return end

local B = { version = VERSION }
_G.ForeverDBBugReport = B

local MAX_WAITING, MAX_SHOTS, SHOT_RECENT = 10, 3, 15 * 60
local MAX_TEXT, MAX_TITLE = 3000, 120
local ACCENT = "|cff4fd1c5"
local floor, min, max = math.floor, math.min, math.max
local unpack = unpack or table.unpack
local function now() return time and time() or 0 end
local function say(msg) if DEFAULT_CHAT_FRAME then DEFAULT_CHAT_FRAME:AddMessage(ACCENT .. "ForeverDB|r: " .. msg) end end
local function trim(s) return (tostring(s or ""):gsub("^%s+", ""):gsub("%s+$", "")) end
local function plain(s) return (tostring(s or ""):gsub("|c%x%x%x%x%x%x%x%x", ""):gsub("|r", ""):gsub("|T.-|t", "")) end

local function SV()
  local d = rawget(_G, "ForeverDBBugs")
  if type(d) ~= "table" then d = {}; _G.ForeverDBBugs = d end
  d.v = 1
  if type(d.reports) ~= "table" then d.reports = {} end
  if type(d.done) ~= "table" then d.done = {} end
  if type(d.lastErrors) ~= "table" then d.lastErrors = {} end
  if type(d.out) ~= "table" then d.out = {} end             -- answers / thanks / read, waiting for ForeverDB Sync
  if type(d.seen) ~= "table" then d.seen = {} end           -- [ticket] = when you last read it here
  return d
end

---------------------------------------------------------------------------
-- Lua errors, caught from the moment this file loads (BugGrabber's are read too when it's installed)
---------------------------------------------------------------------------
local errors, errIndex = {}, {}
local function folderOf(text)
  local f = tostring(text or ""):match("[Ii]nterface[/\\][Aa]dd[Oo]ns[/\\]([^/\\]+)[/\\]")
  return f
end
-- returns the entry (new or the one it repeats), so a caller can add to it (audit 2026-12-13 #8)
local function noteError(msg, stack, kind, addon)
  msg = tostring(msg or "?")
  local key = msg:sub(1, 300)
  local e = errIndex[key]
  if e then e.n = e.n + 1; e.t = now(); return e end
  stack = tostring(stack or "")
  e = { m = msg:sub(1, 600), s = stack:sub(1, 1500), n = 1, t = now(), k = kind, a = folderOf(msg) or folderOf(stack) or addon }
  errIndex[key] = e
  errors[#errors + 1] = e
  if #errors > 40 then
    local gone = table.remove(errors, 1)
    errIndex[gone.m:sub(1, 300)] = nil
  end
  return e
end
B.NoteError = noteError
B.errors = errors

do
  -- wrap the current error handler (Blizzard's or another addon's): note the error, then let it do its job.
  -- BugGrabber keeps the handler for itself; then its own list is read when a report is made.
  local hooked = false
  pcall(function()
    local prev = geterrorhandler and geterrorhandler()
    if not (prev and seterrorhandler) then return end
    local ours = function(msg, ...)
      pcall(noteError, msg, debugstack and debugstack(3) or "", "error")
      return prev(msg, ...)
    end
    seterrorhandler(ours)
    hooked = geterrorhandler() == ours              -- (BugGrabber may keep the handler: then it isn't ours - audit #14)
  end)
  B.hooked = hooked
end

-- BugGrabber keeps errors for days: only this session's count; older ones ride along marked `old` (with their time),
-- so nobody fixes an error that an update already fixed (ticket T-0001: a 3-day-old EverArrow error)
local function grabberErrors()
  local bg = rawget(_G, "BugGrabber")
  if type(bg) ~= "table" or type(bg.GetDB) ~= "function" then return {}, {} end
  local ok, db = pcall(bg.GetDB, bg)
  if not ok or type(db) ~= "table" then return {}, {} end
  local session
  if type(bg.GetSessionId) == "function" then local oks, sid = pcall(bg.GetSessionId, bg); if oks then session = tonumber(sid) end end
  local now, older = {}, {}
  for i = #db, max(1, #db - 30), -1 do
    local e = db[i]
    if type(e) == "table" then
      local x = { m = tostring(e.message or ""):sub(1, 600), s = tostring(e.stack or ""):sub(1, 1500), n = tonumber(e.counter) or 1,
        when = type(e.time) == "string" and e.time or nil, k = "buggrabber", a = folderOf(e.message) or folderOf(e.stack) }
      if session and tonumber(e.session) and tonumber(e.session) ~= session then x.old = true; older[#older + 1] = x
      else now[#now + 1] = x end
    end
  end
  return now, older
end

---------------------------------------------------------------------------
-- What the report carries besides the player's words
---------------------------------------------------------------------------
local function api(ns, fn, global)
  local t = rawget(_G, ns)
  if type(t) == "table" and type(t[fn]) == "function" then return t[fn] end
  return rawget(_G, global or fn)
end
local numAddons = api("C_AddOns", "GetNumAddOns")
local addonInfo = api("C_AddOns", "GetAddOnInfo")
local addonMeta = api("C_AddOns", "GetAddOnMetadata")
local addonLoaded = api("C_AddOns", "IsAddOnLoaded")

-- Fatedfr's addons (also found by their toc: Author Fatedfr, a foreverfraddons link, or a Command Center module)
local KNOWN = {
  CommandCenter = true, Questicus = true, EyeKneed = true, EverArrow = true, HealAssist = true, Radialz = true,
  CCPlates = true, CCButtonBox = true, CCPhotographer = true, CCReminders = true, CCMessenger = true, StinkyFart = true,
  LexiconChat = true, CCBOAB = true, ForeverDB = true, ForeverDB_Collector = true, ForeverDB_Nav = true,
  AltOrders = true, ItemRightClickMenu = true, LeaderLockbox = true, CCTester = true,
}   -- (Crawler Compendium was retired 2026-12-25)
local function meta(name, field)
  if not addonMeta then return nil end
  local ok, v = pcall(addonMeta, name, field)
  if ok and type(v) == "string" and v ~= "" then return v end
end
local function addonList()
  local all, family = {}, {}
  local n = numAddons and numAddons() or 0
  for i = 1, n do
    local ok, name, title = pcall(addonInfo, i)
    if ok and name then
      local isLoaded = addonLoaded and addonLoaded(name) and true or false
      local ver = meta(name, "Version")
      local author, site = meta(name, "Author") or "", meta(name, "X-Website") or ""
      local mine = KNOWN[name] or author:find("Fatedfr") or site:find("foreverfraddons") or meta(name, "X-CommandCenter-Module")
      -- language packs and data parts go under their main addon
      local part = name:match("^Questicus_") or name:match("^LexiconChat_") or name:match("^ForeverDB_Full$") or name:match("^ForeverDB_Locales$") or name:match("^ForeverDB_BugButton$")
      if isLoaded or mine then
        all[#all + 1] = name .. (ver and (" " .. ver) or "") .. (isLoaded and "" or " (off)") .. (mine and " *" or "")
      end
      if mine and not part and isLoaded then
        family[#family + 1] = { folder = name, title = trim(plain(title or name)), version = ver }
      end
    end
  end
  table.sort(family, function(a, b) return a.title:lower() < b.title:lower() end)
  return all, family
end
B.AddonList = addonList

local function where()
  local w = { zone = GetRealZoneText and GetRealZoneText() or nil, sub = GetSubZoneText and GetSubZoneText() or nil }
  local mapFn = api("C_Map", "GetBestMapForUnit", "__none")
  if mapFn then
    local ok, m = pcall(mapFn, "player")
    if ok and m then
      w.map = m
      -- each read on its own: a value the game won't share (retail "secret" values) loses only that field (audit #17)
      pcall(function()
        local pos = C_Map.GetPlayerMapPosition(m, "player")
        if pos and pos.GetXY then
          local x, y = pos:GetXY()
          if x and y then w.x, w.y = floor(x * 1000 + 0.5) / 10, floor(y * 1000 + 0.5) / 10 end
        end
      end)
    end
  end
  return w
end

local function context(withName)
  -- (not "x and f()": that keeps only f's first value)
  local v, b, _, toc, class, race
  if GetBuildInfo then v, b, _, toc = GetBuildInfo() end
  if UnitClass then _, class = UnitClass("player") end
  if UnitRace then _, race = UnitRace("player") end
  local all = addonList()
  local w = where()
  local ctx = {
    game = tostring(v or "") .. " (" .. tostring(b or "") .. ", " .. tostring(toc or "") .. ")",
    locale = GetLocale and GetLocale() or nil,
    realm = GetRealmName and GetRealmName() or nil,
    class = class, race = race, level = UnitLevel and UnitLevel("player") or nil,
    faction = UnitFactionGroup and UnitFactionGroup("player") or nil,
    zone = w.zone, sub = w.sub, map = w.map, x = w.x, y = w.y,
    combat = InCombatLockdown and InCombatLockdown() and true or false,
    group = (IsInRaid and IsInRaid() and "raid") or (IsInGroup and IsInGroup() and "party") or "solo",
    fps = GetFramerate and floor(GetFramerate()) or nil,
    addons = all,
    errorsHooked = B.hooked and true or false,
  }
  if withName then
    local okn, n = pcall(function() local x = UnitName and UnitName("player"); return x ~= nil and tostring(x) or nil end)
    ctx.character = okn and n or nil                -- (nil when the game hasn't the name yet - not the text "nil")
  end
  -- this session's errors (newest first; ours + BugGrabber's), then the last session's, then BugGrabber's older ones.
  -- Each is marked so the guess and the fixing chat can tell fresh from stale: prev (last session), old (an earlier
  -- BugGrabber session, with its time), vOld (its addon was updated since), off (its addon isn't loaded now).
  local errs, seen = {}, {}
  local function add(e, mark)
    if type(e) ~= "table" then return end
    local key = tostring(e.m or ""):sub(1, 300)
    if seen[key] then return end
    seen[key] = true
    local c = {}; for k, x in pairs(e) do c[k] = x end
    if mark then c[mark] = true end
    if c.a then
      local cur = meta(c.a, "Version")
      if not c.v then c.v = cur end
      if c.v and cur and c.v ~= cur then c.vOld = true; c.vNow = cur end
      if addonLoaded and not addonLoaded(c.a) then c.off = true end
    end
    errs[#errs + 1] = c
  end
  local bgNow, bgOld = grabberErrors()
  for i = #errors, 1, -1 do add(errors[i]) end
  for _, e in ipairs(bgNow) do add(e) end
  for _, e in ipairs(SV().lastErrors) do add(e, "prev") end
  local fresh = #errs
  for _, e in ipairs(bgOld) do if #errs - fresh < 4 then add(e) end end
  ctx.errors = {}
  for i = 1, min(14, #errs) do ctx.errors[i] = errs[i] end
  return ctx
end
B.Context = context

---------------------------------------------------------------------------
-- Screenshots: the game saves WoWScrnShot_MMDDYY_HHMMSS.jpg in its Screenshots folder; ForeverDB Sync finds the
-- file by that time. Ours are taken as JPG (the format is switched for the moment and put back).
---------------------------------------------------------------------------
local recentShots = {}          -- every screenshot taken while the game runs: { t, name }
local pendingShot               -- one we asked for: put the format back + show the window again
local function stamp(t) return date("%m%d%y_%H%M%S", t) end

local function rid()
  local abc, s = "0123456789abcdefghijklmnopqrstuvwxyz", ""
  for _ = 1, 12 do local i = math.random(1, 36); s = s .. abc:sub(i, i) end
  return s
end

---------------------------------------------------------------------------
-- Receipts from ForeverDB Sync
---------------------------------------------------------------------------
local function applyReceipts()
  local sent = rawget(_G, "DBCollectorBugsSent")
  if type(sent) ~= "table" then return 0 end
  local d, n = SV(), 0
  for i = #d.reports, 1, -1 do
    local r = d.reports[i]
    local ticket = type(r) == "table" and sent[r.id]
    if ticket then
      table.remove(d.reports, i)
      table.insert(d.done, 1, { id = r.id, ticket = tonumber(ticket) or ticket, title = r.title, addon = r.addon, at = r.at, arrived = now() })
      n = n + 1
      say(("your bug report \"%s\" reached the developer - ticket #%s. Thank you!"):format(r.title or "?", tostring(ticket)))
    end
  end
  while #d.done > 20 do table.remove(d.done) end
  return n
end
B.ApplyReceipts = applyReceipts

---------------------------------------------------------------------------
-- My reports: the news ForeverDB Sync wrote (BugNews.lua) and what waits to go back
---------------------------------------------------------------------------
local MAX_OUT = 30
local STATUS = { new = "New", looking = "Looking into it", fixing = "Being fixed", fixed = "Fixed", wontfix = "Won't fix",
  duplicate = "Duplicate", ["need-info"] = "Need more info" }
local function news() local n = rawget(_G, "DBCollectorBugNews"); return type(n) == "table" and n or {} end
local function newsAt()
  local at = tonumber(rawget(_G, "DBCollectorBugNewsAt")) or 0
  if at > 0 then SV().newApp = true end            -- a 1.0.26+ app has written news here (see oldApp)
  return at
end
-- the newest message the app passed on for a report (the developer's, or any)
local function newest(n, devOnly)
  local t = 0
  if type(n) == "table" and type(n.m) == "table" then
    for _, m in ipairs(n.m) do
      if type(m) == "table" and (not devOnly or m.w == "d") then t = max(t, tonumber(m.at) or 0) end
    end
  end
  return t
end
-- updates you haven't read: the app's count, unless you read the report here after its newest message from the
-- developer (not after the file was written: the app may write it again before the server hears you read it)
local function unreadOf(ticket, n)
  n = n or news()[ticket]
  if type(n) ~= "table" then return 0 end
  local u = tonumber(n.u) or 0
  if u <= 0 then return 0 end
  local seen = tonumber(SV().seen[ticket])
  if seen and seen >= newest(n, true) then return 0 end
  return u
end
B.UnreadOf = unreadOf
function B:Unread()
  local total = 0
  for t, n in pairs(news()) do if type(t) == "number" then total = total + unreadOf(t, n) end end
  return total
end
local function queued(kind, ticket)
  for _, o in ipairs(SV().out) do if o.k == kind and o.t == ticket then return o end end
end
-- the blue bug's number
local function notifyCount()
  local bb = rawget(_G, "ForeverDBBugButton")
  if type(bb) == "table" and bb.SetCount then pcall(bb.SetCount, bb, B:Unread()) end
end
B.NotifyCount = notifyCount
-- the app sent these: drop them (and anything older than 30 days)
local function applyOutDone()
  local d, done = SV(), rawget(_G, "DBCollectorBugsOutDone")
  done = type(done) == "table" and done or {}
  for i = #d.out, 1, -1 do
    local o = d.out[i]
    if type(o) ~= "table" or done[o.id] or (tonumber(o.at) or 0) < now() - 30 * 86400 then table.remove(d.out, i) end
  end
  -- reports that are gone from the news don't need a "read" time
  local n = news()
  if next(n) then for t in pairs(d.seen) do if not n[t] then d.seen[t] = nil end end end
end
B.ApplyOutDone = applyOutDone

local function isSink()
  local c = rawget(_G, "DBCollector")
  if type(c) == "table" and c.IsSink then local ok, v = pcall(c.IsSink, c); if ok then return v end end
  local s = tonumber(rawget(_G, "DBCollectorSync"))
  return s ~= nil and now() - s < 30 * 86400
end
-- ForeverDB Sync runs here but is older than 1.0.26: it doesn't send answers / thanks yet (it writes no BugNews.lua)
-- (once a new app has written news here, an addon update resetting BugNews.lua doesn't make it look old)
local function oldApp()
  if newsAt() > 0 then SV().newApp = true return false end
  return isSink() and not SV().newApp
end
B.OldApp = oldApp

-- What was already in the saved file when the UI loaded (user 2026-12-13, "Send now"): the game hands files over only at a
-- reload or logout, and reads ForeverDB Sync's receipts (Sent.lua) at the same moment - before the app has seen the report.
-- So a report saved by the last reload has gone to the app, but its ticket number only shows at the reload after.
-- (table refs, this session only - nothing extra is saved)
local onDisk = setmetatable({}, { __mode = "k" })
local loadedAt = 0
local function markOnDisk()
  local d = SV()
  loadedAt = now()
  for _, r in ipairs(d.reports) do onDisk[r] = true end
  for _, o in ipairs(d.out) do onDisk[o] = true end
end
B.MarkOnDisk = markOnDisk
-- the app ran around the last reload: it wrote Sent.lua within its sync interval (+15 min) before the UI loaded
local function appLive()
  local s = tonumber(rawget(_G, "DBCollectorSync"))
  local every = tonumber(rawget(_G, "DBCollectorSyncEvery")) or 30
  return s ~= nil and (loadedAt > 0 and loadedAt or now()) - s < (every + 15) * 60
end
B.AppLive = appLive
-- why the server turned a report away (DBCollectorBugsFailed) or why it isn't sent yet (DBCollectorBugsRetry: no answer,
-- a server error - the app tries again), from the app's last try; or nil
local function listWhy(name, r)
  local f = rawget(_G, name)
  local why = type(f) == "table" and type(r) == "table" and f[r.id]
  return type(why) == "string" and why or nil
end
local function refusedWhy(r) return listWhy("DBCollectorBugsFailed", r) end
local function retryWhy(r) return listWhy("DBCollectorBugsRetry", r) end
-- a waiting report's state: "new" (made this session), "sent" (gone to the app at the last reload), "refused", "retry",
-- "noapp" (the app hasn't run lately), "wait" (an app older than 1.0.30: it doesn't say when a send fails, so no "Sent")
local function waitState(r)
  if not onDisk[r] then return "new" end
  -- (the app not running comes first: an old refusal / failed try means nothing until it runs again - review T1)
  if not appLive() then return "noapp" end
  if refusedWhy(r) then return "refused" end
  if retryWhy(r) then return "retry" end
  return rawget(_G, "DBCollectorSyncEvery") and "sent" or "wait"
end
B.WaitState = waitState
-- what only a reload can send: reports / answers / thanks made this session (and the app runs on this PC)
local function sendable()
  if not isSink() then return 0 end
  local d, n = SV(), 0
  for _, r in ipairs(d.reports) do if not onDisk[r] then n = n + 1 end end
  for _, o in ipairs(d.out) do if o.k ~= "seen" and not onDisk[o] then n = n + 1 end end
  return n
end
B.Sendable = sendable
local function sendNow()
  if InCombatLockdown and InCombatLockdown() then say("Send now works after the fight (it reloads your UI).") return end
  if ReloadUI then ReloadUI() end
end
B.SendNow = sendNow
local OLD_APP = "Your ForeverDB Sync is older than 1.0.26 and can't send answers yet - update it (Settings > Check for updates in the app), then /reload."

-- queue an answer / thanks / read for ForeverDB Sync
local function queue(kind, ticket, text, shots)
  local d = SV()
  ticket = tonumber(ticket)
  if not ticket then return nil, "That report has no ticket number yet." end
  if kind == "seen" then
    local o = queued("seen", ticket)
    if o then o.at = now() return o end
  elseif kind == "thanks" and queued("thanks", ticket) then return queued("thanks", ticket) end
  if #d.out >= MAX_OUT then return nil, "A lot is waiting to be sent already - /reload with ForeverDB Sync running first." end
  local o = { id = rid(), k = kind, t = ticket, at = now() }
  if kind == "reply" then
    o.x = text or ""
    o.shots = {}
    for i, sh in ipairs(shots or {}) do if i <= MAX_SHOTS then o.shots[i] = { t = sh.t, name = sh.name } end end
  end
  d.out[#d.out + 1] = o
  return o
end
B.Queue = queue

local function saveReport(r)
  local d = SV()
  if #d.reports >= MAX_WAITING then return nil, "There are already " .. MAX_WAITING .. " reports waiting to be sent. Run ForeverDB Sync and /reload first." end
  r.id = rid()
  r.at = now()
  d.reports[#d.reports + 1] = r
  return r
end
B.Save = saveReport

---------------------------------------------------------------------------
-- The window (a plain frame of our own - never the game's StaticPopup or dropdown menus, which taint)
---------------------------------------------------------------------------
local win, picker
local form = {}
local SEV = { { 1, "Small thing" }, { 2, "Gets in the way" }, { 3, "Broken / can't play" } }

local function button(parent, text, w)
  local b = CreateFrame("Button", nil, parent, "UIPanelButtonTemplate")
  b:SetSize(w or 120, 24)
  b:SetText(text)
  return b
end
local function label(parent, text, font)
  local t = parent:CreateFontString(nil, "OVERLAY", font or "GameFontNormal")
  t:SetJustifyH("LEFT")
  t:SetText(text)
  return t
end
local function backdrop(f, a)
  if f.SetBackdrop then
    f:SetBackdrop({ bgFile = "Interface\\Buttons\\WHITE8x8", edgeFile = "Interface\\Tooltips\\UI-Tooltip-Border", edgeSize = 14,
      insets = { left = 3, right = 3, top = 3, bottom = 3 } })
    f:SetBackdropColor(0.04, 0.08, 0.08, a or 0.97)
    f:SetBackdropBorderColor(0.31, 0.82, 0.77, 0.9)
  end
end

-- the report window sits on top of everything: the highest layer the game has (other addons' windows are DIALOG /
-- FULLSCREEN_DIALOG), brought to the front whenever it opens; the picker list sits above the window
local TOP_STRATA, TOP_LEVEL = "TOOLTIP", 100
local function toFront(f)
  if not f then return end
  f:SetFrameStrata(TOP_STRATA)
  if f.Raise then f:Raise() end
end
B.ToFront = toFront

local refresh
local function setAddon(folder, title)
  form.addon, form.addonTitle = folder, title
  if win then win.addonBtn:SetText(title or "Not sure / other") end
  if picker then picker:Hide() end
end

local function buildPicker()
  if picker then return picker end
  local p = CreateFrame("Frame", nil, win, BackdropTemplateMixin and "BackdropTemplate" or nil)   -- (no global name - audit #16)
  B.picker = p
  backdrop(p, 1)
  p:SetFrameStrata(TOP_STRATA)                       -- above the window itself
  p:SetWidth(250)
  p:EnableMouse(true)
  p.buttons = {}
  p:Hide()
  picker = p
  return p
end
local function showPicker()
  local p = buildPicker()
  if p:IsShown() then p:Hide() return end
  local _, family = addonList()
  table.insert(family, { folder = nil, title = "Not sure / other" })
  for _, b in ipairs(p.buttons) do b:Hide() end
  local cols = #family > 14 and 2 or 1
  local rows = math.ceil(#family / cols)
  p:SetWidth(cols * 230 + 20)
  for i, a in ipairs(family) do
    local b = p.buttons[i]
    if not b then
      b = CreateFrame("Button", nil, p)
      b:SetSize(226, 20)
      b.text = b:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
      b.text:SetPoint("LEFT", 6, 0)
      b.text:SetJustifyH("LEFT")
      b:SetHighlightTexture("Interface\\QuestFrame\\UI-QuestTitleHighlight", "ADD")
      p.buttons[i] = b
    end
    local col, row = floor((i - 1) / rows), (i - 1) % rows
    b:ClearAllPoints()
    b:SetPoint("TOPLEFT", 10 + col * 230, -10 - row * 20)
    b.text:SetText(a.title .. (a.version and ("  |cff808080" .. a.version .. "|r") or ""))
    b:SetScript("OnClick", function() setAddon(a.folder, a.title) end)
    b:Show()
  end
  p:SetHeight(rows * 20 + 20)
  p:ClearAllPoints()
  p:SetPoint("TOPLEFT", win.addonBtn, "BOTTOMLEFT", 0, -2)
  p:SetFrameLevel(win:GetFrameLevel() + 50)           -- above everything inside the window
  p:Show()
  if p.Raise then p:Raise() end
end

local mode = "form"             -- the page showing: home | form | done | mine | view
local view = { shots = {} }     -- the report being read: { ticket, shots = the answer's screenshots }
local function curShots()
  if mode == "view" then return view.shots end
  form.shots = form.shots or {}
  return form.shots
end
local function shotsText()
  local n = #curShots()
  return ("Screenshots: %d of %d"):format(n, MAX_SHOTS)
end
local function recentShot()
  local newest
  for _, s in ipairs(recentShots) do
    if not s.ours and now() - s.t <= SHOT_RECENT then
      local used = false
      for _, x in ipairs(curShots()) do if x.name == s.name then used = true end end
      if not used and (not newest or s.t > newest.t) then newest = s end
    end
  end
  return newest
end

refresh = function()
  if not win then return end
  local n = #curShots()
  -- the screenshot buttons of the page showing (the form's, or the answer's on a report)
  local lbl, snap, last = win.shotLabel, win.snapBtn, win.lastBtn
  if mode == "view" then lbl, snap, last = win.vShotLabel, win.vSnapBtn, win.vLastBtn end
  lbl:SetText(shotsText())
  if n >= MAX_SHOTS then snap:Disable() else snap:Enable() end
  local r = recentShot()
  if r and n < MAX_SHOTS then
    local mins = floor((now() - r.t) / 60)
    last:SetText(mins < 1 and "Add the one I just took" or ("Add the one from " .. mins .. " min ago"))
    last:Show()
  else last:Hide() end
  for _, b in ipairs(win.sevBtns) do
    if b.sev == form.sev then b:LockHighlight() else b:UnlockHighlight() end
  end
end

local function finishMessage(r)
  local text = ("Saved as report |cffffffff%s|r.\n\n"):format(r.id)
  if isSink() then
    text = text .. "ForeverDB Sync sends it after the game saves - type |cffffffff/reload|r (or log out) and it goes out in a few seconds."
  else
    text = text .. "It goes out with |cffffffffForeverDB Sync|r (the free Windows app). It isn't running on this PC yet, so the report "
      .. "waits here until it is. Get it from GitHub (link below, Ctrl+C to copy), then /reload once."
  end
  return text
end

local function resetForm(folder, title)
  form = { addon = folder, addonTitle = title, sev = 2, shots = {} }
end

local PAGE_TITLE = { home = "Bug reports", form = "Report a bug", done = "Report a bug", mine = "My reports", view = "My reports" }
local function showPage(name)
  mode = name
  for _, k in ipairs({ "home", "page", "done", "mine", "view" }) do
    local pg = win[k]
    if pg then if (k == "page" and name == "form") or k == name then pg:Show() else pg:Hide() end end
  end
  win.title:SetText(ACCENT .. (PAGE_TITLE[name] or "Bug reports") .. "|r")
  if name == "form" or name == "home" then win.sub:Show() else win.sub:Hide() end
  if name == "home" then win.back:Hide() else win.back:Show() end
  if picker then picker:Hide() end
end

local function ago(t)
  if (tonumber(t) or 0) <= 0 then return "" end              -- no time known
  local d = now() - (tonumber(t) or 0)
  if d < 90 then return "just now" elseif d < 3600 then return floor(d / 60) .. " min ago"
  elseif d < 86400 then return floor(d / 3600) .. " h ago" else return floor(d / 86400) .. " d ago" end
end
local function safe(t) return (tostring(t or ""):gsub("|", "||")) end        -- text from others: no colour / texture codes

-- every report of yours: waiting ones, then the ones the app has news of, then arrived ones without news yet
local function myReports()
  local d, n, out, have = SV(), news(), {}, {}
  for _, r in ipairs(d.reports) do out[#out + 1] = { wait = true, title = r.title, w = waitState(r) } end
  local list = {}
  for t, x in pairs(n) do
    if type(t) == "number" and type(x) == "table" then list[#list + 1] = { ticket = t, title = x.t, s = x.s, u = unreadOf(t, x), th = x.th }; have[t] = true end
  end
  for _, r in ipairs(d.done) do
    local t = tonumber(r.ticket)
    if t and not have[t] then list[#list + 1] = { ticket = t, title = r.title, s = "arrived" }; have[t] = true end
  end
  table.sort(list, function(a, b) return a.ticket > b.ticket end)
  for _, x in ipairs(list) do out[#out + 1] = x end
  return out
end
B.MyReports = myReports

local MINE_ROWS = 12
local function drawMine()
  local list = myReports()
  for i = 1, MINE_ROWS do
    local row, r = win.rows[i], list[i]
    if r then
      row.left:SetText(r.wait and ("|cff808080-|r  " .. safe(r.title)) or ("|cffaaaaaa#" .. r.ticket .. "|r  " .. safe(r.title)))
      local WAIT = { new = "|cffffd100Waiting to be sent|r", sent = "|cff6fe3a5Sent - number after next /reload|r",
        refused = "|cffff6060Couldn't be sent|r", retry = "|cffffd100Not sent yet - trying again|r",
        noapp = "|cffffd100Waiting for ForeverDB Sync|r", wait = "|cffffd100On its way - check after /reload|r" }
      local st = r.wait and (WAIT[r.w] or WAIT.new) or r.s == "arrived" and "|cff808080Arrived|r"
        or ((r.s == "need-info" and "|cffffd100" or r.s == "fixed" and "|cff6fe3a5" or "|cffffffff") .. (STATUS[r.s] or safe(r.s)) .. "|r")
      if r.u and r.u > 0 then st = st .. "  |cffff6060(" .. r.u .. " new)|r" end
      row.right:SetText(st)
      row.ticket = (not r.wait) and r.ticket or nil
      row:Show()
    else row:Hide() end
  end
  win.mineEmpty:SetText(#list == 0 and "No reports yet. Found a bug? Go back and press \"Report a bug\"."
    or #list > MINE_ROWS and ("... and " .. (#list - MINE_ROWS) .. " older ones (ForeverDB Sync's Bug reports page has them all).")
    or "Answers from the developer arrive with ForeverDB Sync, after a /reload.")
end

-- one report: its conversation (the last messages the app passed on) and your answer
local function convoText(t)
  local n, lines = news()[t], {}
  local msgs = type(n) == "table" and type(n.m) == "table" and n.m or {}
  if #msgs >= 6 then lines[#lines + 1] = "|cff808080Older messages: the Bug reports page in ForeverDB Sync.|r" end
  for _, m in ipairs(msgs) do
    if type(m) == "table" then
      local when = "|cff808080" .. ago(m.at) .. "|r"
      if m.k == "status" then lines[#lines + 1] = "|cff9d9d9dStatus: " .. (STATUS[m.x] or safe(m.x)) .. "|r  " .. when
      elseif m.k == "thanks" then lines[#lines + 1] = "|cff6fe3a5You said thanks|r  " .. when
      else
        local who = m.w == "d" and (ACCENT .. "Developer|r") or "|cffffd100You|r"
        local files = (tonumber(m.f) or 0) > 0 and ("  |cff808080(+" .. m.f .. " file" .. (m.f == 1 and "" or "s") .. ")|r") or ""
        lines[#lines + 1] = who .. "  " .. when .. "\n" .. safe(m.x) .. files
      end
    end
  end
  for _, o in ipairs(SV().out) do
    if o.t == t and o.k == "reply" then
      lines[#lines + 1] = "|cffffd100You|r  |cff808080(on its way to the developer)|r\n" .. safe(o.x) .. (#(o.shots or {}) > 0 and ("  |cff808080(+" .. #o.shots .. " screenshot" .. (#o.shots == 1 and "" or "s") .. ")|r") or "")
    elseif o.t == t and o.k == "thanks" then lines[#lines + 1] = "|cff6fe3a5You said thanks|r  |cff808080(on its way to the developer)|r" end
  end
  if #lines == 0 then lines[1] = "|cff808080No messages yet. The developer's answers show here once ForeverDB Sync brings them (after a /reload).|r" end
  return table.concat(lines, "\n\n")
end
local function drawView()
  newsAt()                                         -- (notes a new app, see oldApp)
  local t = view.ticket
  local n = news()[t]
  local st = type(n) == "table" and n.s or "arrived"
  local title = type(n) == "table" and n.t or ""
  if title == "" then for _, r in ipairs(SV().done) do if tonumber(r.ticket) == t then title = r.title or "" end end end
  win.title:SetText(ACCENT .. "Report #" .. t .. "|r  " .. safe(title))
  local need = st == "need-info" and not queued("reply", t)
  win.vStatus:SetText("Status: |cffffffff" .. (STATUS[st] or (st == "arrived" and "Arrived" or safe(st))) .. "|r"
    .. (need and "   |cffffd100The developer needs more info - answer below.|r" or ""))
  win.vConvo:SetText(convoText(t))
  win.vChild:SetHeight(max(10, (win.vConvo:GetStringHeight() or 10) + 8))
  local thanked = (type(n) == "table" and n.th) or queued("thanks", t)
  if st == "fixed" and not thanked then win.vThanks:Show() else win.vThanks:Hide() end
  if C_Timer and C_Timer.After then C_Timer.After(0, function() if win.vScroll.GetVerticalScrollRange then win.vScroll:SetVerticalScroll(win.vScroll:GetVerticalScrollRange()) end end) end
  refresh()
end

local function build()
  if win or not CreateFrame or not UIParent then return win end
  local f = CreateFrame("Frame", "ForeverDBBugWindow", UIParent, BackdropTemplateMixin and "BackdropTemplate" or nil)
  backdrop(f)
  f:SetSize(540, 520)
  f:SetPoint("CENTER", 0, 60)
  f:SetFrameStrata(TOP_STRATA)                       -- on top of every other addon's window (user, 2026-12-12)
  f:SetToplevel(true)
  f:SetFrameLevel(TOP_LEVEL)
  f:EnableMouse(true)
  f:SetMovable(true)
  f:SetClampedToScreen(true)
  f:RegisterForDrag("LeftButton")
  f:SetScript("OnDragStart", f.StartMoving)
  f:SetScript("OnDragStop", f.StopMovingOrSizing)
  f:SetScript("OnHide", function() if picker then picker:Hide() end end)
  if type(rawget(_G, "UISpecialFrames")) == "table" then table.insert(UISpecialFrames, "ForeverDBBugWindow") end   -- Esc closes it

  f.title = label(f, ACCENT .. "Report a bug|r", "GameFontNormalLarge")
  f.title:SetPoint("TOPLEFT", 18, -16)
  f.title:SetWidth(400)                              -- a long report title stops before the Back button
  f.title:SetWordWrap(false)
  f.sub = label(f, "Goes straight to the developer. Thank you for taking the time!", "GameFontHighlightSmall")
  f.sub:SetPoint("TOPLEFT", f.title, "BOTTOMLEFT", 0, -4)
  f.close = CreateFrame("Button", nil, f, "UIPanelCloseButton")
  f.close:SetPoint("TOPRIGHT", -4, -4)
  f.back = button(f, "< Back", 80)
  f.back:SetPoint("TOPRIGHT", -36, -10)
  f.back:SetScript("OnClick", function() if mode == "view" then B:Mine() else B:Home() end end)

  -- page 1: the form
  local page = CreateFrame("Frame", nil, f)
  page:SetAllPoints()
  f.page = page

  local l1 = label(page, "Which addon?")
  l1:SetPoint("TOPLEFT", 18, -64)
  f.addonBtn = button(page, "Not sure / other", 250)
  f.addonBtn:SetPoint("LEFT", l1, "RIGHT", 12, 0)
  f.addonBtn:SetScript("OnClick", showPicker)

  local l2 = label(page, "Short title")
  l2:SetPoint("TOPLEFT", 18, -100)
  f.titleBox = CreateFrame("EditBox", nil, page, "InputBoxTemplate")
  f.titleBox:SetSize(486, 22)
  f.titleBox:SetPoint("TOPLEFT", l2, "BOTTOMLEFT", 6, -4)
  f.titleBox:SetAutoFocus(false)
  f.titleBox:SetMaxLetters(MAX_TITLE)
  f.titleBox:SetScript("OnEscapePressed", function(self) self:ClearFocus() end)
  f.titleBox:SetScript("OnTabPressed", function() f.textBox:SetFocus() end)

  local l3 = label(page, "What happened? What did you expect? How can it be made to happen again?")
  l3:SetPoint("TOPLEFT", 18, -150)
  local sf = CreateFrame("ScrollFrame", "ForeverDBBugScroll", page, "UIPanelScrollFrameTemplate")
  sf:SetPoint("TOPLEFT", l3, "BOTTOMLEFT", 0, -6)
  sf:SetSize(480, 130)
  local bg = CreateFrame("Frame", nil, page, BackdropTemplateMixin and "BackdropTemplate" or nil)
  bg:SetPoint("TOPLEFT", sf, -4, 4)
  bg:SetPoint("BOTTOMRIGHT", sf, 24, -4)
  if bg.SetBackdrop then
    bg:SetBackdrop({ bgFile = "Interface\\Buttons\\WHITE8x8", edgeFile = "Interface\\Tooltips\\UI-Tooltip-Border", edgeSize = 10,
      insets = { left = 2, right = 2, top = 2, bottom = 2 } })
    bg:SetBackdropColor(0, 0, 0, 0.5)
    bg:SetBackdropBorderColor(0.4, 0.4, 0.4, 0.8)
  end
  bg:SetFrameLevel(sf:GetFrameLevel() - 1)
  local eb = CreateFrame("EditBox", nil, sf)
  eb:SetMultiLine(true)
  eb:SetFontObject(ChatFontNormal or GameFontHighlight)
  eb:SetWidth(470)
  eb:SetAutoFocus(false)
  eb:SetMaxLetters(MAX_TEXT)
  eb:SetScript("OnEscapePressed", function(self) self:ClearFocus() end)
  eb:SetScript("OnCursorChanged", function(self, _, y, _, h)
    local top, height = sf:GetVerticalScroll(), sf:GetHeight()
    y = -y
    if y < top then sf:SetVerticalScroll(y) elseif y + h > top + height then sf:SetVerticalScroll(y + h - height) end
  end)
  sf:SetScrollChild(eb)
  sf:EnableMouse(true)
  sf:SetScript("OnMouseDown", function() eb:SetFocus() end)
  f.textBox = eb

  local l4 = label(page, "How bad is it?")
  l4:SetPoint("TOPLEFT", 18, -318)
  f.sevBtns = {}
  local prev = l4
  for i, s in ipairs(SEV) do
    local b = button(page, s[2], i == 3 and 150 or 124)
    b.sev = s[1]
    b:SetPoint("LEFT", prev, "RIGHT", i == 1 and 12 or 6, 0)
    b:SetScript("OnClick", function() form.sev = s[1]; refresh() end)
    f.sevBtns[i] = b
    prev = b
  end

  f.shotLabel = label(page, shotsText())
  f.shotLabel:SetPoint("TOPLEFT", 18, -354)
  f.snapBtn = button(page, "Take a screenshot", 150)
  f.snapBtn:SetPoint("LEFT", f.shotLabel, "RIGHT", 12, 0)
  f.snapBtn:SetScript("OnClick", function() B:Snap() end)
  f.lastBtn = button(page, "Add the one I just took", 180)
  f.lastBtn:SetPoint("LEFT", f.snapBtn, "RIGHT", 6, 0)
  f.lastBtn:SetScript("OnClick", function()
    local s = recentShot()
    if s and #form.shots < MAX_SHOTS then table.insert(form.shots, { t = s.t, name = s.name }) end
    refresh()
  end)
  local hint = label(page, "The window hides for a moment while the picture is taken. Took one with Print Screen when it happened? Add it with the button.", "GameFontDisableSmall")
  hint:SetPoint("TOPLEFT", f.shotLabel, "BOTTOMLEFT", 0, -6)
  hint:SetWidth(500)

  f.nameCheck = CreateFrame("CheckButton", nil, page, "UICheckButtonTemplate")
  f.nameCheck:SetSize(24, 24)
  f.nameCheck:SetPoint("TOPLEFT", 14, -404)
  local nl = label(page, "Add my character name, so the developer can find me in game", "GameFontHighlightSmall")
  nl:SetPoint("LEFT", f.nameCheck, "RIGHT", 2, 0)

  -- every field that goes with a report (audit 2026-12-13 #9)
  -- (3 lines at most: it ends above the red status line - review R-1 F8)
  local info = label(page, "Also sent: game version + language, realm, zone + position, class, race, level, faction, group, combat, fps, "
    .. "your addons, Lua errors (may hold other addons' text), if errors are caught. Read by the developer and his bug-fixing chats.", "GameFontDisableSmall")
  info:SetPoint("TOPLEFT", 18, -430)
  info:SetWidth(504)

  f.status = label(page, "", "GameFontRedSmall")
  f.status:SetPoint("BOTTOMLEFT", 18, 42)
  f.status:SetWidth(500)

  f.send = button(page, "Send report", 150)
  f.send:SetPoint("BOTTOMRIGHT", f, "BOTTOM", -6, 16)
  f.send:SetScript("OnClick", function() B:Submit() end)
  f.cancel = button(page, "Cancel", 150)
  f.cancel:SetPoint("BOTTOMLEFT", f, "BOTTOM", 6, 16)
  f.cancel:SetScript("OnClick", function() f:Hide() end)

  -- page 2: done
  local done = CreateFrame("Frame", nil, f)
  done:SetAllPoints()
  done:Hide()
  f.done = done
  f.doneText = label(done, "", "GameFontHighlight")
  f.doneText:SetPoint("TOPLEFT", 22, -70)
  f.doneText:SetWidth(496)
  f.link = CreateFrame("EditBox", nil, done, "InputBoxTemplate")
  f.link:SetSize(480, 22)
  f.link:SetPoint("TOPLEFT", f.doneText, "BOTTOMLEFT", 6, -14)
  f.link:SetAutoFocus(false)
  f.link:SetScript("OnEscapePressed", function(self) self:ClearFocus() end)
  f.link:SetScript("OnTextChanged", function(self) if self.url and self:GetText() ~= self.url then self:SetText(self.url); self:HighlightText() end end)
  f.link:SetScript("OnEditFocusGained", function(self) self:HighlightText() end)
  f.reload = button(done, "Reload now (sends it)", 180)
  f.reload:SetPoint("BOTTOMRIGHT", f, "BOTTOM", -6, 16)
  f.reload:SetScript("OnClick", function() if ReloadUI then ReloadUI() end end)
  f.later = button(done, "Later", 150)
  f.later:SetPoint("BOTTOMLEFT", f, "BOTTOM", 6, 16)
  f.later:SetScript("OnClick", function() f:Hide() end)
  f.another = button(done, "Report another", 150)
  f.another:SetPoint("BOTTOM", f, "BOTTOM", 0, 48)
  f.another:SetScript("OnClick", function() B:Report() end)

  -- the start page: My reports / Report a bug
  local home = CreateFrame("Frame", nil, f)
  home:SetAllPoints()
  home:Hide()
  f.home = home
  local q = label(home, "What would you like to do?", "GameFontHighlight")
  q:SetPoint("TOP", 0, -84)
  f.mineBtn = button(home, "My reports", 230)
  f.mineBtn:SetHeight(48)
  f.mineBtn:SetPoint("TOPRIGHT", home, "TOP", -8, -120)
  f.mineBtn:SetScript("OnClick", function() B:Mine() end)
  f.newBtn = button(home, "Report a bug", 230)
  f.newBtn:SetHeight(48)
  f.newBtn:SetPoint("TOPLEFT", home, "TOP", 8, -120)
  f.newBtn:SetScript("OnClick", function() B:Report() end)
  f.homeNote = label(home, "", "GameFontHighlightSmall")
  f.homeNote:SetPoint("TOP", 0, -190)
  f.homeNote:SetWidth(480)
  f.homeNote:SetJustifyH("CENTER")
  -- "Send now" while something made this session waits (user 2026-12-13): a reload is how the game hands it over
  local function sendBtn(parent)
    local b = button(parent, "Send now (reloads)", 190)
    b:SetScript("OnClick", sendNow)
    b:SetScript("OnEnter", function(self)
      if not GameTooltip then return end
      GameTooltip:SetOwner(self, "ANCHOR_TOP")
      GameTooltip:SetText("Send now", 1, 1, 1)
      GameTooltip:AddLine("Reloads your UI so the game saves what's waiting - ForeverDB Sync sends it a few seconds later. Not during a fight.", nil, nil, nil, true)
      GameTooltip:Show()
    end)
    b:SetScript("OnLeave", function() if GameTooltip then GameTooltip:Hide() end end)
    b:Hide()
    return b
  end
  f.homeSend = sendBtn(home)
  f.homeSend:SetPoint("TOP", f.homeNote, "BOTTOM", 0, -12)
  local hint2 = label(home, "Your reports, their status and the developer's answers come through ForeverDB Sync (the free Windows app) after a /reload. "
    .. "You can answer the developer and say thanks here or in the app.", "GameFontDisableSmall")
  hint2:SetPoint("BOTTOM", 0, 60)
  hint2:SetWidth(480)
  hint2:SetJustifyH("CENTER")

  -- My reports
  local mine = CreateFrame("Frame", nil, f)
  mine:SetAllPoints()
  mine:Hide()
  f.mine = mine
  f.rows = {}
  for i = 1, MINE_ROWS do
    local row = CreateFrame("Button", nil, mine)
    row:SetSize(504, 26)
    row:SetPoint("TOPLEFT", 18, -60 - (i - 1) * 28)
    row:SetHighlightTexture("Interface\\QuestFrame\\UI-QuestTitleHighlight", "ADD")
    row.left = label(row, "", "GameFontHighlight")
    row.left:SetPoint("LEFT", 6, 0)
    row.left:SetWidth(300)
    row.left:SetWordWrap(false)
    row.right = label(row, "", "GameFontHighlightSmall")
    row.right:SetPoint("RIGHT", -6, 0)
    row.right:SetJustifyH("RIGHT")
    row:SetScript("OnClick", function(self) if self.ticket then B:View(self.ticket) end end)
    f.rows[i] = row
  end
  f.mineEmpty = label(mine, "", "GameFontDisableSmall")
  f.mineEmpty:SetPoint("BOTTOMLEFT", 18, 52)
  f.mineEmpty:SetWidth(500)
  f.mineNew = button(mine, "Report a bug", 150)
  f.mineNew:SetPoint("BOTTOM", f, "BOTTOM", 0, 16)
  f.mineSend = sendBtn(mine)
  f.mineSend:SetPoint("BOTTOMLEFT", f, "BOTTOM", 4, 16)
  f.mineNew:SetScript("OnClick", function() B:Report() end)

  -- one report: the conversation and your answer
  local vw = CreateFrame("Frame", nil, f)
  vw:SetAllPoints()
  vw:Hide()
  f.view = vw
  f.vStatus = label(vw, "", "GameFontHighlightSmall")
  f.vStatus:SetPoint("TOPLEFT", 18, -44)
  f.vStatus:SetWidth(420)
  local cs = CreateFrame("ScrollFrame", "ForeverDBBugConvo", vw, "UIPanelScrollFrameTemplate")
  cs:SetPoint("TOPLEFT", 18, -66)
  cs:SetSize(480, 176)
  local cbg = CreateFrame("Frame", nil, vw, BackdropTemplateMixin and "BackdropTemplate" or nil)
  cbg:SetPoint("TOPLEFT", cs, -4, 4)
  cbg:SetPoint("BOTTOMRIGHT", cs, 24, -4)
  if cbg.SetBackdrop then
    cbg:SetBackdrop({ bgFile = "Interface\\Buttons\\WHITE8x8", edgeFile = "Interface\\Tooltips\\UI-Tooltip-Border", edgeSize = 10,
      insets = { left = 2, right = 2, top = 2, bottom = 2 } })
    cbg:SetBackdropColor(0, 0, 0, 0.35)
    cbg:SetBackdropBorderColor(0.3, 0.3, 0.3, 0.8)
  end
  cbg:SetFrameLevel(max(0, cs:GetFrameLevel() - 1))
  local child = CreateFrame("Frame", nil, cs)
  child:SetSize(468, 10)
  cs:SetScrollChild(child)
  f.vConvo = label(child, "", "GameFontHighlightSmall")
  f.vConvo:SetPoint("TOPLEFT", 4, -4)
  f.vConvo:SetWidth(460)
  f.vConvo:SetSpacing(2)
  f.vScroll, f.vChild = cs, child
  local al = label(vw, "Your answer to the developer")
  al:SetPoint("TOPLEFT", 18, -256)
  local asf = CreateFrame("ScrollFrame", "ForeverDBBugAnswerScroll", vw, "UIPanelScrollFrameTemplate")
  asf:SetPoint("TOPLEFT", al, "BOTTOMLEFT", 0, -6)
  asf:SetSize(480, 66)
  local abg = CreateFrame("Frame", nil, vw, BackdropTemplateMixin and "BackdropTemplate" or nil)
  abg:SetPoint("TOPLEFT", asf, -4, 4)
  abg:SetPoint("BOTTOMRIGHT", asf, 24, -4)
  if abg.SetBackdrop then
    abg:SetBackdrop({ bgFile = "Interface\\Buttons\\WHITE8x8", edgeFile = "Interface\\Tooltips\\UI-Tooltip-Border", edgeSize = 10,
      insets = { left = 2, right = 2, top = 2, bottom = 2 } })
    abg:SetBackdropColor(0, 0, 0, 0.5)
    abg:SetBackdropBorderColor(0.4, 0.4, 0.4, 0.8)
  end
  abg:SetFrameLevel(max(0, asf:GetFrameLevel() - 1))
  local ab = CreateFrame("EditBox", nil, asf)
  ab:SetMultiLine(true)
  ab:SetFontObject(ChatFontNormal or GameFontHighlight)
  ab:SetWidth(470)
  ab:SetAutoFocus(false)
  ab:SetMaxLetters(MAX_TEXT)
  ab:SetScript("OnEscapePressed", function(self) self:ClearFocus() end)
  ab:SetScript("OnCursorChanged", function(self, _, y, _, h)
    local top, height = asf:GetVerticalScroll(), asf:GetHeight()
    y = -y
    if y < top then asf:SetVerticalScroll(y) elseif y + h > top + height then asf:SetVerticalScroll(y + h - height) end
  end)
  asf:SetScrollChild(ab)
  asf:EnableMouse(true)
  asf:SetScript("OnMouseDown", function() ab:SetFocus() end)
  f.answerBox = ab
  f.vShotLabel = label(vw, shotsText())
  f.vShotLabel:SetPoint("TOPLEFT", 18, -356)
  f.vSnapBtn = button(vw, "Take a screenshot", 150)
  f.vSnapBtn:SetPoint("LEFT", f.vShotLabel, "RIGHT", 12, 0)
  f.vSnapBtn:SetScript("OnClick", function() B:Snap() end)
  f.vLastBtn = button(vw, "Add the one I just took", 180)
  f.vLastBtn:SetPoint("LEFT", f.vSnapBtn, "RIGHT", 6, 0)
  f.vLastBtn:SetScript("OnClick", function()
    local s = recentShot()
    if s and #view.shots < MAX_SHOTS then table.insert(view.shots, { t = s.t, name = s.name }) end
    refresh()
  end)
  f.vMsg = label(vw, "", "GameFontHighlightSmall")
  f.vMsg:SetPoint("TOPLEFT", 18, -390)
  f.vMsg:SetWidth(500)
  f.vSend = button(vw, "Send answer", 150)
  f.vSend:SetPoint("BOTTOMRIGHT", f, "BOTTOMRIGHT", -18, 16)
  f.vSend:SetScript("OnClick", function() B:Answer() end)
  f.vThanks = button(vw, "Say thanks", 150)
  f.vThanks:SetPoint("BOTTOMLEFT", f, "BOTTOMLEFT", 18, 16)
  f.vThanks:SetScript("OnClick", function() B:Thanks() end)
  f.vReload = button(vw, "Reload now (sends it)", 180)
  f.vReload:SetPoint("BOTTOM", f, "BOTTOM", 0, 16)
  f.vReload:SetScript("OnClick", function() if ReloadUI then ReloadUI() end end)
  f.vReload:Hide()

  f:Hide()
  win = f
  return f
end

-- after a fight: windows wait (never opened in combat)
-- one waiting frame and one pending action: asking again in the fight replaces it, the window opens once (audit #13)
local laterFrame, laterDo
local function later(fn, ...)
  if InCombatLockdown and InCombatLockdown() then
    if not laterDo then say("the bug report window opens when the fight is over.") end
    local args = { ... }
    laterDo = function() fn(unpack(args)) end
    if not laterFrame then
      laterFrame = CreateFrame("Frame")
      laterFrame:SetScript("OnEvent", function(self)
        self:UnregisterAllEvents()
        local go = laterDo
        laterDo = nil
        if go then go() end
      end)
    end
    laterFrame:RegisterEvent("PLAYER_REGEN_ENABLED")
    return true
  end
end
local function open()
  local f = build()
  if not f then return end
  if not f:IsShown() then f:Show() end
  toFront(f)
  return f
end

-- one line per kind of waiting report (start page, /bug status count)
local function plural(n, one, many) return n .. " " .. (n == 1 and one or many) end
function B:WaitingText()
  local c = { new = 0, sent = 0, refused = 0, retry = 0, noapp = 0, wait = 0 }
  local why, rwhy
  for _, r in ipairs(SV().reports) do
    local w = waitState(r); c[w] = c[w] + 1
    if w == "refused" then why = why or refusedWhy(r) elseif w == "retry" then rwhy = rwhy or retryWhy(r) end
  end
  local t = {}
  if c.new > 0 then t[#t + 1] = plural(c.new, "report", "reports") .. " waiting to be sent" .. (isSink() and " - press Send now." or ".") end
  if c.sent > 0 then t[#t + 1] = "|cff6fe3a5" .. plural(c.sent, "report", "reports") .. " sent|r - the ticket number shows after your next /reload." end
  if c.refused > 0 then t[#t + 1] = "|cffff6060" .. plural(c.refused, "report", "reports") .. " couldn't be sent|r: " .. safe(why) .. " (ForeverDB Sync tries again at every sync)." end
  if c.retry > 0 then t[#t + 1] = "|cffffd100" .. plural(c.retry, "report", "reports") .. " not sent yet|r (" .. safe(rwhy) .. ") - ForeverDB Sync tries again at every sync." end
  if c.wait > 0 then t[#t + 1] = (c.wait == 1 and "1 report is on its way" or (c.wait .. " reports are on their way")) .. " to ForeverDB Sync - /reload later to see the ticket number." end
  if c.noapp > 0 then t[#t + 1] = plural(c.noapp, "report waits", "reports wait") .. " for ForeverDB Sync - it hasn't run on this PC lately." end
  return table.concat(t, "\n")
end
-- /bug: the start page (My reports / Report a bug). With an addon (other addons, /bug <folder>): the form for it.
function B:Open(folder, title)
  if folder then return B:Report(folder, title) end
  B:Home()
end
function B:Home()
  if later(B.Home, B) then return end
  local f = open()
  if not f then return end
  applyOutDone()
  local u = B:Unread()
  f.mineBtn:SetText(u > 0 and ("My reports  |cffff6060(" .. u .. " new)|r") or "My reports")
  local waitingOut = 0
  for _, o in ipairs(SV().out) do if o.k ~= "seen" then waitingOut = waitingOut + 1 end end
  f.homeNote:SetText(u > 0 and "|cffffd100There's news on your reports - open My reports.|r"
    or (waitingOut > 0 and oldApp()) and ("|cffffd100" .. OLD_APP .. "|r")
    or B:WaitingText())
  local n = sendable()
  if n > 0 then f.homeSend:Show() else f.homeSend:Hide() end
  showPage("home")
end
function B:Mine()
  if later(B.Mine, B) then return end
  local f = open()
  if not f then return end
  applyOutDone()
  showPage("mine")
  drawMine()
  if sendable() > 0 then f.mineSend:Show(); f.mineNew:ClearAllPoints(); f.mineNew:SetPoint("BOTTOMRIGHT", f, "BOTTOM", -4, 16)
  else f.mineSend:Hide(); f.mineNew:ClearAllPoints(); f.mineNew:SetPoint("BOTTOM", f, "BOTTOM", 0, 16) end
end
function B:View(ticket)
  ticket = tonumber(ticket)
  if not ticket then return end
  if later(B.View, B, ticket) then return end
  local f = open()
  if not f then return end
  if view.ticket ~= ticket then view = { ticket = ticket, shots = {} }; f.answerBox:SetText("") end
  f.vMsg:SetText(""); f.vReload:Hide()
  showPage("view")
  -- read: its number goes (here at once, on the server after the next sync). The server is told the time of the
  -- newest message shown here - an answer that came in since stays new (review-1 #5)
  local n = news()[ticket]
  if unreadOf(ticket, n) > 0 then
    local shown = newest(n)
    SV().seen[ticket] = max(now(), shown)        -- (a PC clock behind the server's still counts it read)
    local o = queue("seen", ticket)
    -- at stays the time it was queued (old items are dropped by it); m = the newest message shown (review-3 #2)
    if o and shown > 0 then o.m = shown end
  end
  notifyCount()
  drawView()
end
function B:Answer()
  if not win or not view.ticket then return end
  local text = trim(win.answerBox:GetText())
  if #text < 2 and #view.shots == 0 then win.vMsg:SetText("|cffff6060Write your answer first (or add a screenshot).|r"); win.answerBox:SetFocus() return end
  local o, err = queue("reply", view.ticket, text, view.shots)
  if not o then win.vMsg:SetText("|cffff6060" .. err .. "|r") return end
  win.answerBox:SetText(""); view.shots = {}
  win.vMsg:SetText(oldApp() and ("Saved. " .. OLD_APP) or isSink() and "Saved - it goes to the developer after |cffffffff/reload|r (or logout)."
    or "Saved - it goes to the developer with ForeverDB Sync (the free Windows app) once it runs on this PC.")
  win.vReload:Show()
  drawView()
end
function B:Thanks()
  if not win or not view.ticket then return end
  local o, err = queue("thanks", view.ticket)
  if not o then win.vMsg:SetText("|cffff6060" .. err .. "|r") return end
  win.vMsg:SetText(oldApp() and ("Thank you! " .. OLD_APP) or "Thank you! The developer gets your thanks after |cffffffff/reload|r.")
  win.vReload:Show()
  drawView()
end
-- the report form (an addon can be picked in advance)
function B:Report(folder, title)
  if later(B.Report, B, folder, title) then return end
  local f = build()
  if not f then return end
  local name
  if folder then
    local _, family = addonList()
    for _, a in ipairs(family) do if a.folder:lower() == tostring(folder):lower() then folder, name = a.folder, a.title end end
    name = name or folder
  end
  resetForm(folder, name)
  f.addonBtn:SetText(name or "Not sure / other")
  f.titleBox:SetText(title or "")
  f.textBox:SetText("")
  f.nameCheck:SetChecked(false)
  f.status:SetText("")
  showPage("form")
  refresh()
  f:Show()
  toFront(f)
  f.titleBox:SetFocus()
end

function B:Snap()
  if not win or not Screenshot then return end
  if #curShots() >= MAX_SHOTS then return end
  local cvar = (C_CVar and C_CVar.GetCVar) or GetCVar
  local setCvar = (C_CVar and C_CVar.SetCVar) or SetCVar
  pendingShot = { format = cvar and cvar("screenshotFormat") or nil, t = now() }
  if setCvar and pendingShot.format and pendingShot.format ~= "jpg" and pendingShot.format ~= "jpeg" then pcall(setCvar, "screenshotFormat", "jpg") end
  win:Hide()
  local function go() pcall(Screenshot) end
  if C_Timer and C_Timer.After then C_Timer.After(0.15, go) else go() end
  -- should the game not answer, bring the window back anyway (only for this screenshot: an older timer must not
  -- cancel a newer one taken within 4 seconds)
  local this = pendingShot
  if C_Timer and C_Timer.After then C_Timer.After(4, function() if pendingShot and pendingShot == this then B:ShotDone(false) end end) end
end

function B:ShotDone(ok)
  local p = pendingShot
  if not p then return end
  pendingShot = nil
  local setCvar = (C_CVar and C_CVar.SetCVar) or SetCVar
  if p.format and p.format ~= "jpg" and p.format ~= "jpeg" and setCvar then pcall(setCvar, "screenshotFormat", p.format) end
  if ok then
    local t = now()
    local s = { t = t, name = stamp(t), ours = true }
    table.insert(recentShots, s)
    table.insert(curShots(), { t = t, name = s.name })
  end
  if win then
    win:Show()
    toFront(win)
    if not ok then
      local msg = "The screenshot didn't work - try again, or press Print Screen and use \"Add the one I just took\"."
      if mode == "view" then win.vMsg:SetText("|cffff6060" .. msg .. "|r") else win.status:SetText(msg) end
    end
    refresh()
  end
end

function B:Submit()
  if not win then return end
  local title = trim(win.titleBox:GetText())
  local text = trim(win.textBox:GetText())
  if #title < 4 then win.status:SetText("Give it a short title first (a few words)."); win.titleBox:SetFocus() return end
  if #text < 10 then win.status:SetText("Tell a little about what happened (a sentence or two is fine)."); win.textBox:SetFocus() return end
  local ok, ctx = pcall(context, win.nameCheck:GetChecked() and true or false)
  if not ok then ctx = { failed = tostring(ctx) } end
  local r, err = saveReport({ addon = form.addon or "", addonTitle = form.addonTitle or "", title = title, text = text, sev = form.sev or 2, shots = form.shots, ctx = ctx })
  if not r then win.status:SetText(err) return end
  showPage("done")
  win.doneText:SetText(finishMessage(r))
  local sink = isSink()
  local url = "https://github.com/foreverfraddons/forever-db/releases?q=sync-app"
  win.link.url = (not sink) and url or nil
  if sink then win.link:Hide() else win.link:Show(); win.link:SetText(url) end
  say(("bug report saved (%s). %s"):format(r.id, sink and "It goes out after /reload or logout." or "It waits for ForeverDB Sync - /bug status shows reports waiting."))
end

---------------------------------------------------------------------------
-- Slash commands and events
---------------------------------------------------------------------------
local function status()
  local d = SV()
  if #d.reports == 0 and #d.done == 0 then say("no bug reports yet. /bug opens the window.") return end
  local SAY = { new = isSink() and "waiting to be sent (Send now on /bug, or /reload)" or "waiting for ForeverDB Sync",
    sent = "sent - the ticket number shows after your next /reload", wait = "on its way to ForeverDB Sync - /reload later for the ticket number",
    noapp = "waiting for ForeverDB Sync (it hasn't run on this PC lately)" }
  for _, r in ipairs(d.reports) do
    local w = waitState(r)
    say(("%s: \"%s\" (%s)"):format(w == "refused" and ("couldn't be sent - the server said: " .. safe(refusedWhy(r)) .. " (tried again at every sync)")
      or w == "retry" and ("not sent yet (" .. safe(retryWhy(r)) .. ") - tried again at every sync") or SAY[w], safe(r.title or "?"), r.id))
  end
  for i = 1, min(5, #d.done) do local r = d.done[i]; say(("arrived: \"%s\" - ticket #%s"):format(safe(r.title or "?"), tostring(r.ticket))) end
  if #d.reports > 0 and not isSink() then say("ForeverDB Sync (Windows app) sends waiting reports: https://github.com/foreverfraddons/forever-db/releases?q=sync-app") end
end
local function command(msg)
  msg = trim(msg)
  local low = msg:lower()
  local bb = rawget(_G, "ForeverDBBugButton")
  if low == "status" or low == "list" then status()
  elseif low == "button" or low:match("^button%s") then
    if type(bb) == "table" and bb.Command then bb:Command(msg:sub(7))
    else say("the bug button is its own addon: tick \"ForeverDB - Bug Button\" in the AddOns list (character select screen), then /reload.") end
  elseif low == "mine" or low == "reports" then B:Mine()
  elseif low == "new" or low == "report" then B:Report()
  elseif low == "help" then say("/bug - your reports or a new one | /bug new - report a bug | /bug mine - your reports | /bug <addon folder> - report, addon picked (e.g. /bug Questicus) | /bug status - in chat | /bug button - show / hide the blue bug button")
  elseif msg ~= "" then B:Open(msg) else B:Open() end
end
B.Command = command

-- is /cmd another addon's? The game's own table of slash words when it has one, else each command's SLASH_<NAME>n
-- names - never a walk over all of _G (audit #15)
local function slashTaken(cmd)
  local hash = rawget(_G, "hash_SlashCmdList")
  if type(hash) == "table" then
    local f = hash[cmd:upper()]
    if f ~= nil then return f ~= (SlashCmdList and SlashCmdList.FDBBUG) end
  end
  if type(SlashCmdList) ~= "table" then return false end
  for name in pairs(SlashCmdList) do
    if type(name) == "string" and name ~= "FDBBUG" then
      for i = 1, 20 do
        local v = rawget(_G, "SLASH_" .. name .. i)
        if v == nil then break end
        if type(v) == "string" and v:lower() == cmd then return true end
      end
    end
  end
  return false
end
B.SlashTaken = slashTaken
SLASH_FDBBUG1, SLASH_FDBBUG2 = "/fdbbug", "/bugreport"
if type(rawget(_G, "SlashCmdList")) == "table" then SlashCmdList["FDBBUG"] = command end

local ev = CreateFrame("Frame")
B.frame = ev
for _, e in ipairs({ "ADDON_LOADED", "PLAYER_LOGIN", "PLAYER_LOGOUT", "SCREENSHOT_SUCCEEDED", "SCREENSHOT_FAILED", "ADDON_ACTION_BLOCKED", "ADDON_ACTION_FORBIDDEN" }) do
  pcall(ev.RegisterEvent, ev, e)
end
ev:SetScript("OnEvent", function(_, e, a1, a2)
  if e == "ADDON_LOADED" and a1 == ADDON then
    SV()
    pcall(markOnDisk)                                -- what the last reload / logout saved (see onDisk)
  elseif e == "PLAYER_LOGIN" then
    pcall(applyReceipts)
    pcall(applyOutDone)
    pcall(oldApp)                                    -- notes that a 1.0.26+ app has written news here
    -- the blue bug's number, and a line in chat when the developer answered
    if C_Timer and C_Timer.After then
      C_Timer.After(1, function() pcall(notifyCount) end)
      C_Timer.After(12, function()
        local ok, u = pcall(B.Unread, B)
        if ok and u > 0 then
          local need = false
          for t, x in pairs(news()) do if type(x) == "table" and x.s == "need-info" and unreadOf(t, x) > 0 then need = true end end
          say(need and "the developer needs more info on one of your bug reports - type /bug and open My reports."
            or ("news on your bug reports (%d update%s) - type /bug to read."):format(u, u == 1 and "" or "s"))
        end
        -- answers / thanks that an older ForeverDB Sync can't send (user, 2026-12-12: say so)
        local d = SV()
        local waitingOut = 0
        for _, o in ipairs(d.out) do if o.k ~= "seen" then waitingOut = waitingOut + 1 end end
        if waitingOut > 0 and oldApp() then say(OLD_APP) end
      end)
    end
    -- /bug only when no other addon uses it (checked once everything has loaded)
    if C_Timer and C_Timer.After then
      C_Timer.After(2, function()
        if not slashTaken("/bug") then SLASH_FDBBUG3 = "/bug"; B.bugSlash = true end
      end)
    end
    local d = SV()
    if #d.reports > 0 and C_Timer and C_Timer.After then
      C_Timer.After(15, function()
        -- (they were saved by this reload: with the app running they're on their way now - user 2026-12-13)
        local c = { sent = 0, refused = 0, retry = 0, noapp = 0, wait = 0, new = 0 }
        for _, r in ipairs(d.reports) do local w = waitState(r); c[w] = c[w] + 1 end
        if c.sent > 0 then say(("%d bug report%s sent to ForeverDB Sync - the ticket number shows after your next /reload."):format(c.sent, c.sent == 1 and "" or "s")) end
        if c.refused + c.retry > 0 then local k = c.refused + c.retry; say(("%d bug report%s couldn't be sent yet - /bug status says why."):format(k, k == 1 and "" or "s")) end
        if c.wait > 0 then say(("%d bug report%s on %s way to ForeverDB Sync - /reload later to see the ticket number."):format(c.wait, c.wait == 1 and " is" or "s are", c.wait == 1 and "its" or "their")) end
        -- (reports made in the first seconds of this session aren't counted here: they go out at the next reload)
        if c.noapp > 0 then
          local k = c.noapp
          if isSink() then say(("%d bug report%s wait%s for ForeverDB Sync - start it, then /reload."):format(k, k == 1 and "" or "s", k == 1 and "s" or ""))
          else say(("%d bug report%s wait%s for ForeverDB Sync. /bug status for the link."):format(k, k == 1 and "" or "s", k == 1 and "s" or "")) end
        end
      end)
    end
  elseif e == "PLAYER_LOGOUT" then
    local d = SV()
    d.lastErrors = {}
    for i = #errors, max(1, #errors - 9), -1 do
      local e = errors[i]
      if e.a and not e.v then e.v = meta(e.a, "Version") end          -- remembered, to tell later if it was updated since
      d.lastErrors[#d.lastErrors + 1] = e
    end
  elseif e == "SCREENSHOT_SUCCEEDED" then
    if pendingShot then B:ShotDone(true)
    else
      local t = now()
      table.insert(recentShots, { t = t, name = stamp(t) })
      while #recentShots > 10 do table.remove(recentShots, 1) end
      if win and win:IsShown() then refresh() end
    end
  elseif e == "SCREENSHOT_FAILED" then
    if pendingShot then B:ShotDone(false) end
  elseif e == "ADDON_ACTION_BLOCKED" or e == "ADDON_ACTION_FORBIDDEN" then
    -- the blocked addon goes on this error's own entry (a repeat used to mark whichever error came last - audit #8)
    pcall(noteError, ("%s: %s tried to call %s"):format(e == "ADDON_ACTION_BLOCKED" and "Blocked" or "Forbidden", tostring(a1), tostring(a2)), "", "blocked", a1 and tostring(a1) or nil)
  end
end)
