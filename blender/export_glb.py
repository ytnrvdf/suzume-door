"""
Export blender/suzume_door_scene.blend to a Three.js / WebGL-ready .glb file
with REAL Blender Cycles-baked PBR textures (Base Color, Normal, Roughness,
Metallic, and Hero Ambient Occlusion) plus the painted Shinkai mountain panorama.

Usage:
    # Full Cycles PBR texture bake + WebP-compressed GLB export (recommended)
    blender -b --python blender/export_glb.py

    # Fast unbaked geometry-only export (for quick layout checks)
    blender -b --python blender/export_glb.py -- --fast

Options (after --):
    --blend <path>    Source .blend file (default: blender/suzume_door_scene.blend)
    --output <path>   Destination .glb file (default: webapp/public/models/suzume_scene.glb)
    --fast            Skip Cycles PBR baking (flat fallback colors only)
"""

import math
import os
import sys
import time

sys.dont_write_bytecode = True

import bpy
import bmesh
import numpy as np
from mathutils import Vector

BLENDER_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_DIR = os.path.dirname(BLENDER_DIR)

# Swatch-baked seamless Cycles PBR materials:
#   mat_name -> (resolution, size_meters, orientation: "XZ" vertical or "XY" horizontal, z_offset, has_metallic)
# Vertical ("XZ") planes evaluate Blender's Object-Z waterline moss & rain-streak gradients directly!
SWATCH_BAKE_SPECS = {
    "Mat_RustedSteel":           (1024, 3.2, "XZ", 0.4, True),
    "Mat_SubmergedFlagstones":   (1024, 5.6, "XY", 0.0, False),
    "Mat_ResortStucco_Left":     (1024, 5.0, "XZ", 0.0, False),
    "Mat_ResortStucco_Right":    (1024, 5.0, "XZ", 0.0, False),
    "Mat_ResortTrim_Sage":       (512,  4.0, "XZ", 0.0, False),
    "Mat_InteriorMoldWall":      (1024, 4.8, "XZ", 0.0, False),
    "Mat_InteriorDado":          (512,  2.5, "XZ", 0.2, False),
    "Mat_ConcreteSill":          (512,  2.4, "XZ", 0.0, False),
    "Mat_MortarRubble":          (512,  2.2, "XZ", 0.0, False),
    "Mat_WeatheredBrick":        (512,  1.8, "XZ", 0.0, False),
    "Mat_BrickCement":           (512,  1.5, "XZ", 0.0, False),
    "Mat_BronzePipe":            (512,  2.0, "XZ", 0.2, True),
    "Mat_BrokenAC":              (512,  1.3, "XZ", 0.0, True),
    "Mat_AgedBrass":             (512,  0.5, "XZ", 0.2, True),
    "Mat_ResortMahogany":        (512,  2.0, "XZ", 0.0, False),
    "Mat_RooftopMetal":          (512,  3.0, "XZ", 0.0, True),
    "Mat_WindowMullions":        (512,  2.0, "XZ", 0.0, True),
    "Mat_SubmergedFoundation":   (512,  3.5, "XY", 0.0, False),
    "Mat_SubmergedInteriorSlab": (512,  4.0, "XY", 0.0, False),
    "Mat_DirtRubble":            (512,  2.0, "XY", 0.0, False),
    "Mat_DoorRubbleDirt":        (512,  1.6, "XY", 0.0, False),
    "Mat_IvyLeaves":             (512,  1.0, "XY", 0.0, False),
    "Mat_DoorIvyLeaves":         (512,  1.0, "XY", 0.0, False),
    "Mat_BushFoliage":           (512,  1.2, "XY", 0.0, False),
    "Mat_VineStem":              (256,  1.0, "XZ", 0.0, False),
}

