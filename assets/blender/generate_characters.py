import os
import math
import bpy
import bmesh
from mathutils import Euler

OUT_DIR = r"D:\Development\StarSim\assets\models"
os.makedirs(OUT_DIR, exist_ok=True)


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def make_mat(name, base_color, metallic=0.3, roughness=0.45, emission=None, emission_strength=0.0, alpha=1.0):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*base_color, 1.0)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    if emission is not None and emission_strength > 0.0:
        bsdf.inputs["Emission Color"].default_value = (*emission, 1.0)
        bsdf.inputs["Emission Strength"].default_value = emission_strength
    if alpha < 1.0:
        bsdf.inputs["Alpha"].default_value = alpha
        mat.blend_method = "BLEND" if hasattr(mat, "blend_method") else "OPAQUE"
    return mat


def add_bevel(obj, width=0.022, segments=2):
    mod = obj.modifiers.new(name="Bevel", type="BEVEL")
    mod.width = width
    mod.segments = segments
    mod.limit_method = "ANGLE"


def smooth_mesh(mesh):
    if len(mesh.polygons) > 0:
        mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))


def create_box(name, size, loc, rot=(0, 0, 0), mat=None, parent=None, bevel=0.02):
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=size, verts=bm.verts)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    obj.location = loc
    obj.rotation_euler = Euler(rot, "XYZ")
    if mat:
        obj.data.materials.append(mat)
    bpy.context.collection.objects.link(obj)
    if parent:
        obj.parent = parent
    if bevel > 0:
        add_bevel(obj, width=bevel, segments=2)
    return obj


def create_cyl(name, r_top, r_bot, depth, verts, loc, rot=(0, 0, 0), mat=None, parent=None, bevel=0.012, smooth=True):
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cone(
        bm, cap_ends=True, cap_tris=False, segments=verts, radius1=r_bot, radius2=r_top, depth=depth
    )
    bm.to_mesh(mesh)
    bm.free()
    if smooth:
        smooth_mesh(mesh)
    obj = bpy.data.objects.new(name, mesh)
    obj.location = loc
    obj.rotation_euler = Euler(rot, "XYZ")
    if mat:
        obj.data.materials.append(mat)
    bpy.context.collection.objects.link(obj)
    if parent:
        obj.parent = parent
    if bevel > 0:
        add_bevel(obj, width=bevel, segments=1)
    return obj


def create_sphere(name, radius, scale, loc, rot=(0, 0, 0), mat=None, parent=None, segs=16, rings=12, smooth=True):
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=segs, v_segments=rings, radius=radius)
    bmesh.ops.scale(bm, vec=scale, verts=bm.verts)
    bm.to_mesh(mesh)
    bm.free()
    if smooth:
        smooth_mesh(mesh)
    obj = bpy.data.objects.new(name, mesh)
    obj.location = loc
    obj.rotation_euler = Euler(rot, "XYZ")
    if mat:
        obj.data.materials.append(mat)
    bpy.context.collection.objects.link(obj)
    if parent:
        obj.parent = parent
    return obj


def create_icosphere(name, radius, scale, loc, rot=(0, 0, 0), mat=None, parent=None, subdiv=1):
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=subdiv, radius=radius)
    bmesh.ops.scale(bm, vec=scale, verts=bm.verts)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    obj.location = loc
    obj.rotation_euler = Euler(rot, "XYZ")
    if mat:
        obj.data.materials.append(mat)
    bpy.context.collection.objects.link(obj)
    if parent:
        obj.parent = parent
    return obj


def create_torus(name, major_r, minor_r, segs_maj, segs_min, loc, rot=(0, 0, 0), mat=None, parent=None):
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    for i in range(segs_maj):
        theta = (2.0 * math.pi * i) / segs_maj
        for j in range(segs_min):
            phi = (2.0 * math.pi * j) / segs_min
            r = major_r + math.cos(phi) * minor_r
            bm.verts.new((math.cos(theta) * r, math.sin(theta) * r, math.sin(phi) * minor_r))
    bm.verts.ensure_lookup_table()
    for i in range(segs_maj):
        ni = (i + 1) % segs_maj
        for j in range(segs_min):
            nj = (j + 1) % segs_min
            bm.faces.new((
                bm.verts[i * segs_min + j],
                bm.verts[ni * segs_min + j],
                bm.verts[ni * segs_min + nj],
                bm.verts[i * segs_min + nj],
            ))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()
    smooth_mesh(mesh)
    obj = bpy.data.objects.new(name, mesh)
    obj.location = loc
    obj.rotation_euler = Euler(rot, "XYZ")
    if mat:
        obj.data.materials.append(mat)
    bpy.context.collection.objects.link(obj)
    if parent:
        obj.parent = parent
    return obj


