# Axiom Fabricator final build.
# Starts from the polished high-detail body (work/axiom_fabricator_p7.glb),
# removes only the lumpy top gyro-ring and top crystal above the socket,
# adds a procedural antique-brass gyro assembly and a faceted cyan crystal,
# applies the armor/forearm texture polish, and writes final/axiom_fabricator.glb.
# Textures are stored as JPEG quality 95: lossless PNG of these 2048 maps exceeds 8 MB.
import bpy, bmesh, math, os, json, struct
from mathutils import Vector
from io import BytesIO
from PIL import Image

ROOT = "/workspace/starsim-all-assets/axiom_fabricator"
SRC = ROOT + "/work/axiom_fabricator_p7.glb"
TEX = ROOT + "/work/refpolish"
OUT = ROOT + "/final/axiom_fabricator.glb"
TMP = ROOT + "/work/build_tmp.glb"
os.makedirs(ROOT + "/final", exist_ok=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=SRC)
obj = [o for o in bpy.context.scene.objects if o.type == "MESH"][0]
obj.name = "AxiomFabricatorBody"
me = obj.data

bm = bmesh.new()
bm.from_mesh(me)
kill = []
for f in bm.faces:
    c = f.calc_center_median()
    rad = ((c.x - 0.018) ** 2 + (c.y + 0.002) ** 2) ** 0.5
    zmax = max(v.co.z for v in f.verts)
    crystal = zmax > 0.625 and rad < 0.128
    ring = zmax > 0.615 and 0.120 <= rad < 0.275
    if crystal or ring:
        kill.append(f)
bmesh.ops.delete(bm, geom=kill, context="FACES")
loose = [v for v in bm.verts if not v.link_faces]
bmesh.ops.delete(bm, geom=loose, context="VERTS")
bm.to_mesh(me)
bm.free()

import bpy, bmesh, math, os
from mathutils import Vector

ROOT="/workspace/starsim-all-assets/axiom_fabricator"
CX, CY = 0.018, -0.002

def principled(name, color, metal, rough, emit=None, strength=0.0):
    m=bpy.data.materials.new(name)
    m.use_nodes=True
    b=m.node_tree.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value=(*color, 1)
    b.inputs["Metallic"].default_value=metal
    b.inputs["Roughness"].default_value=rough
    if emit is not None:
        b.inputs["Emission Color"].default_value=(*emit, 1)
        b.inputs["Emission Strength"].default_value=strength
    return m

brass=principled("AxiomBrass", (0.38, 0.28, 0.12), 0.88, 0.40)
brass_dark=principled("AxiomBrassDark", (0.28, 0.21, 0.10), 0.85, 0.42)
c_dark=principled("AxiomCrystalDark", (0.0, 0.14, 0.34), 0.0, 0.62, (0.0, 0.06, 0.16), 0.15)
c_mid=principled("AxiomCrystalMid", (0.02, 0.30, 0.58), 0.0, 0.58, (0.0, 0.12, 0.30), 0.18)
c_hi=principled("AxiomCrystalHi", (0.08, 0.46, 0.74), 0.0, 0.55, (0.0, 0.18, 0.40), 0.2)
c_edge=principled("AxiomCrystalEdge", (0.55, 0.9, 1.0), 0.0, 0.2, (0.45, 0.9, 1.0), 1.3)
glow=principled("AxiomWellGlow", (0.04, 0.42, 0.68), 0.0, 0.25, (0.02, 0.5, 0.85), 0.9)

def torus(name, major, minor, loc, rot, mat, maj_seg=72, min_seg=14):
    bpy.ops.mesh.primitive_torus_add(major_radius=major, minor_radius=minor, major_segments=maj_seg, minor_segments=min_seg, location=loc, rotation=rot)
    ob=bpy.context.active_object
    ob.name=name
    for p in ob.data.polygons:
        p.use_smooth=True
    ob.data.materials.append(mat)
    return ob

hz=0.676
torus("gimbal_h", 0.172, 0.0088, (CX, CY, hz), (0,0,0), brass)
# vertical arch in YZ plane
torus("gimbal_v", 0.168, 0.0076, (CX, CY, hz), (0, math.radians(90), 0), brass)

def cyl(name, radius, depth, loc, rot, mat, verts=28):
    bpy.ops.mesh.primitive_cylinder_add(vertices=verts, radius=radius, depth=depth, location=loc, rotation=rot)
    ob=bpy.context.active_object
    ob.name=name
    for p in ob.data.polygons:
        p.use_smooth=True
    ob.data.materials.append(mat)
    bev=ob.modifiers.new("b","BEVEL")
    bev.width=0.002
    bev.segments=2
    bpy.ops.object.modifier_apply(modifier=bev.name)
    return ob

R=0.172
# pivot discs: larger radius, short depth, axis radial
for sy in (1,-1):
    cyl(f"boss_y{sy}", 0.026, 0.018, (CX, CY+sy*(R+0.002), hz), (math.radians(90),0,0), brass)
    # darker center pin
    cyl(f"pin_y{sy}", 0.010, 0.022, (CX, CY+sy*(R+0.004), hz), (math.radians(90),0,0), brass_dark, 16)
for sx in (1,-1):
    cyl(f"boss_x{sx}", 0.020, 0.016, (CX+sx*(R+0.002), CY, hz), (0, math.radians(90), 0), brass)
    cyl(f"pin_x{sx}", 0.008, 0.020, (CX+sx*(R+0.004), CY, hz), (0, math.radians(90), 0), brass_dark, 16)