# Fallback flat presets (used only for glass/water/dark void or --fast mode)
MATERIAL_GLTF_PRESETS = {
    "Mat_Door_WeatheredWhite":       ((0.84, 0.85, 0.83, 1.0), 0.72, 0.00, 1.0),
    "Mat_Door_WeatheredWhite_Horiz": ((0.84, 0.85, 0.83, 1.0), 0.72, 0.00, 1.0),
    "Mat_AgedBrass":                 ((0.68, 0.49, 0.19, 1.0), 0.36, 0.88, 1.0),
    "Mat_WeatheredBrick":            ((0.24, 0.07, 0.045, 1.0), 0.86, 0.00, 1.0),
    "Mat_BrickCement":               ((0.55, 0.55, 0.53, 1.0), 0.93, 0.00, 1.0),
    "Mat_MortarRubble":              ((0.44, 0.43, 0.40, 1.0), 0.90, 0.00, 1.0),
    "Mat_ResortMahogany":            ((0.18, 0.09, 0.06, 1.0), 0.58, 0.00, 1.0),
    "Mat_BronzePipe":                ((0.28, 0.17, 0.11, 1.0), 0.52, 0.65, 1.0),
    "Mat_BrokenAC":                  ((0.66, 0.63, 0.55, 1.0), 0.74, 0.12, 1.0),
    "Mat_InteriorMoldWall":          ((0.52, 0.58, 0.52, 1.0), 0.88, 0.00, 1.0),
    "Mat_InteriorDado":              ((0.22, 0.27, 0.28, 1.0), 0.80, 0.00, 1.0),
    "Mat_DirtRubble":                ((0.22, 0.17, 0.13, 1.0), 0.94, 0.00, 1.0),
    "Mat_DoorRubbleDirt":            ((0.16, 0.12, 0.09, 1.0), 0.94, 0.00, 1.0),
    "Mat_BrokenGlassShards":         ((0.76, 0.88, 0.92, 1.0), 0.08, 0.05, 0.55),
    "Mat_ConservatoryGlass":         ((0.70, 0.84, 0.88, 1.0), 0.10, 0.08, 0.34),
    "Mat_ConcreteSill":              ((0.46, 0.47, 0.45, 1.0), 0.84, 0.00, 1.0),
    "Mat_SubmergedFoundation":       ((0.14, 0.22, 0.23, 1.0), 0.55, 0.00, 1.0),
    "Mat_SubmergedFlagstones":       ((0.17, 0.29, 0.29, 1.0), 0.60, 0.00, 1.0),
    "Mat_SubmergedInteriorSlab":     ((0.12, 0.21, 0.22, 1.0), 0.58, 0.00, 1.0),
    "Mat_RealisticWater":            ((0.18, 0.42, 0.48, 1.0), 0.04, 0.00, 0.55),
    "Mat_RustedSteel":               ((0.26, 0.20, 0.17, 1.0), 0.72, 0.48, 1.0),
    "Mat_ResortStucco_Left":         ((0.36, 0.42, 0.45, 1.0), 0.86, 0.00, 1.0),
    "Mat_ResortStucco_Right":        ((0.92, 0.85, 0.62, 1.0), 0.82, 0.00, 1.0),
    "Mat_ResortTrim_Sage":           ((0.48, 0.58, 0.46, 1.0), 0.84, 0.00, 1.0),
    "Mat_ResortWindowGlass":         ((0.46, 0.68, 0.86, 1.0), 0.08, 0.15, 0.42),
    "Mat_WindowMullions":            ((0.20, 0.24, 0.23, 1.0), 0.64, 0.30, 1.0),
    "Mat_DarkInterior":              ((0.02, 0.03, 0.04, 1.0), 0.95, 0.00, 1.0),
    "Mat_RooftopMetal":              ((0.46, 0.49, 0.50, 1.0), 0.55, 0.55, 1.0),
    "Mat_IvyLeaves":                 ((0.13, 0.36, 0.06, 1.0), 0.62, 0.00, 1.0),
    "Mat_DoorIvyLeaves":             ((0.18, 0.44, 0.06, 1.0), 0.60, 0.00, 1.0),
    "Mat_BushFoliage":               ((0.15, 0.40, 0.06, 1.0), 0.65, 0.00, 1.0),
    "Mat_VineStem":                  ((0.16, 0.12, 0.07, 1.0), 0.86, 0.00, 1.0),
    "Mat_PatioUmbrella":             ((0.24, 0.52, 0.50, 1.0), 0.78, 0.00, 1.0),
    "Mat_DistantHills":              ((0.16, 0.35, 0.14, 1.0), 0.92, 0.00, 1.0),
    "Mat_Brick_WashedOut":           ((0.36, 0.24, 0.19, 1.0), 0.88, 0.00, 1.0),
    "Mat_TrafficCone_Orange":        ((0.72, 0.14, 0.03, 1.0), 0.56, 0.00, 1.0),
    "Mat_TrafficCone_WhiteStripe":   ((0.86, 0.87, 0.84, 1.0), 0.32, 0.05, 1.0),
    "Mat_Signboard_DirtyWhite":      ((0.78, 0.74, 0.58, 1.0), 0.84, 0.00, 1.0),
    "Mat_RightArchGoldOrnament":     ((0.76, 0.56, 0.13, 1.0), 0.48, 0.25, 1.0),
}

SKIP_BAKE_MATERIALS = {
    "Mat_RealisticWater",
    "Mat_ConservatoryGlass",
    "Mat_ResortWindowGlass",
    "Mat_BrokenGlassShards",
    "Mat_DarkInterior",
    "Mat_MountainBackdrop_RenderOnly",
    "Mat_DistantHills",
    "Mat_CloudShadowGobo",
}


def parse_args():
    argv = sys.argv
    args = argv[argv.index("--") + 1:] if "--" in argv else []
    opts = {
        "blend": os.path.join(BLENDER_DIR, "suzume_door_scene.blend"),
        "output": os.path.join(PROJECT_DIR, "webapp", "public", "models", "suzume_scene.glb"),
        "bake": True,
    }
    i = 0
    while i < len(args):
        if args[i] == "--blend" and i + 1 < len(args):
            opts["blend"] = args[i + 1]
            i += 1
        elif args[i] == "--output" and i + 1 < len(args):
            opts["output"] = args[i + 1]
            i += 1
        elif args[i] == "--fast":
            opts["bake"] = False
        i += 1
    return opts


