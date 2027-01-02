#!/usr/bin/env python3
"""Fast 2D skeleton polylines of concept-only mask regions. Crop + BFS diameter path."""
import sys, json, numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage
from collections import deque
cm = np.array(Image.open(sys.argv[1]).convert("RGBA").resize((1024,1024), Image.NEAREST))[:,:,3] > 32
rm = np.array(Image.open(sys.argv[2]).convert("RGBA").resize((1024,1024), Image.NEAREST))[:,:,3] > 16
out = sys.argv[3]
min_area = int(sys.argv[4]) if len(sys.argv) > 4 else 150

def zhang_suen(img):
    img = img.astype(np.uint8).copy()
    changed = True
    while changed:
        changed = False
        for step in (0, 1):
            P = np.pad(img, 1)
            p2=P[0:-2,1:-1]; p3=P[0:-2,2:]; p4=P[1:-1,2:]; p5=P[2:,2:]
            p6=P[2:,1:-1]; p7=P[2:,0:-2]; p8=P[1:-1,0:-2]; p9=P[0:-2,0:-2]
            nb=[p2,p3,p4,p5,p6,p7,p8,p9]
            B=sum(nb)
            A=sum(((nb[i]==0)&(nb[(i+1)%8]==1)).astype(np.uint8) for i in range(8))
            if step==0: c1=(p2*p4*p6==0); c2=(p4*p6*p8==0)
            else: c1=(p2*p4*p8==0); c2=(p2*p6*p8==0)
            cond=(img==1)&(B>=2)&(B<=6)&(A==1)&c1&c2
            if cond.any():
                img[cond]=0; changed=True
    return img.astype(bool)

miss = cm & ~rm
miss_c = ndimage.binary_closing(miss, iterations=1) & ~ndimage.binary_erosion(rm, iterations=0)
lab, n = ndimage.label(miss_c, structure=np.ones((3,3)))
dt_all = ndimage.distance_transform_edt(miss_c)
d_r = ndimage.distance_transform_edt(~rm)
spines=[]
for i in range(1, n+1):
    ys, xs = np.where(lab==i)
    area=len(ys)
    if area < min_area: continue
    y0,y1=max(0,ys.min()-2), min(1024, ys.max()+3)
    x0,x1=max(0,xs.min()-2), min(1024, xs.max()+3)
    comp = (lab[y0:y1, x0:x1]==i)
    sk = zhang_suen(comp)
    pts=[tuple(p) for p in np.argwhere(sk)]
    if len(pts)<4: continue
    S=set(pts)
    def nbrs(p):
        y,x=p
        return [(y+dy,x+dx) for dy in (-1,0,1) for dx in (-1,0,1) if (dy or dx) and (y+dy,x+dx) in S]
    def bfs(src):
        prev={src:None}; q=deque([src]); last=src
        while q:
            p=q.popleft(); last=p
            for qq in nbrs(p):
                if qq not in prev:
                    prev[qq]=p; q.append(qq)
        return last, prev
    a,_=bfs(pts[0])
    b,prev=bfs(a)
    path=[]; p=b
    while p is not None:
        path.append(p); p=prev[p]
    # orient so start is nearer the render (root)
    def gd(p): return d_r[p[0]+y0, p[1]+x0]
    if gd(path[-1]) < gd(path[0]): path=path[::-1]
    poly=[(int(x+x0), int(y+y0)) for (y,x) in path]
    hw=[float(dt_all[y+y0, x+x0]) for (y,x) in path]
    spines.append({"area":area,"poly":poly,"halfwidth":hw,"root_dist":float(gd(path[0]))})
spines.sort(key=lambda s:-s["area"])
json.dump({"spines":spines,"missing_px":int(miss.sum())}, open(out,"w"))
print("spines", len(spines), "areas", [s["area"] for s in spines[:40]])
vis=np.zeros((1024,1024,3),np.uint8); vis[rm]=[50,50,90]; vis[miss]=[0,140,40]
im=Image.fromarray(vis); d=ImageDraw.Draw(im)
cols=[(255,80,80),(255,220,60),(80,200,255),(255,120,255),(255,255,255),(255,160,60)]
for k,s in enumerate(spines):
    if len(s["poly"])>1: d.line([tuple(p) for p in s["poly"]], fill=cols[k%len(cols)], width=2)
    d.text(tuple(s["poly"][-1]), str(k), fill=(255,255,255))
im.crop((120,90,900,960)).save(out.replace(".json","_vis.png"))