def export_glb(filename):
    path = os.path.join(OUT_DIR, filename)
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.export_scene.gltf(
        filepath=path,
        export_format="GLB",
        use_selection=True,
        export_yup=True,
        export_apply=True,
    )
    print(f"Exported {path} ({os.path.getsize(path)} bytes)")


# ==============================================================================
# 1. VANGUARD COALITION (Chipped Ceramic White / Gunmetal / Cobalt / Amber Visor)
# ==============================================================================
def vanguard_mats():
    return {
        "ceramic": make_mat("VanCeramic", (0.76, 0.81, 0.88), metallic=0.28, roughness=0.34),
        "steel": make_mat("VanSteel", (0.16, 0.20, 0.26), metallic=0.84, roughness=0.36),
        "cobalt": make_mat("VanCobalt", (0.12, 0.44, 0.96), metallic=0.45, roughness=0.32),
        "visor": make_mat("VanVisor", (0.98, 0.62, 0.10), metallic=0.1, roughness=0.15, emission=(1.0, 0.58, 0.08), emission_strength=1.65),
        "cyan": make_mat("VanCyan", (0.08, 0.78, 1.0), metallic=0.1, roughness=0.15, emission=(0.08, 0.82, 1.0), emission_strength=1.55),
        "shield": make_mat("VanShield", (0.14, 0.72, 1.0), metallic=0.0, roughness=0.12, emission=(0.14, 0.72, 1.0), emission_strength=1.1, alpha=0.52),
    }


def build_vanguard_ranger():
    clear_scene()
    m = vanguard_mats()
    root = bpy.data.objects.new("Root", None)
    bpy.context.collection.objects.link(root)

    # Segmented Exo Legs + Knee Pads + Heavy Boots
    for name, sy in [("LegL", 0.12), ("LegR", -0.12)]:
        leg = bpy.data.objects.new(name, None)
        leg.location = (0.0, sy, 0.42)
        bpy.context.collection.objects.link(leg)
        leg.parent = root
        create_box(f"{name}_Thigh", (0.16, 0.14, 0.22), (0, 0, -0.09), mat=m["steel"], parent=leg, bevel=0.015)
        create_box(f"{name}_ThighPlate", (0.10, 0.15, 0.16), (0.05, 0, -0.09), mat=m["ceramic"], parent=leg, bevel=0.015)
        create_box(f"{name}_Knee", (0.12, 0.12, 0.09), (0.08, 0, -0.20), mat=m["cobalt"], parent=leg, bevel=0.012)
        create_box(f"{name}_Shin", (0.17, 0.15, 0.18), (0.01, 0, -0.31), mat=m["ceramic"], parent=leg, bevel=0.018)
        create_box(f"{name}_Boot", (0.25, 0.17, 0.10), (0.04, 0, -0.39), mat=m["steel"], parent=leg, bevel=0.016)

    # Utility Belt + Layered Exo Torso + Jump-Pack Turbines
    create_box("Belt", (0.30, 0.36, 0.09), (0, 0, 0.46), mat=m["steel"], parent=root, bevel=0.012)
    create_box("Torso", (0.34, 0.38, 0.36), (0, 0, 0.64), rot=(0, 0.10, 0), mat=m["ceramic"], parent=root, bevel=0.03)
    create_box("ChestRig", (0.20, 0.30, 0.24), (0.13, 0, 0.67), rot=(0, -0.20, 0), mat=m["cobalt"], parent=root, bevel=0.02)
    create_box("ChestCore", (0.06, 0.09, 0.08), (0.22, 0, 0.68), mat=m["cyan"], parent=root, bevel=0.005)
    create_box("Collar", (0.24, 0.32, 0.10), (-0.01, 0, 0.83), mat=m["steel"], parent=root, bevel=0.015)

    create_box("Jetpack", (0.18, 0.30, 0.32), (-0.22, 0, 0.66), mat=m["steel"], parent=root, bevel=0.022)
    for sy in (0.15, -0.15):
        create_cyl("Turbine", 0.075, 0.09, 0.22, 10, (-0.23, sy, 0.72), rot=(0, -0.35, 0), mat=m["ceramic"], parent=root, bevel=0.01)
        create_cyl("Nozzle", 0.045, 0.065, 0.08, 10, (-0.30, sy, 0.59), rot=(0, -0.35, 0), mat=m["cyan"], parent=root, bevel=0)

    # Layered Pauldrons
    for sy in (0.25, -0.25):
        create_sphere("Pauldron", 0.15, (1.15, 0.92, 0.92), (0, sy, 0.76), mat=m["ceramic"], parent=root)
        create_box("ShoulderStripe", (0.16, 0.08, 0.045), (0, sy * 1.06, 0.86), mat=m["cobalt"], parent=root, bevel=0.008)

    # Sculpted Helmet + Wraparound Amber Visor
    create_sphere("Helmet", 0.155, (1.15, 0.95, 1.0), (0.04, 0, 0.95), mat=m["ceramic"], parent=root)
    create_box("HelmetCrest", (0.18, 0.06, 0.06), (0.02, 0, 1.09), mat=m["cobalt"], parent=root, bevel=0.01)
    create_box("Visor", (0.12, 0.19, 0.075), (0.14, 0, 0.96), mat=m["visor"], parent=root, bevel=0.01)

    # Detailed Twin-Rail Carbine + Scope + Magazine
    wpn = bpy.data.objects.new("Weapon", None)
    wpn.location = (0.24, -0.14, 0.60)
    bpy.context.collection.objects.link(wpn)
    wpn.parent = root
    create_box("RifleBody", (0.58, 0.09, 0.14), (0.22, 0, 0), mat=m["steel"], parent=wpn, bevel=0.015)
    create_box("RifleShroud", (0.34, 0.11, 0.08), (0.24, 0, 0.05), mat=m["ceramic"], parent=wpn, bevel=0.01)
    create_box("RifleScope", (0.16, 0.05, 0.05), (0.16, 0, 0.10), mat=m["steel"], parent=wpn, bevel=0.008)
    create_box("RifleMag", (0.09, 0.06, 0.14), (0.18, 0, -0.10), rot=(0, 0.15, 0), mat=m["steel"], parent=wpn, bevel=0.008)
    create_box("RailStrip", (0.42, 0.04, 0.035), (0.30, 0, 0.06), mat=m["cyan"], parent=wpn, bevel=0.004)

    export_glb("vanguard_ranger.glb")