def get_or_create_gltf_ao_group():
    """Creates Blender's official 'glTF Material Output' node group so glTF exports occlusionTexture."""
    name = "glTF Material Output"
    if name in bpy.data.node_groups:
        return bpy.data.node_groups[name]
    ng = bpy.data.node_groups.new(name, "ShaderNodeTree")
    ng.interface.new_socket(name="Occlusion", in_out="INPUT", socket_type="NodeSocketFloat")
    ng.nodes.new("NodeGroupInput")
    return ng


def optimize_shaders_for_cpu_baking():
    """Reduces sub-pixel Noise octaves (>6.5) and internal ShaderNodeAmbientOcclusion samples
    (16 -> 4) in memory only so Cycles CPU baking runs ~10x faster with identical visual crispness."""
    for mat in bpy.data.materials:
        if not mat.node_tree:
            continue
        for node in mat.node_tree.nodes:
            if node.type == "AMBIENT_OCCLUSION":
                node.samples = 4
            elif node.type == "TEX_NOISE":
                det = node.inputs.get("Detail")
                if det is not None and not det.is_linked and det.default_value > 6.5:
                    det.default_value = 6.5


def enable_cycles_gpu(scene):
    """Enables the fastest available Cycles GPU backend with automatic CPU fallback."""
    prefs = bpy.context.preferences.addons.get("cycles")
    if not prefs:
        scene.cycles.device = "CPU"
        print("[Bake] Cycles addon preferences unavailable; using CPU.", flush=True)
        return

    cprefs = prefs.preferences
    for backend in ("OPTIX", "CUDA", "HIP", "ONEAPI", "METAL"):
        try:
            cprefs.compute_device_type = backend
            cprefs.get_devices()
        except Exception:
            continue

        gpus = [d for d in cprefs.devices if d.type != "CPU"]
        if gpus:
            for d in cprefs.devices:
                d.use = (d.type != "CPU")
            scene.cycles.device = "GPU"
            names = ", ".join(d.name for d in gpus)
            print(f"[Bake] Using Cycles GPU ({backend}): {names}", flush=True)
            return

    cprefs.compute_device_type = "NONE"
    scene.cycles.device = "CPU"
    print("[Bake] No compatible GPU found; using Cycles CPU.", flush=True)


def setup_bake_engine():
    scene = bpy.context.scene
    # CRITICAL: Clear procedural cloud World during baking so Cycles doesn't rebuild a 17-second
    # MIS sky importance map on every single bake pass (~260x speedup with identical output!)
    scene.world = None
    scene.render.engine = "CYCLES"
    enable_cycles_gpu(scene)
    scene.cycles.use_adaptive_sampling = False
    scene.cycles.use_denoising = False
    scene.cycles.max_bounces = 2
    scene.cycles.diffuse_bounces = 1
    scene.cycles.glossy_bounces = 0
    scene.cycles.transmission_bounces = 0
    scene.cycles.transparent_max_bounces = 2
    scene.render.bake.use_selected_to_active = False
    scene.render.bake.margin = 6
    scene.render.bake.margin_type = "EXTEND"
    scene.render.bake.normal_space = "TANGENT"
    optimize_shaders_for_cpu_baking()


def find_principled_bsdf(mat):
    if not mat or not mat.node_tree:
        return None
    for n in mat.node_tree.nodes:
        if n.type == "BSDF_PRINCIPLED":
            return n
    return None


def find_material_output(mat):
    if not mat or not mat.node_tree:
        return None
    for n in mat.node_tree.nodes:
        if n.type == "OUTPUT_MATERIAL" and n.is_active_output:
            return n
    for n in mat.node_tree.nodes:
        if n.type == "OUTPUT_MATERIAL":
            return n
    return None


def new_bake_image(name, size, colorspace="sRGB", fill=(0.5, 0.5, 0.5, 1.0)):
    img = bpy.data.images.new(name=name, width=size, height=size, alpha=False, float_buffer=False)
    img.colorspace_settings.name = colorspace
    if fill is not None:
        arr = np.empty((size * size, 4), dtype=np.float32)
        arr[:, 0] = fill[0]
        arr[:, 1] = fill[1]
        arr[:, 2] = fill[2]
        arr[:, 3] = fill[3]
        img.pixels.foreach_set(arr.ravel())
    return img


def get_pixels_rgba(img):
    w, h = img.size
    arr = np.empty(w * h * 4, dtype=np.float32)
    img.pixels.foreach_get(arr)
    return arr.reshape((h, w, 4))


def set_pixels_rgba(img, arr):
    img.pixels.foreach_set(arr.astype(np.float32).ravel())
    img.pack()