def octa():
    cx, cy = CX, CY
    ztop, zbot, zeq = 0.805, 0.575, 0.688
    rx, ry = 0.108, 0.116
    verts=[
        (cx, cy, ztop),
        (cx, cy, zbot),
        (cx+rx, cy, zeq),
        (cx-rx, cy, zeq),
        (cx, cy+ry, zeq),
        (cx, cy-ry, zeq),
    ]
    faces=[
        (0,2,4),(0,4,3),(0,3,5),(0,5,2),
        (1,4,2),(1,3,4),(1,5,3),(1,2,5),
    ]
    me=bpy.data.meshes.new("crystal")
    me.from_pydata(verts, [], faces)
    me.update()
    ob=bpy.data.objects.new("crystal", me)
    bpy.context.scene.collection.objects.link(ob)
    for m in (c_dark, c_mid, c_hi):
        me.materials.append(m)
    az=math.radians(119.87)
    view=Vector((math.sin(az), -math.cos(az), 0.45)).normalized()
    for p in me.polygons:
        p.use_smooth=False
        nd=p.normal.normalized().dot(view)
        if nd>0.55:
            p.material_index=2
        elif nd>0.12:
            p.material_index=1
        else:
            p.material_index=0
    # edge highlights
    edges=set()
    for f in faces:
        for i in range(3):
            a,b=f[i], f[(i+1)%3]
            edges.add(tuple(sorted((a,b))))
    for i,(a,b) in enumerate(sorted(edges)):
        p1=Vector(verts[a]); p2=Vector(verts[b])
        d=p2-p1
        mid=(p1+p2)/2
        bpy.ops.mesh.primitive_cylinder_add(vertices=6, radius=0.0024, depth=d.length, location=mid)
        eo=bpy.context.active_object
        eo.name=f"cedge_{i}"
        eo.rotation_mode='QUATERNION'
        eo.rotation_quaternion=d.to_track_quat('Z','Y')
        eo.data.materials.append(c_edge)
    return ob

octa()

for i,(rad,zz,tube) in enumerate([(0.036,0.608,0.0026),(0.058,0.600,0.0024),(0.080,0.593,0.0022)]):
    torus(f"well_ring_{i}", rad, tube, (CX, CY, zz), (0,0,0), glow, 48, 8)

root=bpy.data.objects.get("axiom_fabricator")
for ob in list(bpy.context.scene.objects):
    if ob.type=='MESH' and ob.parent is None:
        ob.parent=root


alb_path = TEX + "/albedo_p11.png"
em_path = TEX + "/emissive_p11.png"
new_alb = bpy.data.images.load(alb_path)
new_em = bpy.data.images.load(em_path)
new_alb.colorspace_settings.name = "sRGB"
new_em.colorspace_settings.name = "sRGB"
mat = obj.data.materials[0]
for n in mat.node_tree.nodes:
    if n.type == "TEX_IMAGE" and n.image:
        nm = n.image.name
        if nm.startswith("albedo") or nm.startswith("alb_"):
            n.image = new_alb
        elif nm.startswith("emissive") or nm.startswith("em_"):
            n.image = new_em

root = bpy.data.objects.get("axiom_fabricator")
if root is None:
    root = bpy.data.objects.new("axiom_fabricator", None)
    bpy.context.scene.collection.objects.link(root)
for ob in list(bpy.context.scene.objects):
    if ob != root and ob.parent is None:
        ob.parent = root

bpy.ops.export_scene.gltf(
    filepath=TMP,
    export_format="GLB",
    export_yup=True,
    export_image_format="JPEG",
    export_jpeg_quality=95,
    export_materials="EXPORT",
    export_normals=True,
)

repl_by_prefix = {
    "albedo": alb_path,
    "alb_": alb_path,
    "emissive": em_path,
    "em_": em_path,
    "mr_": TEX + "/mr_p7.png",
}
b = open(TMP, "rb").read()
off = 12
chunks = []
while off < len(b):
    clen, ctype = struct.unpack_from("<II", b, off)
    chunks.append((ctype, bytearray(b[off + 8:off + 8 + clen])))
    off += 8 + clen
js = json.loads(chunks[0][1])
binn = bytes(chunks[1][1])
replace_bv = {}
for im in js.get("images", []):
    name = im.get("name", "")
    path = None
    for pref, pth in repl_by_prefix.items():
        if name.startswith(pref):
            path = pth
            break
    if path is None:
        continue
    img = Image.open(path).convert("RGB")
    buf = BytesIO()
    img.save(buf, format="JPEG", quality=95, subsampling=0, optimize=True)
    replace_bv[im["bufferView"]] = buf.getvalue()
    im["mimeType"] = "image/jpeg"

bvs = js["bufferViews"]
order = sorted(range(len(bvs)), key=lambda i: bvs[i].get("byteOffset", 0))
newbin = bytearray()
for i in order:
    bv = bvs[i]
    start = bv.get("byteOffset", 0)
    data = replace_bv.get(i, binn[start:start + bv["byteLength"]])
    while len(newbin) % 4:
        newbin.append(0)
    bv["byteOffset"] = len(newbin)
    bv["byteLength"] = len(data)
    newbin.extend(data)
while len(newbin) % 4:
    newbin.append(0)
js["buffers"][0]["byteLength"] = len(newbin)
jsb = json.dumps(js, separators=(",", ":")).encode()
while len(jsb) % 4:
    jsb += b" "

def chunk(typ, data):
    return struct.pack("<II", len(data), typ) + data

packed = chunk(0x4E4F534A, jsb) + chunk(0x004E4942, bytes(newbin))
outb = struct.pack("<III", 0x46546C67, 2, 12 + len(packed)) + packed
open(OUT, "wb").write(outb)
print("WROTE", OUT, len(outb))
