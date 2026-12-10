// navtile: build one navmesh tile with Recast from a triangle soup.
// in : file of  int nv, int nt, float bmin[3], float bmax[3], float border,
//               float verts[nv*3] (Recast space: x, y = up, z), int tris[nt*3], uchar area[nt]
//      area 0 = never walkable (deep water floor, steep), 1 = walkable if not too steep
// out: text  "V x y z" (world, Recast space) ... then "P n v.. nb.. area" per polygon
//      (nb = neighbour polygon index in this tile, -1 = none, or 0x8000|dir for a tile edge)
#include "Recast.h"
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cmath>
#include <vector>

int main(int argc, char** argv) {
  if (argc < 3) { fprintf(stderr, "navtile in out [cs ch]\n"); return 1; }
  float cs = argc > 3 ? (float)atof(argv[3]) : 1.0f;
  float ch = argc > 4 ? (float)atof(argv[4]) : 0.25f;
  FILE* f = fopen(argv[1], "rb"); if (!f) return 2;
  int nv, nt; float bmin[3], bmax[3], border;
  if (fread(&nv, 4, 1, f) != 1 || fread(&nt, 4, 1, f) != 1) return 3;
  fread(bmin, 4, 3, f); fread(bmax, 4, 3, f); fread(&border, 4, 1, f);
  std::vector<float> v(nv * 3); std::vector<int> t(nt * 3); std::vector<unsigned char> a(nt);
  fread(v.data(), 4, nv * 3, f); fread(t.data(), 4, nt * 3, f); fread(a.data(), 1, nt, f); fclose(f);

  rcContext ctx(false);
  rcConfig c; memset(&c, 0, sizeof(c));
  c.cs = cs; c.ch = ch;
  c.walkableSlopeAngle = argc > 11 ? (float)atof(argv[11]) : 50.0f;
  float hgt = argc > 8 ? (float)atof(argv[8]) : 2.0f;      // head room to stand, yd
  float clb = argc > 9 ? (float)atof(argv[9]) : 1.0f;      // highest step, yd
  c.walkableHeight = (int)ceilf(hgt / ch);
  c.walkableClimb = (int)floorf(clb / ch);
  float rad = argc > 10 ? (float)atof(argv[10]) : 0.5f;   // body radius, yd
  c.walkableRadius = (int)ceilf(rad / cs);
  float simp = argc > 5 ? (float)atof(argv[5]) : 1.6f;      // contour simplification, cells
  float minSide = argc > 6 ? (float)atof(argv[6]) : 6.0f;   // smallest walkable island kept, yd across
  float edge = argc > 7 ? (float)atof(argv[7]) : 24.0f;     // longest polygon edge, yd (0 = any)
  c.maxEdgeLen = (int)(edge / cs);
  c.maxSimplificationError = simp;
  c.minRegionArea = (int)rcSqr(minSide / cs);
  c.mergeRegionArea = (int)rcSqr(24.0f / cs);
  c.maxVertsPerPoly = 6;
  c.borderSize = c.walkableRadius + 3;
  c.detailSampleDist = 0; c.detailSampleMaxError = 0;
  rcVcopy(c.bmin, bmin); rcVcopy(c.bmax, bmax);
  c.bmin[0] -= c.borderSize * cs; c.bmin[2] -= c.borderSize * cs;
  c.bmax[0] += c.borderSize * cs; c.bmax[2] += c.borderSize * cs;
  rcCalcGridSize(c.bmin, c.bmax, cs, &c.width, &c.height);

  // walkable flag by the slope of each triangle, either side up (ceilings / roofs count from above)
  float cosMax = cosf(c.walkableSlopeAngle / 180.0f * 3.14159265f);
  for (int i = 0; i < nt; ++i) {
    if (!a[i]) continue;
    const float* p0 = &v[t[i*3]*3]; const float* p1 = &v[t[i*3+1]*3]; const float* p2 = &v[t[i*3+2]*3];
    float e0[3], e1[3], n[3];
    rcVsub(e0, p1, p0); rcVsub(e1, p2, p0); rcVcross(n, e0, e1);
    float len = sqrtf(n[0]*n[0] + n[1]*n[1] + n[2]*n[2]);
    if (len <= 0) { a[i] = 0; continue; }
    if (n[1] < 0) { int tmp = t[i*3+1]; t[i*3+1] = t[i*3+2]; t[i*3+2] = tmp; n[1] = -n[1]; }
    // (area codes kept: 1 ground, 2 deep water, 3 road; steeper than the limit = not walkable)
    a[i] = (n[1] / len > cosMax || a[i] == 2) ? a[i] : RC_NULL_AREA;
  }

  rcHeightfield* hf = rcAllocHeightfield();
  if (!rcCreateHeightfield(&ctx, *hf, c.width, c.height, c.bmin, c.bmax, cs, ch)) return 4;
  if (!rcRasterizeTriangles(&ctx, v.data(), nv, t.data(), a.data(), nt, *hf, c.walkableClimb)) return 5;
  rcFilterLowHangingWalkableObstacles(&ctx, c.walkableClimb, *hf);
  rcFilterLedgeSpans(&ctx, c.walkableHeight, c.walkableClimb, *hf);
  rcFilterWalkableLowHeightSpans(&ctx, c.walkableHeight, *hf);
  rcCompactHeightfield* chf = rcAllocCompactHeightfield();
  if (!rcBuildCompactHeightfield(&ctx, c.walkableHeight, c.walkableClimb, *hf, *chf)) return 6;
  rcFreeHeightField(hf);
  if (!rcErodeWalkableArea(&ctx, c.walkableRadius, *chf)) return 7;
  if (!rcBuildDistanceField(&ctx, *chf)) return 8;
  if (!rcBuildRegions(&ctx, *chf, c.borderSize, c.minRegionArea, c.mergeRegionArea)) return 9;
  rcContourSet* cset = rcAllocContourSet();
  if (!rcBuildContours(&ctx, *chf, c.maxSimplificationError, c.maxEdgeLen, *cset)) return 10;
  rcPolyMesh* pm = rcAllocPolyMesh();
  if (!rcBuildPolyMesh(&ctx, *cset, c.maxVertsPerPoly, *pm)) return 11;

  FILE* o = fopen(argv[2], "w"); if (!o) return 12;
  fprintf(o, "N %d %d\n", pm->nverts, pm->npolys);
  for (int i = 0; i < pm->nverts; ++i) {
    const unsigned short* q = &pm->verts[i*3];
    fprintf(o, "V %.1f %.1f %.1f\n", pm->bmin[0] + q[0]*pm->cs, pm->bmin[1] + q[1]*pm->ch, pm->bmin[2] + q[2]*pm->cs);
  }
  int nvp = pm->nvp;
  for (int i = 0; i < pm->npolys; ++i) {
    const unsigned short* p = &pm->polys[i*nvp*2];
    int n = 0; while (n < nvp && p[n] != RC_MESH_NULL_IDX) ++n;
    fprintf(o, "P %d", n);
    for (int j = 0; j < n; ++j) fprintf(o, " %d", p[j]);
    for (int j = 0; j < n; ++j) { unsigned short nb = p[nvp + j]; fprintf(o, " %d", nb == RC_MESH_NULL_IDX ? -1 : (int)nb); }
    fprintf(o, " %d\n", pm->areas[i]);
  }
  fclose(o);
  return 0;
}