def pack_orm_image(name, size, ao_img=None, rough_img=None, metal_img=None, default_rough=0.75, default_metal=0.0):
    """Packs R=AmbientOcclusion, G=Roughness, B=Metallic into one compact Non-Color glTF ORM image."""
    orm = bpy.data.images.new(name=name, width=size, height=size, alpha=False, float_buffer=False)
    orm.colorspace_settings.name = "Non-Color"
    out = np.ones((size, size, 4), dtype=np.float32)
    if ao_img is not None:
        out[:, :, 0] = np.clip(get_pixels_rgba(ao_img)[:, :, 0], 0.0, 1.0)
    else:
        out[:, :, 0] = 1.0
    if rough_img is not None:
        out[:, :, 1] = np.clip(get_pixels_rgba(rough_img)[:, :, 0], 0.04, 1.0)
    else:
        out[:, :, 1] = default_rough
    if metal_img is not None:
        out[:, :, 2] = np.clip(get_pixels_rgba(metal_img)[:, :, 0], 0.0, 1.0)
    else:
        out[:, :, 2] = default_metal
    out[:, :, 3] = 1.0
    set_pixels_rgba(orm, out)
    return orm


def rewire_for_emit_channel(mat, channel_name, target_img):
    """Temporarily wires a Principled BSDF input socket (Base Color / Roughness / Metallic)
    through an Emission node for noise-free, metallic-safe Cycles EMIT baking."""
    nt = mat.node_tree
    bsdf = find_principled_bsdf(mat)
    out = find_material_output(mat)
    if bsdf is None or out is None:
        return None

    orig_surface_from = out.inputs["Surface"].links[0].from_socket if out.inputs["Surface"].is_linked else None
    emit = nt.nodes.new("ShaderNodeEmission")
    emit.inputs["Strength"].default_value = 1.0

    sock = bsdf.inputs.get(channel_name)
    if sock is not None and sock.is_linked:
        nt.links.new(sock.links[0].from_socket, emit.inputs["Color"])
    elif sock is not None:
        val = sock.default_value
        if hasattr(val, "__len__"):
            emit.inputs["Color"].default_value = (val[0], val[1], val[2], 1.0)
        else:
            emit.inputs["Color"].default_value = (val, val, val, 1.0)
    else:
        emit.inputs["Color"].default_value = (0.5, 0.5, 0.5, 1.0)

    nt.links.new(emit.outputs["Emission"], out.inputs["Surface"])

    tex_node = nt.nodes.new("ShaderNodeTexImage")
    tex_node.image = target_img
    for n in nt.nodes:
        n.select = False
    tex_node.select = True
    nt.nodes.active = tex_node
    return (nt, out, orig_surface_from, emit, tex_node)


def restore_after_emit_channel(state):
    if state is None:
        return
    nt, out, orig_surface_from, emit, tex_node = state
    if orig_surface_from is not None:
        nt.links.new(orig_surface_from, out.inputs["Surface"])
    nt.nodes.remove(emit)
    nt.nodes.remove(tex_node)


def attach_bake_target_node(mat, target_img):
    nt = mat.node_tree
    tex_node = nt.nodes.new("ShaderNodeTexImage")
    tex_node.image = target_img
    for n in nt.nodes:
        n.select = False
    tex_node.select = True
    nt.nodes.active = tex_node
    return (nt, tex_node)


def detach_bake_target_node(state):
    if state is None:
        return
    nt, tex_node = state
    nt.nodes.remove(tex_node)


def build_baked_pbr_material(name, color_img, orm_img, normal_img=None, normal_strength=0.85, use_ao=False):
    """Creates or overwrites a clean glTF 2.0-compliant Principled BSDF material using baked maps."""
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name=name)
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (520, 0)

    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (180, 0)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    # Base Color (sRGB)
    tex_col = nt.nodes.new("ShaderNodeTexImage")
    tex_col.location = (-360, 260)
    tex_col.image = color_img
    nt.links.new(tex_col.outputs["Color"], bsdf.inputs["Base Color"])

    # ORM (R=AO, G=Roughness, B=Metallic)
    tex_orm = nt.nodes.new("ShaderNodeTexImage")
    tex_orm.location = (-360, -20)
    tex_orm.image = orm_img

    sep = nt.nodes.new("ShaderNodeSeparateColor")
    sep.location = (-80, -20)
    nt.links.new(tex_orm.outputs["Color"], sep.inputs["Color"])
    nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
    nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])

    if use_ao:
        gltf_ao = nt.nodes.new("ShaderNodeGroup")
        gltf_ao.node_tree = get_or_create_gltf_ao_group()
        gltf_ao.location = (220, -260)
        nt.links.new(sep.outputs["Red"], gltf_ao.inputs["Occlusion"])

    # Tangent-space Normal Map
    if normal_img is not None:
        tex_nrm = nt.nodes.new("ShaderNodeTexImage")
        tex_nrm.location = (-360, -320)
        tex_nrm.image = normal_img
        nmap = nt.nodes.new("ShaderNodeNormalMap")
        nmap.location = (-80, -320)
        nmap.inputs["Strength"].default_value = normal_strength
        nt.links.new(tex_nrm.outputs["Color"], nmap.inputs["Color"])
        nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])

    return mat