def build_vanguard_aegis():
    clear_scene()
    m = vanguard_mats()
    root = bpy.data.objects.new("Root", None)
    bpy.context.collection.objects.link(root)

    for name, sy in [("LegL", 0.18), ("LegR", -0.18)]:
        leg = bpy.data.objects.new(name, None)
        leg.location = (0.0, sy, 0.44)
        bpy.context.collection.objects.link(leg)
        leg.parent = root
        create_box(f"{name}_Thigh", (0.24, 0.20, 0.24), (0, 0, -0.10), mat=m["steel"], parent=leg, bevel=0.02)
        create_box(f"{name}_Shin", (0.28, 0.22, 0.24), (0.02, 0, -0.30), mat=m["ceramic"], parent=leg, bevel=0.025)
        create_box(f"{name}_Boot", (0.34, 0.24, 0.10), (0.04, 0, -0.40), mat=m["steel"], parent=leg, bevel=0.02)

    # Bulky Riot-Exo Torso + Heavy Shoulder Collar
    create_box("Chassis", (0.48, 0.54, 0.48), (-0.02, 0, 0.72), mat=m["ceramic"], parent=root, bevel=0.04)
    create_box("ChestArmor", (0.24, 0.42, 0.30), (0.16, 0, 0.74), mat=m["steel"], parent=root, bevel=0.03)
    create_box("Collar", (0.36, 0.66, 0.22), (0, 0, 0.96), mat=m["cobalt"], parent=root, bevel=0.03)
    for sy in (0.32, -0.32):
        create_sphere("Pauldron", 0.20, (1.1, 0.9, 0.95), (0, sy, 0.88), mat=m["ceramic"], parent=root)

    create_box("Reactor", (0.24, 0.40, 0.44), (-0.30, 0, 0.76), mat=m["steel"], parent=root, bevel=0.02)
    create_cyl("ReactorCore", 0.09, 0.09, 0.12, 8, (-0.41, 0, 0.76), rot=(0, math.pi / 2, 0), mat=m["cyan"], parent=root, bevel=0)

    create_box("Helmet", (0.22, 0.22, 0.20), (0.08, 0, 1.05), mat=m["ceramic"], parent=root, bevel=0.025)
    create_box("Visor", (0.10, 0.18, 0.055), (0.18, 0, 1.06), mat=m["cyan"], parent=root, bevel=0.005)

    # Massive Angled Hexagonal Hard-Light Tower Shield
    sh = bpy.data.objects.new("Shield", None)
    sh.location = (0.46, 0.20, 0.64)
    bpy.context.collection.objects.link(sh)
    sh.parent = root
    create_box("ShieldFrame", (0.12, 0.46, 0.98), (0, 0, 0), rot=(0, -0.08, -0.24), mat=m["steel"], parent=sh, bevel=0.025)
    create_box("ShieldRimTop", (0.14, 0.36, 0.16), (0, 0, 0.46), rot=(0, -0.08, -0.24), mat=m["ceramic"], parent=sh, bevel=0.02)
    create_box("ShieldPane", (0.05, 0.56, 0.88), (0.05, 0, 0), rot=(0, -0.08, -0.24), mat=m["shield"], parent=sh, bevel=0.01)

    # Drum-Mag Heavy Scattergun
    wpn = bpy.data.objects.new("Weapon", None)
    wpn.location = (0.28, -0.32, 0.64)
    bpy.context.collection.objects.link(wpn)
    wpn.parent = root
    create_box("Scattergun", (0.58, 0.13, 0.16), (0.20, 0, 0), mat=m["steel"], parent=wpn, bevel=0.018)
    create_cyl("DrumMag", 0.09, 0.09, 0.12, 10, (0.16, 0, -0.10), rot=(math.pi / 2, 0, 0), mat=m["steel"], parent=wpn, bevel=0.01)

    export_glb("vanguard_aegis.glb")


