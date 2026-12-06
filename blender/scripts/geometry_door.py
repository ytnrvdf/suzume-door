import bpy
import bmesh
import math
import random
from mathutils import Vector, Euler, Matrix

# Demolished freestanding-door pavilion foundation footprint (shared with geometry_environment.py
# so Courtyard_SubmergedFloor cuts cleanly around the sunken interior floor!)
FOUND_X0 = -0.96
FOUND_X1 =  6.60
FOUND_Y0 =  0.00
FOUND_Y1 =  6.40
FOUND_FLOOR_Z = -0.145


def get_or_create_collection(name, parent=None):
    if name in bpy.data.collections:
        return bpy.data.collections[name]
    col = bpy.data.collections.new(name)
    if parent is None:
        bpy.context.scene.collection.children.link(col)
    else:
        parent.children.link(col)
    return col


def link_obj(obj, col):
    for c in list(obj.users_collection):
        c.objects.unlink(obj)
    col.objects.link(obj)


def assign_mat(obj, mat):
    if obj.data.materials:
        obj.data.materials[0] = mat
    else:
        obj.data.materials.append(mat)


def add_bevel_modifier(obj, width=0.004, segments=2):
    mod = obj.modifiers.new(name="Bevel", type="BEVEL")
    mod.width = width
    mod.segments = segments
    mod.limit_method = "ANGLE"
    mod.angle_limit = math.radians(30.0)
    return mod


def create_box(name, size, loc, col, mat=None, rot=(0, 0, 0), bevel=0.004):
    mesh = bpy.data.meshes.new(name + "_Mesh")
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=size, verts=bm.verts)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    obj.location = loc
    obj.rotation_euler = rot
    link_obj(obj, col)
    if mat:
        assign_mat(obj, mat)
    if bevel and bevel > 0:
        add_bevel_modifier(obj, width=bevel, segments=2)
    return obj


def create_panel_molding_frame(bm, cx, cz, pw, ph, door_half_y, side_sign):
    """High-detail carved 6-step colonial ovolo + fillet + deep shadowed cove + raised-bevel
    panel field molding on front (-1) or back (+1) face of the hero door leaf."""
    y_outer = side_sign * door_half_y
    y_bead_hi = side_sign * (door_half_y + 0.0085)
    y_bead_mid = side_sign * (door_half_y + 0.0045)
    y_fillet = side_sign * (door_half_y - 0.0045)
    y_cove_deep = side_sign * (door_half_y - 0.0185)
    y_field_bevel = side_sign * (door_half_y - 0.0115)
    y_field = side_sign * (door_half_y - 0.0090)

    hw, hh = pw * 0.5, ph * 0.5

    def ring(rx, rz, y):
        return [
            bm.verts.new((cx - rx, y, cz - rz)),
            bm.verts.new((cx + rx, y, cz - rz)),
            bm.verts.new((cx + rx, y, cz + rz)),
            bm.verts.new((cx - rx, y, cz + rz)),
        ]

    # 7 nested profile rings carving a true architectural ovolo trim & bevelled raised center panel!
    r0 = ring(hw, hh, y_outer)
    r1 = ring(hw - 0.006, hh - 0.006, y_bead_hi)
    r2 = ring(hw - 0.014, hh - 0.014, y_bead_mid)
    r3 = ring(hw - 0.020, hh - 0.020, y_fillet)
    r4 = ring(hw - 0.032, hh - 0.032, y_cove_deep)
    r5 = ring(hw - 0.044, hh - 0.044, y_field_bevel)
    r6 = ring(hw - 0.056, hh - 0.056, y_field)

    def bridge_rings(a, b):
        for i in range(4):
            j = (i + 1) % 4
            if side_sign < 0:
                bm.faces.new((a[i], a[j], b[j], b[i]))
            else:
                bm.faces.new((a[j], a[i], b[i], b[j]))

    for ra, rb in ((r0, r1), (r1, r2), (r2, r3), (r3, r4), (r4, r5), (r5, r6)):
        bridge_rings(ra, rb)
    if side_sign < 0:
        bm.faces.new((r6[0], r6[1], r6[2], r6[3]))
    else:
        bm.faces.new((r6[3], r6[2], r6[1], r6[0]))


def build_keyhole_escutcheon_and_knob(col, mats, knob_x, leaf_y, leaf_d, knob_z):
    """Builds the authentic Suzume brass hardware on both front & back of the left stile:
    - Elongated beveled vertical antique-brass escutcheon backplate with mounting screws
    - Upper turned brass rose collar, tapered spindle neck, and rounded doorknob
    - Lower raised brass keyhole cylinder boss with a genuine recessed dark 3D keyhole slot
    - Brass edge mortise latch plate + protruding spring latch bolt (visible when door opens!)
    Returns (lock_static_on_leaf_objs, knob_turn_objs) so the door & knob can be rigged cleanly."""
    brass_mat = mats["brass"]
    dark_mat = mats["dark_interior"]

    plate_w = 0.046
    plate_h = 0.172
    plate_t = 0.009
    plate_center_z = knob_z - 0.032  # knob sits in upper half, keyhole sits cleanly in lower half!

    leaf_hw_objs = []
    knob_objs = []

    for sy, tag in ((-1.0, "Front"), (1.0, "Back")):
        face_y = leaf_y + sy * (leaf_d * 0.5)
        py = face_y + sy * (plate_t * 0.5)

        # 1. Elongated vertical brass escutcheon backplate (beveled rectangular plate with rounded feel)
        plate = create_box(
            f"DoorLock_Plate_{tag}",
            (plate_w, plate_t, plate_h),
            (knob_x, py, plate_center_z),
            col, brass_mat, bevel=0.003,
        )
        leaf_hw_objs.append(plate)
        # Top & bottom rounded plate end-caps
        for end_s, etag in ((-1.0, "Bot"), (1.0, "Top")):
            bpy.ops.mesh.primitive_cylinder_add(
                vertices=20, radius=plate_w * 0.49, depth=plate_t,
                location=(knob_x, py, plate_center_z + end_s * (plate_h * 0.5)),
                rotation=(math.radians(90), 0, 0),
            )
            cap = bpy.context.active_object
            cap.name = f"DoorLock_PlateCap_{etag}_{tag}"
            bpy.ops.object.shade_smooth()
            link_obj(cap, col)
            assign_mat(cap, brass_mat)
            leaf_hw_objs.append(cap)

            # Tiny brass mounting screw head near top/bottom of escutcheon
            bpy.ops.mesh.primitive_uv_sphere_add(
                segments=12, ring_count=8, radius=0.0042,
                location=(knob_x, face_y + sy * (plate_t + 0.001), plate_center_z + end_s * (plate_h * 0.44)),
            )
            screw = bpy.context.active_object
            screw.scale = (1.0, 0.45, 1.0)
            screw.name = f"DoorLock_Screw_{etag}_{tag}"
            bpy.ops.object.shade_smooth()
            link_obj(screw, col)
            assign_mat(screw, brass_mat)
            leaf_hw_objs.append(screw)

        # 2. Lathe-turned stepped antique brass doorknob (rosette collar, flared neck, grooved rim & domed face!)
        # Parented cleanly to DoorHandle_Pivot for twist interaction!
        km = bpy.data.meshes.new(f"DoorKnob_Turned_{tag}_Mesh")
        bmk = bmesh.new()
        # (y_offset_from_plate_outer_face, radius) lathe profile along local Y
        knob_profile = [
            (0.000, 0.0245),  # outer rosette flange sitting flush on escutcheon
            (0.004, 0.0235),
            (0.007, 0.0195),  # stepped rosette bevel
            (0.011, 0.0145),  # collar ring
            (0.015, 0.0118),  # narrow turned spindle waist
            (0.026, 0.0124),
            (0.032, 0.0165),  # flare into knob back bowl
            (0.039, 0.0245),
            (0.047, 0.0308),  # full brass knob belly
            (0.052, 0.0318),  # subtle turned equator bead
            (0.056, 0.0302),  # decorative shallow rim groove
            (0.060, 0.0278),
            (0.065, 0.0215),  # domed front face
            (0.068, 0.0115),
            (0.0695, 0.0015),
        ]
        n_lathe = 28
        rings = []
        for y_off, rad_k in knob_profile:
            ry = face_y + sy * (plate_t + y_off)
            ring_v = [
                bmk.verts.new((knob_x + math.cos(k / n_lathe * math.tau) * rad_k, ry, knob_z + math.sin(k / n_lathe * math.tau) * rad_k))
                for k in range(n_lathe)
            ]
            rings.append(ring_v)
        for ri in range(len(rings) - 1):
            for k in range(n_lathe):
                kn = (k + 1) % n_lathe
                bmk.faces.new((rings[ri][k], rings[ri][kn], rings[ri + 1][kn], rings[ri + 1][k]))
        bmk.faces.new(rings[-1])
        bmk.faces.new(list(reversed(rings[0])))
        bmesh.ops.recalc_face_normals(bmk, faces=bmk.faces)
        bmk.to_mesh(km)
        bmk.free()
        knob = bpy.data.objects.new(f"DoorKnob_Turned_{tag}", km)
        for poly in knob.data.polygons:
            poly.use_smooth = True
        link_obj(knob, col)
        assign_mat(knob, brass_mat)
        knob_objs.append(knob)

        # 3. Lower Keyhole Boss & Recessed 3D Keyhole Slot (below the knob, exact match to 02-door-closeup.png!)
        kh_z = plate_center_z - 0.044
        kh_y = face_y + sy * (plate_t + 0.003)

        bpy.ops.mesh.primitive_cylinder_add(
            vertices=24, radius=0.0135, depth=0.007,
            location=(knob_x, kh_y, kh_z),
            rotation=(math.radians(90), 0, 0),
        )
        kh_boss = bpy.context.active_object
        kh_boss.name = f"DoorLock_KeyholeBoss_{tag}"
        bpy.ops.object.shade_smooth()
        link_obj(kh_boss, col)
        assign_mat(kh_boss, brass_mat)
        leaf_hw_objs.append(kh_boss)

        slot_y = face_y + sy * (plate_t + 0.0068)
        bpy.ops.mesh.primitive_cylinder_add(
            vertices=16, radius=0.0046, depth=0.003,
            location=(knob_x, slot_y, kh_z + 0.0035),
            rotation=(math.radians(90), 0, 0),
        )
        kh_bore = bpy.context.active_object
        kh_bore.name = f"DoorLock_KeyholeBore_{tag}"
        link_obj(kh_bore, col)
        assign_mat(kh_bore, dark_mat)
        leaf_hw_objs.append(kh_bore)

        slot_box = create_box(
            f"DoorLock_KeyholeSlot_{tag}",
            (0.0036, 0.0032, 0.0125),
            (knob_x, slot_y, kh_z - 0.0035),
            col, dark_mat, bevel=0,
        )
        leaf_hw_objs.append(slot_box)

    # Brass mortise latch face-plate & beveled spring latch bolt on the left edge of the door leaf
    edge_plate = create_box(
        "DoorLock_EdgeLatchPlate",
        (0.006, 0.026, 0.145),
        (-0.509, leaf_y, plate_center_z),
        col, brass_mat, bevel=0.001,
    )
    latch_bolt = create_box(
        "DoorLock_LatchBolt",
        (0.014, 0.014, 0.022),
        (-0.514, leaf_y, knob_z),
        col, brass_mat, bevel=0.002,
    )
    leaf_hw_objs.extend([edge_plate, latch_bolt])
    return leaf_hw_objs, knob_objs


