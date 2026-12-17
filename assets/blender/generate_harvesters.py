import math
import os
import bpy
import bmesh
from mathutils import Euler, Vector

OUT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "models"))
os.makedirs(OUT_DIR, exist_ok=True)


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def make_mat(name, base_color, metallic=0.35, roughness=0.45, emission=None, emission_strength=0.0):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*base_color, 1.0)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    if emission is not None and emission_strength > 0.0:
        bsdf.inputs["Emission Color"].default_value = (*emission, 1.0)
        bsdf.inputs["Emission Strength"].default_value = emission_strength
    return mat


def add_mesh(name, bm, loc=(0, 0, 0), rot=(0, 0, 0), mat=None, smooth=False, parent=None):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    if smooth:
        mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))
    obj = bpy.data.objects.new(name, mesh)
    obj.location = loc
    obj.rotation_euler = Euler(rot, "XYZ")
    if mat:
        obj.data.materials.append(mat)
    bpy.context.collection.objects.link(obj)
    if parent:
        obj.parent = parent
    return obj


def box_bm(size, bevel=0.0):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=size, verts=bm.verts)
    if bevel > 0.0:
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel, segments=2, affect="EDGES", clamp_overlap=True)
    return bm


def cyl_bm(r1, r2, depth, segs=12):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=segs, radius1=r1, radius2=r2, depth=depth)
    return bm


def sphere_bm(r, scale=(1, 1, 1), segs=16, rings=10):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=segs, v_segments=rings, radius=r)
    bmesh.ops.scale(bm, vec=scale, verts=bm.verts)
    return bm


def export_glb(filename):
    path = os.path.join(OUT_DIR, filename)
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.export_scene.gltf(
        filepath=path,
        export_format="GLB",
        use_selection=True,
        export_yup=True,
        export_apply=False,
    )
    print(f"Exported {path} ({os.path.getsize(path)} bytes)")


def build_vanguard_scavenger():
    """Heavy industrial Vanguard coalition utility mining rig (+X forward)."""
    clear_scene()
    m_armor = make_mat("VangArmor", (0.28, 0.34, 0.42), metallic=0.68, roughness=0.38)
    m_dark = make_mat("VangChassis", (0.09, 0.11, 0.14), metallic=0.72, roughness=0.48)
    m_gold = make_mat("VangHazard", (0.88, 0.56, 0.14), metallic=0.55, roughness=0.36)
    m_glass = make_mat("VangCabGlass", (0.14, 0.72, 0.96), metallic=0.2, roughness=0.15, emission=(0.18, 0.78, 1.0), emission_strength=1.4)
    m_amber = make_mat("VangBeacon", (1.0, 0.65, 0.15), metallic=0.1, roughness=0.2, emission=(1.0, 0.62, 0.12), emission_strength=2.2)

    chassis = add_mesh("Chassis", box_bm((0.92, 0.62, 0.28), bevel=0.04), (0, 0, 0.24), mat=m_dark)
    # 4 heavy rugged tires / track pods
    for sx in (-0.30, 0.28):
        for sy in (-0.34, 0.34):
            add_mesh(f"WheelPod_{sx}_{sy}", cyl_bm(0.16, 0.16, 0.14, 14), (sx, sy, 0.16), rot=(math.pi / 2, 0, 0), mat=m_dark, smooth=True, parent=chassis)
            add_mesh(f"Hub_{sx}_{sy}", cyl_bm(0.08, 0.08, 0.16, 8), (sx, sy, 0.16), rot=(math.pi / 2, 0, 0), mat=m_gold, parent=chassis)

    # Armored front cab & canopy
    add_mesh("CabHull", box_bm((0.46, 0.52, 0.32), bevel=0.05), (0.18, 0, 0.50), rot=(0, 0.14, 0), mat=m_armor)
    add_mesh("CabVisor", box_bm((0.20, 0.42, 0.16), bevel=0.03), (0.36, 0, 0.54), rot=(0, 0.26, 0), mat=m_glass)
    add_mesh("RollCageRoof", box_bm((0.38, 0.56, 0.06), bevel=0.02), (0.14, 0, 0.69), mat=m_gold)
    add_mesh("BeaconL", sphere_bm(0.045), (0.04, -0.20, 0.74), mat=m_amber, smooth=True)
    add_mesh("BeaconR", sphere_bm(0.045), (0.04, 0.20, 0.74), mat=m_amber, smooth=True)

    # Rear cargo hopper bed (for carrying extracted minerals)
    add_mesh("HopperBase", box_bm((0.42, 0.56, 0.18), bevel=0.03), (-0.28, 0, 0.44), mat=m_dark)
    add_mesh("HopperSideL", box_bm((0.44, 0.06, 0.22), bevel=0.02), (-0.28, -0.27, 0.55), mat=m_gold)
    add_mesh("HopperSideR", box_bm((0.44, 0.06, 0.22), bevel=0.02), (-0.28, 0.27, 0.55), mat=m_gold)
    add_mesh("HopperTail", box_bm((0.06, 0.54, 0.22), bevel=0.02), (-0.49, 0, 0.55), mat=m_armor)

    # Front articulated plasma-cutter drill arm (named 'Weapon' for recoil anim!)
    weapon_parent = add_mesh("Weapon", box_bm((0.30, 0.18, 0.14), bevel=0.03), (0.48, 0, 0.34), mat=m_gold)
    add_mesh("DrillCone", cyl_bm(0.11, 0.02, 0.34, 12), (0.24, 0, 0.0), rot=(0, math.pi / 2, 0), mat=m_armor, smooth=True, parent=weapon_parent)
    add_mesh("PlasmaTip", sphere_bm(0.055), (0.40, 0, 0.0), mat=m_glass, smooth=True, parent=weapon_parent)

    export_glb("vanguard_scavenger.glb")


