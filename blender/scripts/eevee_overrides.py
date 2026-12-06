"""EEVEE-specific shader, light-probe, and render-engine adaptation layer for the Suzume scene.

Keeps all shared geometry and Cycles materials untouched; called exclusively by
`blender/build_suzume_eevee.py` to generate a dedicated EEVEE-optimized `.blend`
(`blender/suzume_door_scene_eevee.blend`) with zero Cycles-only black artifacts:
  - Translucent Fresnel + murky yellowish-olive EEVEE water (`surface_render_method = 'BLENDED'`)
    paired with a real EEVEE Planar Reflection Probe at Z = 0.0m for crisp real-time reflections!
  - Clean EEVEE dirty/yellowed glass (`BLENDED`, shadow-casting disabled on glass meshes so sunlight
    streams cleanly into the ruined interior corridor).
  - Real EEVEE Spherical Reflection Probe (`SPHERE`) for rich metallic rust & brass reflections.
  - Self-luminous twilight Ever-After grass/meadow (no black shadow-map crush) & clean Holdout portal.
"""

import math
import bpy
from mathutils import Vector

from materials import add_node, set_color_ramp, new_mat
from geometry_door import get_or_create_collection, link_obj


def _rebuild_eevee_water_material():
    """EEVEE-native shallow rainwater shader:
    - Real Fresnel alpha transparency (revealing submerged flagstones clearly from above, turning
      mirror-reflective at grazing angles!)
    - Swirling murky yellowish-olive silt patches & horizontal wind ripple normals
    - Works seamlessly with EEVEE's Planar Reflection Probe (ZERO black Refraction BSDF!)."""
    mat = bpy.data.materials.get("Mat_RealisticWater")
    if mat is None:
        mat = new_mat("Mat_RealisticWater")
    mat.use_nodes = True
    if hasattr(mat, "surface_render_method"):
        mat.surface_render_method = "BLENDED"
    if hasattr(mat, "use_raytrace_refraction"):
        mat.use_raytrace_refraction = False

    nt = mat.node_tree
    nt.nodes.clear()
    links = nt.links

    out = add_node(nt, "ShaderNodeOutputMaterial", (1040, 0))
    bsdf = add_node(nt, "ShaderNodeBsdfPrincipled", (680, 0))
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    geom = add_node(nt, "ShaderNodeNewGeometry", (-1080, 0))
    sep_p = add_node(nt, "ShaderNodeSeparateXYZ", (-860, -420))
    links.new(geom.outputs["Position"], sep_p.inputs["Vector"])

    # Horizontal wind-driven ripple bands
    map_w = add_node(nt, "ShaderNodeMapping", (-840, -160))
    map_w.inputs["Scale"].default_value = (0.28, 3.8, 1.0)
    links.new(geom.outputs["Position"], map_w.inputs["Vector"])

    n_w1 = add_node(nt, "ShaderNodeTexNoise", (-600, -160))
    n_w1.inputs["Scale"].default_value = 2.0
    n_w1.inputs["Detail"].default_value = 6.0
    n_w1.inputs["Roughness"].default_value = 0.55
    links.new(map_w.outputs["Vector"], n_w1.inputs["Vector"])

    bump = add_node(nt, "ShaderNodeBump", (260, -260))
    bump.inputs["Strength"].default_value = 0.11
    bump.inputs["Distance"].default_value = 0.020
    links.new(n_w1.outputs["Fac"], bump.inputs["Height"])
    links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    # Swirling dirty yellowish-olive murky silt clouds
    n_murk = add_node(nt, "ShaderNodeTexNoise", (-600, 260))
    n_murk.inputs["Scale"].default_value = 0.17
    n_murk.inputs["Detail"].default_value = 7.0
    n_murk.inputs["Roughness"].default_value = 0.65
    n_murk.inputs["Distortion"].default_value = 0.75
    links.new(geom.outputs["Position"], n_murk.inputs["Vector"])

    cr_murk = add_node(nt, "ShaderNodeValToRGB", (-320, 260))
    set_color_ramp(cr_murk, [
        (0.36, (0.0, 0.0, 0.0, 1.0)),
        (0.68, (0.85, 0.85, 0.85, 1.0)),
    ])
    links.new(n_murk.outputs["Fac"], cr_murk.inputs["Fac"])

    mix_col = add_node(nt, "ShaderNodeMix", (80, 220))
    mix_col.data_type = "RGBA"
    links.new(cr_murk.outputs["Color"], mix_col.inputs["Factor"])
    mix_col.inputs["A"].default_value = (0.045, 0.135, 0.140, 1.0)  # deep turquoise rainwater
    mix_col.inputs["B"].default_value = (0.145, 0.150, 0.062, 1.0)  # dirty yellowish-olive murky silt!
    links.new(mix_col.outputs["Result"], bsdf.inputs["Base Color"])

    # Physical Fresnel drives opacity (clearer looking straight down, reflective at grazing angles!)
    fres = add_node(nt, "ShaderNodeFresnel", (-120, 40))
    fres.inputs["IOR"].default_value = 1.35
    links.new(bump.outputs["Normal"], fres.inputs["Normal"])

    mr_a = add_node(nt, "ShaderNodeMapRange", (120, 20))
    mr_a.inputs["From Min"].default_value = 0.0
    mr_a.inputs["From Max"].default_value = 1.0
    mr_a.inputs["To Min"].default_value = 0.34  # clear enough to see submerged flagstones!
    mr_a.inputs["To Max"].default_value = 0.92  # mirror-reflective at shallow hero angles!
    links.new(fres.outputs["Fac"], mr_a.inputs["Value"])

    # Murky patches increase opacity slightly so silt clouds softly veil flagstones underneath
    add_a = add_node(nt, "ShaderNodeMath", (380, 40))
    add_a.operation = "MULTIPLY_ADD"
    add_a.use_clamp = True
    add_a.inputs[1].default_value = 0.28
    links.new(cr_murk.outputs["Color"], add_a.inputs[0])
    links.new(mr_a.outputs["Result"], add_a.inputs[2])
    links.new(add_a.outputs["Value"], bsdf.inputs["Alpha"])

    mr_r = add_node(nt, "ShaderNodeMapRange", (340, -100))
    mr_r.inputs["To Min"].default_value = 0.015
    mr_r.inputs["To Max"].default_value = 0.075
    links.new(cr_murk.outputs["Color"], mr_r.inputs["Value"])
    links.new(mr_r.outputs["Result"], bsdf.inputs["Roughness"])

    bsdf.inputs["IOR"].default_value = 1.333
    bsdf.inputs["Specular IOR Level"].default_value = 0.85
    bsdf.inputs["Coat Weight"].default_value = 1.0
    bsdf.inputs["Coat Roughness"].default_value = 0.012
    return mat