def build_vanguard_valkyrie():
    clear_scene()
    m = vanguard_mats()
    root = bpy.data.objects.new("Root", None)
    bpy.context.collection.objects.link(root)

    # Tall Reverse-Joint Bipedal Mech Legs with Hydraulic Struts
    for name, sy in [("LegL", 0.36), ("LegR", -0.36)]:
        leg = bpy.data.objects.new(name, None)
        leg.location = (0.0, sy, 0.88)
        bpy.context.collection.objects.link(leg)
        leg.parent = root
        create_box(f"{name}_Hip", (0.28, 0.22, 0.24), (0, 0, -0.06), mat=m["steel"], parent=leg, bevel=0.02)
        create_box(f"{name}_Upper", (0.26, 0.20, 0.44), (-0.06, 0, -0.26), rot=(0, -0.36, 0), mat=m["ceramic"], parent=leg, bevel=0.02)
        create_cyl(f"{name}_Piston", 0.04, 0.04, 0.38, 8, (-0.16, 0, -0.32), rot=(0, -0.2, 0), mat=m["steel"], parent=leg, bevel=0)
        create_box(f"{name}_Lower", (0.22, 0.18, 0.48), (0.05, 0, -0.58), rot=(0, 0.30, 0), mat=m["ceramic"], parent=leg, bevel=0.02)
        create_box(f"{name}_Foot", (0.44, 0.28, 0.14), (0.08, 0, -0.80), mat=m["steel"], parent=leg, bevel=0.02)

    create_cyl("Waist", 0.28, 0.34, 0.24, 10, (0, 0, 0.92), mat=m["steel"], parent=root, bevel=0.02)

    turret = bpy.data.objects.new("Turret", None)
    turret.location = (0, 0, 1.24)
    bpy.context.collection.objects.link(turret)
    turret.parent = root

    create_box("Cockpit", (0.96, 0.72, 0.48), (0.04, 0, 0), rot=(0, 0.08, 0), mat=m["ceramic"], parent=turret, bevel=0.045)
    create_box("CockpitNose", (0.36, 0.56, 0.30), (0.46, 0, -0.04), rot=(0, 0.28, 0), mat=m["ceramic"], parent=turret, bevel=0.035)
    create_box("CockpitTop", (0.66, 0.54, 0.18), (-0.06, 0, 0.28), mat=m["steel"], parent=turret, bevel=0.03)
    create_box("CockpitVisor", (0.14, 0.40, 0.08), (0.50, 0, 0.04), mat=m["visor"], parent=turret, bevel=0.008)

    # Articulated Mech Arms + Twin Swept Dorsal Wing-Fins
    for sy in (0.46, -0.46):
        create_box("ArmUpper", (0.22, 0.18, 0.34), (0.04, sy, -0.12), mat=m["ceramic"], parent=turret, bevel=0.02)
        create_box("ArmLower", (0.28, 0.16, 0.18), (0.16, sy, -0.32), mat=m["steel"], parent=turret, bevel=0.02)
    for sy in (0.28, -0.28):
        create_box("Fin", (0.58, 0.06, 0.38), (-0.28, sy, 0.40), rot=(0, -0.38, 0), mat=m["cobalt"], parent=turret, bevel=0.01)

    # Twin Shoulder Rail-Accelerator Cannons (Weapon group for crisp recoil!)
    wpn = bpy.data.objects.new("Weapon", None)
    wpn.location = (0.35, 0, 0.16)
    bpy.context.collection.objects.link(wpn)
    wpn.parent = turret
    for sy in (0.44, -0.44):
        create_box("RailPod", (0.68, 0.22, 0.24), (-0.14, sy, 0), mat=m["steel"], parent=wpn, bevel=0.025)
        create_box("RailBarrelTop", (1.20, 0.09, 0.08), (0.58, sy, 0.06), mat=m["ceramic"], parent=wpn, bevel=0.01)
        create_box("RailBarrelBot", (1.20, 0.09, 0.08), (0.58, sy, -0.06), mat=m["steel"], parent=wpn, bevel=0.01)
        create_box("RailCoil", (0.96, 0.05, 0.04), (0.58, sy, 0), mat=m["cyan"], parent=wpn, bevel=0.004)

    export_glb("vanguard_valkyrie.glb")