def build_axiom_fabricator():
    """Sleek obsidian-and-gold hovering Axiom siphon deployer drone (+X forward)."""
    clear_scene()
    m_obs = make_mat("AxiomObsidian", (0.06, 0.07, 0.10), metallic=0.82, roughness=0.22)
    m_gold = make_mat("AxiomGold", (0.85, 0.66, 0.22), metallic=0.88, roughness=0.26)
    m_cyan = make_mat("AxiomCore", (0.18, 0.92, 1.0), metallic=0.1, roughness=0.1, emission=(0.20, 0.94, 1.0), emission_strength=3.0)

    # Sleek tapered obsidian hover hull
    hull = add_mesh("Hull", box_bm((0.84, 0.44, 0.22), bevel=0.06), (0, 0, 0.36), mat=m_obs)
    add_mesh("ForwardProw", cyl_bm(0.20, 0.04, 0.36, 6), (0.48, 0, 0.36), rot=(0, math.pi / 2, 0), mat=m_gold)

    # Outrigger siphon emitter wings (3 prongs)
    for sy in (-1, 1):
        add_mesh(f"WingArm_{sy}", box_bm((0.48, 0.16, 0.08), bevel=0.02), (-0.05, sy * 0.34, 0.34), rot=(0, 0, sy * -0.25), mat=m_obs, parent=None)
        add_mesh(f"WingTip_{sy}", box_bm((0.26, 0.07, 0.06), bevel=0.015), (0.22, sy * 0.44, 0.34), mat=m_gold)
        add_mesh(f"WingNode_{sy}", sphere_bm(0.05), (0.36, sy * 0.45, 0.34), mat=m_cyan, smooth=True)

    # Rotating cyan core & gyroscope ring ('Core' and 'Ring' animated in renderer!)
    add_mesh("Core", cyl_bm(0.11, 0.11, 0.26, 8), (0.04, 0, 0.48), mat=m_cyan, smooth=True)
    ring_bm = bmesh.new()
    bmesh.ops.create_circle(ring_bm, cap_ends=False, radius=0.28, segments=20)
    # Build solid torus-like octagonal ring from small segments
    ring_solid = bmesh.new()
    segs = 18
    for k in range(segs):
        a0 = (k / segs) * math.pi * 2.0
        a1 = ((k + 1) / segs) * math.pi * 2.0
        mx = math.cos(0.5 * (a0 + a1)) * 0.26
        my = math.sin(0.5 * (a0 + a1)) * 0.26
        seg_l = 2.0 * 0.26 * math.sin(math.pi / segs) * 1.08
        ret = bmesh.ops.create_cube(ring_solid, size=1.0)
        for v in ret["verts"]:
            v.co.x *= 0.04
            v.co.y *= seg_l
            v.co.z *= 0.04
            rot_z = Euler((0, 0, 0.5 * (a0 + a1)), "XYZ").to_matrix()
            v.co = rot_z @ v.co + Vector((mx, my, 0))
    add_mesh("Ring", ring_solid, (0.04, 0, 0.52), mat=m_gold)
    hull  # silence unused lint


    export_glb("axiom_fabricator.glb")


