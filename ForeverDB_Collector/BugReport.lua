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
local ADDON = ...
local VERSION = 1

local old = rawget(_G, "ForeverDBBugReport")
if type(old) == "table" and (old.version or 0) >= VERSION then return end

local B = { version = VERSION }
_G.ForeverDBBugReport = B

local MAX_WAITING, MAX_SHOTS, SHOT_RECENT = 10, 3, 15 * 60
local MAX_TEXT, MAX_TITLE = 3000, 120
local ACCENT = "|cff4fd1c5"
local floor, min, max = math.floor, math.min, math.max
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
local function noteError(msg, stack, kind)
  msg = tostring(msg or "?")
  local key = msg:sub(1, 300)
  local e = errIndex[key]
  if e then e.n = e.n + 1; e.t = now(); return end
  stack = tostring(stack or "")
  e = { m = msg:sub(1, 600), s = stack:sub(1, 1500), n = 1, t = now(), k = kind, a = folderOf(msg) or folderOf(stack) }
  errIndex[key] = e
  errors[#errors + 1] = e
  if #errors > 40 then
    local gone = table.remove(errors, 1)
    errIndex[gone.m:sub(1, 300)] = nil
  end
end
B.NoteError = noteError
B.errors = errors

do
  -- wrap the current error handler (Blizzard's or another addon's): note the error, then let it do its job.
  -- BugGrabber keeps the handler for itself; then its own list is read when a report is made.
  local ok = pcall(function()
    local prev = geterrorhandler and geterrorhandler()
    if not (prev and seterrorhandler) then return end
    seterrorhandler(function(msg, ...)
      pcall(noteError, msg, debugstack and debugstack(3) or "", "error")
      return prev(msg, ...)
    end)
  end)
  B.hooked = ok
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
  CrawlerCompendium = true, LexiconChat = true, CCBOAB = true, ForeverDB = true, ForeverDB_Collector = true, ForeverDB_Nav = true,
}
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
      local okp, pos = pcall(C_Map.GetPlayerMapPosition, m, "player")
      if okp and pos and pos.GetXY then
        local x, y = pos:GetXY()
        if x and y then w.x, w.y = floor(x * 1000 + 0.5) / 10, floor(y * 1000 + 0.5) / 10 end
      end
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
  if withName then ctx.character = UnitName and UnitName("player") or nil end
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

local function isSink()
  local c = rawget(_G, "DBCollector")
  if type(c) == "table" and c.IsSink then local ok, v = pcall(c.IsSink, c); if ok then return v end end
  local s = tonumber(rawget(_G, "DBCollectorSync"))
  return s ~= nil and now() - s < 30 * 86400
end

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
  local p = CreateFrame("Frame", "ForeverDBBugPicker", win, BackdropTemplateMixin and "BackdropTemplate" or nil)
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

local function shotsText()
  local n = #(form.shots or {})
  return ("Screenshots: %d of %d"):format(n, MAX_SHOTS)
end
local function recentShot()
  local newest
  for _, s in ipairs(recentShots) do
    if not s.ours and now() - s.t <= SHOT_RECENT then
      local used = false
      for _, x in ipairs(form.shots or {}) do if x.name == s.name then used = true end end
      if not used and (not newest or s.t > newest.t) then newest = s end
    end
  end
  return newest
end

refresh = function()
  if not win then return end
  local n = #(form.shots or {})
  win.shotLabel:SetText(shotsText())
  if n >= MAX_SHOTS then win.snapBtn:Disable() else win.snapBtn:Enable() end
  local r = recentShot()
  if r and n < MAX_SHOTS then
    local mins = floor((now() - r.t) / 60)
    win.lastBtn:SetText(mins < 1 and "Add the one I just took" or ("Add the one from " .. mins .. " min ago"))
    win.lastBtn:Show()
  else win.lastBtn:Hide() end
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
  f.sub = label(f, "Goes straight to the developer. Thank you for taking the time!", "GameFontHighlightSmall")
  f.sub:SetPoint("TOPLEFT", f.title, "BOTTOMLEFT", 0, -4)
  f.close = CreateFrame("Button", nil, f, "UIPanelCloseButton")
  f.close:SetPoint("TOPRIGHT", -4, -4)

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

  local info = label(page, "Also sent so the bug can be found: game version, zone and map position, class / race / level, your addon list with versions "
    .. "and recent Lua errors. Nothing else - no chat, no account.", "GameFontDisableSmall")
  info:SetPoint("TOPLEFT", 18, -436)
  info:SetWidth(504)

  f.status = label(page, "", "GameFontRedSmall")
  f.status:SetPoint("BOTTOMLEFT", 18, 50)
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
  f.another:SetScript("OnClick", function() B:Open() end)

  f:Hide()
  win = f
  return f
