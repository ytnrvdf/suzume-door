import bpy
import bmesh
import math
import random
from mathutils import Vector, Euler, Matrix

from geometry_door import (
    get_or_create_collection,
    link_obj,
    assign_mat,
    add_bevel_modifier,
    create_box,
    build_vine_with_leaves,
    _create_chipped_block_mesh,
)
from geometry_environment import (
    ROT_CX,
    ROT_CY,
    R_WALL,
    rot_pt,
    rot_frame_matrix,
    create_tube_along_points,
    create_rect_beam_along_points,
    add_curved_ring_box,
    add_exact_semicircular_arch_band,
    build_leafy_shrub_clump,
)


def build_broken_ac_unit(name, pos, rot_euler, col, mats, seed=1):
    """Builds a high-detail weathered Japanese outdoor AC condenser unit matching 11.png:
    - Weathered cream-beige rusted sheet-metal casing with top overhanging lid, recessed service panel,
      stamped louver vents, side corrugated heat-exchanger coil fins & steel L-mounting feet
    - Recessed circular fan shroud drum with 3 sculpted curved aerodynamic propeller blades & center motor hub
    - Multi-ring concentric circular wire safety guard grille + radial spokes (with authentic dented/broken wire!)
    - Side brass service valve block & coiled oxidized copper refrigerant tubes!"""
    rng = random.Random(seed)
    ac_mat = mats["broken_ac"]
    dark_mat = mats["dark_interior"]
    rust_mat = mats["rust_steel"]
    pipe_mat = mats["bronze_pipe"]

    xf = Matrix.Translation(pos) @ Euler(rot_euler, "XYZ").to_matrix().to_4x4()
    w, d, h = 0.92, 0.36, 0.66
    fan_cx = -w * 0.14
    fan_y = -d * 0.5
    fan_r = 0.245

    # 1. Main weathered sheet-metal AC housing + overhanging top lid + recessed side service panel + stamped louvers + feet
    mesh = bpy.data.meshes.new(name + "_Body_Mesh")
    bm = bmesh.new()
    # Main cabinet box
    bmesh.ops.create_cube(bm, size=1.0, matrix=xf @ Matrix.Diagonal((w, d, h, 1.0)))
    # Top overhanging rain-lip lid with subtle chamfer rim
    bmesh.ops.create_cube(bm, size=1.0, matrix=xf @ Matrix.Translation((0, 0, h * 0.5 + 0.015)) @ Matrix.Diagonal((w + 0.036, d + 0.036, 0.030, 1.0)))
    # Right removable service cover panel + side handle recess + stamped intake louver ribs
    bmesh.ops.create_cube(bm, size=1.0, matrix=xf @ Matrix.Translation((w * 0.32, fan_y - 0.008, 0.0)) @ Matrix.Diagonal((w * 0.29, 0.016, h * 0.86, 1.0)))
    for li in range(5):
        lz = 0.06 + li * 0.036
        bmesh.ops.create_cube(bm, size=1.0, matrix=xf @ Matrix.Translation((w * 0.32, fan_y - 0.018, lz)) @ Matrix.Rotation(math.radians(-18), 4, "X") @ Matrix.Diagonal((w * 0.21, 0.010, 0.012, 1.0)))
    # Molded circular fan shroud bezel ring projecting slightly out of the front cabinet face!
    n_sh = 28
    r_sh_in, r_sh_out = fan_r, fan_r + 0.032
    y_sh0, y_sh1 = fan_y + 0.004, fan_y - 0.022
    sh_in0, sh_in1, sh_out0, sh_out1 = [], [], [], []
    for k in range(n_sh):
        a = (k / n_sh) * math.tau
        ca, sa = math.cos(a), math.sin(a)
        sh_in0.append(bm.verts.new(xf @ Vector((fan_cx + ca * r_sh_in, y_sh0, sa * r_sh_in))))
        sh_in1.append(bm.verts.new(xf @ Vector((fan_cx + ca * r_sh_in, y_sh1, sa * r_sh_in))))
        sh_out0.append(bm.verts.new(xf @ Vector((fan_cx + ca * r_sh_out, y_sh0, sa * r_sh_out))))
        sh_out1.append(bm.verts.new(xf @ Vector((fan_cx + ca * r_sh_out, y_sh1, sa * r_sh_out))))
    for k in range(n_sh):
        kn = (k + 1) % n_sh
        bm.faces.new((sh_in1[k], sh_out1[k], sh_out1[kn], sh_in1[kn]))
        bm.faces.new((sh_in0[k], sh_in1[k], sh_in1[kn], sh_in0[kn]))
        bm.faces.new((sh_out1[k], sh_out0[k], sh_out0[kn], sh_out1[kn]))
    # Base steel L-feet & mounting bolt pads
    for fx in (-w * 0.34, w * 0.34):
        bmesh.ops.create_cube(bm, size=1.0, matrix=xf @ Matrix.Translation((fx, 0.0, -h * 0.5 - 0.032)) @ Matrix.Diagonal((0.085, d + 0.07, 0.064, 1.0)))
        bmesh.ops.create_cube(bm, size=1.0, matrix=xf @ Matrix.Translation((fx, 0.0, -h * 0.5 - 0.060)) @ Matrix.Diagonal((0.125, d + 0.10, 0.016, 1.0)))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()
    body = bpy.data.objects.new(name + "_Body", mesh)
    link_obj(body, col)
    assign_mat(body, ac_mat)

    # 2. Dark recessed fan drum backing + fine corrugated left-side condenser coil fin intake!
    dark_mesh = bpy.data.meshes.new(name + "_FanCavity_Mesh")
    bmd = bmesh.new()
    m_cav = xf @ Matrix.Translation((fan_cx, fan_y - 0.002, 0.0)) @ Matrix.Rotation(math.radians(90), 4, "X") @ Matrix.Diagonal((fan_r - 0.002, fan_r - 0.002, 0.010, 1.0))
    bmesh.ops.create_cone(bmd, cap_ends=True, cap_tris=False, segments=28, radius1=1.0, radius2=1.0, depth=1.0, matrix=m_cav)
    # Recessed dark intake grille opening on left side (-X) showing condenser coil slats
    bmesh.ops.create_cube(bmd, size=1.0, matrix=xf @ Matrix.Translation((-w * 0.5 - 0.003, 0.0, 0.0)) @ Matrix.Diagonal((0.008, d * 0.78, h * 0.78, 1.0)))
    bmd.to_mesh(dark_mesh)
    bmd.free()
    cav = bpy.data.objects.new(name + "_FanCavity", dark_mesh)
    link_obj(cav, col)
    assign_mat(cav, dark_mat)

    # 3. Sculpted 3-blade twisted curved propeller fan + central motor hub + concentric circular wire safety grille + side fins!
    gr_mesh = bpy.data.meshes.new(name + "_Grille_Mesh")
    bmg = bmesh.new()
    # Central motor hub + stepped center spinner nut
    m_hub = xf @ Matrix.Translation((fan_cx, fan_y - 0.018, 0.0)) @ Matrix.Rotation(math.radians(90), 4, "X") @ Matrix.Diagonal((0.056, 0.056, 0.032, 1.0))
    bmesh.ops.create_cone(bmg, cap_ends=True, cap_tris=False, segments=18, radius1=1.0, radius2=0.88, depth=1.0, matrix=m_hub)
    m_nut = xf @ Matrix.Translation((fan_cx, fan_y - 0.035, 0.0)) @ Matrix.Rotation(math.radians(90), 4, "X") @ Matrix.Diagonal((0.018, 0.018, 0.014, 1.0))
    bmesh.ops.create_cone(bmg, cap_ends=True, cap_tris=False, segments=6, radius1=1.0, radius2=1.0, depth=1.0, matrix=m_nut)

    # 3 Sculpted curved swept aerodynamic propeller fan blades (5 cross-section stations each!)
    blade_rot_base = rng.uniform(0.0, math.tau)
    for b_i in range(3):
        ang0 = blade_rot_base + b_i * (math.tau / 3.0)
        m_blade_rot = xf @ Matrix.Translation((fan_cx, fan_y - 0.016, 0.0)) @ Matrix.Rotation(ang0, 4, "Y")
        # Radial stations along blade: (r_pos, chord_half, sweep_z, pitch_deg, thick)
        stations = [
            (0.048, 0.022,  0.000, 38.0, 0.008),
            (0.095, 0.048,  0.010, 32.0, 0.007),
            (0.145, 0.068,  0.022, 26.0, 0.006),
            (0.195, 0.064,  0.026, 21.0, 0.005),
            (0.228, 0.034,  0.016, 18.0, 0.004),
        ]
        s_rings = []
        for r_st, ch, sw, p_deg, thk in stations:
            pr = math.radians(p_deg)
            cp, sp = math.cos(pr), math.sin(pr)
            # 4 corners of thin cambered airfoil cross-section in blade-local (X=radial, Y=axis, Z=chord)
            pts_c = [
                Vector((r_st,  sp * ch + thk * 0.5, sw - cp * ch)),
                Vector((r_st, -sp * ch + thk * 0.5, sw + cp * ch)),
                Vector((r_st, -sp * ch - thk * 0.5, sw + cp * ch)),
                Vector((r_st,  sp * ch - thk * 0.5, sw - cp * ch)),
            ]
            s_rings.append([bmg.verts.new(m_blade_rot @ p) for p in pts_c])
        for si in range(len(s_rings) - 1):
            for ci in range(4):
                cn = (ci + 1) % 4
                bmg.faces.new((s_rings[si][ci], s_rings[si][cn], s_rings[si + 1][cn], s_rings[si + 1][ci]))
        bmg.faces.new(s_rings[-1])

    # Concentric multi-ring circular wire safety guard grille (5 rings + 4 radial wire struts, 1 bent/dented!)
    dent_ring = rng.randint(2, 4)
    dent_ang = rng.uniform(0.0, math.tau)
    wire_r = 0.0042
    for r_idx, ring_rad in enumerate((0.065, 0.110, 0.155, 0.200, 0.242)):
        n_w = 24
        for wk in range(n_w):
            a0 = (wk / n_w) * math.tau
            a1 = ((wk + 1) / n_w) * math.tau
            am = (a0 + a1) * 0.5
            # Slight authentic bent/broken gap on one ring segment
            if r_idx == dent_ring and abs(((am - dent_ang + math.pi) % math.tau) - math.pi) < 0.35:
                y_off = -0.022
            else:
                y_off = -0.036
            p0 = Vector((fan_cx + math.cos(a0) * ring_rad, fan_y + y_off, math.sin(a0) * ring_rad))
            p1 = Vector((fan_cx + math.cos(a1) * ring_rad, fan_y + y_off, math.sin(a1) * ring_rad))
            dv = p1 - p0
            if dv.length < 1e-4:
                continue
            mid = (p0 + p1) * 0.5
            rot_seg = dv.normalized().to_track_quat("Z", "Y").to_matrix().to_4x4()
            bmesh.ops.create_cube(bmg, size=1.0, matrix=xf @ Matrix.Translation(mid) @ rot_seg @ Matrix.Diagonal((wire_r * 2.0, wire_r * 2.0, dv.length + 0.002, 1.0)))

    # 4 radial safety-guard cross wires + mounting tabs
    for sp_k in range(4):
        ang_sp = sp_k * (math.pi * 0.5) + math.pi * 0.25
        m_sp = xf @ Matrix.Translation((fan_cx, fan_y - 0.038, 0.0)) @ Matrix.Rotation(ang_sp, 4, "Y") @ Matrix.Diagonal((fan_r * 2.04, 0.009, 0.009, 1.0))
        bmesh.ops.create_cube(bmg, size=1.0, matrix=m_sp)

    # Corrugated left-side heat-exchanger condenser intake louvers
    for sf_i in range(9):
        sfz = -h * 0.35 + (h * 0.70) * (sf_i / 8.0)
        bmesh.ops.create_cube(bmg, size=1.0, matrix=xf @ Matrix.Translation((-w * 0.5 - 0.009, 0.0, sfz)) @ Matrix.Diagonal((0.008, d * 0.76, 0.010, 1.0)))

    # Right-side brass/metal refrigerant service valve block & flare fittings
    bmesh.ops.create_cube(bmg, size=1.0, matrix=xf @ Matrix.Translation((w * 0.5 + 0.022, 0.04, -0.17)) @ Matrix.Diagonal((0.045, 0.095, 0.165, 1.0)))

    bmesh.ops.recalc_face_normals(bmg, faces=bmg.faces)
    bmg.to_mesh(gr_mesh)
    bmg.free()
    gr = bpy.data.objects.new(name + "_Grille", gr_mesh)
    for poly in gr.data.polygons:
        poly.use_smooth = True
    link_obj(gr, col)
    assign_mat(gr, rust_mat)

    # 4. Dangling oxidized copper/bronze refrigerant pipes with flared nut collars!
    for p_i, pz_off in enumerate((-0.12, -0.22)):
        pts = [
            tuple(xf @ Vector((w * 0.52, 0.04, pz_off))),
            tuple(xf @ Vector((w * 0.52 + 0.14, 0.06, pz_off - 0.04))),
            tuple(xf @ Vector((w * 0.52 + 0.23, 0.18, pz_off - 0.16))),
            tuple(xf @ Vector((w * 0.52 + 0.17, 0.32, pz_off - 0.28))),
        ]
        create_tube_along_points(f"{name}_Tube_{p_i}", pts, 0.015, col, pipe_mat, profile="ROUND")
        # Flare coupling nut at valve block + hollow cap rim at broken tip
        nut_m = bpy.data.meshes.new(f"{name}_FlareNut_{p_i}_Mesh")
        bmn = bmesh.new()
        bmesh.ops.create_cone(bmn, cap_ends=True, cap_tris=False, segments=6, radius1=0.025, radius2=0.025, depth=0.028, matrix=xf @ Matrix.Translation((w * 0.525, 0.04, pz_off)) @ Matrix.Rotation(math.radians(90), 4, "Y"))
        bmn.to_mesh(nut_m)
        bmn.free()
        n_obj = bpy.data.objects.new(f"{name}_FlareNut_{p_i}", nut_m)
        link_obj(n_obj, col)
        assign_mat(n_obj, mats["brass"])


