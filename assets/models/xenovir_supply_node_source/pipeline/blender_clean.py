
import os,sys,json,math
import bpy,bmesh
import numpy as np
from mathutils import Matrix,Vector

cfgpath=sys.argv[sys.argv.index("--")+1]
C=json.load(open(cfgpath))
A=C["asset"]
bpy.ops.wm.read_factory_settings(use_empty=True)
sc=bpy.context.scene
sc.render.engine="CYCLES"
sc.cycles.device="CPU"
sc.render.threads_mode="FIXED"
sc.render.threads=2
sc.cycles.samples=C.get("ao_samples",8)
sc.cycles.use_denoising=False

src=C["source"]
if not os.path.isabs(src):
 src=os.path.join(os.path.dirname(os.path.abspath(cfgpath)),src)
bpy.ops.import_scene.gltf(filepath=src)
meshes=[o for o in bpy.context.scene.objects if o.type=="MESH"]
for o in meshes:
 mw=o.matrix_world.copy()
 o.parent=None
 o.matrix_world=mw
bpy.ops.object.select_all(action="DESELECT")
for o in meshes:o.select_set(True)
bpy.context.view_layer.objects.active=meshes[0]
if len(meshes)>1:bpy.ops.object.join()
obj=bpy.context.view_layer.objects.active
bpy.ops.object.transform_apply(location=True,rotation=True,scale=True)
for o in list(bpy.context.scene.objects):
 if o!=obj:bpy.data.objects.remove(o,do_unlink=True)

# Weld coincident vertices split by texture seams, preserving UV loops.
bm=bmesh.new();bm.from_mesh(obj.data)
bmesh.ops.remove_doubles(bm,verts=bm.verts,dist=1e-6)
bm.to_mesh(obj.data);bm.free()

# Remove only tiny disconnected generation debris.
bm=bmesh.new();bm.from_mesh(obj.data)
bm.verts.ensure_lookup_table()
seen=set();remove=[]
allv=list(bm.verts)
for v in allv:
 if v.index in seen:continue
 stack=[v];seen.add(v.index);comp=[]
 while stack:
  w=stack.pop();comp.append(w)
  for e in w.link_edges:
   q=e.other_vert(w)
   if q.index not in seen:
    seen.add(q.index);stack.append(q)
 if len(comp)<C.get("min_component_verts",18):remove.extend(comp)
if remove:
 bmesh.ops.delete(bm,geom=remove,context="VERTS")
bm.to_mesh(obj.data);bm.free()
print("REMOVED_DEBRIS_VERTS",len(remove))

obj.data.calc_loop_triangles()
tri=len(obj.data.loop_triangles)
target=C.get("triangles",62000)
if tri>target:
 mod=obj.modifiers.new("RTS_decimation","DECIMATE")
 mod.ratio=target/tri
 mod.use_collapse_triangulate=True
 bpy.ops.object.modifier_apply(modifier=mod.name)

me=obj.data
rot=math.radians(C.get("rotation_y_deg",0))
me.transform(Matrix.Rotation(rot,4,"Z"))

# Blender Z-up: x = glTF x, y = -glTF z, z = glTF y.
scalexyz=C.get("axis_scale",[1,1,1]) # glTF x, glTF z, height
me.transform(Matrix.Diagonal((scalexyz[0],scalexyz[1],scalexyz[2],1)))

def coords():
 a=np.empty(len(me.vertices)*3,np.float32)
 me.vertices.foreach_get("co",a)
 return a.reshape(-1,3)
v=coords()
lo=v.min(0);hi=v.max(0)
size=hi-lo
sf=C["horizontal_extent"]/max(size[0],size[1])
v=(v-np.array([(lo[0]+hi[0])/2,(lo[1]+hi[1])/2,lo[2]],np.float32))*sf
me.vertices.foreach_set("co",v.ravel())
me.update()
if hasattr(me,"has_custom_normals") and me.has_custom_normals:
 try:
  bpy.context.view_layer.objects.active=obj
  bpy.ops.mesh.customdata_custom_splitnormals_clear()
 except Exception as e:print("normal clear",e)
for p in me.polygons:p.use_smooth=True
try:
 me.set_sharp_from_angle(angle=math.radians(C.get("sharp_angle",48 if not any(k in A for k in ["xenovir","trench"]) else 75)))
except Exception as e:print("sharp",e)

uv0=me.uv_layers[0]
uv0.name="UVMap"
while len(me.uv_layers)>1:me.uv_layers.remove(me.uv_layers[-1])
uv1=me.uv_layers.new(name="UV_AO")
uvs=np.empty(len(uv0.data)*2,np.float32)
uv0.data.foreach_get("uv",uvs)
uv1.data.foreach_set("uv",uvs)