def isolate_render_objects(keep_objs):
    """Temporarily hides all other objects from Cycles render so BVH sync only processes target meshes (20x faster!)."""
    keep_set = set(keep_objs)
    prev = {}
    for o in bpy.data.objects:
        prev[o] = o.hide_render
        o.hide_render = o not in keep_set
    return prev


def restore_render_objects(prev):
    for o, val in prev.items():
        if o.name in bpy.data.objects:
            o.hide_render = val


def bake_objects_to_atlas(atlas_name, objs, size=2048, bake_ao=True, ao_context_objs=None, normal_strength=0.90):
    """Bakes a group of 3D objects directly in-place onto one shared Cycles PBR atlas
    (Color, Roughness, Normal, and optional Ambient Occlusion) without altering rig hierarchy!"""
    mesh_objs = [o for o in objs if o.type == "MESH" and o.data and len(o.data.polygons) > 0]
    if not mesh_objs:
        return None

    t0 = time.time()
    print(f"[Bake Atlas] {atlas_name}: {len(mesh_objs)} meshes @ {size}x{size} (AO={bake_ao})...", flush=True)

    # 1. Apply modifiers cleanly (keeps object origins & rig parents intact!)
    bpy.ops.object.select_all(action="DESELECT")
    for o in mesh_objs:
        if o.modifiers:
            bpy.context.view_layer.objects.active = o
            for mod in list(o.modifiers):
                try:
                    bpy.ops.object.modifier_apply(modifier=mod.name)
                except Exception:
                    pass

    # 2. Multi-object Smart UV Project into one clean non-overlapping atlas
    bpy.ops.object.select_all(action="DESELECT")
    for o in mesh_objs:
        if not o.data.uv_layers:
            o.data.uv_layers.new(name="BakeUV")
        o.data.uv_layers.active_index = 0
        o.select_set(True)
    bpy.context.view_layer.objects.active = mesh_objs[0]

    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(66.0), island_margin=0.008)
    bpy.ops.object.mode_set(mode="OBJECT")

    # Collect unique source materials across these meshes
    src_mats = []
    seen = set()
    for o in mesh_objs:
        for slot in o.material_slots:
            if slot.material and slot.material.name not in seen:
                seen.add(slot.material.name)
                src_mats.append(slot.material)

    col_img = new_bake_image(f"{atlas_name}_Color", size, "sRGB", fill=None)
    rough_img = new_bake_image(f"{atlas_name}_Rough", size, "Non-Color", fill=None)
    nrm_img = new_bake_image(f"{atlas_name}_Normal", size, "Non-Color", fill=None)
    ao_img = new_bake_image(f"{atlas_name}_AO", size, "Non-Color", fill=None) if bake_ao else None

    scene = bpy.context.scene
    scene.render.bake.use_clear = True

    def ensure_selected():
        bpy.ops.object.select_all(action="DESELECT")
        for o in mesh_objs:
            o.select_set(True)
        bpy.context.view_layer.objects.active = mesh_objs[0]

    # Isolate strictly to target meshes for blazing-fast EMIT & NORMAL passes!
    prev_vis = isolate_render_objects(mesh_objs)
    try:
        scene.cycles.samples = 1
        states = [rewire_for_emit_channel(m, "Base Color", col_img) for m in src_mats]
        ensure_selected()
        bpy.ops.object.bake(type="EMIT")
        for s in states:
            restore_after_emit_channel(s)
        col_img.pack()

        states = [rewire_for_emit_channel(m, "Roughness", rough_img) for m in src_mats]
        ensure_selected()
        bpy.ops.object.bake(type="EMIT")
        for s in states:
            restore_after_emit_channel(s)

        nstates = [attach_bake_target_node(m, nrm_img) for m in src_mats]
        ensure_selected()
        bpy.ops.object.bake(type="NORMAL")
        for s in nstates:
            detach_bake_target_node(s)
        nrm_img.pack()
    finally:
        restore_render_objects(prev_vis)

    # Ambient Occlusion (isolated to hero door + rubble context so BVH is tiny & fast!)
    if bake_ao and ao_img is not None:
        ao_keep = list(mesh_objs) + (list(ao_context_objs) if ao_context_objs else [])
        prev_ao_vis = isolate_render_objects(ao_keep)
        try:
            scene.cycles.samples = 6
            if scene.world and hasattr(scene.world, "light_settings"):
                scene.world.light_settings.distance = 0.55
            astates = [attach_bake_target_node(m, ao_img) for m in src_mats]
            ensure_selected()
            bpy.ops.object.bake(type="AO")
            for s in astates:
                detach_bake_target_node(s)
        finally:
            restore_render_objects(prev_ao_vis)

    orm_img = pack_orm_image(f"{atlas_name}_ORM", size, ao_img=ao_img, rough_img=rough_img, metal_img=None, default_metal=0.0)
    for tmp in (rough_img, ao_img):
        if tmp is not None:
            bpy.data.images.remove(tmp)

    baked_mat = build_baked_pbr_material(
        f"Mat_Baked_{atlas_name}", col_img, orm_img, nrm_img,
        normal_strength=normal_strength, use_ao=bake_ao,
    )
    for o in mesh_objs:
        o.data.materials.clear()
        o.data.materials.append(baked_mat)

    print(f"[Bake Atlas] {atlas_name} finished in {time.time() - t0:.1f}s", flush=True)
    return baked_mat


