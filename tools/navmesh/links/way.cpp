// way.cpp: bfs.py's search in C++ (same rules): floors <= 50 deg, steps <= 0.75 yd, head room 1.7 yd, nothing steep from knee to head, half a yard clear
#include <vector>
#include <cmath>
#include <algorithm>
#include <queue>
#include <unordered_map>
#include <cstdint>
#include <functional>
using namespace std;
static const double CS=0.5,STEP=0.75,HEAD=1.7,KNEE=0.45;
static bool inside(const double*p,int n,double x,double y){bool c=false;for(int i=0,j=n-1;i<n;j=i++){double x1=p[3*i],y1=p[3*i+1],x2=p[3*j],y2=p[3*j+1];if((y1>y)!=(y2>y)&&x<(x2-x1)*(y-y1)/(y2-y1)+x1)c=!c;}return c;}
// tri: n*9; polys: pts (x,y,z)*, counts; out: x,y,z per point. returns points, or -1 not on geometry, -2 targets not, -3 no way, -4 too far; nseen = cells
extern "C" int way(const double*tri,int nt,double x0,double x1,double y0,double y1,const double*ip,const int*in,int ni,const double*gp,const int*gn,int ng,double*out,int cap,int*nseen,int hasav,double ax,double ay){
  int NX=int((x1-x0)/CS)+1,NY=int((y1-y0)/CS)+1; size_t N=(size_t)NX*NY;
  vector<vector<float>> fl(N),rf(N); vector<vector<pair<float,float>>> wl(N); vector<vector<double>> st(N);
  vector<int> cells;
  for(int k=0;k<nt;k++){const double*A=tri+9*k,*B=A+3,*C=A+6;double e1[3],e2[3];for(int i=0;i<3;i++){e1[i]=B[i]-A[i];e2[i]=C[i]-A[i];}
    double n0=e1[1]*e2[2]-e1[2]*e2[1],n1=e1[2]*e2[0]-e1[0]*e2[2],n2=e1[0]*e2[1]-e1[1]*e2[0];double nz=fabs(n2)/(sqrt(n0*n0+n1*n1+n2*n2)+1e-12);
    if(nz<0.64){float zl=min(A[2],min(B[2],C[2])),zh=max(A[2],max(B[2],C[2]));cells.clear();const double*E[4]={A,B,C,A};
      for(int e=0;e<3;e++){const double*P=E[e],*Q=E[e+1];double L=hypot(Q[0]-P[0],Q[1]-P[1]);int n=int(L/0.2)+1;for(int s=0;s<=n;s++){double x=P[0]+(Q[0]-P[0])*s/n,y=P[1]+(Q[1]-P[1])*s/n;int i=int((x-x0)/CS),j=int((y-y0)/CS);if(i>=0&&i<NX&&j>=0&&j<NY)cells.push_back(i*NY+j);}}
      sort(cells.begin(),cells.end());cells.erase(unique(cells.begin(),cells.end()),cells.end());for(int c:cells)wl[c].push_back({zl,zh});
      if(nz<0.2)continue;}
    double mnx=min(A[0],min(B[0],C[0])),mxx=max(A[0],max(B[0],C[0])),mny=min(A[1],min(B[1],C[1])),mxy=max(A[1],max(B[1],C[1]));
    int i0=max(0,int((mnx-x0)/CS)),i1=min(NX-1,int((mxx-x0)/CS)),j0=max(0,int((mny-y0)/CS)),j1=min(NY-1,int((mxy-y0)/CS));
    double d=n2;if(fabs(d)<1e-9)continue;
    for(int i=i0;i<=i1;i++){double px=x0+(i+0.5)*CS-A[0];for(int j=j0;j<=j1;j++){double py=y0+(j+0.5)*CS-A[1];double u=(px*e2[1]-py*e2[0])/d,v=(e1[0]*py-e1[1]*px)/d;if(u<-0.02||v<-0.02||u+v>1.02)continue;double z=A[2]+u*e1[2]+v*e2[2];rf[i*NY+j].push_back(z);if(nz>=0.64)fl[i*NY+j].push_back(z);}}}
  for(size_t c=0;c<N;c++){if(fl[c].empty())continue;auto&f=fl[c];vector<double> q;for(float z:f)q.push_back(round(z*100)/100);sort(q.begin(),q.end());q.erase(unique(q.begin(),q.end()),q.end());
    for(double z:q){bool bad=false;for(float r:rf[c])if(z+0.15<r&&r<z+HEAD){bad=true;break;}if(!bad)for(auto&w:wl[c])if(w.first<z+HEAD&&w.second>z+KNEE){bad=true;break;}if(!bad)st[c].push_back(z);}}
  vector<int> base(N+1);for(size_t c=0;c<N;c++)base[c+1]=base[c]+(int)st[c].size();int M=base[N];
  auto at=[&](int c,double z,double tol)->int{int b=-1;double bd=1e9;for(size_t k=0;k<st[c].size();k++){double d=fabs(st[c][k]-z);if(d<bd){bd=d;b=k;}}return b>=0&&bd<=tol?base[c]+b:-1;};
  vector<int> cellof(M);vector<double> zof(M);for(size_t c=0;c<N;c++)for(size_t k=0;k<st[c].size();k++){cellof[base[c]+k]=c;zof[base[c]+k]=st[c][k];}
  auto ok=[&](int i,int j,double z){static const int D[4][2]={{1,0},{-1,0},{0,1},{0,-1}};for(auto&d:D){int a=i+d[0],b=j+d[1];if(a<0||a>=NX||b<0||b>=NY||at(a*NY+b,z,STEP)<0)return false;}return true;};
  auto mark=[&](const double*p,const int*cn,int n,vector<char>&m){int tot=0;for(int k=0;k<n;p+=3*cn[k],k++){int c=cn[k];double a=1e18,b=-1e18,e=1e18,f=-1e18,zc=0;for(int i=0;i<c;i++){a=min(a,p[3*i]);b=max(b,p[3*i]);e=min(e,p[3*i+1]);f=max(f,p[3*i+1]);zc+=p[3*i+2];}zc/=c;
      for(int i=max(0,int((a-x0)/CS));i<=min(NX-1,int((b-x0)/CS));i++)for(int j=max(0,int((e-y0)/CS));j<=min(NY-1,int((f-y0)/CS));j++){double x=x0+(i+0.5)*CS,y=y0+(j+0.5)*CS;if(!inside(p,c,x,y))continue;int s=at(i*NY+j,zc,1.5);if(s>=0&&!m[s]){m[s]=1;tot++;}}}return tot;};
  vector<char> S(M),G(M);*nseen=0;if(!mark(ip,in,ni,S))return -1;if(!mark(gp,gn,ng,G))return -2;
  if(hasav)for(int s=0;s<M;s++)if(G[s]){int c=cellof[s];if(hypot(x0+(c/NY+0.5)*CS-ax,y0+(c%NY+0.5)*CS-ay)<=20)G[s]=0;}
  vector<double> dist(M,1e18);vector<int> came(M,-1);typedef pair<double,int> PI;priority_queue<PI,vector<PI>,greater<PI>> h;for(int s=0;s<M;s++)if(S[s]){dist[s]=0;h.push({0,s});}
  static const int D8[8][2]={{1,0},{-1,0},{0,1},{0,-1},{1,1},{1,-1},{-1,1},{-1,-1}};int found=-1,n=0;
  while(!h.empty()){auto t=h.top();h.pop();int c=t.second;if(t.first>dist[c])continue;if(++n>400000){*nseen=n;return -4;}
    if(G[c]&&!S[c]){found=c;break;}int i=cellof[c]/NY,j=cellof[c]%NY;double z=zof[c];
    for(int k=0;k<8;k++){int a=i+D8[k][0],b=j+D8[k][1];if(a<0||a>=NX||b<0||b>=NY)continue;double cst=k<4?1:1.414;int s=at(a*NY+b,z,STEP*(k<4?1:1.3));if(s<0||!ok(a,b,zof[s]))continue;
      if(k>=4&&(at(a*NY+j,z,STEP)<0||at(i*NY+b,z,STEP)<0))continue;double nd=t.first+cst*CS+fabs(zof[s]-z)*0.5;if(nd<dist[s]){dist[s]=nd;came[s]=c;h.push({nd,s});}}}
  *nseen=n;if(found<0)return -3;vector<int> p;for(int c=found;c>=0;c=came[c])p.push_back(c);reverse(p.begin(),p.end());
  int m=min((int)p.size(),cap);for(int k=0;k<m;k++){int c=cellof[p[k]];out[3*k]=x0+(c/NY+0.5)*CS;out[3*k+1]=y0+(c%NY+0.5)*CS;out[3*k+2]=zof[p[k]];}return m;}