def create_chipped_wood_timber(name, size, loc, col, mat, seed=1, chip_strength=0.006, edge_gouges=True, horizontal=False):
    """Creates a weathered wooden beam/jamb/casing with real 3D chipped outer edges following
    the wood fiber grain direction (horizontal=True -> horizontal splinters along X;
    horizontal=False -> vertical splinters along Z) and zero Z-fighting!"""
    rng = random.Random(seed)
    sx, sy, sz = size
    mesh = bpy.data.meshes.new(name + "_Mesh")
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=size, verts=bm.verts)

    for _ in range(2):
        long_edges = [e for e in bm.edges if e.calc_length() > 0.14]
        if long_edges:
            bmesh.ops.subdivide_edges(bm, edges=long_edges, cuts=2, use_grid_fill=True)

    gouges = []
    if edge_gouges:
        for _ in range(rng.randint(5, 9)):
            if horizontal:
                gouges.append((
                    rng.uniform(-sx * 0.48, sx * 0.48),
                    rng.choice((-1.0, 1.0)) * sy * 0.5,
                    rng.choice((-1.0, 1.0)) * sz * 0.5,
                    rng.uniform(0.05, 0.16),      # horizontal span along wood grain
                    rng.uniform(0.005, 0.014),
                ))
            else:
                gouges.append((
                    rng.choice((-1.0, 1.0)) * sx * 0.5,
                    rng.choice((-1.0, 1.0)) * sy * 0.5,
                    rng.uniform(-sz * 0.48, sz * 0.48),
                    rng.uniform(0.05, 0.16),      # vertical span along wood grain
                    rng.uniform(0.005, 0.015),
                ))

    for v in bm.verts:
        nx = abs(v.co.x) / max(1e-4, sx * 0.5)
        ny = abs(v.co.y) / max(1e-4, sy * 0.5)
        nz = abs(v.co.z) / max(1e-4, sz * 0.5)
        if horizontal:
            if nz > 0.85 and ny > 0.85:
                n_val = math.sin(v.co.x * 26.0 + seed * 3.1) * math.cos(v.co.z * 19.0 + seed)
                v.co.z -= math.copysign(max(0.0, n_val) * chip_strength, v.co.z)
                v.co.y -= math.copysign(max(0.0, n_val) * chip_strength * 0.65, v.co.y)
            for gx, gy, gz, g_rad, g_dep in gouges:
                dx = abs(v.co.x - gx)
                dy = abs(v.co.y - gy)
                dz = abs(v.co.z - gz)
                if dx < g_rad and dy < 0.032 and dz < 0.032:
                    fall = (1.0 - dx / g_rad) * (1.0 - dy / 0.032) * (1.0 - dz / 0.032)
                    v.co.z -= math.copysign(g_dep * fall, gz)
                    v.co.y -= math.copysign(g_dep * 0.7 * fall, gy)
        else:
            if nx > 0.85 and ny > 0.85:
                n_val = math.sin(v.co.z * 26.0 + seed * 3.1) * math.cos(v.co.x * 19.0 + seed)
                v.co.x -= math.copysign(max(0.0, n_val) * chip_strength, v.co.x)
                v.co.y -= math.copysign(max(0.0, n_val) * chip_strength * 0.65, v.co.y)
            for gx, gy, gz, g_rad, g_dep in gouges:
                dz = abs(v.co.z - gz)
                dx = abs(v.co.x - gx)
                dy = abs(v.co.y - gy)
                if dz < g_rad and dx < 0.032 and dy < 0.032:
                    fall = (1.0 - dz / g_rad) * (1.0 - dx / 0.032) * (1.0 - dy / 0.032)
                    v.co.x -= math.copysign(g_dep * fall, gx)
                    v.co.y -= math.copysign(g_dep * 0.7 * fall, gy)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    obj.location = loc
    link_obj(obj, col)
    assign_mat(obj, mat)
    add_bevel_modifier(obj, width=0.003, segments=2)
    return obj


def _parent_keep_world(child, parent):
    """Parents child to parent while preserving its exact world transform AND its own
    local mesh coordinates (so procedural Object-space shaders swing rigidly with the door!)."""
    mw = child.matrix_world.copy()
    child.parent = parent
    child.matrix_parent_inverse = parent.matrix_world.inverted()
    child.matrix_world = mw


