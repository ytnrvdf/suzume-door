import bpy
import math
import os


def clear_nodes(nt):
    nt.nodes.clear()


def new_mat(name):
    if name in bpy.data.materials:
        mat = bpy.data.materials[name]
    else:
        mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    clear_nodes(mat.node_tree)
    return mat


def add_node(nt, bl_idname, loc=(0, 0), label=None):
    n = nt.nodes.new(bl_idname)
    n.location = loc
    if label:
        n.label = label
    return n


def set_color_ramp(cr, stops):
    elems = cr.color_ramp.elements
    while len(elems) > 2:
        elems.remove(elems[-1])
    elems[0].position = stops[0][0]
    elems[0].color = stops[0][1]
    elems[1].position = stops[-1][0]
    elems[1].color = stops[-1][1]
    for pos, col in stops[1:-1]:
        e = elems.new(pos)
        e.color = col


def _add_radial_patch_bias(nt, links, sep_xyz, cx, cz, rx, rz, weight, loc_x, loc_y, label):
    """Helper: elliptical spatial weight peak at (cx, cz) with radii (rx, rz) for art-directed paint flaking."""
    dx = add_node(nt, "ShaderNodeMath", (loc_x, loc_y + 70))
    dx.operation = "SUBTRACT"
    dx.inputs[1].default_value = cx
    links.new(sep_xyz.outputs["X"], dx.inputs[0])

    dx_s = add_node(nt, "ShaderNodeMath", (loc_x + 150, loc_y + 70))
    dx_s.operation = "DIVIDE"
    dx_s.inputs[1].default_value = rx
    links.new(dx.outputs["Value"], dx_s.inputs[0])

    dz = add_node(nt, "ShaderNodeMath", (loc_x, loc_y - 70))
    dz.operation = "SUBTRACT"
    dz.inputs[1].default_value = cz
    links.new(sep_xyz.outputs["Z"], dz.inputs[0])

    dz_s = add_node(nt, "ShaderNodeMath", (loc_x + 150, loc_y - 70))
    dz_s.operation = "DIVIDE"
    dz_s.inputs[1].default_value = rz
    links.new(dz.outputs["Value"], dz_s.inputs[0])

    comb = add_node(nt, "ShaderNodeCombineXYZ", (loc_x + 300, loc_y))
    links.new(dx_s.outputs["Value"], comb.inputs["X"])
    links.new(dz_s.outputs["Value"], comb.inputs["Y"])

    dist = add_node(nt, "ShaderNodeVectorMath", (loc_x + 450, loc_y))
    dist.operation = "LENGTH"
    links.new(comb.outputs["Vector"], dist.inputs[0])

    mr = add_node(nt, "ShaderNodeMapRange", (loc_x + 600, loc_y), label)
    mr.inputs["From Min"].default_value = 0.15
    mr.inputs["From Max"].default_value = 1.0
    mr.inputs["To Min"].default_value = weight
    mr.inputs["To Max"].default_value = 0.0
    links.new(dist.outputs["Value"], mr.inputs["Value"])
    return mr.outputs["Result"]


def build_door_peeling_paint_material(name="Mat_Door_WeatheredWhite", horizontal=False):
    """Hero weathered white painted wooden door closely matching 02-door-closeup.png:
    - Fiber-following anisotropic wood grain & paint peeling (horizontal=True for horizontal rails,
      lintel & top casings -> chips run horizontally along X; horizontal=False for vertical stiles,
      jambs & panels -> chips run vertically along Z!)
    - Crisp subtle 3D physical paint-coat depth: beveled lifted paint-chip bump step, recessed bare-wood
      splintered fiber relief, darkened undercut shadow rim, hairline crazing, and crevice AO!"""
    mat = new_mat(name)
    nt = mat.node_tree
    links = nt.links

    out = add_node(nt, "ShaderNodeOutputMaterial", (1450, 0))
    bsdf = add_node(nt, "ShaderNodeBsdfPrincipled", (1120, 0))
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tex_coord = add_node(nt, "ShaderNodeTexCoord", (-1700, 0))
    sep = add_node(nt, "ShaderNodeSeparateXYZ", (-1460, -520))
    links.new(tex_coord.outputs["Object"], sep.inputs["Vector"])

    # --- 1. Directional Exposed Bare Timber Grain (follows wood fiber along X on horizontal rails, Z on vertical!) ---
    map_grain = add_node(nt, "ShaderNodeMapping", (-1300, 360), "WoodGrainMap")
    map_grain.inputs["Scale"].default_value = (1.35, 22.0, 22.0) if horizontal else (22.0, 22.0, 1.35)
    links.new(tex_coord.outputs["Object"], map_grain.inputs["Vector"])

    noise_grain = add_node(nt, "ShaderNodeTexNoise", (-1040, 360), "WoodGrain")
    noise_grain.inputs["Scale"].default_value = 4.4
    noise_grain.inputs["Detail"].default_value = 12.0
    noise_grain.inputs["Roughness"].default_value = 0.70
    noise_grain.inputs["Distortion"].default_value = 0.75
    links.new(map_grain.outputs["Vector"], noise_grain.inputs["Vector"])

    ramp_wood = add_node(nt, "ShaderNodeValToRGB", (-720, 380), "RawWoodColor")
    set_color_ramp(ramp_wood, [
        (0.16, (0.09, 0.055, 0.028, 1.0)),  # deep splintered wood fissures
        (0.42, (0.28, 0.170, 0.080, 1.0)),  # warm aged cedar-ochre
        (0.70, (0.48, 0.325, 0.168, 1.0)),  # sunlit bare ochre timber (02-door-closeup.png!)
        (0.92, (0.40, 0.315, 0.225, 1.0)),  # sun-bleached dry grey-tan fibers
    ])
    links.new(noise_grain.outputs["Fac"], ramp_wood.inputs["Fac"])

    # --- 2. Art-Directed Peeling Zones (matches details-04.png, details-05.png & 02-door-closeup.png!) ---
    # Keeps bottom frame & top-left frame predominantly white paint with delicate fiber chips,
    # concentrating heavier bare-wood exposure on the lower-right panel & lower-right frame!
    zones = [
        # (cx, cz, rx, rz, weight, label)
        # --- Door Leaf zones ---
        ( 0.25, 0.44, 0.28, 0.44, 0.25, "Leaf_LowerRightPatch"),   # iconic big jagged lower-right panel patch
        (-0.27, 0.42, 0.18, 0.30, 0.12, "Leaf_LowerLeftEdge"),     # lower-left panel subtle flaking
        (-0.28, 1.28, 0.18, 0.25, 0.13, "Leaf_MidLeftLower"),      # mid-left panel subtle bare wood
        ( 0.24, 1.07, 0.34, 0.13, 0.16, "Leaf_LockRailRight"),     # lock rail right horizontal fiber chips
        (-0.02, 1.83, 0.44, 0.11, 0.15, "Leaf_UpperCrossRail"),    # upper cross-rail subtle horizontal chips
        ( 0.22, 2.15, 0.30, 0.13, 0.13, "Leaf_TopRightPanel"),     # top-right panel & top rail subtle chips
        # --- Outer Frame & Casing zones (clean white paint + delicate fiber chipping per details-05.png!) ---
        ( 0.58, 0.62, 0.14, 0.54, 0.22, "Frame_RightLowStrip"),    # lower-right frame bare wood strip
        ( 0.58, 1.62, 0.14, 0.42, 0.17, "Frame_RightUpperStrip"),  # upper-right frame vertical fiber wear
        ( 0.54, 2.28, 0.16, 0.16, 0.14, "Frame_TopRightCorner"),   # top-right subtle corner wear
        (-0.56, 2.34, 0.20, 0.14, 0.09, "Frame_TopLeftCorner"),    # top-left: mostly white paint + fine fiber chips!
        (-0.58, 1.78, 0.13, 0.38, 0.11, "Frame_LeftUpperStrip"),   # upper-left subtle vertical fiber streaks
        (-0.58, 1.08, 0.13, 0.30, 0.12, "Frame_LeftMidKnob"),      # subtle wear beside rusted brass hardware
        (-0.58, 0.36, 0.14, 0.30, 0.13, "Frame_LeftLowerRubble"),  # lower-left subtle wear above brick wall
        ( 0.02, 2.35, 0.50, 0.11, 0.09, "Frame_TopLintelBand"),    # top lintel: clean white with fine horizontal fiber chips!
    ]
    zone_outs = []
    for z_i, (cx, cz, rx, rz, wt, lbl) in enumerate(zones):
        zone_outs.append(_add_radial_patch_bias(nt, links, sep, cx, cz, rx, rz, wt, -1350, -340 - z_i * 155, lbl))

    # Bottom rail & threshold: subtle horizontal fiber-chipped streaks (mostly white paint per details-04.png!)
    bias_bot = add_node(nt, "ShaderNodeMapRange", (-680, -2560), "BottomRailWear")
    bias_bot.inputs["From Min"].default_value = 0.03
    bias_bot.inputs["From Max"].default_value = 0.22
    bias_bot.inputs["To Min"].default_value = 0.115
    bias_bot.inputs["To Max"].default_value = 0.0
    links.new(sep.outputs["Z"], bias_bot.inputs["Value"])
    zone_outs.append(bias_bot.outputs["Result"])

    # Gentle outer frame perimeter fiber wear
    abs_x = add_node(nt, "ShaderNodeMath", (-1020, -2740))
    abs_x.operation = "ABSOLUTE"
    links.new(sep.outputs["X"], abs_x.inputs[0])

    frame_perim = add_node(nt, "ShaderNodeMapRange", (-820, -2740), "OuterFramePerimWear")
    frame_perim.inputs["From Min"].default_value = 0.50
    frame_perim.inputs["From Max"].default_value = 0.62
    frame_perim.inputs["To Min"].default_value = 0.0
    frame_perim.inputs["To Max"].default_value = 0.08
    links.new(abs_x.outputs["Value"], frame_perim.inputs["Value"])
    zone_outs.append(frame_perim.outputs["Result"])

    cur_max = zone_outs[0]
    for idx_m in range(1, len(zone_outs)):
        mx = add_node(nt, "ShaderNodeMath", (-380 + (idx_m % 3) * 140, -420 - idx_m * 110))
        mx.operation = "MAXIMUM"
        links.new(cur_max, mx.inputs[0])
        links.new(zone_outs[idx_m], mx.inputs[1])
        cur_max = mx.outputs["Value"]
    bias_all_out = cur_max

    # Fine anisotropic wood-fiber peeling noise:
    # horizontal=True -> fine horizontal fiber chips along X; horizontal=False -> fine vertical fiber chips along Z!
    map_peel = add_node(nt, "ShaderNodeMapping", (-1300, -20), "PeelMap")
    map_peel.inputs["Scale"].default_value = (1.25, 8.4, 8.4) if horizontal else (8.4, 8.4, 1.25)
    links.new(tex_coord.outputs["Object"], map_peel.inputs["Vector"])

    noise_peel_large = add_node(nt, "ShaderNodeTexNoise", (-1040, 20), "PeelLarge")
    noise_peel_large.inputs["Scale"].default_value = 3.0
    noise_peel_large.inputs["Detail"].default_value = 12.0
    noise_peel_large.inputs["Roughness"].default_value = 0.76
    noise_peel_large.inputs["Distortion"].default_value = 0.24
    links.new(map_peel.outputs["Vector"], noise_peel_large.inputs["Vector"])

    noise_peel_fine = add_node(nt, "ShaderNodeTexNoise", (-1040, -150), "PeelFine")
    noise_peel_fine.inputs["Scale"].default_value = 15.0
    noise_peel_fine.inputs["Detail"].default_value = 10.0
    noise_peel_fine.inputs["Roughness"].default_value = 0.76
    links.new(map_peel.outputs["Vector"], noise_peel_fine.inputs["Vector"])

    mul_fine = add_node(nt, "ShaderNodeMath", (-800, -150))
    mul_fine.operation = "MULTIPLY"
    mul_fine.inputs[1].default_value = 0.30
    links.new(noise_peel_fine.outputs["Fac"], mul_fine.inputs[0])

    mix_peel = add_node(nt, "ShaderNodeMath", (-580, -40))
    mix_peel.operation = "MULTIPLY_ADD"
    mix_peel.inputs[1].default_value = 0.70
    links.new(noise_peel_large.outputs["Fac"], mix_peel.inputs[0])
    links.new(mul_fine.outputs["Value"], mix_peel.inputs[2])

    peel_field = add_node(nt, "ShaderNodeMath", (-160, -80), "PeelField")
    peel_field.operation = "ADD"
    links.new(mix_peel.outputs["Value"], peel_field.inputs[0])
    links.new(bias_all_out, peel_field.inputs[1])

    # Crisp peeling mask: 0 = intact aged white paint, 1 = bare weathered chipped wood
    ramp_peel = add_node(nt, "ShaderNodeValToRGB", (80, -80), "PeelMask")
    set_color_ramp(ramp_peel, [
        (0.645, (0.0, 0.0, 0.0, 1.0)),
        (0.660, (1.0, 1.0, 1.0, 1.0)),
    ])
    links.new(peel_field.outputs["Value"], ramp_peel.inputs["Fac"])

    # Beveled physical height profile for crisp raised paint-coat thickness & recessed chipped wood depth!
    ramp_depth = add_node(nt, "ShaderNodeValToRGB", (80, -480), "PeelDepthProfile")
    set_color_ramp(ramp_depth, [
        (0.630, (1.00, 1.00, 1.00, 1.0)),  # raised intact paint surface
        (0.646, (1.00, 1.00, 1.00, 1.0)),  # curled/thick paint lip edge
        (0.658, (0.28, 0.28, 0.28, 1.0)),  # crisp shadowed step drop onto bare wood!
        (0.680, (0.00, 0.00, 0.00, 1.0)),  # slightly deeper weathered recessed timber
    ])
    links.new(peel_field.outputs["Value"], ramp_depth.inputs["Fac"])

    # Lifted-flake dark edge crevice shadow right along the peeling paint rim
    ramp_rim = add_node(nt, "ShaderNodeValToRGB", (80, -300), "PeelRimShadow")
    set_color_ramp(ramp_rim, [
        (0.625, (1.0, 1.0, 1.0, 1.0)),
        (0.649, (0.28, 0.22, 0.16, 1.0)),  # deeper physical undercut shadow along chipped paint lip!
        (0.672, (1.0, 1.0, 1.0, 1.0)),
    ])
    links.new(peel_field.outputs["Value"], ramp_rim.inputs["Fac"])

    # --- 3. Directional Hairline Paint Crackle / Alligatoring & Subtle Weathering Streaks ---
    map_crackle = add_node(nt, "ShaderNodeMapping", (-1040, 620), "PaintCrackleMap")
    map_crackle.inputs["Scale"].default_value = (4.2, 20.0, 20.0) if horizontal else (20.0, 20.0, 4.2)
    links.new(tex_coord.outputs["Object"], map_crackle.inputs["Vector"])

    vor_crackle = add_node(nt, "ShaderNodeTexVoronoi", (-780, 620), "PaintCrackle")
    vor_crackle.feature = "DISTANCE_TO_EDGE"
    vor_crackle.inputs["Scale"].default_value = 2.8
    links.new(map_crackle.outputs["Vector"], vor_crackle.inputs["Vector"])

    ramp_crackle = add_node(nt, "ShaderNodeValToRGB", (-520, 620), "HairlineCracks")
    set_color_ramp(ramp_crackle, [
        (0.000, (0.62, 0.64, 0.66, 1.0)),  # faint weathered micro-cracks in old paint
        (0.035, (1.00, 1.00, 1.00, 1.0)),
    ])
    links.new(vor_crackle.outputs["Distance"], ramp_crackle.inputs["Fac"])

    # Paint surface mottling + subtle dusty blue-grey panel crevice AO
    noise_dirt = add_node(nt, "ShaderNodeTexNoise", (-520, 820), "PaintDirt")
    noise_dirt.inputs["Scale"].default_value = 4.5
    noise_dirt.inputs["Detail"].default_value = 8.0
    noise_dirt.inputs["Roughness"].default_value = 0.62
    links.new(tex_coord.outputs["Object"], noise_dirt.inputs["Vector"])

    ramp_paint = add_node(nt, "ShaderNodeValToRGB", (-260, 820), "PaintTint")
    set_color_ramp(ramp_paint, [
        (0.20, (0.83, 0.86, 0.87, 1.0)),  # weathered dusty off-white
        (0.52, (0.95, 0.96, 0.94, 1.0)),  # luminous aged cream-white paint
        (0.86, (0.99, 0.99, 0.97, 1.0)),  # sunlit bright white highlight
    ])
    links.new(noise_dirt.outputs["Fac"], ramp_paint.inputs["Fac"])

    mix_crackle_col = add_node(nt, "ShaderNodeMix", (-20, 740), "ApplyCrackle")
    mix_crackle_col.data_type = "RGBA"
    mix_crackle_col.blend_type = "MULTIPLY"
    mix_crackle_col.inputs["Factor"].default_value = 0.35
    links.new(ramp_paint.outputs["Color"], mix_crackle_col.inputs["A"])
    links.new(ramp_crackle.outputs["Color"], mix_crackle_col.inputs["B"])

    ao = add_node(nt, "ShaderNodeAmbientOcclusion", (-260, 1000))
    ao.samples = 8
    ao.inputs["Distance"].default_value = 0.085
    links.new(mix_crackle_col.outputs["Result"], ao.inputs["Color"])

    mix_ao = add_node(nt, "ShaderNodeMix", (180, 720), "PaintAO")
    mix_ao.data_type = "RGBA"
    mix_ao.blend_type = "MULTIPLY"
    mix_ao.inputs["Factor"].default_value = 0.30
    links.new(mix_crackle_col.outputs["Result"], mix_ao.inputs["A"])
    links.new(ao.outputs["AO"], mix_ao.inputs["B"])

    # Combine aged white paint + bare weathered timber
    mix_col = add_node(nt, "ShaderNodeMix", (420, 320), "PaintVsWood")
    mix_col.data_type = "RGBA"
    links.new(ramp_peel.outputs["Color"], mix_col.inputs["Factor"])
    links.new(mix_ao.outputs["Result"], mix_col.inputs["A"])
    links.new(ramp_wood.outputs["Color"], mix_col.inputs["B"])

    # Multiply crisp curled paint-lip shadow rim along every flake boundary!
    mix_rim = add_node(nt, "ShaderNodeMix", (640, 260), "ApplyPeelRim")
    mix_rim.data_type = "RGBA"
    mix_rim.blend_type = "MULTIPLY"
    mix_rim.inputs["Factor"].default_value = 0.85
    links.new(mix_col.outputs["Result"], mix_rim.inputs["A"])
    links.new(ramp_rim.outputs["Color"], mix_rim.inputs["B"])

    # Subtle waterline moisture darkening along bottom 14cm
    map_wet = add_node(nt, "ShaderNodeMapRange", (340, -520), "WaterWick")
    map_wet.inputs["From Min"].default_value = 0.02
    map_wet.inputs["From Max"].default_value = 0.15
    map_wet.inputs["To Min"].default_value = 0.62
    map_wet.inputs["To Max"].default_value = 1.0
    links.new(sep.outputs["Z"], map_wet.inputs["Value"])

    mix_wet = add_node(nt, "ShaderNodeMix", (860, 220), "ApplyWetness")
    mix_wet.data_type = "RGBA"
    mix_wet.blend_type = "MULTIPLY"
    mix_wet.inputs["Factor"].default_value = 0.48
    links.new(mix_rim.outputs["Result"], mix_wet.inputs["A"])
    links.new(map_wet.outputs["Result"], mix_wet.inputs["B"])

    # Subtle ambient-occlusion dust & weather grime inside carved 6-panel ovolo coves & frame rabbets!
    ao_door = add_node(nt, "ShaderNodeAmbientOcclusion", (740, 380), "PanelCreviceAO")
    ao_door.samples = 3
    ao_door.inputs["Distance"].default_value = 0.085
    cr_ao_d = add_node(nt, "ShaderNodeValToRGB", (920, 380))
    set_color_ramp(cr_ao_d, [
        (0.25, (0.58, 0.62, 0.65, 1.0)),  # cool weathered dust inside deep ovolo panel moldings
        (0.92, (1.00, 1.00, 1.00, 1.0)),
    ])
    links.new(ao_door.outputs["AO"], cr_ao_d.inputs["Fac"])

    mix_ao_d = add_node(nt, "ShaderNodeMix", (1040, 220), "ApplyDoorAO")
    mix_ao_d.data_type = "RGBA"
    mix_ao_d.blend_type = "MULTIPLY"
    mix_ao_d.inputs["Factor"].default_value = 0.68
    links.new(mix_wet.outputs["Result"], mix_ao_d.inputs["A"])
    links.new(cr_ao_d.outputs["Color"], mix_ao_d.inputs["B"])
    links.new(mix_ao_d.outputs["Result"], bsdf.inputs["Base Color"])

    # Roughness: aged paint (0.42..0.56), bare dry rough wood (0.88)
    map_rough = add_node(nt, "ShaderNodeMapRange", (640, 20), "RoughPaintWood")
    map_rough.inputs["From Min"].default_value = 0.0
    map_rough.inputs["From Max"].default_value = 1.0
    map_rough.inputs["To Min"].default_value = 0.44
    map_rough.inputs["To Max"].default_value = 0.89
    links.new(ramp_peel.outputs["Color"], map_rough.inputs["Value"])
    links.new(map_rough.outputs["Result"], bsdf.inputs["Roughness"])

    # Multi-layer physical bump: deep splintered wood grain + hairline paint crazing + crisp 3D paint-coat step depth!
    bump_grain = add_node(nt, "ShaderNodeBump", (520, -340), "GrainBump")
    bump_grain.inputs["Strength"].default_value = 0.36
    bump_grain.inputs["Distance"].default_value = 0.007
    links.new(noise_grain.outputs["Fac"], bump_grain.inputs["Height"])

    bump_crackle = add_node(nt, "ShaderNodeBump", (700, -300), "CrackleBump")
    bump_crackle.inputs["Strength"].default_value = 0.22
    bump_crackle.inputs["Distance"].default_value = 0.004
    links.new(ramp_crackle.outputs["Color"], bump_crackle.inputs["Height"])
    links.new(bump_grain.outputs["Normal"], bump_crackle.inputs["Normal"])

    bump_peel = add_node(nt, "ShaderNodeBump", (880, -220), "PeelStepBump")
    bump_peel.inputs["Strength"].default_value = 0.96
    bump_peel.inputs["Distance"].default_value = 0.012
    links.new(ramp_depth.outputs["Color"], bump_peel.inputs["Height"])
    links.new(bump_crackle.outputs["Normal"], bump_peel.inputs["Normal"])
    links.new(bump_peel.outputs["Normal"], bsdf.inputs["Normal"])

    return mat


