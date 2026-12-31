
import os,sys,json,struct,io,math,ctypes,subprocess,shutil
import numpy as np
from PIL import Image
from scipy import ndimage
R="/workspace/starsim-99"
N=R+"/night_gen"
PY=R+"/.venv/bin/python"
BL="/workspace/tools/blender-4.2.3-linux-x64/blender"
ASSETS=["axiom_supply_capacitor","xenovir_supply_node","env_mars_launch_gantry","env_preserve_axiom_spire","env_preserve_dome_and_gate","env_mars_airlock_dome","env_trench_chitin_ribs","env_trench_spore_pillar"]

def read_glb(path):
 b=open(path,"rb").read()
 assert b[:4]==b"glTF" and struct.unpack_from("<I",b,4)[0]==2
 cl=struct.unpack_from("<I",b,12)[0]
 j=json.loads(b[20:20+cl])
 off=20+cl
 bl=struct.unpack_from("<I",b,off)[0]
 return j,b[off+8:off+8+bl]

def write_glb(path,j,views):
 out=bytearray()
 for i,data in enumerate(views):
  while len(out)%4:out.append(0)
  j["bufferViews"][i]["byteOffset"]=len(out)
  j["bufferViews"][i]["byteLength"]=len(data)
  out.extend(data)
 while len(out)%4:out.append(0)
 j["buffers"]=[{"byteLength":len(out)}]
 js=json.dumps(j,separators=(",",":")).encode()
 while len(js)%4:js+=b" "
 b=b"glTF"+struct.pack("<II",2,28+len(js)+len(out))
 b+=struct.pack("<II",len(js),0x4E4F534A)+js+struct.pack("<II",len(out),0x004E4942)+out
 with open(path+".tmp","wb") as f:f.write(b)
 os.replace(path+".tmp",path)

def get_views(j,b):
 return [b[v.get("byteOffset",0):v.get("byteOffset",0)+v["byteLength"]] for v in j["bufferViews"]]

def tex_image_index(j,info):
 if not info:return None
 t=j["textures"][info["index"]]
 if "source" in t:return t["source"]
 for e in t.get("extensions",{}).values():
  if "source" in e:return e["source"]
 return None

def load_image(j,b,idx):
 v=j["bufferViews"][j["images"][idx]["bufferView"]]
 s=v.get("byteOffset",0)
 return Image.open(io.BytesIO(b[s:s+v["byteLength"]])).convert("RGB")

def accessor(j,b,idx):
 a=j["accessors"][idx]
 dt={5126:np.float32,5125:np.uint32,5123:np.uint16,5121:np.uint8,5122:np.int16,5120:np.int8}[a["componentType"]]
 nc={"SCALAR":1,"VEC2":2,"VEC3":3,"VEC4":4,"MAT4":16}[a["type"]]
 v=j["bufferViews"][a["bufferView"]]
 off=v.get("byteOffset",0)+a.get("byteOffset",0)
 size=np.dtype(dt).itemsize
 stride=v.get("byteStride",size*nc)
 arr=np.ndarray((a["count"],nc),dtype=dt,buffer=b,offset=off,strides=(stride,size)).copy()
 if a.get("normalized"):
  arr=arr.astype(np.float32)/np.iinfo(dt).max
 return arr

def node_matrix(n):
 if "matrix" in n:return np.array(n["matrix"],float).reshape(4,4).T
 x,y,z,w=n.get("rotation",[0,0,0,1])
 M=np.eye(4)
 M[:3,:3]=np.array([
 [1-2*(y*y+z*z),2*(x*y-z*w),2*(x*z+y*w)],
 [2*(x*y+z*w),1-2*(x*x+z*z),2*(y*z-x*w)],
 [2*(x*z-y*w),2*(y*z+x*w),1-2*(x*x+y*y)]])
 M[:3,:3]=M[:3,:3]@np.diag(n.get("scale",[1,1,1]))
 M[:3,3]=n.get("translation",[0,0,0])
 return M

def geometry(path):
 j,b=read_glb(path)
 Ps=[];Ns=[];Us=[]
 def visit(i,parent):
  n=j["nodes"][i];M=parent@node_matrix(n)
  if "mesh" in n:
   for p in j["meshes"][n["mesh"]]["primitives"]:
    at=p["attributes"]
    v=accessor(j,b,at["POSITION"]).astype(np.float64)
    f=accessor(j,b,p["indices"]).reshape(-1,3) if "indices" in p else np.arange(len(v)).reshape(-1,3)
    v=v@M[:3,:3].T+M[:3,3]
    if "NORMAL" in at:
     nn=accessor(j,b,at["NORMAL"]).astype(np.float64)@np.linalg.inv(M[:3,:3])
    else:
     nn=np.zeros_like(v)
    uv=accessor(j,b,at["TEXCOORD_0"]).astype(np.float32) if "TEXCOORD_0" in at else np.zeros((len(v),2),np.float32)
    Ps.append(v[f]);Ns.append(nn[f]);Us.append(uv[f])
  for c in n.get("children",[]):visit(c,M)
 for i in j["scenes"][j.get("scene",0)]["nodes"]:visit(i,np.eye(4))
 return np.concatenate(Ps).astype(np.float32),np.concatenate(Ns).astype(np.float32),np.concatenate(Us).astype(np.float32)