def build_door_leaf_and_frame(col, mats):
    """Builds the OPENABLE freestanding Suzume 6-panel wooden door matching 02-door-closeup.png:
    - Fiber-aligned paint flaking: horizontal wood grain/chips on horizontal rails, lintel & top casings;
      vertical wood grain/chips on stiles, jambs, mullions & panels
    - Clean Blender & WebGL/Three.js interactive rig:
        HeroDoor_Root (0, 0, 0)
          ├── Static frame, casings, stops, strike plate & hinges
          └── Door_HingePivot (right-side hinge axis, LIMIT_ROTATION Z: -110°..0° inward swing!)
                ├── DoorLeaf_* (stiles, rails, mullions, 6 panels) + escutcheon/keyhole/latch
                └── DoorHandle_Pivot (knob spindle axis, LIMIT_ROTATION Y: ±45° turn!)
                      └── DoorKnob_* (front & back brass doorknobs)"""
    door_mat_v = mats["door_white"]
    door_mat_h = mats["door_white_horiz"]

    # Root Empty for clean glTF / Three.js scene graph grouping
    root_empty = bpy.data.objects.new("HeroDoor_Root", None)
    root_empty.empty_display_type = "PLAIN_AXES"
    root_empty.empty_display_size = 0.30
    root_empty.location = (0.0, 0.0, 0.0)
    link_obj(root_empty, col)

    z0 = 0.032
    frame_w = 1.24
    frame_h = 2.38
    frame_d = 0.190
    jamb_w = 0.105
    lintel_h = 0.112
    thresh_h = 0.048

    static_frame_objs = []

    # --- 1. Outer Door Frame (physically chipped weathered timbers, grain-aligned & non-overlapping!) ---
    jamb_h = frame_h - lintel_h - thresh_h - 0.002
    jamb_z_mid = z0 + thresh_h + 0.001 + jamb_h * 0.5
    static_frame_objs.append(create_chipped_wood_timber(
        "DoorFrame_JambLeft",
        (jamb_w, frame_d, jamb_h),
        (-(frame_w - jamb_w) * 0.5, 0.0, jamb_z_mid),
        col, door_mat_v, seed=11, chip_strength=0.0055, horizontal=False,
    ))
    static_frame_objs.append(create_chipped_wood_timber(
        "DoorFrame_JambRight",
        (jamb_w, frame_d, jamb_h),
        ((frame_w - jamb_w) * 0.5, 0.0, jamb_z_mid),
        col, door_mat_v, seed=12, chip_strength=0.0075, horizontal=False,
    ))
    static_frame_objs.append(create_chipped_wood_timber(
        "DoorFrame_Lintel",
        (frame_w + 0.012, frame_d + 0.008, lintel_h),
        (0.0, 0.0, z0 + frame_h - lintel_h * 0.5),
        col, door_mat_h, seed=13, chip_strength=0.006, horizontal=True,
    ))
    static_frame_objs.append(create_chipped_wood_timber(
        "DoorFrame_Threshold",
        (frame_w + 0.012, frame_d + 0.008, thresh_h),
        (0.0, 0.0, z0 + thresh_h * 0.5),
        col, door_mat_h, seed=14, chip_strength=0.0065, horizontal=True,
    ))

    # Front & Back molded outer casing trim strips (grain-aligned!)
    casing_t = 0.016
    casing_w = 0.068
    top_casing_h = 0.078
    vert_casing_h = frame_h - top_casing_h - thresh_h - 0.006
    vert_casing_z = z0 + thresh_h + 0.002 + vert_casing_h * 0.5
    for sy_idx, sy in enumerate((-1.0, 1.0)):
        y_c = sy * (frame_d * 0.5 + casing_t * 0.42)
        tag = "F" if sy < 0 else "B"
        static_frame_objs.append(create_chipped_wood_timber(
            f"DoorCasing_L_{tag}",
            (casing_w, casing_t, vert_casing_h),
            (-(frame_w * 0.5 - casing_w * 0.5 - 0.008), y_c, vert_casing_z),
            col, door_mat_v, seed=21 + sy_idx * 10, chip_strength=0.0045, horizontal=False,
        ))
        static_frame_objs.append(create_chipped_wood_timber(
            f"DoorCasing_R_{tag}",
            (casing_w, casing_t, vert_casing_h),
            ((frame_w * 0.5 - casing_w * 0.5 - 0.008), y_c, vert_casing_z),
            col, door_mat_v, seed=22 + sy_idx * 10, chip_strength=0.0065, horizontal=False,
        ))
        static_frame_objs.append(create_chipped_wood_timber(
            f"DoorCasing_T_{tag}",
            (frame_w - 0.016, casing_t, top_casing_h),
            (0.0, y_c, z0 + frame_h - top_casing_h * 0.5 - 0.004),
            col, door_mat_h, seed=23 + sy_idx * 10, chip_strength=0.005, horizontal=True,
        ))

    # Inner rabbet/stop molding placed on the -Y front side of the leaf so the door swings cleanly INWARD (+Y)!
    stop_w = 0.024
    stop_d = 0.028
    inner_w = frame_w - 2 * jamb_w
    inner_h = frame_h - lintel_h - thresh_h
    stop_y = -0.056
    static_frame_objs.append(create_box(
        "DoorStop_Left",
        (stop_w, stop_d, inner_h - stop_w - 0.004),
        (-(inner_w * 0.5 - stop_w * 0.5), stop_y, z0 + thresh_h + (inner_h - stop_w) * 0.5),
        col, door_mat_v, bevel=0.002,
    ))
    static_frame_objs.append(create_box(
        "DoorStop_Right",
        (stop_w, stop_d, inner_h - stop_w - 0.004),
        ((inner_w * 0.5 - stop_w * 0.5), stop_y, z0 + thresh_h + (inner_h - stop_w) * 0.5),
        col, door_mat_v, bevel=0.002,
    ))
    static_frame_objs.append(create_box(
        "DoorStop_Top",
        (inner_w - 0.002, stop_d, stop_w),
        (0.0, stop_y, z0 + thresh_h + inner_h - stop_w * 0.5 - 0.001),
        col, door_mat_h, bevel=0.002,
    ))

    # --- 2. 6-Panel OPENABLE Door Leaf (grain-aligned vertical stiles/panels + horizontal rails!) ---
    leaf_w = 1.016
    leaf_h = 2.205
    leaf_d = 0.056
    leaf_z0 = z0 + thresh_h + 0.004
    leaf_y = -0.012

    stile_w = 0.105
    mullion_w = 0.112

    h_bot_rail = 0.180
    h_bot_pan = 0.745
    h_lock_rail = 0.185
    h_mid_pan = 0.615
    h_top_xrail = 0.115
    h_top_pan = 0.215
    h_top_rail = leaf_h - (h_bot_rail + h_bot_pan + h_lock_rail + h_mid_pan + h_top_xrail + h_top_pan)

    pan_w = (leaf_w - 2 * stile_w - mullion_w) * 0.5
    x_left_pan = -(mullion_w * 0.5 + pan_w * 0.5)
    x_right_pan = (mullion_w * 0.5 + pan_w * 0.5)

    leaf_objs = []

    # Vertical Stiles (vertical wood grain!)
    leaf_objs.append(create_box(
        "DoorLeaf_StileLeft",
        (stile_w, leaf_d, leaf_h),
        (-(leaf_w - stile_w) * 0.5, leaf_y, leaf_z0 + leaf_h * 0.5),
        col, door_mat_v, bevel=0.0025,
    ))
    leaf_objs.append(create_box(
        "DoorLeaf_StileRight",
        (stile_w, leaf_d, leaf_h),
        ((leaf_w - stile_w) * 0.5, leaf_y, leaf_z0 + leaf_h * 0.5),
        col, door_mat_v, bevel=0.0025,
    ))

    # Vertical Center Mullions (vertical wood grain!)
    mull_spans = [
        ("CenterMullion_Bot", leaf_z0 + h_bot_rail, h_bot_pan),
        ("CenterMullion_Mid", leaf_z0 + h_bot_rail + h_bot_pan + h_lock_rail, h_mid_pan),
        ("CenterMullion_Top", leaf_z0 + h_bot_rail + h_bot_pan + h_lock_rail + h_mid_pan + h_top_xrail, h_top_pan),
    ]
    for mname, mz0, mh in mull_spans:
        leaf_objs.append(create_box(
            f"DoorLeaf_{mname}",
            (mullion_w, leaf_d, mh - 0.0015),
            (0.0, leaf_y, mz0 + mh * 0.5),
            col, door_mat_v, bevel=0.0025,
        ))

    # Horizontal Rails (HORIZONTAL wood grain & horizontal paint chipping matching 02-door-closeup.png!)
    span_x = leaf_w - 2 * stile_w - 0.0015
    rails = [
        ("BottomRail", h_bot_rail, leaf_z0),
        ("LockRail",   h_lock_rail, leaf_z0 + h_bot_rail + h_bot_pan),
        ("UpperRail",  h_top_xrail, leaf_z0 + h_bot_rail + h_bot_pan + h_lock_rail + h_mid_pan),
        ("TopRail",    h_top_rail,  leaf_z0 + leaf_h - h_top_rail),
    ]
    for rname, rh, rz in rails:
        leaf_objs.append(create_box(
            f"DoorLeaf_{rname}",
            (span_x, leaf_d, rh),
            (0.0, leaf_y, rz + rh * 0.5),
            col, door_mat_h, bevel=0.0025,
        ))

    # All 6 recessed 3D beveled panels (vertical wood grain!)
    pan_rows = [
        (leaf_z0 + h_bot_rail + h_bot_pan * 0.5, h_bot_pan),
        (leaf_z0 + h_bot_rail + h_bot_pan + h_lock_rail + h_mid_pan * 0.5, h_mid_pan),
        (leaf_z0 + h_bot_rail + h_bot_pan + h_lock_rail + h_mid_pan + h_top_xrail + h_top_pan * 0.5, h_top_pan),
    ]
    pan_mesh = bpy.data.meshes.new("DoorLeaf_Panels_Mesh")
    bm = bmesh.new()
    for cz, ph in pan_rows:
        for cx in (x_left_pan, x_right_pan):
            create_panel_molding_frame(bm, cx, cz, pan_w + 0.003, ph + 0.003, leaf_d * 0.5, -1.0)
            create_panel_molding_frame(bm, cx, cz, pan_w + 0.003, ph + 0.003, leaf_d * 0.5, 1.0)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(pan_mesh)
    bm.free()

    pan_obj = bpy.data.objects.new("DoorLeaf_Panels", pan_mesh)
    pan_obj.location = (0.0, leaf_y, 0.0)
    link_obj(pan_obj, col)
    assign_mat(pan_obj, door_mat_v)
    leaf_objs.append(pan_obj)

    # --- 3. Brass Doorknob + Vertical Keyhole Escutcheon Plate + Frame Strike Plate ---
    knob_x = -(leaf_w * 0.5 - stile_w * 0.50)
    knob_z = leaf_z0 + h_bot_rail + h_bot_pan + h_lock_rail * 0.62
    leaf_hw_objs, knob_objs = build_keyhole_escutcheon_and_knob(col, mats, knob_x, leaf_y, leaf_d, knob_z)

    # Matching brass strike plate on the inner face of the static left jamb (visible when door opens!)
    strike_plate = create_box(
        "DoorFrame_StrikePlate",
        (0.004, 0.032, 0.145),
        (-(inner_w * 0.5 - 0.002), leaf_y, knob_z - 0.032),
        col, mats["brass"], bevel=0.001,
    )
    static_frame_objs.append(strike_plate)

    # Detailed 3-knuckle rusted steel barrel hinges with top/bottom domed finial pins & leaf screw plates!
    hinge_x = leaf_w * 0.5 + 0.004
    hinge_y = leaf_y + leaf_d * 0.48
    for hz in (leaf_z0 + 0.34, leaf_z0 + 1.12, leaf_z0 + 1.92):
        hm = bpy.data.meshes.new(f"DoorHinge_{hz:.2f}_Mesh")
        bmh = bmesh.new()
        # 3 separated barrel knuckles along pin axis
        for kz in (-0.038, 0.0, 0.038):
            bmesh.ops.create_cone(
                bmh, cap_ends=True, cap_tris=False, segments=16,
                radius1=0.0092, radius2=0.0092, depth=0.033,
                matrix=Matrix.Translation((hinge_x, hinge_y, hz + kz)),
            )
        # Top & bottom decorative domed hinge-pin finial caps
        for fz in (-0.060, 0.060):
            bmesh.ops.create_uvsphere(
                bmh, u_segments=12, v_segments=8, radius=0.0085,
                matrix=Matrix.Translation((hinge_x, hinge_y, hz + fz)) @ Matrix.Diagonal((1.0, 1.0, 0.72, 1.0)),
            )
        # Jamb & door mortise hinge leaf plates wrapping cleanly into the joint
        bmesh.ops.create_cube(
            bmh, size=1.0,
            matrix=Matrix.Translation((hinge_x + 0.004, hinge_y - 0.018, hz)) @ Matrix.Diagonal((0.005, 0.038, 0.105, 1.0)),
        )
        bmesh.ops.recalc_face_normals(bmh, faces=bmh.faces)
        bmh.to_mesh(hm)
        bmh.free()
        hinge = bpy.data.objects.new(f"DoorHinge_{hz:.2f}", hm)
        for poly in hinge.data.polygons:
            poly.use_smooth = True
        link_obj(hinge, col)
        assign_mat(hinge, mats["rust_steel"])
        static_frame_objs.append(hinge)

    # Normalize object origins of all painted door pieces to (0, 0, 0) BEFORE parenting
    # so art-directed peeling paint stays 100% locked to the door leaf even when swung open!
    bpy.ops.object.select_all(action="DESELECT")
    for obj in col.objects:
        if obj.name.startswith(("DoorFrame_", "DoorCasing_", "DoorStop_", "DoorLeaf_")):
            obj.select_set(True)
    bpy.context.scene.cursor.location = (0.0, 0.0, 0.0)
    if bpy.context.selected_objects:
        bpy.context.view_layer.objects.active = bpy.context.selected_objects[0]
        bpy.ops.object.origin_set(type="ORIGIN_CURSOR")

    # --- 4. Interactive Openable Hinge Pivot & Turnable Handle Pivot (Blender + Three.js/glTF ready!) ---
    hinge_pivot = bpy.data.objects.new("Door_HingePivot", None)
    hinge_pivot.empty_display_type = "ARROWS"
    hinge_pivot.empty_display_size = 0.28
    hinge_pivot.location = (hinge_x, hinge_y, 0.0)
    link_obj(hinge_pivot, col)
    lim_hinge = hinge_pivot.constraints.new(type="LIMIT_ROTATION")
    lim_hinge.use_limit_x = True
    lim_hinge.min_x = 0.0
    lim_hinge.max_x = 0.0
    lim_hinge.use_limit_y = True
    lim_hinge.min_y = 0.0
    lim_hinge.max_y = 0.0
    lim_hinge.use_limit_z = True
    lim_hinge.min_z = math.radians(-110.0)   # swings cleanly INWARD (+Y) up to 110°!
    lim_hinge.max_z = 0.0
    lim_hinge.owner_space = "LOCAL"
    lim_hinge.use_transform_limit = True

    handle_pivot = bpy.data.objects.new("DoorHandle_Pivot", None)
    handle_pivot.empty_display_type = "CIRCLE"
    handle_pivot.empty_display_size = 0.09
    handle_pivot.location = (knob_x, leaf_y, knob_z)
    handle_pivot.rotation_euler = (0.0, 0.0, 0.0)  # Local Y IS the exact knob spindle axis!
    link_obj(handle_pivot, col)
    lim_knob = handle_pivot.constraints.new(type="LIMIT_ROTATION")
    lim_knob.use_limit_x = True
    lim_knob.min_x = 0.0
    lim_knob.max_x = 0.0
    lim_knob.use_limit_z = True
    lim_knob.min_z = 0.0
    lim_knob.max_z = 0.0
    lim_knob.use_limit_y = True
    lim_knob.min_y = math.radians(-45.0)
    lim_knob.max_y = math.radians(45.0)
    lim_knob.owner_space = "LOCAL"
    lim_knob.use_transform_limit = True

    # Ensure world matrices are evaluated cleanly step-by-step before parenting each tier
    bpy.context.view_layer.update()
    _parent_keep_world(hinge_pivot, root_empty)
    bpy.context.view_layer.update()
    _parent_keep_world(handle_pivot, hinge_pivot)
    bpy.context.view_layer.update()

    for obj in static_frame_objs:
        _parent_keep_world(obj, root_empty)
    for obj in leaf_objs + leaf_hw_objs:
        _parent_keep_world(obj, hinge_pivot)
    for obj in knob_objs:
        _parent_keep_world(obj, handle_pivot)

    # --- 5. Render-Only Ever-After ('Tokoyo') Portal + 3D Threshold Meadow Grass & Violet Wildflowers ---
    build_ever_after_portal_and_flora(col, mats, root_empty, hinge_pivot, inner_w, leaf_z0, leaf_h)


def _attach_door_open_driver(target_struct, data_path, hinge_obj, index=-1):
    """Native zero-script C++ AVERAGE driver mapping Door_HingePivot.rotation_euler.z:
    0° (closed) -> 0.0,  [-110°..-3°] (open) -> 1.0. Works automatically in UI, CLI -b & video renders!"""
    fcurve = target_struct.driver_add(data_path, index) if index >= 0 else target_struct.driver_add(data_path)
    drv = fcurve.driver
    drv.type = "AVERAGE"
    var = drv.variables.new()
    var.name = "rot_z"
    var.type = "TRANSFORMS"
    t = var.targets[0]
    t.id = hinge_obj
    t.transform_type = "ROT_Z"
    t.transform_space = "LOCAL_SPACE"
    for mod in list(fcurve.modifiers):
        fcurve.modifiers.remove(mod)
    for x_val, y_val in ((-2.4, 1.0), (-0.055, 1.0), (-0.012, 0.0), (0.0, 0.0), (0.5, 0.0)):
        kp = fcurve.keyframe_points.insert(x_val, y_val)
        kp.interpolation = "LINEAR"
    return fcurve