mat=me.materials[0]
mat.name=A+"_pbr"
ao_path=C.get("ao_path")
if ao_path and not (C.get("reuse_ao") and os.path.exists(ao_path)):
 me.uv_layers.active=uv1
 res=C.get("ao_res",2048)
 ao=bpy.data.images.new(A+"_AO",width=res,height=res,alpha=False)
 ao.colorspace_settings.name="Non-Color"
 nt=mat.node_tree
 node=nt.nodes.new("ShaderNodeTexImage");node.image=ao
 nt.nodes.active=node
 world=bpy.data.worlds.new("World");sc.world=world
 world.light_settings.distance=max(.2,float(max(v.max(0)-v.min(0)))*.12)
 bpy.ops.object.select_all(action="DESELECT");obj.select_set(True)
 bpy.context.view_layer.objects.active=obj
 bpy.ops.object.bake(type="AO",margin=8,use_clear=True)
 ao.filepath_raw=ao_path;ao.file_format="PNG";ao.save()
 nt.nodes.remove(node)
me.uv_layers.active=uv0
uv0.active_render=True

# Split into named regions for later animation hooks.
root=bpy.data.objects.new(A,None)
sc.collection.objects.link(root)
parts=C.get("parts")
if parts:
 me.calc_loop_triangles()
 nf=len(me.polygons)
 centers=np.empty(nf*3,np.float32);me.polygons.foreach_get("center",centers);centers=centers.reshape(-1,3)
 vl=me.calc_loop_triangles()
 image=None
 if mat.use_nodes:
  bs=next((n for n in mat.node_tree.nodes if n.type=="BSDF_PRINCIPLED"),None)
  if bs and bs.inputs["Base Color"].links:
   nd=bs.inputs["Base Color"].links[0].from_node
   if nd.type=="TEX_IMAGE":image=nd.image
 colors=np.zeros((nf,3),np.float32)
 if image:
  iw,ih=image.size
  pix=np.empty(iw*ih*4,np.float32);image.pixels.foreach_get(pix);pix=pix.reshape(ih,iw,4)
  starts=np.empty(nf,np.int32);me.polygons.foreach_get("loop_start",starts)
  uv=uvs.reshape(-1,2)[starts]
  ix=np.clip((uv[:,0]%1)*iw,0,iw-1).astype(int)
  iy=np.clip((uv[:,1]%1)*ih,0,ih-1).astype(int)
  colors=pix[iy,ix,:3]
  del pix
 lo=v.min(0);hi=v.max(0);ext=np.maximum(hi-lo,1e-6)
 x=(centers[:,0]-lo[0])/ext[0]
 zz=(-centers[:,1]-(-hi[1]))/ext[1]
 h=(centers[:,2]-lo[2])/ext[2]
 rr,gg,bb=colors[:,0],colors[:,1],colors[:,2]
 labels=np.zeros(nf,np.int32)
 env=dict(np=np,x=x,z=zz,h=h,r=rr,g=gg,b=bb)
 # Earlier rules win.
 assigned=np.zeros(nf,bool)
 for k,p in enumerate(parts[1:],1):
  mask=np.asarray(eval(p["rule"],{"__builtins__":{}},env),bool)&~assigned
  labels[mask]=k;assigned|=mask
 objs=[]
 for k,p in enumerate(parts):
  if not np.any(labels==k):continue
  dup=obj.copy();dup.data=obj.data.copy();sc.collection.objects.link(dup)
  bm=bmesh.new();bm.from_mesh(dup.data);bm.faces.ensure_lookup_table()
  dead=[f for f in bm.faces if labels[f.index]!=k]
  bmesh.ops.delete(bm,geom=dead,context="FACES")
  loose=[q for q in bm.verts if not q.link_faces]
  if loose:bmesh.ops.delete(bm,geom=loose,context="VERTS")
  bm.to_mesh(dup.data);bm.free()
  dup.data.validate(verbose=False,clean_customdata=False)
  dup.data.update()
  dup.name=p["name"];dup.data.name=p["name"]
  if p.get("center_pivot") and len(dup.data.vertices):
   ar=np.empty(len(dup.data.vertices)*3,np.float32);dup.data.vertices.foreach_get("co",ar);ar=ar.reshape(-1,3)
   center=(ar.min(0)+ar.max(0))/2
   dup.data.transform(Matrix.Translation(Vector((-center).tolist())))
   dup.location=Vector(center.tolist())
  dup.parent=root
  objs.append(dup)
 bpy.data.objects.remove(obj,do_unlink=True)
else:
 obj.name=C.get("mesh_name",A+"_body")
 obj.parent=root

out=C["output"]
if not os.path.isabs(out):out=os.path.join(os.path.dirname(os.path.abspath(cfgpath)),out)
os.makedirs(os.path.dirname(out),exist_ok=True)
tmp=out[:-4]+".tmp.glb"
bpy.ops.export_scene.gltf(filepath=tmp,export_format="GLB",export_yup=True,export_apply=True,
 export_image_format="JPEG",export_jpeg_quality=92,export_animations=False)
os.replace(tmp,out)
print("EXPORTED",out)
