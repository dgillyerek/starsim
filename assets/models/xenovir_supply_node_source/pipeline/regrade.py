
# Basic PBR regrade adapted from env_rift_chitin_arch builder.
import sys,os,json,io
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from common import *

def regrade(a):
 d=f"{R}/{a}/night_gen"
 j,b=read_glb(f"{d}/placed.glb")
 views=get_views(j,b)
 mat=j["materials"][0]
 ai=tex_image_index(j,mat["pbrMetallicRoughness"]["baseColorTexture"])
 mi=tex_image_index(j,mat["pbrMetallicRoughness"]["metallicRoughnessTexture"])
 W=2048
 alb=np.asarray(load_image(j,b,ai).resize((W,W)),dtype=np.float32)/255
 mr=np.asarray(load_image(j,b,mi).resize((W,W)),dtype=np.float32)/255
 ao=np.asarray(Image.open(f"{d}/ao.png").convert("L").resize((W,W)),dtype=np.float32)/255
 r,g,bl=alb[:,:,0],alb[:,:,1],alb[:,:,2]
 lum=.299*r+.587*g+.114*bl
 organic=a in ("xenovir_supply_node","env_trench_chitin_ribs","env_trench_spore_pillar")
 cyan=np.clip((np.minimum(g,bl)-r-.12)/.18,0,1)*np.clip((g-.25)/.2,0,1)
 if a=="env_preserve_axiom_spire":
  cyan=np.clip((bl-r-.10)/.15,0,1)*np.clip((np.minimum(g,bl)-.16)/.12,0,1)
 purple=np.clip((np.minimum(r,bl)-g-.15)/.2,0,1)*np.clip((lum-.32)/.25,0,1)
 out=alb.copy()
 gamma={"env_preserve_axiom_spire":1.12,"env_trench_chitin_ribs":.9,"env_trench_spore_pillar":.9,
        "xenovir_supply_node":.92,"env_preserve_dome_and_gate":1.22}.get(a,1.)
 out=np.power(out,gamma)
 if a=="axiom_supply_capacitor":
  # Restore the crystal, which TRELLIS generated as dark blue.
  pass

 # Determine crystal pixels through mesh node if available.
 if a=="axiom_supply_capacitor":
  crystal=np.zeros((W,W),bool)
  for n in j["nodes"]:
   if n.get("name")=="capacitor_crystal":
    for p in j["meshes"][n["mesh"]]["primitives"]:
     uv=accessor(j,b,p["attributes"]["TEXCOORD_0"])
     f=accessor(j,b,p["indices"]).reshape(-1,3)
     tri=np.ascontiguousarray(uv[f],np.float32)
     tid=np.empty((W,W),np.int32);bar=np.empty((W,W,3),np.float32)
     LIB.raster_uv(ctypes.c_int(len(tri)),ptr(tri),W,W,ptr(tid),ptr(bar))
     crystal|=tid>=0
  crystal=ndimage.binary_dilation(crystal,iterations=2)
  lift=np.clip(np.stack([.16+.30*lum,.48+.40*lum,.60+.40*lum],-1),0,1)
  out[crystal]=lift[crystal]
  cyan=np.maximum(cyan,crystal.astype(np.float32))

 emask=cyan.copy()
 if organic:emask=np.maximum(emask,purple*.75)
 if a=="env_preserve_dome_and_gate":
  emask*=np.clip((g-.48)/.15,0,1)
 if a.startswith("env_mars"):
  emask*=np.clip((lum-.38)/.2,0,1)
 if a=="env_preserve_axiom_spire":
  desired=np.stack([.20+.25*lum,.65+.30*lum,.75+.25*lum],-1)
  out=out*(1-cyan[:,:,None])+desired*cyan[:,:,None]
 emission=np.clip(out*1.15,0,1)*emask[:,:,None]
 if a=="axiom_supply_capacitor":
  emission[crystal]*=.62
 out*= (.78+.22*ao)[:,:,None]

 rough=np.clip(mr[:,:,1],.4,.9)
 metal=mr[:,:,2]*(.1 if organic else (.65 if a in ("env_preserve_axiom_spire","axiom_supply_capacitor") else .35))
 packed=np.stack([ao,rough,metal],-1)
 l=.299*alb[:,:,0]+.587*alb[:,:,1]+.114*alb[:,:,2]
 gx=np.zeros_like(l);gy=np.zeros_like(l)
 gx[:,1:-1]=(l[:,2:]-l[:,:-2])*.5
 gy[1:-1,:]=(l[2:,:]-l[:-2,:])*.5
 normal=np.stack([-gx*.8,gy*.8,np.ones_like(l)],-1)
 normal/=np.linalg.norm(normal,axis=2,keepdims=True)

 def add(arr,name):
  bio=io.BytesIO()
  Image.fromarray((np.clip(arr,0,1)*255+.5).astype(np.uint8)).save(bio,"JPEG",quality=88,optimize=True)
  views.append(bio.getvalue())
  j["bufferViews"].append({"buffer":0,"byteOffset":0,"byteLength":len(views[-1])})
  j["images"].append({"bufferView":len(views)-1,"mimeType":"image/jpeg","name":a+"_"+name})
  j["textures"].append({"source":len(j["images"])-1})
  return len(j["textures"])-1

 # Free old texture storage.
 for idx in set([ai,mi]):
  views[j["images"][idx]["bufferView"]]=b""
 ti=add(out,"albedo")
 tm=add(packed,"metallic_roughness")
 te=add(emission,"emissive")
 tn=add(normal*.5+.5,"normal")
 j["materials"]=[{
 "name":a+"_pbr",
 "pbrMetallicRoughness":{"baseColorTexture":{"index":ti},"metallicRoughnessTexture":{"index":tm},"metallicFactor":1.,"roughnessFactor":1.},
 "emissiveTexture":{"index":te},"emissiveFactor":[1,1,1],
 "occlusionTexture":{"index":tm,"texCoord":1,"strength":.6},
 "normalTexture":{"index":tn,"scale":.5},
 "doubleSided":False}]
 dst=f"{d}/regraded.glb"
 write_glb(dst,j,views)
 print("REGRADED",a,os.path.getsize(dst),flush=True)
 return dst

if __name__=="__main__":
 from run import update
 for a in sys.argv[1:]:
  dst=regrade(a)
  d=f"{R}/{a}/night_gen"
  cam=json.load(open(f"{d}/placed_camera.json"))
  met=capture(a,dst,cam,"regraded")
  def fn(dd):
   dd["assets"][a].update(status="regraded",regraded=dst,iou=met["iou"],l1_fg=met["l1_fg"],tris=met["tris"])
  update(fn)
