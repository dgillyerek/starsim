
import os,sys,json,math
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from common import *

# Desired camera azimuth after placing the modeled front toward +X.
DESIRED={
 "axiom_supply_capacitor":80,
 "xenovir_supply_node":90,
 "env_mars_launch_gantry":80,
 "env_preserve_axiom_spire":90,
 "env_preserve_dome_and_gate":55,
 "env_mars_airlock_dome":125,
 "env_trench_chitin_ribs":0,
 "env_trench_spore_pillar":90,
}

def rotation(deg):
 t=math.radians(deg)
 return np.array([[math.cos(t),0,math.sin(t)],[0,1,0],[-math.sin(t),0,math.cos(t)]],float)

def place(a,camera):
 d=f"{R}/{a}/night_gen"
 src=f"{d}/clean_blender.glb"
 P,_,_=geometry(src)
 delta=(DESIRED[a]-camera["azimuthDeg"])%360
 M=rotation(delta)
 Q=P.reshape(-1,3)@M.T
 lo=Q.min(0);hi=Q.max(0)
 if a in ASSETS[:2]:
  extent=2.
 else:
  extent=max(json.load(open(R+"/props_w3_checkpoint.json"))["final_metrics"][a]["dims"][:2])
 scale=extent/max(hi[0]-lo[0],hi[2]-lo[2])
 center=np.array([(lo[0]+hi[0])/2,lo[1],(lo[2]+hi[2])/2])
 
 j,b=read_glb(src);views=[bytearray(v) for v in get_views(j,b)]
 written={};node_count=0
 def put(idx,arr,bounds=False):
  ac=j["accessors"][idx];vi=ac["bufferView"];v=j["bufferViews"][vi]
  if idx in written:
   if np.max(np.abs(written[idx]-arr))>1e-5:raise RuntimeError("shared accessor mismatch")
   return
  written[idx]=arr.copy()
  assert ac["componentType"]==5126
  assert not v.get("byteStride") or v["byteStride"]==arr.shape[1]*4
  off=ac.get("byteOffset",0)
  data=np.ascontiguousarray(arr,dtype=np.float32).tobytes()
  views[vi][off:off+len(data)]=data
  if bounds:
   ac["min"]=arr.min(0).astype(float).tolist();ac["max"]=arr.max(0).astype(float).tolist()

 def visit(i,parent):
  n=j["nodes"][i];T=parent@node_matrix(n)
  if "mesh" in n:
   for p in j["meshes"][n["mesh"]]["primitives"]:
    at=p["attributes"]
    v=accessor(j,b,at["POSITION"]).astype(float)@T[:3,:3].T+T[:3,3]
    v=(v@M.T-center)*scale
    put(at["POSITION"],v.astype(np.float32),True)
    if "NORMAL" in at:
     nrm=(accessor(j,b,at["NORMAL"])@np.linalg.inv(T[:3,:3]))@M.T
     nrm/=np.maximum(np.linalg.norm(nrm,axis=1,keepdims=True),1e-8)
     put(at["NORMAL"],nrm.astype(np.float32))
    if "TANGENT" in at:
     # Tangents need the same transform; remove them so viewers derive from UVs.
     del at["TANGENT"]
  for ch in n.get("children",[]):visit(ch,T)
 for i in j["scenes"][j.get("scene",0)]["nodes"]:visit(i,np.eye(4))
 # Preserve pivot locations by retaining child offsets transformed into the new space.
 world={}
 def collect(i,parent):
  T=parent@node_matrix(j["nodes"][i]);world[i]=T
  for ch in j["nodes"][i].get("children",[]):collect(ch,T)
 for i in j["scenes"][j.get("scene",0)]["nodes"]:collect(i,np.eye(4))
 for i,n in enumerate(j["nodes"]):
  for key in ("matrix","translation","rotation","scale"):n.pop(key,None)
  if "mesh" in n and i in world:
   pivot=world[i][:3,3]
   newpivot=(M@pivot-center)*scale
   if np.linalg.norm(pivot)>1e-7:
    # Move vertices back relative to their pivot.
    for p in j["meshes"][n["mesh"]]["primitives"]:
     idx=p["attributes"]["POSITION"];ac=j["accessors"][idx];vi=ac["bufferView"];v=j["bufferViews"][vi]
     arr=np.ndarray((ac["count"],3),dtype=np.float32,buffer=views[vi],offset=ac.get("byteOffset",0),strides=(v.get("byteStride",12),4))
     arr[:]-=newpivot.astype(np.float32)
     ac["min"]=arr.min(0).astype(float).tolist();ac["max"]=arr.max(0).astype(float).tolist()
    n["translation"]=newpivot.tolist()
 out=f"{d}/placed.glb"
 write_glb(out,j,[bytes(v) for v in views])
 cam=json.loads(json.dumps(camera))
 cam["azimuthDeg"]=(camera["azimuthDeg"]+delta)%360
 cam["distance"]*=scale
 cam["target"]=((M@np.array(camera["target"])-center)*scale).tolist()
 json.dump(cam,open(f"{d}/placed_camera.json","w"),indent=2)
 json.dump(dict(rotation_y_deg=delta,scale=float(scale),center=center.tolist()),open(f"{d}/placement.json","w"),indent=2)
 return out,cam

if __name__=="__main__":
 from run import update
 for a in sys.argv[1:]:
  d=f"{R}/{a}/night_gen"
  P,_,_=geometry(f"{d}/clean_blender.glb")
  if os.path.exists(f"{d}/raw_camera.json"):
   raw=json.load(open(f"{d}/raw_camera.json"))
   rp,_,_=geometry(f"{R}/{a}/candidates/trellis2_1024_s42.glb")
   rl=rp.reshape(-1,3).min(0);rh=rp.reshape(-1,3).max(0)
   l=P.reshape(-1,3).min(0);h=P.reshape(-1,3).max(0)
   s=max(h[0]-l[0],h[2]-l[2])/max(rh[0]-rl[0],rh[2]-rl[2])
   c0=np.array([(rl[0]+rh[0])/2,rl[1],(rl[2]+rh[2])/2])
   c1=np.array([(l[0]+h[0])/2,l[1],(l[2]+h[2])/2])
   cam=dict(raw);cam["distance"]=raw["distance"]*float(s)
   cam["target"]=((np.array(raw["target"])-c0)*s+c1).tolist()
   json.dump(cam,open(f"{d}/clean_camera.json","w"),indent=2)
  else:
   cam=align(a,P)
   json.dump(cam,open(f"{d}/clean_camera.json","w"),indent=2)
  out,cam2=place(a,cam)
  met=capture(a,out,cam2,"placed")
  def fn(dd):
   dd["assets"][a].update(status="oriented",oriented=out,iou=met["iou"],l1_fg=met["l1_fg"],tris=met["tris"],placement=json.load(open(f"{d}/placement.json")))
  update(fn)