# ==============================================================================
# 2. THE AXIOM COLLECTIVE (Obsidian / Chrome / Gold / Cyan Energy)
# ==============================================================================
def axiom_mats():
    return {
        "obsidian": make_mat("AxObsidian", (0.09, 0.11, 0.16), metallic=0.72, roughness=0.24),
        "chrome": make_mat("AxChrome", (0.74, 0.80, 0.88), metallic=0.94, roughness=0.16),
        "gold": make_mat("AxGold", (0.88, 0.68, 0.24), metallic=0.90, roughness=0.22),
        "cyan": make_mat("AxCyan", (0.08, 0.84, 1.0), metallic=0.1, roughness=0.12, emission=(0.08, 0.88, 1.0), emission_strength=1.75),
        "amber": make_mat("AxAmber", (1.0, 0.72, 0.14), metallic=0.1, roughness=0.12, emission=(1.0, 0.72, 0.14), emission_strength=1.5),
    }


def build_axiom_vector():
    clear_scene()
    m = axiom_mats()
    root = bpy.data.objects.new("Root", None)
    bpy.context.collection.objects.link(root)

    # Swept Angular Stealth-Diamond Gunship
    create_icosphere("Hull", 0.36, (1.45, 1.10, 0.42), (0, 0, 0.56), mat=m["obsidian"], parent=root, subdiv=1)
    create_box("CenterSpine", (0.72, 0.20, 0.14), (-0.02, 0, 0.68), mat=m["chrome"], parent=root, bevel=0.018)
    create_box("GoldInlay", (0.52, 0.08, 0.06), (-0.04, 0, 0.75), mat=m["gold"], parent=root, bevel=0.008)

    # Swept Wings + Dorsal Stabilizers + Engine Pods
    for sy, sgn in [(0.34, 1), (-0.34, -1)]:
        create_box("Wing", (0.58, 0.38, 0.08), (-0.08, sy, 0.54), rot=(0, 0, -0.28 * sgn), mat=m["obsidian"], parent=root, bevel=0.015)
        create_box("WingFin", (0.34, 0.05, 0.22), (-0.18, sy * 0.9, 0.70), rot=(0.25 * sgn, -0.35, 0), mat=m["chrome"], parent=root, bevel=0.008)
        create_box("Pod", (0.36, 0.14, 0.14), (-0.12, sy * 1.15, 0.56), mat=m["obsidian"], parent=root, bevel=0.015)

    # Twin Protruding Rail Mandibles with Glowing Cyan Strips
    for sy in (0.20, -0.20):
        create_box("Mandible", (0.62, 0.09, 0.11), (0.42, sy, 0.52), rot=(0, 0, -0.10 if sy > 0 else 0.10), mat=m["chrome"], parent=root, bevel=0.012)
        create_box("EmitterStrip", (0.46, 0.04, 0.04), (0.46, sy, 0.52), mat=m["cyan"], parent=root, bevel=0.004)

    create_torus("Ring", 0.30, 0.035, 20, 8, (-0.10, 0, 0.34), mat=m["gold"], parent=root)
    create_icosphere("Core", 0.15, (1.0, 1.0, 1.0), (0.14, 0, 0.56), mat=m["cyan"], parent=root, subdiv=1)

    export_glb("axiom_vector.glb")