def bake_material_swatch(mat, size, meters, orientation="XZ", z_offset=0.0, has_metallic=False):
    """Bakes a Cycles procedural shader onto an isolated 1-quad swatch plane (20x faster BVH!)
    and rewires the material to those real Cycles-baked PBR maps."""
    bsdf = find_principled_bsdf(mat)
    if bsdf is None:
        return

    t0 = time.time()
    mesh = bpy.data.meshes.new("_BakeSwatch_Mesh")
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.verify()

    if orientation == "XZ":
        v0 = bm.verts.new((0.0, 0.0, z_offset))
        v1 = bm.verts.new((meters, 0.0, z_offset))
        v2 = bm.verts.new((meters, 0.0, z_offset + meters))
        v3 = bm.verts.new((0.0, 0.0, z_offset + meters))
    else:
        v0 = bm.verts.new((0.0, 0.0, z_offset))
        v1 = bm.verts.new((meters, 0.0, z_offset))
        v2 = bm.verts.new((meters, meters, z_offset))
        v3 = bm.verts.new((0.0, meters, z_offset))

    f = bm.faces.new((v0, v1, v2, v3))
    f.loops[0][uv_layer].uv = (0.0, 0.0)
    f.loops[1][uv_layer].uv = (1.0, 0.0)
    f.loops[2][uv_layer].uv = (1.0, 1.0)
    f.loops[3][uv_layer].uv = (0.0, 1.0)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()

    swatch = bpy.data.objects.new("_BakeSwatch_Temp", mesh)
    bpy.context.scene.collection.objects.link(swatch)
    swatch.data.materials.append(mat)

    col_img = new_bake_image(f"Tex_{mat.name}_Color", size, "sRGB", fill=None)
    rough_img = new_bake_image(f"Tex_{mat.name}_Rough", size, "Non-Color", fill=None)
    metal_img = new_bake_image(f"Tex_{mat.name}_Metal", size, "Non-Color", fill=None) if has_metallic else None
    nrm_img = new_bake_image(f"Tex_{mat.name}_Normal", size, "Non-Color", fill=None)

    scene = bpy.context.scene
    scene.cycles.samples = 1
    scene.render.bake.use_clear = True

    def sel_swatch():
        bpy.ops.object.select_all(action="DESELECT")
        swatch.select_set(True)
        bpy.context.view_layer.objects.active = swatch

    # Isolate strictly to the 1-quad swatch so Cycles BVH takes ~0.01s instead of syncing the whole rotunda!
    prev_vis = isolate_render_objects([swatch])
    try:
        st = rewire_for_emit_channel(mat, "Base Color", col_img)
        sel_swatch()
        bpy.ops.object.bake(type="EMIT")
        restore_after_emit_channel(st)
        col_img.pack()

        st = rewire_for_emit_channel(mat, "Roughness", rough_img)
        sel_swatch()
        bpy.ops.object.bake(type="EMIT")
        restore_after_emit_channel(st)

        if has_metallic and metal_img is not None:
            st = rewire_for_emit_channel(mat, "Metallic", metal_img)
            sel_swatch()
            bpy.ops.object.bake(type="EMIT")
            restore_after_emit_channel(st)

        nst = attach_bake_target_node(mat, nrm_img)
        sel_swatch()
        bpy.ops.object.bake(type="NORMAL")
        detach_bake_target_node(nst)
        nrm_img.pack()
    finally:
        restore_render_objects(prev_vis)

    orm_img = pack_orm_image(f"Tex_{mat.name}_ORM", size, ao_img=None, rough_img=rough_img, metal_img=metal_img, default_metal=0.0)
    bpy.data.images.remove(rough_img)
    if metal_img is not None:
        bpy.data.images.remove(metal_img)

    bpy.data.objects.remove(swatch, do_unlink=True)
    bpy.data.meshes.remove(mesh, do_unlink=True)

    build_baked_pbr_material(mat.name, col_img, orm_img, nrm_img, normal_strength=0.85, use_ao=False)
    print(f"[Bake Swatch] {mat.name} ({size}px, {meters:.1f}m {orientation}) in {time.time() - t0:.1f}s", flush=True)