def build_ever_after_portal_and_flora(col, mats, root_empty, hinge_pivot, inner_w, leaf_z0, leaf_h):
    """Builds a TRUE 3D Ever-After ('Tokoyo') pocket world behind the hero door, composited cleanly
    through a one-sided Holdout doorframe mask so the ACTUAL 3D inward-swinging open white wooden door leaf
    stands inside the Ever-After meadow surrounded by 3D grass & tiny violet wildflowers (door-open.png!):
    - Collection '10_Portal_Mask': EverAfter_PortalMask_RenderOnly (Holdout stencil in Main_World only!)
    - Collection '09_EverAfter_World':
        * EverAfter_MeadowGround_RenderOnly (real 3D rolling twilight grassland stretching 45m to horizon)
        * EverAfter_MeadowGrass_RenderOnly & EverAfter_MeadowFlowers_RenderOnly (3D grass & 5-petal tiny
          violet-periwinkle wildflowers growing around the threshold & open swinging white door leaf!)
        * EverAfter_SkyDome_RenderOnly (real 3D curved sky panorama dome with animated pulsating 4-point stars!)
        * EverAfter_TwilightLight_RenderOnly (soft lavender-indigo twilight fill lighting the open door leaf!)
    All objects end in '_RenderOnly' so blender/export_glb.py excludes them automatically."""
    portal_mat = mats.get("ever_after_portal")
    sky_mat = mats.get("ever_after_sky")
    ground_mat = mats.get("ever_after_ground")
    grass_mat = mats.get("ever_after_grass")
    flower_mat = mats.get("ever_after_flowers")
    if portal_mat is None or sky_mat is None:
        return

    mask_col = get_or_create_collection("10_Portal_Mask")
    world_col = get_or_create_collection("09_EverAfter_World")

    # 1. One-sided Holdout portal aperture sitting cleanly inside static doorframe (Y = +0.013, normal -Y!)
    px = inner_w * 0.5 - 0.002
    pz0 = leaf_z0 - 0.004
    pz1 = leaf_z0 + leaf_h + 0.004
    py = 0.013

    pmesh = bpy.data.meshes.new("EverAfter_PortalMask_RenderOnly_Mesh")
    bmp = bmesh.new()
    uv_layer = bmp.loops.layers.uv.verify()
    v0 = bmp.verts.new((-px, py, pz0))
    v1 = bmp.verts.new(( px, py, pz0))
    v2 = bmp.verts.new(( px, py, pz1))
    v3 = bmp.verts.new((-px, py, pz1))
    f = bmp.faces.new((v0, v1, v2, v3))
    f.loops[0][uv_layer].uv = (0.0, 0.0)
    f.loops[1][uv_layer].uv = (1.0, 0.0)
    f.loops[2][uv_layer].uv = (1.0, 1.0)
    f.loops[3][uv_layer].uv = (0.0, 1.0)
    bmp.to_mesh(pmesh)
    bmp.free()

    pobj = bpy.data.objects.new("EverAfter_PortalMask_RenderOnly", pmesh)
    link_obj(pobj, mask_col)
    assign_mat(pobj, portal_mat)
    pobj.visible_shadow = False
    pobj.visible_diffuse = False
    pobj.visible_camera = True
    pobj.visible_glossy = True
    pobj.visible_transmission = True
    bpy.context.view_layer.update()
    _parent_keep_world(pobj, root_empty)

    nt = portal_mat.node_tree
    open_node = next((n for n in nt.nodes if n.label == "PortalOpenMask"), None)
    if open_node is not None:
        _attach_door_open_driver(open_node.outputs[0], "default_value", hinge_pivot)

    # 2. REAL 3D Ever-After Rolling Twilight Meadow Terrain (Y = +0.014 .. 44.0m behind the door!)
    rng = random.Random(20221111)
    tmesh = bpy.data.meshes.new("EverAfter_MeadowGround_RenderOnly_Mesh")
    bmt = bmesh.new()
    nx_t, ny_t = 32, 36
    g_verts = []
    for iy in range(ny_t + 1):
        fy = iy / ny_t
        wy = 0.014 + (fy ** 1.65) * 44.0
        row = []
        for ix in range(nx_t + 1):
            fx = (ix / nx_t) * 2.0 - 1.0
            wx = fx * (4.0 + fy * 34.0)
            # Flat right at the wooden threshold, gentle low rolling hills, then tapering cleanly into horizon!
            roll_amp = max(0.0, (wy - 1.2) / 14.0)
            far_dip = max(0.0, (wy - 30.0) / 14.0) * 1.4
            wz = (
                pz0 - 0.015
                + min(1.0, roll_amp) * (
                    0.32 * math.sin(wx * 0.18 + 0.5) * math.cos(wy * 0.14)
                    + 0.24 * math.sin(wy * 0.22 - 0.8)
                )
                - far_dip
            )
            row.append(bmt.verts.new((wx, wy, wz)))
        g_verts.append(row)
    for iy in range(ny_t):
        for ix in range(nx_t):
            bmt.faces.new((g_verts[iy][ix], g_verts[iy][ix + 1], g_verts[iy + 1][ix + 1], g_verts[iy + 1][ix]))
    bmesh.ops.recalc_face_normals(bmt, faces=bmt.faces)
    bmt.to_mesh(tmesh)
    bmt.free()
    for poly in tmesh.polygons:
        poly.use_smooth = True
    tobj = bpy.data.objects.new("EverAfter_MeadowGround_RenderOnly", tmesh)
    link_obj(tobj, world_col)
    assign_mat(tobj, ground_mat)

    # 3. REAL 3D Curved Ever-After Sky Panorama Dome (R = 45m, 100% true 3D camera parallax & animated stars!)
    #    Extends all the way up to +75° (ZERO daytime sky leak over the top!) while keeping the horizon,
    #    purple-gold nebula & pulsating 4-point stars framed right inside the eye-level doorway (-18°..+18°)!
    smesh = bpy.data.meshes.new("EverAfter_SkyDome_RenderOnly_Mesh")
    bms = bmesh.new()
    s_uv = bms.loops.layers.uv.verify()
    n_az = 48
    r_dome = 45.0
    az0, az1 = math.radians(2.0), math.radians(178.0)
    # Piecewise elevation rings: dense mapping across doorway view (-18°..+18° -> v 0.0..0.96),
    # then seamless deep starry zenith extension (+18°..+75° -> v 0.96..1.00) so real sky NEVER leaks!
    el_uv_rings = []
    for k in range(17):
        f = k / 16.0
        el_uv_rings.append((math.radians(-18.0 + 36.0 * f), 0.96 * f))
    for k in range(1, 7):
        f = k / 6.0
        el_uv_rings.append((math.radians(18.0 + 57.0 * f), 0.96 + 0.038 * f))

    d_verts = []
    for el, _v_uv in el_uv_rings:
        ce, se = math.cos(el), math.sin(el)
        row = []
        for ia in range(n_az + 1):
            fu = ia / n_az
            az = az1 + (az0 - az1) * fu
            row.append(bms.verts.new((math.cos(az) * ce * r_dome, math.sin(az) * ce * r_dome, 1.2 + se * r_dome)))
        d_verts.append(row)
    for ie in range(len(el_uv_rings) - 1):
        v0_uv, v1_uv = el_uv_rings[ie][1], el_uv_rings[ie + 1][1]
        for ia in range(n_az):
            u0_uv, u1_uv = ia / n_az, (ia + 1) / n_az
            fc = bms.faces.new((d_verts[ie][ia], d_verts[ie][ia + 1], d_verts[ie + 1][ia + 1], d_verts[ie + 1][ia]))
            fc.loops[0][s_uv].uv = (u0_uv, v0_uv)
            fc.loops[1][s_uv].uv = (u1_uv, v0_uv)
            fc.loops[2][s_uv].uv = (u1_uv, v1_uv)
            fc.loops[3][s_uv].uv = (u0_uv, v1_uv)
    bmesh.ops.recalc_face_normals(bms, faces=bms.faces)
    bms.to_mesh(smesh)
    bms.free()
    for poly in smesh.polygons:
        poly.use_smooth = True
    sobj = bpy.data.objects.new("EverAfter_SkyDome_RenderOnly", smesh)
    link_obj(sobj, world_col)
    assign_mat(sobj, sky_mat)
    sobj.visible_shadow = False

    # 4. LUSH, DENSE, PERFORMANT 3D Ever-After Meadow Grass (~4,800 blades) & Tiny Violet Wildflowers (~420 blossoms)
    #    Concentrated in a perspective fan inside the doorway FOV (Y = 0.02..11.0m) so it looks rich & full like
    #    door-open.png & magic-world-01.png while staying ultra-fast on GPU (single merged mesh each)!
    gmesh = bpy.data.meshes.new("EverAfter_MeadowGrass_RenderOnly_Mesh")
    bmg = bmesh.new()
    fmesh = bpy.data.meshes.new("EverAfter_MeadowFlowers_RenderOnly_Mesh")
    bmf = bmesh.new()

    def meadow_z(wx, wy):
        roll_amp = max(0.0, (wy - 1.2) / 14.0)
        return pz0 - 0.018 + min(1.0, roll_amp) * (0.32 * math.sin(wx * 0.18 + 0.5) * math.cos(wy * 0.14) + 0.24 * math.sin(wy * 0.22 - 0.8))

    # 4,800 wind-swept grass blades (2-quad curved blades -> ~19k tris total, instant GPU BVH!)
    for gi in range(4800):
        if gi < 1800:
            # Ultra-dense lush foreground carpet right around the door sill & open swinging white door leaf!
            gy = 0.018 + (rng.uniform(0.0, 1.0) ** 1.35) * 1.85
            gx = rng.uniform(-0.85 - gy * 0.45, 0.85 + gy * 0.45)
            gh = rng.uniform(0.08, 0.27)
            gw = rng.uniform(0.006, 0.013)
        else:
            # Dense rolling mid-ground meadow filling the entire doorway perspective cone out to 11m!
            fy_g = rng.uniform(0.0, 1.0) ** 1.45
            gy = 1.65 + fy_g * 9.5
            gx = rng.uniform(-1.1 - gy * 0.55, 1.1 + gy * 0.55)
            gh = rng.uniform(0.16, 0.42) * (1.0 + fy_g * 0.45)
            gw = rng.uniform(0.010, 0.022)
        gz = meadow_z(gx, gy) - 0.015
        # Gentle coherent twilight breeze sweeping slightly right (+X) & forward
        lean_x = 0.045 + rng.uniform(-0.06, 0.09)
        lean_y = rng.uniform(-0.04, 0.06)
        ang = rng.uniform(0.0, math.tau)
        px_v, py_v = math.cos(ang) * gw, math.sin(ang) * gw

        b0 = bmg.verts.new((gx - px_v, gy - py_v, gz))
        b1 = bmg.verts.new((gx + px_v, gy + py_v, gz))
        m0 = bmg.verts.new((gx + lean_x * 0.38 - px_v * 0.68, gy + lean_y * 0.38 - py_v * 0.68, gz + gh * 0.54))
        m1 = bmg.verts.new((gx + lean_x * 0.38 + px_v * 0.68, gy + lean_y * 0.38 + py_v * 0.68, gz + gh * 0.54))
        tip = bmg.verts.new((gx + lean_x, gy + lean_y, gz + gh))
        bmg.faces.new((b0, b1, m1, m0))
        bmg.faces.new((m0, m1, tip))

    # 420 Tiny 5-petal violet-periwinkle & lilac wildflowers dotted organically in clusters among the grass (door-open.png!)
    # Pick 22 natural wildflower cluster centers so flowers bloom in realistic patches instead of uniform noise!
    flower_clusters = [
        (rng.uniform(-0.55, 0.55), rng.uniform(0.04, 1.4)) for _ in range(10)
    ] + [
        (rng.uniform(-3.8, 3.8), rng.uniform(1.5, 8.5)) for _ in range(12)
    ]
    for fi in range(420):
        if fi < 160:
            cx_f, cy_f = rng.choice(flower_clusters[:10])
            fx = cx_f + rng.gauss(0.0, 0.16)
            fy = max(0.024, cy_f + rng.gauss(0.0, 0.16))
            sh = rng.uniform(0.11, 0.27)
            fl_rad = rng.uniform(0.012, 0.020)
        else:
            cx_f, cy_f = rng.choice(flower_clusters[10:])
            fx = cx_f + rng.gauss(0.0, 0.55)
            fy = max(1.2, cy_f + rng.gauss(0.0, 0.55))
            sh = rng.uniform(0.16, 0.36)
            fl_rad = rng.uniform(0.018, 0.032)
        fz = meadow_z(fx, fy) - 0.010
        sx_tip = fx + 0.025 + rng.uniform(-0.03, 0.04)
        sy_tip = fy + rng.uniform(-0.03, 0.03)
        sz_tip = fz + sh

        st_w = 0.0028
        v0 = bmg.verts.new((fx - st_w, fy, fz))
        v1 = bmg.verts.new((fx + st_w, fy, fz))
        v2 = bmg.verts.new((sx_tip + st_w * 0.7, sy_tip, sz_tip))
        v3 = bmg.verts.new((sx_tip - st_w * 0.7, sy_tip, sz_tip))
        bmg.faces.new((v0, v1, v2, v3))

        fl_rot = Euler((math.radians(rng.uniform(-42, -10)), math.radians(rng.uniform(-22, 22)), rng.uniform(0, math.tau)), "XYZ").to_matrix().to_4x4()
        xf_f = Matrix.Translation((sx_tip, sy_tip, sz_tip)) @ fl_rot
        vc = bmf.verts.new(xf_f @ Vector((0.0, 0.0, 0.001)))
        for pk in range(5):
            pa = (pk / 5.0) * math.tau
            vp_l = bmf.verts.new(xf_f @ Vector((math.cos(pa - 0.38) * fl_rad * 0.55, math.sin(pa - 0.38) * fl_rad * 0.55, 0.0025)))
            vp_t = bmf.verts.new(xf_f @ Vector((math.cos(pa) * fl_rad, math.sin(pa) * fl_rad, 0.0040)))
            vp_r = bmf.verts.new(xf_f @ Vector((math.cos(pa + 0.38) * fl_rad * 0.55, math.sin(pa + 0.38) * fl_rad * 0.55, 0.0025)))
            bmf.faces.new((vc, vp_l, vp_t, vp_r))

    bmesh.ops.recalc_face_normals(bmg, faces=bmg.faces)
    bmg.to_mesh(gmesh)
    bmg.free()
    for poly in gmesh.polygons:
        poly.use_smooth = True
    gobj = bpy.data.objects.new("EverAfter_MeadowGrass_RenderOnly", gmesh)
    link_obj(gobj, world_col)
    assign_mat(gobj, grass_mat)

    bmesh.ops.recalc_face_normals(bmf, faces=bmf.faces)
    bmf.to_mesh(fmesh)
    bmf.free()
    for poly in fmesh.polygons:
        poly.use_smooth = True
    fobj = bpy.data.objects.new("EverAfter_MeadowFlowers_RenderOnly", fmesh)
    link_obj(fobj, world_col)
    assign_mat(fobj, flower_mat)

    # 5. Pure Ever-After Twilight Lighting inside 09_EverAfter_World (replaces daytime Sun_SummerKey on the
    #    open white door leaf & meadow so ZERO harsh daytime doorframe shadow cuts across the open door!):
    #    - Soft lavender-indigo twilight sky key pouring inward from the Ever-After zenith & nebula
    #    - Gentle rose-violet horizon rim echoing the painted Ever-After sunset-twilight horizon!
    tw_data = bpy.data.lights.new(name="EverAfter_TwilightLight_RenderOnly", type="AREA")
    tw_data.energy = 280.0
    tw_data.color = (0.74, 0.78, 1.0)
    tw_data.size = 5.2
    tw_obj = bpy.data.objects.new(name="EverAfter_TwilightLight_RenderOnly", object_data=tw_data)
    tw_obj.location = (-2.6, 4.4, 3.8)
    tw_dir = (Vector((0.35, 0.35, 1.15)) - tw_obj.location).normalized()
    tw_obj.rotation_euler = tw_dir.to_track_quat("-Z", "Y").to_euler()
    link_obj(tw_obj, world_col)

    hr_data = bpy.data.lights.new(name="EverAfter_HorizonGlow_RenderOnly", type="AREA")
    hr_data.energy = 180.0
    hr_data.color = (1.0, 0.78, 0.90)  # soft rose-lavender twilight horizon bounce!
    hr_data.size = 4.6
    hr_obj = bpy.data.objects.new(name="EverAfter_HorizonGlow_RenderOnly", object_data=hr_data)
    hr_obj.location = (-1.1, 6.0, 1.45)
    hr_dir = (Vector((0.35, 0.35, 1.10)) - hr_obj.location).normalized()
    hr_obj.rotation_euler = hr_dir.to_track_quat("-Z", "Y").to_euler()
    link_obj(hr_obj, world_col)