def build_axiom_tessera():
    clear_scene()
    m = axiom_mats()
    root = bpy.data.objects.new("Root", None)
    bpy.context.collection.objects.link(root)

    # Floating Articulated AI Frame + Glowing Octahedron Core
    for name, sy in [("LegL", 0.15), ("LegR", -0.15)]:
        create_box(f"{name}_Up", (0.12, 0.10, 0.32), (-0.02, sy, 0.40), rot=(0, -0.25, 0), mat=m["obsidian"], parent=root, bevel=0.012)
        create_box(f"{name}_Low", (0.09, 0.08, 0.30), (0.04, sy, 0.18), rot=(0, 0.30, 0), mat=m["gold"], parent=root, bevel=0.01)

    create_box("ChestFrame", (0.32, 0.34, 0.36), (0, 0, 0.76), mat=m["obsidian"], parent=root, bevel=0.025)
    create_icosphere("Core", 0.18, (1.0, 1.0, 1.3), (0.10, 0, 0.78), mat=m["cyan"], parent=root, subdiv=1)
    create_box("Head", (0.16, 0.16, 0.18), (0.04, 0, 1.02), mat=m["obsidian"], parent=root, bevel=0.018)
    create_box("HeadGem", (0.06, 0.08, 0.06), (0.11, 0, 1.02), mat=m["cyan"], parent=root, bevel=0.005)

    # 3 Orbiting Gold-Trimmed Obsidian Wing-Plates
    plates = bpy.data.objects.new("Plates", None)
    plates.location = (-0.06, 0, 0.84)
    bpy.context.collection.objects.link(plates)
    plates.parent = root
    for i, (px, py, pz, r_y) in enumerate([
        (-0.10, 0.38, 0.10, 0.25),
        (-0.10, -0.38, 0.10, -0.25),
        (-0.26, 0.0, 0.28, 0.0),
    ]):
        create_box(f"Plate_{i}", (0.12, 0.28, 0.46), (px, py, pz), rot=(0, 0.2, r_y), mat=m["obsidian"], parent=plates, bevel=0.018)
        create_box(f"PlateGold_{i}", (0.06, 0.32, 0.50), (px - 0.02, py, pz), rot=(0, 0.2, r_y), mat=m["gold"], parent=plates, bevel=0.008)

    # Prism Lance Arm
    create_box("LanceArm", (0.48, 0.12, 0.12), (0.34, -0.24, 0.68), mat=m["obsidian"], parent=root, bevel=0.015)
    create_cyl("LanceTip", 0.01, 0.09, 0.34, 6, (0.68, -0.24, 0.68), rot=(0, math.pi / 2, 0), mat=m["cyan"], parent=root, bevel=0)

    export_glb("axiom_tessera.glb")


def build_axiom_weaver():
    clear_scene()
    m = axiom_mats()
    root = bpy.data.objects.new("Root", None)
    bpy.context.collection.objects.link(root)

    # Diamond-Octahedron Carrier Hub + Glowing Interior
    create_icosphere("Body", 0.46, (1.05, 1.05, 1.25), (0, 0, 0.96), mat=m["obsidian"], parent=root, subdiv=1)
    create_icosphere("Core", 0.28, (1.0, 1.0, 1.15), (0, 0, 0.96), mat=m["cyan"], parent=root, subdiv=1)
    for i in range(4):
        ang = (math.pi * 0.5) * i
        create_box(
            f"Panel_{i}",
            (0.18, 0.28, 0.44),
            (math.cos(ang) * 0.34, math.sin(ang) * 0.34, 0.98),
            rot=(0, 0, ang),
            mat=m["chrome"],
            parent=root,
            bevel=0.015,
        )

    # Twin Tilted Counter-Rotating Golden Gyroscopic Rings
    create_torus("Ring", 0.72, 0.052, 28, 8, (0, 0, 0.96), rot=(0.45, 0.20, 0), mat=m["gold"], parent=root)
    create_torus("RingInner", 0.60, 0.042, 24, 8, (0, 0, 0.96), rot=(-0.52, -0.24, 0), mat=m["gold"], parent=root)
    create_cyl("FabBay", 0.26, 0.14, 0.24, 8, (0, 0, 0.48), mat=m["cyan"], parent=root, bevel=0.01)

    export_glb("axiom_weaver.glb")