def build_flanged_bronze_pipe_run(name, points, radius, col, mat, add_flanges=True, open_ends=False, dark_mat=None):
    """Builds a heavy weathered brown/bronze hot-spring thermal pipe with:
    - Bolted circular pipe flange collars (with 6 raised hex bolts each!)
    - Curved sleeve collars at pipe elbow joints
    - Wall-entry escutcheon mounting flanges at closed ends (zero awkward raw wall cutoffs!)
    - Real hollow beveled thick-walled pipe rims & dark recessed bores on exposed open ends (open_ends=True)!"""
    create_tube_along_points(name, points, radius, col, mat, profile="ROUND", resolution=10)
    if not add_flanges or len(points) < 2:
        return

    fl_mesh = bpy.data.meshes.new(name + "_Flanges_Mesh")
    bm = bmesh.new()
    bore_bm = bmesh.new() if open_ends else None
    pts = [Vector(p) for p in points]

    def add_bolted_flange(pos, axis_vec, r_flange, depth, n_bolts=6):
        q = axis_vec.normalized().to_track_quat("Z", "Y").to_matrix().to_4x4()
        xf_fl = Matrix.Translation(pos) @ q
        # Twin mating flange discs with a narrow gasket seam between them
        for dz in (-depth * 0.28, depth * 0.28):
            bmesh.ops.create_cone(
                bm, cap_ends=True, cap_tris=False, segments=20,
                radius1=r_flange, radius2=r_flange, depth=depth * 0.44,
                matrix=xf_fl @ Matrix.Translation((0.0, 0.0, dz)),
            )
        # 6 raised hex bolts around the flange perimeter!
        r_bolt_ring = (radius + r_flange) * 0.52
        bolt_r = max(0.011, radius * 0.105)
        for bi in range(n_bolts):
            ba = (bi / n_bolts) * math.tau
            bx, by = math.cos(ba) * r_bolt_ring, math.sin(ba) * r_bolt_ring
            bmesh.ops.create_cone(
                bm, cap_ends=True, cap_tris=False, segments=6,
                radius1=bolt_r, radius2=bolt_r, depth=depth * 1.28,
                matrix=xf_fl @ Matrix.Translation((bx, by, 0.0)),
            )

    def add_hollow_open_end(end_pos, out_axis):
        """Real thick-walled beveled hollow pipe rim + recessed dark interior bore (zero blunt solid cutoff!)."""
        q = out_axis.normalized().to_track_quat("Z", "Y").to_matrix().to_4x4()
        xf_e = Matrix.Translation(end_pos) @ q
        n_c = 20
        r_out = radius * 1.18
        r_in = radius * 0.78
        z_back, z_rim, z_bore = -0.055, 0.032, -0.065
        v_ob, v_or, v_ir, v_ib = [], [], [], []
        for k in range(n_c):
            a = (k / n_c) * math.tau
            ca, sa = math.cos(a), math.sin(a)
            v_ob.append(bm.verts.new(xf_e @ Vector((ca * r_out, sa * r_out, z_back))))
            v_or.append(bm.verts.new(xf_e @ Vector((ca * r_out, sa * r_out, z_rim))))
            v_ir.append(bm.verts.new(xf_e @ Vector((ca * r_in,  sa * r_in,  z_rim))))
            v_ib.append(bm.verts.new(xf_e @ Vector((ca * r_in,  sa * r_in,  z_bore))))
        for k in range(n_c):
            kn = (k + 1) % n_c
            bm.faces.new((v_ob[k], v_ob[kn], v_or[kn], v_or[k]))  # outer flared collar rim
            bm.faces.new((v_or[k], v_or[kn], v_ir[kn], v_ir[k]))  # beveled pipe wall lip
            bm.faces.new((v_ir[k], v_ir[kn], v_ib[kn], v_ib[k]))  # inner pipe throat wall
        if bore_bm is not None:
            bmesh.ops.create_cone(
                bore_bm, cap_ends=True, cap_tris=False, segments=18,
                radius1=r_in * 0.96, radius2=r_in * 0.96, depth=0.012,
                matrix=xf_e @ Matrix.Translation((0.0, 0.0, z_bore + 0.008)),
            )

    # Mid-segment bolted flanges & elbow reinforcement collars
    for i in range(len(pts) - 1):
        p0, p1 = pts[i], pts[i + 1]
        dv = p1 - p0
        if dv.length < 0.22:
            continue
        mid = (p0 + p1) * 0.5
        add_bolted_flange(mid, dv, radius * 1.44, 0.095, n_bolts=6)
        # Elbow collar cuff at interior bends
        if i > 0:
            prev_dv = pts[i] - pts[i - 1]
            if prev_dv.length > 0.1 and prev_dv.normalized().dot(dv.normalized()) < 0.85:
                add_bolted_flange(p0 + dv.normalized() * min(0.18, dv.length * 0.30), dv, radius * 1.32, 0.065, n_bolts=6)

    # Proper endpoints: either hollow beveled open pipe rims OR wall-entry mounting escutcheon flanges!
    for end_pt, adj_pt in ((pts[0], pts[1]), (pts[-1], pts[-2])):
        out_dir = end_pt - adj_pt
        if out_dir.length < 1e-4:
            continue
        if open_ends:
            add_hollow_open_end(end_pt, out_dir)
        else:
            # Wall/floor entry escutcheon collar tucked slightly back along the pipe before wall entry
            collar_pt = end_pt - out_dir.normalized() * min(0.14, out_dir.length * 0.35)
            add_bolted_flange(collar_pt, out_dir, radius * 1.56, 0.085, n_bolts=6)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(fl_mesh)
    bm.free()
    fl_obj = bpy.data.objects.new(name + "_Flanges", fl_mesh)
    link_obj(fl_obj, col)
    assign_mat(fl_obj, mat)

    if bore_bm is not None and len(bore_bm.verts) > 0:
        bmesh.ops.recalc_face_normals(bore_bm, faces=bore_bm.faces)
        bore_m = bpy.data.meshes.new(name + "_Bore_Mesh")
        bore_bm.to_mesh(bore_m)
        bore_bm.free()
        bore_obj = bpy.data.objects.new(name + "_Bore", bore_m)
        link_obj(bore_obj, col)
        assign_mat(bore_obj, dark_mat or mat)
    elif bore_bm is not None:
        bore_bm.free()


def build_broken_ac_units_and_bronze_pipes(mats):
    """Places detailed broken/tilted outdoor AC units and big brown/bronze flanged hot-spring
    pipes along the rotunda shoreline walls (directly matching 11.png, 08.png & 02-door-closeup.png!)."""
    col = get_or_create_collection("05_Foliage_And_Props")
    bronze = mats["bronze_pipe"]
    mortar = mats["mortar_rubble"]
    rng = random.Random(88)

    # --- 1. Sparse Weathered Outdoor AC Condenser Units (uncluttered, strictly clear of columns, umbrella & stairs!) ---
    ac_placements = [
        # (theta_deg, radius, z, pitch, roll, yaw_extra, seed)
        (133.5, 17.26, 0.74,  0.06, -0.18, -0.14, 804),  # shaded left wing window bay
        (141.5, 17.26, 0.68, -0.05,  0.15,  0.16, 805),  # far-left shaded wing
        (48.5,  17.24, 0.66,  0.08,  0.16, -0.16, 807),  # far-right sunlit wing
    ]
    for idx, (th, rad, z, rx, ry, dyaw, sd) in enumerate(ac_placements):
        p = rot_pt(rad, th, z)
        rz = math.radians(th) - math.pi * 0.5 + dyaw
        build_broken_ac_unit(f"BrokenAC_Shore_{idx:02d}", p, (rx, ry, rz), col, mats, seed=sd)
        pad_h = max(0.24, z - 0.30)
        pad_m = _create_chipped_block_mesh(f"AC_RubbleBase_{idx:02d}", 1.12, 0.56, pad_h, rng, cuts=2, chip_amt=0.025)
        pad = bpy.data.objects.new(f"AC_RubbleBase_{idx:02d}", pad_m)
        pad.location = rot_pt(rad, th, pad_h * 0.5 - 0.02)
        pad.rotation_euler = (rng.uniform(-0.06, 0.06), rng.uniform(-0.10, 0.10), rz)
        link_obj(pad, col)
        assign_mat(pad, mortar)

    # --- 2. Big Brown / Bronze Industrial Hot-Spring Thermal Pipes hugging R=18.02m ---
    # Cleanly avoids BOTH grand entrance staircases (109°..121° & 72.5°..82°) AND NEVER pokes horizontally into
    # the hollow interior corridor! Every endpoint either feeds vertically from the concrete floor (Z=-0.08m)
    # or rises cleanly up along a wall pilaster ABOVE the 4.70m interior ceiling onto the rooftop (Z=4.95m)!
    left_near_pts = [
        tuple(rot_pt(18.02, 97.5, -0.08)),
        tuple(rot_pt(18.02, 97.5, 0.62)),
        tuple(rot_pt(18.02, 102.5, 0.62)),
        tuple(rot_pt(18.02, 107.6, 0.62)),
        tuple(rot_pt(18.02, 107.6, -0.08)),
    ]
    build_flanged_bronze_pipe_run("BronzeThermalMain_LeftNear", left_near_pts, 0.160, col, bronze, add_flanges=True)

    left_far_pts = [tuple(rot_pt(18.02, 122.4, -0.08)), tuple(rot_pt(18.02, 122.4, 0.62))]
    for k in range(9):
        th = 122.4 + (152.0 - 122.4) * (k / 8.0)
        left_far_pts.append(tuple(rot_pt(18.02, th, 0.62)))
    # Climbs vertically up the exterior wall ABOVE the 4.70m ceiling slab onto the roof (hidden from interior below!)
    left_far_pts.extend([
        tuple(rot_pt(18.02, 152.0, 4.96)),
        tuple(rot_pt(18.85, 152.0, 4.96)),
    ])
    build_flanged_bronze_pipe_run("BronzeThermalMain_LeftFar", left_far_pts, 0.165, col, bronze, add_flanges=True)

    # Vertical corner thermal riser climbs cleanly from floor all the way ABOVE the ceiling cornice onto the roof!
    riser_pts = [
        tuple(rot_pt(17.98, 100.2, -0.08)),
        tuple(rot_pt(17.98, 100.2, 4.96)),
        tuple(rot_pt(18.85, 100.2, 4.96)),
    ]
    build_flanged_bronze_pipe_run("BronzeThermalRiser_LeftCorner", riser_pts, 0.135, col, bronze, add_flanges=True)

    # Right wing shoreline bronze pipe feeds from/into the concrete shoreline floor cleanly along window bays (46°..70.8°)!
    right_pipe_pts = [
        tuple(rot_pt(18.02, 70.8, -0.08)),
        tuple(rot_pt(18.02, 70.8, 0.58)),
        tuple(rot_pt(18.02, 62.0, 0.58)),
        tuple(rot_pt(18.02, 53.0, 0.58)),
        tuple(rot_pt(18.02, 46.5, 0.58)),
        tuple(rot_pt(18.02, 46.5, -0.08)),
    ]
    build_flanged_bronze_pipe_run("BronzeThermalMain_RightWing", right_pipe_pts, 0.130, col, bronze, add_flanges=True)

    for s_i, th_s in enumerate([102.5, 126.5, 138.0, 148.0]):
        ps = rot_pt(18.02, th_s, 0.28)
        create_box(
            f"PipeSaddle_{s_i}", (0.28, 0.42, 0.48), ps, col, mortar,
            rot=(0, 0, math.radians(th_s) - math.pi * 0.5), bevel=0.01,
        )