def _rebuild_eevee_window_glass_material():
    """EEVEE-native dirty/yellowed translucent glass (removes Cycles-only Light Path shadow hack)."""
    mat = bpy.data.materials.get("Mat_ResortWindowGlass")
    if mat is None:
        return
    if hasattr(mat, "surface_render_method"):
        mat.surface_render_method = "BLENDED"
    nt = mat.node_tree
    nt.nodes.clear()
    links = nt.links

    out = add_node(nt, "ShaderNodeOutputMaterial", (880, 0))
    bsdf = add_node(nt, "ShaderNodeBsdfPrincipled", (520, 0))
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    geom = add_node(nt, "ShaderNodeNewGeometry", (-720, 0))
    n_yel = add_node(nt, "ShaderNodeTexNoise", (-440, 200))
    n_yel.inputs["Scale"].default_value = 1.2
    n_yel.inputs["Detail"].default_value = 6.0
    links.new(geom.outputs["Position"], n_yel.inputs["Vector"])

    n_dirt = add_node(nt, "ShaderNodeTexNoise", (-440, -120))
    n_dirt.inputs["Scale"].default_value = 2.4
    n_dirt.inputs["Detail"].default_value = 8.0
    links.new(geom.outputs["Position"], n_dirt.inputs["Vector"])

    cr_d = add_node(nt, "ShaderNodeValToRGB", (-160, -120))
    set_color_ramp(cr_d, [
        (0.52, (0.0, 0.0, 0.0, 1.0)),
        (0.76, (0.80, 0.80, 0.80, 1.0)),
    ])
    links.new(n_dirt.outputs["Fac"], cr_d.inputs["Fac"])

    mix_c1 = add_node(nt, "ShaderNodeMix", (-80, 200))
    mix_c1.data_type = "RGBA"
    links.new(n_yel.outputs["Fac"], mix_c1.inputs["Factor"])
    mix_c1.inputs["A"].default_value = (0.14, 0.36, 0.56, 1.0)  # cerulean sky glass
    mix_c1.inputs["B"].default_value = (0.46, 0.42, 0.20, 1.0)  # aged yellowed glass patch

    mix_c2 = add_node(nt, "ShaderNodeMix", (200, 180))
    mix_c2.data_type = "RGBA"
    links.new(cr_d.outputs["Color"], mix_c2.inputs["Factor"])
    links.new(mix_c1.outputs["Result"], mix_c2.inputs["A"])
    mix_c2.inputs["B"].default_value = (0.20, 0.17, 0.10, 1.0)  # dusty muddy grime
    links.new(mix_c2.outputs["Result"], bsdf.inputs["Base Color"])

    mr_a = add_node(nt, "ShaderNodeMapRange", (200, -40))
    mr_a.inputs["To Min"].default_value = 0.36
    mr_a.inputs["To Max"].default_value = 0.78
    links.new(cr_d.outputs["Color"], mr_a.inputs["Value"])
    links.new(mr_a.outputs["Result"], bsdf.inputs["Alpha"])

    mr_r = add_node(nt, "ShaderNodeMapRange", (200, -220))
    mr_r.inputs["To Min"].default_value = 0.04
    mr_r.inputs["To Max"].default_value = 0.65
    links.new(cr_d.outputs["Color"], mr_r.inputs["Value"])
    links.new(mr_r.outputs["Result"], bsdf.inputs["Roughness"])

    bsdf.inputs["Metallic"].default_value = 0.20
    bsdf.inputs["Coat Weight"].default_value = 0.90
    bsdf.inputs["Coat Roughness"].default_value = 0.03

    # Disable shadow casting on window glass meshes so golden sunlight streams cleanly into the interior!
    for obj in bpy.data.objects:
        if obj.type == "MESH" and (obj.name.endswith("_Glass") or "DoorLeafGlass" in obj.name or "BackWinBrokenGlass" in obj.name):
            obj.visible_shadow = False