def build_axiom_mite():
    clear_scene()
    m = axiom_mats()
    root = bpy.data.objects.new("Root", None)
    bpy.context.collection.objects.link(root)

    create_box("Body", (0.34, 0.22, 0.14), (0, 0, 0.20), mat=m["obsidian"], parent=root, bevel=0.015)
    create_icosphere("Core", 0.08, (1.0, 1.0, 1.0), (0.14, 0, 0.22), mat=m["cyan"], parent=root, subdiv=1)
    for sy in (0.16, -0.16):
        create_box("Wing", (0.28, 0.05, 0.08), (0.10, sy, 0.22), rot=(0.35 if sy > 0 else -0.35, 0, -0.25 if sy > 0 else 0.25), mat=m["chrome"], parent=root, bevel=0.006)

    export_glb("axiom_mite.glb")


# ==============================================================================
# 3. THE XENOVIR (Wet Violet Chitin / Magenta Spine / Teal Bio-Plasma)
# ==============================================================================
def xenovir_mats():
    return {
        "chitin": make_mat("XenChitin", (0.18, 0.10, 0.26), metallic=0.26, roughness=0.28),
        "sinew": make_mat("XenSinew", (0.26, 0.12, 0.34), metallic=0.10, roughness=0.42),
        "magenta": make_mat("XenMagenta", (0.95, 0.16, 0.68), metallic=0.05, roughness=0.18, emission=(0.98, 0.14, 0.66), emission_strength=1.55),
        "teal": make_mat("XenTeal", (0.12, 0.92, 0.78), metallic=0.05, roughness=0.15, emission=(0.12, 0.92, 0.78), emission_strength=1.65),
        "bell": make_mat("XenBell", (0.38, 0.18, 0.62), metallic=0.12, roughness=0.18, emission=(0.40, 0.14, 0.65), emission_strength=0.85, alpha=0.80),
    }


def build_xenovir_nyx():
    clear_scene()
    m = xenovir_mats()
    root = bpy.data.objects.new("Root", None)
    bpy.context.collection.objects.link(root)

    create_sphere("Thorax", 0.22, (1.45, 0.80, 0.76), (0.04, 0, 0.36), mat=m["chitin"], parent=root)
    create_sphere("Tail", 0.16, (1.7, 0.52, 0.52), (-0.36, 0, 0.28), rot=(0, -0.22, 0), mat=m["sinew"], parent=root)
    create_sphere("Skull", 0.16, (1.45, 0.68, 0.78), (0.36, 0, 0.48), rot=(0, 0.18, 0), mat=m["chitin"], parent=root)

    # Glowing Magenta Dorsal Spine Frills
    for i, px in enumerate((-0.18, -0.04, 0.10, 0.24)):
        create_box(f"SpineFrill_{i}", (0.10, 0.04, 0.16 - i * 0.015), (px, 0, 0.56), rot=(0, -0.35, 0), mat=m["magenta"], parent=root, bevel=0.006)

    # 6 Limbs
    for ix, px in enumerate((-0.18, 0.0, 0.16)):
        for sy in (0.20, -0.20):
            create_box(f"Leg_{ix}_{sy}", (0.08, 0.22, 0.26), (px, sy, 0.18), rot=(0.42 if sy > 0 else -0.42, 0, 0), mat=m["sinew"], parent=root, bevel=0.01)

    # Twin Glowing Teal Scything Bio-Whip Claws
    for name, sy, sgn in [("ClawL", 0.24, 1), ("ClawR", -0.24, -1)]:
        claw = bpy.data.objects.new(name, None)
        claw.location = (0.22, sy, 0.38)
        bpy.context.collection.objects.link(claw)
        claw.parent = root
        create_box(f"{name}_Arm", (0.44, 0.07, 0.08), (0.20, sgn * 0.06, 0), rot=(0, 0, -0.28 * sgn), mat=m["chitin"], parent=claw, bevel=0.01)
        create_cyl(f"{name}_Blade", 0.01, 0.045, 0.38, 6, (0.46, sgn * 0.12, -0.04), rot=(0, math.pi / 2 + 0.2, -0.45 * sgn), mat=m["teal"], parent=claw, bevel=0)

    export_glb("xenovir_nyx.glb")


