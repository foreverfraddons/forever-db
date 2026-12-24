-- route.lua <nav folder> <map> <routes.txt> <EverArrow NavMesh.lua> [v]: walking routes with EverArrow's reader (v: the points too)
-- routes.txt: name|ax ay az bx by bz
EverArrow = setmetatable({}, {__index=function() return nil end})
wipe = function(t) for k in pairs(t) do t[k]=nil end return t end
local dir,mp = arg[1],tonumber(arg[2])
unpack = unpack or table.unpack
dofile(dir.."/ForeverDB_Nav_"..(mp==0 and "EasternKingdoms" or "Kalimdor")..".lua")
if not ForeverDBNav[1-mp] then ForeverDBNav[1-mp]={o=17066.67,tile=533.333,tiles={}} end
dofile(dir.."/ForeverDB_Nav_Links.lua")
dofile(arg[4])
local M=EverArrow.Mesh
for l in io.lines(arg[3]) do
  local n,ax,ay,az,bx,by,bz=l:match("^(.-)|(%S+) (%S+) (%S+) (%S+) (%S+) (%S+)")
  ax,ay,az,bx,by,bz=tonumber(ax),tonumber(ay),tonumber(az),tonumber(bx),tonumber(by),tonumber(bz)
  local ok,p,len=pcall(M.Path,mp,ax,ay,bx,by,{az=az,bz=bz})
  if arg[5] and ok and p then local t={} for _,q in ipairs(p) do t[#t+1]=("(%.0f,%.0f,%s)"):format(q.x,q.y,q.z and ("%.0f"):format(q.z) or "?") end print(table.concat(t," ")) end
  if not ok then print(n,"ERR",p) else print(n,p and ("%.0f yd %d pts"):format(len,#p) or "NO PATH "..tostring(len)) end
end