def _tune_eevee_ever_after():
    """Prevents Ever-After grass & ground from turning dark under EEVEE shadow maps and simplifies portal mask."""
    for obj_name in ("EverAfter_MeadowGrass_RenderOnly", "EverAfter_MeadowFlowers_RenderOnly", "EverAfter_MeadowGround_RenderOnly"):
        o = bpy.data.objects.get(obj_name)
        if o is not None:
            o.visible_shadow = False

    # Boost gentle twilight self-illumination on Ever-After grass & ground so meadow reads lush in EEVEE!
    for mname, em_str in (("Mat_EverAfterGrass_RenderOnly", 0.58), ("Mat_EverAfterGround_RenderOnly", 0.45)):
        mat = bpy.data.materials.get(mname)
        if mat and mat.use_nodes:
            for n in mat.node_tree.nodes:
                if n.type == "BSDF_PRINCIPLED":
                    n.inputs["Emission Strength"].default_value = em_str

    # Clean EEVEE Holdout portal mask (removes Cycles-only Is Camera Ray split)
    pmat = bpy.data.materials.get("Mat_EverAfterPortalMask_RenderOnly")
    if pmat and pmat.use_nodes:
        if hasattr(pmat, "surface_render_method"):
            pmat.surface_render_method = "DITHERED"
        nt = pmat.node_tree
        cam_mix = next((n for n in nt.nodes if n.label == "CamHoldoutVsRefl"), None)
        if cam_mix is not None:
            cam_mix.inputs["Fac"].default_value = 1.0  # always Holdout when open & front-facing in EEVEE!


