-- EyeKneed: walking paths on ForeverDB_Nav, the navmesh built from WoW Forever's own world (ground, buildings,
-- bridges, rocks and trees, every floor) with Recast. Also the reference reader for EverArrow / Questicus:
-- copy it freely.
--
-- ForeverDBNav[mapID] = { v = 1, o = 17066.67, tile = 533.333, tiles = { ["tx_ty"] = "<string>" } }
-- A tile string (base 64, 6 bits a char, low first):
--   nv (3) np (3) zbase + 2048 (3)
--   nv x [ x (2) y (2): half yards from the tile's north / east edge; z (3): half yards above zbase ]
--   (polygons' vertex indices are 2 characters, 3 when the tile has more than 4,095 vertices)
--   np x [ area + (corners - 3) * 4 (1): area 1 ground, 2 deep water (swim), 3 road; corners x vertex (2) ]
-- World X = o - ty * tile - x / 2, Y = o - tx * tile - y / 2. Polygons sharing an edge are neighbours; across
-- tile edges, edges on the same line that overlap (and are within a step's height) join.
local I = EyeKneed
local M = {}
I.Mesh = M

local B64 = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"
local DEC = {}
for k = 1, 64 do DEC[B64:byte(k)] = k - 1 end
local byte, floor, sqrt, huge = string.byte, math.floor, math.sqrt, math.huge

M.COST = { [1] = 1, [2] = 3, [3] = 1 }   -- per yard: ground, swimming, road
M.ROAD_BIAS = 0.4                        -- with roads preferred, a road yard costs this much of a ground yard
M.MAX_NODES = 40000                      -- polygons looked at before giving up (a long way: a straight line)

local tiles = {}                         -- [inst] = { [tileKey] = tile }
local loaded, tried = false, false

-- the data: ForeverDB_Nav (load on demand), else nothing
local function data(inst)
  local d = ForeverDBNav and ForeverDBNav[inst]
  if d or tried then return d end
  tried = true
  if InCombatLockdown and InCombatLockdown() then tried = false; return nil end
  local load = (C_AddOns and C_AddOns.LoadAddOn) or LoadAddOn
  if load then pcall(load, "ForeverDB_Nav") end
  return ForeverDBNav and ForeverDBNav[inst]
end
function M.Has(inst) return data(inst) ~= nil end
function M.Forget() wipe(tiles); tried = false; if M._forgetUsed then M._forgetUsed() end end

local function num(s, p, n)
  local v, m = 0, 1
  for k = 0, n - 1 do v = v + DEC[byte(s, p + k)] * m; m = m * 64 end
  return v
end

local function tileKey(tx, ty) return tx * 64 + ty end
-- (a polygon's id = tileKey * 65536 + polygon: 14 tiles have more than 4,095 polygons - with 4096 two polygons shared an id and
-- a path could jump sideways)

-- decode one tile -> { tx, ty, X1, Y1, vx, vy, vz, pa, ps, pn, pi, cx, cy, cz, nb, bucket }
local function decode(inst, tx, ty)
  local d = data(inst)
  local s = d and d.tiles[tx .. "_" .. ty]
  if not s then return false end
  local T = d.tile
  local X1, Y1 = d.o - ty * T, d.o - tx * T
  local nv, np, zb = num(s, 1, 3), num(s, 4, 3), num(s, 7, 3) - 2048
  local iw = nv > 4095 and 3 or 2   -- vertex index width: 3 characters in tiles with more than 4,095 vertices
  local p = 10
  local vx, vy, vz = {}, {}, {}
  for k = 1, nv do
    vx[k] = X1 - num(s, p, 2) / 2
    vy[k] = Y1 - num(s, p + 2, 2) / 2
    vz[k] = zb + num(s, p + 4, 3) / 2
    p = p + 7
  end
  local pa, ps, pn, pi = {}, {}, {}, {}
  local cx, cy, cz = {}, {}, {}
  local edge = {}
  local ne = {}                  -- [ps[k] + j - 1] = the polygon across corner j's edge (0 = none): flat, no tables
  local bucket = {}
  local BS = T / 16
  for k = 1, np do
    local h = DEC[byte(s, p)]; p = p + 1
    local area, n = h % 4, floor(h / 4) + 3
    pa[k], ps[k], pn[k] = area, #pi + 1, n
    local sx, sy, sz = 0, 0, 0
    local x0, x1, y0, y1 = huge, -huge, huge, -huge
    for j = 1, n do
      local v = num(s, p, iw) + 1; p = p + iw
      pi[#pi + 1] = v
      sx, sy, sz = sx + vx[v], sy + vy[v], sz + vz[v]
      if vx[v] < x0 then x0 = vx[v] end; if vx[v] > x1 then x1 = vx[v] end
      if vy[v] < y0 then y0 = vy[v] end; if vy[v] > y1 then y1 = vy[v] end
    end
    cx[k], cy[k], cz[k] = sx / n, sy / n, sz / n
    -- neighbours inside the tile: the same edge (two vertices)
    for j = 1, n do
      local slot = ps[k] + j - 1
      local a, b = pi[slot], pi[ps[k] + (j % n)]
      local ek = a < b and a * 65536 + b or b * 65536 + a
      local o = edge[ek]
      if o then
        ne[slot] = floor(o / 8)
        ne[ps[floor(o / 8)] + (o % 8)] = k
        edge[ek] = nil
      else
        ne[slot] = 0
        edge[ek] = k * 8 + (j - 1)
      end
    end
    -- buckets (16 x 16 a tile) for finding the polygon under a spot
    local r0, r1 = floor((X1 - x1) / BS), floor((X1 - x0) / BS)
    local q0, q1 = floor((Y1 - y1) / BS), floor((Y1 - y0) / BS)
    for r = math.max(0, r0), math.min(15, r1) do
      for q = math.max(0, q0), math.min(15, q1) do
        local bk = r * 16 + q
        local l = bucket[bk]; if not l then l = {}; bucket[bk] = l end
        l[#l + 1] = k
      end
    end
  end
  return { inst = inst, tx = tx, ty = ty, X1 = X1, Y1 = Y1, T = T, vx = vx, vy = vy, vz = vz, pa = pa, ps = ps, pn = pn,
           pi = pi, cx = cx, cy = cy, cz = cz, ne = ne, bucket = bucket, np = np, cross = {} }
end

-- (at most MAX_TILES unpacked - ~0.3 MB each - the least recently used go first)
M.MAX_TILES = 40
local used, nUsed, clock = {}, 0, 0
local function getTile(inst, tx, ty)
  local t = tiles[inst]; if not t then t = {}; tiles[inst] = t end
  local k = tileKey(tx, ty)
  local v = t[k]
  if v == nil then
    v = decode(inst, tx, ty)
    t[k] = v
    if v then
      nUsed = nUsed + 1
      if nUsed > M.MAX_TILES then
        local oi, ok, ot
        for i2, list in pairs(tiles) do
          for k2, u in pairs(list) do
            if u and used[u] and (not ot or used[u] < ot) then oi, ok, ot = i2, k2, used[u] end
          end
        end
        if ok then used[tiles[oi][ok]] = nil; tiles[oi][ok] = nil; nUsed = nUsed - 1 end
      end
    end
  end
  if v then clock = clock + 1; used[v] = clock end
  return v or nil
end
M.Tile = getTile
M._forgetUsed = function() wipe(used); nUsed = 0 end

local function tileOf(inst, x, y)
  local d = data(inst)
  if not d then return nil end
  return floor((d.o - y) / d.tile), floor((d.o - x) / d.tile)
end

-- inside a convex polygon (either winding)
local function inside(t, k, x, y)
  local n, s0 = t.pn[k], t.ps[k]
  local pos, neg = false, false
  for j = 0, n - 1 do
    local a, b = t.pi[s0 + j], t.pi[s0 + ((j + 1) % n)]
    local c = (t.vx[b] - t.vx[a]) * (y - t.vy[a]) - (t.vy[b] - t.vy[a]) * (x - t.vx[a])
    if c > 0.01 then pos = true elseif c < -0.01 then neg = true end
    if pos and neg then return false end
  end
  return true
end

-- is the spot over the mesh (inside some polygon, any floor)?
function M.OnMesh(inst, x, y)
  local tx, ty = tileOf(inst, x, y)
  if not tx then return false end
  local t = getTile(inst, tx, ty)
  if not t then return false end
  local BS = t.T / 16
  local r, q = floor((t.X1 - x) / BS), floor((t.Y1 - y) / BS)
  for _, k in ipairs(t.bucket[r * 16 + q] or {}) do if inside(t, k, x, y) then return true end end
  return false
end

-- shortest distance from a spot to a polygon's edges (0 inside)
local function edgeDist(t, k, x, y)
  if inside(t, k, x, y) then return 0 end
  local n, s0 = t.pn[k], t.ps[k]
  local best = huge
  for j = 0, n - 1 do
    local a, b = t.pi[s0 + j], t.pi[s0 + ((j + 1) % n)]
    local ax, ay, bx, by = t.vx[a], t.vy[a], t.vx[b], t.vy[b]
    local dx, dy = bx - ax, by - ay
    local l2 = dx * dx + dy * dy
    local u = l2 > 0 and math.max(0, math.min(1, ((x - ax) * dx + (y - ay) * dy) / l2)) or 0
    local d = sqrt((ax + u * dx - x) ^ 2 + (ay + u * dy - y) ^ 2)
    if d < best then best = d end
  end
  return best
end

-- every polygon under a spot (one per floor), or the nearest within 40 yd -> list of { id, tile, polygon }
-- (z given: only the floor closest to it)
function M.Candidates(inst, x, y, z, snap)
  local tx, ty = tileOf(inst, x, y)
  if not tx then return nil end
  local t = getTile(inst, tx, ty)
  if not t then return nil end
  local BS = t.T / 16
  local r, q = floor((t.X1 - x) / BS), floor((t.Y1 - y) / BS)
  local out = {}
  local best, bz
  for _, k in ipairs(t.bucket[r * 16 + q] or {}) do
    if inside(t, k, x, y) then
      out[#out + 1] = { tileKey(tx, ty) * 65536 + k, t, k }
      if z and (not bz or math.abs(t.cz[k] - z) < bz) then best, bz = #out, math.abs(t.cz[k] - z) end
    end
  end
  if best then return { out[best] } end
  if #out > 0 then return out end
  -- not on the mesh (a vendor behind a counter, a vein in the cliff foot): every polygon within 12 yd, on every
  -- floor, nearest first (the search picks the one that connects)
  local near = {}
  for dr = -1, 1 do for dq = -1, 1 do
    local rr, qq = r + dr, q + dq
    if rr >= 0 and rr < 16 and qq >= 0 and qq < 16 then
      for _, k in ipairs(t.bucket[rr * 16 + qq] or {}) do
        local d = edgeDist(t, k, x, y)
        if d <= (snap or 12) then near[#near + 1] = { tileKey(tx, ty) * 65536 + k, t, k, d } end
      end
    end
  end end
  if #near == 0 then
    local id, t2, k2 = M.Locate(inst, x, y, z)
    if id then return { { id, t2, k2 } } end
    return nil
  end
  table.sort(near, function(a, b) return a[4] < b[4] end)
  local res = {}
  for k = 1, math.min(8, #near) do res[k] = near[k] end
  return res
end

-- the polygon under a spot (z: closest floor to it when given, else the lowest), or the nearest within 40 yd
-- -> node id (tile key * 65536 + polygon), tile, polygon
function M.Locate(inst, x, y, z)
  local tx, ty = tileOf(inst, x, y)
  if not tx then return nil end
  local t = getTile(inst, tx, ty)
  if not t then return nil end
  local BS = t.T / 16
  local r, q = floor((t.X1 - x) / BS), floor((t.Y1 - y) / BS)
  local best, bz
  for _, k in ipairs(t.bucket[r * 16 + q] or {}) do
    if inside(t, k, x, y) then
      local dz = z and math.abs(t.cz[k] - z) or t.cz[k]
      if not best or dz < bz then best, bz = k, dz end
    end
  end
  if not best then
    local bd = 40 * 40
    for dr = -1, 1 do for dq = -1, 1 do
      for _, k in ipairs(t.bucket[(r + dr) * 16 + (q + dq)] or {}) do
        local d2 = (t.cx[k] - x) ^ 2 + (t.cy[k] - y) ^ 2
        if d2 < bd and (r + dr) >= 0 and (r + dr) < 16 and (q + dq) >= 0 and (q + dq) < 16 then best, bd = k, d2 end
      end
    end end
  end
  if not best then return nil end
  return tileKey(tx, ty) * 65536 + best, t, best
end

-- neighbours of a polygon across the tile's edges: edges lying on the tile's border line, matched with the next
-- tile's polygons whose edges lie on the same line and overlap (z within 3 yd)
local function borderLinks(t, k)
  local c = t.cross[k]
  if c then return c end
  c = {}
  t.cross[k] = c
  local n, s0 = t.pn[k], t.ps[k]
  local T = t.T
  for j = 0, n - 1 do
    local a, b = t.pi[s0 + j], t.pi[s0 + ((j + 1) % n)]
    local ax, ay, bx, by = t.vx[a], t.vy[a], t.vx[b], t.vy[b]
    local side
    if math.abs(ax - t.X1) < 0.6 and math.abs(bx - t.X1) < 0.6 then side = "n"
    elseif math.abs(ax - (t.X1 - T)) < 0.6 and math.abs(bx - (t.X1 - T)) < 0.6 then side = "s"
    elseif math.abs(ay - t.Y1) < 0.6 and math.abs(by - t.Y1) < 0.6 then side = "e"
    elseif math.abs(ay - (t.Y1 - T)) < 0.6 and math.abs(by - (t.Y1 - T)) < 0.6 then side = "w" end
    if side then
      local ntx, nty = t.tx, t.ty
      if side == "n" then nty = nty - 1 elseif side == "s" then nty = nty + 1
      elseif side == "e" then ntx = ntx - 1 else ntx = ntx + 1 end
      local u = getTile(t.inst, ntx, nty)
      if u then
        local horiz = side == "n" or side == "s"
        local lo, hi
        if horiz then lo, hi = math.min(ay, by), math.max(ay, by) else lo, hi = math.min(ax, bx), math.max(ax, bx) end
        local za = (t.vz[a] + t.vz[b]) / 2
        for k2 = 1, u.np do
          local n2, s2 = u.pn[k2], u.ps[k2]
          for j2 = 0, n2 - 1 do
            local a2, b2 = u.pi[s2 + j2], u.pi[s2 + ((j2 + 1) % n2)]
            local on
            if horiz then on = math.abs(u.vx[a2] - ax) < 0.8 and math.abs(u.vx[b2] - ax) < 0.8
            else on = math.abs(u.vy[a2] - ay) < 0.8 and math.abs(u.vy[b2] - ay) < 0.8 end
            if on and math.abs((u.vz[a2] + u.vz[b2]) / 2 - za) < 3 then
              local lo2, hi2
              if horiz then lo2, hi2 = math.min(u.vy[a2], u.vy[b2]), math.max(u.vy[a2], u.vy[b2])
              else lo2, hi2 = math.min(u.vx[a2], u.vx[b2]), math.max(u.vx[a2], u.vx[b2]) end
              local s, e = math.max(lo, lo2), math.min(hi, hi2)
              if e - s > 0.5 then
                -- the portal: the overlap, on the line
                local p1x, p1y, p2x, p2y
                if horiz then p1x, p1y, p2x, p2y = ax, s, ax, e else p1x, p1y, p2x, p2y = s, ay, e, ay end
                -- (the next tile by its place, not the table: it may be dropped from the cache and unpacked again)
                c[#c + 1] = { tileKey(ntx, nty) * 65536 + k2, ntx, nty, k2, p1x, p1y, p2x, p2y }
              end
            end
          end
        end
      end
    end
  end
  return c
end

-- every neighbour of node -> list of { id, tile, poly, p1x, p1y, p2x, p2y }
local function neighbours(t, k)
  local out = {}
  local base = tileKey(t.tx, t.ty) * 65536
  local n, s0 = t.pn[k], t.ps[k]
  for j = 1, n do
    local o = t.ne[s0 + j - 1]
    if o and o > 0 then
      local a, b = t.pi[s0 + j - 1], t.pi[s0 + (j % n)]
      out[#out + 1] = { base + o, t, o, t.vx[a], t.vy[a], t.vx[b], t.vy[b] }
    end
  end
  for _, e in ipairs(borderLinks(t, k)) do
    local u = getTile(t.inst, e[2], e[3])
    if u then out[#out + 1] = { e[1], u, e[4], e[5], e[6], e[7], e[8] } end
  end
  return out
end

-- min-heap
local function push(h, n, f)
  h[#h + 1] = { n, f }
  local i = #h
  while i > 1 do
    local pp = floor(i / 2)
    if h[pp][2] <= h[i][2] then break end
    h[pp], h[i] = h[i], h[pp]; i = pp
  end
end
local function pop(h)
  local top, last = h[1], table.remove(h)
  if #h > 0 then
    h[1] = last
    local i = 1
    while true do
      local l, r, m = i * 2, i * 2 + 1, i
      if h[l] and h[l][2] < h[m][2] then m = l end
      if h[r] and h[r][2] < h[m][2] then m = r end
      if m == i then break end
      h[m], h[i] = h[i], h[m]; i = m
    end
  end
  return top
end

local function triarea(ax, ay, bx, by, cx, cy) return (bx - ax) * (cy - ay) - (cx - ax) * (by - ay) end

-- string pulling through the portals (simple stupid funnel)
local function funnel(sx, sy, ex, ey, portals)
  local pts = { { sx, sy } }
  local n = #portals
  local L, R = {}, {}
  for k = 1, n do L[k], R[k] = portals[k][1], portals[k][2] end
  L[n + 1], R[n + 1] = { ex, ey }, { ex, ey }
  local ax, ay = sx, sy
  local lx, ly, rx, ry = sx, sy, sx, sy
  local li, ri = 0, 0
  local i = 1
  local guard = 0
  while i <= n + 1 do
    guard = guard + 1
    if guard > 4 * (n + 2) then break end
    local nlx, nly, nrx, nry = L[i][1], L[i][2], R[i][1], R[i][2]
    local moved = false
    -- right side
    if triarea(ax, ay, rx, ry, nrx, nry) <= 0 then
      if (ax == rx and ay == ry) or triarea(ax, ay, lx, ly, nrx, nry) > 0 then
        rx, ry, ri = nrx, nry, i
      else
        pts[#pts + 1] = { lx, ly }
        ax, ay = lx, ly
        rx, ry, ri = ax, ay, li
        i = li + 1
        moved = true
      end
    end
    -- left side
    if not moved and triarea(ax, ay, lx, ly, nlx, nly) >= 0 then
      if (ax == lx and ay == ly) or triarea(ax, ay, rx, ry, nlx, nly) < 0 then
        lx, ly, li = nlx, nly, i
      else
        pts[#pts + 1] = { rx, ry }
        ax, ay = rx, ry
        lx, ly, li = ax, ay, ri
        i = ri + 1
        moved = true
      end
    end
    if not moved then i = i + 1 end
  end
  pts[#pts + 1] = { ex, ey }
  return pts
end

-- a walking path: list of { i, x, y, z } from a to b (without a), its length and the share of it on roads, or nil
-- opts: snap = yd to look for ground round a spot that isn't on the mesh (default 12), roads = true (prefer roads), wall = function(ax, ay, bx, by) -> true when a hand-drawn wall cuts it,
--       maxNodes, tick = function() (called every 200 polygons: yield in a coroutine)
-- the height of a spawn at a spot (ForeverDB spwz, since .158: the server databases' spawns with their height,
-- for everything with 30 spawns or fewer - quest givers, vendors, trainers, quest objects), so a target upstairs
-- gets the upper floor and not the street under it; nil = no spawn within 2 yd
local spz
function M.SpawnZ(inst, x, y)
  local db = _G.ForeverDB
  local src = db and db.spwz
  if not src or not inst or not x then return nil end
  if not spz then
    spz = {}
    for _, list in pairs(src) do
      for _, s in ipairs(list) do
        local m = s[1]
        for j = 2, #s - 2, 3 do
          spz[m * 1e10 + (floor(s[j]) + 30000) * 1e5 + floor(s[j + 1]) + 30000] = s[j + 2]
        end
      end
    end
  end
  local fx, fy = floor(x), floor(y)
  local best, bd
  for dx = -2, 2 do
    for dy = -2, 2 do
      local z = spz[inst * 1e10 + (fx + dx + 30000) * 1e5 + fy + dy + 30000]
      if z and (not bd or dx * dx + dy * dy < bd) then best, bd = z, dx * dx + dy * dy end
    end
  end
  return best
end

local path
-- (the target's floor: opts.bz, else the spawn's height there (spwz); if that floor can't be reached, every floor)
function M.Path(inst, ax, ay, bx, by, opts)
  opts = opts or {}
  if opts.bz == nil then
    local z = M.SpawnZ(inst, bx, by)
    if z then
      local o = {}
      for k, v in pairs(opts) do o[k] = v end
      o.bz = z
      local p, len, rs = path(inst, ax, ay, bx, by, o)
      if p then return p, len, rs end
    end
  end
  return path(inst, ax, ay, bx, by, opts)
end

path = function(inst, ax, ay, bx, by, opts)
  if not data(inst) then return nil end
  local A = M.Candidates(inst, ax, ay, opts.az, opts.snap)
  local Bc = M.Candidates(inst, bx, by, opts.bz, opts.snap)
  if not A or not Bc then return nil end
  local goal = {}
  for _, c in ipairs(Bc) do goal[c[1]] = true end
  -- (a pocket - a ledge, a closed room - holds few polygons: flood each end a little first; one that runs out
  -- without meeting the other end can't be reached, and the full search, which would look at everything else
  -- before giving up, isn't run)
  local function pocket(list, other)
    local seen, q, h = {}, {}, 1
    for _, c in ipairs(list) do if not seen[c[1]] then seen[c[1]] = true; q[#q + 1] = c end end
    while q[h] do
      if #q > (opts.pocket or 400) then return false end
      local c = q[h]; h = h + 1
      if other[c[1]] then return false end
      for _, e in ipairs(neighbours(c[2], c[3])) do
        if not seen[e[1]] then seen[e[1]] = true; q[#q + 1] = { e[1], e[2], e[3] } end
      end
    end
    return true
  end
  local startSet = {}
  for _, c in ipairs(A) do startSet[c[1]] = true end
  if pocket(Bc, startSet) or pocket(A, goal) then return nil end
  local cost = {}
  for k, v in pairs(M.COST) do cost[k] = v end
  if opts.roads then cost[1] = cost[1] / M.ROAD_BIAS; cost[2] = cost[2] / M.ROAD_BIAS end
  local cmin = math.min(cost[1], cost[2], cost[3])
  local g, came, via, nodeT, nodeP = {}, {}, {}, {}, {}
  local h = {}
  local function est(t, k) return sqrt((t.cx[k] - bx) ^ 2 + (t.cy[k] - by) ^ 2) * cmin end
  local start = {}
  for _, c in ipairs(A) do
    g[c[1]], nodeT[c[1]], nodeP[c[1]], start[c[1]] = 0, c[2], c[3], true
    push(h, c[1], est(c[2], c[3]))
  end
  local seen, closed = 0, {}
  local maxN = opts.maxNodes or M.MAX_NODES
  local found
  while #h > 0 and not found do
    local cur = pop(h)[1]
    if not closed[cur] then
      closed[cur] = true
      if goal[cur] then found = cur; break end
      seen = seen + 1
      if seen > maxN then return nil end
      if opts.tick and seen % 200 == 0 then opts.tick() end
      local t, k = nodeT[cur], nodeP[cur]
      for _, e in ipairs(neighbours(t, k)) do
        local id, u, k2 = e[1], e[2], e[3]
        if not closed[id] then
          local mx, my = (e[4] + e[6]) / 2, (e[5] + e[7]) / 2
          local fromx, fromy = t.cx[k], t.cy[k]
          if not (opts.wall and (opts.wall(fromx, fromy, mx, my) or opts.wall(mx, my, u.cx[k2], u.cy[k2]))) then
            local d1 = sqrt((mx - fromx) ^ 2 + (my - fromy) ^ 2)
            local d2 = sqrt((u.cx[k2] - mx) ^ 2 + (u.cy[k2] - my) ^ 2)
            local ng = g[cur] + d1 * cost[t.pa[k]] + d2 * cost[u.pa[k2]]
            if not g[id] or ng < g[id] then
              g[id], came[id], via[id], nodeT[id], nodeP[id] = ng, cur, e, u, k2
              push(h, id, ng + est(u, k2))
            end
          end
        end
      end
    end
  end
  if not found then return nil end
  -- the chain of polygons -> portals, left / right as seen walking through
  local chain = {}
  local id = found
  while not start[id] do chain[#chain + 1] = id; id = came[id] end
  local portals = {}
  for k = #chain, 1, -1 do
    local e = via[chain[k]]
    local prev = came[chain[k]]
    local t0, p0 = nodeT[prev], nodeP[prev]
    local t1, p1 = nodeT[chain[k]], nodeP[chain[k]]
    local dx, dy = t1.cx[p1] - t0.cx[p0], t1.cy[p1] - t0.cy[p0]
    local p1x, p1y, p2x, p2y = e[4], e[5], e[6], e[7]
    -- (left / right as the funnel below counts them in world X / Y - checked: paths stay on the mesh 98.9% of
    -- their length this way, 83% the other)
    if dx * (p1y - t0.cy[p0]) - dy * (p1x - t0.cx[p0]) <= 0 then
      portals[#portals + 1] = { { p1x, p1y }, { p2x, p2y } }
    else
      portals[#portals + 1] = { { p2x, p2y }, { p1x, p1y } }
    end
  end
  local pts = funnel(ax, ay, bx, by, portals)
  local out, len, roadLen = {}, 0, 0
  local px, py = ax, ay
  for k = 2, #pts do
    local x, y = pts[k][1], pts[k][2]
    local l = sqrt((x - px) ^ 2 + (y - py) ^ 2)
    len = len + l
    out[#out + 1] = { i = inst, x = x, y = y }
    px, py = x, y
  end
  -- road share: polygons on the way that are road, by their share of the chain
  local nRoad = 0
  for _, cid in ipairs(chain) do if nodeT[cid].pa[nodeP[cid]] == 3 then nRoad = nRoad + 1 end end
  return out, len, (#chain > 0) and nRoad / #chain or 0
end

M._nb = neighbours
return M