def build_brass_knob_material():
    """Weathered antique brass doorknob & keyhole escutcheon with tarnished oxidized bronze patina
    and subtle flaky dark-reddish rust corrosion settling in crevices & pitted spots!"""
    mat = new_mat("Mat_AgedBrass")
    nt = mat.node_tree
    links = nt.links
    out = add_node(nt, "ShaderNodeOutputMaterial", (960, 0))
    bsdf = add_node(nt, "ShaderNodeBsdfPrincipled", (660, 0))
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    geom = add_node(nt, "ShaderNodeNewGeometry", (-720, 0))
    noise = add_node(nt, "ShaderNodeTexNoise", (-440, 180))
    noise.inputs["Scale"].default_value = 24.0
    noise.inputs["Detail"].default_value = 9.0
    noise.inputs["Roughness"].default_value = 0.68
    links.new(geom.outputs["Position"], noise.inputs["Vector"])

    # Patchy corrosion / rust spotting on weathered outdoor hardware
    n_rust = add_node(nt, "ShaderNodeTexNoise", (-440, -120))
    n_rust.inputs["Scale"].default_value = 34.0
    n_rust.inputs["Detail"].default_value = 11.0
    n_rust.inputs["Roughness"].default_value = 0.78
    n_rust.inputs["Distortion"].default_value = 0.25
    links.new(geom.outputs["Position"], n_rust.inputs["Vector"])

    cr_brass = add_node(nt, "ShaderNodeValToRGB", (-140, 200))
    set_color_ramp(cr_brass, [
        (0.22, (0.30, 0.19, 0.07, 1.0)),  # dark tarnished bronze
        (0.60, (0.72, 0.52, 0.18, 1.0)),  # aged warm antique brass
        (0.88, (0.88, 0.70, 0.30, 1.0)),  # worn rubbed brass highlight
    ])
    links.new(noise.outputs["Fac"], cr_brass.inputs["Fac"])

    # Rust mask: sparse oxidized reddish-umber rust pits + crevice corrosion via AO
    ao = add_node(nt, "ShaderNodeAmbientOcclusion", (-440, -340))
    ao.samples = 8
    ao.inputs["Distance"].default_value = 0.035

    inv_ao = add_node(nt, "ShaderNodeMath", (-220, -340))
    inv_ao.operation = "SUBTRACT"
    inv_ao.inputs[0].default_value = 1.0
    links.new(ao.outputs["AO"], inv_ao.inputs[1])

    add_r = add_node(nt, "ShaderNodeMath", (-40, -180))
    add_r.operation = "MULTIPLY_ADD"
    add_r.inputs[1].default_value = 0.45
    links.new(inv_ao.outputs["Value"], add_r.inputs[0])
    links.new(n_rust.outputs["Fac"], add_r.inputs[2])

    cr_rmask = add_node(nt, "ShaderNodeValToRGB", (140, -160))
    set_color_ramp(cr_rmask, [
        (0.56, (0.0, 0.0, 0.0, 1.0)),
        (0.72, (0.82, 0.82, 0.82, 1.0)),
    ])
    links.new(add_r.outputs["Value"], cr_rmask.inputs["Fac"])

    mix_col = add_node(nt, "ShaderNodeMix", (380, 160))
    mix_col.data_type = "RGBA"
    links.new(cr_rmask.outputs["Color"], mix_col.inputs["Factor"])
    links.new(cr_brass.outputs["Color"], mix_col.inputs["A"])
    mix_col.inputs["B"].default_value = (0.19, 0.075, 0.035, 1.0)  # oxidized reddish-brown rust patina!
    links.new(mix_col.outputs["Result"], bsdf.inputs["Base Color"])

    # Metallic drops on crusty rust spots (0.90 -> 0.18), roughness rises (0.24 -> 0.84)
    mr_met = add_node(nt, "ShaderNodeMapRange", (380, -20))
    mr_met.inputs["To Min"].default_value = 0.90
    mr_met.inputs["To Max"].default_value = 0.18
    links.new(cr_rmask.outputs["Color"], mr_met.inputs["Value"])
    links.new(mr_met.outputs["Result"], bsdf.inputs["Metallic"])

    mr_rough = add_node(nt, "ShaderNodeMapRange", (380, -200))
    mr_rough.inputs["To Min"].default_value = 0.24
    mr_rough.inputs["To Max"].default_value = 0.84
    links.new(cr_rmask.outputs["Color"], mr_rough.inputs["Value"])
    links.new(mr_rough.outputs["Result"], bsdf.inputs["Roughness"])

    bump = add_node(nt, "ShaderNodeBump", (420, -360))
    bump.inputs["Strength"].default_value = 0.26
    bump.inputs["Distance"].default_value = 0.003
    links.new(cr_rmask.outputs["Color"], bump.inputs["Height"])
    links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def build_brick_material():
    """Highly weathered, imperfect, multi-colored ruined clay bricks (matches 02-door-closeup.png):
    - Wide natural hue/value spread per brick: dark burnt-umber, dusty brown-maroon, muted terracotta,
      faded pale salmon-clay, and blotchy pale dried mortar/cement smears + mossy waterline!"""
    mat = new_mat("Mat_WeatheredBrick")
    nt = mat.node_tree
    links = nt.links
    out = add_node(nt, "ShaderNodeOutputMaterial", (1120, 0))
    bsdf = add_node(nt, "ShaderNodeBsdfPrincipled", (820, 0))
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    geom = add_node(nt, "ShaderNodeNewGeometry", (-880, 0))
    obj_info = add_node(nt, "ShaderNodeObjectInfo", (-880, 260))

    # Fine gritty clay porosity & soot variation
    noise = add_node(nt, "ShaderNodeTexNoise", (-600, 40))
    noise.inputs["Scale"].default_value = 18.0
    noise.inputs["Detail"].default_value = 12.0
    noise.inputs["Roughness"].default_value = 0.78
    links.new(geom.outputs["Position"], noise.inputs["Vector"])

    # Clinging dusty pale mortar/plaster smears across the brick pile
    noise_mortar = add_node(nt, "ShaderNodeTexNoise", (-600, -180), "MortarSmears")
    noise_mortar.inputs["Scale"].default_value = 6.5
    noise_mortar.inputs["Detail"].default_value = 9.0
    noise_mortar.inputs["Roughness"].default_value = 0.72
    links.new(geom.outputs["Position"], noise_mortar.inputs["Vector"])

    mul_r = add_node(nt, "ShaderNodeMath", (-560, 260))
    mul_r.operation = "MULTIPLY"
    mul_r.inputs[1].default_value = 0.62
    links.new(obj_info.outputs["Random"], mul_r.inputs[0])

    add_rand = add_node(nt, "ShaderNodeMath", (-340, 160))
    add_rand.operation = "MULTIPLY_ADD"
    add_rand.inputs[1].default_value = 0.38
    links.new(noise.outputs["Fac"], add_rand.inputs[0])
    links.new(mul_r.outputs["Value"], add_rand.inputs[2])

    # Fired red-clay brick palette (details-06.png): warm weathered terracotta-red / burnt-sienna clay
    # with natural per-brick firing variation and warm sunlit dusty-clay tones (not overly dark chocolate).
    cr = add_node(nt, "ShaderNodeValToRGB", (-100, 180))
    set_color_ramp(cr, [
        (0.10, (0.175, 0.062, 0.036, 1.0)),  # darker burnt red-brown fired brick
        (0.38, (0.285, 0.102, 0.056, 1.0)),  # classic weathered terracotta-red brick
        (0.68, (0.375, 0.150, 0.084, 1.0)),  # warm sunlit sienna brick clay
        (0.92, (0.435, 0.210, 0.130, 1.0)),  # dusty sun-faded brick-ochre highlight
    ])
    links.new(add_rand.outputs["Value"], cr.inputs["Fac"])

    # GRAINY fired-clay speckle: medium sandy grog + tiny dark iron/soot pores + pale quartz grains like real brick!
    grain_med = add_node(nt, "ShaderNodeTexNoise", (-600, 320), "BrickMediumGrain")
    grain_med.inputs["Scale"].default_value = 95.0
    grain_med.inputs["Detail"].default_value = 10.0
    grain_med.inputs["Roughness"].default_value = 0.80
    links.new(geom.outputs["Position"], grain_med.inputs["Vector"])

    grain = add_node(nt, "ShaderNodeTexNoise", (-600, 480), "BrickGrainSpeckle")
    grain.inputs["Scale"].default_value = 260.0
    grain.inputs["Detail"].default_value = 4.0
    grain.inputs["Roughness"].default_value = 0.65
    links.new(geom.outputs["Position"], grain.inputs["Vector"])

    vor = add_node(nt, "ShaderNodeTexVoronoi", (-600, 640), "BrickPits")
    vor.inputs["Scale"].default_value = 185.0
    links.new(geom.outputs["Position"], vor.inputs["Vector"])

    cr_dark_spk = add_node(nt, "ShaderNodeValToRGB", (-340, 560), "DarkSpeckMask")
    set_color_ramp(cr_dark_spk, [
        (0.0, (0.82, 0.82, 0.82, 1.0)),
        (0.14, (0.0, 0.0, 0.0, 1.0)),
    ])
    links.new(vor.outputs["Distance"], cr_dark_spk.inputs["Fac"])

    cr_light_spk = add_node(nt, "ShaderNodeValToRGB", (-340, 400), "LightGrainMask")
    set_color_ramp(cr_light_spk, [
        (0.56, (0.0, 0.0, 0.0, 1.0)),
        (0.72, (0.65, 0.65, 0.65, 1.0)),
    ])
    links.new(grain.outputs["Fac"], cr_light_spk.inputs["Fac"])

    mix_spk_d = add_node(nt, "ShaderNodeMix", (-20, 420), "BrickDarkSpecks")
    mix_spk_d.data_type = "RGBA"
    links.new(cr_dark_spk.outputs["Color"], mix_spk_d.inputs["Factor"])
    links.new(cr.outputs["Color"], mix_spk_d.inputs["A"])
    mix_spk_d.inputs["B"].default_value = (0.075, 0.032, 0.022, 1.0)

    mix_spk_l = add_node(nt, "ShaderNodeMix", (80, 300), "BrickLightGrains")
    mix_spk_l.data_type = "RGBA"
    links.new(cr_light_spk.outputs["Color"], mix_spk_l.inputs["Factor"])
    links.new(mix_spk_d.outputs["Result"], mix_spk_l.inputs["A"])
    mix_spk_l.inputs["B"].default_value = (0.50, 0.30, 0.20, 1.0)

    # Sparse patchy grey cement residue clinging onto bricks (mostly near the joints, NOT pale blotches)
    cr_ms = add_node(nt, "ShaderNodeValToRGB", (-260, -160))
    set_color_ramp(cr_ms, [
        (0.64, (0.0, 0.0, 0.0, 1.0)),
        (0.78, (0.80, 0.80, 0.80, 1.0)),
    ])
    links.new(noise_mortar.outputs["Fac"], cr_ms.inputs["Fac"])

    mix_mortar = add_node(nt, "ShaderNodeMix", (160, 160), "BrickPlusMortarDust")
    mix_mortar.data_type = "RGBA"
    links.new(cr_ms.outputs["Color"], mix_mortar.inputs["Factor"])
    links.new(mix_spk_l.outputs["Result"], mix_mortar.inputs["A"])
    mix_mortar.inputs["B"].default_value = (0.46, 0.46, 0.44, 1.0)  # grey cement smudges

    # Earthy brown dirt, dried mud & silt stains clinging onto bricks & crevices!
    noise_dirt = add_node(nt, "ShaderNodeTexNoise", (-480, -340), "BrickDirtNoise")
    noise_dirt.inputs["Scale"].default_value = 9.5
    noise_dirt.inputs["Detail"].default_value = 10.0
    noise_dirt.inputs["Roughness"].default_value = 0.78
    links.new(geom.outputs["Position"], noise_dirt.inputs["Vector"])

    cr_dirt = add_node(nt, "ShaderNodeValToRGB", (-200, -340), "BrickDirtMask")
    set_color_ramp(cr_dirt, [
        (0.52, (0.0, 0.0, 0.0, 1.0)),
        (0.74, (0.55, 0.55, 0.55, 1.0)),
    ])
    links.new(noise_dirt.outputs["Fac"], cr_dirt.inputs["Fac"])

    mix_dirt = add_node(nt, "ShaderNodeMix", (260, 160), "BrickPlusDirt")
    mix_dirt.data_type = "RGBA"
    links.new(cr_dirt.outputs["Color"], mix_dirt.inputs["Factor"])
    links.new(mix_mortar.outputs["Result"], mix_dirt.inputs["A"])
    mix_dirt.inputs["B"].default_value = (0.145, 0.112, 0.076, 1.0)  # earthy brown soil & mud grime!

    # Crevice darkening via AO so stacked bricks have realistic deep dark shadow gaps!
    ao = add_node(nt, "ShaderNodeAmbientOcclusion", (240, 380))
    ao.samples = 8
    ao.inputs["Distance"].default_value = 0.09
    links.new(mix_dirt.outputs["Result"], ao.inputs["Color"])

    mix_ao = add_node(nt, "ShaderNodeMix", (440, 200))
    mix_ao.data_type = "RGBA"
    mix_ao.blend_type = "MULTIPLY"
    mix_ao.inputs["Factor"].default_value = 0.58
    links.new(mix_dirt.outputs["Result"], mix_ao.inputs["A"])
    links.new(ao.outputs["AO"], mix_ao.inputs["B"])

    # Waterline wetness darkening + algae tint near Z = 0
    sep = add_node(nt, "ShaderNodeSeparateXYZ", (-560, -480))
    links.new(geom.outputs["Position"], sep.inputs["Vector"])

    wet_col = add_node(nt, "ShaderNodeMapRange", (-120, -460))
    wet_col.inputs["From Min"].default_value = -0.02
    wet_col.inputs["From Max"].default_value = 0.09
    wet_col.inputs["To Min"].default_value = 0.36
    wet_col.inputs["To Max"].default_value = 1.0
    links.new(sep.outputs["Z"], wet_col.inputs["Value"])

    mix_wet = add_node(nt, "ShaderNodeMix", (620, 160))
    mix_wet.data_type = "RGBA"
    mix_wet.blend_type = "MULTIPLY"
    mix_wet.inputs["Factor"].default_value = 0.72
    links.new(mix_ao.outputs["Result"], mix_wet.inputs["A"])
    links.new(wet_col.outputs["Result"], mix_wet.inputs["B"])
    links.new(mix_wet.outputs["Result"], bsdf.inputs["Base Color"])

    wet_rough = add_node(nt, "ShaderNodeMapRange", (460, -100))
    wet_rough.inputs["From Min"].default_value = -0.02
    wet_rough.inputs["From Max"].default_value = 0.10
    wet_rough.inputs["To Min"].default_value = 0.24
    wet_rough.inputs["To Max"].default_value = 0.92
    links.new(sep.outputs["Z"], wet_rough.inputs["Value"])
    links.new(wet_rough.outputs["Result"], bsdf.inputs["Roughness"])

    # Fine chipped clay pitting + rough sandy brick grain bump (medium clay grit + fine pores)
    bump = add_node(nt, "ShaderNodeBump", (560, -280))
    bump.inputs["Strength"].default_value = 0.58
    bump.inputs["Distance"].default_value = 0.005
    links.new(grain_med.outputs["Fac"], bump.inputs["Height"])

    bump_grain = add_node(nt, "ShaderNodeBump", (700, -380), "BrickGrainBump")
    bump_grain.inputs["Strength"].default_value = 0.55
    bump_grain.inputs["Distance"].default_value = 0.0020
    links.new(vor.outputs["Distance"], bump_grain.inputs["Height"])
    links.new(bump.outputs["Normal"], bump_grain.inputs["Normal"])
    links.new(bump_grain.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def build_brick_cement_material():
    """Light grey sandy cement mortar between the stacked bricks (details-06.png): pale cool-warm grey
    with fine sand grain, crevice AO darkening, and a gritty matte bump."""
    mat = new_mat("Mat_BrickCement")
    nt = mat.node_tree
    links = nt.links
    out = add_node(nt, "ShaderNodeOutputMaterial", (880, 0))
    bsdf = add_node(nt, "ShaderNodeBsdfPrincipled", (580, 0))
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    geom = add_node(nt, "ShaderNodeNewGeometry", (-620, 0))
    n1 = add_node(nt, "ShaderNodeTexNoise", (-360, 140))
    n1.inputs["Scale"].default_value = 28.0
    n1.inputs["Detail"].default_value = 9.0
    n1.inputs["Roughness"].default_value = 0.72
    links.new(geom.outputs["Position"], n1.inputs["Vector"])

    cr = add_node(nt, "ShaderNodeValToRGB", (-80, 160))
    set_color_ramp(cr, [
        (0.22, (0.26, 0.26, 0.25, 1.0)),   # damp shaded cement
        (0.55, (0.40, 0.40, 0.385, 1.0)),  # weathered grey Portland cement
        (0.86, (0.52, 0.51, 0.485, 1.0)),  # dry sunlit cement highlight
    ])
    links.new(n1.outputs["Fac"], cr.inputs["Fac"])

    sand = add_node(nt, "ShaderNodeTexVoronoi", (-360, -160), "CementSand")
    sand.inputs["Scale"].default_value = 280.0
    links.new(geom.outputs["Position"], sand.inputs["Vector"])

    cr_s = add_node(nt, "ShaderNodeValToRGB", (-80, -140))
    set_color_ramp(cr_s, [
        (0.0, (0.55, 0.55, 0.55, 1.0)),
        (0.14, (0.0, 0.0, 0.0, 1.0)),
    ])
    links.new(sand.outputs["Distance"], cr_s.inputs["Fac"])

    mix = add_node(nt, "ShaderNodeMix", (160, 120))
    mix.data_type = "RGBA"
    links.new(cr_s.outputs["Color"], mix.inputs["Factor"])
    links.new(cr.outputs["Color"], mix.inputs["A"])
    mix.inputs["B"].default_value = (0.20, 0.195, 0.185, 1.0)

    # Subtle AO crevice darkening where cement meets bricks
    ao = add_node(nt, "ShaderNodeAmbientOcclusion", (160, 320))
    ao.samples = 4
    ao.inputs["Distance"].default_value = 0.05
    mix_ao = add_node(nt, "ShaderNodeMix", (310, 160))
    mix_ao.data_type = "RGBA"
    mix_ao.blend_type = "MULTIPLY"
    mix_ao.inputs["Factor"].default_value = 0.45
    links.new(mix.outputs["Result"], mix_ao.inputs["A"])
    links.new(ao.outputs["AO"], mix_ao.inputs["B"])

    # Waterline damp darkening
    sep = add_node(nt, "ShaderNodeSeparateXYZ", (-360, -340))
    links.new(geom.outputs["Position"], sep.inputs["Vector"])
    wet = add_node(nt, "ShaderNodeMapRange", (-80, -340))
    wet.inputs["From Min"].default_value = -0.01
    wet.inputs["From Max"].default_value = 0.08
    wet.inputs["To Min"].default_value = 0.45
    wet.inputs["To Max"].default_value = 1.0
    links.new(sep.outputs["Z"], wet.inputs["Value"])
    mix_wet = add_node(nt, "ShaderNodeMix", (440, 120))
    mix_wet.data_type = "RGBA"
    mix_wet.blend_type = "MULTIPLY"
    mix_wet.inputs["Factor"].default_value = 0.8
    links.new(mix_ao.outputs["Result"], mix_wet.inputs["A"])
    links.new(wet.outputs["Result"], mix_wet.inputs["B"])
    links.new(mix_wet.outputs["Result"], bsdf.inputs["Base Color"])

    bsdf.inputs["Roughness"].default_value = 0.94
    bump = add_node(nt, "ShaderNodeBump", (340, -200))
    bump.inputs["Strength"].default_value = 0.55
    bump.inputs["Distance"].default_value = 0.0028
    links.new(sand.outputs["Distance"], bump.inputs["Height"])
    links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def build_mortar_rubble_material():
    """Crumbled dusty grey-beige concrete & dried mortar rubble lumps with dark moss stains."""
    mat = new_mat("Mat_MortarRubble")
    nt = mat.node_tree
    links = nt.links
    out = add_node(nt, "ShaderNodeOutputMaterial", (820, 0))
    bsdf = add_node(nt, "ShaderNodeBsdfPrincipled", (520, 0))
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    geom = add_node(nt, "ShaderNodeNewGeometry", (-620, 0))
    n1 = add_node(nt, "ShaderNodeTexNoise", (-360, 140))
    n1.inputs["Scale"].default_value = 14.0
    n1.inputs["Detail"].default_value = 10.0
    n1.inputs["Roughness"].default_value = 0.76
    links.new(geom.outputs["Position"], n1.inputs["Vector"])

    cr = add_node(nt, "ShaderNodeValToRGB", (-80, 160))
    set_color_ramp(cr, [
        (0.22, (0.24, 0.24, 0.21, 1.0)),  # damp shadowed cement
        (0.55, (0.50, 0.48, 0.42, 1.0)),  # weathered beige-grey mortar
        (0.84, (0.68, 0.65, 0.57, 1.0)),  # dry sunlit chalky lime mortar
    ])
    links.new(n1.outputs["Fac"], cr.inputs["Fac"])

    # Faint mossy/damp green patches
    n2 = add_node(nt, "ShaderNodeTexNoise", (-360, -140))
    n2.inputs["Scale"].default_value = 5.0
    n2.inputs["Detail"].default_value = 6.0
    links.new(geom.outputs["Position"], n2.inputs["Vector"])

    cr_m = add_node(nt, "ShaderNodeValToRGB", (-80, -140))
    set_color_ramp(cr_m, [
        (0.58, (0.0, 0.0, 0.0, 1.0)),
        (0.75, (0.50, 0.50, 0.50, 1.0)),
    ])
    links.new(n2.outputs["Fac"], cr_m.inputs["Fac"])

    mix = add_node(nt, "ShaderNodeMix", (240, 120))
    mix.data_type = "RGBA"
    links.new(cr_m.outputs["Color"], mix.inputs["Factor"])
    links.new(cr.outputs["Color"], mix.inputs["A"])
    mix.inputs["B"].default_value = (0.14, 0.22, 0.10, 1.0)
    links.new(mix.outputs["Result"], bsdf.inputs["Base Color"])

    bsdf.inputs["Roughness"].default_value = 0.90
    bump = add_node(nt, "ShaderNodeBump", (260, -180))
    bump.inputs["Strength"].default_value = 0.55
    bump.inputs["Distance"].default_value = 0.012
    links.new(n1.outputs["Fac"], bump.inputs["Height"])
    links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def build_resort_mahogany_material():
    """Aged maroon/mahogany painted wooden French doors seen inside the resort archways (08.png, 09-inside.png, 11.png)."""
    mat = new_mat("Mat_ResortMahogany")
    nt = mat.node_tree
    links = nt.links
    out = add_node(nt, "ShaderNodeOutputMaterial", (680, 0))
    bsdf = add_node(nt, "ShaderNodeBsdfPrincipled", (380, 0))
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    geom = add_node(nt, "ShaderNodeNewGeometry", (-380, 0))
    n = add_node(nt, "ShaderNodeTexNoise", (-140, 0))
    n.inputs["Scale"].default_value = 6.0
    n.inputs["Detail"].default_value = 8.0
    links.new(geom.outputs["Position"], n.inputs["Vector"])

    cr = add_node(nt, "ShaderNodeValToRGB", (100, 100))
    set_color_ramp(cr, [
        (0.25, (0.13, 0.045, 0.042, 1.0)),
        (0.65, (0.26, 0.088, 0.075, 1.0)),
        (0.90, (0.34, 0.165, 0.125, 1.0)),
    ])
    links.new(n.outputs["Fac"], cr.inputs["Fac"])
    links.new(cr.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.68
    return mat


def build_bronze_pipe_material():
    """Heavy oxidized brown/bronze industrial hot-spring thermal pipes with green moss
    on upward-facing surfaces (exact match to the thick pipes in 08.png, 11.png, 02-door-closeup.png!)."""
    mat = new_mat("Mat_BronzePipe")
    nt = mat.node_tree
    links = nt.links
    out = add_node(nt, "ShaderNodeOutputMaterial", (960, 0))
    bsdf = add_node(nt, "ShaderNodeBsdfPrincipled", (660, 0))
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    geom = add_node(nt, "ShaderNodeNewGeometry", (-740, 0))
    sep_n = add_node(nt, "ShaderNodeSeparateXYZ", (-480, -300))
    links.new(geom.outputs["Normal"], sep_n.inputs["Vector"])

    n1 = add_node(nt, "ShaderNodeTexNoise", (-480, 180))
    n1.inputs["Scale"].default_value = 3.2
    n1.inputs["Detail"].default_value = 10.0
    n1.inputs["Roughness"].default_value = 0.72
    links.new(geom.outputs["Position"], n1.inputs["Vector"])

    n_moss = add_node(nt, "ShaderNodeTexNoise", (-480, -80))
    n_moss.inputs["Scale"].default_value = 2.6
    n_moss.inputs["Detail"].default_value = 8.0
    links.new(geom.outputs["Position"], n_moss.inputs["Vector"])

    # Rich dark weathered brown-bronze / oxidized copper-iron pipe patina!
    cr = add_node(nt, "ShaderNodeValToRGB", (-140, 200))
    set_color_ramp(cr, [
        (0.20, (0.09, 0.045, 0.025, 1.0)),  # deep dark tarnished bronze-brown
        (0.48, (0.24, 0.115, 0.055, 1.0)),  # aged warm brown-bronze metal
        (0.76, (0.38, 0.195, 0.088, 1.0)),  # sunlit burnished bronze-copper rust
        (0.92, (0.22, 0.270, 0.170, 1.0)),  # subtle verdigris / mossy oxide speck
    ])
    links.new(n1.outputs["Fac"], cr.inputs["Fac"])

    # Moss growing on top surfaces (Normal.Z > 0.35 combined with noise!)
    up_mask = add_node(nt, "ShaderNodeMapRange", (-240, -300))
    up_mask.inputs["From Min"].default_value = 0.32
    up_mask.inputs["From Max"].default_value = 0.85
    links.new(sep_n.outputs["Z"], up_mask.inputs["Value"])

    mul_m = add_node(nt, "ShaderNodeMath", (0, -180))
    mul_m.operation = "MULTIPLY"
    links.new(up_mask.outputs["Result"], mul_m.inputs[0])
    links.new(n_moss.outputs["Fac"], mul_m.inputs[1])

    cr_m = add_node(nt, "ShaderNodeValToRGB", (180, -180))
    set_color_ramp(cr_m, [
        (0.28, (0.0, 0.0, 0.0, 1.0)),
        (0.54, (0.78, 0.78, 0.78, 1.0)),
    ])
    links.new(mul_m.outputs["Value"], cr_m.inputs["Fac"])

    mix_col = add_node(nt, "ShaderNodeMix", (420, 160))
    mix_col.data_type = "RGBA"
    links.new(cr_m.outputs["Color"], mix_col.inputs["Factor"])
    links.new(cr.outputs["Color"], mix_col.inputs["A"])
    mix_col.inputs["B"].default_value = (0.14, 0.27, 0.075, 1.0)
    links.new(mix_col.outputs["Result"], bsdf.inputs["Base Color"])

    # Metallic bronze on non-mossy parts!
    inv_m = add_node(nt, "ShaderNodeMath", (420, -40))
    inv_m.operation = "MULTIPLY"
    inv_m.inputs[1].default_value = 0.62
    sub_m = add_node(nt, "ShaderNodeMath", (260, -40))
    sub_m.operation = "SUBTRACT"
    sub_m.inputs[0].default_value = 1.0
    links.new(cr_m.outputs["Color"], sub_m.inputs[1])
    links.new(sub_m.outputs["Value"], inv_m.inputs[0])
    links.new(inv_m.outputs["Value"], bsdf.inputs["Metallic"])

    bsdf.inputs["Roughness"].default_value = 0.56
    bump = add_node(nt, "ShaderNodeBump", (420, -240))
    bump.inputs["Strength"].default_value = 0.42
    bump.inputs["Distance"].default_value = 0.012
    links.new(n1.outputs["Fac"], bump.inputs["Height"])
    links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def build_broken_ac_material():
    """High-detail weathered dirty cream-beige Japanese outdoor AC condenser casing with vertical
    rainwater rust-drip streaks, AO seam grime, peeling enamel over bare steel, and top moss tufts (11.png!)."""
    mat = new_mat("Mat_BrokenAC")
    nt = mat.node_tree
    links = nt.links
    out = add_node(nt, "ShaderNodeOutputMaterial", (1120, 0))
    bsdf = add_node(nt, "ShaderNodeBsdfPrincipled", (820, 0))
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    geom = add_node(nt, "ShaderNodeNewGeometry", (-860, 0))
    sep_n = add_node(nt, "ShaderNodeSeparateXYZ", (-620, -340))
    links.new(geom.outputs["Normal"], sep_n.inputs["Vector"])

    # Broad chipped enamel / corrosion patches
    n_rust = add_node(nt, "ShaderNodeTexNoise", (-580, 200))
    n_rust.inputs["Scale"].default_value = 6.2
    n_rust.inputs["Detail"].default_value = 11.0
    n_rust.inputs["Roughness"].default_value = 0.74
    links.new(geom.outputs["Position"], n_rust.inputs["Vector"])

    # Vertical rainwater rust-drip streaks running down the weathered metal cabinet!
    map_drip = add_node(nt, "ShaderNodeMapping", (-620, -60))
    map_drip.inputs["Scale"].default_value = (6.5, 6.5, 0.65)
    links.new(geom.outputs["Position"], map_drip.inputs["Vector"])

    n_drip = add_node(nt, "ShaderNodeTexNoise", (-380, -60))
    n_drip.inputs["Scale"].default_value = 2.4
    n_drip.inputs["Detail"].default_value = 9.0
    n_drip.inputs["Roughness"].default_value = 0.72
    links.new(map_drip.outputs["Vector"], n_drip.inputs["Vector"])

    cr = add_node(nt, "ShaderNodeValToRGB", (-220, 220))
    set_color_ramp(cr, [
        (0.28, (0.20, 0.095, 0.048, 1.0)),  # deep flaky rust patches
        (0.40, (0.36, 0.37, 0.35, 1.0)),    # exposed galvanized sheet metal
        (0.55, (0.58, 0.57, 0.50, 1.0)),    # aged dirty putty enamel
        (0.76, (0.74, 0.72, 0.63, 1.0)),    # sun-faded cream-beige AC paint (11.png!)
    ])
    links.new(n_rust.outputs["Fac"], cr.inputs["Fac"])

    cr_drip = add_node(nt, "ShaderNodeValToRGB", (-140, -60))
    set_color_ramp(cr_drip, [
        (0.54, (0.0, 0.0, 0.0, 1.0)),
        (0.76, (0.68, 0.68, 0.68, 1.0)),
    ])
    links.new(n_drip.outputs["Fac"], cr_drip.inputs["Fac"])

    mix_drip = add_node(nt, "ShaderNodeMix", (120, 180))
    mix_drip.data_type = "RGBA"
    links.new(cr_drip.outputs["Color"], mix_drip.inputs["Factor"])
    links.new(cr.outputs["Color"], mix_drip.inputs["A"])
    mix_drip.inputs["B"].default_value = (0.22, 0.105, 0.052, 1.0)  # rust-water streak stain!

    # Subtle patchy dusty dirt & mildew on top lid (masked by noise so the top NEVER turns solid green!)
    up = add_node(nt, "ShaderNodeMapRange", (-320, -340))
    up.inputs["From Min"].default_value = 0.55
    up.inputs["From Max"].default_value = 0.92
    links.new(sep_n.outputs["Z"], up.inputs["Value"])

    cr_top_n = add_node(nt, "ShaderNodeValToRGB", (-140, -360))
    set_color_ramp(cr_top_n, [
        (0.46, (0.0, 0.0, 0.0, 1.0)),
        (0.78, (0.48, 0.48, 0.48, 1.0)),
    ])
    links.new(n_rust.outputs["Fac"], cr_top_n.inputs["Fac"])

    mul_top = add_node(nt, "ShaderNodeMath", (100, -340))
    mul_top.operation = "MULTIPLY"
    links.new(up.outputs["Result"], mul_top.inputs[0])
    links.new(cr_top_n.outputs["Color"], mul_top.inputs[1])

    mix_moss = add_node(nt, "ShaderNodeMix", (340, 160))
    mix_moss.data_type = "RGBA"
    links.new(mul_top.outputs["Value"], mix_moss.inputs["Factor"])
    links.new(mix_drip.outputs["Result"], mix_moss.inputs["A"])
    mix_moss.inputs["B"].default_value = (0.16, 0.165, 0.125, 1.0)  # natural dusty grime & subtle olive mildew!

    # Ambient occlusion grime inside louver slots, fan bezel & service-panel seams!
    ao_ac = add_node(nt, "ShaderNodeAmbientOcclusion", (340, 360))
    ao_ac.samples = 3
    ao_ac.inputs["Distance"].default_value = 0.16
    mix_ao = add_node(nt, "ShaderNodeMix", (580, 180))
    mix_ao.data_type = "RGBA"
    mix_ao.blend_type = "MULTIPLY"
    mix_ao.inputs["Factor"].default_value = 0.65
    links.new(mix_moss.outputs["Result"], mix_ao.inputs["A"])
    links.new(ao_ac.outputs["AO"], mix_ao.inputs["B"])
    links.new(mix_ao.outputs["Result"], bsdf.inputs["Base Color"])

    # Metallic sheen on bare sheet metal, matte on faded paint & rust streaks
    cr_m = add_node(nt, "ShaderNodeValToRGB", (340, -40))
    set_color_ramp(cr_m, [
        (0.32, (0.10, 0.10, 0.10, 1.0)),
        (0.42, (0.68, 0.68, 0.68, 1.0)),
        (0.55, (0.18, 0.18, 0.18, 1.0)),
    ])
    links.new(n_rust.outputs["Fac"], cr_m.inputs["Fac"])
    links.new(cr_m.outputs["Color"], bsdf.inputs["Metallic"])

    cr_r = add_node(nt, "ShaderNodeValToRGB", (340, -200))
    set_color_ramp(cr_r, [
        (0.30, (0.90, 0.90, 0.90, 1.0)),
        (0.45, (0.52, 0.52, 0.52, 1.0)),
        (0.70, (0.66, 0.66, 0.66, 1.0)),
    ])
    links.new(n_rust.outputs["Fac"], cr_r.inputs["Fac"])
    links.new(cr_r.outputs["Color"], bsdf.inputs["Roughness"])

    bump1 = add_node(nt, "ShaderNodeBump", (440, -340))
    bump1.inputs["Strength"].default_value = 0.36
    bump1.inputs["Distance"].default_value = 0.008
    links.new(n_rust.outputs["Fac"], bump1.inputs["Height"])

    bump2 = add_node(nt, "ShaderNodeBump", (620, -320))
    bump2.inputs["Strength"].default_value = 0.22
    bump2.inputs["Distance"].default_value = 0.005
    links.new(n_drip.outputs["Fac"], bump2.inputs["Height"])
    links.new(bump1.outputs["Normal"], bump2.inputs["Normal"])
    links.new(bump2.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def build_interior_mold_wall_material():
    """Decaying abandoned resort interior/backside wall: cracked pale teal-grey plaster,
    heavy damp black-green mold colonies, dark ceiling leak streaks, and exposed concrete cracks!"""
    mat = new_mat("Mat_InteriorMoldWall")
    nt = mat.node_tree
    links = nt.links
    out = add_node(nt, "ShaderNodeOutputMaterial", (1120, 0))
    bsdf = add_node(nt, "ShaderNodeBsdfPrincipled", (820, 0))
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    geom = add_node(nt, "ShaderNodeNewGeometry", (-960, 0))
    sep = add_node(nt, "ShaderNodeSeparateXYZ", (-720, -420))
    links.new(geom.outputs["Position"], sep.inputs["Vector"])

    # Base aged peeling interior teal-grey resort stucco (matches 09-inside.png!)
    n_base = add_node(nt, "ShaderNodeTexNoise", (-680, 260))
    n_base.inputs["Scale"].default_value = 1.6
    n_base.inputs["Detail"].default_value = 10.0
    n_base.inputs["Roughness"].default_value = 0.68
    links.new(geom.outputs["Position"], n_base.inputs["Vector"])

    cr_base = add_node(nt, "ShaderNodeValToRGB", (-360, 280))
    set_color_ramp(cr_base, [
        (0.20, (0.34, 0.42, 0.43, 1.0)),  # cool shadowed celadon concrete plaster
        (0.54, (0.58, 0.65, 0.64, 1.0)),  # luminous aged resort sea-sage plaster (09-inside.png!)
        (0.86, (0.74, 0.76, 0.70, 1.0)),  # sun-bleached chalky lime plaster highlights
    ])
    links.new(n_base.outputs["Fac"], cr_base.inputs["Fac"])

    # Damp vertical ceiling-leak water stains & unmistakable dark black-green mold colonies!
    map_streak = add_node(nt, "ShaderNodeMapping", (-720, -40))
    map_streak.inputs["Scale"].default_value = (1.6, 1.6, 0.30)
    links.new(geom.outputs["Position"], map_streak.inputs["Vector"])

    n_mold = add_node(nt, "ShaderNodeTexNoise", (-480, -40))
    n_mold.inputs["Scale"].default_value = 2.6
    n_mold.inputs["Detail"].default_value = 12.0
    n_mold.inputs["Roughness"].default_value = 0.78
    n_mold.inputs["Distortion"].default_value = 0.45
    links.new(map_streak.outputs["Vector"], n_mold.inputs["Vector"])

    # Organic blotchy mildew/black-mold clusters blooming across walls, columns & ceiling cracks
    n_colony = add_node(nt, "ShaderNodeTexNoise", (-480, 480))
    n_colony.inputs["Scale"].default_value = 3.4
    n_colony.inputs["Detail"].default_value = 12.0
    n_colony.inputs["Roughness"].default_value = 0.80
    n_colony.inputs["Distortion"].default_value = 0.52
    links.new(geom.outputs["Position"], n_colony.inputs["Vector"])

    cr_mold = add_node(nt, "ShaderNodeValToRGB", (-200, -40))
    set_color_ramp(cr_mold, [
        (0.42, (0.0, 0.0, 0.0, 1.0)),
        (0.56, (0.42, 0.42, 0.42, 1.0)),
        (0.68, (0.86, 0.86, 0.86, 1.0)),
    ])
    links.new(n_mold.outputs["Fac"], cr_mold.inputs["Fac"])

    # Mold color gradient: yellowed-olive damp water stain halo -> deep dark black-green mold core!
    cr_mold_col = add_node(nt, "ShaderNodeValToRGB", (-200, 110))
    set_color_ramp(cr_mold_col, [
        (0.42, (0.20, 0.22, 0.14, 1.0)),   # damp brownish-olive water-stain edge
        (0.58, (0.065, 0.115, 0.062, 1.0)), # dark mossy mildew
        (0.72, (0.028, 0.048, 0.032, 1.0)), # heavy dark black-green mold colony core!
    ])
    links.new(n_mold.outputs["Fac"], cr_mold_col.inputs["Fac"])

    mix_mold = add_node(nt, "ShaderNodeMix", (120, 200))
    mix_mold.data_type = "RGBA"
    links.new(cr_mold.outputs["Color"], mix_mold.inputs["Factor"])
    links.new(cr_base.outputs["Color"], mix_mold.inputs["A"])
    links.new(cr_mold_col.outputs["Color"], mix_mold.inputs["B"])

    cr_col_mask = add_node(nt, "ShaderNodeValToRGB", (-180, 480))
    set_color_ramp(cr_col_mask, [
        (0.54, (0.0, 0.0, 0.0, 1.0)),
        (0.74, (0.76, 0.76, 0.76, 1.0)),
    ])
    links.new(n_colony.outputs["Fac"], cr_col_mask.inputs["Fac"])

    mix_colony = add_node(nt, "ShaderNodeMix", (240, 320))
    mix_colony.data_type = "RGBA"
    links.new(cr_col_mask.outputs["Color"], mix_colony.inputs["Factor"])
    links.new(mix_mold.outputs["Result"], mix_colony.inputs["A"])
    mix_colony.inputs["B"].default_value = (0.038, 0.072, 0.042, 1.0)  # patchy dark damp mold colonies!

    # Localized organic jagged hairline wall cracks (heavily warped + fine so walls look authentically cracked!)
    n_cwarp = add_node(nt, "ShaderNodeTexNoise", (-920, -260))
    n_cwarp.inputs["Scale"].default_value = 2.8
    n_cwarp.inputs["Detail"].default_value = 8.0
    n_cwarp.inputs["Roughness"].default_value = 0.68
    links.new(geom.outputs["Position"], n_cwarp.inputs["Vector"])

    mix_cw = add_node(nt, "ShaderNodeMix", (-700, -280))
    mix_cw.data_type = "VECTOR"
    mix_cw.inputs["Factor"].default_value = 0.24
    links.new(geom.outputs["Position"], mix_cw.inputs["A"])
    links.new(n_cwarp.outputs["Color"], mix_cw.inputs["B"])

    vor_crack = add_node(nt, "ShaderNodeTexVoronoi", (-480, -280))
    vor_crack.feature = "DISTANCE_TO_EDGE"
    vor_crack.inputs["Scale"].default_value = 0.58  # sparse structural fractures!
    links.new(mix_cw.outputs["Result"], vor_crack.inputs["Vector"])

    cr_crack = add_node(nt, "ShaderNodeValToRGB", (-200, -280))
    set_color_ramp(cr_crack, [
        (0.000, (0.28, 0.28, 0.28, 1.0)),  # crisp thin jagged hairline structural cracks
        (0.007, (1.00, 1.00, 1.00, 1.0)),
    ])
    links.new(vor_crack.outputs["Distance"], cr_crack.inputs["Fac"])

    mix_crack = add_node(nt, "ShaderNodeMix", (360, 180))
    mix_crack.data_type = "RGBA"
    mix_crack.blend_type = "MULTIPLY"
    mix_crack.inputs["Factor"].default_value = 0.46
    links.new(mix_colony.outputs["Result"], mix_crack.inputs["A"])
    links.new(cr_crack.outputs["Color"], mix_crack.inputs["B"])

    # Damp mossy & muddy green-brown dirt creeping randomly up from the interior floor (Z < 1.35m)
    n_fdir = add_node(nt, "ShaderNodeTexNoise", (-680, -460))
    n_fdir.inputs["Scale"].default_value = 2.1
    n_fdir.inputs["Detail"].default_value = 10.0
    n_fdir.inputs["Roughness"].default_value = 0.76
    n_fdir.inputs["Distortion"].default_value = 0.45
    links.new(geom.outputs["Position"], n_fdir.inputs["Vector"])

    map_bot = add_node(nt, "ShaderNodeMapRange", (-420, -460))
    map_bot.inputs["From Min"].default_value = 0.05
    map_bot.inputs["From Max"].default_value = 1.35
    map_bot.inputs["To Min"].default_value = 0.88
    map_bot.inputs["To Max"].default_value = 0.0
    links.new(sep.outputs["Z"], map_bot.inputs["Value"])

    mul_bot = add_node(nt, "ShaderNodeMath", (-180, -460))
    mul_bot.operation = "MULTIPLY"
    links.new(map_bot.outputs["Result"], mul_bot.inputs[0])
    links.new(n_fdir.outputs["Fac"], mul_bot.inputs[1])

    cr_bot_mask = add_node(nt, "ShaderNodeValToRGB", (40, -460))
    set_color_ramp(cr_bot_mask, [
        (0.14, (0.0, 0.0, 0.0, 1.0)),
        (0.46, (0.82, 0.82, 0.82, 1.0)),
    ])
    links.new(mul_bot.outputs["Value"], cr_bot_mask.inputs["Fac"])

    cr_bot_col = add_node(nt, "ShaderNodeValToRGB", (40, -640))
    set_color_ramp(cr_bot_col, [
        (0.32, (0.068, 0.095, 0.042, 1.0)),  # damp dark moss-green baseboard grime
        (0.68, (0.125, 0.095, 0.048, 1.0)),  # muddy brown splash-back dirt near floor!
    ])
    links.new(n_fdir.outputs["Fac"], cr_bot_col.inputs["Fac"])

    mix_bot = add_node(nt, "ShaderNodeMix", (580, 160))
    mix_bot.data_type = "RGBA"
    links.new(cr_bot_mask.outputs["Color"], mix_bot.inputs["Factor"])
    links.new(mix_crack.outputs["Result"], mix_bot.inputs["A"])
    links.new(cr_bot_col.outputs["Color"], mix_bot.inputs["B"])

    # Secondary bigger, deeper random structural wall cracks (localized in irregular patches!)
    vor_deep = add_node(nt, "ShaderNodeTexVoronoi", (-480, -620))
    vor_deep.feature = "DISTANCE_TO_EDGE"
    vor_deep.inputs["Scale"].default_value = 0.34
    links.new(mix_cw.outputs["Result"], vor_deep.inputs["Vector"])

    cr_deep = add_node(nt, "ShaderNodeValToRGB", (-200, -620))
    set_color_ramp(cr_deep, [
        (0.000, (0.04, 0.04, 0.04, 1.0)),  # deep dark fissure core
        (0.015, (0.32, 0.32, 0.32, 1.0)),  # crumbled plaster fracture lip
        (0.025, (1.00, 1.00, 1.00, 1.0)),
    ])
    links.new(vor_deep.outputs["Distance"], cr_deep.inputs["Fac"])

    n_dpatch = add_node(nt, "ShaderNodeTexNoise", (-480, -820))
    n_dpatch.inputs["Scale"].default_value = 0.32
    n_dpatch.inputs["Detail"].default_value = 5.0
    links.new(geom.outputs["Position"], n_dpatch.inputs["Vector"])

    cr_dpatch = add_node(nt, "ShaderNodeValToRGB", (-200, -820))
    set_color_ramp(cr_dpatch, [
        (0.46, (0.0, 0.0, 0.0, 1.0)),
        (0.64, (1.0, 1.0, 1.0, 1.0)),
    ])
    links.new(n_dpatch.outputs["Fac"], cr_dpatch.inputs["Fac"])

    mix_deep_mask = add_node(nt, "ShaderNodeMix", (280, -620))
    mix_deep_mask.data_type = "RGBA"
    links.new(cr_dpatch.outputs["Color"], mix_deep_mask.inputs["Factor"])
    mix_deep_mask.inputs["A"].default_value = (1.0, 1.0, 1.0, 1.0)
    links.new(cr_deep.outputs["Color"], mix_deep_mask.inputs["B"])

    mix_dcr = add_node(nt, "ShaderNodeMix", (700, 160))
    mix_dcr.data_type = "RGBA"
    mix_dcr.blend_type = "MULTIPLY"
    mix_dcr.inputs["Factor"].default_value = 0.82
    links.new(mix_bot.outputs["Result"], mix_dcr.inputs["A"])
    links.new(mix_deep_mask.outputs["Result"], mix_dcr.inputs["B"])
    links.new(mix_dcr.outputs["Result"], bsdf.inputs["Base Color"])

    bsdf.inputs["Roughness"].default_value = 0.88
    bump1 = add_node(nt, "ShaderNodeBump", (360, -220))
    bump1.inputs["Strength"].default_value = 0.45
    bump1.inputs["Distance"].default_value = 0.015
    links.new(n_base.outputs["Fac"], bump1.inputs["Height"])

    bump2 = add_node(nt, "ShaderNodeBump", (520, -200))
    bump2.inputs["Strength"].default_value = 0.65
    bump2.inputs["Distance"].default_value = 0.020
    links.new(cr_crack.outputs["Color"], bump2.inputs["Height"])
    links.new(bump1.outputs["Normal"], bump2.inputs["Normal"])

    bump3 = add_node(nt, "ShaderNodeBump", (680, -240))
    bump3.inputs["Strength"].default_value = 0.95
    bump3.inputs["Distance"].default_value = 0.045
    links.new(mix_deep_mask.outputs["Result"], bump3.inputs["Height"])
    links.new(bump2.outputs["Normal"], bump3.inputs["Normal"])
    links.new(bump3.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def build_interior_dirty_floor_material():
    """Grimy, cracked, damp abandoned concrete interior corridor floor (replaces blue/white wall
    plaster on the floor!): dusty dark-grey concrete, tracked brown mud & silt, mossy damp leak rings,
    cracked slab joints, and realistic wet-vs-dry roughness contrast!"""
    mat = new_mat("Mat_InteriorDirtyFloor")
    nt = mat.node_tree
    links = nt.links
    out = add_node(nt, "ShaderNodeOutputMaterial", (1120, 0))
    bsdf = add_node(nt, "ShaderNodeBsdfPrincipled", (820, 0))
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    geom = add_node(nt, "ShaderNodeNewGeometry", (-960, 0))

    # Base aged dusty neutral concrete (warm-grey & gritty dust, ZERO blue/white plaster look!)
    n_conc = add_node(nt, "ShaderNodeTexNoise", (-680, 240))
    n_conc.inputs["Scale"].default_value = 2.8
    n_conc.inputs["Detail"].default_value = 12.0
    n_conc.inputs["Roughness"].default_value = 0.78
    links.new(geom.outputs["Position"], n_conc.inputs["Vector"])

    cr_conc = add_node(nt, "ShaderNodeValToRGB", (-360, 260))
    set_color_ramp(cr_conc, [
        (0.22, (0.115, 0.110, 0.102, 1.0)),  # dark grimy weathered concrete
        (0.56, (0.205, 0.195, 0.178, 1.0)),  # dusty abandoned floor cement
        (0.86, (0.295, 0.282, 0.255, 1.0)),  # pale dried plaster dust streaks
    ])
    links.new(n_conc.outputs["Fac"], cr_conc.inputs["Fac"])

    # Heavy muddy brown silt & tracked earth stains across the floor
    n_mud = add_node(nt, "ShaderNodeTexNoise", (-680, -20))
    n_mud.inputs["Scale"].default_value = 1.35
    n_mud.inputs["Detail"].default_value = 10.0
    n_mud.inputs["Roughness"].default_value = 0.74
    n_mud.inputs["Distortion"].default_value = 0.40
    links.new(geom.outputs["Position"], n_mud.inputs["Vector"])

    cr_mud = add_node(nt, "ShaderNodeValToRGB", (-360, -20))
    set_color_ramp(cr_mud, [
        (0.42, (0.0, 0.0, 0.0, 1.0)),
        (0.72, (0.78, 0.78, 0.78, 1.0)),
    ])
    links.new(n_mud.outputs["Fac"], cr_mud.inputs["Fac"])

    mix_mud = add_node(nt, "ShaderNodeMix", (-40, 200))
    mix_mud.data_type = "RGBA"
    links.new(cr_mud.outputs["Color"], mix_mud.inputs["Factor"])
    links.new(cr_conc.outputs["Color"], mix_mud.inputs["A"])
    mix_mud.inputs["B"].default_value = (0.088, 0.070, 0.048, 1.0)  # muddy brown floor dirt & silt!

    # Damp mossy rainwater-stain patches (darker & slightly glossy wet concrete!)
    n_damp = add_node(nt, "ShaderNodeTexNoise", (-680, -280))
    n_damp.inputs["Scale"].default_value = 0.95
    n_damp.inputs["Detail"].default_value = 8.0
    n_damp.inputs["Roughness"].default_value = 0.65
    links.new(geom.outputs["Position"], n_damp.inputs["Vector"])

    cr_damp = add_node(nt, "ShaderNodeValToRGB", (-360, -280))
    set_color_ramp(cr_damp, [
        (0.48, (0.0, 0.0, 0.0, 1.0)),
        (0.72, (0.72, 0.72, 0.72, 1.0)),
    ])
    links.new(n_damp.outputs["Fac"], cr_damp.inputs["Fac"])

    mix_damp = add_node(nt, "ShaderNodeMix", (220, 200))
    mix_damp.data_type = "RGBA"
    links.new(cr_damp.outputs["Color"], mix_damp.inputs["Factor"])
    links.new(mix_mud.outputs["Result"], mix_damp.inputs["A"])
    mix_damp.inputs["B"].default_value = (0.042, 0.056, 0.040, 1.0)  # dark damp mossy wet concrete stain!

    # Cracked floor concrete fractures + fine gritty dirt relief
    vor_fcr = add_node(nt, "ShaderNodeTexVoronoi", (-420, -500))
    vor_fcr.feature = "DISTANCE_TO_EDGE"
    vor_fcr.inputs["Scale"].default_value = 0.95
    links.new(geom.outputs["Position"], vor_fcr.inputs["Vector"])

    cr_fcr = add_node(nt, "ShaderNodeValToRGB", (-160, -500))
    set_color_ramp(cr_fcr, [
        (0.000, (0.24, 0.24, 0.24, 1.0)),
        (0.010, (1.00, 1.00, 1.00, 1.0)),
    ])
    links.new(vor_fcr.outputs["Distance"], cr_fcr.inputs["Fac"])

    mix_fcr = add_node(nt, "ShaderNodeMix", (480, 180))
    mix_fcr.data_type = "RGBA"
    mix_fcr.blend_type = "MULTIPLY"
    mix_fcr.inputs["Factor"].default_value = 0.50
    links.new(mix_damp.outputs["Result"], mix_fcr.inputs["A"])
    links.new(cr_fcr.outputs["Color"], mix_fcr.inputs["B"])
    links.new(mix_fcr.outputs["Result"], bsdf.inputs["Base Color"])

    # Wet damp patches reflect sky slightly (0.34), dry dusty concrete is rough (0.92)
    mr_r = add_node(nt, "ShaderNodeMapRange", (460, -60))
    mr_r.inputs["To Min"].default_value = 0.92
    mr_r.inputs["To Max"].default_value = 0.34
    links.new(cr_damp.outputs["Color"], mr_r.inputs["Value"])
    links.new(mr_r.outputs["Result"], bsdf.inputs["Roughness"])

    bump1 = add_node(nt, "ShaderNodeBump", (360, -320))
    bump1.inputs["Strength"].default_value = 0.55
    bump1.inputs["Distance"].default_value = 0.014
    links.new(n_conc.outputs["Fac"], bump1.inputs["Height"])

    bump2 = add_node(nt, "ShaderNodeBump", (560, -320))
    bump2.inputs["Strength"].default_value = 0.65
    bump2.inputs["Distance"].default_value = 0.018
    links.new(cr_fcr.outputs["Color"], bump2.inputs["Height"])
    links.new(bump1.outputs["Normal"], bump2.inputs["Normal"])
    links.new(bump2.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def build_dirt_rubble_material():
    """Damp dark earth, silt, crushed concrete dust & moss mounds inside the ruined halls and exterior yard."""
    mat = new_mat("Mat_DirtRubble")
    nt = mat.node_tree
    links = nt.links
    out = add_node(nt, "ShaderNodeOutputMaterial", (780, 0))
    bsdf = add_node(nt, "ShaderNodeBsdfPrincipled", (480, 0))
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    geom = add_node(nt, "ShaderNodeNewGeometry", (-540, 0))
    n = add_node(nt, "ShaderNodeTexNoise", (-280, 120))
    n.inputs["Scale"].default_value = 5.2
    n.inputs["Detail"].default_value = 11.0
    n.inputs["Roughness"].default_value = 0.78
    links.new(geom.outputs["Position"], n.inputs["Vector"])

    cr = add_node(nt, "ShaderNodeValToRGB", (20, 140))
    set_color_ramp(cr, [
        (0.20, (0.075, 0.058, 0.042, 1.0)),  # damp rich dark soil
        (0.50, (0.18, 0.145, 0.105, 1.0)),   # dusty earth & silt
        (0.76, (0.34, 0.32, 0.27, 1.0)),     # crushed plaster & concrete dust
        (0.92, (0.14, 0.24, 0.085, 1.0)),    # creeping floor moss
    ])
    links.new(n.outputs["Fac"], cr.inputs["Fac"])
    links.new(cr.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.92

    bump = add_node(nt, "ShaderNodeBump", (220, -160))
    bump.inputs["Strength"].default_value = 0.65
    bump.inputs["Distance"].default_value = 0.025
    links.new(n.outputs["Fac"], bump.inputs["Height"])
    links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def build_door_dirt_material():
    """Rich dark damp earthy brown soil & crumbled brick-dust tucked beneath the hero door brick rubble
    and broken concrete threshold end (NO pale grey concrete tint that reads like stone!)."""
    mat = new_mat("Mat_DoorRubbleDirt")
    nt = mat.node_tree
    links = nt.links
    out = add_node(nt, "ShaderNodeOutputMaterial", (780, 0))
    bsdf = add_node(nt, "ShaderNodeBsdfPrincipled", (480, 0))
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    geom = add_node(nt, "ShaderNodeNewGeometry", (-540, 0))
    n = add_node(nt, "ShaderNodeTexNoise", (-280, 120))
    n.inputs["Scale"].default_value = 12.0
    n.inputs["Detail"].default_value = 11.0
    n.inputs["Roughness"].default_value = 0.80
    links.new(geom.outputs["Position"], n.inputs["Vector"])

    cr = add_node(nt, "ShaderNodeValToRGB", (20, 140))
    set_color_ramp(cr, [
        (0.20, (0.045, 0.030, 0.018, 1.0)),  # wet dark soil
        (0.55, (0.115, 0.075, 0.044, 1.0)),  # earthy damp brown mud & clay dust
        (0.88, (0.165, 0.115, 0.068, 1.0)),  # dry crumbly brown dirt
    ])
    links.new(n.outputs["Fac"], cr.inputs["Fac"])
    links.new(cr.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.94

    bump = add_node(nt, "ShaderNodeBump", (220, -160))
    bump.inputs["Strength"].default_value = 0.72
    bump.inputs["Distance"].default_value = 0.018
    links.new(n.outputs["Fac"], bump.inputs["Height"])
    links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def build_broken_glass_shards_material():
    """Sharp translucent greenish-cyan shattered window glass shards catching glints on the ruined floor."""
    mat = new_mat("Mat_BrokenGlassShards")
    nt = mat.node_tree
    links = nt.links
    out = add_node(nt, "ShaderNodeOutputMaterial", (560, 0))
    bsdf = add_node(nt, "ShaderNodeBsdfPrincipled", (240, 0))
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    bsdf.inputs["Base Color"].default_value = (0.72, 0.92, 0.90, 1.0)
    bsdf.inputs["Transmission Weight"].default_value = 0.88
    bsdf.inputs["Roughness"].default_value = 0.04
    bsdf.inputs["IOR"].default_value = 1.52
    bsdf.inputs["Coat Weight"].default_value = 1.0
    return mat


def build_conservatory_glass_material():
    """Semi-transparent dirty sunlit conservatory glass panels on the curved atrium wall (04.jpg, 06.png, 07.png)."""
    mat = new_mat("Mat_ConservatoryGlass")
    nt = mat.node_tree
    links = nt.links
    out = add_node(nt, "ShaderNodeOutputMaterial", (720, 0))
    bsdf = add_node(nt, "ShaderNodeBsdfPrincipled", (380, 0))
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    bsdf.inputs["Base Color"].default_value = (0.76, 0.90, 0.94, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.10
    bsdf.inputs["IOR"].default_value = 1.50
    bsdf.inputs["Alpha"].default_value = 0.28
    bsdf.inputs["Coat Weight"].default_value = 0.85
    return mat


def build_concrete_sill_material():
    """Weathered dry pale concrete threshold above water + naturally dark wet teal-slate concrete
    below the Z=0 waterline so submerged foundation footings blend realistically underwater (03.jpg!)."""
    mat = new_mat("Mat_ConcreteSill")
    nt = mat.node_tree
    links = nt.links
    out = add_node(nt, "ShaderNodeOutputMaterial", (960, 0))
    bsdf = add_node(nt, "ShaderNodeBsdfPrincipled", (660, 0))
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    geom = add_node(nt, "ShaderNodeNewGeometry", (-640, 0))
    sep = add_node(nt, "ShaderNodeSeparateXYZ", (-400, -340))
    links.new(geom.outputs["Position"], sep.inputs["Vector"])

    n1 = add_node(nt, "ShaderNodeTexNoise", (-360, 140))
    n1.inputs["Scale"].default_value = 5.5
    n1.inputs["Detail"].default_value = 10.0
    n1.inputs["Roughness"].default_value = 0.68
    links.new(geom.outputs["Position"], n1.inputs["Vector"])

    n2 = add_node(nt, "ShaderNodeTexNoise", (-360, -100))
    n2.inputs["Scale"].default_value = 2.4
    n2.inputs["Detail"].default_value = 6.0
    links.new(geom.outputs["Position"], n2.inputs["Vector"])

    cr_conc = add_node(nt, "ShaderNodeValToRGB", (-80, 180))
    set_color_ramp(cr_conc, [
        (0.25, (0.36, 0.38, 0.36, 1.0)),
        (0.60, (0.58, 0.60, 0.56, 1.0)),
        (0.88, (0.72, 0.72, 0.67, 1.0)),
    ])
    links.new(n1.outputs["Fac"], cr_conc.inputs["Fac"])

    cr_moss = add_node(nt, "ShaderNodeValToRGB", (-80, -80))
    set_color_ramp(cr_moss, [
        (0.42, (0.0, 0.0, 0.0, 1.0)),
        (0.68, (0.78, 0.78, 0.78, 1.0)),
    ])
    links.new(n2.outputs["Fac"], cr_moss.inputs["Fac"])

    # Random mossy green-brown mud/dirt discoloration across the concrete walkways & floor edges!
    n_gb = add_node(nt, "ShaderNodeTexNoise", (-360, -220))
    n_gb.inputs["Scale"].default_value = 1.45
    n_gb.inputs["Detail"].default_value = 9.0
    n_gb.inputs["Roughness"].default_value = 0.74
    n_gb.inputs["Distortion"].default_value = 0.35
    links.new(geom.outputs["Position"], n_gb.inputs["Vector"])

    cr_gb_col = add_node(nt, "ShaderNodeValToRGB", (-80, -220))
    set_color_ramp(cr_gb_col, [
        (0.30, (0.095, 0.155, 0.058, 1.0)),  # damp mossy green concrete algae
        (0.68, (0.155, 0.118, 0.058, 1.0)),  # tracked muddy brown-olive dirt!
    ])
    links.new(n_gb.outputs["Fac"], cr_gb_col.inputs["Fac"])

    mix = add_node(nt, "ShaderNodeMix", (180, 120))
    mix.data_type = "RGBA"
    links.new(cr_moss.outputs["Color"], mix.inputs["Factor"])
    links.new(cr_conc.outputs["Color"], mix.inputs["A"])
    links.new(cr_gb_col.outputs["Color"], mix.inputs["B"])

    # Waterline wetness darkening: exposed door threshold (Z > 0.025m) stays pale concrete,
    # while submerged foundation beams (Z < -0.015m) darken naturally to wet teal-slate concrete!
    wet_mask = add_node(nt, "ShaderNodeMapRange", (-120, -340), "WaterlineWetMask")
    wet_mask.inputs["From Min"].default_value = -0.020
    wet_mask.inputs["From Max"].default_value = 0.025
    wet_mask.inputs["To Min"].default_value = 0.82
    wet_mask.inputs["To Max"].default_value = 0.0
    links.new(sep.outputs["Z"], wet_mask.inputs["Value"])

    mix_wet = add_node(nt, "ShaderNodeMix", (420, 120), "ApplyWaterlineWet")
    mix_wet.data_type = "RGBA"
    links.new(wet_mask.outputs["Result"], mix_wet.inputs["Factor"])
    links.new(mix.outputs["Result"], mix_wet.inputs["A"])
    mix_wet.inputs["B"].default_value = (0.042, 0.072, 0.088, 1.0)  # realistic wet submerged concrete curb (03.jpg!)
    links.new(mix_wet.outputs["Result"], bsdf.inputs["Base Color"])

    wet_rough = add_node(nt, "ShaderNodeMapRange", (340, -120))
    wet_rough.inputs["From Min"].default_value = -0.020
    wet_rough.inputs["From Max"].default_value = 0.030
    wet_rough.inputs["To Min"].default_value = 0.30
    wet_rough.inputs["To Max"].default_value = 0.78
    links.new(sep.outputs["Z"], wet_rough.inputs["Value"])
    links.new(wet_rough.outputs["Result"], bsdf.inputs["Roughness"])

    bump = add_node(nt, "ShaderNodeBump", (360, -280))
    bump.inputs["Strength"].default_value = 0.38
    bump.inputs["Distance"].default_value = 0.01
    links.new(n1.outputs["Fac"], bump.inputs["Height"])
    links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def build_submerged_flagstone_material():
    mat = new_mat("Mat_SubmergedFlagstones")
    nt = mat.node_tree
    links = nt.links

    out = add_node(nt, "ShaderNodeOutputMaterial", (1180, 0))
    bsdf = add_node(nt, "ShaderNodeBsdfPrincipled", (860, 0))
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    geom = add_node(nt, "ShaderNodeNewGeometry", (-1200, 0))

    noise_warp = add_node(nt, "ShaderNodeTexNoise", (-940, 200), "StoneWarp")
    noise_warp.inputs["Scale"].default_value = 1.9
    noise_warp.inputs["Detail"].default_value = 6.0
    noise_warp.inputs["Roughness"].default_value = 0.60
    links.new(geom.outputs["Position"], noise_warp.inputs["Vector"])

    mix_warp = add_node(nt, "ShaderNodeMix", (-700, 120), "WarpCoords")
    mix_warp.data_type = "VECTOR"
    mix_warp.inputs["Factor"].default_value = 0.14
    links.new(geom.outputs["Position"], mix_warp.inputs["A"])
    links.new(noise_warp.outputs["Color"], mix_warp.inputs["B"])

    vor_edge = add_node(nt, "ShaderNodeTexVoronoi", (-460, 220), "FlagstoneCracks")
    vor_edge.feature = "DISTANCE_TO_EDGE"
    vor_edge.inputs["Scale"].default_value = 2.95  # 30% smaller stones to match 03.jpg & 04.jpg!
    vor_edge.inputs["Randomness"].default_value = 0.92
    links.new(mix_warp.outputs["Result"], vor_edge.inputs["Vector"])

    vor_cell = add_node(nt, "ShaderNodeTexVoronoi", (-460, -30), "FlagstoneID")
    vor_cell.feature = "F1"
    vor_cell.inputs["Scale"].default_value = 2.95
    vor_cell.inputs["Randomness"].default_value = 0.92
    links.new(mix_warp.outputs["Result"], vor_cell.inputs["Vector"])

    noise_rock = add_node(nt, "ShaderNodeTexNoise", (-460, -280), "RockGrain")
    noise_rock.inputs["Scale"].default_value = 13.0
    noise_rock.inputs["Detail"].default_value = 10.0
    noise_rock.inputs["Roughness"].default_value = 0.70
    links.new(geom.outputs["Position"], noise_rock.inputs["Vector"])

    ramp_grout = add_node(nt, "ShaderNodeValToRGB", (-200, 260), "GroutMask")
    set_color_ramp(ramp_grout, [
        (0.012, (0.0, 0.0, 0.0, 1.0)),
        (0.036, (1.0, 1.0, 1.0, 1.0)),
    ])
    links.new(vor_edge.outputs["Distance"], ramp_grout.inputs["Fac"])

    sep_cell = add_node(nt, "ShaderNodeSeparateColor", (-200, -30))
    links.new(vor_cell.outputs["Color"], sep_cell.inputs["Color"])

    mul_rk = add_node(nt, "ShaderNodeMath", (-200, -240))
    mul_rk.operation = "MULTIPLY"
    mul_rk.inputs[1].default_value = 0.35
    links.new(noise_rock.outputs["Fac"], mul_rk.inputs[0])

    mix_stone_val = add_node(nt, "ShaderNodeMath", (10, -30))
    mix_stone_val.operation = "MULTIPLY_ADD"
    mix_stone_val.inputs[1].default_value = 0.65
    links.new(sep_cell.outputs["Red"], mix_stone_val.inputs[0])
    links.new(mul_rk.outputs["Value"], mix_stone_val.inputs[2])

    ramp_stone = add_node(nt, "ShaderNodeValToRGB", (200, 40), "StonePalette")
    set_color_ramp(ramp_stone, [
        (0.15, (0.020, 0.044, 0.046, 1.0)),  # deep pond blue-green stone
        (0.45, (0.036, 0.068, 0.064, 1.0)),  # submerged teal-green slate
        (0.75, (0.060, 0.088, 0.072, 1.0)),  # greenish-grey flagstone with subtle warm mineral silt
        (0.95, (0.080, 0.090, 0.066, 1.0)),  # subtle earthy olive-brown silty flagstone
    ])
    links.new(mix_stone_val.outputs["Value"], ramp_stone.inputs["Fac"])

    mix_slab = add_node(nt, "ShaderNodeMix", (460, 160), "GroutVsStone")
    mix_slab.data_type = "RGBA"
    links.new(ramp_grout.outputs["Color"], mix_slab.inputs["Factor"])
    mix_slab.inputs["A"].default_value = (0.095, 0.132, 0.122, 1.0)
    links.new(ramp_stone.outputs["Color"], mix_slab.inputs["B"])

    noise_algae = add_node(nt, "ShaderNodeTexNoise", (40, 380), "AlgaePatch")
    noise_algae.inputs["Scale"].default_value = 0.24
    noise_algae.inputs["Detail"].default_value = 5.0
    links.new(geom.outputs["Position"], noise_algae.inputs["Vector"])

    ramp_algae = add_node(nt, "ShaderNodeValToRGB", (240, 380))
    set_color_ramp(ramp_algae, [
        (0.42, (0.0, 0.0, 0.0, 1.0)),
        (0.74, (0.55, 0.55, 0.55, 1.0)),
    ])
    links.new(noise_algae.outputs["Fac"], ramp_algae.inputs["Fac"])

    mix_algae = add_node(nt, "ShaderNodeMix", (650, 180))
    mix_algae.data_type = "RGBA"
    links.new(ramp_algae.outputs["Color"], mix_algae.inputs["Factor"])
    links.new(mix_slab.outputs["Result"], mix_algae.inputs["A"])
    mix_algae.inputs["B"].default_value = (0.044, 0.078, 0.044, 1.0)  # natural olive-green & subtle earthy silt pond algae!
    links.new(mix_algae.outputs["Result"], bsdf.inputs["Base Color"])

    bsdf.inputs["Roughness"].default_value = 0.56

    bump_rock = add_node(nt, "ShaderNodeBump", (400, -240))
    bump_rock.inputs["Strength"].default_value = 0.20
    bump_rock.inputs["Distance"].default_value = 0.015
    links.new(noise_rock.outputs["Fac"], bump_rock.inputs["Height"])

    bump_grout = add_node(nt, "ShaderNodeBump", (600, -180))
    bump_grout.inputs["Strength"].default_value = 0.35
    bump_grout.inputs["Distance"].default_value = 0.015
    links.new(ramp_grout.outputs["Color"], bump_grout.inputs["Height"])
    links.new(bump_rock.outputs["Normal"], bump_grout.inputs["Normal"])
    links.new(bump_grout.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def build_realistic_water_material():
    """Photorealistic shallow rainwater courtyard shader:
    - Real physical Fresnel (IOR 1.333) with razor-sharp reflections & crystal-clear submerged stone floor!
    - Enhanced horizontal wind-driven wave bands + crisp capillary wavelet crests tilted enough to
      physically catch sparkling bright sky & cloud reflections across the water (matching 02.png & 05.jpg!),
      while keeping a calmer corridor in front of the door so the door reflection remains iconic & clear!
    - Shadow-ray transparency + delicate sunlit Voronoi caustics on the submerged flagstones!"""
    mat = new_mat("Mat_RealisticWater")
    nt = mat.node_tree
    links = nt.links

    out = add_node(nt, "ShaderNodeOutputMaterial", (1350, 0))
    geom = add_node(nt, "ShaderNodeNewGeometry", (-1500, -150))
    sep_p = add_node(nt, "ShaderNodeSeparateXYZ", (-1280, -560))
    links.new(geom.outputs["Position"], sep_p.inputs["Vector"])

    # --- 1. Broad Horizontal Wind Ripples (elongated strongly along X, shimmering across Y!) ---
    map_wind1 = add_node(nt, "ShaderNodeMapping", (-1040, 80), "WindBandsMap")
    map_wind1.inputs["Scale"].default_value = (0.24, 3.2, 1.0)
    links.new(geom.outputs["Position"], map_wind1.inputs["Vector"])

    noise_wind1 = add_node(nt, "ShaderNodeTexNoise", (-800, 80), "WindWaveBands")
    noise_wind1.inputs["Scale"].default_value = 1.75
    noise_wind1.inputs["Detail"].default_value = 8.0
    noise_wind1.inputs["Roughness"].default_value = 0.55
    noise_wind1.inputs["Distortion"].default_value = 0.20
    links.new(map_wind1.outputs["Vector"], noise_wind1.inputs["Vector"])

    # Crisp horizontal sparkling wavelet crests (tight horizontal ridges catching real sky & cloud glints!)
    map_sparkle = add_node(nt, "ShaderNodeMapping", (-1040, -180), "SparkleWaveletsMap")
    map_sparkle.inputs["Scale"].default_value = (0.55, 11.5, 1.0)
    links.new(geom.outputs["Position"], map_sparkle.inputs["Vector"])

    noise_sparkle = add_node(nt, "ShaderNodeTexNoise", (-800, -180), "SparkleWavelets")
    noise_sparkle.inputs["Scale"].default_value = 3.2
    noise_sparkle.inputs["Detail"].default_value = 8.0
    noise_sparkle.inputs["Roughness"].default_value = 0.56
    links.new(map_sparkle.outputs["Vector"], noise_sparkle.inputs["Vector"])

    # Horizontal alternating breeze-gust bands (mirror-smooth glass strips alternating with rippled sparkle bands!)
    map_gust = add_node(nt, "ShaderNodeMapping", (-1040, -420))
    map_gust.inputs["Scale"].default_value = (0.14, 0.85, 1.0)
    links.new(geom.outputs["Position"], map_gust.inputs["Vector"])

    noise_gust = add_node(nt, "ShaderNodeTexNoise", (-800, -420), "WindGustStrips")
    noise_gust.inputs["Scale"].default_value = 1.30
    noise_gust.inputs["Detail"].default_value = 4.0
    links.new(map_gust.outputs["Vector"], noise_gust.inputs["Vector"])

    ramp_gust = add_node(nt, "ShaderNodeValToRGB", (-520, -420), "GustStrength")
    set_color_ramp(ramp_gust, [
        (0.32, (0.14, 0.14, 0.14, 1.0)),  # mirror-still calm bands!
        (0.60, (1.00, 1.00, 1.00, 1.0)),  # breezy shimmering sparkle bands!
    ])
    links.new(noise_gust.outputs["Fac"], ramp_gust.inputs["Fac"])

    # Keep a gentler calmer zone near X in [-1.2, +1.2] so the hero door reflection stays crisp & iconic!
    abs_x = add_node(nt, "ShaderNodeMath", (-1000, -680))
    abs_x.operation = "ABSOLUTE"
    links.new(sep_p.outputs["X"], abs_x.inputs[0])

    calm_center = add_node(nt, "ShaderNodeMapRange", (-760, -680), "CalmDoorCorridor")
    calm_center.inputs["From Min"].default_value = 0.70
    calm_center.inputs["From Max"].default_value = 3.2
    calm_center.inputs["To Min"].default_value = 0.30
    calm_center.inputs["To Max"].default_value = 1.45
    links.new(abs_x.outputs["Value"], calm_center.inputs["Value"])

    # Subtle concentric ripples radiating gently out from the door base (0, 0)
    comb_xy = add_node(nt, "ShaderNodeCombineXYZ", (-1040, -860))
    links.new(sep_p.outputs["X"], comb_xy.inputs["X"])
    links.new(sep_p.outputs["Y"], comb_xy.inputs["Y"])

    len_door = add_node(nt, "ShaderNodeVectorMath", (-840, -860))
    len_door.operation = "LENGTH"
    links.new(comb_xy.outputs["Vector"], len_door.inputs[0])

    ring_falloff = add_node(nt, "ShaderNodeMapRange", (-640, -960))
    ring_falloff.inputs["From Min"].default_value = 0.55
    ring_falloff.inputs["From Max"].default_value = 4.6
    ring_falloff.inputs["To Min"].default_value = 1.0
    ring_falloff.inputs["To Max"].default_value = 0.0
    links.new(len_door.outputs["Value"], ring_falloff.inputs["Value"])

    mul_rf = add_node(nt, "ShaderNodeMath", (-640, -820))
    mul_rf.operation = "MULTIPLY"
    mul_rf.inputs[1].default_value = 20.0
    links.new(len_door.outputs["Value"], mul_rf.inputs[0])

    sin_ring = add_node(nt, "ShaderNodeMath", (-460, -820))
    sin_ring.operation = "SINE"
    links.new(mul_rf.outputs["Value"], sin_ring.inputs[0])

    ring_h = add_node(nt, "ShaderNodeMath", (-280, -860))
    ring_h.operation = "MULTIPLY"
    links.new(sin_ring.outputs["Value"], ring_h.inputs[0])
    links.new(ring_falloff.outputs["Result"], ring_h.inputs[1])

    mul_sp = add_node(nt, "ShaderNodeMath", (-520, -180))
    mul_sp.operation = "MULTIPLY"
    mul_sp.inputs[1].default_value = 0.52
    links.new(noise_sparkle.outputs["Fac"], mul_sp.inputs[0])

    add_w = add_node(nt, "ShaderNodeMath", (-300, -80))
    add_w.operation = "ADD"
    links.new(noise_wind1.outputs["Fac"], add_w.inputs[0])
    links.new(mul_sp.outputs["Value"], add_w.inputs[1])

    mod_gust = add_node(nt, "ShaderNodeMath", (-120, -160))
    mod_gust.operation = "MULTIPLY"
    links.new(add_w.outputs["Value"], mod_gust.inputs[0])
    links.new(ramp_gust.outputs["Color"], mod_gust.inputs[1])

    mod_corridor = add_node(nt, "ShaderNodeMath", (60, -220))
    mod_corridor.operation = "MULTIPLY"
    links.new(mod_gust.outputs["Value"], mod_corridor.inputs[0])
    links.new(calm_center.outputs["Result"], mod_corridor.inputs[1])

    mul_ring_amp = add_node(nt, "ShaderNodeMath", (-80, -860))
    mul_ring_amp.operation = "MULTIPLY"
    mul_ring_amp.inputs[1].default_value = 0.14
    links.new(ring_h.outputs["Value"], mul_ring_amp.inputs[0])

    final_h = add_node(nt, "ShaderNodeMath", (220, -260))
    final_h.operation = "ADD"
    links.new(mod_corridor.outputs["Value"], final_h.inputs[0])
    links.new(mul_ring_amp.outputs["Value"], final_h.inputs[1])

    # Physically steeper horizontal wavelet tilt so wave crests catch real bright sky & cloud sparkles!
    bump = add_node(nt, "ShaderNodeBump", (420, -240), "WaterRippleNormal")
    bump.inputs["Strength"].default_value = 0.185
    bump.inputs["Distance"].default_value = 0.028
    links.new(final_h.outputs["Value"], bump.inputs["Height"])

    # --- 2. Physical Fresnel (IOR 1.333) + Organic Dirty Yellowish-Olive Murky/Diffused Silt Patches ---
    # Swirling low-frequency silt & algae cloud mask (stronger in stagnant corners, gentler near door center!)
    n_murk = add_node(nt, "ShaderNodeTexNoise", (-420, 420), "WaterMurkClouds")
    n_murk.inputs["Scale"].default_value = 0.17
    n_murk.inputs["Detail"].default_value = 8.0
    n_murk.inputs["Roughness"].default_value = 0.68
    n_murk.inputs["Distortion"].default_value = 0.80
    links.new(geom.outputs["Position"], n_murk.inputs["Vector"])

    # Gentle radial bias so outer stagnant shoreline pools get murkier while door-front still reads clearly
    rad_murk = add_node(nt, "ShaderNodeMapRange", (-420, 180))
    rad_murk.inputs["From Min"].default_value = 2.0
    rad_murk.inputs["From Max"].default_value = 15.5
    rad_murk.inputs["To Min"].default_value = 0.68
    rad_murk.inputs["To Max"].default_value = 1.28
    links.new(len_door.outputs["Value"], rad_murk.inputs["Value"])

    mul_murk = add_node(nt, "ShaderNodeMath", (-180, 320))
    mul_murk.operation = "MULTIPLY"
    links.new(n_murk.outputs["Fac"], mul_murk.inputs[0])
    links.new(rad_murk.outputs["Result"], mul_murk.inputs[1])

    ramp_murk = add_node(nt, "ShaderNodeValToRGB", (20, 320), "MurkMask")
    set_color_ramp(ramp_murk, [
        (0.36, (0.00, 0.00, 0.00, 1.0)),  # clearer blue-green rainwater pools
        (0.68, (0.85, 0.85, 0.85, 1.0)),  # dirty yellowish-olive murky & diffused patches!
    ])
    links.new(mul_murk.outputs["Value"], ramp_murk.inputs["Fac"])

    fresnel = add_node(nt, "ShaderNodeFresnel", (580, 260))
    fresnel.inputs["IOR"].default_value = 1.35
    links.new(bump.outputs["Normal"], fresnel.inputs["Normal"])

    fresnel_lift = add_node(nt, "ShaderNodeMapRange", (740, 260))
    fresnel_lift.inputs["From Min"].default_value = 0.0
    fresnel_lift.inputs["From Max"].default_value = 1.0
    fresnel_lift.inputs["To Min"].default_value = 0.08
    fresnel_lift.inputs["To Max"].default_value = 0.96
    links.new(fresnel.outputs["Fac"], fresnel_lift.inputs["Value"])

    # Refracted water tint shifts from blue-green rainwater -> dirty yellowish-olive silt water!
    mix_rcol = add_node(nt, "ShaderNodeMix", (340, 140))
    mix_rcol.data_type = "RGBA"
    links.new(ramp_murk.outputs["Color"], mix_rcol.inputs["Factor"])
    mix_rcol.inputs["A"].default_value = (0.64, 0.86, 0.78, 1.0)  # clearer rainwater tint
    mix_rcol.inputs["B"].default_value = (0.56, 0.60, 0.30, 1.0)  # dirty yellowish-olive murky silt tint!

    # Murky areas diffuse the refracted flagstones beneath (0.01 -> 0.22 roughness)
    mr_rrough = add_node(nt, "ShaderNodeMapRange", (340, -20))
    mr_rrough.inputs["To Min"].default_value = 0.010
    mr_rrough.inputs["To Max"].default_value = 0.22
    links.new(ramp_murk.outputs["Color"], mr_rrough.inputs["Value"])

    refract = add_node(nt, "ShaderNodeBsdfRefraction", (580, 40))
    links.new(mix_rcol.outputs["Result"], refract.inputs["Color"])
    links.new(mr_rrough.outputs["Result"], refract.inputs["Roughness"])
    refract.inputs["IOR"].default_value = 1.333
    links.new(bump.outputs["Normal"], refract.inputs["Normal"])

    # Suspended cloudy yellow-olive silt scatter mixed under the Fresnel surface coat!
    silt_diff = add_node(nt, "ShaderNodeBsdfDiffuse", (580, -100))
    silt_diff.inputs["Color"].default_value = (0.145, 0.155, 0.062, 1.0)  # murky yellow-olive suspended sediment
    silt_diff.inputs["Roughness"].default_value = 0.85
    links.new(bump.outputs["Normal"], silt_diff.inputs["Normal"])

    silt_fac = add_node(nt, "ShaderNodeMath", (580, 160))
    silt_fac.operation = "MULTIPLY"
    silt_fac.inputs[1].default_value = 0.42  # subtle cloudy murkiness (never turns opaque paint!)
    links.new(ramp_murk.outputs["Color"], silt_fac.inputs[0])

    mix_body = add_node(nt, "ShaderNodeMixShader", (760, -20), "WaterBodyVsMurk")
    links.new(silt_fac.outputs["Value"], mix_body.inputs["Fac"])
    links.new(refract.outputs["BSDF"], mix_body.inputs[1])
    links.new(silt_diff.outputs["BSDF"], mix_body.inputs[2])

    # Surface glossy coat: crisp mirror on cleaner water, very faint dusty/scummy softening on stagnant murky spots
    mr_grough = add_node(nt, "ShaderNodeMapRange", (360, -360))
    mr_grough.inputs["To Min"].default_value = 0.008
    mr_grough.inputs["To Max"].default_value = 0.055
    links.new(ramp_murk.outputs["Color"], mr_grough.inputs["Value"])

    glossy = add_node(nt, "ShaderNodeBsdfGlossy", (620, -260))
    glossy.inputs["Color"].default_value = (0.90, 0.96, 0.93, 1.0)
    links.new(mr_grough.outputs["Result"], glossy.inputs["Roughness"])
    links.new(bump.outputs["Normal"], glossy.inputs["Normal"])

    mix_water = add_node(nt, "ShaderNodeMixShader", (940, 60), "FresnelWater")
    links.new(fresnel_lift.outputs["Result"], mix_water.inputs["Fac"])
    links.new(mix_body.outputs["Shader"], mix_water.inputs[1])
    links.new(glossy.outputs["BSDF"], mix_water.inputs[2])

    # --- 3. Shadow-Ray Transparency + Delicate Sunlit Caustics ---
    lp = add_node(nt, "ShaderNodeLightPath", (740, 460))

    vor_caust = add_node(nt, "ShaderNodeTexVoronoi", (280, 480), "WaterCaustics")
    vor_caust.feature = "DISTANCE_TO_EDGE"
    vor_caust.inputs["Scale"].default_value = 3.5
    links.new(geom.outputs["Position"], vor_caust.inputs["Vector"])

    ramp_caust = add_node(nt, "ShaderNodeValToRGB", (500, 480), "CausticTint")
    set_color_ramp(ramp_caust, [
        (0.00, (1.00, 1.00, 0.98, 1.0)),
        (0.11, (0.72, 0.89, 0.82, 1.0)),
    ])
    links.new(vor_caust.outputs["Distance"], ramp_caust.inputs["Fac"])

    transp = add_node(nt, "ShaderNodeBsdfTransparent", (740, 320))
    links.new(ramp_caust.outputs["Color"], transp.inputs["Color"])

    mix_shadow = add_node(nt, "ShaderNodeMixShader", (1120, 100), "WaterShadowCaustics")
    links.new(lp.outputs["Is Shadow Ray"], mix_shadow.inputs["Fac"])
    links.new(mix_water.outputs["Shader"], mix_shadow.inputs[1])
    links.new(transp.outputs["BSDF"], mix_shadow.inputs[2])
    links.new(mix_shadow.outputs["Shader"], out.inputs["Surface"])

    # Shallow pond-water volume absorption: teal-green + very subtle brownish-olive undertone alongside sky-blue reflection!
    vol_abs = add_node(nt, "ShaderNodeVolumeAbsorption", (1060, -180))
    vol_abs.inputs["Color"].default_value = (0.34, 0.74, 0.60, 1.0)
    vol_abs.inputs["Density"].default_value = 2.65
    links.new(vol_abs.outputs["Volume"], out.inputs["Volume"])
    return mat


def build_submerged_interior_slab_material():
    """Flat, patternless submerged dark blue-green/olive slate interior floor matching the outer flagstone
    base color WITHOUT any polygonal crack or tile grid pattern (sits deeper at Z=-0.145m, matching 03.jpg!)."""
    mat = new_mat("Mat_SubmergedInteriorSlab")
    nt = mat.node_tree
    links = nt.links
    out = add_node(nt, "ShaderNodeOutputMaterial", (820, 0))
    bsdf = add_node(nt, "ShaderNodeBsdfPrincipled", (520, 0))
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    geom = add_node(nt, "ShaderNodeNewGeometry", (-620, 0))

    # Very subtle organic underwater silt & algae variation (completely flat patternless floor!)
    n1 = add_node(nt, "ShaderNodeTexNoise", (-340, 140))
    n1.inputs["Scale"].default_value = 0.65
    n1.inputs["Detail"].default_value = 6.0
    n1.inputs["Roughness"].default_value = 0.58
    links.new(geom.outputs["Position"], n1.inputs["Vector"])

    n_fine = add_node(nt, "ShaderNodeTexNoise", (-340, -140))
    n_fine.inputs["Scale"].default_value = 7.5
    n_fine.inputs["Detail"].default_value = 7.0
    links.new(geom.outputs["Position"], n_fine.inputs["Vector"])

    # Matches the exact blue-green + subtle earthy-olive base color of Mat_SubmergedFlagstones!
    cr = add_node(nt, "ShaderNodeValToRGB", (40, 140))
    set_color_ramp(cr, [
        (0.20, (0.022, 0.048, 0.048, 1.0)),
        (0.55, (0.042, 0.072, 0.066, 1.0)),
        (0.88, (0.068, 0.088, 0.068, 1.0)),
    ])
    links.new(n1.outputs["Fac"], cr.inputs["Fac"])
    links.new(cr.outputs["Color"], bsdf.inputs["Base Color"])

    bsdf.inputs["Roughness"].default_value = 0.58
    bump = add_node(nt, "ShaderNodeBump", (260, -160))
    bump.inputs["Strength"].default_value = 0.10
    bump.inputs["Distance"].default_value = 0.008
    links.new(n_fine.outputs["Fac"], bump.inputs["Height"])
    links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def build_submerged_foundation_material():
    """Subtle wet underwater concrete foundation curb material for the long submerged right/rear
    footings of the demolished door building (harmonizes softly with the blue-green/silt water tone!)."""
    mat = new_mat("Mat_SubmergedFoundation")
    nt = mat.node_tree
    links = nt.links
    out = add_node(nt, "ShaderNodeOutputMaterial", (820, 0))
    bsdf = add_node(nt, "ShaderNodeBsdfPrincipled", (520, 0))
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    geom = add_node(nt, "ShaderNodeNewGeometry", (-620, 0))
    n1 = add_node(nt, "ShaderNodeTexNoise", (-340, 120))
    n1.inputs["Scale"].default_value = 3.2
    n1.inputs["Detail"].default_value = 8.0
    n1.inputs["Roughness"].default_value = 0.65
    links.new(geom.outputs["Position"], n1.inputs["Vector"])

    # Subtle wet submerged mossy-grey concrete harmonizing with blue-green/olive pond floor!
    cr = add_node(nt, "ShaderNodeValToRGB", (40, 120))
    set_color_ramp(cr, [
        (0.22, (0.042, 0.068, 0.064, 1.0)),
        (0.58, (0.068, 0.095, 0.086, 1.0)),
        (0.88, (0.096, 0.115, 0.098, 1.0)),
    ])
    links.new(n1.outputs["Fac"], cr.inputs["Fac"])
    links.new(cr.outputs["Color"], bsdf.inputs["Base Color"])

    bsdf.inputs["Roughness"].default_value = 0.42
    bump = add_node(nt, "ShaderNodeBump", (260, -140))
    bump.inputs["Strength"].default_value = 0.25
    bump.inputs["Distance"].default_value = 0.008
    links.new(n1.outputs["Fac"], bump.inputs["Height"])
    links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def build_interior_dado_material():
    """Dark weathered brown-slate concrete wainscoting dado seen along lower walls & pillars in 09-inside.png."""
    mat = new_mat("Mat_InteriorDado")
    nt = mat.node_tree
    links = nt.links
    out = add_node(nt, "ShaderNodeOutputMaterial", (680, 0))
    bsdf = add_node(nt, "ShaderNodeBsdfPrincipled", (380, 0))
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    geom = add_node(nt, "ShaderNodeNewGeometry", (-380, 0))
    n = add_node(nt, "ShaderNodeTexNoise", (-140, 0))
    n.inputs["Scale"].default_value = 3.5
    n.inputs["Detail"].default_value = 9.0
    n.inputs["Roughness"].default_value = 0.72
    links.new(geom.outputs["Position"], n.inputs["Vector"])

    # Cool weathered slate-grey wainscoting dado ('different paint' in details-03.jpeg:
    # distinctly darker than the pale celadon upper plaster, yet still readable in corridor shadow!)
    cr = add_node(nt, "ShaderNodeValToRGB", (100, 100))
    set_color_ramp(cr, [
        (0.22, (0.125, 0.155, 0.165, 1.0)),
        (0.58, (0.195, 0.225, 0.228, 1.0)),
        (0.88, (0.265, 0.285, 0.275, 1.0)),
    ])
    links.new(n.outputs["Fac"], cr.inputs["Fac"])
    links.new(cr.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.85

    bump = add_node(nt, "ShaderNodeBump", (140, -160))
    bump.inputs["Strength"].default_value = 0.32
    bump.inputs["Distance"].default_value = 0.010
    links.new(n.outputs["Fac"], bump.inputs["Height"])
    links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def build_rusted_steel_material():
    """Authentic weathered rusty structural iron/steel for the collapsed dome pillars & arching girders
    (matching 05-frame-arc-support.png, 02.png, 06.png, 07.png):
    - Tarnished weathered grey-steel & dark oxidized iron base (NOT orange wood!)
    - Heavily blotched with flaky dark-umber rust, burnt sienna corrosion & peeling pale grey primer
    - True metallic glint on exposed oxidized steel + matte rough rust patches!"""
    mat = new_mat("Mat_RustedSteel")
    nt = mat.node_tree
    links = nt.links
    out = add_node(nt, "ShaderNodeOutputMaterial", (960, 0))
    bsdf = add_node(nt, "ShaderNodeBsdfPrincipled", (660, 0))
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    geom = add_node(nt, "ShaderNodeNewGeometry", (-840, 0))

    # Broad rust vs weathered grey-steel weathering zones
    n1 = add_node(nt, "ShaderNodeTexNoise", (-540, 200))
    n1.inputs["Scale"].default_value = 1.85
    n1.inputs["Detail"].default_value = 10.0
    n1.inputs["Roughness"].default_value = 0.76
    n1.inputs["Distortion"].default_value = 0.25
    links.new(geom.outputs["Position"], n1.inputs["Vector"])

    # Fine flaky corrosion texture
    n2 = add_node(nt, "ShaderNodeTexNoise", (-540, -120))
    n2.inputs["Scale"].default_value = 11.5
    n2.inputs["Detail"].default_value = 9.0
    n2.inputs["Roughness"].default_value = 0.72
    links.new(geom.outputs["Position"], n2.inputs["Vector"])

    mul2 = add_node(nt, "ShaderNodeMath", (-340, -120))
    mul2.operation = "MULTIPLY"
    mul2.inputs[1].default_value = 0.32
    links.new(n2.outputs["Fac"], mul2.inputs[0])

    mix_n = add_node(nt, "ShaderNodeMath", (-180, 60))
    mix_n.operation = "MULTIPLY_ADD"
    mix_n.inputs[1].default_value = 0.68
    links.new(n1.outputs["Fac"], mix_n.inputs[0])
    links.new(mul2.outputs["Value"], mix_n.inputs[2])

    # Authentic weathered dome steel palette calibrated to actual Noise.Fac distribution (0.30..0.70):
    # Oxidized tarnished grey-iron & sun-bleached metallic taupe-grey with flaky dark-umber rust patches (exact 05-frame-arc-support.png!)
    cr = add_node(nt, "ShaderNodeValToRGB", (60, 200))
    set_color_ramp(cr, [
        (0.30, (0.105, 0.072, 0.056, 1.0)),  # deep corroded dark iron-oxide crevices
        (0.42, (0.225, 0.135, 0.092, 1.0)),  # muted realistic dark flaky rust patches (not neon orange!)
        (0.50, (0.245, 0.232, 0.220, 1.0)),  # weathered tarnished gunmetal-taupe structural steel
        (0.58, (0.385, 0.378, 0.365, 1.0)),  # weathered galvanized iron grey
        (0.68, (0.535, 0.535, 0.518, 1.0)),  # sun-bleached pale weathered metallic grey highlights (05-frame-arc-support.png!)
    ])
    links.new(mix_n.outputs["Value"], cr.inputs["Fac"])

    # Vertical rainwater rust streaks + Voronoi flaky corroded scale relief + AO crevice oxide darkening!
    map_rstr = add_node(nt, "ShaderNodeMapping", (-640, -340))
    map_rstr.inputs["Scale"].default_value = (2.6, 2.6, 0.34)
    links.new(geom.outputs["Position"], map_rstr.inputs["Vector"])

    n_rstr = add_node(nt, "ShaderNodeTexNoise", (-420, -340))
    n_rstr.inputs["Scale"].default_value = 2.8
    n_rstr.inputs["Detail"].default_value = 8.0
    n_rstr.inputs["Roughness"].default_value = 0.70
    links.new(map_rstr.outputs["Vector"], n_rstr.inputs["Vector"])

    cr_rstr = add_node(nt, "ShaderNodeValToRGB", (-160, -340))
    set_color_ramp(cr_rstr, [
        (0.54, (0.0, 0.0, 0.0, 1.0)),
        (0.76, (0.52, 0.52, 0.52, 1.0)),
    ])
    links.new(n_rstr.outputs["Fac"], cr_rstr.inputs["Fac"])

    mix_rstr = add_node(nt, "ShaderNodeMix", (340, 220))
    mix_rstr.data_type = "RGBA"
    links.new(cr_rstr.outputs["Color"], mix_rstr.inputs["Factor"])
    links.new(cr.outputs["Color"], mix_rstr.inputs["A"])
    mix_rstr.inputs["B"].default_value = (0.175, 0.088, 0.052, 1.0)  # vertical rust-run streak!

    ao_rust = add_node(nt, "ShaderNodeAmbientOcclusion", (320, 420))
    ao_rust.samples = 3
    ao_rust.inputs["Distance"].default_value = 0.28
    mix_rao = add_node(nt, "ShaderNodeMix", (500, 220))
    mix_rao.data_type = "RGBA"
    mix_rao.blend_type = "MULTIPLY"
    mix_rao.inputs["Factor"].default_value = 0.58
    links.new(mix_rstr.outputs["Result"], mix_rao.inputs["A"])
    links.new(ao_rust.outputs["AO"], mix_rao.inputs["B"])
    links.new(mix_rao.outputs["Result"], bsdf.inputs["Base Color"])

    # High metallic sheen on tarnished grey steel, low metallic on crusty dark rust patches
    cr_met = add_node(nt, "ShaderNodeValToRGB", (60, -20))
    set_color_ramp(cr_met, [
        (0.32, (0.58, 0.58, 0.58, 1.0)),
        (0.43, (0.12, 0.12, 0.12, 1.0)),  # rough matte rust blotches
        (0.54, (0.72, 0.72, 0.72, 1.0)),  # true tarnished structural steel sheen!
    ])
    links.new(mix_n.outputs["Value"], cr_met.inputs["Fac"])
    links.new(cr_met.outputs["Color"], bsdf.inputs["Metallic"])

    cr_rough = add_node(nt, "ShaderNodeValToRGB", (60, -220))
    set_color_ramp(cr_rough, [
        (0.32, (0.52, 0.52, 0.52, 1.0)),
        (0.43, (0.88, 0.88, 0.88, 1.0)),  # crusty matte rust
        (0.55, (0.48, 0.48, 0.48, 1.0)),  # weathered bare/painted metallic steel
    ])
    links.new(mix_n.outputs["Value"], cr_rough.inputs["Fac"])
    links.new(cr_rough.outputs["Color"], bsdf.inputs["Roughness"])

    # 2-stage tactile rust normal: corroded pitting + flaky cracked Voronoi scale edges!
    vor_flake = add_node(nt, "ShaderNodeTexVoronoi", (40, -440))
    vor_flake.feature = "DISTANCE_TO_EDGE"
    vor_flake.inputs["Scale"].default_value = 18.0
    links.new(geom.outputs["Position"], vor_flake.inputs["Vector"])

    cr_flake = add_node(nt, "ShaderNodeValToRGB", (220, -440))
    set_color_ramp(cr_flake, [
        (0.00, (0.0, 0.0, 0.0, 1.0)),
        (0.08, (1.0, 1.0, 1.0, 1.0)),
    ])
    links.new(vor_flake.outputs["Distance"], cr_flake.inputs["Fac"])

    bump = add_node(nt, "ShaderNodeBump", (360, -280))
    bump.inputs["Strength"].default_value = 0.56
    bump.inputs["Distance"].default_value = 0.016
    links.new(mix_n.outputs["Value"], bump.inputs["Height"])

    bump_flake = add_node(nt, "ShaderNodeBump", (520, -340))
    bump_flake.inputs["Strength"].default_value = 0.34
    bump_flake.inputs["Distance"].default_value = 0.008
    links.new(cr_flake.outputs["Color"], bump_flake.inputs["Height"])
    links.new(bump.outputs["Normal"], bump_flake.inputs["Normal"])
    links.new(bump_flake.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def build_resort_stucco_material(name, base_light, base_dark, moss_strength=0.40, grime_color=(0.14, 0.21, 0.15), mold_strength=0.52):
    mat = new_mat(name)
    nt = mat.node_tree
    links = nt.links
    out = add_node(nt, "ShaderNodeOutputMaterial", (1180, 0))
    bsdf = add_node(nt, "ShaderNodeBsdfPrincipled", (880, 0))
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    geom = add_node(nt, "ShaderNodeNewGeometry", (-960, 0))
    sep = add_node(nt, "ShaderNodeSeparateXYZ", (-720, -340))
    links.new(geom.outputs["Position"], sep.inputs["Vector"])

    n_plaster = add_node(nt, "ShaderNodeTexNoise", (-680, 240))
    n_plaster.inputs["Scale"].default_value = 1.4
    n_plaster.inputs["Detail"].default_value = 9.0
    n_plaster.inputs["Roughness"].default_value = 0.65
    links.new(geom.outputs["Position"], n_plaster.inputs["Vector"])

    map_drip = add_node(nt, "ShaderNodeMapping", (-700, -40))
    map_drip.inputs["Scale"].default_value = (1.6, 1.6, 0.20)
    links.new(geom.outputs["Position"], map_drip.inputs["Vector"])

    n_drip = add_node(nt, "ShaderNodeTexNoise", (-460, -40))
    n_drip.inputs["Scale"].default_value = 1.8
    n_drip.inputs["Detail"].default_value = 8.0
    n_drip.inputs["Roughness"].default_value = 0.68
    links.new(map_drip.outputs["Vector"], n_drip.inputs["Vector"])

    cr_base = add_node(nt, "ShaderNodeValToRGB", (-260, 260))
    set_color_ramp(cr_base, [
        (0.24, (*base_dark, 1.0)),
        (0.72, (*base_light, 1.0)),
    ])
    links.new(n_plaster.outputs["Fac"], cr_base.inputs["Fac"])

    cr_drip = add_node(nt, "ShaderNodeValToRGB", (-180, -40))
    set_color_ramp(cr_drip, [
        (0.46, (0.0, 0.0, 0.0, 1.0)),
        (0.72, (moss_strength, moss_strength, moss_strength, 1.0)),
    ])
    links.new(n_drip.outputs["Fac"], cr_drip.inputs["Fac"])

    mix_grime = add_node(nt, "ShaderNodeMix", (80, 180))
    mix_grime.data_type = "RGBA"
    links.new(cr_drip.outputs["Color"], mix_grime.inputs["Factor"])
    links.new(cr_base.outputs["Color"], mix_grime.inputs["A"])
    mix_grime.inputs["B"].default_value = (*grime_color, 1.0)

    # 1. Random patchy dark olive-green / black mildew & mold colonies across exterior walls (especially side & behind!)
    n_mold = add_node(nt, "ShaderNodeTexNoise", (-680, 500))
    n_mold.inputs["Scale"].default_value = 1.35
    n_mold.inputs["Detail"].default_value = 11.0
    n_mold.inputs["Roughness"].default_value = 0.78
    n_mold.inputs["Distortion"].default_value = 0.55
    links.new(geom.outputs["Position"], n_mold.inputs["Vector"])

    cr_mold_fac = add_node(nt, "ShaderNodeValToRGB", (-360, 500))
    set_color_ramp(cr_mold_fac, [
        (0.50, (0.0, 0.0, 0.0, 1.0)),
        (0.70, (mold_strength, mold_strength, mold_strength, 1.0)),
    ])
    links.new(n_mold.outputs["Fac"], cr_mold_fac.inputs["Fac"])

    cr_mold_col = add_node(nt, "ShaderNodeValToRGB", (-100, 500))
    set_color_ramp(cr_mold_col, [
        (0.48, (0.145, 0.165, 0.082, 1.0)),  # damp brownish-olive mildew halo
        (0.64, (0.052, 0.088, 0.044, 1.0)),  # dark mossy wall mold
        (0.76, (0.025, 0.042, 0.028, 1.0)),  # heavy dark abandoned black-green mold core
    ])
    links.new(n_mold.outputs["Fac"], cr_mold_col.inputs["Fac"])

    mix_mold = add_node(nt, "ShaderNodeMix", (240, 220))
    mix_mold.data_type = "RGBA"
    links.new(cr_mold_fac.outputs["Color"], mix_mold.inputs["Factor"])
    links.new(mix_grime.outputs["Result"], mix_mold.inputs["A"])
    links.new(cr_mold_col.outputs["Color"], mix_mold.inputs["B"])

    # 2. Random blotchy green-brown dirt & algae creeping unevenly up from the floor/apron (Z = 0.05..1.65m)!
    n_wl = add_node(nt, "ShaderNodeTexNoise", (-700, -220))
    n_wl.inputs["Scale"].default_value = 1.65
    n_wl.inputs["Detail"].default_value = 10.0
    n_wl.inputs["Roughness"].default_value = 0.76
    n_wl.inputs["Distortion"].default_value = 0.45
    links.new(geom.outputs["Position"], n_wl.inputs["Vector"])

    map_wl = add_node(nt, "ShaderNodeMapRange", (-420, -340))
    map_wl.inputs["From Min"].default_value = 0.05
    map_wl.inputs["From Max"].default_value = 1.65
    map_wl.inputs["To Min"].default_value = 0.95
    map_wl.inputs["To Max"].default_value = 0.0
    links.new(sep.outputs["Z"], map_wl.inputs["Value"])

    mul_wl = add_node(nt, "ShaderNodeMath", (-180, -300))
    mul_wl.operation = "MULTIPLY"
    links.new(map_wl.outputs["Result"], mul_wl.inputs[0])
    links.new(n_wl.outputs["Fac"], mul_wl.inputs[1])

    cr_wl_fac = add_node(nt, "ShaderNodeValToRGB", (20, -300))
    set_color_ramp(cr_wl_fac, [
        (0.12, (0.0, 0.0, 0.0, 1.0)),
        (0.44, (0.86, 0.86, 0.86, 1.0)),
    ])
    links.new(mul_wl.outputs["Value"], cr_wl_fac.inputs["Fac"])

    cr_wl_col = add_node(nt, "ShaderNodeValToRGB", (20, -480))
    set_color_ramp(cr_wl_col, [
        (0.32, (0.075, 0.125, 0.048, 1.0)),  # wet green algae & moss splash near ground
        (0.68, (0.148, 0.112, 0.052, 1.0)),  # earthy brown-olive mud & grime near floor!
    ])
    links.new(n_wl.outputs["Fac"], cr_wl_col.inputs["Fac"])

    mix_wl = add_node(nt, "ShaderNodeMix", (400, 160))
    mix_wl.data_type = "RGBA"
    links.new(cr_wl_fac.outputs["Color"], mix_wl.inputs["Factor"])
    links.new(mix_mold.outputs["Result"], mix_wl.inputs["A"])
    links.new(cr_wl_col.outputs["Color"], mix_wl.inputs["B"])

    # 3. Two-tier weathered stucco cracks: fine hairline web + localized DEEP, BIG structural wall fissures!
    n_grain = add_node(nt, "ShaderNodeTexNoise", (-440, -560))
    n_grain.inputs["Scale"].default_value = 22.0
    n_grain.inputs["Detail"].default_value = 10.0
    n_grain.inputs["Roughness"].default_value = 0.78
    links.new(geom.outputs["Position"], n_grain.inputs["Vector"])

    n_cw = add_node(nt, "ShaderNodeTexNoise", (-720, -740))
    n_cw.inputs["Scale"].default_value = 2.6
    n_cw.inputs["Detail"].default_value = 8.0
    n_cw.inputs["Roughness"].default_value = 0.72
    links.new(geom.outputs["Position"], n_cw.inputs["Vector"])

    mix_cw = add_node(nt, "ShaderNodeMix", (-500, -740))
    mix_cw.data_type = "VECTOR"
    mix_cw.inputs["Factor"].default_value = 0.24
    links.new(geom.outputs["Position"], mix_cw.inputs["A"])
    links.new(n_cw.outputs["Color"], mix_cw.inputs["B"])

    vor_cr = add_node(nt, "ShaderNodeTexVoronoi", (-280, -700))
    vor_cr.feature = "DISTANCE_TO_EDGE"
    vor_cr.inputs["Scale"].default_value = 0.72
    links.new(mix_cw.outputs["Result"], vor_cr.inputs["Vector"])

    cr_crack = add_node(nt, "ShaderNodeValToRGB", (-80, -700))
    set_color_ramp(cr_crack, [
        (0.000, (0.36, 0.36, 0.36, 1.0)),
        (0.006, (1.00, 1.00, 1.00, 1.0)),
    ])
    links.new(vor_cr.outputs["Distance"], cr_crack.inputs["Fac"])

    # Deeper, bigger structural fissures masked randomly into localized weathered clusters!
    vor_deep = add_node(nt, "ShaderNodeTexVoronoi", (-280, -900))
    vor_deep.feature = "DISTANCE_TO_EDGE"
    vor_deep.inputs["Scale"].default_value = 0.32
    links.new(mix_cw.outputs["Result"], vor_deep.inputs["Vector"])

    cr_deep = add_node(nt, "ShaderNodeValToRGB", (-80, -900))
    set_color_ramp(cr_deep, [
        (0.000, (0.02, 0.02, 0.02, 1.0)),  # deep dark hollow crack chasm!
        (0.018, (0.24, 0.24, 0.24, 1.0)),  # jagged spalled plaster rim
        (0.032, (1.00, 1.00, 1.00, 1.0)),
    ])
    links.new(vor_deep.outputs["Distance"], cr_deep.inputs["Fac"])

    n_dpatch = add_node(nt, "ShaderNodeTexNoise", (-280, -1080))
    n_dpatch.inputs["Scale"].default_value = 0.26
    n_dpatch.inputs["Detail"].default_value = 5.0
    links.new(geom.outputs["Position"], n_dpatch.inputs["Vector"])

    cr_dpatch = add_node(nt, "ShaderNodeValToRGB", (-80, -1080))
    set_color_ramp(cr_dpatch, [
        (0.40, (0.0, 0.0, 0.0, 1.0)),
        (0.58, (1.0, 1.0, 1.0, 1.0)),
    ])
    links.new(n_dpatch.outputs["Fac"], cr_dpatch.inputs["Fac"])

    mix_deep_mask = add_node(nt, "ShaderNodeMix", (180, -900))
    mix_deep_mask.data_type = "RGBA"
    links.new(cr_dpatch.outputs["Color"], mix_deep_mask.inputs["Factor"])
    mix_deep_mask.inputs["A"].default_value = (1.0, 1.0, 1.0, 1.0)
    links.new(cr_deep.outputs["Color"], mix_deep_mask.inputs["B"])

    mix_cr = add_node(nt, "ShaderNodeMix", (540, 160))
    mix_cr.data_type = "RGBA"
    mix_cr.blend_type = "MULTIPLY"
    mix_cr.inputs["Factor"].default_value = 0.42
    links.new(mix_wl.outputs["Result"], mix_cr.inputs["A"])
    links.new(cr_crack.outputs["Color"], mix_cr.inputs["B"])

    mix_dcr = add_node(nt, "ShaderNodeMix", (660, 160))
    mix_dcr.data_type = "RGBA"
    mix_dcr.blend_type = "MULTIPLY"
    mix_dcr.inputs["Factor"].default_value = 0.85
    links.new(mix_cr.outputs["Result"], mix_dcr.inputs["A"])
    links.new(mix_deep_mask.outputs["Result"], mix_dcr.inputs["B"])

    ao_wall = add_node(nt, "ShaderNodeAmbientOcclusion", (460, 420))
    ao_wall.samples = 3
    ao_wall.inputs["Distance"].default_value = 0.55
    mix_wao = add_node(nt, "ShaderNodeMix", (760, 160))
    mix_wao.data_type = "RGBA"
    mix_wao.blend_type = "MULTIPLY"
    mix_wao.inputs["Factor"].default_value = 0.48
    links.new(mix_dcr.outputs["Result"], mix_wao.inputs["A"])
    links.new(ao_wall.outputs["AO"], mix_wao.inputs["B"])
    links.new(mix_wao.outputs["Result"], bsdf.inputs["Base Color"])

    bsdf.inputs["Roughness"].default_value = 0.87
    bump1 = add_node(nt, "ShaderNodeBump", (260, -240))
    bump1.inputs["Strength"].default_value = 0.34
    bump1.inputs["Distance"].default_value = 0.015
    links.new(n_plaster.outputs["Fac"], bump1.inputs["Height"])

    bump2 = add_node(nt, "ShaderNodeBump", (420, -340))
    bump2.inputs["Strength"].default_value = 0.25
    bump2.inputs["Distance"].default_value = 0.006
    links.new(n_grain.outputs["Fac"], bump2.inputs["Height"])
    links.new(bump1.outputs["Normal"], bump2.inputs["Normal"])

    bump3 = add_node(nt, "ShaderNodeBump", (560, -420))
    bump3.inputs["Strength"].default_value = 0.50
    bump3.inputs["Distance"].default_value = 0.016
    links.new(cr_crack.outputs["Color"], bump3.inputs["Height"])
    links.new(bump2.outputs["Normal"], bump3.inputs["Normal"])

    bump4 = add_node(nt, "ShaderNodeBump", (720, -480))
    bump4.inputs["Strength"].default_value = 0.96
    bump4.inputs["Distance"].default_value = 0.048
    links.new(mix_deep_mask.outputs["Result"], bump4.inputs["Height"])
    links.new(bump3.outputs["Normal"], bump4.inputs["Normal"])
    links.new(bump4.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def build_window_glass_material():
    """Aged, dirty, weathered resort glass panes:
    - Luminous cerulean sky-blue reflections on cleaner spots (preserving Makoto Shinkai contrast!)
    - Patchy aged yellowing/amber-olive glass discoloration (varies per pane via Random Per Island + noise!)
    - Vertical rainwater dust streaks & muddy-brown grime patches (rougher & matte where dirty, glossy where clean!)
    - Hollow-interior backface & shadow-ray transparency so sunlight still streams into the ruined corridor!"""
    mat = new_mat("Mat_ResortWindowGlass")
    nt = mat.node_tree
    links = nt.links
    out = add_node(nt, "ShaderNodeOutputMaterial", (1120, 0))
    bsdf = add_node(nt, "ShaderNodeBsdfPrincipled", (660, 120))

    geom = add_node(nt, "ShaderNodeNewGeometry", (-880, 0))
    sep = add_node(nt, "ShaderNodeSeparateXYZ", (-640, 260))
    links.new(geom.outputs["Position"], sep.inputs["Vector"])

    noise = add_node(nt, "ShaderNodeTexNoise", (-640, 20))
    noise.inputs["Scale"].default_value = 2.2
    noise.inputs["Detail"].default_value = 6.0
    links.new(geom.outputs["Position"], noise.inputs["Vector"])

    # 1. Base cerulean sky-reflection gradient inside cleaner glass areas
    z_grad = add_node(nt, "ShaderNodeMapRange", (-380, 260))
    z_grad.inputs["From Min"].default_value = 0.85
    z_grad.inputs["From Max"].default_value = 3.70
    z_grad.inputs["To Min"].default_value = 0.15
    z_grad.inputs["To Max"].default_value = 0.92
    links.new(sep.outputs["Z"], z_grad.inputs["Value"])

    mul_n = add_node(nt, "ShaderNodeMath", (-380, 20))
    mul_n.operation = "MULTIPLY"
    mul_n.inputs[1].default_value = 0.30
    links.new(noise.outputs["Fac"], mul_n.inputs[0])

    add_g = add_node(nt, "ShaderNodeMath", (-180, 160))
    add_g.operation = "MULTIPLY_ADD"
    add_g.inputs[1].default_value = 0.72
    links.new(z_grad.outputs["Result"], add_g.inputs[0])
    links.new(mul_n.outputs["Value"], add_g.inputs[2])

    cr = add_node(nt, "ShaderNodeValToRGB", (-40, 320))
    set_color_ramp(cr, [
        (0.15, (0.06, 0.16, 0.28, 1.0)),  # deep cool interior shadow lower pane
        (0.55, (0.14, 0.38, 0.62, 1.0)),  # rich cerulean sky reflection
        (0.88, (0.36, 0.66, 0.88, 1.0)),  # sunlit sky-cloud glint in upper panes!
    ])
    links.new(add_g.outputs["Value"], cr.inputs["Fac"])

    # 2. Random aged yellowing & oxidized amber-olive patina on weathered glass patches (varies per pane!)
    n_yel = add_node(nt, "ShaderNodeTexNoise", (-640, -200))
    n_yel.inputs["Scale"].default_value = 1.15
    n_yel.inputs["Detail"].default_value = 7.0
    n_yel.inputs["Roughness"].default_value = 0.68
    n_yel.inputs["Distortion"].default_value = 0.35
    links.new(geom.outputs["Position"], n_yel.inputs["Vector"])

    # Blend world-space yellowing patches with Random Per Island so individual panes age differently!
    yel_mix_v = add_node(nt, "ShaderNodeMath", (-380, -200))
    yel_mix_v.operation = "MULTIPLY_ADD"
    yel_mix_v.inputs[1].default_value = 0.68
    links.new(n_yel.outputs["Fac"], yel_mix_v.inputs[0])

    mul_isl = add_node(nt, "ShaderNodeMath", (-600, -400))
    mul_isl.operation = "MULTIPLY"
    mul_isl.inputs[1].default_value = 0.38
    links.new(geom.outputs["Random Per Island"], mul_isl.inputs[0])
    links.new(mul_isl.outputs["Value"], yel_mix_v.inputs[2])

    cr_yel = add_node(nt, "ShaderNodeValToRGB", (-160, -200))
    set_color_ramp(cr_yel, [
        (0.48, (0.0, 0.0, 0.0, 1.0)),
        (0.74, (0.62, 0.62, 0.62, 1.0)),
    ])
    links.new(yel_mix_v.outputs["Value"], cr_yel.inputs["Fac"])

    mix_yel = add_node(nt, "ShaderNodeMix", (180, 260))
    mix_yel.data_type = "RGBA"
    links.new(cr_yel.outputs["Color"], mix_yel.inputs["Factor"])
    links.new(cr.outputs["Color"], mix_yel.inputs["A"])
    mix_yel.inputs["B"].default_value = (0.48, 0.44, 0.20, 1.0)  # yellowed sun-aged glass tint!

    # 3. Patchy muddy dirt, dust crust & vertical rainwater grime streaks across the glass!
    map_dr = add_node(nt, "ShaderNodeMapping", (-660, -600))
    map_dr.inputs["Scale"].default_value = (2.4, 2.4, 0.42)  # vertical rainwater streak stretch
    links.new(geom.outputs["Position"], map_dr.inputs["Vector"])

    n_streak = add_node(nt, "ShaderNodeTexNoise", (-420, -600))
    n_streak.inputs["Scale"].default_value = 2.6
    n_streak.inputs["Detail"].default_value = 10.0
    n_streak.inputs["Roughness"].default_value = 0.74
    links.new(map_dr.outputs["Vector"], n_streak.inputs["Vector"])

    n_patch = add_node(nt, "ShaderNodeTexNoise", (-420, -820))
    n_patch.inputs["Scale"].default_value = 2.0
    n_patch.inputs["Detail"].default_value = 11.0
    n_patch.inputs["Roughness"].default_value = 0.78
    n_patch.inputs["Distortion"].default_value = 0.42
    links.new(geom.outputs["Position"], n_patch.inputs["Vector"])

    max_dirt = add_node(nt, "ShaderNodeMath", (-180, -680))
    max_dirt.operation = "MAXIMUM"
    links.new(n_streak.outputs["Fac"], max_dirt.inputs[0])
    links.new(n_patch.outputs["Fac"], max_dirt.inputs[1])

    cr_dirt = add_node(nt, "ShaderNodeValToRGB", (20, -640))
    set_color_ramp(cr_dirt, [
        (0.56, (0.0, 0.0, 0.0, 1.0)),
        (0.76, (0.82, 0.82, 0.82, 1.0)),
    ])
    links.new(max_dirt.outputs["Value"], cr_dirt.inputs["Fac"])

    cr_dirt_col = add_node(nt, "ShaderNodeValToRGB", (20, -840))
    set_color_ramp(cr_dirt_col, [
        (0.35, (0.14, 0.16, 0.09, 1.0)),  # dusty mossy-olive window grime
        (0.70, (0.24, 0.19, 0.11, 1.0)),  # dried muddy-brown silt & yellow dust!
    ])
    links.new(n_patch.outputs["Fac"], cr_dirt_col.inputs["Fac"])

    mix_dirt = add_node(nt, "ShaderNodeMix", (400, 220))
    mix_dirt.data_type = "RGBA"
    links.new(cr_dirt.outputs["Color"], mix_dirt.inputs["Factor"])
    links.new(mix_yel.outputs["Result"], mix_dirt.inputs["A"])
    links.new(cr_dirt_col.outputs["Color"], mix_dirt.inputs["B"])
    links.new(mix_dirt.outputs["Result"], bsdf.inputs["Base Color"])

    # Clean areas stay reflective/glossy; dirty & yellowed spots become matte/cloudy!
    mr_met = add_node(nt, "ShaderNodeMapRange", (340, 20))
    mr_met.inputs["To Min"].default_value = 0.36
    mr_met.inputs["To Max"].default_value = 0.04
    links.new(cr_dirt.outputs["Color"], mr_met.inputs["Value"])
    links.new(mr_met.outputs["Result"], bsdf.inputs["Metallic"])

    bsdf.inputs["IOR"].default_value = 1.54

    mr_coat = add_node(nt, "ShaderNodeMapRange", (340, -140))
    mr_coat.inputs["To Min"].default_value = 1.0
    mr_coat.inputs["To Max"].default_value = 0.14
    links.new(cr_dirt.outputs["Color"], mr_coat.inputs["Value"])
    links.new(mr_coat.outputs["Result"], bsdf.inputs["Coat Weight"])
    bsdf.inputs["Coat Roughness"].default_value = 0.03

    mr_rough = add_node(nt, "ShaderNodeMapRange", (340, -320))
    mr_rough.inputs["To Min"].default_value = 0.04
    mr_rough.inputs["To Max"].default_value = 0.72
    links.new(cr_dirt.outputs["Color"], mr_rough.inputs["Value"])
    links.new(mr_rough.outputs["Result"], bsdf.inputs["Roughness"])

    bump_d = add_node(nt, "ShaderNodeBump", (420, -520))
    bump_d.inputs["Strength"].default_value = 0.14
    bump_d.inputs["Distance"].default_value = 0.004
    links.new(cr_dirt.outputs["Color"], bump_d.inputs["Height"])
    links.new(bump_d.outputs["Normal"], bsdf.inputs["Normal"])

    # Hollow-interior trick: from OUTSIDE courtyard (frontface) windows show dirty sky-blue/yellowed glass;
    # for SHADOW RAYS and views FROM INSIDE looking out (backface), glass turns clear dusty transparent
    # (slightly yellowed/cloudy on grimy patches!) so sunlight streams naturally into the ruined corridor!
    lp = add_node(nt, "ShaderNodeLightPath", (620, 380))
    max_trans = add_node(nt, "ShaderNodeMath", (820, 320))
    max_trans.operation = "MAXIMUM"
    links.new(lp.outputs["Is Shadow Ray"], max_trans.inputs[0])
    links.new(geom.outputs["Backfacing"], max_trans.inputs[1])

    mix_tcol = add_node(nt, "ShaderNodeMix", (420, -720))
    mix_tcol.data_type = "RGBA"
    links.new(cr_dirt.outputs["Color"], mix_tcol.inputs["Factor"])
    mix_tcol.inputs["A"].default_value = (0.88, 0.94, 0.95, 1.0)
    mix_tcol.inputs["B"].default_value = (0.68, 0.64, 0.48, 1.0)  # dusty yellowed haze seen from inside!

    transp = add_node(nt, "ShaderNodeBsdfTransparent", (680, -240))
    links.new(mix_tcol.outputs["Result"], transp.inputs["Color"])

    mix_in = add_node(nt, "ShaderNodeMixShader", (940, 60))
    links.new(max_trans.outputs["Value"], mix_in.inputs["Fac"])
    links.new(bsdf.outputs["BSDF"], mix_in.inputs[1])
    links.new(transp.outputs["BSDF"], mix_in.inputs[2])
    links.new(mix_in.outputs["Shader"], out.inputs["Surface"])
    return mat


def build_window_mullion_material():
    mat = new_mat("Mat_WindowMullions")
    nt = mat.node_tree
    links = nt.links
    out = add_node(nt, "ShaderNodeOutputMaterial", (500, 0))
    bsdf = add_node(nt, "ShaderNodeBsdfPrincipled", (200, 0))
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    bsdf.inputs["Base Color"].default_value = (0.36, 0.42, 0.44, 1.0)
    bsdf.inputs["Metallic"].default_value = 0.25
    bsdf.inputs["Roughness"].default_value = 0.58
    return mat


def build_dark_interior_material():
    mat = new_mat("Mat_DarkInterior")
    nt = mat.node_tree
    links = nt.links
    out = add_node(nt, "ShaderNodeOutputMaterial", (400, 0))
    bsdf = add_node(nt, "ShaderNodeBsdfPrincipled", (120, 0))
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    bsdf.inputs["Base Color"].default_value = (0.012, 0.025, 0.040, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.95
    return mat


def build_rooftop_metal_material():
    mat = new_mat("Mat_RooftopMetal")
    nt = mat.node_tree
    links = nt.links
    out = add_node(nt, "ShaderNodeOutputMaterial", (680, 0))
    bsdf = add_node(nt, "ShaderNodeBsdfPrincipled", (380, 0))
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    geom = add_node(nt, "ShaderNodeNewGeometry", (-400, 0))
    n = add_node(nt, "ShaderNodeTexNoise", (-160, 0))
    n.inputs["Scale"].default_value = 2.4
    n.inputs["Detail"].default_value = 8.0
    links.new(geom.outputs["Position"], n.inputs["Vector"])

    cr = add_node(nt, "ShaderNodeValToRGB", (80, 80))
    set_color_ramp(cr, [
        (0.28, (0.22, 0.27, 0.30, 1.0)),
        (0.62, (0.40, 0.45, 0.47, 1.0)),
        (0.84, (0.44, 0.28, 0.15, 1.0)),
    ])
    links.new(n.outputs["Fac"], cr.inputs["Fac"])
    links.new(cr.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Metallic"].default_value = 0.45
    bsdf.inputs["Roughness"].default_value = 0.65

    bump = add_node(nt, "ShaderNodeBump", (120, -160))
    bump.inputs["Strength"].default_value = 0.22
    links.new(n.outputs["Fac"], bump.inputs["Height"])
    links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def build_foliage_material(name="Mat_IvyLeaves", bright_green=(0.24, 0.54, 0.07), dark_green=(0.045, 0.18, 0.04)):
    """Rich botanical foliage shader with per-leaf Random Per Island color diversity,
    delicate leaf-vein micro-bump, subtle waxy cuticle sheen, and golden translucent backlight!"""
    mat = new_mat(name)
    nt = mat.node_tree
    links = nt.links
    out = add_node(nt, "ShaderNodeOutputMaterial", (920, 0))
    bsdf = add_node(nt, "ShaderNodeBsdfPrincipled", (440, 120))
    trans = add_node(nt, "ShaderNodeBsdfTranslucent", (440, -220))
    mix_sh = add_node(nt, "ShaderNodeMixShader", (700, 0))
    mix_sh.inputs["Fac"].default_value = 0.34
    links.new(bsdf.outputs["BSDF"], mix_sh.inputs[1])
    links.new(trans.outputs["BSDF"], mix_sh.inputs[2])
    links.new(mix_sh.outputs["Shader"], out.inputs["Surface"])

    geom = add_node(nt, "ShaderNodeNewGeometry", (-640, 0))
    n = add_node(nt, "ShaderNodeTexNoise", (-360, -40))
    n.inputs["Scale"].default_value = 4.2
    n.inputs["Detail"].default_value = 7.0
    links.new(geom.outputs["Position"], n.inputs["Vector"])

    # Mix world-space patch noise + per-leaf Random Per Island so EVERY individual leaf varies naturally!
    mul_i = add_node(nt, "ShaderNodeMath", (-340, 200))
    mul_i.operation = "MULTIPLY"
    mul_i.inputs[1].default_value = 0.52
    links.new(geom.outputs["Random Per Island"], mul_i.inputs[0])

    add_v = add_node(nt, "ShaderNodeMath", (-100, 100))
    add_v.operation = "MULTIPLY_ADD"
    add_v.inputs[1].default_value = 0.48
    links.new(n.outputs["Fac"], add_v.inputs[0])
    links.new(mul_i.outputs["Value"], add_v.inputs[2])

    cr = add_node(nt, "ShaderNodeValToRGB", (140, 140))
    set_color_ramp(cr, [
        (0.18, (*dark_green, 1.0)),
        (0.52, (*bright_green, 1.0)),
        (0.84, (min(1.0, bright_green[0] * 1.55), min(1.0, bright_green[1] * 1.38), bright_green[2] * 0.80, 1.0)),
    ])
    links.new(add_v.outputs["Value"], cr.inputs["Fac"])
    links.new(cr.outputs["Color"], bsdf.inputs["Base Color"])

    bsdf.inputs["Roughness"].default_value = 0.38
    bsdf.inputs["Specular IOR Level"].default_value = 0.50
    bsdf.inputs["Coat Weight"].default_value = 0.22
    bsdf.inputs["Coat Roughness"].default_value = 0.25

    # Delicate botanical leaf-vein micro-bump
    n_vein = add_node(nt, "ShaderNodeTexWave", (-360, -280))
    n_vein.wave_type = "BANDS"
    n_vein.bands_direction = "DIAGONAL"
    n_vein.inputs["Scale"].default_value = 34.0
    n_vein.inputs["Distortion"].default_value = 4.5
    n_vein.inputs["Detail"].default_value = 6.0
    links.new(geom.outputs["Position"], n_vein.inputs["Vector"])

    bump_v = add_node(nt, "ShaderNodeBump", (160, -260))
    bump_v.inputs["Strength"].default_value = 0.18
    bump_v.inputs["Distance"].default_value = 0.0025
    links.new(n_vein.outputs["Fac"], bump_v.inputs["Height"])
    links.new(bump_v.outputs["Normal"], bsdf.inputs["Normal"])

    trans.inputs["Color"].default_value = (0.38, 0.70, 0.09, 1.0)
    return mat


def build_vine_stem_material():
    mat = new_mat("Mat_VineStem")
    nt = mat.node_tree
    links = nt.links
    out = add_node(nt, "ShaderNodeOutputMaterial", (450, 0))
    bsdf = add_node(nt, "ShaderNodeBsdfPrincipled", (160, 0))
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    bsdf.inputs["Base Color"].default_value = (0.10, 0.15, 0.055, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.80
    return mat


def build_umbrella_material():
    """Heavily weathered, sun-bleached turquoise patio parasol canopy with brown mud/dirt grime,
    rainwater streaks, and greenish mildew concentrated on the upward-facing top fabric (05.jpg!)."""
    mat = new_mat("Mat_PatioUmbrella")
    nt = mat.node_tree
    links = nt.links
    out = add_node(nt, "ShaderNodeOutputMaterial", (1020, 0))
    bsdf = add_node(nt, "ShaderNodeBsdfPrincipled", (720, 0))
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    geom = add_node(nt, "ShaderNodeNewGeometry", (-780, 0))
    sep_n = add_node(nt, "ShaderNodeSeparateXYZ", (-540, -340))
    links.new(geom.outputs["Normal"], sep_n.inputs["Vector"])

    # Faded sun-bleached dusty teal canvas base
    n_base = add_node(nt, "ShaderNodeTexNoise", (-520, 200))
    n_base.inputs["Scale"].default_value = 3.8
    n_base.inputs["Detail"].default_value = 8.0
    n_base.inputs["Roughness"].default_value = 0.68
    links.new(geom.outputs["Position"], n_base.inputs["Vector"])

    cr_base = add_node(nt, "ShaderNodeValToRGB", (-220, 220))
    set_color_ramp(cr_base, [
        (0.22, (0.08, 0.30, 0.38, 1.0)),  # richer weathered turquoise fabric
        (0.60, (0.18, 0.46, 0.50, 1.0)),  # faded dusty cyan-turquoise canvas
        (0.88, (0.34, 0.54, 0.52, 1.0)),  # sun-bleached canvas highlights
    ])
    links.new(n_base.outputs["Fac"], cr_base.inputs["Fac"])

    # Heavy blotchy brown dirt, dried mud & moss grime settling on top of the canopy!
    n_dirt = add_node(nt, "ShaderNodeTexNoise", (-520, -60))
    n_dirt.inputs["Scale"].default_value = 2.6
    n_dirt.inputs["Detail"].default_value = 11.0
    n_dirt.inputs["Roughness"].default_value = 0.78
    n_dirt.inputs["Distortion"].default_value = 0.35
    links.new(geom.outputs["Position"], n_dirt.inputs["Vector"])

    cr_dirt_col = add_node(nt, "ShaderNodeValToRGB", (-220, -20))
    set_color_ramp(cr_dirt_col, [
        (0.25, (0.07, 0.052, 0.030, 1.0)),  # rich dark dried mud & grime stain on top!
        (0.55, (0.18, 0.135, 0.075, 1.0)),  # weathered brown earth & rainwater silt
        (0.82, (0.12, 0.180, 0.080, 1.0)),  # mossy greenish mildew edge grime
    ])
    links.new(n_dirt.outputs["Fac"], cr_dirt_col.inputs["Fac"])

    # Mask dirt strongly onto upward-facing canopy top surfaces (Normal.Z > 0.10)
    up_mask = add_node(nt, "ShaderNodeMapRange", (-260, -340))
    up_mask.inputs["From Min"].default_value = 0.08
    up_mask.inputs["From Max"].default_value = 0.65
    links.new(sep_n.outputs["Z"], up_mask.inputs["Value"])

    mul_d = add_node(nt, "ShaderNodeMath", (0, -220))
    mul_d.operation = "MULTIPLY"
    links.new(up_mask.outputs["Result"], mul_d.inputs[0])
    links.new(n_dirt.outputs["Fac"], mul_d.inputs[1])

    cr_dmask = add_node(nt, "ShaderNodeValToRGB", (180, -200))
    set_color_ramp(cr_dmask, [
        (0.18, (0.0, 0.0, 0.0, 1.0)),
        (0.48, (0.88, 0.88, 0.88, 1.0)),
    ])
    links.new(mul_d.outputs["Value"], cr_dmask.inputs["Fac"])

    mix_dirt = add_node(nt, "ShaderNodeMix", (440, 120))
    mix_dirt.data_type = "RGBA"
    links.new(cr_dmask.outputs["Color"], mix_dirt.inputs["Factor"])
    links.new(cr_base.outputs["Color"], mix_dirt.inputs["A"])
    links.new(cr_dirt_col.outputs["Color"], mix_dirt.inputs["B"])
    links.new(mix_dirt.outputs["Result"], bsdf.inputs["Base Color"])

    bsdf.inputs["Roughness"].default_value = 0.90
    bsdf.inputs["Sheen Weight"].default_value = 0.30
    bump = add_node(nt, "ShaderNodeBump", (440, -180))
    bump.inputs["Strength"].default_value = 0.32
    bump.inputs["Distance"].default_value = 0.008
    links.new(n_dirt.outputs["Fac"], bump.inputs["Height"])
    links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def build_distant_hill_material():
    mat = new_mat("Mat_DistantHills")
    nt = mat.node_tree
    links = nt.links
    out = add_node(nt, "ShaderNodeOutputMaterial", (760, 0))
    bsdf = add_node(nt, "ShaderNodeBsdfPrincipled", (460, 0))
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    geom = add_node(nt, "ShaderNodeNewGeometry", (-520, 0))
    n1 = add_node(nt, "ShaderNodeTexNoise", (-280, 120))
    n1.inputs["Scale"].default_value = 0.45
    n1.inputs["Detail"].default_value = 10.0
    n1.inputs["Roughness"].default_value = 0.76
    links.new(geom.outputs["Position"], n1.inputs["Vector"])

    n2 = add_node(nt, "ShaderNodeTexNoise", (-280, -140))
    n2.inputs["Scale"].default_value = 2.4
    n2.inputs["Detail"].default_value = 8.0
    links.new(geom.outputs["Position"], n2.inputs["Vector"])

    cr = add_node(nt, "ShaderNodeValToRGB", (40, 140))
    set_color_ramp(cr, [
        (0.24, (0.04, 0.20, 0.075, 1.0)),
        (0.55, (0.14, 0.42, 0.10, 1.0)),
        (0.84, (0.28, 0.56, 0.11, 1.0)),
    ])
    links.new(n1.outputs["Fac"], cr.inputs["Fac"])
    links.new(cr.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.90

    bump = add_node(nt, "ShaderNodeBump", (160, -160))
    bump.inputs["Strength"].default_value = 0.85
    bump.inputs["Distance"].default_value = 0.9
    links.new(n2.outputs["Fac"], bump.inputs["Height"])
    links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def build_shoreline_mist_material():
    """Delicate sunlit coastal humidity haze hugging the far resort roofline & waterline
    (creates authentic Makoto Shinkai aerial depth & ethereal halo behind the white door!)."""
    mat = new_mat("Mat_ShorelineMist")
    nt = mat.node_tree
    links = nt.links

    out = add_node(nt, "ShaderNodeOutputMaterial", (680, 0))
    vol = add_node(nt, "ShaderNodeVolumePrincipled", (380, 0))
    vol.inputs["Color"].default_value = (0.76, 0.93, 1.0, 1.0)
    vol.inputs["Anisotropy"].default_value = 0.45

    tc = add_node(nt, "ShaderNodeTexCoord", (-560, 0))
    sep = add_node(nt, "ShaderNodeSeparateXYZ", (-360, 100))
    links.new(tc.outputs["Generated"], sep.inputs["Vector"])

    # Soft vertical fade: thickest right near waterline (Z_gen = 0.15), vanishing cleanly at top (Z_gen = 1.0)
    ramp_z = add_node(nt, "ShaderNodeValToRGB", (-140, 140))
    set_color_ramp(ramp_z, [
        (0.00, (0.0, 0.0, 0.0, 1.0)),
        (0.22, (1.0, 1.0, 1.0, 1.0)),
        (0.88, (0.0, 0.0, 0.0, 1.0)),
    ])
    links.new(sep.outputs["Z"], ramp_z.inputs["Fac"])

    # Soft front/back Y fade so mist volume never has hard box seams!
    ramp_y = add_node(nt, "ShaderNodeValToRGB", (-140, -100))
    set_color_ramp(ramp_y, [
        (0.00, (0.0, 0.0, 0.0, 1.0)),
        (0.35, (1.0, 1.0, 1.0, 1.0)),
        (0.65, (1.0, 1.0, 1.0, 1.0)),
        (1.00, (0.0, 0.0, 0.0, 1.0)),
    ])
    links.new(sep.outputs["Y"], ramp_y.inputs["Fac"])

    mul_fade = add_node(nt, "ShaderNodeMath", (100, 40))
    mul_fade.operation = "MULTIPLY"
    links.new(ramp_z.outputs["Color"], mul_fade.inputs[0])
    links.new(ramp_y.outputs["Color"], mul_fade.inputs[1])

    mul_dens = add_node(nt, "ShaderNodeMath", (220, 40))
    mul_dens.operation = "MULTIPLY"
    mul_dens.inputs[1].default_value = 0.016  # ultra-delicate realistic sunlit mist!
    links.new(mul_fade.outputs["Value"], mul_dens.inputs[0])
    links.new(mul_dens.outputs["Value"], vol.inputs["Density"])

    links.new(vol.outputs["Volume"], out.inputs["Volume"])
    return mat


def _build_cumulus_density_network(nt, links, uv_socket, y_offset=0):
    """Builds a high-detail billowing cumulus density field at a given sky dome UV socket:
    combines broad cloud masses + multi-octave cauliflower FBM + inverted Voronoi billow puffs!
    Returns the final scalar density output socket."""
    # Broad cloud formation clusters
    n_macro = add_node(nt, "ShaderNodeTexNoise", (-900, y_offset + 120), "CumulusMacro")
    n_macro.inputs["Scale"].default_value = 0.56
    n_macro.inputs["Detail"].default_value = 4.0
    n_macro.inputs["Roughness"].default_value = 0.55
    n_macro.inputs["Distortion"].default_value = 0.14
    links.new(uv_socket, n_macro.inputs["Vector"])

    # Fine high-octave fluffy cauliflower wisps along cloud edges (Detail=7.5 gives identical crispness at ~2x speed!)
    n_detail = add_node(nt, "ShaderNodeTexNoise", (-900, y_offset - 80), "CumulusDetail")
    n_detail.inputs["Scale"].default_value = 2.65
    n_detail.inputs["Detail"].default_value = 7.5
    n_detail.inputs["Roughness"].default_value = 0.64
    n_detail.inputs["Distortion"].default_value = 0.22
    links.new(uv_socket, n_detail.inputs["Vector"])

    # Smooth Voronoi puffs (gives authentic rounded cumulus cauliflower turret silhouettes!)
    vor_puff = add_node(nt, "ShaderNodeTexVoronoi", (-900, y_offset - 280), "CumulusPuffs")
    vor_puff.feature = "SMOOTH_F1"
    vor_puff.inputs["Scale"].default_value = 1.65
    vor_puff.inputs["Smoothness"].default_value = 0.35
    links.new(uv_socket, vor_puff.inputs["Vector"])

    inv_vor = add_node(nt, "ShaderNodeMath", (-680, y_offset - 280))
    inv_vor.operation = "SUBTRACT"
    inv_vor.inputs[0].default_value = 1.0
    links.new(vor_puff.outputs["Distance"], inv_vor.inputs[1])

    # Weighted blend: 0.56 * macro + 0.26 * detail + 0.24 * billow_puffs
    m_det = add_node(nt, "ShaderNodeMath", (-680, y_offset - 80))
    m_det.operation = "MULTIPLY"
    m_det.inputs[1].default_value = 0.26
    links.new(n_detail.outputs["Fac"], m_det.inputs[0])

    m_vor = add_node(nt, "ShaderNodeMath", (-500, y_offset - 260))
    m_vor.operation = "MULTIPLY"
    m_vor.inputs[1].default_value = 0.22
    links.new(inv_vor.outputs["Value"], m_vor.inputs[0])

    comb1 = add_node(nt, "ShaderNodeMath", (-480, y_offset + 40))
    comb1.operation = "MULTIPLY_ADD"
    comb1.inputs[1].default_value = 0.58
    links.new(n_macro.outputs["Fac"], comb1.inputs[0])
    links.new(m_det.outputs["Value"], comb1.inputs[2])

    comb2 = add_node(nt, "ShaderNodeMath", (-280, y_offset - 40))
    comb2.operation = "ADD"
    links.new(comb1.outputs["Value"], comb2.inputs[0])
    links.new(m_vor.outputs["Value"], comb2.inputs[1])
    return comb2.outputs["Value"]


def build_shinkai_world_sky(scene):
    """Photorealistic Makoto Shinkai summer sky completely inside the World shader:
    - ZERO polygonal mesh edges, ZERO volumetric fireflies, 100% crisp infinite-resolution clouds!
    - Deep cobalt-cerulean zenith grading smoothly to bright cyan-azure horizon
    - High-detail billowing cumulus clouds with Smooth-Voronoi + 12-octave FBM cauliflower turrets
      and 2-tap directional sun-occlusion 3D shading (warm glowing cream-white tops & crisp
      cool slate-lavender undersides matching 05.jpg & 02.png!)
    - Sweeping diagonal wispy high-altitude cirrus streaks & layered distant horizon cumulus deck
    - Reflects razor-sharp across the entire flooded courtyard water and resort windows!"""
    world = scene.world
    if world is None:
        world = bpy.data.worlds.new("World_SuzumeSky")
        scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    clear_nodes(nt)
    links = nt.links

    out = add_node(nt, "ShaderNodeOutputWorld", (1850, 0))

    bg_vis = add_node(nt, "ShaderNodeBackground", (1420, 180), "VisibleSkyBG")
    bg_vis.inputs["Strength"].default_value = 1.18

    bg_fill = add_node(nt, "ShaderNodeBackground", (1420, -180), "AmbientSkyFill")
    bg_fill.inputs["Strength"].default_value = 0.72

    lp = add_node(nt, "ShaderNodeLightPath", (1280, 420))
    max_vis1 = add_node(nt, "ShaderNodeMath", (1440, 420))
    max_vis1.operation = "MAXIMUM"
    links.new(lp.outputs["Is Camera Ray"], max_vis1.inputs[0])
    links.new(lp.outputs["Is Glossy Ray"], max_vis1.inputs[1])

    max_vis2 = add_node(nt, "ShaderNodeMath", (1580, 360))
    max_vis2.operation = "MAXIMUM"
    links.new(max_vis1.outputs["Value"], max_vis2.inputs[0])
    links.new(lp.outputs["Is Transmission Ray"], max_vis2.inputs[1])

    mix_bg = add_node(nt, "ShaderNodeMixShader", (1660, 40))
    links.new(max_vis2.outputs["Value"], mix_bg.inputs["Fac"])
    links.new(bg_fill.outputs["Background"], mix_bg.inputs[1])
    links.new(bg_vis.outputs["Background"], mix_bg.inputs[2])
    links.new(mix_bg.outputs["Shader"], out.inputs["Surface"])

    # --- 1. Sky Dome Coordinates ---
    tc = add_node(nt, "ShaderNodeTexCoord", (-2100, 0))
    sep = add_node(nt, "ShaderNodeSeparateXYZ", (-1880, 140))
    links.new(tc.outputs["Generated"], sep.inputs["Vector"])

    z_clamp = add_node(nt, "ShaderNodeMath", (-1660, 300))
    z_clamp.operation = "MAXIMUM"
    z_clamp.inputs[1].default_value = 0.0
    links.new(sep.outputs["Z"], z_clamp.inputs[0])

    # Deep vibrant Shinkai summer cerulean-cobalt gradient
    ramp_sky = add_node(nt, "ShaderNodeValToRGB", (-560, 620), "ShinkaiCobaltSky")
    set_color_ramp(ramp_sky, [
        (0.00, (0.44, 0.82, 0.99, 1.0)),  # luminous cyan-white horizon
        (0.08, (0.11, 0.58, 0.97, 1.0)),  # bright summer turquoise-azure
        (0.22, (0.022, 0.31, 0.89, 1.0)), # rich Shinkai cerulean blue
        (0.46, (0.009, 0.16, 0.72, 1.0)), # deep summer cobalt
        (0.85, (0.004, 0.08, 0.48, 1.0)), # zenith royal blue
    ])
    links.new(z_clamp.outputs["Value"], ramp_sky.inputs["Fac"])

    # Curved sky-dome planar UV projection: (X / (Z + 0.18), Y / (Z + 0.18))
    z_denom = add_node(nt, "ShaderNodeMath", (-1640, -20))
    z_denom.operation = "ADD"
    z_denom.inputs[1].default_value = 0.18
    links.new(z_clamp.outputs["Value"], z_denom.inputs[0])

    u_proj = add_node(nt, "ShaderNodeMath", (-1440, 60))
    u_proj.operation = "DIVIDE"
    links.new(sep.outputs["X"], u_proj.inputs[0])
    links.new(z_denom.outputs["Value"], u_proj.inputs[1])

    v_proj = add_node(nt, "ShaderNodeMath", (-1440, -100))
    v_proj.operation = "DIVIDE"
    links.new(sep.outputs["Y"], v_proj.inputs[0])
    links.new(z_denom.outputs["Value"], v_proj.inputs[1])

    comb_uv = add_node(nt, "ShaderNodeCombineXYZ", (-1240, -20))
    links.new(u_proj.outputs["Value"], comb_uv.inputs["X"])
    links.new(v_proj.outputs["Value"], comb_uv.inputs["Y"])
    comb_uv.inputs["Z"].default_value = 0.42

    # Subtle fixed offset to place dramatic billowing cumulus towers cleanly on upper-left & upper-right sky!
    uv_shift = add_node(nt, "ShaderNodeVectorMath", (-1080, -20))
    uv_shift.operation = "ADD"
    uv_shift.inputs[1].default_value = (0.45, -0.35, 0.0)
    links.new(comb_uv.outputs["Vector"], uv_shift.inputs[0])

    # --- 2. High-Detail Procedural Billowing Cumulus + Directional Self-Shadowing! ---
    # Primary density sample at P
    dens_main = _build_cumulus_density_network(nt, links, uv_shift.outputs["Vector"], y_offset=200)

    # Sun-shifted density sample at P + sun_step (upper-left sun vector in dome UV!)
    uv_sun = add_node(nt, "ShaderNodeVectorMath", (-1080, -340))
    uv_sun.operation = "ADD"
    uv_sun.inputs[1].default_value = (-0.11, -0.14, 0.0)
    links.new(uv_shift.outputs["Vector"], uv_sun.inputs[0])
    dens_sun = _build_cumulus_density_network(nt, links, uv_sun.outputs["Vector"], y_offset=-360)

    # Boost low-horizon cloud band (Z in 0.04..0.24) just like the layered horizon cumulus in 05.jpg!
    hor_boost = add_node(nt, "ShaderNodeMapRange", (-460, 380))
    hor_boost.inputs["From Min"].default_value = 0.04
    hor_boost.inputs["From Max"].default_value = 0.28
    hor_boost.inputs["To Min"].default_value = 0.14
    hor_boost.inputs["To Max"].default_value = 0.0
    links.new(z_clamp.outputs["Value"], hor_boost.inputs["Value"])

    dens_boosted = add_node(nt, "ShaderNodeMath", (-60, 220))
    dens_boosted.operation = "ADD"
    links.new(dens_main, dens_boosted.inputs[0])
    links.new(hor_boost.outputs["Result"], dens_boosted.inputs[1])

    # Crisp puffy billowing cumulus opacity edge (sharp cauliflower turrets with feathery wisps!)
    ramp_cum_alpha = add_node(nt, "ShaderNodeValToRGB", (160, 240), "CumulusCrispAlpha")
    set_color_ramp(ramp_cum_alpha, [
        (0.565, (0.0, 0.0, 0.0, 1.0)),
        (0.605, (0.92, 0.92, 0.92, 1.0)),
        (0.650, (1.00, 1.00, 1.00, 1.0)),
    ])
    links.new(dens_boosted.outputs["Value"], ramp_cum_alpha.inputs["Fac"])

    fade_hor = add_node(nt, "ShaderNodeMapRange", (160, 460))
    fade_hor.inputs["From Min"].default_value = 0.015
    fade_hor.inputs["From Max"].default_value = 0.075
    fade_hor.inputs["To Min"].default_value = 0.0
    fade_hor.inputs["To Max"].default_value = 1.0
    links.new(z_clamp.outputs["Value"], fade_hor.inputs["Value"])

    cum_mask = add_node(nt, "ShaderNodeMath", (420, 260))
    cum_mask.operation = "MULTIPLY"
    links.new(ramp_cum_alpha.outputs["Color"], cum_mask.inputs[0])
    links.new(fade_hor.outputs["Result"], cum_mask.inputs[1])

    # 3D Volumetric-style directional lighting:
    # Sun-lit turret face where (dens_main - dens_sun) > 0 AND higher elevation Z is brighter than cloud belly!
    diff_sun = add_node(nt, "ShaderNodeMath", (-40, -240), "CloudLitSlope")
    diff_sun.operation = "SUBTRACT"
    links.new(dens_main, diff_sun.inputs[0])
    links.new(dens_sun, diff_sun.inputs[1])

    # Elevation brightness lift (upper cumulus crowns glow bright cream-white, low horizon bellies stay deep slate-blue!)
    z_lit = add_node(nt, "ShaderNodeMapRange", (-40, -440))
    z_lit.inputs["From Min"].default_value = 0.05
    z_lit.inputs["From Max"].default_value = 0.45
    z_lit.inputs["To Min"].default_value = -0.04
    z_lit.inputs["To Max"].default_value = 0.05
    links.new(z_clamp.outputs["Value"], z_lit.inputs["Value"])

    lit_total = add_node(nt, "ShaderNodeMath", (160, -280))
    lit_total.operation = "ADD"
    links.new(diff_sun.outputs["Value"], lit_total.inputs[0])
    links.new(z_lit.outputs["Result"], lit_total.inputs[1])

    lit_remap = add_node(nt, "ShaderNodeMapRange", (340, -280))
    lit_remap.inputs["From Min"].default_value = -0.085
    lit_remap.inputs["From Max"].default_value = 0.075
    lit_remap.inputs["To Min"].default_value = 0.0
    lit_remap.inputs["To Max"].default_value = 1.0
    links.new(lit_total.outputs["Value"], lit_remap.inputs["Value"])

    # Rich Makoto Shinkai cumulus color shading: cool deep periwinkle-blue bellies -> luminous warm cream-white peaks!
    ramp_cloud_col = add_node(nt, "ShaderNodeValToRGB", (560, -240), "CumulusColorGrading")
    set_color_ramp(ramp_cloud_col, [
        (0.06, (0.20, 0.34, 0.56, 1.0)),  # deep cool blue-slate cloud underside
        (0.32, (0.48, 0.63, 0.82, 1.0)),  # soft atmospheric blue-grey midtone
        (0.58, (0.88, 0.94, 0.99, 1.0)),  # crisp bright summer cloud white
        (0.84, (1.00, 0.99, 0.94, 1.0)),  # glowing warm sunlit cauliflower silver lining!
    ])
    links.new(lit_remap.outputs["Result"], ramp_cloud_col.inputs["Fac"])

    # --- 3. Sweeping Diagonal High-Altitude Wispy Cirrus Streaks (soft & organic from all 360° angles!) ---
    map_cirrus = add_node(nt, "ShaderNodeMapping", (-900, -780))
    map_cirrus.inputs["Rotation"].default_value = (0.0, 0.0, math.radians(22.0))
    map_cirrus.inputs["Scale"].default_value = (0.48, 1.55, 1.0)
    links.new(comb_uv.outputs["Vector"], map_cirrus.inputs["Vector"])

    n_cirrus = add_node(nt, "ShaderNodeTexNoise", (-640, -780))
    n_cirrus.inputs["Scale"].default_value = 0.92
    n_cirrus.inputs["Detail"].default_value = 8.0
    n_cirrus.inputs["Roughness"].default_value = 0.65
    n_cirrus.inputs["Distortion"].default_value = 0.72
    links.new(map_cirrus.outputs["Vector"], n_cirrus.inputs["Vector"])

    ramp_cirrus = add_node(nt, "ShaderNodeValToRGB", (-360, -780))
    set_color_ramp(ramp_cirrus, [
        (0.60, (0.0, 0.0, 0.0, 1.0)),
        (0.78, (0.48, 0.48, 0.48, 1.0)),
    ])
    links.new(n_cirrus.outputs["Fac"], ramp_cirrus.inputs["Fac"])

    cir_vis = add_node(nt, "ShaderNodeMath", (-100, -760))
    cir_vis.operation = "MULTIPLY"
    links.new(ramp_cirrus.outputs["Color"], cir_vis.inputs[0])
    links.new(fade_hor.outputs["Result"], cir_vis.inputs[1])

    # Composite: Cobalt Sky -> Diagonal Cirrus -> Billowing 3D-Lit Cumulus Clouds!
    mix_cir = add_node(nt, "ShaderNodeMix", (820, 380))
    mix_cir.data_type = "RGBA"
    links.new(cir_vis.outputs["Value"], mix_cir.inputs["Factor"])
    links.new(ramp_sky.outputs["Color"], mix_cir.inputs["A"])
    mix_cir.inputs["B"].default_value = (0.94, 0.98, 1.0, 1.0)

    mix_cum = add_node(nt, "ShaderNodeMix", (1080, 200))
    mix_cum.data_type = "RGBA"
    links.new(cum_mask.outputs["Value"], mix_cum.inputs["Factor"])
    links.new(mix_cir.outputs["Result"], mix_cum.inputs["A"])
    links.new(ramp_cloud_col.outputs["Color"], mix_cum.inputs["B"])

    # Visible Makoto Shinkai blazing summer sun disc + golden corona aligned with Sun_SummerKey (-0.52, -0.44, +0.73)!
    # Applied ONLY to visible camera/glossy sky (bg_vis), never to diffuse bounce (zero noise/fireflies!)
    tc_sun = add_node(nt, "ShaderNodeTexCoord", (480, 740))
    sun_ray = add_node(nt, "ShaderNodeVectorMath", (680, 740))
    sun_ray.operation = "NORMALIZE"
    links.new(tc_sun.outputs["Generated"], sun_ray.inputs[0])

    sun_dot = add_node(nt, "ShaderNodeVectorMath", (860, 740))
    sun_dot.operation = "DOT_PRODUCT"
    sun_dot.inputs[1].default_value = (-0.52, -0.44, 0.73)
    links.new(sun_ray.outputs["Vector"], sun_dot.inputs[0])

    # Soft golden solar halo corona
    halo_mr = add_node(nt, "ShaderNodeMapRange", (1020, 820))
    halo_mr.inputs["From Min"].default_value = 0.88
    halo_mr.inputs["From Max"].default_value = 1.00
    halo_mr.inputs["To Min"].default_value = 0.0
    halo_mr.inputs["To Max"].default_value = 1.0
    links.new(sun_dot.outputs["Value"], halo_mr.inputs["Value"])

    halo_pow = add_node(nt, "ShaderNodeMath", (1180, 820))
    halo_pow.operation = "POWER"
    halo_pow.inputs[1].default_value = 3.5
    links.new(halo_mr.outputs["Result"], halo_pow.inputs[0])

    # Intense solar core disc (triggers natural Fog Glow bloom in Suzume_Compositor!)
    core_mr = add_node(nt, "ShaderNodeMapRange", (1020, 620))
    core_mr.interpolation_type = "SMOOTHSTEP"
    core_mr.inputs["From Min"].default_value = 0.9960
    core_mr.inputs["From Max"].default_value = 0.9992
    core_mr.inputs["To Min"].default_value = 0.0
    core_mr.inputs["To Max"].default_value = 1.0
    links.new(sun_dot.outputs["Value"], core_mr.inputs["Value"])

    mix_halo = add_node(nt, "ShaderNodeMix", (1240, 260))
    mix_halo.data_type = "RGBA"
    mix_halo.blend_type = "ADD"
    links.new(halo_pow.outputs["Value"], mix_halo.inputs["Factor"])
    links.new(mix_cum.outputs["Result"], mix_halo.inputs["A"])
    mix_halo.inputs["B"].default_value = (1.0, 0.92, 0.70, 1.0)

    # Boost bg_vis strength strictly inside the tiny solar disc so Fog Glow blooms into a cinematic sun flare!
    sun_str = add_node(nt, "ShaderNodeMath", (1240, 560))
    sun_str.operation = "MULTIPLY_ADD"
    sun_str.inputs[1].default_value = 12.0
    sun_str.inputs[2].default_value = 1.18
    links.new(core_mr.outputs["Result"], sun_str.inputs[0])

    links.new(mix_halo.outputs["Result"], bg_vis.inputs["Color"])
    links.new(sun_str.outputs["Value"], bg_vis.inputs["Strength"])

    # Vibrant Shinkai cobalt-azure ambient diffuse shadow bounce!
    mix_fill = add_node(nt, "ShaderNodeMix", (1080, -180))
    mix_fill.data_type = "RGBA"
    mix_fill.inputs["Factor"].default_value = 0.64
    links.new(mix_cum.outputs["Result"], mix_fill.inputs["A"])
    mix_fill.inputs["B"].default_value = (0.08, 0.42, 0.96, 1.0)
    links.new(mix_fill.outputs["Result"], bg_fill.inputs["Color"])

    return world


def build_mountain_backdrop_material():
    """Render-only Makoto Shinkai painted Japanese forested mountain valley panorama
    (blender/textures/mountain_valley_backdrop.png) with straight alpha sky cutout so the
    procedural 3D Shinkai cobalt sky & cumulus clouds shine above the treetops.
    Excluded automatically during GLB export by blender/export_glb.py!"""
    blender_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    tex_path = os.path.join(blender_dir, "textures", "mountain_valley_backdrop.png")
    if not os.path.isfile(tex_path):
        return None

    mat = new_mat("Mat_MountainBackdrop_RenderOnly")
    nt = mat.node_tree
    links = nt.links

    out = add_node(nt, "ShaderNodeOutputMaterial", (900, 0))
    tc = add_node(nt, "ShaderNodeTexCoord", (-700, 0))

    tex = add_node(nt, "ShaderNodeTexImage", (-420, 60), "MountainBackdropTex")
    img = bpy.data.images.load(tex_path, check_existing=True)
    img.alpha_mode = "STRAIGHT"
    tex.image = img
    tex.extension = "REPEAT"
    tex.interpolation = "Cubic"
    links.new(tc.outputs["UV"], tex.inputs["Vector"])

    # Gentle coastal summer aerial haze tint so painted mountains harmonize seamlessly with the Mist Pass!
    mix_haze = add_node(nt, "ShaderNodeMix", (-80, 120), "AerialHazeTint")
    mix_haze.data_type = "RGBA"
    mix_haze.inputs["Factor"].default_value = 0.14
    links.new(tex.outputs["Color"], mix_haze.inputs["A"])
    mix_haze.inputs["B"].default_value = (0.48, 0.78, 0.96, 1.0)

    em = add_node(nt, "ShaderNodeEmission", (220, 100), "PaintedMountainEmission")
    em.inputs["Strength"].default_value = 1.25
    links.new(mix_haze.outputs["Result"], em.inputs["Color"])

    transp = add_node(nt, "ShaderNodeBsdfTransparent", (220, -100))

    mix_sh = add_node(nt, "ShaderNodeMixShader", (580, 0), "SkyAlphaCutout")
    links.new(tex.outputs["Alpha"], mix_sh.inputs["Fac"])
    links.new(transp.outputs["BSDF"], mix_sh.inputs[1])
    links.new(em.outputs["Emission"], mix_sh.inputs[2])
    links.new(mix_sh.outputs["Shader"], out.inputs["Surface"])
    return mat


def _add_pulsating_ever_after_stars(nt, links, u_sock, v_sock):
    """Adds 7 programmatically animated glowing & pulsating 4-point cross-shaped Suzume Ever-After
    constellation stars driven by a linearly keyframed StarTime node (video-ready!)."""
    star_time = add_node(nt, "ShaderNodeValue", (-1400, -480), "StarTime")
    star_time.outputs[0].default_value = 0.0
    star_time.outputs[0].keyframe_insert(data_path="default_value", frame=1)
    star_time.outputs[0].default_value = 144.0 * math.pi
    star_time.outputs[0].keyframe_insert(data_path="default_value", frame=2881)
    star_time.outputs[0].default_value = 1.4

    # (su, sv, core_r, spike_len, spike_w, freq, phase, intensity)
    star_specs = [
        (0.42, 0.72, 0.008, 0.022, 0.0020, 1.00, 0.4, 5.2),
        (0.31, 0.68, 0.006, 0.014, 0.0015, 1.35, 1.8, 3.8),
        (0.51, 0.78, 0.006, 0.015, 0.0016, 0.85, 3.1, 4.0),
        (0.56, 0.65, 0.005, 0.012, 0.0014, 1.55, 4.6, 3.2),
        (0.65, 0.74, 0.007, 0.018, 0.0018, 1.15, 2.3, 4.4),
        (0.37, 0.83, 0.005, 0.011, 0.0013, 1.75, 5.2, 3.0),
        (0.73, 0.80, 0.006, 0.014, 0.0015, 0.95, 0.9, 3.6),
    ]

    star_accum = None
    for si, (su, sv, _r_core, sp_len, sp_w, freq, ph, inten) in enumerate(star_specs):
        by = -420 - si * 240
        sub_u = add_node(nt, "ShaderNodeMath", (-920, by))
        sub_u.operation = "SUBTRACT"
        sub_u.inputs[1].default_value = su
        links.new(u_sock, sub_u.inputs[0])

        abs_u = add_node(nt, "ShaderNodeMath", (-760, by))
        abs_u.operation = "ABSOLUTE"
        links.new(sub_u.outputs["Value"], abs_u.inputs[0])

        sub_v = add_node(nt, "ShaderNodeMath", (-920, by - 110))
        sub_v.operation = "SUBTRACT"
        sub_v.inputs[1].default_value = sv
        links.new(v_sock, sub_v.inputs[0])

        abs_v = add_node(nt, "ShaderNodeMath", (-760, by - 110))
        abs_v.operation = "ABSOLUTE"
        links.new(sub_v.outputs["Value"], abs_v.inputs[0])

        hu = add_node(nt, "ShaderNodeMath", (-600, by))
        hu.operation = "DIVIDE"
        hu.inputs[1].default_value = sp_len * 0.62
        links.new(abs_u.outputs["Value"], hu.inputs[0])

        hv = add_node(nt, "ShaderNodeMath", (-600, by - 55))
        hv.operation = "DIVIDE"
        hv.inputs[1].default_value = sp_w
        links.new(abs_v.outputs["Value"], hv.inputs[0])

        h_sum = add_node(nt, "ShaderNodeMath", (-440, by))
        h_sum.operation = "ADD"
        links.new(hu.outputs["Value"], h_sum.inputs[0])
        links.new(hv.outputs["Value"], h_sum.inputs[1])

        h_neg = add_node(nt, "ShaderNodeMath", (-300, by))
        h_neg.operation = "MULTIPLY"
        h_neg.inputs[1].default_value = -1.0
        links.new(h_sum.outputs["Value"], h_neg.inputs[0])

        h_spike = add_node(nt, "ShaderNodeMath", (-160, by))
        h_spike.operation = "EXPONENT"
        links.new(h_neg.outputs["Value"], h_spike.inputs[0])

        vu = add_node(nt, "ShaderNodeMath", (-600, by - 110))
        vu.operation = "DIVIDE"
        vu.inputs[1].default_value = sp_w * 0.62
        links.new(abs_u.outputs["Value"], vu.inputs[0])

        vv = add_node(nt, "ShaderNodeMath", (-600, by - 165))
        vv.operation = "DIVIDE"
        vv.inputs[1].default_value = sp_len
        links.new(abs_v.outputs["Value"], vv.inputs[0])

        v_sum = add_node(nt, "ShaderNodeMath", (-440, by - 120))
        v_sum.operation = "ADD"
        links.new(vu.outputs["Value"], v_sum.inputs[0])
        links.new(vv.outputs["Value"], v_sum.inputs[1])

        v_neg = add_node(nt, "ShaderNodeMath", (-300, by - 120))
        v_neg.operation = "MULTIPLY"
        v_neg.inputs[1].default_value = -1.0
        links.new(v_sum.outputs["Value"], v_neg.inputs[0])

        v_spike = add_node(nt, "ShaderNodeMath", (-160, by - 120))
        v_spike.operation = "EXPONENT"
        links.new(v_neg.outputs["Value"], v_spike.inputs[0])

        star_shape = add_node(nt, "ShaderNodeMath", (20, by - 50))
        star_shape.operation = "ADD"
        links.new(h_spike.outputs["Value"], star_shape.inputs[0])
        links.new(v_spike.outputs["Value"], star_shape.inputs[1])

        t_ph = add_node(nt, "ShaderNodeMath", (-300, by - 200))
        t_ph.operation = "MULTIPLY_ADD"
        t_ph.inputs[1].default_value = freq
        t_ph.inputs[2].default_value = ph
        links.new(star_time.outputs[0], t_ph.inputs[0])

        t_sin = add_node(nt, "ShaderNodeMath", (-140, by - 200))
        t_sin.operation = "SINE"
        links.new(t_ph.outputs["Value"], t_sin.inputs[0])

        t_pulse = add_node(nt, "ShaderNodeMath", (20, by - 180))
        t_pulse.operation = "MULTIPLY_ADD"
        t_pulse.inputs[1].default_value = 0.38 * inten
        t_pulse.inputs[2].default_value = 0.62 * inten
        links.new(t_sin.outputs["Value"], t_pulse.inputs[0])

        star_val = add_node(nt, "ShaderNodeMath", (200, by - 100))
        star_val.operation = "MULTIPLY"
        links.new(star_shape.outputs["Value"], star_val.inputs[0])
        links.new(t_pulse.outputs["Value"], star_val.inputs[1])

        if star_accum is None:
            star_accum = star_val
        else:
            add_st = add_node(nt, "ShaderNodeMath", (380, by - 100))
            add_st.operation = "ADD"
            links.new(star_accum.outputs["Value"], add_st.inputs[0])
            links.new(star_val.outputs["Value"], add_st.inputs[1])
            star_accum = add_st

    return star_accum


def build_ever_after_portal_materials():
    """Builds the render-only TRUE 3D Ever-After ('Tokoyo') portal & world materials:
    - Mat_EverAfterPortalMask_RenderOnly:
        * One-sided Holdout aperture inside the static doorframe (active ONLY for front camera rays when
          Door_HingePivot is open!) -> reveals the real 3D EverAfter_View ViewLayer (including the REAL 3D
          inward-swinging open white wooden door leaf, 3D meadow, violet wildflowers & starry sky dome!).
        * For Glossy/Water reflection rays, shows the Ever-After world so front courtyard water reflects it!
    - Mat_EverAfterSkyDome_RenderOnly: Real 3D curved sky panorama dome with ever_after_world.png +
      7 programmatically animated pulsating 4-point cross-shaped stars (true 3D camera parallax!).
    - Mat_EverAfterGround_RenderOnly: Real 3D rolling twilight emerald grassland terrain with tiny wildflower flecks.
    - Mat_EverAfterGrass_RenderOnly & Mat_EverAfterFlowers_RenderOnly: 3D foreground grass & tiny violet wildflowers.
    All names end in '_RenderOnly' so blender/export_glb.py excludes them automatically without modifying export_glb.py."""
    blender_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    tex_path = os.path.join(blender_dir, "textures", "ever_after_world.png")
    if not os.path.isfile(tex_path):
        return None, None, None, None, None

    img = bpy.data.images.load(tex_path, check_existing=True)

    # --- 1. One-Sided Doorframe Holdout Stencil (Camera -> Holdout; Water Glossy -> Ever-After Reflection!) ---
    mask_mat = new_mat("Mat_EverAfterPortalMask_RenderOnly")
    mnt = mask_mat.node_tree
    ml = mnt.links
    mout = add_node(mnt, "ShaderNodeOutputMaterial", (1280, 0))
    mgeom = add_node(mnt, "ShaderNodeNewGeometry", (-460, 260))
    mlp = add_node(mnt, "ShaderNodeLightPath", (-460, -20))
    mtc = add_node(mnt, "ShaderNodeTexCoord", (-460, -280))

    mtex = add_node(mnt, "ShaderNodeTexImage", (-180, -280))
    mtex.image = img
    mtex.extension = "EXTEND"
    ml.new(mtc.outputs["UV"], mtex.inputs["Vector"])

    m_em = add_node(mnt, "ShaderNodeEmission", (140, -260))
    m_em.inputs["Strength"].default_value = 1.10
    ml.new(mtex.outputs["Color"], m_em.inputs["Color"])

    m_hold = add_node(mnt, "ShaderNodeHoldout", (140, -60))
    m_transp = add_node(mnt, "ShaderNodeBsdfTransparent", (460, 220))

    # Camera rays -> Holdout (reveals real 3D EverAfter_View including open door leaf!); Glossy rays -> Ever-After reflection!
    mix_cam = add_node(mnt, "ShaderNodeMixShader", (460, -100), "CamHoldoutVsRefl")
    ml.new(mlp.outputs["Is Camera Ray"], mix_cam.inputs["Fac"])
    ml.new(m_em.outputs["Emission"], mix_cam.inputs[1])
    ml.new(m_hold.outputs["Holdout"], mix_cam.inputs[2])

    portal_open = add_node(mnt, "ShaderNodeValue", (140, 420), "PortalOpenMask")
    portal_open.outputs[0].default_value = 0.0  # driven natively by Door_HingePivot.rotation_euler.z!

    front_mask = add_node(mnt, "ShaderNodeMath", (140, 220))
    front_mask.operation = "SUBTRACT"
    front_mask.inputs[0].default_value = 1.0
    ml.new(mgeom.outputs["Backfacing"], front_mask.inputs[1])

    vis_fac = add_node(mnt, "ShaderNodeMath", (460, 380))
    vis_fac.operation = "MULTIPLY"
    vis_fac.use_clamp = True
    ml.new(portal_open.outputs[0], vis_fac.inputs[0])
    ml.new(front_mask.outputs["Value"], vis_fac.inputs[1])

    mix_final = add_node(mnt, "ShaderNodeMixShader", (860, 80))
    ml.new(vis_fac.outputs["Value"], mix_final.inputs["Fac"])
    ml.new(m_transp.outputs["BSDF"], mix_final.inputs[1])
    ml.new(mix_cam.outputs["Shader"], mix_final.inputs[2])
    ml.new(mix_final.outputs["Shader"], mout.inputs["Surface"])

    # --- 2. Real 3D Ever-After Sky Panorama Dome Shader + 7 Animated Pulsating 4-Point Cross Stars ---
    sky_mat = new_mat("Mat_EverAfterSkyDome_RenderOnly")
    snt = sky_mat.node_tree
    sl = snt.links
    sout = add_node(snt, "ShaderNodeOutputMaterial", (1180, 0))
    stc = add_node(snt, "ShaderNodeTexCoord", (-1400, 320))
    ssep = add_node(snt, "ShaderNodeSeparateXYZ", (-1160, 320))
    sl.new(stc.outputs["UV"], ssep.inputs["Vector"])

    stex = add_node(snt, "ShaderNodeTexImage", (-180, 320), "EverAfterSkyTex")
    stex.image = img
    stex.extension = "EXTEND"
    stex.interpolation = "Cubic"
    sl.new(stc.outputs["UV"], stex.inputs["Vector"])

    # Seamless 3D procedural twilight nebula + pinpoint starfield for the upper zenith (v > 0.78, el > +12°)
    # so tilting the camera UP inside the doorway NEVER shows UV-stretched pixels!
    sgeom = add_node(snt, "ShaderNodeNewGeometry", (-980, 740))
    n_zen = add_node(snt, "ShaderNodeTexNoise", (-680, 820))
    n_zen.inputs["Scale"].default_value = 0.055
    n_zen.inputs["Detail"].default_value = 8.0
    n_zen.inputs["Roughness"].default_value = 0.62
    n_zen.inputs["Distortion"].default_value = 0.55
    sl.new(sgeom.outputs["Position"], n_zen.inputs["Vector"])

    cr_zen = add_node(snt, "ShaderNodeValToRGB", (-400, 820))
    set_color_ramp(cr_zen, [
        (0.28, (0.014, 0.028, 0.110, 1.0)),  # deep Ever-After midnight indigo
        (0.58, (0.048, 0.052, 0.195, 1.0)),  # twilight cobalt-violet
        (0.84, (0.165, 0.088, 0.275, 1.0)),  # dreamy magenta-lavender nebula wisps!
    ])
    sl.new(n_zen.outputs["Fac"], cr_zen.inputs["Fac"])

    vor_st = add_node(snt, "ShaderNodeTexVoronoi", (-680, 580))
    vor_st.feature = "F1"
    vor_st.inputs["Scale"].default_value = 1.85
    sl.new(sgeom.outputs["Position"], vor_st.inputs["Vector"])

    cr_st = add_node(snt, "ShaderNodeValToRGB", (-400, 580))
    set_color_ramp(cr_st, [
        (0.000, (1.0, 1.0, 1.0, 1.0)),
        (0.052, (0.0, 0.0, 0.0, 1.0)),
    ])
    sl.new(vor_st.outputs["Distance"], cr_st.inputs["Fac"])

    mix_zst = add_node(snt, "ShaderNodeMix", (-120, 720))
    mix_zst.data_type = "RGBA"
    sl.new(cr_st.outputs["Color"], mix_zst.inputs["Factor"])
    sl.new(cr_zen.outputs["Color"], mix_zst.inputs["A"])
    mix_zst.inputs["B"].default_value = (0.88, 0.94, 1.0, 1.0)

    zen_blend = add_node(snt, "ShaderNodeMapRange", (-160, 520))
    zen_blend.interpolation_type = "SMOOTHSTEP"
    zen_blend.inputs["From Min"].default_value = 0.78
    zen_blend.inputs["From Max"].default_value = 0.93
    zen_blend.inputs["To Min"].default_value = 0.0
    zen_blend.inputs["To Max"].default_value = 1.0
    sl.new(ssep.outputs["Y"], zen_blend.inputs["Value"])

    mix_sky_final = add_node(snt, "ShaderNodeMix", (240, 340))
    mix_sky_final.data_type = "RGBA"
    sl.new(zen_blend.outputs["Result"], mix_sky_final.inputs["Factor"])
    sl.new(stex.outputs["Color"], mix_sky_final.inputs["A"])
    sl.new(mix_zst.outputs["Result"], mix_sky_final.inputs["B"])

    star_accum = _add_pulsating_ever_after_stars(snt, sl, ssep.outputs["X"], ssep.outputs["Y"])

    em_sky = add_node(snt, "ShaderNodeEmission", (560, 260))
    em_sky.inputs["Strength"].default_value = 1.15
    sl.new(mix_sky_final.outputs["Result"], em_sky.inputs["Color"])

    em_stars = add_node(snt, "ShaderNodeEmission", (560, 40))
    em_stars.inputs["Color"].default_value = (0.86, 0.94, 1.0, 1.0)
    sl.new(star_accum.outputs["Value"], em_stars.inputs["Strength"])

    add_sky = add_node(snt, "ShaderNodeAddShader", (860, 140))
    sl.new(em_sky.outputs["Emission"], add_sky.inputs[0])
    sl.new(em_stars.outputs["Emission"], add_sky.inputs[1])
    sl.new(add_sky.outputs["Shader"], sout.inputs["Surface"])

    # --- 3. Real 3D Ever-After Rolling Twilight Meadow Terrain Shader ---
    grd_mat = new_mat("Mat_EverAfterGround_RenderOnly")
    grnt = grd_mat.node_tree
    grl = grnt.links
    grout = add_node(grnt, "ShaderNodeOutputMaterial", (960, 0))
    grbsdf = add_node(grnt, "ShaderNodeBsdfPrincipled", (640, 0))
    grl.new(grbsdf.outputs["BSDF"], grout.inputs["Surface"])

    grgeom = add_node(grnt, "ShaderNodeNewGeometry", (-740, 0))
    gr_n1 = add_node(grnt, "ShaderNodeTexNoise", (-460, 180))
    gr_n1.inputs["Scale"].default_value = 0.55
    gr_n1.inputs["Detail"].default_value = 10.0
    gr_n1.inputs["Roughness"].default_value = 0.72
    grl.new(grgeom.outputs["Position"], gr_n1.inputs["Vector"])

    gr_cr = add_node(grnt, "ShaderNodeValToRGB", (-160, 200))
    set_color_ramp(gr_cr, [
        (0.20, (0.022, 0.088, 0.082, 1.0)),  # deep cool twilight indigo-emerald shadow
        (0.55, (0.045, 0.165, 0.118, 1.0)),  # lush Ever-After emerald-teal meadow!
        (0.86, (0.095, 0.235, 0.145, 1.0)),  # soft twilight-lit rolling grass crests
    ])
    grl.new(gr_n1.outputs["Fac"], gr_cr.inputs["Fac"])

    # Subtle misty lavender-blue atmospheric blend near the distant meadow horizon (Y > 14m)
    gr_sep = add_node(grnt, "ShaderNodeSeparateXYZ", (-480, -240))
    grl.new(grgeom.outputs["Position"], gr_sep.inputs["Vector"])
    gr_dist = add_node(grnt, "ShaderNodeMapRange", (-220, -240))
    gr_dist.inputs["From Min"].default_value = 12.0
    gr_dist.inputs["From Max"].default_value = 42.0
    gr_dist.inputs["To Min"].default_value = 0.0
    gr_dist.inputs["To Max"].default_value = 0.72
    grl.new(gr_sep.outputs["Y"], gr_dist.inputs["Value"])

    gr_mix = add_node(grnt, "ShaderNodeMix", (280, 140))
    gr_mix.data_type = "RGBA"
    grl.new(gr_dist.outputs["Result"], gr_mix.inputs["Factor"])
    grl.new(gr_cr.outputs["Color"], gr_mix.inputs["A"])
    gr_mix.inputs["B"].default_value = (0.18, 0.28, 0.44, 1.0)  # misty blue-violet horizon blend!
    grl.new(gr_mix.outputs["Result"], grbsdf.inputs["Base Color"])
    grl.new(gr_mix.outputs["Result"], grbsdf.inputs["Emission Color"])
    grbsdf.inputs["Emission Strength"].default_value = 0.24
    grbsdf.inputs["Roughness"].default_value = 0.88

    gr_bump = add_node(grnt, "ShaderNodeBump", (340, -180))
    gr_bump.inputs["Strength"].default_value = 0.45
    gr_bump.inputs["Distance"].default_value = 0.06
    grl.new(gr_n1.outputs["Fac"], gr_bump.inputs["Height"])
    grl.new(gr_bump.outputs["Normal"], grbsdf.inputs["Normal"])

    # --- 4. Ever-After 3D Foreground Twilight Meadow Grass Material (door-open.png!) ---
    g_mat = new_mat("Mat_EverAfterGrass_RenderOnly")
    gnt = g_mat.node_tree
    gl = gnt.links
    gout = add_node(gnt, "ShaderNodeOutputMaterial", (680, 0))
    gbsdf = add_node(gnt, "ShaderNodeBsdfPrincipled", (360, 0))
    gl.new(gbsdf.outputs["BSDF"], gout.inputs["Surface"])
    ggeom = add_node(gnt, "ShaderNodeNewGeometry", (-340, 0))
    gcr = add_node(gnt, "ShaderNodeValToRGB", (-40, 80))
    set_color_ramp(gcr, [
        (0.15, (0.032, 0.145, 0.115, 1.0)),
        (0.58, (0.065, 0.255, 0.145, 1.0)),
        (0.90, (0.140, 0.340, 0.165, 1.0)),
    ])
    gl.new(ggeom.outputs["Random Per Island"], gcr.inputs["Fac"])
    gl.new(gcr.outputs["Color"], gbsdf.inputs["Base Color"])
    gbsdf.inputs["Roughness"].default_value = 0.48
    gbsdf.inputs["Emission Color"].default_value = (0.04, 0.16, 0.12, 1.0)
    gbsdf.inputs["Emission Strength"].default_value = 0.22

    # --- 5. Tiny Violet-Periwinkle Wildflowers Material (door-open.png!) ---
    f_mat = new_mat("Mat_EverAfterFlowers_RenderOnly")
    fnt = f_mat.node_tree
    fl = fnt.links
    fout = add_node(fnt, "ShaderNodeOutputMaterial", (680, 0))
    fbsdf = add_node(fnt, "ShaderNodeBsdfPrincipled", (360, 0))
    fl.new(fbsdf.outputs["BSDF"], fout.inputs["Surface"])
    fgeom = add_node(fnt, "ShaderNodeNewGeometry", (-340, 0))
    fcr = add_node(fnt, "ShaderNodeValToRGB", (-40, 80))
    set_color_ramp(fcr, [
        (0.15, (0.28, 0.22, 0.88, 1.0)),
        (0.55, (0.44, 0.34, 0.96, 1.0)),
        (0.88, (0.72, 0.68, 1.00, 1.0)),
    ])
    fl.new(fgeom.outputs["Random Per Island"], fcr.inputs["Fac"])
    fl.new(fcr.outputs["Color"], fbsdf.inputs["Base Color"])
    fbsdf.inputs["Roughness"].default_value = 0.35
    fl.new(fcr.outputs["Color"], fbsdf.inputs["Emission Color"])
    fbsdf.inputs["Emission Strength"].default_value = 0.48

    return mask_mat, sky_mat, grd_mat, g_mat, f_mat


def build_all_materials():
    mats = {}
    mats["door_white"] = build_door_peeling_paint_material("Mat_Door_WeatheredWhite", horizontal=False)
    mats["door_white_horiz"] = build_door_peeling_paint_material("Mat_Door_WeatheredWhite_Horiz", horizontal=True)
    mats["brass"] = build_brass_knob_material()
    mats["brick"] = build_brick_material()
    mats["mortar_rubble"] = build_mortar_rubble_material()
    mats["brick_cement"] = build_brick_cement_material()
    mats["mahogany"] = build_resort_mahogany_material()
    mats["bronze_pipe"] = build_bronze_pipe_material()
    mats["broken_ac"] = build_broken_ac_material()
    mats["interior_mold"] = build_interior_mold_wall_material()
    mats["interior_floor"] = build_interior_dirty_floor_material()
    mats["dirt_rubble"] = build_dirt_rubble_material()
    mats["door_dirt"] = build_door_dirt_material()
    mats["glass_shards"] = build_broken_glass_shards_material()
    mats["conservatory_glass"] = build_conservatory_glass_material()
    mats["concrete_sill"] = build_concrete_sill_material()
    mats["submerged_foundation"] = build_submerged_foundation_material()
    mats["flagstones"] = build_submerged_flagstone_material()
    mats["interior_slab"] = build_submerged_interior_slab_material()
    mats["interior_dado"] = build_interior_dado_material()
    mats["water"] = build_realistic_water_material()
    mats["rust_steel"] = build_rusted_steel_material()
    mats["left_building"] = build_resort_stucco_material(
        "Mat_ResortStucco_Left",
        base_light=(0.44, 0.51, 0.54),
        base_dark=(0.20, 0.26, 0.30),
        moss_strength=0.52,
        grime_color=(0.11, 0.16, 0.10),
        mold_strength=0.72,
    )
    mats["right_building"] = build_resort_stucco_material(
        "Mat_ResortStucco_Right",
        base_light=(0.98, 0.91, 0.66),   # glowing warm cream-butter sunlit plaster!
        base_dark=(0.72, 0.68, 0.48),
        moss_strength=0.32,
        grime_color=(0.17, 0.21, 0.11),
        mold_strength=0.46,
    )
    mats["right_trim"] = build_resort_stucco_material(
        "Mat_ResortTrim_Sage",
        base_light=(0.58, 0.68, 0.54),
        base_dark=(0.30, 0.40, 0.31),
        moss_strength=0.38,
        mold_strength=0.55,
    )
    mats["window_glass"] = build_window_glass_material()
    mats["window_mullion"] = build_window_mullion_material()
    mats["dark_interior"] = build_dark_interior_material()
    mats["rooftop_metal"] = build_rooftop_metal_material()
    mats["ivy_leaves"] = build_foliage_material(
        "Mat_IvyLeaves",
        bright_green=(0.24, 0.54, 0.07),
        dark_green=(0.045, 0.18, 0.04),
    )
    # Fresher, richer green ivy with deeper shadows for the hero door so it reads clearly (details-06.png)
    mats["door_ivy_leaves"] = build_foliage_material(
        "Mat_DoorIvyLeaves",
        bright_green=(0.28, 0.59, 0.072),
        dark_green=(0.045, 0.17, 0.030),
    )
    mats["bush_foliage"] = build_foliage_material(
        "Mat_BushFoliage",
        bright_green=(0.26, 0.58, 0.065),
        dark_green=(0.04, 0.19, 0.04),
    )
    mats["vine_stem"] = build_vine_stem_material()
    mats["umbrella"] = build_umbrella_material()
    # Weathered golden-yellow painted metal ornament material for the curved right entrance roof crest (04.jpg!)
    gold_orn = new_mat("Mat_RightArchGoldOrnament")
    gnt = gold_orn.node_tree
    gout = add_node(gnt, "ShaderNodeOutputMaterial", (520, 0))
    gbsdf = add_node(gnt, "ShaderNodeBsdfPrincipled", (220, 0))
    gnt.links.new(gbsdf.outputs["BSDF"], gout.inputs["Surface"])
    ggeom = add_node(gnt, "ShaderNodeNewGeometry", (-460, 0))
    gn = add_node(gnt, "ShaderNodeTexNoise", (-220, 60))
    gn.inputs["Scale"].default_value = 6.5
    gn.inputs["Detail"].default_value = 6.0
    gnt.links.new(ggeom.outputs["Position"], gn.inputs["Vector"])
    gcr = add_node(gnt, "ShaderNodeValToRGB", (-10, 60))
    set_color_ramp(gcr, [
        (0.25, (0.48, 0.34, 0.06, 1.0)),  # weathered ochre shadow
        (0.62, (0.78, 0.58, 0.12, 1.0)),  # warm faded golden-yellow paint (04.jpg!)
        (0.90, (0.88, 0.72, 0.22, 1.0)),  # sunlit golden highlight
    ])
    gnt.links.new(gn.outputs["Fac"], gcr.inputs["Fac"])
    gnt.links.new(gcr.outputs["Color"], gbsdf.inputs["Base Color"])
    gbsdf.inputs["Metallic"].default_value = 0.25
    gbsdf.inputs["Roughness"].default_value = 0.52
    mats["gold_ornament"] = gold_orn
    # Weathered Japanese safety traffic cone orange + reflective white stripe materials (04.jpg!)
    cone_or = new_mat("Mat_TrafficCone_Orange")
    cnt = cone_or.node_tree
    cout = add_node(cnt, "ShaderNodeOutputMaterial", (420, 0))
    cbsdf = add_node(cnt, "ShaderNodeBsdfPrincipled", (160, 0))
    cnt.links.new(cbsdf.outputs["BSDF"], cout.inputs["Surface"])
    cbsdf.inputs["Base Color"].default_value = (0.72, 0.14, 0.03, 1.0)
    cbsdf.inputs["Roughness"].default_value = 0.56
    mats["cone_orange"] = cone_or

    cone_wh = new_mat("Mat_TrafficCone_WhiteStripe")
    wnt = cone_wh.node_tree
    wout = add_node(wnt, "ShaderNodeOutputMaterial", (420, 0))
    wbsdf = add_node(wnt, "ShaderNodeBsdfPrincipled", (160, 0))
    wnt.links.new(wbsdf.outputs["BSDF"], wout.inputs["Surface"])
    wbsdf.inputs["Base Color"].default_value = (0.86, 0.87, 0.84, 1.0)
    wbsdf.inputs["Roughness"].default_value = 0.32
    wbsdf.inputs["Coat Weight"].default_value = 0.45
    mats["cone_white"] = cone_wh

    # Aged yellowish dirty-white signboard banner material with organic grime/rusty-brown dirty patches (04-annotated.jpg!)
    sb_mat = new_mat("Mat_Signboard_DirtyWhite")
    snt = sb_mat.node_tree
    sout = add_node(snt, "ShaderNodeOutputMaterial", (880, 0))
    sbsdf = add_node(snt, "ShaderNodeBsdfPrincipled", (580, 0))
    snt.links.new(sbsdf.outputs["BSDF"], sout.inputs["Surface"])
    sgeom = add_node(snt, "ShaderNodeNewGeometry", (-720, 0))
    # Soft yellowish aged white base variation
    sn_base = add_node(snt, "ShaderNodeTexNoise", (-440, 180))
    sn_base.inputs["Scale"].default_value = 1.8
    sn_base.inputs["Detail"].default_value = 7.0
    sn_base.inputs["Roughness"].default_value = 0.65
    snt.links.new(sgeom.outputs["Position"], sn_base.inputs["Vector"])
    scr_base = add_node(snt, "ShaderNodeValToRGB", (-160, 180))
    set_color_ramp(scr_base, [
        (0.20, (0.64, 0.59, 0.44, 1.0)),  # weathered yellowish-cream
        (0.58, (0.78, 0.74, 0.58, 1.0)),  # sun-aged off-white with warm yellow tint
        (0.90, (0.86, 0.83, 0.70, 1.0)),  # faded chalky ivory highlight
    ])
    snt.links.new(sn_base.outputs["Fac"], scr_base.inputs["Fac"])
    # Organic dirty grime / rain-stain patches
    sn_dirt = add_node(snt, "ShaderNodeTexNoise", (-440, -100))
    sn_dirt.inputs["Scale"].default_value = 3.2
    sn_dirt.inputs["Detail"].default_value = 10.0
    sn_dirt.inputs["Roughness"].default_value = 0.75
    sn_dirt.inputs["Distortion"].default_value = 0.45
    snt.links.new(sgeom.outputs["Position"], sn_dirt.inputs["Vector"])
    scr_dmask = add_node(snt, "ShaderNodeValToRGB", (-160, -60))
    set_color_ramp(scr_dmask, [
        (0.46, (0.0, 0.0, 0.0, 1.0)),
        (0.68, (0.72, 0.72, 0.72, 1.0)),
        (0.84, (0.95, 0.95, 0.95, 1.0)),
    ])
    snt.links.new(sn_dirt.outputs["Fac"], scr_dmask.inputs["Fac"])
    scr_dcol = add_node(snt, "ShaderNodeValToRGB", (-160, -240))
    set_color_ramp(scr_dcol, [
        (0.30, (0.20, 0.16, 0.10, 1.0)),  # dark weathered grime stain
        (0.65, (0.34, 0.27, 0.16, 1.0)),  # dirty brown-ochre water streak
        (0.90, (0.24, 0.26, 0.14, 1.0)),  # subtle mossy damp patch
    ])
    snt.links.new(sn_base.outputs["Fac"], scr_dcol.inputs["Fac"])
    smix = add_node(snt, "ShaderNodeMix", (220, 100))
    smix.data_type = "RGBA"
    snt.links.new(scr_dmask.outputs["Color"], smix.inputs["Factor"])
    snt.links.new(scr_base.outputs["Color"], smix.inputs["A"])
    snt.links.new(scr_dcol.outputs["Color"], smix.inputs["B"])
    snt.links.new(smix.outputs["Result"], sbsdf.inputs["Base Color"])
    sbsdf.inputs["Roughness"].default_value = 0.74
    sbump = add_node(snt, "ShaderNodeBump", (300, -160))
    sbump.inputs["Strength"].default_value = 0.22
    sbump.inputs["Distance"].default_value = 0.008
    snt.links.new(sn_dirt.outputs["Fac"], sbump.inputs["Height"])
    snt.links.new(sbump.outputs["Normal"], sbsdf.inputs["Normal"])
    mats["signboard_white"] = sb_mat

    # Sun-bleached, dusty washed-out brick material for the right-side short dwarf wall (04.jpg!)
    bw_mat = new_mat("Mat_Brick_WashedOut")
    bnt = bw_mat.node_tree
    bout = add_node(bnt, "ShaderNodeOutputMaterial", (780, 0))
    bbsdf = add_node(bnt, "ShaderNodeBsdfPrincipled", (480, 0))
    bnt.links.new(bbsdf.outputs["BSDF"], bout.inputs["Surface"])
    bgeom = add_node(bnt, "ShaderNodeNewGeometry", (-540, 0))
    bn = add_node(bnt, "ShaderNodeTexNoise", (-280, 120))
    bn.inputs["Scale"].default_value = 9.5
    bn.inputs["Detail"].default_value = 9.0
    bn.inputs["Roughness"].default_value = 0.72
    bnt.links.new(bgeom.outputs["Position"], bn.inputs["Vector"])
    bcr = add_node(bnt, "ShaderNodeValToRGB", (20, 140))
    set_color_ramp(bcr, [
        (0.22, (0.20, 0.14, 0.11, 1.0)),  # muted dark dusty brown-clay
        (0.56, (0.36, 0.24, 0.19, 1.0)),  # washed-out faded terracotta-rose
        (0.88, (0.48, 0.38, 0.31, 1.0)),  # chalky sun-bleached mortar-dusted brick
    ])
    bnt.links.new(bn.outputs["Fac"], bcr.inputs["Fac"])
    bnt.links.new(bcr.outputs["Color"], bbsdf.inputs["Base Color"])
    bbsdf.inputs["Roughness"].default_value = 0.90
    bbump = add_node(bnt, "ShaderNodeBump", (220, -140))
    bbump.inputs["Strength"].default_value = 0.45
    bbump.inputs["Distance"].default_value = 0.012
    bnt.links.new(bn.outputs["Fac"], bbump.inputs["Height"])
    bnt.links.new(bbump.outputs["Normal"], bbsdf.inputs["Normal"])
    mats["brick_washed"] = bw_mat
    mats["hills"] = build_distant_hill_material()
    mats["mountain_backdrop"] = build_mountain_backdrop_material()
    pm_mat, psky_mat, pgrd_mat, pg_mat, pf_mat = build_ever_after_portal_materials()
    mats["ever_after_portal"] = pm_mat
    mats["ever_after_sky"] = psky_mat
    mats["ever_after_ground"] = pgrd_mat
    mats["ever_after_grass"] = pg_mat
    mats["ever_after_flowers"] = pf_mat
    mats["shore_mist"] = build_shoreline_mist_material()
    return mats