def _create_chipped_block_mesh(name, sx, sy, sz, rng, cuts=3, chip_amt=0.010, break_end=0, bites=0, top_crater=False):
    """Creates an organically chipped, weathered, unevenly fractured brick or concrete rubble block
    (NOT a clean factory cube!). Keeps flat brick faces crisp and planar while wearing edges/corners.
    break_end = -1/+1 snaps & jags one end like a snapped half-brick.
    bites = number of chunky broken-off corner chips (planar spalls like real knocked brick corners).
    top_crater = carves a rough jagged broken-out notch on the top face (like details-06.png!)."""
    mesh = bpy.data.meshes.new(name + "_Mesh")
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=(sx, sy, sz), verts=bm.verts)
    bmesh.ops.subdivide_edges(bm, edges=bm.edges, cuts=cuts, use_grid_fill=True)

    # Chunky spalled corner bites (planar broken-off corners & edge chunks)
    bite_list = []
    for _ in range(bites):
        sgn = Vector((rng.choice((-1, 1)), rng.choice((-1, 1)), rng.choice((-1, 1))))
        corner = Vector((sgn.x * sx * 0.5, sgn.y * sy * 0.5, sgn.z * sz * 0.5))
        n = Vector((sgn.x * rng.uniform(0.6, 1.0), sgn.y * rng.uniform(0.6, 1.0), sgn.z * rng.uniform(0.6, 1.0))).normalized()
        depth = rng.uniform(0.005, 0.012)
        bite_list.append((corner, n, depth))
    for v in bm.verts:
        for corner, n, depth in bite_list:
            d = (corner - v.co).dot(n)
            if d < depth:
                v.co -= n * (depth - d) * rng.uniform(0.85, 1.0)

    # Optional rough broken-out top notch/crater (matching the broken middle brick in details-06.png!)
    crater_cx = rng.uniform(-sx * 0.16, sx * 0.16)
    crater_rx = sx * rng.uniform(0.24, 0.34)
    crater_depth = sz * rng.uniform(0.32, 0.44)

    # Pick random edge-chipping directions so every brick has unique broken corners & rough surfaces
    p1 = rng.uniform(0.0, math.tau)
    p2 = rng.uniform(0.0, math.tau)
    p3 = rng.uniform(0.0, math.tau)
    for v in bm.verts:
        nx = v.co.x / max(1e-4, sx * 0.5)
        ny = v.co.y / max(1e-4, sy * 0.5)
        nz = v.co.z / max(1e-4, sz * 0.5)
        # Concentrate organic chipping along edges & corners so flat brick faces stay crisp & planar!
        cornerness = (abs(nx) + abs(ny) + abs(nz)) / 3.0
        edge_w = 0.14 + 0.86 * (cornerness ** 2.4)
        d = (
            math.sin(v.co.x * 38.0 + p1) * math.cos(v.co.y * 42.0 + p2)
            + 0.5 * math.sin(v.co.z * 52.0 + v.co.x * 26.0 + p3)
        )
        v.co.x += (d * chip_amt + rng.uniform(-chip_amt * 0.35, chip_amt * 0.35)) * edge_w
        v.co.y += (d * chip_amt * 0.75 + rng.uniform(-chip_amt * 0.30, chip_amt * 0.30)) * edge_w
        v.co.z += (d * chip_amt * 0.65 + rng.uniform(-chip_amt * 0.28, chip_amt * 0.28)) * edge_w

        if top_crater and v.co.z > 0.0:
            dx = (v.co.x - crater_cx) / max(1e-4, crater_rx)
            if abs(dx) < 1.0:
                fall = (1.0 - dx * dx) ** 1.25
                jag = rng.uniform(0.75, 1.20)
                v.co.z -= crater_depth * fall * jag * (v.co.z / max(1e-4, sz * 0.5))

        # Jagged snapped break on one end for broken half-bricks!
        if break_end != 0 and (v.co.x * break_end) > (sx * 0.28):
            slant = (ny * 0.015 + nz * 0.014) * rng.uniform(0.6, 1.35)
            v.co.x -= break_end * (abs(slant) + rng.uniform(0.0, 0.014))

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()
    return mesh


def _create_broken_tapered_sill_mesh(name, sx, sy, sz, rng, taper_axis="X", taper_start_frac=0.62, drop_z=0.088):
    """Creates a weathered concrete foundation curb that stays flat & level under the hero door,
    then fractures jaggedly & slopes gracefully downward below the waterline at its broken end
    (eliminating any sharp 90° factory-cut edge above the water, matching 03.jpg & 02-door-closeup.png!)."""
    mesh = bpy.data.meshes.new(name + "_Mesh")
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=(sx, sy, sz), verts=bm.verts)
    for _ in range(2):
        long_edges = [e for e in bm.edges if e.calc_length() > 0.09]
        if long_edges:
            bmesh.ops.subdivide_edges(bm, edges=long_edges, cuts=2, use_grid_fill=True)

    p1 = rng.uniform(0.0, math.tau)
    p2 = rng.uniform(0.0, math.tau)
    for v in bm.verts:
        if taper_axis == "X":
            u = (v.co.x + sx * 0.5) / max(1e-4, sx)   # 0 at left end -> 1 at broken right end
            cross_coord = v.co.y
        else:
            u = (v.co.y + sy * 0.5) / max(1e-4, sy)   # 0 at front corner -> 1 at broken rear end
            cross_coord = v.co.x

        # Subtle organic edge chipping everywhere
        edge_d = math.sin(v.co.x * 24.0 + p1) * math.cos(v.co.y * 28.0 + p2) * 0.0055
        v.co.x += edge_d
        v.co.y += edge_d * 0.85

        # Graceful jagged crumbled slope into the water past taper_start_frac!
        if u > taper_start_frac:
            t = (u - taper_start_frac) / max(1e-4, 1.0 - taper_start_frac)
            # Jagged diagonal fracture line across the curb width so the broken tip looks natural, NOT straight!
            jag = 0.016 * math.sin(cross_coord * 36.0 + p1) + 0.010 * math.cos(u * 28.0 + p2)
            # Top half crumbles and slopes down gracefully below Z=0 into the submerged foundation!
            if v.co.z > -0.01:
                v.co.z -= (t ** 1.35) * drop_z + abs(jag) * t
            # Gently erode & chip the broken sides narrower as it crumbles into the water
            narrow = 1.0 - 0.16 * (t ** 1.5)
            if taper_axis == "X":
                v.co.y = v.co.y * narrow + jag * 0.45 * t
            else:
                v.co.x = v.co.x * narrow + jag * 0.45 * t

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()
    return mesh