def prepare_mountain_backdrop_for_gltf():
    """Converts Mat_MountainBackdrop_RenderOnly to a glTF-compatible unlit alpha-blended material
    using mountain_valley_backdrop.png (packed in .blend or on disk) so Three.js displays the EXACT painted mountain panorama!"""
    bd_obj = bpy.data.objects.get("MountainBackdrop_RenderOnly")
    mat = bpy.data.materials.get("Mat_MountainBackdrop_RenderOnly")
    if bd_obj is None or mat is None:
        return False

    tex_path = os.path.join(BLENDER_DIR, "textures", "mountain_valley_backdrop.png")
    img = None

    # Prefer an already-packed or valid image datablock inside the .blend
    if mat.node_tree:
        for node in mat.node_tree.nodes:
            if node.type == "TEX_IMAGE" and node.image is not None:
                cand = node.image
                if cand.packed_file is not None or os.path.isfile(bpy.path.abspath(cand.filepath)):
                    img = cand
                    break
    if img is None:
        cand = bpy.data.images.get("mountain_valley_backdrop.png")
        if cand is not None and (cand.packed_file is not None or os.path.isfile(bpy.path.abspath(cand.filepath))):
            img = cand
    if img is None and os.path.isfile(tex_path):
        img = bpy.data.images.load(tex_path, check_existing=True)

    if img is None:
        return False

    # Hide 3D procedural hills since we're exporting the painted mountain panorama!
    for obj in list(bpy.data.objects):
        if obj.name.startswith("DistantHill_"):
            bpy.data.objects.remove(obj, do_unlink=True)

    img.alpha_mode = "STRAIGHT"
    if img.packed_file is None:
        img.pack()

    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = img
    tex.extension = "REPEAT"

    # Wire color into Base Color + Emission (unlit vivid Shinkai look in WebGL) and Alpha for crisp sky cutout
    bsdf.inputs["Roughness"].default_value = 1.0
    bsdf.inputs["Metallic"].default_value = 0.0
    if "Emission Strength" in bsdf.inputs:
        bsdf.inputs["Emission Strength"].default_value = 1.0
        nt.links.new(tex.outputs["Color"], bsdf.inputs["Emission Color"])
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(tex.outputs["Alpha"], bsdf.inputs["Alpha"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    if hasattr(mat, "blend_method"):
        mat.blend_method = "BLEND"
    print(f"[Export] Prepared painted mountain panorama ({os.path.basename(tex_path)}) for WebGL!")
    return True


def clean_non_webgl_objects():
    """Remove Cycles-only helpers (shadow gobos, Ever-After portal meshes, cameras, lights)
    while keeping MountainBackdrop_RenderOnly and the hero door rig pivots."""
    removed = 0
    for obj in list(bpy.data.objects):
        if (
            obj.name == "CloudShadow_LeftWingGobo"
            or obj.name.startswith("EverAfter_")
            or "PortalMask_RenderOnly" in obj.name
            or obj.type in ("CAMERA", "LIGHT")
        ):
            bpy.data.objects.remove(obj, do_unlink=True)
            removed += 1
    if hasattr(bpy.data, "orphans_purge"):
        bpy.data.orphans_purge(do_recursive=True)
    if removed:
        print(f"[Export] Stripped {removed} Cycles-only/non-WebGL objects.", flush=True)


def convert_curves_to_meshes():
    curves = [obj for obj in list(bpy.data.objects) if obj.type == "CURVE"]
    if not curves:
        return
    bpy.ops.object.select_all(action="DESELECT")
    for obj in curves:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = curves[0]
    bpy.ops.object.convert(target="MESH")


def add_scaled_box_uvs(exclude_obj_names):
    """Generates clean, uniform box-projected UVs scaled to each material's baked swatch meter size
    (so vertical walls align Z=0 waterline -> V=0 and Z=meters -> V=1!)."""
    processed_meshes = set()
    for obj in bpy.data.objects:
        if obj.type != "MESH" or not obj.data or obj.name in exclude_obj_names:
            continue
        mesh = obj.data
        if mesh.name in processed_meshes:
            continue
        processed_meshes.add(mesh.name)
        if len(mesh.uv_layers) > 0:
            continue

        # Determine physical tile size from first material slot
        scale_m = 2.5
        if obj.material_slots and obj.material_slots[0].material:
            spec = SWATCH_BAKE_SPECS.get(obj.material_slots[0].material.name)
            if spec:
                scale_m = spec[1]
        inv_s = 1.0 / max(0.1, scale_m)

        bm = bmesh.new()
        bm.from_mesh(mesh)
        uv_layer = bm.loops.layers.uv.verify()
        mat_w = obj.matrix_world

        for face in bm.faces:
            # Use world-space coordinates for static architectural meshes so Z=0 waterline aligns cleanly!
            n_w = (mat_w.to_3x3() @ face.normal).normalized()
            ax, ay, az = abs(n_w.x), abs(n_w.y), abs(n_w.z)
            if az >= ax and az >= ay:
                for loop in face.loops:
                    co = mat_w @ loop.vert.co
                    loop[uv_layer].uv = (co.x * inv_s, co.y * inv_s)
            elif ay >= ax and ay >= az:
                for loop in face.loops:
                    co = mat_w @ loop.vert.co
                    loop[uv_layer].uv = (co.x * inv_s, co.z * inv_s)
            else:
                for loop in face.loops:
                    co = mat_w @ loop.vert.co
                    loop[uv_layer].uv = (co.y * inv_s, co.z * inv_s)

        bm.to_mesh(mesh)
        bm.free()


def simplify_unbaked_materials(exclude_mat_names):
    for mat in bpy.data.materials:
        if mat.name in exclude_mat_names:
            continue
        preset = MATERIAL_GLTF_PRESETS.get(mat.name)
        if preset is None:
            for k, v in MATERIAL_GLTF_PRESETS.items():
                if mat.name.startswith(k):
                    preset = v
                    break
        if preset is None:
            preset = ((0.5, 0.5, 0.5, 1.0), 0.78, 0.0, 1.0)

        color, rough, metal, alpha = preset
        nt = mat.node_tree
        if nt is None:
            continue
        nt.nodes.clear()
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
        bsdf.inputs["Base Color"].default_value = color
        bsdf.inputs["Roughness"].default_value = rough
        bsdf.inputs["Metallic"].default_value = metal
        if "Alpha" in bsdf.inputs:
            bsdf.inputs["Alpha"].default_value = alpha
        nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])