end

function B:Open(folder, title)
  if InCombatLockdown and InCombatLockdown() then
    say("the bug report window opens when the fight is over.")
    local w = CreateFrame("Frame")
    w:RegisterEvent("PLAYER_REGEN_ENABLED")
    w:SetScript("OnEvent", function(self) self:UnregisterAllEvents(); B:Open(folder, title) end)
    return
  end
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
  f.page:Show(); f.done:Hide()
  refresh()
  f:Show()
  toFront(f)
  f.titleBox:SetFocus()
end

function B:Snap()
  if not win or not Screenshot then return end
  if #form.shots >= MAX_SHOTS then return end
  local cvar = (C_CVar and C_CVar.GetCVar) or GetCVar
  local setCvar = (C_CVar and C_CVar.SetCVar) or SetCVar
  pendingShot = { format = cvar and cvar("screenshotFormat") or nil, t = now() }
  if setCvar and pendingShot.format and pendingShot.format ~= "jpg" and pendingShot.format ~= "jpeg" then pcall(setCvar, "screenshotFormat", "jpg") end
  win:Hide()
  local function go() pcall(Screenshot) end
  if C_Timer and C_Timer.After then C_Timer.After(0.15, go) else go() end
  -- should the game not answer, bring the window back anyway
  if C_Timer and C_Timer.After then C_Timer.After(4, function() if pendingShot then B:ShotDone(false) end end) end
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
    table.insert(form.shots, { t = t, name = s.name })
  end
  if win then
    win:Show()
    toFront(win)
    if not ok then win.status:SetText("The screenshot didn't work - try again, or press Print Screen and use \"Add the one I just took\".") end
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
  win.page:Hide(); win.done:Show()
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
  for _, r in ipairs(d.reports) do say(("waiting to be sent: \"%s\" (%s)"):format(r.title or "?", r.id)) end
  for i = 1, min(5, #d.done) do local r = d.done[i]; say(("arrived: \"%s\" - ticket #%s"):format(r.title or "?", tostring(r.ticket))) end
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
  elseif low == "help" then say("/bug - report a bug | /bug <addon folder> - pre-pick the addon (e.g. /bug Questicus) | /bug status - your reports | /bug button - show / hide the blue bug button")
  elseif msg ~= "" then B:Open(msg) else B:Open() end
end
B.Command = command

local function slashTaken(cmd)
  for k, v in pairs(_G) do
    if type(k) == "string" and k:sub(1, 6) == "SLASH_" and type(v) == "string" and v:lower() == cmd and not k:find("^SLASH_FDBBUG") then return true end
  end
  return false
end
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
  elseif e == "PLAYER_LOGIN" then
    pcall(applyReceipts)
    -- /bug only when no other addon uses it (checked once everything has loaded)
    if C_Timer and C_Timer.After then
      C_Timer.After(2, function()
        if not slashTaken("/bug") then SLASH_FDBBUG3 = "/bug"; B.bugSlash = true end
      end)
    end
    local d = SV()
    if #d.reports > 0 and C_Timer and C_Timer.After then
      C_Timer.After(15, function()
        if isSink() then say(("%d bug report%s will be sent by ForeverDB Sync after your next /reload or logout."):format(#d.reports, #d.reports == 1 and "" or "s"))
        else say(("%d bug report%s wait%s for ForeverDB Sync. /bug status for the link."):format(#d.reports, #d.reports == 1 and "" or "s", #d.reports == 1 and "s" or "")) end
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
    pcall(noteError, ("%s: %s tried to call %s"):format(e == "ADDON_ACTION_BLOCKED" and "Blocked" or "Forbidden", tostring(a1), tostring(a2)), "", "blocked")
    local last = errors[#errors]
    if last and not last.a then last.a = tostring(a1) end
  end
end)