def _add_eevee_probes_and_lighting(scene):
    """Adds EEVEE Planar Reflection Probe on the water, Spherical Cubemap Probe for metallic rust/brass,
    and soft sky-bounce fill while hiding Cycles-only CloudShadow_LeftWingGobo."""
    col = get_or_create_collection("07_Lighting_And_Cameras")

    # Hide Cycles-only shadow-ray gobo (in EEVEE it can cast dark unwanted artifacts)
    gobo = bpy.data.objects.get("CloudShadow_LeftWingGobo")
    if gobo is not None:
        gobo.hide_render = True
        gobo.hide_viewport = True

    # 1. Planar Reflection Probe sitting right on the courtyard water surface (Z = 0.0m)!
    rp_data = bpy.data.lightprobes.new("EEVEE_WaterReflectionPlane_Data", type="PLANE")
    rp_obj = bpy.data.objects.new("EEVEE_WaterReflectionPlane", rp_data)
    rp_obj.location = (0.0, 1.2, 0.002)
    rp_obj.scale = (19.5, 19.5, 1.0)
    link_obj(rp_obj, col)

    # 2. Spherical Reflection Cubemap Probe in the center of the rotunda so rusted steel & brass reflect the sky!
    sp_data = bpy.data.lightprobes.new("EEVEE_CourtyardCubemap_Data", type="SPHERE")
    if hasattr(sp_data, "influence_distance"):
        sp_data.influence_distance = 28.0
    sp_obj = bpy.data.objects.new("EEVEE_CourtyardCubemap", sp_data)
    sp_obj.location = (0.0, 1.2, 4.2)
    link_obj(sp_obj, col)

    # 3. Soft cool-blue indirect sky bounce fill (replaces Cycles multi-bounce skylight in shadowed areas!)
    fill_data = bpy.data.lights.new("EEVEE_SkyBounceFill", type="AREA")
    fill_data.energy = 650.0
    fill_data.color = (0.68, 0.84, 1.0)
    fill_data.size = 18.0
    if hasattr(fill_data, "use_shadow"):
        fill_data.use_shadow = False
    fill_obj = bpy.data.objects.new("EEVEE_SkyBounceFill", fill_data)
    fill_obj.location = (0.0, 1.2, 14.0)
    link_obj(fill_obj, col)

    # Slightly soften Sun_SummerKey energy for EEVEE so whites don't clip
    sun = bpy.data.objects.get("Sun_SummerKey")
    if sun and sun.data:
        sun.data.energy = 5.8


def apply_eevee_setup(scene, mats=None):
    """Transforms the built Suzume scene into a clean, artifact-free EEVEE-native setup."""
    _rebuild_eevee_water_material()
    _rebuild_eevee_window_glass_material()
    _tune_eevee_ever_after()
    _add_eevee_probes_and_lighting(scene)

    scene.render.engine = "BLENDER_EEVEE"
    ee = scene.eevee
    if hasattr(ee, "taa_render_samples"):
        ee.taa_render_samples = 32
    if hasattr(ee, "use_raytracing"):
        ee.use_raytracing = True
    if hasattr(ee, "raytracing_options") and hasattr(ee.raytracing_options, "resolution_scale"):
        try:
            ee.raytracing_options.resolution_scale = "2"  # half-res fast GI/reflections
        except Exception:
            pass
    if hasattr(ee, "use_shadows"):
        ee.use_shadows = True
    if hasattr(scene.render, "compositor_device"):
        scene.render.compositor_device = "CPU"

    # Slightly gentler exposure for EEVEE AgX
    scene.view_settings.exposure = 0.05
    print("[Suzume EEVEE] Applied EEVEE-native water, glass, probes, Ever-After & render settings!", flush=True)