def run_full_cycles_baking():
    """Bakes Hero Door Leaf, Hero Door Frame, Hero Brick/Sill Rubble, Patio Umbrella,
    AND every procedural Cycles material swatch into real packed PBR textures."""
    setup_bake_engine()
    baked_obj_names = set()
    baked_mat_names = {"Mat_MountainBackdrop_RenderOnly"}

    # 1. Direct Per-Mesh Hero Atlases (pixel-perfect peeling paint, brick dirt & baked crevice AO!)
    door_leaf_objs = [
        o for o in bpy.data.objects
        if o.type == "MESH" and o.name.startswith("DoorLeaf_")
    ]
    door_frame_objs = [
        o for o in bpy.data.objects
        if o.type == "MESH"
        and o.name.startswith(("DoorFrame_", "DoorCasing_", "DoorStop_"))
        and o.name != "DoorFrame_StrikePlate"
    ]
    hero_rubble_objs = [
        o for o in bpy.data.objects
        if o.type == "MESH"
        and (
            o.name.startswith(("BrickWall_", "Brick_Scattered_", "RubbleDirtMound_", "RubbleShard_"))
            or o.name in ("DoorFoundation_MainSill", "DoorFoundation_LeftWingCurb")
        )
    ]
    umbrella_objs = [o for o in bpy.data.objects if o.name == "PatioUmbrella_Canopy"]

    hero_ao_context = door_leaf_objs + door_frame_objs + hero_rubble_objs

    for atlas_name, group, size, do_ao in [
        ("HeroDoor_Leaf",  door_leaf_objs,   2048, True),
        ("HeroDoor_Frame", door_frame_objs,  2048, True),
        ("HeroRubble",     hero_rubble_objs, 2048, True),
        ("PatioUmbrella",  umbrella_objs,    1024, False),
    ]:
        bm = bake_objects_to_atlas(atlas_name, group, size=size, bake_ao=do_ao, ao_context_objs=hero_ao_context)
        if bm is not None:
            baked_mat_names.add(bm.name)
            for o in group:
                baked_obj_names.add(o.name)

    # 2. Swatch-Baked Cycles PBR Materials for the rest of the 360° rotunda!
    for mat_name, (res, meters, orient, z_off, has_met) in SWATCH_BAKE_SPECS.items():
        mat = bpy.data.materials.get(mat_name)
        if mat is not None:
            bake_material_swatch(mat, res, meters, orientation=orient, z_offset=z_off, has_metallic=has_met)
            baked_mat_names.add(mat.name)

    return baked_obj_names, baked_mat_names


def main():
    opts = parse_args()
    blend_path = os.path.abspath(opts["blend"])
    out_path = os.path.abspath(opts["output"])
    t_start = time.time()

    print(f"[Export] Opening {blend_path} (bake={opts['bake']}) ...")
    bpy.ops.wm.open_mainfile(filepath=blend_path)

    clean_non_webgl_objects()
    convert_curves_to_meshes()
    has_backdrop = prepare_mountain_backdrop_for_gltf()

    baked_obj_names = set()
    baked_mat_names = {"Mat_MountainBackdrop_RenderOnly"} if has_backdrop else set()

    if opts["bake"]:
        b_objs, b_mats = run_full_cycles_baking()
        baked_obj_names.update(b_objs)
        baked_mat_names.update(b_mats)

    # Add scaled world-meter box UVs to all remaining meshes (excludes hero UV atlases & mountain backdrop)
    if has_backdrop:
        baked_obj_names.add("MountainBackdrop_RenderOnly")
    add_scaled_box_uvs(baked_obj_names)

    # Convert remaining glass/water/void materials to clean glTF Principled BSDFs
    simplify_unbaked_materials(baked_mat_names)

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=out_path,
        export_format="GLB",
        export_yup=True,
        export_apply=True,
        export_texcoords=True,
        export_normals=True,
        export_materials="EXPORT",
        export_image_format="WEBP",
        export_image_quality=88,
        export_cameras=False,
        export_lights=False,
        export_animations=False,
    )
    size_mb = os.path.getsize(out_path) / (1024.0 * 1024.0)
    print(f"[Export] Done in {time.time() - t_start:.1f}s! Wrote {out_path} ({size_mb:.2f} MB)")


if __name__ == "__main__":
    main()