LIB=ctypes.CDLL(N+"/libraster.so")
def ptr(a):return ctypes.c_void_p(a.ctypes.data) if a is not None else ctypes.c_void_p()

def basis(cam):
 az=math.radians(cam["azimuthDeg"]);el=math.radians(cam["elevationDeg"])
 t=np.array(cam["target"],float)
 pos=t+cam["distance"]*np.array([math.cos(el)*math.sin(az),math.sin(el),math.cos(el)*math.cos(az)])
 f=t-pos;f/=np.linalg.norm(f)
 r=np.cross(f,[0,1.,0]);r/=np.linalg.norm(r)
 u=np.cross(r,f)
 return pos,f,r,u

def project(P,cam,W=1024):
 pos,f,r,u=basis(cam)
 M=np.stack([r,u,f],axis=1).astype(np.float32)
 d=(P.reshape(-1,3)-pos.astype(np.float32))@M
 d=d.reshape(P.shape)
 z=d[...,2]
 t=math.tan(math.radians(cam["fov"])/2)
 x=(d[...,0]/z/t*.5+.5)*W
 y=(.5-d[...,1]/z/t*.5)*W
 return np.stack([x,y,z],-1).astype(np.float32)

def render_depth(P,cam,W=256,detail=False):
 s=np.ascontiguousarray(project(P,cam,W),np.float32)
 depth=np.empty((W,W),np.float32)
 tid=np.empty((W,W),np.int32) if detail else None
 bary=np.empty((W,W,3),np.float32) if detail else None
 LIB.raster_depth(ctypes.c_int(len(P)),ptr(s),ctypes.c_int(W),ctypes.c_int(W),ptr(depth),ptr(tid),ptr(bary))
 return depth,tid,bary

def reference(a):
 d=f"{R}/{a}/night_gen";os.makedirs(d,exist_ok=True)
 mp=d+"/concept_mask.png"
 if a in ASSETS[:2]:
  concept=f"{R}/supply_buildings/concepts/{a}.png"
  src=f"{N}/{a}_rgba.png"
 else:
  concept=f"{R}/props_w3/concepts/{a}.jpg"
  src=f"{R}/props_w3/concepts/{a}_mask.png"
 if not os.path.exists(mp):
  im=Image.open(src).convert("RGBA").resize((1024,1024),Image.Resampling.LANCZOS)
  im.save(mp)
 c=np.array(Image.open(concept).convert("RGB").resize((1024,1024),Image.Resampling.LANCZOS))
 m=np.array(Image.open(mp))[:,:,3]>127
 return concept,m,c,np.median(c[~ndimage.binary_dilation(m,iterations=5)],axis=0).astype(int)

def bbox(m):
 y,x=np.where(m)
 return np.array([x.min(),y.min(),x.max()+1,y.max()+1],float)

def fit_frame(P,cam,cm,W):
 tb=bbox(cm)
 for _ in range(3):
  s=project(P.reshape(-1,3),cam,W)
  bb=np.array([s[:,0].min(),s[:,1].min(),s[:,0].max(),s[:,1].max()])
  scale=math.sqrt(max(bb[2]-bb[0],1)/max(tb[2]-tb[0],1)*max(bb[3]-bb[1],1)/max(tb[3]-tb[1],1))
  cam["distance"]*=scale
  s=project(P.reshape(-1,3),cam,W)
  bb=np.array([s[:,0].min(),s[:,1].min(),s[:,0].max(),s[:,1].max()])
  dx=(bb[0]+bb[2]-tb[0]-tb[2])/2
  dy=(bb[1]+bb[3]-tb[1]-tb[3])/2
  _,f,r,u=basis(cam)
  k=2*cam["distance"]*math.tan(math.radians(cam["fov"])/2)/W
  cam["target"]=(np.array(cam["target"])+r*dx*k-u*dy*k).tolist()
 return cam

