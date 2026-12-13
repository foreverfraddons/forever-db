-- ForeverDB - Bug Button: a little blue bug on the screen (like the WoW Forever beta's bug reporter button).
-- Click it to report a bug in one of Fatedfr's addons (opens ForeverDB_Collector's /bug window).
-- Asked once at the first login (opt in); off again any time: untick "ForeverDB - Bug Button" in the AddOns list,
-- or /bug button. Drag to move; right-click: hide until the next login.
-- A red number on the bug = updates on your reports (answers, status changes) (ForeverDB_Collector tells it: SetCount).
local ADDON = ...
local MEDIA = "Interface\\AddOns\\" .. ADDON .. "\\Media\\"
local ACCENT = "|cff4fd1c5"
local BB = { version = 2, count = 0 }
_G.ForeverDBBugButton = BB

local function say(msg) if DEFAULT_CHAT_FRAME then DEFAULT_CHAT_FRAME:AddMessage(ACCENT .. "ForeverDB|r: " .. msg) end end
local function DB()
  local d = rawget(_G, "ForeverDBBugButtonDB")
  if type(d) ~= "table" then d = {}; _G.ForeverDBBugButtonDB = d end
  return d
end
local function report() local r = rawget(_G, "ForeverDBBugReport"); return type(r) == "table" and r or nil end

---------------------------------------------------------------------------
-- The bug
---------------------------------------------------------------------------
local btn
local function savePos()
  local p, _, rp, x, y = btn:GetPoint(1)
  DB().pos = { p or "TOP", rp or "TOP", math.floor((x or 0) + 0.5), math.floor((y or 0) + 0.5) }
end
local function place()
  local p = DB().pos
  btn:ClearAllPoints()
  if type(p) == "table" and p[1] then btn:SetPoint(p[1], UIParent, p[2] or p[1], tonumber(p[3]) or 0, tonumber(p[4]) or 0)
  else btn:SetPoint("TOP", UIParent, "TOP", 0, -46) end            -- top centre, like the beta's
