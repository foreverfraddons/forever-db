-- rt.lua <inst.lua> <links or -> <v>: every r<map>.txt
EverArrow=setmetatable({},{__index=function() return nil end}); wipe=function(t) for k in pairs(t) do t[k]=nil end return t end; unpack=unpack or table.unpack
dofile(arg[1]); if arg[2]~="-" then dofile(arg[2]) end; dofile("nav.lua"); local M=EverArrow.Mesh
for l in io.lines("/home/claude/forever-db/tools/navmesh/dungeons.txt") do local i=l:match("^%d+"); local f=io.open("sp/r"..i..".txt")
 if f then for q in f:lines() do local n,a,b,c,d,e,g=q:match("^(.-)|(%S+) (%S+) (%S+) (%S+) (%S+) (%S+)")
  local ok,p,len=pcall(M.Path,tonumber(i),tonumber(a),tonumber(b),tonumber(d),tonumber(e),{az=tonumber(c),bz=tonumber(g)})
  local s={} if ok and p then for _,z in ipairs(p) do s[#s+1]=("%.1f,%.1f,%s"):format(z.x,z.y,z.z and ("%.1f"):format(z.z) or "?") end end
  print(i.."\t"..n.."\t"..(ok and (p and ("%.0f"):format(len) or "NO") or "ERR "..tostring(p)).."\t"..table.concat(s,";")) end f:close() end end