def build_xenovir_forager():
    """Sculpted 6-legged Xenovir bio-harvester with mandibles and bioluminescent abdomen (+X forward)."""
    clear_scene()
    m_chitin = make_mat("XenoChitin", (0.20, 0.08, 0.30), metallic=0.18, roughness=0.38)
    m_plate = make_mat("XenoPlate", (0.34, 0.14, 0.48), metallic=0.24, roughness=0.32)
    m_sac = make_mat("XenoGlowSac", (0.14, 0.96, 0.78), metallic=0.05, roughness=0.22, emission=(0.14, 0.96, 0.78), emission_strength=2.2)

    # Thorax + armored head carapace
    add_mesh("Body", sphere_bm(0.24, scale=(1.35, 0.95, 0.72)), (0.06, 0, 0.28), mat=m_chitin, smooth=True)
    add_mesh("HeadCrest", sphere_bm(0.18, scale=(1.2, 0.85, 0.65)), (0.34, 0, 0.30), mat=m_plate, smooth=True)

    # Dorsal chitin plates
    for idx, xo in enumerate((-0.02, 0.12, 0.26)):
        add_mesh(f"DorsalPlate_{idx}", sphere_bm(0.12 - idx * 0.015, scale=(1.1, 1.0, 0.45)), (xo, 0, 0.42 - idx * 0.02), rot=(0, -0.25, 0), mat=m_plate, smooth=True)

    # Bioluminescent nutrient abdomen ('Sac' pulses in renderer!)
    add_mesh("Sac", sphere_bm(0.26, scale=(1.42, 0.98, 0.88)), (-0.34, 0, 0.34), rot=(0, -0.18, 0), mat=m_sac, smooth=True)

    # Twin articulated harvesting mandibles ('ClawL' / 'ClawR' slash in renderer!)
    for name, sy in [("ClawL", -1), ("ClawR", 1)]:
        claw = add_mesh(name, box_bm((0.28, 0.06, 0.07), bevel=0.02), (0.44, sy * 0.14, 0.24), rot=(0, 0, sy * -0.30), mat=m_plate)
        add_mesh(f"{name}_Tip", cyl_bm(0.035, 0.008, 0.20, 8), (0.16, sy * 0.05, 0.0), rot=(0, math.pi / 2, sy * 0.55), mat=m_sac, parent=claw)

    # 6 articulated chitin legs touching ground z=0
    for leg_i, lx in enumerate((-0.14, 0.06, 0.24)):
        for sy in (-1, 1):
            add_mesh(f"LegUpper_{leg_i}_{sy}", cyl_bm(0.035, 0.025, 0.24, 6), (lx, sy * 0.24, 0.26), rot=(sy * 0.95, 0, 0), mat=m_chitin)
            add_mesh(f"LegLower_{leg_i}_{sy}", cyl_bm(0.024, 0.012, 0.26, 6), (lx + 0.02, sy * 0.38, 0.12), rot=(sy * -0.35, 0, 0), mat=m_plate)

    export_glb("xenovir_forager.glb")


if __name__ == "__main__":
    build_vanguard_scavenger()
    build_axiom_fabricator()
    build_xenovir_forager()