end
local function build()
  if btn or not CreateFrame or not UIParent then return btn end
  local b = CreateFrame("Button", nil, UIParent)          -- (no global name - audit 2026-12-13 #16; BB.btn)
  BB.btn = b
  b:SetSize(34, 34)
  b:SetFrameStrata("MEDIUM")
  b:SetClampedToScreen(true)
  b:SetMovable(true)
  b:EnableMouse(true)
  b:RegisterForClicks("LeftButtonUp", "RightButtonUp")
  b:RegisterForDrag("LeftButton")
  b.glow = b:CreateTexture(nil, "BACKGROUND")
  b.glow:SetTexture(MEDIA .. "bug_glow")
  b.glow:SetPoint("CENTER")
  b.glow:SetSize(58, 58)
  b.glow:SetBlendMode("ADD")
  b.glow:SetAlpha(0.35)
  b.icon = b:CreateTexture(nil, "ARTWORK")
  b.icon:SetTexture(MEDIA .. "bug")
  b.icon:SetAllPoints()
  -- the number of new answers (1, 2, 3 ...): a red dot at the top right
  b.badge = CreateFrame("Frame", nil, b)
  b.badge:SetSize(18, 18)
  b.badge:SetPoint("TOPRIGHT", 6, 5)
  b.badge:SetFrameLevel(b:GetFrameLevel() + 5)
  b.badge.bg = b.badge:CreateTexture(nil, "ARTWORK")
  b.badge.bg:SetTexture("Interface\\Buttons\\WHITE8x8")
  b.badge.bg:SetVertexColor(0.86, 0.18, 0.18, 1)
  b.badge.bg:SetAllPoints()
  if b.badge.bg.SetMask then pcall(b.badge.bg.SetMask, b.badge.bg, "Interface\\CharacterFrame\\TempPortraitAlphaMask") end   -- round
  b.badge.text = b.badge:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
  b.badge.text:SetPoint("CENTER", 0, 0)
  b.badge:Hide()
  b:SetScript("OnDragStart", function(self) self.moving = true; self:StartMoving() end)
  b:SetScript("OnDragStop", function(self) self:StopMovingOrSizing(); self.moving = nil; savePos() end)
  b:SetScript("OnEnter", function(self)
    self.glow:SetAlpha(0.9); self.icon:SetVertexColor(1.15, 1.15, 1.15)
    if GameTooltip then
      GameTooltip:SetOwner(self, "ANCHOR_BOTTOM")
      GameTooltip:AddLine("Report a bug", 0.45, 0.75, 1)
      if (BB.count or 0) > 0 then
        GameTooltip:AddLine(BB.count .. " update" .. (BB.count == 1 and "" or "s") .. " on your bug reports - click, then My reports.", 1, 0.82, 0, true)
      end
      GameTooltip:AddLine("Found something broken in Command Center, Questicus, EyeKneed, EverArrow, ForeverDB or another of Fatedfr's addons? Click to tell the developer.", 1, 1, 1, true)
      GameTooltip:AddLine(" ")
      GameTooltip:AddDoubleLine("Click", "report a bug", 0.6, 0.6, 0.6, 1, 1, 1)
      GameTooltip:AddDoubleLine("Drag", "move the bug", 0.6, 0.6, 0.6, 1, 1, 1)
      GameTooltip:AddDoubleLine("Right-click", "hide until next login", 0.6, 0.6, 0.6, 1, 1, 1)
      GameTooltip:AddLine("Turn it off for good: untick \"ForeverDB - Bug Button\" in the AddOns list, or /bug button.", 0.6, 0.6, 0.6, true)
      GameTooltip:Show()
    end
  end)
  b:SetScript("OnLeave", function(self)
    self.glow:SetAlpha(0.35); self.icon:SetVertexColor(1, 1, 1)
    if GameTooltip then GameTooltip:Hide() end
  end)
  b:SetScript("OnMouseDown", function(self) if not self.moving then self.icon:SetPoint("TOPLEFT", 1, -1); self.icon:SetPoint("BOTTOMRIGHT", 1, -1) end end)
  b:SetScript("OnMouseUp", function(self) self.icon:ClearAllPoints(); self.icon:SetAllPoints() end)
  b:SetScript("OnClick", function(_, mouse)
    if mouse == "RightButton" then
      BB:Hide()
      say("bug button hidden until your next login. /bug button brings it back; untick \"ForeverDB - Bug Button\" in the AddOns list to turn it off for good.")
      return
    end
    local r = report()
    if r and r.Open then r:Open() else say("the bug report window comes with ForeverDB - Collector - turn it on in the AddOns list.") end
  end)
  b:Hide()
  btn = b
  place()
  return b
end

-- the number on the bug (0 = none)
function BB:SetCount(n)
  n = math.max(0, math.floor(tonumber(n) or 0))
  BB.count = n
  if not btn then return end
  if n > 0 then
    btn.badge.text:SetText(n > 9 and "9+" or tostring(n))
    btn.badge:Show()
  else btn.badge:Hide() end
end
function BB:Show() if build() then btn:Show(); BB:SetCount(BB.count) end end
function BB:Hide() if btn then btn:Hide() end end
function BB:IsShown() return btn and btn:IsShown() or false end
function BB:SetOn(on)
  local d = DB()
  d.on, d.asked = on and true or false, d.asked or (time and time()) or 1
  if on then BB:Show() else BB:Hide() end
end
function BB:ResetPosition() DB().pos = nil; if btn then place() end end

---------------------------------------------------------------------------
-- First login: ask (our own little window - never StaticPopup, which taints)
---------------------------------------------------------------------------
local ask
local function closeAsk() if ask then ask:Hide() end end
local function showAsk()
  if not ask then
    local f = CreateFrame("Frame", nil, UIParent, BackdropTemplateMixin and "BackdropTemplate" or nil)   -- (BB.ask)
    BB.ask = f
    f:SetSize(440, 196)
    f:SetPoint("CENTER", 0, 140)
    f:SetFrameStrata("TOOLTIP")                      -- on top of every other addon's window, like the report window
    f:SetToplevel(true)
    f:EnableMouse(true)
    f:SetMovable(true)
    f:RegisterForDrag("LeftButton")
    f:SetScript("OnDragStart", f.StartMoving)
    f:SetScript("OnDragStop", f.StopMovingOrSizing)
    if f.SetBackdrop then
      f:SetBackdrop({ bgFile = "Interface\\Buttons\\WHITE8x8", edgeFile = "Interface\\Tooltips\\UI-Tooltip-Border", edgeSize = 14,
        insets = { left = 3, right = 3, top = 3, bottom = 3 } })
      f:SetBackdropColor(0.04, 0.08, 0.08, 0.97)
      f:SetBackdropBorderColor(0.31, 0.82, 0.77, 0.9)
    end
    f.pic = f:CreateTexture(nil, "ARTWORK")
    f.pic:SetTexture(MEDIA .. "bug")
    f.pic:SetSize(48, 48)
    f.pic:SetPoint("TOPLEFT", 18, -18)
    f.title = f:CreateFontString(nil, "OVERLAY", "GameFontNormalLarge")
    f.title:SetPoint("TOPLEFT", f.pic, "TOPRIGHT", 12, -2)
    f.title:SetText(ACCENT .. "A bug button?|r")
    f.text = f:CreateFontString(nil, "OVERLAY", "GameFontHighlight")
    f.text:SetPoint("TOPLEFT", f.title, "BOTTOMLEFT", 0, -8)
    f.text:SetWidth(340)
    f.text:SetJustifyH("LEFT")
    f.text:SetText("Put a little blue bug on your screen? Click it any time to report a bug in one of Fatedfr's addons "
      .. "(Command Center, Questicus, EyeKneed, EverArrow, ForeverDB ...). Drag it anywhere.\n\n"
      .. "Turn it off any time: untick |cffffffffForeverDB - Bug Button|r in the AddOns list, or type /bug button.")
    f.yes = CreateFrame("Button", nil, f, "UIPanelButtonTemplate")
    f.yes:SetSize(150, 24)
    f.yes:SetPoint("BOTTOMRIGHT", f, "BOTTOM", -6, 14)
    f.yes:SetText("Yes, show it")
    f.yes:SetScript("OnClick", function() closeAsk(); BB:SetOn(true); say("bug button on - click the blue bug to report a bug. Drag it to move it.") end)
    f.no = CreateFrame("Button", nil, f, "UIPanelButtonTemplate")
    f.no:SetSize(150, 24)
    f.no:SetPoint("BOTTOMLEFT", f, "BOTTOM", 6, 14)
    f.no:SetText("No thanks")
    f.no:SetScript("OnClick", function() closeAsk(); BB:SetOn(false); say("no bug button. /bug still opens the bug report window; /bug button shows the bug if you change your mind.") end)
    f:Hide()
    ask = f
  end
  ask:Show()
  if ask.Raise then ask:Raise() end
end
BB.Ask = showAsk

-- ask when nothing else is on screen: not in combat, not while the collector's own first-login question shows
local function askWhenQuiet(tries)
  tries = tries or 0
  local busy = (InCombatLockdown and InCombatLockdown())
    or (rawget(_G, "DBCollectorWindow") and DBCollectorWindow:IsShown())
    or (rawget(_G, "ForeverDBBugWindow") and ForeverDBBugWindow:IsShown())
  if busy and tries < 60 then
    if C_Timer and C_Timer.After then C_Timer.After(10, function() askWhenQuiet(tries + 1) end) end
    return
  end
  if not DB().asked then showAsk() end
end

-- /bug button [on | off | reset] (ForeverDB_Collector's /bug passes "button ..." here)
function BB:Command(rest)
  rest = (rest or ""):lower():gsub("^%s+", ""):gsub("%s+$", "")
  if rest == "on" or (rest == "" and not BB:IsShown()) then BB:SetOn(true); say("bug button on. /bug button off hides it.")
  elseif rest == "off" or rest == "" then BB:SetOn(false); say("bug button off. /bug button brings it back.")
  elseif rest == "reset" then BB:ResetPosition(); BB:SetOn(true); say("bug button back at the top of the screen.")
  else say("/bug button - show / hide the bug | /bug button reset - put it back at the top") end
end

local ev = CreateFrame("Frame")
BB.frame = ev
ev:RegisterEvent("PLAYER_LOGIN")
ev:SetScript("OnEvent", function()
  local d = DB()
  -- the number of new answers, from the report window (it also tells us when it changes)
  local r = report()
  if r and r.Unread then local ok, n = pcall(r.Unread, r); if ok then BB.count = tonumber(n) or 0 end end
  if d.on then BB:Show()
  elseif not d.asked and C_Timer and C_Timer.After then C_Timer.After(25, askWhenQuiet) end
end)