def _create_broken_wall_segment(name, r_mid, thick, th0, th1, z_bot, z_top, col, mat, rng, breach_center=None, breach_half=4.0, rust_mat=None):
    """Builds a continuous curved weathered concrete wall segment with an organic chipped,
    non-uniform collapsed breach opening (continuous fractured contour + edge chipping +
    protruding bent rusted rebar stubs — zero sharp blocky steps!)."""
    mesh = bpy.data.meshes.new(name + "_Mesh")
    bm = bmesh.new()

    if breach_center is None:
        n_seg = max(16, int(abs(th1 - th0) / 2.0))
        add_curved_ring_box(bm, r_mid - thick * 0.5, r_mid + thick * 0.5, z_bot, z_top, th0, th1, n_seg=n_seg)
    else:
        # High-resolution continuous curved wall mesh so the breach contour is naturally curved, chipped & jagged!
        n_seg = max(48, int(abs(th1 - th0) / 0.65))
        n_z = 6
        ph1 = rng.uniform(0.0, math.tau)
        ph2 = rng.uniform(0.0, math.tau)
        # Asymmetric left/right breach widths for natural non-uniform collapse
        half_l = breach_half * rng.uniform(0.86, 1.14)
        half_r = breach_half * rng.uniform(0.86, 1.14)

        def breach_top_z(th_val):
            d = th_val - breach_center
            hw = half_l if d < 0 else half_r
            ad = abs(d)
            if ad >= hw * 1.12:
                return z_top, False
            # Smooth-yet-irregular asymmetric collapse profile with multi-octave chipped fracture waves!
            u = min(1.0, ad / max(0.5, hw))
            base_dip = z_bot + 0.38 + (z_top - z_bot - 0.38) * (u ** 1.45)
            jag = (
                0.34 * math.sin(th_val * 0.95 + ph1)
                + 0.19 * math.cos(th_val * 2.35 + ph2)
                + 0.11 * math.sin(th_val * 4.80 - ph1 * 0.6)
            ) * (1.0 - 0.55 * (u ** 2))
            z_val = max(z_bot + 0.24, min(z_top, base_dip + jag))
            return z_val, (z_val < z_top - 0.08)

        in_grid = [[None] * (n_z + 1) for _ in range(n_seg + 1)]
        out_grid = [[None] * (n_z + 1) for _ in range(n_seg + 1)]
        rebar_anchors = []

        for i in range(n_seg + 1):
            th = th0 + (th1 - th0) * (i / n_seg)
            zt_base, is_broken = breach_top_z(th)
            # Independent inner/outer chipped heights along the broken edge so the wall top isn't a flat knife edge!
            zt_in = zt_base + (rng.uniform(-0.11, 0.09) if is_broken else 0.0)
            zt_out = zt_base + (rng.uniform(-0.11, 0.09) if is_broken else 0.0)
            zt_in = max(z_bot + 0.22, min(z_top, zt_in))
            zt_out = max(z_bot + 0.22, min(z_top, zt_out))

            if is_broken and i % 4 == 0:
                rebar_anchors.append((th, (zt_in + zt_out) * 0.5))

            for iz in range(n_z + 1):
                v_frac = iz / n_z
                # Subtle organic surface chipping near the broken fracture rim!
                rim_fac = (v_frac ** 2.2) if is_broken else 0.0
                r_in_v = (r_mid - thick * 0.5) + rng.uniform(-0.025, 0.065) * rim_fac
                r_out_v = (r_mid + thick * 0.5) - rng.uniform(-0.025, 0.065) * rim_fac
                zi_in = z_bot + (zt_in - z_bot) * v_frac
                zi_out = z_bot + (zt_out - z_bot) * v_frac
                in_grid[i][iz] = bm.verts.new(rot_pt(r_in_v, th, zi_in))
                out_grid[i][iz] = bm.verts.new(rot_pt(r_out_v, th, zi_out))

        for i in range(n_seg):
            j = i + 1
            for iz in range(n_z):
                jn = iz + 1
                bm.faces.new((in_grid[i][iz], in_grid[j][iz], in_grid[j][jn], in_grid[i][jn]))
                bm.faces.new((out_grid[j][iz], out_grid[i][iz], out_grid[i][jn], out_grid[j][jn]))
            # Chipped broken top rim & flat bottom face
            bm.faces.new((in_grid[i][n_z], in_grid[j][n_z], out_grid[j][n_z], out_grid[i][n_z]))
            bm.faces.new((out_grid[i][0], out_grid[j][0], in_grid[j][0], in_grid[i][0]))
        # End caps at th0 & th1
        for iz in range(n_z):
            jn = iz + 1
            bm.faces.new((in_grid[0][iz], in_grid[0][jn], out_grid[0][jn], out_grid[0][iz]))
            bm.faces.new((out_grid[n_seg][iz], out_grid[n_seg][jn], in_grid[n_seg][jn], in_grid[n_seg][iz]))

        # Protruding bent rusted steel rebar rods jutting organically from the chipped broken wall rim!
        if rust_mat is not None:
            for r_i, (r_th, r_z) in enumerate(rebar_anchors):
                p0 = rot_pt(r_mid, r_th, r_z - 0.08)
                p1 = rot_pt(r_mid + rng.uniform(-0.08, 0.14), r_th + rng.uniform(-0.6, 0.6), r_z + rng.uniform(0.14, 0.34))
                p2 = p1 + Vector((rng.uniform(-0.18, 0.18), rng.uniform(-0.18, 0.18), rng.uniform(-0.08, 0.14)))
                create_tube_along_points(f"{name}_BreachRebar_{r_i:02d}", [tuple(p0), tuple(p1), tuple(p2)], 0.011, col, rust_mat, profile="ROUND")

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    link_obj(obj, col)
    assign_mat(obj, mat)
    return obj


def _create_shattered_glass_cluster(name, center, radius, n_shards, col, mat, rng):
    """Scatters sharp jagged polygonal translucent broken window glass shards on the floor/rubble."""
    mesh = bpy.data.meshes.new(name + "_Mesh")
    bm = bmesh.new()
    cx, cy, cz = center
    for _ in range(n_shards):
        ang = rng.uniform(0.0, math.tau)
        dist = rng.uniform(0.0, radius) ** 0.7
        sx = cx + math.cos(ang) * dist
        sy = cy + math.sin(ang) * dist
        sz = cz + rng.uniform(0.004, 0.032)
        size = rng.uniform(0.035, 0.145)
        n_v = rng.randint(3, 5)
        rot = Euler((rng.uniform(-0.22, 0.22), rng.uniform(-0.22, 0.22), rng.uniform(0.0, math.tau)), "XYZ").to_matrix().to_4x4()
        xf = Matrix.Translation((sx, sy, sz)) @ rot
        vs = []
        for k in range(n_v):
            a = (k / n_v) * math.tau + rng.uniform(-0.35, 0.35)
            r_v = size * rng.uniform(0.45, 1.0)
            vs.append(bm.verts.new(xf @ Vector((math.cos(a) * r_v, math.sin(a) * r_v, 0.0))))
        try:
            bm.faces.new(vs)
        except ValueError:
            pass

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    link_obj(obj, col)
    assign_mat(obj, mat)
    return obj