def align(a,P,previous=None):
 _,m,_,_=reference(a)
 lo=P.reshape(-1,3).min(0);hi=P.reshape(-1,3).max(0)
 center=((lo+hi)/2).tolist()
 span=float(max(hi-lo))
 W=160
 cm=np.array(Image.fromarray(m).resize((W,W),Image.Resampling.NEAREST))
 def score(cam,W=W,cm=cm):
  dep,_,_=render_depth(P,cam,W)
  rm=dep<1e29
  return float((rm&cm).sum()/max((rm|cm).sum(),1))
 def evaluate(az,el,fov=28.,W=W,cm=cm,shift=(0,0,1)):
  cam={"fov":float(fov),"azimuthDeg":float(az%360),"elevationDeg":float(el),"distance":span*2.5,"target":list(center)}
  cam=fit_frame(P,cam,cm,W)
  _,_,r,u=basis(cam)
  cam["target"]=(np.array(cam["target"])+(r*shift[0]+u*shift[1])*span).tolist()
  cam["distance"]*=shift[2]
  return score(cam,W,cm),cam
 if previous:
  coarse=[(score(previous),previous)]
  angles=[(previous["azimuthDeg"],previous["elevationDeg"])]
 else:
  angles=[(az,el) for az in range(0,360,20) for el in (22,36,50)]
  coarse=[]
  for az,el in angles:coarse.append(evaluate(az,el))
 coarse.sort(key=lambda x:-x[0])
 starts=[]
 for sc,c in coarse:
  if all(abs((c["azimuthDeg"]-s["azimuthDeg"]+180)%360-180)>30 for _,s in starts):
   starts.append((sc,c))
  if len(starts)>=2:break
 best=( -1,None)
 for sc,c0 in starts:
  p=np.array([c0["azimuthDeg"],c0["elevationDeg"],0.,0.,1.],float)
  fov=28.
  cur=evaluate(p[0],p[1],fov)
  for step in ([10,6,.025,.025,.04],[5,3,.012,.012,.02],[2.5,1.5,.006,.006,.01] ):
   for _ in range(2):
    improved=False
    bestlocal=(cur[0],p.copy(),cur[1])
    for k in range(5):
     for sign in (-1,1):
      q=p.copy();q[k]+=sign*step[k]
      if not 8<=q[1]<=65:continue
      e=evaluate(q[0],q[1],fov,shift=q[2:])
      if e[0]>bestlocal[0]+1e-5:
       bestlocal=(e[0],q,e[1]);improved=True
    p=bestlocal[1];cur=(bestlocal[0],bestlocal[2])
    if not improved:break
  if cur[0]>best[0]:best=cur
 print("ALIGN",a,round(best[0],4),json.dumps(best[1]),flush=True)
 return best[1]

def capture(a,glb,cam,tag="raw",overrides=None):
 d=f"{R}/{a}/night_gen";os.makedirs(d,exist_ok=True)
 P=None
 # Normalize lighting to model scale.
 j,_=read_glb(glb)
 concept_path,m,c,bg=reference(a)
 cfg=json.load(open(f"{R}/props_w3/studio_base_cfg.json"))
 cfg["glbPath"]="/"+os.path.relpath(os.path.abspath(glb),R)
 cfg["background"]={"solid":"#%02x%02x%02x"%tuple(bg)}
 cfg["camera"]=cam
 scale=max(cam["distance"]/35.,.05)
 pts,_,_=geometry(glb)
 span=float(np.ptp(pts.reshape(-1,3),axis=0).max())
 f=span/14.
 for key in ("keyPos","fillPos","rimPos"):
  cfg["lighting"][key]=[v*f for v in cfg["lighting"][key]]
 cfg["shadowExtent"]=span
 if overrides:
  for k,v in overrides.items():
   if isinstance(v,dict) and isinstance(cfg.get(k),dict):cfg[k].update(v)
   else:cfg[k]=v
 cp=f"{d}/{tag}_cfg.json";json.dump(cfg,open(cp,"w"),indent=2)
 rp=f"{d}/{tag}.png"
 subprocess.run(["node",f"{N}/capture.mjs","--out",rp,"--config","/"+os.path.relpath(cp,R)],check=True,stdout=subprocess.DEVNULL)
 mp=f"{d}/{tag}_metrics.json"
 subprocess.run([PY,f"{R}/_studio/compare.py",concept_path,rp,f"{d}/{tag}_sbs.png",mp,f"{d}/concept_mask.png"],check=True,stdout=subprocess.DEVNULL)
 met=json.load(open(mp))
 lo=pts.reshape(-1,3).min(0);hi=pts.reshape(-1,3).max(0)
 met.update(asset_id=a,glb=os.path.abspath(glb),tris=len(pts),size_bytes=os.path.getsize(glb),
  bbox_min=[round(float(v),5) for v in lo],bbox_max=[round(float(v),5) for v in hi],
  dims_x_z_height=[round(float(v),4) for v in (hi-lo)[[0,2,1]]],camera=cam,glb_header_ok=True,
  nodes=[n.get("name","") for n in j.get("nodes",[])])
 json.dump(met,open(mp,"w"),indent=2)
 print("METRICS",a,tag,json.dumps({k:met[k] for k in ["iou","l1_fg","l1_all","ssim","tris","size_bytes","dims_x_z_height"]}),flush=True)
 return met

if __name__=="__main__":
 a,g,tag=sys.argv[1:4]
 P,_,_=geometry(g)
 camfile=f"{R}/{a}/night_gen/{tag}_camera.json"
 prev=json.load(open(sys.argv[4])) if len(sys.argv)>4 else None
 if prev and "camera" in prev:prev=prev["camera"]
 cam=align(a,P,prev)
 os.makedirs(os.path.dirname(camfile),exist_ok=True)
 json.dump(cam,open(camfile,"w"),indent=2)
 capture(a,g,cam,tag)
