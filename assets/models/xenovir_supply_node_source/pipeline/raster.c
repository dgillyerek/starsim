
#include <math.h>
#include <stdlib.h>
// screen: ntri x 3 x (x,y,z)
void raster_depth(int n, const float *s, int W, int H, float *depth, int *tid, float *bary) {
 for(int i=0;i<W*H;i++){depth[i]=1e30f; if(tid)tid[i]=-1;}
 for(int i=0;i<n;i++){
  const float *p=s+i*9;
  float ax=p[0],ay=p[1],bx=p[3],by=p[4],cx=p[6],cy=p[7];
  float den=(by-cy)*(ax-cx)+(cx-bx)*(ay-cy);
  if(fabsf(den)<1e-9f)continue;
  int x0=(int)floorf(fminf(ax,fminf(bx,cx))),x1=(int)ceilf(fmaxf(ax,fmaxf(bx,cx)));
  int y0=(int)floorf(fminf(ay,fminf(by,cy))),y1=(int)ceilf(fmaxf(ay,fmaxf(by,cy)));
  if(x0<0)x0=0;if(y0<0)y0=0;if(x1>=W)x1=W-1;if(y1>=H)y1=H-1;
  for(int y=y0;y<=y1;y++)for(int x=x0;x<=x1;x++){
   float X=x+.5f,Y=y+.5f;
   float a=((by-cy)*(X-cx)+(cx-bx)*(Y-cy))/den;
   float b=((cy-ay)*(X-cx)+(ax-cx)*(Y-cy))/den;
   float c=1-a-b;
   if(a < -1e-5f || b < -1e-5f || c < -1e-5f)continue;
   float iz=a/p[2]+b/p[5]+c/p[8];
   float z=1.f/iz;
   int k=y*W+x;
   if(z<depth[k]){
    depth[k]=z;
    if(tid){tid[k]=i;bary[k*3]=a/p[2]*z;bary[k*3+1]=b/p[5]*z;bary[k*3+2]=c/p[8]*z;}
   }
  }
 }
}


// Rasterize glTF UVs; out stores triangle id and barycentrics.
void raster_uv(int n,const float *uv,int W,int H,int *tid,float *bary){
 for(int i=0;i<W*H;i++)tid[i]=-1;
 for(int i=0;i<n;i++){
  const float *p=uv+i*6;
  float ax=p[0]*W,ay=p[1]*H,bx=p[2]*W,by=p[3]*H,cx=p[4]*W,cy=p[5]*H;
  float den=(by-cy)*(ax-cx)+(cx-bx)*(ay-cy);
  if(fabsf(den)<1e-10f)continue;
  int x0=(int)floorf(fminf(ax,fminf(bx,cx))),x1=(int)ceilf(fmaxf(ax,fmaxf(bx,cx)));
  int y0=(int)floorf(fminf(ay,fminf(by,cy))),y1=(int)ceilf(fmaxf(ay,fmaxf(by,cy)));
  if(x0<0)x0=0;if(y0<0)y0=0;if(x1>=W)x1=W-1;if(y1>=H)y1=H-1;
  for(int y=y0;y<=y1;y++)for(int x=x0;x<=x1;x++){
   float X=x+.5f,Y=y+.5f;
   float a=((by-cy)*(X-cx)+(cx-bx)*(Y-cy))/den;
   float b=((cy-ay)*(X-cx)+(ax-cx)*(Y-cy))/den;
   float c=1-a-b;
   if(a< -1e-5f || b< -1e-5f || c< -1e-5f)continue;
   int k=y*W+x;tid[k]=i;
   bary[k*3]=a;bary[k*3+1]=b;bary[k*3+2]=c;
  }
 }
}