def build_rotunda_interior_and_backside(mats):
    """Creatively crafts the FULL HOLLOW RUINED INTERIOR CORRIDOR & EXTERIOR BACKSIDE
    of the circular resort rotunda (inspired by 09-inside.png + atmospheric abandoned decay):
    - Moldy cracked interior floor, shallow rainwater puddles, and sculpted dirt/plaster mounds
    - Broken cracked interior partition walls & jagged collapsed concrete ceiling craters
      with bent rusted exposed steel rebar rods letting dramatic sunlight pour inside!
    - 200+ sparkling shattered window glass shards, fallen brick/concrete rubble, fallen door & AC unit
    - Overgrown interior ferns, weeds, and cascading ivy hanging through the broken roof holes
    - Detailed ruined outer rear facade (R = 24.4m) with wall breaches, rear broken windows,
      exterior rusted boiler pipes, service stairs, discarded rubble, and encroaching wild greenery!"""
    col = get_or_create_collection("08_Interior_And_Backside")
    mold_mat = mats["interior_mold"]
    dirt_mat = mats["dirt_rubble"]
    glass_mat = mats["glass_shards"]
    rust_mat = mats["rust_steel"]
    bronze_mat = mats["bronze_pipe"]
    brick_mat = mats["brick"]
    mortar_mat = mats["mortar_rubble"]
    rng = random.Random(2026)

    R_IN = R_WALL + 0.50   # 19.10m (just inside front courtyard wall)
    R_OUT = R_WALL + 5.80  # 24.40m (outer rear exterior facade of circular resort!)

    # =========================================================================
    # 1. CURVED INTERIOR CORRIDOR FLOOR + RAINWATER PUDDLES + EXTERIOR BACK YARD APRON
    # =========================================================================
    fl_mesh = bpy.data.meshes.new("Interior_CorridorFloor_Mesh")
    bm = bmesh.new()
    # Continuous curved interior slab wrapping around Right, Center, and Left resort wings (theta = 44°..193°)
    add_curved_ring_box(bm, R_IN - 0.5, R_OUT + 0.3, -0.10, 0.16, 44.0, 193.0, n_seg=48)
    # Cracked rear exterior concrete service walkway behind the building (R = 24.4..29.5m)
    add_curved_ring_box(bm, R_OUT + 0.2, R_OUT + 5.6, -0.12, 0.08, 42.0, 196.0, n_seg=48)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(fl_mesh)
    bm.free()
    fl_obj = bpy.data.objects.new("Interior_CorridorFloor", fl_mesh)
    link_obj(fl_obj, col)
    assign_mat(fl_obj, mats["interior_floor"])

    # Thin reflective rainwater puddles pooled on the cracked interior corridor floor under ceiling leaks!
    for p_i, (th_p, rad_p, sx, sy) in enumerate([
        (115.0, 21.6, 2.8, 1.9),
        (148.0, 21.8, 3.2, 2.1),
        (60.0,  21.5, 2.6, 1.8),
        (88.0,  22.2, 2.4, 1.6),
    ]):
        pm = bpy.data.meshes.new(f"InteriorPuddle_{p_i}_Mesh")
        bmp = bmesh.new()
        bmesh.ops.create_circle(bmp, cap_ends=True, radius=1.0, segments=20)
        for v in bmp.verts:
            v.co.x *= sx * rng.uniform(0.82, 1.18)
            v.co.y *= sy * rng.uniform(0.82, 1.18)
        bmp.to_mesh(pm)
        bmp.free()
        po = bpy.data.objects.new(f"InteriorPuddle_{p_i}", pm)
        po.location = rot_pt(rad_p, th_p, 0.172)
        po.rotation_euler = (0, 0, math.radians(th_p))
        link_obj(po, col)
        assign_mat(po, mats["water"])

    # =========================================================================
    # 2. ORGANIC JAGGED COLLAPSED CEILING HOLES WITH TANGLED BENT REBAR (EXACT details-03.jpeg & 09-inside.png!)
    # =========================================================================
    # Build a continuous high-res curved concrete ceiling slab (R_IN..R_OUT, theta 44°..193°) and punch 3 organic
    # jagged elliptical craters whose rim vertices snap directly onto the irregular fracture contour (ZERO blocky steps!)
    craters = [
        # (center_th, center_r, half_th, half_r, seed_phase)
        (76.8,  21.9, 4.6, 1.95, 1.3),   # primary overhead sky hole in details-03.jpeg & 09-inside.png!
        (96.5,  21.8, 4.4, 1.95, 2.7),   # second receding sky hole bathing far lamp, door & arched niche in cool skylight!
        (151.0, 21.8, 5.2, 2.10, 4.1),   # left-wing broken ceiling crater
    ]

    def crater_sdf(th, rad):
        """Returns (min_norm_dist, best_crater_tuple, ang, jag) where min_norm_dist < 1.0 is INSIDE a hole."""
        best_d = 999.0
        best_info = None
        for cr in craters:
            c_th, c_r, h_th, h_r, ph = cr
            dth = (th - c_th) / h_th
            dr = (rad - c_r) / h_r
            ang = math.atan2(dr, dth)
            jag = (
                1.0
                + 0.20 * math.sin(ang * 5.0 + ph)
                + 0.12 * math.cos(ang * 9.0 - ph * 1.7)
                + 0.07 * math.sin(ang * 15.0 + ph * 2.3)
            )
            nd = math.hypot(dth, dr) / max(0.35, jag)
            if nd < best_d:
                best_d = nd
                best_info = (cr, ang, jag)
        return best_d, best_info

    ceil_mesh = bpy.data.meshes.new("Interior_CollapsedCeiling_Mesh")
    bmc = bmesh.new()
    n_th_c = 176
    n_r_c = 22
    th_start_c, th_end_c = 44.0, 193.0
    r_start_c, r_end_c = R_IN - 0.10, R_OUT + 0.20
    d_th_c = (th_end_c - th_start_c) / n_th_c
    d_r_c = (r_end_c - r_start_c) / n_r_c

    # Determine kept cells first
    kept = [[False] * n_r_c for _ in range(n_th_c)]
    for it in range(n_th_c):
        tm = th_start_c + (it + 0.5) * d_th_c
        for ir in range(n_r_c):
            rm = r_start_c + (ir + 0.5) * d_r_c
            nd, _ = crater_sdf(tm, rm)
            kept[it][ir] = (nd >= 1.0)

    # Create top & bottom vertex grids; snap crater-rim vertices directly onto the smooth jagged fracture edge!
    v_bot = [[None] * (n_r_c + 1) for _ in range(n_th_c + 1)]
    v_top = [[None] * (n_r_c + 1) for _ in range(n_th_c + 1)]
    for it in range(n_th_c + 1):
        th_v = th_start_c + it * d_th_c
        for ir in range(n_r_c + 1):
            r_v = r_start_c + ir * d_r_c
            # Check adjacent cells around vertex (it, ir)
            adj_kept = 0
            adj_hole = 0
            for dit in (-1, 0):
                for dir_ in (-1, 0):
                    ci, cj = it + dit, ir + dir_
                    if 0 <= ci < n_th_c and 0 <= cj < n_r_c:
                        if kept[ci][cj]:
                            adj_kept += 1
                        else:
                            adj_hole += 1
            if adj_kept == 0:
                continue
            th_use, r_use = th_v, r_v
            z_lo, z_hi = 4.48, 4.70
            if adj_hole > 0:
                # Crater boundary rim vertex: pull cleanly onto exact jagged crater outline + organic rubble thickness!
                nd, info = crater_sdf(th_v, r_v)
                if info is not None and 0.60 < nd < 1.45:
                    (c_th, c_r, h_th, h_r, _ph), ang, jag = info
                    th_use = c_th + math.cos(ang) * h_th * jag + rng.uniform(-0.10, 0.10)
                    r_use = c_r + math.sin(ang) * h_r * jag + rng.uniform(-0.05, 0.05)
                z_lo = 4.47 - rng.uniform(0.0, 0.05)
                z_hi = 4.69 - rng.uniform(0.0, 0.04)
            v_bot[it][ir] = bmc.verts.new(rot_pt(r_use, th_use, z_lo))
            v_top[it][ir] = bmc.verts.new(rot_pt(r_use, th_use, z_hi))

    # Build top/bottom slab faces + vertical fractured thickness faces strictly along open boundary edges
    for it in range(n_th_c):
        for ir in range(n_r_c):
            if not kept[it][ir]:
                continue
            b00, b10, b11, b01 = v_bot[it][ir], v_bot[it + 1][ir], v_bot[it + 1][ir + 1], v_bot[it][ir + 1]
            t00, t10, t11, t01 = v_top[it][ir], v_top[it + 1][ir], v_top[it + 1][ir + 1], v_top[it][ir + 1]
            try:
                bmc.faces.new((t00, t10, t11, t01))
                bmc.faces.new((b00, b01, b11, b10))
            except ValueError:
                pass
            # Side walls only where neighbor cell is empty (outer perimeter or jagged crater edge!)
            if it == 0 or not kept[it - 1][ir]:
                try: bmc.faces.new((b00, t00, t01, b01))
                except ValueError: pass
            if it == n_th_c - 1 or not kept[it + 1][ir]:
                try: bmc.faces.new((b10, b11, t11, t10))
                except ValueError: pass
            if ir == 0 or not kept[it][ir - 1]:
                try: bmc.faces.new((b00, b10, t10, t00))
                except ValueError: pass
            if ir == n_r_c - 1 or not kept[it][ir + 1]:
                try: bmc.faces.new((b01, t01, t11, b11))
                except ValueError: pass

    bmesh.ops.recalc_face_normals(bmc, faces=bmc.faces)
    bmc.to_mesh(ceil_mesh)
    bmc.free()
    ceil_obj = bpy.data.objects.new("Interior_CollapsedCeiling", ceil_mesh)
    link_obj(ceil_obj, col)
    assign_mat(ceil_obj, mold_mat)

    # Dense thin gnarled bent rusted steel rebar rods & exposed wire mesh jutting cleanly into every sky crater (details-03.jpeg!)
    for cr_i, (c_th, c_r, h_th, h_r, ph) in enumerate(craters):
        n_bars = 26
        for bk in range(n_bars):
            ang = (bk / n_bars) * math.tau + rng.uniform(-0.10, 0.10)
            jag = (
                1.0
                + 0.20 * math.sin(ang * 5.0 + ph)
                + 0.12 * math.cos(ang * 9.0 - ph * 1.7)
                + 0.07 * math.sin(ang * 15.0 + ph * 2.3)
            )
            th0 = c_th + math.cos(ang) * h_th * jag * 1.05
            r0 = c_r + math.sin(ang) * h_r * jag * 1.05
            reach = rng.uniform(0.28, 0.68)
            th1 = c_th + math.cos(ang) * h_th * jag * (1.0 - reach * 0.55) + rng.uniform(-0.35, 0.35)
            r1 = c_r + math.sin(ang) * h_r * jag * (1.0 - reach * 0.55) + rng.uniform(-0.15, 0.15)
            th2 = c_th + math.cos(ang) * h_th * jag * (1.0 - reach) + rng.uniform(-0.6, 0.6)
            r2 = c_r + math.sin(ang) * h_r * jag * (1.0 - reach) + rng.uniform(-0.24, 0.24)
            p0 = rot_pt(r0, th0, 4.58)
            p1 = rot_pt(r1, th1, 4.52 - rng.uniform(0.03, 0.18))
            p2 = rot_pt(r2, th2, 4.34 - rng.uniform(0.08, 0.45))
            create_tube_along_points(
                f"CeilingRebar_{cr_i}_{bk:02d}",
                [tuple(p0), tuple(p1), tuple(p2)],
                rng.uniform(0.010, 0.016), col, rust_mat, profile="ROUND",
            )

    # =========================================================================
    # 2b. DETAILS-03.JPEG & 09-INSIDE.PNG ARCHITECTURAL DETAILS:
    #     - 'different paint' darker painted lower dado wainscoting (Z=0.16..0.90m)
    #     - 'wall (emboss)' proud embossed interior window arch surrounds, stepped reveals & bold windowsills
    #     - 'a lamp' vintage Showa corridor ceiling light fixtures mounted on intact ceiling beyond crater
    #     - 'door' far-end dark recessed corridor door & adjacent narrow arched alcove niche!
    # =========================================================================
    dado_mat = mats["interior_dado"]
    dado_mesh = bpy.data.meshes.new("Interior_GalleryDadoAndSills_Mesh")
    bmdo = bmesh.new()
    # Continuous dark concrete wainscoting ('different paint') along inner wall (skipping open grand doorways!) & outer wall!
    for d_a, d_b, r_d in [
        (44.0,  72.5,  R_IN),
        (82.0,  97.0,  R_IN + 0.85),
        (97.0,  109.0, R_IN),
        (121.0, 193.0, R_IN),
    ]:
        add_curved_ring_box(bmdo, r_d - 0.04, r_d + 0.16, 0.16, 0.90, d_a, d_b, max(6, int((d_b - d_a) / 3.0)))
    add_curved_ring_box(bmdo, R_OUT - 0.30, R_OUT - 0.14, 0.16, 0.92, 44.0, 193.0, n_seg=44)
    bmesh.ops.recalc_face_normals(bmdo, faces=bmdo.faces)
    bmdo.to_mesh(dado_mesh)
    bmdo.free()
    dado_obj = bpy.data.objects.new("Interior_GalleryDado", dado_mesh)
    link_obj(dado_obj, col)
    assign_mat(dado_obj, dado_mat)

    # 'wall (emboss)': Bold continuous embossed interior concrete windowsill belt course + stepped embossed interior
    # plaster reveals & curved arch moldings framing the gallery windows facing the courtyard (details-03.jpeg!)
    emboss_mesh = bpy.data.meshes.new("Interior_WallEmbossAndSills_Mesh")
    bmsw = bmesh.new()
    # Prominent continuous embossed horizontal windowsill ledge & lower trim band (Z = 0.86..1.02m, projecting 0.30m!)
    add_curved_ring_box(bmsw, R_IN - 0.02, R_IN + 0.32, 0.88, 1.00, 44.0, 72.5, n_seg=18)
    add_curved_ring_box(bmsw, R_IN - 0.02, R_IN + 0.24, 0.80, 0.88, 44.0, 72.5, n_seg=18)
    add_curved_ring_box(bmsw, R_IN + 0.78, R_IN + 1.12, 0.88, 1.00, 82.0, 97.0, n_seg=8)
    add_curved_ring_box(bmsw, R_IN - 0.02, R_IN + 0.32, 0.88, 1.00, 97.0, 109.0, n_seg=6)
    add_curved_ring_box(bmsw, R_IN - 0.02, R_IN + 0.32, 0.88, 1.00, 121.0, 193.0, n_seg=24)
    # Embossed interior ceiling cornice & window-head entablature band along inner gallery wall!
    add_curved_ring_box(bmsw, R_IN - 0.02, R_IN + 0.30, 4.18, 4.50, 44.0, 193.0, n_seg=44)
    # Embossed proud interior arch surrounds & vertical pilaster trim moldings framing the sunlit gallery bays!
    for th_e, r_e_off, ew, ez_bot, ez_spr, erz in [
        (67.75, 0.26, 1.15, 0.96, 3.05, 0.56),   # embossed interior surround on curved window bay!
        (77.25, 0.26, 2.65, 0.16, 2.65, 0.96),   # embossed interior arch surround on grand mahogany doorway!
        (89.50, 0.98, 1.72, 0.90, 3.12, 0.62),   # embossed interior surround on centered recessed arched window!
    ]:
        xf_e = rot_frame_matrix(R_IN + r_e_off, th_e, 0.0)
        # Embossed projecting interior arch molding band
        add_exact_semicircular_arch_band(
            bmsw, 0.0, 0.18, ez_spr,
            ew * 0.5, ew * 0.5 + 0.18, erz, erz + 0.18,
            depth_y=0.22, n_seg=14, xform=xf_e,
        )
        # Embossed vertical stepped reveal trim jambs flanking the opening
        jh = ez_spr - ez_bot
        for sx in (-1.0, 1.0):
            bmesh.ops.create_cube(
                bmsw, size=1.0,
                matrix=xf_e @ Matrix.Translation((sx * (ew * 0.5 + 0.09), 0.18, ez_bot + jh * 0.5))
                @ Matrix.Diagonal((0.18, 0.22, jh, 1.0)),
            )
    bmesh.ops.recalc_face_normals(bmsw, faces=bmsw.faces)
    bmsw.to_mesh(emboss_mesh)
    bmsw.free()
    emboss_obj = bpy.data.objects.new("Interior_WallEmbossAndSills", emboss_mesh)
    link_obj(emboss_obj, col)
    assign_mat(emboss_obj, mold_mat)

    # Heavy interior concrete square gallery columns & dark dado plinth blocks flanking every bay (09-inside.png!)
    for c_i, th_c in enumerate([53.5, 63.0, 72.5, 82.0, 97.0, 109.0, 121.0, 133.0, 145.0]):
        xf_c = rot_frame_matrix(R_IN + 0.36, th_c, 0.0)
        create_box(f"InteriorCol_Shaft_{c_i}", (0.76, 0.68, 3.55), xf_c @ Vector((0, 0, 2.70)), col, mold_mat, rot=(0, 0, math.radians(th_c) - math.pi * 0.5), bevel=0.015)
        create_box(f"InteriorCol_Base_{c_i}",  (0.84, 0.76, 0.82), xf_c @ Vector((0, 0, 0.56)), col, dado_mat, rot=(0, 0, math.radians(th_c) - math.pi * 0.5), bevel=0.012)
        # Opposite outer-wall round corridor support columns (09-inside.png & details-03.jpeg right side!)
        xf_o = rot_frame_matrix(R_OUT - 0.65, th_c, 0.0)
        bpy.ops.mesh.primitive_cylinder_add(vertices=18, radius=0.32, depth=4.35, location=xf_o @ Vector((0, 0, 2.32)))
        ocol = bpy.context.active_object
        ocol.name = f"InteriorOuterCol_{c_i}"
        bpy.ops.object.shade_smooth()
        link_obj(ocol, col)
        assign_mat(ocol, mold_mat)

    # 'a lamp' (details-03.jpeg!): Weathered vintage Showa corridor ceiling light fixtures mounted on the intact ceiling!
    for lp_i, (th_lp, rad_lp, tilt_lp) in enumerate([
        (86.2, 21.7, (0.06, -0.08, 0.0)),   # clearly visible right past the first broken ceiling hole!
        (101.5, 21.6, (-0.18, 0.24, 0.2)),  # hanging slightly askew further down the gallery!
        (68.5, 21.8, (0.0, 0.0, 0.0)),      # foreground corridor ceiling lamp
    ]):
        p_lp = rot_pt(rad_lp, th_lp, 4.44)
        rz_lp = math.radians(th_lp) - math.pi * 0.5
        create_box(f"InteriorLamp_Housing_{lp_i}", (0.88, 0.28, 0.08), p_lp, col, rust_mat, rot=(tilt_lp[0], tilt_lp[1], rz_lp + tilt_lp[2]), bevel=0.006)
        create_box(f"InteriorLamp_Diffuser_{lp_i}", (0.80, 0.22, 0.07), rot_pt(rad_lp, th_lp, 4.37), col, mats["conservatory_glass"], rot=(tilt_lp[0], tilt_lp[1], rz_lp + tilt_lp[2]), bevel=0.012)

    # Dark slatted floor-mounted indoor HVAC/ventilation unit in lower-left foreground of 09-inside.png!
    build_broken_ac_unit("Interior_ForegroundVentUnit", rot_pt(R_IN + 0.52, 66.5, 0.50), (0.0, 0.0, math.radians(66.5) + math.pi * 0.5), col, mats, seed=965)

    # =========================================================================
    # 3. CRACKED & BROKEN TRANSVERSE INTERIOR PARTITION WALLS + FAR-END 'door' & ARCH NICHE (details-03.jpeg!)
    # =========================================================================
    for p_i, th_w in enumerate([48.0, 104.0, 127.0, 141.0, 165.0]):
        xf = rot_frame_matrix(R_IN + 2.6, th_w, 0.0)
        if abs(th_w - 104.0) < 0.5:
            # Far-end gallery wall directly facing Cam_Interior_Hall (EXACT 'door' + adjacent narrow arched alcove in details-03.jpeg!)
            for s_tag, ly, sy, sh, zc in [
                ("LeftPier",   -2.05, 1.35, 4.45, 2.225),
                ("MidPier",     0.45, 0.78, 4.45, 2.225),
                ("RightPier",   2.28, 0.90, 4.45, 2.225),
                ("DoorHeader", -0.65, 1.55, 1.90, 3.500),
                ("NicheHeader", 1.35, 1.15, 2.15, 3.400),
            ]:
                pm = _create_chipped_block_mesh(f"InteriorEndWall_{s_tag}", 0.30, sy, sh, rng, cuts=2, chip_amt=0.015)
                po = bpy.data.objects.new(f"InteriorEndWall_{s_tag}", pm)
                po.matrix_world = xf @ Matrix.Translation((0.0, ly, zc))
                link_obj(po, col)
                assign_mat(po, mold_mat)
            # Solid thick paneled corridor 'door' + full-depth jamb casing sealing tightly into LeftPier (-1.375)
            # & MidPier (+0.060) & DoorHeader (Z=2.55) with ZERO side or depth gaps (details-03.jpeg!)
            rz_ed = math.radians(th_w) - math.pi * 0.5
            # Full-depth jamb casings (0.38m thick spanning wall front-to-back, overlapping cleanly into piers!)
            create_box("Interior_EndDoorFrameL", (0.38, 0.16, 2.48), xf @ Vector((0.0, -1.32, 1.38)), col, mold_mat, rot=(0, 0, rz_ed), bevel=0.008)
            create_box("Interior_EndDoorFrameR", (0.38, 0.16, 2.48), xf @ Vector((0.0,  0.00, 1.38)), col, mold_mat, rot=(0, 0, rz_ed), bevel=0.008)
            create_box("Interior_EndDoorFrameT", (0.40, 1.50, 0.16), xf @ Vector((0.0, -0.66, 2.57)), col, mold_mat, rot=(0, 0, rz_ed), bevel=0.008)
            create_box("Interior_EndDoorSill",   (0.38, 1.44, 0.06), xf @ Vector((0.0, -0.66, 0.18)), col, dado_mat, rot=(0, 0, rz_ed), bevel=0.004)
            # Solid heavy 3D paneled wooden door leaf (0.11m thick, 1.24m wide, zero gap against jambs!)
            ed_mesh = bpy.data.meshes.new("Interior_EndCorridorDoor_Mesh")
            bmed = bmesh.new()
            # Main solid recessed core slab (1.26m wide x 2.38m tall x 0.075m thick)
            bmesh.ops.create_cube(bmed, size=1.0, matrix=Matrix.Translation((0.02, -0.66, 1.36)) @ Matrix.Diagonal((0.075, 1.26, 2.38, 1.0)))
            # Thick 0.115m outer stiles + top/lock/bottom rails giving genuine deep paneled door relief!
            for ly_s in (-1.21, -0.11):
                bmesh.ops.create_cube(bmed, size=1.0, matrix=Matrix.Translation((0.02, ly_s, 1.36)) @ Matrix.Diagonal((0.115, 0.14, 2.38, 1.0)))
            for lz_r, rh_r in [(0.29, 0.22), (1.16, 0.18), (2.46, 0.18)]:
                bmesh.ops.create_cube(bmed, size=1.0, matrix=Matrix.Translation((0.02, -0.66, lz_r)) @ Matrix.Diagonal((0.115, 1.24, rh_r, 1.0)))
            # Center muntin bar separating upper & lower twin recessed panels
            bmesh.ops.create_cube(bmed, size=1.0, matrix=Matrix.Translation((0.02, -0.66, 1.36)) @ Matrix.Diagonal((0.105, 0.10, 2.15, 1.0)))
            bmesh.ops.recalc_face_normals(bmed, faces=bmed.faces)
            bmed.to_mesh(ed_mesh)
            bmed.free()
            ed_obj = bpy.data.objects.new("Interior_EndCorridorDoor", ed_mesh)
            ed_obj.matrix_world = xf
            link_obj(ed_obj, col)
            assign_mat(ed_obj, dado_mat)
            # Brass escutcheon plate & knob on the corridor-facing front of the thick door leaf
            create_box("Interior_EndDoorPlate", (0.02, 0.055, 0.19), xf @ Vector((-0.042, -0.16, 1.15)), col, mats["brass"], rot=(0, 0, rz_ed), bevel=0.004)
            create_box("Interior_EndDoorKnob",  (0.07, 0.055, 0.055), xf @ Vector((-0.072, -0.16, 1.18)), col, mats["brass"], rot=(0, 0, rz_ed), bevel=0.008)
            # Adjacent narrow tall arched wall niche with solid spandrels & proud molded arch surround (details-03.jpeg!)
            niche_m = bpy.data.meshes.new("Interior_EndArchNiche_Mesh")
            bmn = bmesh.new()
            xf_n = xf @ Matrix.Translation((0.0, 1.35, 0.0)) @ Matrix.Rotation(math.pi * 0.5, 4, "Z")
            # Solid curved arch wall-fill connecting circular intrados (rx=0.42, rz=0.58) cleanly to rectangular opening corners!
            n_arc = 14
            rx_in, rz_in = 0.40, 0.56
            z_spr_n, z_top_n = 1.76, 2.42
            x_outer_n = 0.54
            for k in range(n_arc):
                a0 = math.pi * (k / n_arc)
                a1 = math.pi * ((k + 1) / n_arc)
                x0, z0 = math.cos(a0) * rx_in, z_spr_n + math.sin(a0) * rz_in
                x1, z1 = math.cos(a1) * rx_in, z_spr_n + math.sin(a1) * rz_in
                xo0 = x_outer_n if math.cos(a0) >= 0.0 else -x_outer_n
                xo1 = x_outer_n if math.cos(a1) >= 0.0 else -x_outer_n
                # Spandrel quad extruded across wall thickness (y in [-0.15, +0.15])
                vf0 = bmn.verts.new(xf_n @ Vector((x0, -0.15, z0)))
                vf1 = bmn.verts.new(xf_n @ Vector((x1, -0.15, z1)))
                vf2 = bmn.verts.new(xf_n @ Vector((xo1, -0.15, z_top_n)))
                vf3 = bmn.verts.new(xf_n @ Vector((xo0, -0.15, z_top_n)))
                vb0 = bmn.verts.new(xf_n @ Vector((x0,  0.15, z0)))
                vb1 = bmn.verts.new(xf_n @ Vector((x1,  0.15, z1)))
                vb2 = bmn.verts.new(xf_n @ Vector((xo1,  0.15, z_top_n)))
                vb3 = bmn.verts.new(xf_n @ Vector((xo0,  0.15, z_top_n)))
                try:
                    bmn.faces.new((vf0, vf1, vf2, vf3))
                    bmn.faces.new((vb0, vb3, vb2, vb1))
                    bmn.faces.new((vf0, vb0, vb1, vf1))
                except ValueError:
                    pass
            # Proud raised arch molding on the FRONT face (+Y in xf_n = -X facing Cam_Interior_Hall!)
            add_exact_semicircular_arch_band(bmn, 0.0, 0.16, z_spr_n, rx_in, rx_in + 0.11, rz_in, rz_in + 0.11, 0.12, n_seg=14, xform=xf_n)
            bmesh.ops.recalc_face_normals(bmn, faces=bmn.faces)
            bmn.to_mesh(niche_m)
            bmn.free()
            n_obj = bpy.data.objects.new("Interior_EndArchNiche", niche_m)
            link_obj(n_obj, col)
            assign_mat(n_obj, mold_mat)
            create_box("Interior_EndArchBacking", (0.06, 0.88, 2.25), xf @ Vector((0.14, 1.35, 1.28)), col, dado_mat, rot=(0, 0, math.radians(th_w) - math.pi * 0.5), bevel=0)
            continue

        for s_tag, ly, sy, sh in [
            ("In",  -1.85, 1.55, 4.45),
            ("Out",  1.65, 2.05, 4.45),
            ("Top",  0.00, 1.95, 1.15),
        ]:
            sz_pos = 4.45 - sh * 0.5 if s_tag == "Top" else sh * 0.5
            pm = _create_chipped_block_mesh(f"InteriorPart_{p_i}_{s_tag}", 0.28, sy, sh, rng, cuts=2, chip_amt=0.025)
            po = bpy.data.objects.new(f"InteriorPart_{p_i}_{s_tag}", pm)
            po.matrix_world = xf @ Matrix.Translation((0.0, ly, sz_pos))
            link_obj(po, col)
            assign_mat(po, mold_mat)

    # =========================================================================
    # 4. CURVED OUTER BACK EXTERIOR WALL (R = 24.4m) WITH COLLAPSED BREACHES & REAR WINDOWS!
    # =========================================================================
    # Built in curved sections: keep BackWall_LeftArc1 (98°..138°) SOLID behind LeftRotunda_GrandDoors_1
    # so looking through the half-open double doors reveals a deep dark shadowed interior room (NO sky behind door!)
    _create_broken_wall_segment("BackWall_RightArc",  R_OUT, 0.42, 44.0,  82.0, 0.0, 4.70, col, mold_mat, rng, breach_center=61.0, breach_half=5.5, rust_mat=rust_mat)
    _create_broken_wall_segment("BackWall_CenterArc", R_OUT, 0.42, 82.0,  98.0, 0.0, 4.70, col, mold_mat, rng, breach_center=None)
    _create_broken_wall_segment("BackWall_LeftArc1",  R_OUT, 0.42, 98.0, 138.0, 0.0, 4.70, col, mold_mat, rng, breach_center=None)
    _create_broken_wall_segment("BackWall_LeftArc2",  R_OUT, 0.42, 138.0, 193.0, 0.0, 4.70, col, mold_mat, rng, breach_center=153.0, breach_half=6.0, rust_mat=rust_mat)

    # Exterior rear structural buttress pilasters & broken rear steel window frames along R = 24.4m
    for b_i, th_b in enumerate(range(48, 190, 12)):
        xf_b = rot_frame_matrix(R_OUT + 0.18, float(th_b), 0.0)
        b_box = create_box(
            f"BackWall_Buttress_{b_i}", (0.55, 0.55, 4.72),
            rot_pt(R_OUT + 0.20, float(th_b), 2.36), col, mats["left_building"],
            rot=(0, 0, math.radians(th_b) - math.pi * 0.5), bevel=0.015,
        )
        # Broken rear steel multi-pane window frame with recessed dark interior void & clean broken glass!
        # Positioned at Z = 2.58m (cleanly above Z=1.45m boiler pipe!) and proud of BackWall outer face (R_OUT + 0.21m)
        # so missing panes reveal a genuine dark interior cavity instead of solid concrete wall!
        if th_b not in (60, 108, 120, 156):
            th_w = float(th_b) + 6.0
            win_z = 2.58
            xf_w = rot_frame_matrix(R_OUT + 0.28, th_w, win_z)
            wm = bpy.data.meshes.new(f"BackWin_{b_i}_Mesh")
            bmw = bmesh.new()
            # Outer steel window surround + projecting sill + 3x3 mullions
            bmesh.ops.create_cube(bmw, size=1.0, matrix=xf_w @ Matrix.Translation((-1.08, 0, 0)) @ Matrix.Diagonal((0.10, 0.16, 1.80, 1.0)))
            bmesh.ops.create_cube(bmw, size=1.0, matrix=xf_w @ Matrix.Translation(( 1.08, 0, 0)) @ Matrix.Diagonal((0.10, 0.16, 1.80, 1.0)))
            bmesh.ops.create_cube(bmw, size=1.0, matrix=xf_w @ Matrix.Translation((0, 0.03, -0.88)) @ Matrix.Diagonal((2.28, 0.22, 0.10, 1.0)))
            bmesh.ops.create_cube(bmw, size=1.0, matrix=xf_w @ Matrix.Translation((0, 0,  0.88)) @ Matrix.Diagonal((2.24, 0.18, 0.10, 1.0)))
            for mx in (-0.36, 0.36):
                bmesh.ops.create_cube(bmw, size=1.0, matrix=xf_w @ Matrix.Translation((mx, 0.01, 0)) @ Matrix.Diagonal((0.045, 0.08, 1.72, 1.0)))
            for mz in (-0.28, 0.28):
                bmesh.ops.create_cube(bmw, size=1.0, matrix=xf_w @ Matrix.Translation((0, 0.01, mz)) @ Matrix.Diagonal((2.10, 0.08, 0.045, 1.0)))
            bmesh.ops.recalc_face_normals(bmw, faces=bmw.faces)
            bmw.to_mesh(wm)
            bmw.free()
            w_obj = bpy.data.objects.new(f"BackWin_{b_i}", wm)
            link_obj(w_obj, col)
            assign_mat(w_obj, mats["window_mullion"])

            # Dark recessed window opening backing seated cleanly IN FRONT of BackWall outer face (R_OUT + 0.21m -> R_OUT + 0.235m)
            create_box(f"BackWinVoid_{b_i}", (2.08, 0.04, 1.68), rot_pt(R_OUT + 0.235, th_w, win_z), col, mats["dark_interior"], rot=(0, 0, math.radians(th_w) - math.pi * 0.5), bevel=0)

            # Randomized per-pane intact, missing & jagged broken semi-transparent sky-reflecting glass across the 3x3 grid!
            gm = bpy.data.meshes.new(f"BackWinBrokenGlass_{b_i}_Mesh")
            bmg = bmesh.new()
            bx_ed = [-1.02, -0.36, 0.36, 1.02]
            bz_ed = [-0.82, -0.28, 0.28, 0.82]
            for ci in range(3):
                for ri in range(3):
                    xa, xb = bx_ed[ci], bx_ed[ci + 1]
                    za, zb = bz_ed[ri], bz_ed[ri + 1]
                    dx, dz = xb - xa, zb - za
                    rp = rng.random()
                    if rp < 0.42:
                        continue  # blown-out missing pane revealing dark interior void!
                    elif rp < 0.72:
                        # Random jagged broken remnant (corner or bottom teeth)
                        if rng.random() < 0.5:
                            pts_b = [(xa, za), (xb, za), (xb, za + dz * rng.uniform(0.12, 0.38)), (xa + dx * rng.uniform(0.32, 0.68), za + dz * rng.uniform(0.08, 0.48)), (xa, za + dz * rng.uniform(0.14, 0.42))]
                        else:
                            c_pick = rng.randint(0, 3)
                            rx, rz = rng.uniform(0.35, 0.82), rng.uniform(0.35, 0.82)
                            if c_pick == 0:
                                pts_b = [(xa, za), (xa + dx * rx, za), (xa + dx * rx * 0.45, za + dz * rz * 0.52), (xa, za + dz * rz)]
                            elif c_pick == 1:
                                pts_b = [(xb, za), (xb, za + dz * rz), (xb - dx * rx * 0.48, za + dz * rz * 0.48), (xb - dx * rx, za)]
                            elif c_pick == 2:
                                pts_b = [(xa, zb), (xa, zb - dz * rz), (xa + dx * rx * 0.50, zb - dz * rz * 0.45), (xa + dx * rx, zb)]
                            else:
                                pts_b = [(xb, zb), (xb - dx * rx, zb), (xb - dx * rx * 0.46, zb - dz * rz * 0.50), (xb, zb - dz * rz)]
                        try:
                            bmg.faces.new([bmg.verts.new(xf_w @ Vector((px, 0.015, pz))) for px, pz in pts_b])
                        except ValueError:
                            pass
                    else:
                        bmg.faces.new([bmg.verts.new(xf_w @ Vector((px, 0.015, pz))) for px, pz in [(xa, za), (xb, za), (xb, zb), (xa, zb)]])
            bmg.to_mesh(gm)
            bmg.free()
            g_o = bpy.data.objects.new(f"BackWinBrokenGlass_{b_i}", gm)
            link_obj(g_o, col)
            assign_mat(g_o, mats["conservatory_glass"])

    # Heavy Exterior Rear Brown/Bronze Boiler Manifold Pipe hugging R = R_OUT + 0.34m (strictly CLEAR of rear stairs!)
    # BOTH endpoints curve cleanly 90° downward into poured concrete underground valve/conduit blocks (zero floating ends!)
    conc_mat = mats["concrete_sill"]
    r_pipe_rear = R_OUT + 0.34
    rear_pipe_pts = [
        tuple(rot_pt(r_pipe_rear, 46.0, -0.10)),
        tuple(rot_pt(r_pipe_rear, 46.0, 1.18)),
        tuple(rot_pt(r_pipe_rear, 46.6, 1.45)),
    ]
    for k in range(1, 20):
        th_p = 46.6 + (174.4 - 46.6) * (k / 20.0)
        rear_pipe_pts.append(tuple(rot_pt(r_pipe_rear, th_p, 1.45)))
    rear_pipe_pts.extend([
        tuple(rot_pt(r_pipe_rear, 174.4, 1.45)),
        tuple(rot_pt(r_pipe_rear, 175.0, 1.18)),
        tuple(rot_pt(r_pipe_rear, 175.0, -0.10)),
    ])
    build_flanged_bronze_pipe_run("BronzeBoilerMain_BackExterior", rear_pipe_pts, 0.165, col, bronze_mat, add_flanges=True)
    # Concrete underground conduit/valve footing blocks anchoring BOTH ground-entering endpoints + steel wall pipe-hangers!
    for ep_tag, ep_th in [("RightEnd", 46.0), ("LeftEnd", 175.0)]:
        create_box(
            f"BronzeBoilerMain_GroundBox_{ep_tag}", (0.72, 0.68, 0.38),
            rot_pt(r_pipe_rear, ep_th, 0.14), col, conc_mat,
            rot=(0, 0, math.radians(ep_th) - math.pi * 0.5), bevel=0.015,
        )
    for br_i, br_th in enumerate([52.0, 68.0, 86.0, 104.0, 120.0, 138.0, 158.0, 170.0]):
        xf_br = rot_frame_matrix(R_OUT + 0.24, br_th, 1.45)
        create_box(f"BronzeBoilerMain_WallBracket_{br_i}", (0.12, 0.44, 0.10), xf_br @ Vector((0.0, 0.0, -0.20)), col, rust_mat, rot=(0, 0, math.radians(br_th) - math.pi * 0.5), bevel=0.004)
        create_box(f"BronzeBoilerMain_WallStrut_{br_i}",   (0.10, 0.36, 0.08), xf_br @ Vector((0.0, -0.02, -0.34)), col, rust_mat, rot=(math.radians(-38.0), 0, math.radians(br_th) - math.pi * 0.5), bevel=0.004)

    # Twin Geothermal Hot-Spring Boiler Exhaust / Steam Flue Stacks (mechanically complete!):
    # Each vertical stack rises from a concrete-and-steel boiler flue chamber plinth flush against the rear wall,
    # receives a horizontal boiler-room breeching duct from the building AND a flanged tee-branch from the main
    # horizontal boiler manifold, is braced to the wall with heavy steel stay collars, and is crowned with a
    # conical weathered steel chimney rain-cap hood!
    for s_tag, th_sk, h_sk, brace_zs in [
        ("Left",        126.0, 9.5, (2.95, 4.45, 7.15)),
        ("RightSunlit",  72.0, 6.8, (2.85, 4.42)),
    ]:
        r_sk = R_OUT + 0.78
        rz_sk = math.radians(th_sk) - math.pi * 0.5
        # 1. Concrete & steel boiler flue manifold plinth base at ground level (Z = 0.0..1.72m)
        create_box(
            f"BoilerStack_ConcreteBase_{s_tag}", (1.18, 1.15, 0.92),
            rot_pt(R_OUT + 0.58, th_sk, 0.44), col, conc_mat, rot=(0, 0, rz_sk), bevel=0.015,
        )
        create_box(
            f"BoilerStack_FlueChamber_{s_tag}", (0.92, 0.92, 0.86),
            rot_pt(r_sk - 0.10, th_sk, 1.28), col, rust_mat, rot=(0, 0, rz_sk), bevel=0.012,
        )
        # 2. Horizontal boiler-room breeching flue duct connecting the building's interior boiler wall into the stack!
        build_flanged_bronze_pipe_run(
            f"BoilerStack_WallBreeching_{s_tag}",
            [tuple(rot_pt(R_OUT - 0.05, th_sk, 1.32)), tuple(rot_pt(r_sk, th_sk, 1.32))],
            0.20, col, bronze_mat, add_flanges=True,
        )
        # 3. Flanged tee-branch connecting the horizontal rear boiler manifold (r_pipe_rear, Z=1.45) directly into the stack!
        build_flanged_bronze_pipe_run(
            f"BoilerStack_ManifoldTee_{s_tag}",
            [tuple(rot_pt(r_pipe_rear, th_sk + 1.8, 1.45)), tuple(rot_pt(r_sk, th_sk, 1.45))],
            0.135, col, bronze_mat, add_flanges=True,
        )
        # 4. Main vertical flanged bronze exhaust stack rising from the flue chamber up to h_sk!
        stack_pts = [
            tuple(rot_pt(r_sk, th_sk, 1.55)),
            tuple(rot_pt(r_sk, th_sk, h_sk - 0.75)),
            tuple(rot_pt(r_sk, th_sk, h_sk)),
        ]
        build_flanged_bronze_pipe_run(f"BronzeBoilerStack_{s_tag}", stack_pts, 0.22, col, bronze_mat, add_flanges=True, open_ends=True, dark_mat=mats["dark_interior"])
        # 5. Heavy steel wall-stay brace collars strapping the tall stack securely to the rear wall!
        for b_i, bz in enumerate(brace_zs):
            r_anchor = 25.08 if (s_tag == "Left" and bz > 4.9) else (R_OUT + 0.18)
            if r_sk > r_anchor + 0.08:
                create_box(
                    f"BoilerStack_WallBrace_{s_tag}_{b_i}", (0.56, max(0.28, r_sk - r_anchor + 0.22), 0.10),
                    rot_pt((r_anchor + r_sk) * 0.5, th_sk, bz), col, rust_mat, rot=(0, 0, rz_sk), bevel=0.005,
                )
        # 6. Classic conical weathered metal chimney rain-cap hood mounted on 3 support struts!
        p_cap = rot_pt(r_sk, th_sk, h_sk + 0.24)
        bpy.ops.mesh.primitive_cone_add(vertices=20, radius1=0.38, radius2=0.04, depth=0.22, location=p_cap)
        cap_o = bpy.context.active_object
        cap_o.name = f"BoilerStack_RainCap_{s_tag}"
        bpy.ops.object.shade_smooth()
        link_obj(cap_o, col)
        assign_mat(cap_o, rust_mat)
        for st_i in range(3):
            sa = math.radians(st_i * 120.0)
            p_s0 = rot_pt(r_sk, th_sk, h_sk - 0.02) + Vector((math.cos(sa) * 0.21, math.sin(sa) * 0.21, 0.0))
            p_s1 = rot_pt(r_sk, th_sk, h_sk + 0.16) + Vector((math.cos(sa) * 0.24, math.sin(sa) * 0.24, 0.0))
            create_tube_along_points(f"BoilerStack_CapStrut_{s_tag}_{st_i}", [tuple(p_s0), tuple(p_s1)], 0.016, col, rust_mat, profile="ROUND")

    # Rusted Exterior Service Staircases strictly CLEAR of the rear boiler manifold pipe (r_pipe_rear = 24.74m):
    # 1) BackStairs_RightSunlit (r_land = 25.84m -> inner edge 25.12m, 0.38m clear of pipe!): climbs from a poured
    #    concrete base pad cleanly to a guardrailed landing at Z=4.66m with a steel bridge stepping onto the 1-story roof!
    # 2) BackStairs_Left (r_land = 26.05m -> inner edge 25.33m, 0.59m clear of pipe!): climbs from a poured concrete
    #    base pad to a guardrailed landing at Z=4.92m bridged cleanly into a 2nd-story steel fire-exit doorway!
    stair_configs = [
        # (tag, th_land, r_land, z_land, th_flight_span, n_steps, is_2nd_story_door)
        ("RightSunlit", 76.5,  R_OUT + 1.44, 4.66, 10.4, 15, False),
        ("Left",        132.0, 26.05,        4.92, 11.4, 16, True),
    ]
    for st_tag, th_land, r_land, z_land, th_span, n_steps, has_s2_door in stair_configs:
        land_half_th = 2.7  # ~2.5m tangential landing width at R~25.8m
        th_dead = th_land - land_half_th
        th_open = th_land + land_half_th
        th_bot = th_open + th_span
        r_in_st = r_land - 0.72
        r_out_st = r_land + 0.72

        # A. Elevated steel grating landing deck
        create_box(
            f"BackStairs_Landing_{st_tag}", (2.65, 1.48, 0.14),
            rot_pt(r_land, th_land, z_land - 0.07), col, rust_mat,
            rot=(0, 0, math.radians(th_land) - math.pi * 0.5), bevel=0.008,
        )

        # B. 4 Vertical steel support columns seated on poured concrete pier footings!
        for leg_i, (r_leg, th_leg) in enumerate([
            (r_in_st + 0.08, th_dead + 0.35),
            (r_out_st - 0.08, th_dead + 0.35),
            (r_in_st + 0.08, th_open - 0.35),
            (r_out_st - 0.08, th_open - 0.35),
        ]):
            create_tube_along_points(
                f"BackStairs_Leg_{st_tag}_{leg_i}",
                [tuple(rot_pt(r_leg, th_leg, 0.0)), tuple(rot_pt(r_leg, th_leg, z_land - 0.08))],
                0.055, col, rust_mat, profile="ROUND",
            )
            create_box(
                f"BackStairs_LegPad_{st_tag}_{leg_i}", (0.34, 0.34, 0.22),
                rot_pt(r_leg, th_leg, 0.06), col, conc_mat,
                rot=(0, 0, math.radians(th_leg) - math.pi * 0.5), bevel=0.01,
            )

        # C. Perimeter landing guardrails (top + mid rails + posts on outer & dead-end sides; inner side open to door/roof!)
        for rail_z in (z_land + 0.52, z_land + 1.00):
            # Outer rail along landing
            outer_r_pts = [tuple(rot_pt(r_out_st - 0.04, th_dead + (th_open - th_dead) * (k / 4.0), rail_z)) for k in range(5)]
            create_tube_along_points(f"BackStairs_LandRailOut_{st_tag}_{rail_z:.2f}", outer_r_pts, 0.028, col, rust_mat, profile="ROUND")
            # Dead-end rail closing th_dead side
            create_tube_along_points(
                f"BackStairs_LandRailEnd_{st_tag}_{rail_z:.2f}",
                [tuple(rot_pt(r_in_st + 0.06, th_dead, rail_z)), tuple(rot_pt(r_out_st - 0.04, th_dead, rail_z))],
                0.028, col, rust_mat, profile="ROUND",
            )
        for p_i, (pr, pth) in enumerate([
            (r_out_st - 0.04, th_dead),
            (r_out_st - 0.04, th_land),
            (r_out_st - 0.04, th_open),
            (r_in_st + 0.06, th_dead),
        ]):
            create_tube_along_points(
                f"BackStairs_LandPost_{st_tag}_{p_i}",
                [tuple(rot_pt(pr, pth, z_land)), tuple(rot_pt(pr, pth, z_land + 1.02))],
                0.026, col, rust_mat, profile="ROUND",
            )

        # D. Destination architecture at the top of each staircase (cleanly bridged ABOVE the Z=1.45m rear pipe!)
        if has_s2_door:
            # 2nd-Story Steel Fire-Exit Doorway flush on Story2's rear wall (R = 25.10m, Z = 4.92..7.04m)
            # plus a short steel threshold bridge spanning from landing (r_in_st = 25.33m) to doorway (25.10m)
            xf_fd = rot_frame_matrix(25.10, th_land, z_land)
            rz_fd = math.radians(th_land) - math.pi * 0.5
            create_box(f"BackStairs_S2ThresholdBridge_{st_tag}", (1.42, 0.42, 0.12), xf_fd @ Vector((0.0, 0.16, -0.06)), col, rust_mat, rot=(0, 0, rz_fd), bevel=0.005)
            # Dark recessed doorway interior backing
            create_box(f"BackStairs_S2DoorVoid_{st_tag}", (1.06, 0.08, 2.08), xf_fd @ Vector((0.0, -0.02, 1.05)), col, mats["dark_interior"], rot=(0, 0, rz_fd), bevel=0.0)
            # Heavy steel doorframe jambs, lintel & threshold sill
            for sx in (-0.58, 0.58):
                create_box(f"BackStairs_S2FrameJamb_{st_tag}_{sx:.2f}", (0.11, 0.16, 2.16), xf_fd @ Vector((sx, 0.04, 1.08)), col, rust_mat, rot=(0, 0, rz_fd), bevel=0.006)
            create_box(f"BackStairs_S2FrameTop_{st_tag}", (1.28, 0.18, 0.12), xf_fd @ Vector((0.0, 0.05, 2.14)), col, rust_mat, rot=(0, 0, rz_fd), bevel=0.006)
            create_box(f"BackStairs_S2FrameSill_{st_tag}", (1.26, 0.22, 0.06), xf_fd @ Vector((0.0, 0.06, 0.03)), col, conc_mat, rot=(0, 0, rz_fd), bevel=0.004)
            # Weathered steel fire-exit door leaf (swung slightly ajar ~14° outward onto the landing with push-bar handle!)
            xf_leaf = xf_fd @ Matrix.Translation((-0.52, 0.08, 0.04)) @ Matrix.Rotation(math.radians(-14.0), 4, "Z")
            create_box(f"BackStairs_S2DoorLeaf_{st_tag}", (1.02, 0.06, 2.02), xf_leaf @ Vector((0.51, 0.0, 1.01)), col, mats["rooftop_metal"], rot=(0, 0, rz_fd - math.radians(14.0)), bevel=0.005)
            create_box(f"BackStairs_S2DoorBar_{st_tag}", (0.74, 0.06, 0.05), xf_leaf @ Vector((0.54, 0.06, 0.98)), col, rust_mat, rot=(0, 0, rz_fd - math.radians(14.0)), bevel=0.004)
            # Projecting concrete rain-drip hood above the 2nd-story service door + small wall sconce!
            create_box(f"BackStairs_S2RainHood_{st_tag}", (1.68, 0.62, 0.14), xf_fd @ Vector((0.0, 0.28, 2.34)), col, conc_mat, rot=(0, 0, rz_fd), bevel=0.01)
            bpy.ops.mesh.primitive_uv_sphere_add(segments=12, ring_count=8, radius=0.09, location=xf_fd @ Vector((0.78, 0.14, 1.88)))
            wl = bpy.context.active_object
            wl.name = f"BackStairs_S2WallLight_{st_tag}"
            bpy.ops.object.shade_smooth()
            link_obj(wl, col)
            assign_mat(wl, mats["conservatory_glass"])
        else:
            # 1st-Story Rooftop Maintenance Access Bridge stepping cleanly OVER the pipe onto the flat roof slab (R = 25.15 -> 23.55m)!
            xf_rb = rot_frame_matrix(R_OUT + 0.05, th_land, z_land)
            rz_rb = math.radians(th_land) - math.pi * 0.5
            create_box(f"BackStairs_RoofBridge_{st_tag}", (1.45, 1.72, 0.10), xf_rb @ Vector((0.0, -0.04, 0.04)), col, rust_mat, rot=(0, 0, rz_rb), bevel=0.006)
            # Flanking roof-entry tubular steel grab-rails guiding access onto the 1-story flat roof deck
            for sx in (-0.68, 0.68):
                gp0 = xf_rb @ Vector((sx,  0.76, 0.02))
                gp1 = xf_rb @ Vector((sx,  0.76, 1.02))
                gp2 = xf_rb @ Vector((sx, -0.82, 1.02))
                gp3 = xf_rb @ Vector((sx, -0.82, 0.04))
                create_tube_along_points(f"BackStairs_RoofGrabRail_{st_tag}_{sx:.2f}", [tuple(gp0), tuple(gp1), tuple(gp2), tuple(gp3)], 0.026, col, rust_mat, profile="ROUND")

        # E. Twin heavy diagonal steel stringer beams + stair treads descending cleanly from th_open to th_bot!
        for str_i, r_str in enumerate((r_in_st + 0.12, r_out_st - 0.12)):
            str_pts = [tuple(rot_pt(r_str, th_open + (k / 8.0) * th_span, (z_land - 0.08) - (k / 8.0) * (z_land - 0.24))) for k in range(9)]
            create_tube_along_points(f"BackStairs_Stringer_{st_tag}_{str_i}", str_pts, 0.06, col, rust_mat, profile="RECT", rect_w=0.06, rect_h=0.22)
        for st_k in range(n_steps):
            frac = (st_k + 0.5) / n_steps
            th_st = th_open + frac * th_span
            z_st = (z_land - 0.08) - frac * (z_land - 0.24)
            create_box(
                f"BackStairs_{st_tag}_Step_{st_k:02d}", (0.34, 1.20, 0.055),
                rot_pt(r_land, th_st, z_st), col, rust_mat,
                rot=(0, 0, math.radians(th_st) - math.pi * 0.5), bevel=0.004,
            )

        # F. Both outer & inner stair handrails + vertical balusters
        for side_tag, r_hr in [("Out", r_out_st - 0.06), ("In", r_in_st + 0.06)]:
            rail_st = [tuple(rot_pt(r_hr, th_open + (k / 8.0) * th_span, (z_land + 1.00) - (k / 8.0) * (z_land - 0.24))) for k in range(9)]
            create_tube_along_points(f"BackStairs_Handrail_{st_tag}_{side_tag}", rail_st, 0.028, col, rust_mat, profile="ROUND")
            for post_k in range(0, 9, 2):
                fk = post_k / 8.0
                th_pk = th_open + fk * th_span
                z_pk = (z_land - 0.06) - fk * (z_land - 0.24)
                create_tube_along_points(
                    f"BackStairs_Baluster_{st_tag}_{side_tag}_{post_k}",
                    [tuple(rot_pt(r_hr, th_pk, z_pk)), tuple(rot_pt(r_hr, th_pk, z_pk + 1.06))],
                    0.022, col, rust_mat, profile="ROUND",
                )

        # G. Poured concrete base footing pad at the foot of the staircase (solid grounded origin!)
        create_box(
            f"BackStairs_BasePad_{st_tag}", (1.85, 1.68, 0.22),
            rot_pt(r_land, th_bot + 1.4, 0.05), col, conc_mat,
            rot=(0, 0, math.radians(th_bot + 1.4) - math.pi * 0.5), bevel=0.015,
        )

    # =========================================================================
    # 5. DIRT/RUBBLE HEAPS, FALLEN WALL CHUNKS, SHATTERED WINDOW GLASS & OVERGROWN PLANTS!
    # =========================================================================
    # Sunlit lush exterior vine screen draping down from the roofline right outside the 09-inside.png gallery windows & arch (theta 65°..80°)!
    for lv_i, th_lv in enumerate([66.0, 68.2, 70.0, 75.5, 78.2]):
        lpts = [tuple(rot_pt(R_WALL - 0.16, th_lv + math.sin(k) * 0.45, 4.65 - k * 0.64)) for k in range(6)]
        build_vine_with_leaves(f"GalleryWindowVine_{lv_i}", lpts, col, mats, radius=0.014, leaf_density=20, leaf_scale=1.85, seed=930 + lv_i)

    # Interior debris hotspots along the 09-inside.png curved gallery (theta 70°..98°) so broken glass, dirt & weeds shine!
    ruin_hotspots = [
        # 09-inside.png curved gallery hotspots (directly visible down the sunlit hall!)
        (75.5,  21.8, 1.15, True),
        (82.5,  22.6, 1.25, True),
        (91.0,  21.5, 1.30, True),
        (97.0,  22.8, 1.25, True),
        # Right & Left corridor interior hotspots
        (54.0,  21.4, 1.20, True),
        (114.0, 21.8, 1.30, True),
        (149.0, 22.2, 1.35, True),
        # Sunlit Right-Back Exterior Yard hotspots (framed in Cam_Exterior_Back!)
        (56.0,  25.7, 1.45, False),
        (61.5,  26.1, 1.65, False),
        (68.5,  25.8, 1.40, False),
        (76.0,  26.6, 1.50, False),
        # Left-Back Exterior Yard hotspots
        (115.0, 25.8, 1.55, False),
        (153.0, 25.9, 1.60, False),
    ]

    for h_i, (th_h, rad_h, sc, is_in) in enumerate(ruin_hotspots):
        base_z = 0.16 if is_in else 0.08
        pos_h = rot_pt(rad_h, th_h, base_z)

        # A. Seamless radial craggy dirt & crushed-plaster heap tapering cleanly into the floor (zero rectangular shadow skirt!)
        dm = bpy.data.meshes.new(f"DirtMound_{h_i:02d}_Mesh")
        bmd = bmesh.new()
        n_ang = 16
        r_steps = [0.22, 0.55, 0.90, 1.25]
        center_v = bmd.verts.new((0.0, 0.0, 0.24 * sc))
        rings_v = []
        for rs_i, rf in enumerate(r_steps):
            rv = []
            for a_i in range(n_ang):
                ang = (a_i / n_ang) * math.tau
                rad_loc = rf * sc * rng.uniform(0.84, 1.16)
                if rs_i == len(r_steps) - 1:
                    vz = -0.015  # seamlessly tucks under concrete floor/apron!
                else:
                    fall = max(0.0, 1.0 - (rf / 1.25) ** 1.6)
                    vz = 0.22 * sc * fall + rng.uniform(-0.025, 0.04) * fall
                rv.append(bmd.verts.new((math.cos(ang) * rad_loc, math.sin(ang) * rad_loc, vz)))
            rings_v.append(rv)
        for a_i in range(n_ang):
            a_j = (a_i + 1) % n_ang
            bmd.faces.new((center_v, rings_v[0][a_i], rings_v[0][a_j]))
        for rs_i in range(len(r_steps) - 1):
            for a_i in range(n_ang):
                a_j = (a_i + 1) % n_ang
                bmd.faces.new((rings_v[rs_i][a_i], rings_v[rs_i + 1][a_i], rings_v[rs_i + 1][a_j], rings_v[rs_i][a_j]))
        bmesh.ops.recalc_face_normals(bmd, faces=bmd.faces)
        bmd.to_mesh(dm)
        bmd.free()
        d_obj = bpy.data.objects.new(f"DirtMound_{h_i:02d}", dm)
        d_obj.location = pos_h
        d_obj.rotation_euler = (0, 0, rng.uniform(0.0, math.tau))
        link_obj(d_obj, col)
        assign_mat(d_obj, dirt_mat)

        # B. Fallen cracked concrete wall slabs & broken red bricks piled generously onto the dirt heap!
        for k in range(8):
            off = Vector((rng.uniform(-1.05, 1.05) * sc, rng.uniform(-0.95, 0.95) * sc, rng.uniform(0.03, 0.28)))
            c_sz = (rng.uniform(0.18, 0.56), rng.uniform(0.14, 0.44), rng.uniform(0.08, 0.22))
            rm = _create_chipped_block_mesh(f"RuinChunk_{h_i}_{k}", c_sz[0], c_sz[1], c_sz[2], rng, cuts=2, chip_amt=0.026)
            ro = bpy.data.objects.new(f"RuinChunk_{h_i}_{k}", rm)
            ro.location = pos_h + off
            ro.rotation_euler = (rng.uniform(-0.45, 0.45), rng.uniform(-0.45, 0.45), rng.uniform(0.0, math.tau))
            link_obj(ro, col)
            assign_mat(ro, mortar_mat if k % 2 == 0 else brick_mat)

        # C. Sparkling shattered window glass rubble shards scattered across floor & dirt!
        _create_shattered_glass_cluster(
            f"BrokenGlass_{h_i:02d}",
            (pos_h.x, pos_h.y, base_z + 0.015),
            radius=1.65 * sc, n_shards=32, col=col, mat=glass_mat, rng=rng,
        )

        # D. Wild overgrown ferns, weeds & bushes bursting out of the rubble & floor cracks
        #    (keep interior corridor tufts lower & finer so rubble, glass glints & puddles shine cleanly!)
        plant_mult = 0.54 if is_in else 1.05
        build_leafy_shrub_clump(
            f"RuinPlant_{h_i:02d}",
            (pos_h.x + rng.uniform(-0.35, 0.35), pos_h.y + rng.uniform(-0.35, 0.35), base_z + 0.02),
            1.10 * sc * plant_mult, 0.85 * sc * plant_mult, 0.78 * sc * plant_mult, col, mats["bush_foliage"], seed=900 + h_i,
        )

    # Extra lush wild forest bushes along the exterior back yard perimeter (R = 27.5..31.0m)
    for w_i, (th_w, r_w, sc_w) in enumerate([
        (48.0, 28.0, 1.8), (55.0, 29.2, 2.2), (64.0, 28.8, 2.0),
        (73.0, 28.5, 2.1), (82.0, 29.0, 2.3), (112.0, 28.5, 2.0), (146.0, 29.0, 2.2),
    ]):
        pw = rot_pt(r_w, th_w, 0.06)
        build_leafy_shrub_clump(f"BackYardForestBush_{w_i}", (pw.x, pw.y, pw.z), sc_w, sc_w * 0.85, sc_w * 0.95, col, mats["bush_foliage"], seed=980 + w_i)

    # =========================================================================
    # 6. CASCADING INTERIOR CEILING VINES, SAGGING PIPES & FALLEN PROPS!
    # =========================================================================
    for v_i, (th_v, rad_v, drop_h, sd) in enumerate([
        # Sunlit Right Corridor dramatic hanging vines dropping straight into sunbeams!
        (54.5,  20.6, 3.1, 945),
        (58.5,  22.5, 2.8, 946),
        (62.0,  20.0, 3.3, 947),
        (64.2,  23.2, 2.9, 948),
        (61.0,  24.6, 3.4, 949),  # sunlit exterior back wall breach vine!
        (68.0,  24.6, 2.8, 950),
        # Left Corridor hanging vines
        (112.0, 20.6, 3.2, 951),
        (117.5, 22.8, 2.8, 952),
        (147.0, 21.5, 3.1, 954),
        (116.0, 24.5, 3.4, 957),
    ]):
        pts = [tuple(rot_pt(rad_v + math.sin(k * 1.4) * 0.14, th_v + math.cos(k) * 0.5, 4.65 - (k / 5.0) * drop_h)) for k in range(6)]
        build_vine_with_leaves(f"InteriorHangVine_{v_i}", pts, col, mats, radius=0.018, leaf_density=17, leaf_scale=1.7, seed=sd)

    # Sagging overhead interior bronze pipes along BOTH right sunlit corridor and left corridor!
    for p_tag, a0, a1 in [("RightSunlit", 48.0, 79.0), ("Left", 102.0, 152.0)]:
        in_pipe = [
            tuple(rot_pt(23.5, a0 + (a1 - a0) * (k / 4.0), 3.92 - (0.48 if k in (1, 3) else 0.0)))
            for k in range(5)
        ]
        build_flanged_bronze_pipe_run(f"InteriorCeiling_SaggingPipe_{p_tag}", in_pipe, 0.115, col, bronze_mat, add_flanges=True, open_ends=True, dark_mat=mats["dark_interior"])

    # Fallen broken mahogany wooden doors & discarded rusty AC units inside sunlit right hall & rear yard!
    # Placed at theta=91.5° (mid-ground down the curved hall) so Cam_Interior_Hall (at theta=63°) is 100% unobstructed!
    create_box("Interior_FallenDoor_Right", (0.95, 0.06, 2.05), rot_pt(23.3, 91.5, 1.05), col, mats["mahogany"], rot=(0.24, -0.18, math.radians(91.5) - 0.35), bevel=0.008)
    create_box("Interior_FallenDoor_Left",  (0.95, 0.06, 2.05), rot_pt(22.6, 125.5, 1.05), col, mats["mahogany"], rot=(0.24, 0.18, math.radians(125.5) + 0.35), bevel=0.008)

    build_broken_ac_unit("Interior_FallenAC_Right", rot_pt(22.5, 58.0, 0.44), (0.22, -0.32, math.radians(58.0) + 0.75), col, mats, seed=970)
    build_broken_ac_unit("Interior_FallenAC_Left",  rot_pt(23.1, 118.5, 0.48), (0.28, -0.35, math.radians(118.5) - 0.8), col, mats, seed=971)
    build_broken_ac_unit("BackExterior_DiscardedAC_R0", rot_pt(25.6, 63.0, 0.42), (-0.16, 0.24, math.radians(63.0) + 2.3), col, mats, seed=974)
    build_broken_ac_unit("BackExterior_DiscardedAC_R1", rot_pt(26.1, 67.2, 0.38), (0.28, -0.22, math.radians(67.2) + 1.5), col, mats, seed=975)
    build_broken_ac_unit("BackExterior_DiscardedAC_L0", rot_pt(25.6, 119.5, 0.42), (-0.18, 0.25, math.radians(119.5) + 2.4), col, mats, seed=972)

    # =========================================================================
    # 7. DEEP INTERIOR RUINS & COLLAPSE DETAIL (makes the interior genuinely abandoned & decayed!):
    #    - Twisted rusted dome steel beams & concrete ceiling slabs with protruding rebar under sky craters
    #    - Spalled plaster wall patches exposing raw aged red brick & concrete along gallery walls
    #    - Shattered window glass shards along interior concrete windowsills + broken leaning steel sash frame
    #    - Climbing ivy wrapping up the round right-side corridor columns & trailing down cracked walls!
    # =========================================================================
    # A. Fallen rusted dome steel beams crashed through the ceiling craters onto the dirty corridor floor!
    interior_steel_ruins = [
        ("InteriorFallenSteel_0", [
            tuple(rot_pt(21.1, 74.2, 0.22)),
            tuple(rot_pt(22.2, 77.0, 0.52)),
            tuple(rot_pt(23.4, 79.8, 1.38)),
        ], 0.14, 0.18),
        ("InteriorFallenSteel_1", [
            tuple(rot_pt(22.8, 75.5, 0.20)),
            tuple(rot_pt(21.6, 78.6, 0.34)),
            tuple(rot_pt(20.7, 81.2, 0.24)),
        ], 0.11, 0.14),
        ("InteriorFallenSteel_2", [
            tuple(rot_pt(21.2, 93.2, 0.22)),
            tuple(rot_pt(22.4, 96.4, 0.65)),
            tuple(rot_pt(23.5, 99.0, 1.55)),
        ], 0.14, 0.18),
        ("InteriorFallenSteel_3", [
            tuple(rot_pt(22.4, 148.0, 0.22)),
            tuple(rot_pt(21.5, 151.5, 0.58)),
            tuple(rot_pt(20.6, 154.5, 1.25)),
        ], 0.13, 0.17),
    ]
    for sr_name, sr_pts, sr_w, sr_h in interior_steel_ruins:
        create_rect_beam_along_points(sr_name, sr_pts, sr_w, sr_h, col, rust_mat)

    # B. Heavy collapsed concrete ceiling slabs with bent rusted rebar rods sticking out right under the craters!
    for cs_i, (th_cs, rad_cs, sx_cs, sy_cs, sz_cs) in enumerate([
        (76.2, 21.6, 0.92, 0.74, 0.22),
        (78.8, 22.4, 0.85, 0.68, 0.20),
        (85.2, 21.8, 0.78, 0.62, 0.18),
        (95.2, 22.1, 0.95, 0.76, 0.22),
    ]):
        p_cs = rot_pt(rad_cs, th_cs, 0.24)
        csm = _create_chipped_block_mesh(f"InteriorCollapsedSlab_{cs_i}", sx_cs, sy_cs, sz_cs, rng, cuts=2, chip_amt=0.032)
        cso = bpy.data.objects.new(f"InteriorCollapsedSlab_{cs_i}", csm)
        cso.location = p_cs
        cso.rotation_euler = (rng.uniform(-0.28, 0.28), rng.uniform(-0.28, 0.28), rng.uniform(0.0, math.tau))
        link_obj(cso, col)
        assign_mat(cso, mold_mat)
        # 2 bent rusted rebar rods jutting out of each fallen ceiling chunk
        for rb_k in range(2):
            ang_rb = rng.uniform(0.0, math.tau)
            r0 = p_cs + Vector((math.cos(ang_rb) * 0.22, math.sin(ang_rb) * 0.22, 0.04))
            r1 = r0 + Vector((math.cos(ang_rb) * 0.42, math.sin(ang_rb) * 0.42, rng.uniform(0.18, 0.48)))
            create_tube_along_points(f"InteriorSlabRebar_{cs_i}_{rb_k}", [tuple(r0), tuple(r1)], 0.012, col, rust_mat, profile="ROUND")

    # C. Spalled plaster wall patches exposing raw weathered red brick along interior corridor walls!
    for sp_i, (th_sp, z_sp, sw_sp, sh_sp) in enumerate([
        (71.0, 2.05, 0.88, 0.64),
        (79.5, 2.45, 1.05, 0.72),
        (88.0, 1.85, 0.92, 0.58),
        (96.5, 2.25, 0.98, 0.66),
    ]):
        xf_sp = rot_frame_matrix(R_OUT - 0.22, th_sp, z_sp)
        spm = _create_chipped_block_mesh(f"InteriorWallSpall_{sp_i}", sw_sp, 0.065, sh_sp, rng, cuts=2, chip_amt=0.018)
        spo = bpy.data.objects.new(f"InteriorWallSpall_{sp_i}", spm)
        spo.matrix_world = xf_sp
        link_obj(spo, col)
        assign_mat(spo, brick_mat)

    # D. Sparkling shattered glass shards directly on the embossed interior concrete windowsills + leaning broken steel window frame!
    for sg_i, (th_sg, r_sg) in enumerate([(67.6, R_IN + 0.16), (89.5, R_IN + 0.96), (59.5, R_IN + 0.16)]):
        psg = rot_pt(r_sg, th_sg, 1.01)
        _create_shattered_glass_cluster(f"InteriorSillGlass_{sg_i}", (psg.x, psg.y, psg.z), radius=0.52, n_shards=22, col=col, mat=glass_mat, rng=rng)

    # Broken rusted steel window sash frame leaning against the right corridor wall at theta=84.5°!
    xf_bf = rot_frame_matrix(R_OUT - 0.52, 84.5, 0.88) @ Matrix.Rotation(math.radians(-18), 4, "X") @ Matrix.Rotation(math.radians(12), 4, "Z")
    bf_m = bpy.data.meshes.new("Interior_BrokenSashFrame_Mesh")
    bm_bf = bmesh.new()
    for bx, bz, bbw, bbh in [(-0.56, 0.0, 0.055, 1.32), (0.56, 0.0, 0.055, 1.32), (0.0, -0.64, 1.18, 0.055), (0.0, 0.64, 1.18, 0.055), (0.0, 0.04, 1.12, 0.032), (-0.08, 0.0, 0.032, 1.26)]:
        bmesh.ops.create_cube(bm_bf, size=1.0, matrix=xf_bf @ Matrix.Translation((bx, 0.0, bz)) @ Matrix.Diagonal((bbw, 0.048, bbh, 1.0)))
    bmesh.ops.recalc_face_normals(bm_bf, faces=bm_bf.faces)
    bm_bf.to_mesh(bf_m)
    bm_bf.free()
    bf_o = bpy.data.objects.new("Interior_BrokenSashFrame", bf_m)
    link_obj(bf_o, col)
    assign_mat(bf_o, rust_mat)

    # E. Climbing interior ivy wrapping up the round right-side corridor columns & trailing across cracked walls!
    for iv_i, th_iv in enumerate([72.5, 82.0, 97.0]):
        c_pts = [
            tuple(rot_pt(R_OUT - 0.65 + math.cos(k * 1.15) * 0.34, th_iv + math.sin(k * 1.15) * 0.95, 0.18 + k * 0.58))
            for k in range(7)
        ]
        build_vine_with_leaves(f"InteriorColVine_{iv_i}", c_pts, col, mats, radius=0.016, leaf_density=19, leaf_scale=1.55, seed=991 + iv_i)

    # F. Random wall-hugging piles of damp dirt & crumbled plaster along both sides of the interior ruined corridor!
    for idp_i, (th_id, r_id, sx_id, sy_id, h_id) in enumerate([
        # Along outer corridor wall (R_OUT - 0.55m) and inner window wall (R_IN + 0.35m)
        (68.5, R_OUT - 0.52, 1.05, 0.56, 0.24),
        (74.0, R_IN  + 0.36, 0.95, 0.50, 0.22),
        (78.5, R_OUT - 0.52, 1.20, 0.62, 0.28),
        (83.5, R_IN  + 0.38, 0.90, 0.48, 0.20),
        (87.0, R_OUT - 0.50, 1.15, 0.58, 0.26),
        (93.5, R_OUT - 0.52, 1.10, 0.55, 0.25),
        (95.0, R_IN  + 0.36, 0.88, 0.48, 0.21),
        (56.0, R_OUT - 0.52, 1.05, 0.54, 0.24),
        (110.0, R_OUT - 0.52, 1.15, 0.60, 0.27),
        (122.0, R_IN  + 0.38, 1.00, 0.52, 0.22),
        (142.0, R_OUT - 0.52, 1.25, 0.64, 0.29),
    ]):
        idm = bpy.data.meshes.new(f"InteriorWallDirt_{idp_i:02d}_Mesh")
        bmid = bmesh.new()
        n_ang = 14
        r_steps = [0.25, 0.58, 0.88, 1.15]
        cv = bmid.verts.new((0.0, 0.0, h_id))
        rv_all = []
        for rs_i, rf in enumerate(r_steps):
            rv = []
            for a_i in range(n_ang):
                ang = (a_i / n_ang) * math.tau
                jx = sx_id * rf * rng.uniform(0.82, 1.18)
                jy = sy_id * rf * rng.uniform(0.82, 1.18)
                if rs_i == len(r_steps) - 1:
                    vz = -0.02
                else:
                    fall = max(0.0, 1.0 - (rf / 1.15) ** 1.55)
                    vz = h_id * fall + rng.uniform(-0.02, 0.04) * fall
                rv.append(bmid.verts.new((math.cos(ang) * jx, math.sin(ang) * jy, vz)))
            rv_all.append(rv)
        for a_i in range(n_ang):
            a_j = (a_i + 1) % n_ang
            bmid.faces.new((cv, rv_all[0][a_i], rv_all[0][a_j]))
        for rs_i in range(len(r_steps) - 1):
            for a_i in range(n_ang):
                a_j = (a_i + 1) % n_ang
                bmid.faces.new((rv_all[rs_i][a_i], rv_all[rs_i + 1][a_i], rv_all[rs_i + 1][a_j], rv_all[rs_i][a_j]))
        bmesh.ops.recalc_face_normals(bmid, faces=bmid.faces)
        bmid.to_mesh(idm)
        bmid.free()
        for poly in idm.polygons:
            poly.use_smooth = True
        ido = bpy.data.objects.new(f"InteriorWallDirt_{idp_i:02d}", idm)
        ido.location = rot_pt(r_id, th_id, 0.16)
        ido.rotation_euler = (0.0, 0.0, math.radians(th_id) - math.pi * 0.5 + rng.uniform(-0.2, 0.2))
        link_obj(ido, col)
        assign_mat(ido, dirt_mat)

    return col
