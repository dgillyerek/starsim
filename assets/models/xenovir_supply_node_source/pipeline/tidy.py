
import os,sys
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from common import *

def tidy(src,dst):
 j,b=read_glb(src);views=get_views(j,b)
 infos=[]
 def walk(o):
  if isinstance(o,dict):
   for k,v in o.items():
    if k.endswith("Texture") and isinstance(v,dict) and "index" in v:infos.append(v)
    else:walk(v)
  elif isinstance(o,list):
   for v in o:walk(v)
 walk(j.get("materials",[]))
 used_t=sorted(set(t["index"] for t in infos))
 used_i=sorted(set(tex_image_index(j,{"index":t}) for t in used_t))
 mt={v:i for i,v in enumerate(used_t)};mi={v:i for i,v in enumerate(used_i)}
 textures=[]
 for t in used_t:
  old=j["textures"][t]
  new={"source":mi[tex_image_index(j,{"index":t})]}
  if "sampler" in old:new["sampler"]=old["sampler"]
  textures.append(new)
 images=[dict(j["images"][i]) for i in used_i]
 for inf in infos:inf["index"]=mt[inf["index"]]
 used_v=set(im["bufferView"] for im in images)
 for ac in j["accessors"]:
  if "bufferView" in ac:used_v.add(ac["bufferView"])
  if "sparse" in ac:raise RuntimeError("unsupported sparse accessor")
 keep=sorted(used_v);mv={v:i for i,v in enumerate(keep)}
 assert all(len(views[v])>0 for v in keep)
 j["bufferViews"]=[j["bufferViews"][v] for v in keep]
 for ac in j["accessors"]:
  if "bufferView" in ac:ac["bufferView"]=mv[ac["bufferView"]]
 for im in images:im["bufferView"]=mv[im["bufferView"]]
 j["images"]=images;j["textures"]=textures
 write_glb(dst,j,[views[v] for v in keep])