def build_concrete_sill_and_bricks(col, mats):
    """Builds the weathered concrete threshold sill (with graceful crumbled/tapered broken ends
    sloping naturally into the water) + PURE fractured multi-tone clay brick rubble & subtle dark
    earthy dirt tucked cleanly beneath the bricks (no big grey stones, matching 02-door-closeup.png & 03.jpg!)."""
    conc_mat = mats["concrete_sill"]
    brick_mat = mats["brick"]
    dirt_mat = mats["door_dirt"]
    rng = random.Random(42)

    # 1. Above-water Concrete Threshold Sill & Left Corner Curb with GRACEFUL CRUMBLED TAPERED ENDS!
    # Stays perfectly flat under the hero door (X in [-1.09, +0.84]), then fractures & slopes down smoothly
    # into the submerged foundation between X = +0.84 and +1.56 (ZERO sharp vertical block cut!).
    sub_found_mat = mats["submerged_foundation"]
    sill_mesh = _create_broken_tapered_sill_mesh(
        "DoorFoundation_MainSill", 2.66, 0.26, 0.185, rng, taper_axis="X", taper_start_frac=0.72, drop_z=0.090,
    )
    sill_obj = bpy.data.objects.new("DoorFoundation_MainSill", sill_mesh)
    sill_obj.location = (0.24, 0.0, -0.060)  # X spans [-1.09, +1.57], top flat at +0.0325m then slopes down to -0.058m!
    link_obj(sill_obj, col)
    assign_mat(sill_obj, conc_mat)

    curb_mesh = _create_broken_tapered_sill_mesh(
        "DoorFoundation_LeftWingCurb", 0.25, 1.56, 0.175, rng, taper_axis="Y", taper_start_frac=0.62, drop_z=0.086,
    )
    curb_obj = bpy.data.objects.new("DoorFoundation_LeftWingCurb", curb_mesh)
    curb_obj.location = (FOUND_X0, 0.70, -0.062)  # Y spans [-0.08, +1.48], slopes gracefully down into water!
    link_obj(curb_obj, col)
    assign_mat(curb_obj, conc_mat)

    # 1b. LARGER Subtle SUBMERGED Rectangular Ruined Pavilion Foundation Footprint (X in [-0.96, +6.60], Y in [0.0, +6.40]!)
    # Extends much further to the right & rear like 03.jpg, sits deeper underwater (Z_top = -0.048m, Z_bot = -0.160m)
    # in subtle wet dark slate concrete (Mat_SubmergedFoundation) so the right curb blends naturally into the water!
    sub_beams = [
        # Long subtle front-right submerged continuation (X = +1.34 to +6.60 along Y = 0.0)
        ("DoorFoundation_Sub_FrontRight", (FOUND_X1 - 1.34 + 0.14, 0.28, 0.112), ((1.34 + FOUND_X1) * 0.5, FOUND_Y0, -0.104)),
        # Left submerged wall continuation (Y = +1.30 to +6.40 along X = -0.96)
        ("DoorFoundation_Sub_LeftRear",   (0.28, FOUND_Y1 - 1.30 + 0.14, 0.112), (FOUND_X0, (1.30 + FOUND_Y1) * 0.5, -0.104)),
        # Far-right submerged foundation wall (Y = 0.0 to +6.40 along X = +6.60)
        ("DoorFoundation_Sub_RightWall",  (0.28, FOUND_Y1 + 0.24, 0.112),        (FOUND_X1, FOUND_Y1 * 0.5, -0.104)),
        # Rear submerged foundation wall (X = -0.96 to +6.60 along Y = +6.40)
        ("DoorFoundation_Sub_RearWall",   (FOUND_X1 - FOUND_X0 + 0.28, 0.28, 0.112), ((FOUND_X0 + FOUND_X1) * 0.5, FOUND_Y1, -0.104)),
    ]
    for sb_name, sb_sz, sb_loc in sub_beams:
        sbm = _create_chipped_block_mesh(sb_name, sb_sz[0], sb_sz[1], sb_sz[2], rng, cuts=4, chip_amt=0.008)
        sbo = bpy.data.objects.new(sb_name, sbm)
        sbo.location = sb_loc
        link_obj(sbo, col)
        assign_mat(sbo, sub_found_mat)

    # 1c. Sunken Flat Patternless Submerged Interior Floor STRICTLY INSIDE the demolished pavilion footprint (03.jpg!)
    # Sits ~7.3cm DEEPER (Z = -0.145m) than outer flagstones (-0.072m) in matching flat dark slate-teal!
    slab_mesh = bpy.data.meshes.new("DoorFoundation_InteriorFloorSlab_Mesh")
    bms = bmesh.new()
    bmesh.ops.create_grid(bms, x_segments=14, y_segments=14, size=1.0)
    in_x0, in_x1 = FOUND_X0 + 0.12, FOUND_X1 - 0.12
    in_y0, in_y1 = FOUND_Y0 + 0.12, FOUND_Y1 - 0.12
    for v in bms.verts:
        v.co.x = in_x0 + (v.co.x * 0.5 + 0.5) * (in_x1 - in_x0)
        v.co.y = in_y0 + (v.co.y * 0.5 + 0.5) * (in_y1 - in_y0)
        v.co.z = FOUND_FLOOR_Z + rng.uniform(-0.002, 0.002)
    bmesh.ops.recalc_face_normals(bms, faces=bms.faces)
    bms.to_mesh(slab_mesh)
    bms.free()
    slab_obj = bpy.data.objects.new("DoorFoundation_InteriorFloorSlab", slab_mesh)
    link_obj(slab_obj, col)
    assign_mat(slab_obj, mats["interior_slab"])

    # Wall-brick footprints recorded per (wall, course, wythe) so grey cement mortar fills EVERY bed & head joint cleanly
    mortar_groups = {}

    def spawn_brick(name, pos, rot_z=0.0, rot_x=0.0, rot_y=0.0, length_scale=1.0, break_end=0, chip_amt=0.0032,
                    group=None, bites=None, top_crater=False):
        bw = 0.204 * length_scale
        bd = 0.102 * rng.uniform(0.97, 1.03)
        bh = 0.062 * rng.uniform(0.97, 1.03)
        n_bites = bites if bites is not None else rng.choice((0, 1, 1, 2))
        mesh = _create_chipped_block_mesh(
            name, bw, bd, bh, rng, cuts=4, chip_amt=chip_amt, break_end=break_end, bites=n_bites,
            top_crater=top_crater,
        )
        obj = bpy.data.objects.new(name, mesh)
        obj.location = pos
        obj.rotation_euler = (rot_x, rot_y, rot_z)
        link_obj(obj, col)
        assign_mat(obj, brick_mat)
        add_bevel_modifier(obj, width=0.0022, segments=1)
        if group is not None:
            # Axis-aligned footprint (bricks are either along X or rotated 90° along Y)
            along_y = abs(math.sin(rot_z)) > 0.7
            hx, hy = (bd * 0.5, bw * 0.5) if along_y else (bw * 0.5, bd * 0.5)
            mortar_groups.setdefault(group, []).append(
                (pos[0] - hx, pos[0] + hx, pos[1] - hy, pos[1] + hy, pos[2] - bh * 0.5, pos[2] + bh * 0.5, break_end)
            )
        return obj

    def spawn_rubble_chunk(name, pos, size_xyz, mat):
        mesh = _create_chipped_block_mesh(name, size_xyz[0], size_xyz[1], size_xyz[2], rng, cuts=2, chip_amt=0.015)
        obj = bpy.data.objects.new(name, mesh)
        obj.location = pos
        obj.rotation_euler = (rng.uniform(-0.4, 0.4), rng.uniform(-0.4, 0.4), rng.uniform(0.0, math.tau))
        link_obj(obj, col)
        assign_mat(obj, mat)
        return obj

    # --- 2. BROKEN STACKED RUNNING-BOND BRICK WALL CORNER (EXACT match to details-04.png & details-06.png!) ---
    # Real staggered brick masonry courses with recessed grey cement mortar in every horizontal bed joint &
    # vertical head joint, stepping organically down away from the left door jamb & turning 90° along the curb.
    course_h = 0.072  # 62mm fired brick + ~10mm sandy grey cement bed joint (details-06.png)
    z_base = 0.064

    # Front left broken stacked running-bond wall (X = -0.64 out to -1.16 along Y = 0.0, 2-wythe wall thickness!)
    # Spacing leaves crisp ~10mm vertical head joints between adjacent bricks in every course!
    front_courses = [
        # (course_idx, [(bx, by, len_scale, break_end, top_crater), ...])
        (0, [(-0.730, -0.052, 0.99, 0, False), (-0.944, -0.052, 0.99, 0, False), (-1.128, -0.050, 0.72, -1, True)]),
        (1, [(-0.682, -0.052, 0.60, 0, False), (-0.854, -0.052, 0.99, 0, False), (-1.046, -0.051, 0.80, -1, True)]),
        (2, [(-0.730, -0.052, 0.99, 0, False), (-0.942, -0.051, 0.94, -1, False)]),
        (3, [(-0.690, -0.052, 0.66, 0, False), (-0.860, -0.051, 0.86, -1, False)]),
        (4, [(-0.732, -0.052, 0.94, -1, False)]),
        (5, [(-0.692, -0.051, 0.60, -1, False)]),
    ]
    b_idx = 0
    for c_i, items in front_courses:
        cz = z_base + c_i * course_h
        for bx, by, ls, bend, crater in items:
            b_idx += 1
            spawn_brick(
                f"BrickWall_Front_{b_idx:02d}",
                (bx + rng.uniform(-0.0025, 0.0025), by + rng.uniform(-0.0022, 0.0022), cz + rng.uniform(-0.0018, 0.0018)),
                rot_z=rng.uniform(-0.018, 0.018),
                rot_x=rng.uniform(-0.012, 0.012),
                rot_y=rng.uniform(-0.012, 0.012),
                length_scale=ls,
                break_end=bend,
                chip_amt=0.0030,
                group=("F", c_i, 0),
                top_crater=crater,
            )
            # Inner wythe backing brick course (creates real ~0.21m thick broken masonry wall like details-04b.png!)
            if c_i <= 4 and bx > -1.04:
                b_idx += 1
                spawn_brick(
                    f"BrickWall_FrontBack_{b_idx:02d}",
                    (bx + rng.uniform(-0.003, 0.003), by + 0.108 + rng.uniform(-0.0022, 0.0022), cz + rng.uniform(-0.0018, 0.0018)),
                    rot_z=rng.uniform(-0.018, 0.018),
                    rot_x=rng.uniform(-0.012, 0.012),
                    rot_y=rng.uniform(-0.012, 0.012),
                    length_scale=ls * rng.uniform(0.94, 1.0),
                    break_end=bend,
                    chip_amt=0.0030,
                    group=("F", c_i, 1),
                )

    # Left return L-corner stacked running-bond wall turning 90° along X = -0.96 (Y = +0.16..+0.88, details-04b.png!)
    rear_courses = [
        (0, [(0.20, 0.96, 0), (0.415, 0.96, 0), (0.630, 0.92, 0), (0.830, 0.72, 1)]),
        (1, [(0.16, 0.62, 0), (0.340, 0.95, 0), (0.550, 0.84, 1)]),
        (2, [(0.21, 0.94, 0), (0.420, 0.74, 1)]),
        (3, [(0.18, 0.68, 1)]),
    ]
    for c_i, items in rear_courses:
        cz = z_base + c_i * course_h
        for by, ls, bend in items:
            b_idx += 1
            spawn_brick(
                f"BrickWall_Side_{b_idx:02d}",
                (-0.96 + rng.uniform(-0.0025, 0.0025), by + rng.uniform(-0.0025, 0.0025), cz + rng.uniform(-0.0018, 0.0018)),
                rot_z=math.radians(90.0) + rng.uniform(-0.018, 0.018),
                rot_x=rng.uniform(-0.012, 0.012),
                rot_y=rng.uniform(-0.012, 0.012),
                length_scale=ls,
                break_end=bend,
                chip_amt=0.0030,
                group=("S", c_i, 0),
            )

    # Compact 2-course broken stacked brick stub tight against bottom-RIGHT door jamb (EXACT right arrow in details-04.png!)
    right_stub_courses = [
        (0, [(0.74, -0.048, 0.96, 1), (0.74, 0.058, 0.92, 1)]),
        (1, [(0.73, -0.048, 0.88, 1), (0.72, 0.056, 0.76, 1)]),
    ]
    for c_i, items in right_stub_courses:
        cz = z_base + c_i * course_h
        for bx, by, ls, bend in items:
            b_idx += 1
            spawn_brick(
                f"BrickWall_RightStub_{b_idx:02d}",
                (bx + rng.uniform(-0.0022, 0.0022), by + rng.uniform(-0.0022, 0.0022), cz),
                rot_z=rng.uniform(-0.016, 0.016),
                rot_x=rng.uniform(-0.010, 0.010),
                rot_y=rng.uniform(-0.010, 0.010),
                length_scale=ls,
                break_end=bend,
                chip_amt=0.0030,
                group=("R", c_i, 0 if by < 0.0 else 1),
            )

    # Light grey CEMENT MORTAR strictly INSIDE every horizontal bed joint & vertical head joint (details-06.png!).
    # Built per-brick (bed joints) and per-adjacent-pair (head joints), recessed ~4.5mm behind exposed brick faces
    # so cement NEVER pokes through brick fronts or sticks out past stepped broken edges!
    cement_mat = mats["brick_cement"]
    j_recess = 0.0045
    j_idx = 0

    def spawn_mortar_joint(name, x0, x1, y0, y1, z0, z1, chip=0.0014):
        sx, sy, sz = x1 - x0, y1 - y0, z1 - z0
        if sx < 0.005 or sy < 0.005 or sz < 0.004:
            return
        m = _create_chipped_block_mesh(name, sx, sy, sz, rng, cuts=2, chip_amt=chip)
        o = bpy.data.objects.new(name, m)
        o.location = ((x0 + x1) * 0.5, (y0 + y1) * 0.5, (z0 + z1) * 0.5)
        link_obj(o, col)
        assign_mat(o, cement_mat)

    for (wall, c_i, wythe), boxes in sorted(mortar_groups.items()):
        along_y = (wall == "S")
        # 1. Individual HORIZONTAL BED JOINT directly beneath each brick
        for bx0, bx1, by0, by1, bz0, bz1, bend in boxes:
            j_idx += 1
            if along_y:
                mx0, mx1 = bx0 + j_recess, bx1 - j_recess
                my0 = by0 + (0.012 if bend == -1 else 0.003)
                my1 = by1 - (0.012 if bend == 1 else 0.003)
            else:
                mx0 = bx0 + (0.012 if bend == -1 else 0.003)
                mx1 = bx1 - (0.012 if bend == 1 else 0.003)
                my0 = by0 + (j_recess if wythe == 0 else -0.004)
                my1 = by1 - (j_recess if wythe == 1 else -0.004)
            mz0 = (bz0 - (course_h - 0.060)) if c_i > 0 else 0.024
            mz1 = bz0 + 0.0025
            spawn_mortar_joint(f"BrickWall_BedMortar_{j_idx:03d}", mx0, mx1, my0, my1, mz0, mz1)

        # 2. Individual VERTICAL HEAD JOINT strictly between each pair of adjacent bricks in this course
        sort_axis = 2 if along_y else 0
        ordered = sorted(boxes, key=lambda b: b[sort_axis])
        for a, b in zip(ordered, ordered[1:]):
            if along_y:
                gap_lo, gap_hi = a[3] - 0.003, b[2] + 0.003
                if (gap_hi - gap_lo) > 0.055:
                    continue
                hx0 = max(a[0], b[0]) + j_recess
                hx1 = min(a[1], b[1]) - j_recess
                hy0, hy1 = min(gap_lo, gap_hi), max(gap_lo, gap_hi)
            else:
                gap_lo, gap_hi = a[1] - 0.003, b[0] + 0.003
                if (gap_hi - gap_lo) > 0.055:
                    continue
                hx0, hx1 = min(gap_lo, gap_hi), max(gap_lo, gap_hi)
                hy0 = max(a[2], b[2]) + (j_recess if wythe == 0 else -0.004)
                hy1 = min(a[3], b[3]) - (j_recess if wythe == 1 else -0.004)
            hz0 = min(a[4], b[4]) - 0.003
            hz1 = min(a[5], b[5]) - 0.0035
            j_idx += 1
            spawn_mortar_joint(f"BrickWall_HeadMortar_{j_idx:03d}", hx0, hx1, hy0, hy1, hz0, hz1, chip=0.0012)

    # 3. Thin crusty stepped cement remnants sitting on top of 3 exposed lower bricks where the upper course broke away
    # (subtle grey mortar smears like the stepped corners in details-06.png)
    for r_i, (rx, ry, rz, rlx, rly) in enumerate([
        (-0.98, -0.048, z_base + 1 * course_h + 0.032, 0.068, 0.064),
        (-0.88, -0.048, z_base + 2 * course_h + 0.032, 0.058, 0.060),
        (-0.79, -0.048, z_base + 3 * course_h + 0.032, 0.052, 0.058),
    ]):
        spawn_mortar_joint(
            f"BrickWall_TopCementCrust_{r_i:02d}",
            rx - rlx * 0.5, rx + rlx * 0.5,
            ry - rly * 0.5, ry + rly * 0.5,
            rz - 0.002, rz + 0.0055,
            chip=0.0020,
        )

    # --- 3. Sparse Fallen Broken Half-Bricks in Shallow Water (EXACT match to details-04.png & details-04b.png!) ---
    scattered = [
        # Only 4-5 fallen broken bricks near the outer-left broken corner (matching details-04.png!)
        ((-1.26, -0.08,  0.010), (0.10,  0.22,  0.32), 0.76, -1),
        ((-1.44, -0.02, -0.004), (0.04, -0.08,  0.14), 0.72,  1),
        ((-1.14, -0.18,  0.016), (-0.12, 0.24, -0.35), 0.62, -1),
        ((-1.22,  0.18,  0.024), (0.18,  0.28,  0.65), 0.68, -1),
        # Rear-left scattered bricks in water along broken curb (details-04b.png!)
        ((-1.04, 1.38, -0.010), (0.06, 0.14, 0.65), 0.80, 1),
        ((-0.88, 1.62, -0.014), (-0.12, 0.08, 1.20), 0.64, -1),
        ((-1.15, 1.88, -0.015), (0.08, -0.16, 0.25), 0.72, 1),
        # Single tiny fallen half-brick resting just right of the right stacked stub (details-04.png!)
        (( 1.02, -0.05, 0.026), (0.06, -0.08, 0.42), 0.42, -1),
        # Submerged & half-submerged bricks resting along the expanded underwater foundation footings (03.jpg!)
        ((-0.96, 2.25, -0.036), (0.04,  0.08, 1.52), 0.85, -1),
        ((-0.98, 2.58, -0.038), (-0.06, 0.10, 1.40), 0.72,  1),
        ((-0.94, 3.45,  0.006), (0.12, -0.14, 0.85), 0.76, -1),
        ((-0.99, 3.60, -0.034), (0.05,  0.18, 1.65), 0.62,  1),
        ((-0.92, 4.95, -0.040), (0.04, -0.06, 0.42), 0.78, -1),
        (( 1.55, 0.02, -0.036), (0.05,  0.08, 0.14), 0.84,  1),
        (( 1.88, -0.04, -0.040), (-0.06, 0.09, -0.32), 0.68, -1),
        (( 2.95, 0.04, -0.042), (0.04, -0.08, 0.25), 0.75,  1),
        (( 4.40, -0.02, -0.042), (0.08,  0.12, 0.95), 0.70, -1),
        (( 5.85, 0.04, -0.042), (0.05, -0.06, 0.20), 0.78,  1),
        (( 6.56, 2.45, -0.044), (0.05, -0.06, 1.50), 0.80,  1),
    ]
    for s_i, (pos, rot, ls, bend) in enumerate(scattered):
        spawn_brick(
            f"Brick_Scattered_{s_i:02d}",
            pos, rot_z=rot[2], rot_x=rot[0], rot_y=rot[1], length_scale=ls, break_end=bend, chip_amt=0.0045,
        )

    # Subtle dark earthy brown soil tucked strictly at the foot of the broken brick wall & crumbled sill tip
    def spawn_loose_dirt_mound(name, pos, rx, ry, h):
        dm = bpy.data.meshes.new(name + "_Mesh")
        bmd = bmesh.new()
        n_ang = 14
        r_steps = [0.28, 0.62, 1.00]
        c_v = bmd.verts.new((0.0, 0.0, h))
        rings_v = []
        for rs_i, rf in enumerate(r_steps):
            rv = []
            for a_i in range(n_ang):
                ang = (a_i / n_ang) * math.tau
                jit = rng.uniform(0.82, 1.18)
                vx = math.cos(ang) * rx * rf * jit
                vy = math.sin(ang) * ry * rf * jit
                if rs_i == len(r_steps) - 1:
                    vz = -0.012
                else:
                    fall = max(0.0, 1.0 - rf ** 1.5)
                    vz = h * fall + rng.uniform(-0.005, 0.008)
                rv.append(bmd.verts.new((vx, vy, vz)))
            rings_v.append(rv)
        for a_i in range(n_ang):
            a_j = (a_i + 1) % n_ang
            bmd.faces.new((c_v, rings_v[0][a_i], rings_v[0][a_j]))
        for rs_i in range(len(r_steps) - 1):
            for a_i in range(n_ang):
                a_j = (a_i + 1) % n_ang
                bmd.faces.new((rings_v[rs_i][a_i], rings_v[rs_i + 1][a_i], rings_v[rs_i + 1][a_j], rings_v[rs_i][a_j]))
        bmesh.ops.recalc_face_normals(bmd, faces=bmd.faces)
        bmd.to_mesh(dm)
        bmd.free()
        do = bpy.data.objects.new(name, dm)
        do.location = pos
        link_obj(do, col)
        assign_mat(do, dirt_mat)

    for d_i, (dp, rx, ry, dh) in enumerate([
        ((-0.88,  0.02, 0.028), 0.20, 0.10, 0.036),
        ((-0.96,  0.34, 0.026), 0.12, 0.24, 0.034),
        (( 1.24,  0.00, 0.002), 0.20, 0.11, 0.022),  # subtle dark dirt along crumbled right sill tip
    ]):
        spawn_loose_dirt_mound(f"RubbleDirtMound_{d_i:02d}", dp, rx, ry, dh)

    # Tiny chipped red clay brick crumbs tucked along the broken wall base
    for g_i in range(14):
        if g_i < 10:
            gx = rng.uniform(-1.30, -0.66)
            gy = rng.uniform(-0.20, 0.22)
            gz = rng.uniform(-0.010, 0.048)
        else:
            gx = rng.uniform(0.76, 1.32)
            gy = rng.uniform(-0.12, 0.10)
            gz = rng.uniform(0.004, 0.038)
        gs = rng.uniform(0.018, 0.042)
        gmat = brick_mat if (g_i % 3 != 0) else dirt_mat
        spawn_rubble_chunk(f"RubbleShard_{g_i:02d}", (gx, gy, gz), (gs * 1.25, gs * 0.90, gs * 0.55), gmat)