def build_xenovir_vesper():
    clear_scene()
    m = xenovir_mats()
    root = bpy.data.objects.new("Root", None)
    bpy.context.collection.objects.link(root)

    create_sphere("Bell", 0.48, (1.18, 1.08, 0.72), (0, 0, 0.94), mat=m["bell"], parent=root, segs=20, rings=14)
    create_sphere("CranialCrown", 0.34, (1.25, 0.85, 0.38), (0.04, 0, 1.18), mat=m["chitin"], parent=root)
    create_sphere("Sac", 0.26, (1.0, 1.0, 1.05), (0, 0, 0.82), mat=m["teal"], parent=root)

    for i in range(8):
        ang = (2.0 * math.pi * i) / 8.0
        tx = math.cos(ang) * 0.26
        ty = math.sin(ang) * 0.26
        mat_t = m["magenta"] if i % 2 == 0 else m["teal"]
        create_cyl(f"Tendril_{i}", 0.045, 0.012, 0.64, 6, (tx, ty, 0.44), rot=(0.20 * math.sin(ang), -0.20 * math.cos(ang), 0), mat=mat_t, parent=root, bevel=0)

    export_glb("xenovir_vesper.glb")


def build_xenovir_maw():
    clear_scene()
    m = xenovir_mats()
    root = bpy.data.objects.new("Root", None)
    bpy.context.collection.objects.link(root)

    create_sphere("Body", 0.62, (1.26, 1.06, 0.86), (-0.04, 0, 0.64), mat=m["sinew"], parent=root)
    for ix, px in enumerate((-0.34, -0.02, 0.28)):
        create_box(f"Plate_{ix}", (0.36, 0.94 - ix * 0.08, 0.24), (px, 0, 1.00 - ix * 0.04), rot=(0, 0.18, 0), mat=m["chitin"], parent=root, bevel=0.035)

    # Glowing Magenta Dorsal Vents
    vents = bpy.data.objects.new("Vents", None)
    vents.location = (0, 0, 1.08)
    bpy.context.collection.objects.link(vents)
    vents.parent = root
    for sy in (0.30, -0.30):
        create_cyl(f"Vent_{sy}", 0.10, 0.13, 0.28, 8, (-0.12, sy, 0), rot=(0.25 if sy > 0 else -0.25, -0.22, 0), mat=m["magenta"], parent=vents, bevel=0.01)

    # Swept Double-Horned Titan Head
    create_box("Head", (0.44, 0.46, 0.36), (0.60, 0, 0.58), mat=m["chitin"], parent=root, bevel=0.03)
    for sy in (0.24, -0.24):
        create_cyl(f"Horn_{sy}", 0.02, 0.11, 0.56, 8, (0.76, sy, 0.82), rot=(0.35 if sy > 0 else -0.35, 0.55, 0), mat=m["chitin"], parent=root, bevel=0)
        create_box(f"Eye_{sy}", (0.08, 0.06, 0.05), (0.80, sy * 0.65, 0.64), mat=m["magenta"], parent=root, bevel=0.005)

    # Heavy Spiked Crushing Forelimbs
    for name, sy, sgn in [("ClawL", 0.62, 1), ("ClawR", -0.62, -1)]:
        claw = bpy.data.objects.new(name, None)
        claw.location = (0.34, sy, 0.50)
        bpy.context.collection.objects.link(claw)
        claw.parent = root
        create_box(f"{name}_Arm", (0.58, 0.24, 0.28), (0.18, sgn * 0.05, -0.16), mat=m["chitin"], parent=claw, bevel=0.025)
        create_cyl(f"{name}_Spike", 0.01, 0.07, 0.24, 6, (0.30, sgn * 0.12, 0.02), rot=(0.5 * sgn, 0, 0), mat=m["teal"], parent=claw, bevel=0)

    export_glb("xenovir_maw.glb")


if __name__ == "__main__":
    build_vanguard_ranger()
    build_vanguard_aegis()
    build_vanguard_valkyrie()
    build_axiom_vector()
    build_axiom_tessera()
    build_axiom_weaver()
    build_axiom_mite()
    build_xenovir_nyx()
    build_xenovir_vesper()
    build_xenovir_maw()
    print("All 10 upgraded character GLBs exported successfully!")