def create_ivy_leaf_mesh_data():
    """Sculpted 3-lobed heart-shaped Japanese ivy leaf (Hedera rhombea) with short petiole stem,
    central midrib V-crease, gently arched side lobes, and smoothly rounded botanical silhouette."""
    name = "IvyLeaf_Template_Mesh"
    if name in bpy.data.meshes:
        return bpy.data.meshes[name]
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    v_stem0 = bm.verts.new((0.0, -0.014, -0.002))
    v_base  = bm.verts.new((0.0,  0.000,  0.002))
    v_mid1  = bm.verts.new((0.0,  0.022,  0.005))
    v_mid2  = bm.verts.new((0.0,  0.048,  0.002))
    v_tip   = bm.verts.new((0.0,  0.078, -0.009))

    v_l0 = bm.verts.new((-0.020,  0.003,  0.005))
    v_l1 = bm.verts.new((-0.038,  0.022,  0.009))  # rounded-pointed left ivy lobe
    v_l2 = bm.verts.new((-0.024,  0.038,  0.008))  # soft waist
    v_l3 = bm.verts.new((-0.020,  0.056,  0.002))  # upper central lobe shoulder

    v_r0 = bm.verts.new(( 0.020,  0.003,  0.005))
    v_r1 = bm.verts.new(( 0.038,  0.022,  0.009))  # rounded-pointed right ivy lobe
    v_r2 = bm.verts.new(( 0.024,  0.038,  0.008))
    v_r3 = bm.verts.new(( 0.020,  0.056,  0.002))

    v_sl = bm.verts.new((-0.0030, -0.002, 0.001))
    v_sr = bm.verts.new(( 0.0030, -0.002, 0.001))
    bm.faces.new((v_stem0, v_sr, v_base, v_sl))

    bm.faces.new((v_base, v_l0, v_l1, v_mid1))
    bm.faces.new((v_mid1, v_l1, v_l2))
    bm.faces.new((v_mid1, v_l2, v_l3, v_mid2))
    bm.faces.new((v_mid2, v_l3, v_tip))

    bm.faces.new((v_base, v_mid1, v_r1, v_r0))
    bm.faces.new((v_mid1, v_r2, v_r1))
    bm.faces.new((v_mid1, v_mid2, v_r3, v_r2))
    bm.faces.new((v_mid2, v_tip, v_r3))

    # Smooth Catmull-Clark-style 1-level subdivision so leaves look organic & curved even in tight close-ups!
    bmesh.ops.subdivide_edges(bm, edges=bm.edges, cuts=1, smooth=0.45, use_grid_fill=True)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()
    return mesh


def build_vine_with_leaves(name, points, col, mats, radius=0.009, leaf_density=16, leaf_scale=1.0, seed=10,
                           face_dir=None, leaf_mat_key="ivy_leaves"):
    """face_dir: optional world direction most leaves should face (e.g. toward the camera side of a wall/door),
    giving a flatter, fuller, more readable ivy silhouette instead of random edge-on leaves.
    Stems taper naturally down to a fine pointed tendril tip with small terminal leaves (zero flat-cut ends!)."""
    rng = random.Random(seed)
    pts_in = [Vector(p) for p in points]
    # Add a delicate tapering tendril extension past the final control point so no vine ever ends like a chopped cylinder!
    if len(pts_in) >= 2:
        end_dir = pts_in[-1] - pts_in[-2]
        if end_dir.length > 1e-4:
            end_dir.normalize()
        else:
            end_dir = Vector((0.0, 0.0, -1.0))
        tendril_len = max(0.08, min(0.22, radius * 10.5))
        curl = Vector((rng.uniform(-0.04, 0.04), rng.uniform(-0.04, 0.04), rng.uniform(-0.03, 0.02)))
        pts = pts_in + [pts_in[-1] + end_dir * tendril_len + curl]
    else:
        pts = pts_in

    curve_data = bpy.data.curves.new(name + "_Curve", type="CURVE")
    curve_data.dimensions = "3D"
    curve_data.bevel_depth = radius
    curve_data.bevel_resolution = 3
    curve_data.use_fill_caps = True

    spline = curve_data.splines.new("NURBS")
    spline.points.add(len(pts) - 1)
    n_pts = len(pts)
    for i, p in enumerate(pts):
        spline.points[i].co = (p.x, p.y, p.z, 1.0)
        frac = i / max(1, n_pts - 1)
        if i == n_pts - 1:
            r_mult = 0.035  # needle-fine pointed botanical tip
        elif i == n_pts - 2:
            r_mult = 0.28   # smooth rapid taper into the tip
        elif i == 0:
            r_mult = 0.55   # softened anchor end so even partially exposed bases never look flat-cut
        else:
            # Gentle organic thinning along the stem length
            r_mult = 1.0 - 0.45 * (frac ** 1.35)
        spline.points[i].radius = r_mult
    spline.use_endpoint_u = True

    stem_obj = bpy.data.objects.new(name + "_Stem", curve_data)
    link_obj(stem_obj, col)
    assign_mat(stem_obj, mats["vine_stem"])

    leaf_template = create_ivy_leaf_mesh_data()
    leaf_bm = bmesh.new()

    def _stamp_leaf(pos, sc):
        if face_dir is not None:
            z_ax = Vector(face_dir).normalized()
            up = Vector((0.0, 0.0, 1.0))
            y_ax = (up - z_ax * up.dot(z_ax)).normalized()
            x_ax = y_ax.cross(z_ax)
            basis = Matrix((x_ax, y_ax, z_ax)).transposed().to_4x4()
            rot_m = (
                basis
                @ Matrix.Rotation(rng.uniform(-2.5, 2.5), 4, "Z")
                @ Matrix.Rotation(rng.uniform(-0.55, 0.55), 4, "X")
                @ Matrix.Rotation(rng.uniform(-0.55, 0.55), 4, "Y")
            )
        else:
            rot_m = Euler((
                rng.uniform(-1.1, 1.1),
                rng.uniform(-1.1, 1.1),
                rng.uniform(0.0, math.tau),
            ), "XYZ").to_matrix().to_4x4()
        mat_xform = Matrix.Translation(pos) @ rot_m @ Matrix.Scale(sc, 4)

        tmp_bm = bmesh.new()
        tmp_bm.from_mesh(leaf_template)
        bmesh.ops.transform(tmp_bm, matrix=mat_xform, verts=tmp_bm.verts)
        vert_map = {}
        for v in tmp_bm.verts:
            vert_map[v.index] = leaf_bm.verts.new(v.co)
        for f in tmp_bm.faces:
            try:
                leaf_bm.faces.new([vert_map[v.index] for v in f.verts])
            except ValueError:
                pass
        tmp_bm.free()

    for seg_i in range(len(pts) - 1):
        p0, p1 = pts[seg_i], pts[seg_i + 1]
        seg_len = (p1 - p0).length
        is_tip_seg = (seg_i == len(pts) - 2)
        n_leaves = 3 if is_tip_seg else max(3, int(seg_len * leaf_density))
        for k in range(n_leaves):
            t = (k + rng.uniform(0.1, 0.9)) / n_leaves
            pos = p0.lerp(p1, t)
            spread = 0.025 if is_tip_seg else 0.045
            offset = Vector((
                rng.uniform(-spread, spread),
                rng.uniform(-spread, spread),
                rng.uniform(-0.025, 0.025),
            )) * leaf_scale
            pos += offset
            sc = leaf_scale * (rng.uniform(0.45, 0.80) if is_tip_seg else rng.uniform(0.75, 1.45))
            _stamp_leaf(pos, sc)

    bmesh.ops.recalc_face_normals(leaf_bm, faces=leaf_bm.faces)
    leaves_mesh = bpy.data.meshes.new(name + "_Leaves_Mesh")
    leaf_bm.to_mesh(leaves_mesh)
    leaf_bm.free()
    for poly in leaves_mesh.polygons:
        poly.use_smooth = True

    leaves_obj = bpy.data.objects.new(name + "_Leaves", leaves_mesh)
    link_obj(leaves_obj, col)
    assign_mat(leaves_obj, mats.get(leaf_mat_key, mats["ivy_leaves"]))
    return stem_obj, leaves_obj


def build_door_ivy(col, mats):
    """Lush, pronounced climbing ivy matched closely to 02-door-closeup.png & details-06.png:
    - Dense, layered column of distinct medium-sized 3-lobed ivy leaves climbing up the left jamb
      from the brick-wall corner past the brass doorknob (keeping the stepped bricks unobstructed!)
    - Lush cascading ivy crown trailing across the upper right lintel and draping down the right jamb."""
    build_vine_with_leaves(
        "DoorIvy_LeftMain",
        [
            (-0.67, -0.06, 0.06),
            (-0.64, -0.10, 0.24),
            (-0.63, -0.11, 0.44),
            (-0.65, -0.10, 0.66),
            (-0.62, -0.11, 0.88),
            (-0.64, -0.10, 1.12),
            (-0.62, -0.11, 1.34),
            (-0.63, -0.09, 1.52),
        ],
        col, mats, radius=0.008, leaf_density=74, leaf_scale=0.96, seed=101,
        face_dir=(0.0, -1.0, 0.0), leaf_mat_key="door_ivy_leaves",
    )
    build_vine_with_leaves(
        "DoorIvy_LeftWrap",
        [
            (-0.68,  0.03, 0.14),
            (-0.65, -0.05, 0.36),
            (-0.67, -0.11, 0.58),
            (-0.64, -0.12, 0.82),
            (-0.66, -0.10, 1.06),
            (-0.63, -0.07, 1.28),
        ],
        col, mats, radius=0.0065, leaf_density=62, leaf_scale=0.86, seed=102,
        face_dir=(-0.38, -1.0, 0.0), leaf_mat_key="door_ivy_leaves",
    )
    # Fullness backing strand slightly recessed along outer-left jamb edge so ivy reads rich from 3/4 angles
    build_vine_with_leaves(
        "DoorIvy_LeftOuter",
        [
            (-0.69, -0.02, 0.38),
            (-0.70, -0.07, 0.62),
            (-0.68, -0.09, 0.88),
            (-0.67, -0.08, 1.16),
        ],
        col, mats, radius=0.0055, leaf_density=48, leaf_scale=0.82, seed=104,
        face_dir=(-0.55, -0.85, 0.0), leaf_mat_key="door_ivy_leaves",
    )

    build_vine_with_leaves(
        "DoorIvy_TopRightMain",
        [
            (0.02, -0.05, 2.43),
            (0.22, -0.09, 2.45),
            (0.44, -0.10, 2.44),
            (0.60, -0.10, 2.40),
            (0.64, -0.09, 2.22),
            (0.63, -0.11, 2.00),
            (0.65, -0.09, 1.78),
            (0.63, -0.08, 1.56),
            (0.64, -0.07, 1.40),
        ],
        col, mats, radius=0.008, leaf_density=74, leaf_scale=0.96, seed=201,
        face_dir=(0.0, -1.0, 0.0), leaf_mat_key="door_ivy_leaves",
    )
    build_vine_with_leaves(
        "DoorIvy_TopRightTrail",
        [
            (0.28,  0.04, 2.44),
            (0.52,  0.02, 2.43),
            (0.65, -0.04, 2.30),
            (0.67, -0.10, 2.10),
            (0.65, -0.11, 1.88),
            (0.66, -0.09, 1.66),
        ],
        col, mats, radius=0.0065, leaf_density=62, leaf_scale=0.86, seed=202,
        face_dir=(0.38, -1.0, 0.0), leaf_mat_key="door_ivy_leaves",
    )


def build_hero_door_assembly(mats):
    col = get_or_create_collection("01_Hero_Door")
    build_door_leaf_and_frame(col, mats)
    build_concrete_sill_and_bricks(col, mats)
    build_door_ivy(col, mats)
    return col
