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
    FOUND_X0,
    FOUND_X1,
    FOUND_Y0,
    FOUND_Y1,
)

# =============================================================================
# CIRCULAR ROTUNDA CONSTANTS (Verified across 04.jpg, 05.jpg, 06.png, 07.png, 08.png, 10.png, 12.png)
# The abandoned hot spring resort courtyard is a circular rotunda centered near the freestanding door,
# crowned by a collapsed hemispherical iron-and-glass dome supported by a circular arched-arcade ring!
# =============================================================================
ROT_CX = 0.0
ROT_CY = 1.2
R_DOME = 15.8    # Radius of the circular rusted dome column ring & arched-arcade clerestory girder
R_WALL = 18.6    # Radius of the circular resort building facade walls
R_BASIN = 18.2   # Radius of the flooded courtyard basin edge


def rot_pt(r, theta_deg, z=0.0):
    """Returns 3D point on the rotunda circle of radius r at angle theta_deg (0=+X, 90=+Y, 180=-X)."""
    t = math.radians(theta_deg)
    return Vector((ROT_CX + r * math.cos(t), ROT_CY + r * math.sin(t), z))


def rot_frame_matrix(r, theta_deg, z=0.0):
    """Returns a 4x4 transform matrix placed at (r, theta_deg, z) whose local -Y faces INWARD
    toward the center of the rotunda and local +X runs tangent along the circular perimeter."""
    pos = rot_pt(r, theta_deg, z)
    rot_z = math.radians(theta_deg) - math.pi * 0.5
    return Matrix.Translation(pos) @ Matrix.Rotation(rot_z, 4, "Z")


def create_rect_beam_along_points(name, points, rect_w, rect_h, col, mat, bevel=0.006):
    """Builds a TRUE CRISP FLAT-FACED RECTANGULAR structural steel column/beam swept along 3D points
    (eliminates smooth-shaded cylindrical appearance of Blender Curve bevels -> sharp rectangular
    steel pillars matching details-01.jpg & 05-frame-arc-support.png, and clean mesh for WebGL/Three.js!)."""
    pts = [Vector(p) for p in points]
    n = len(pts)
    mesh = bpy.data.meshes.new(name + "_Mesh")
    bm = bmesh.new()

    hw, hh = rect_w * 0.5, rect_h * 0.5
    rings = []
    for i, p in enumerate(pts):
        if i == 0:
            tang = (pts[1] - pts[0]).normalized()
        elif i == n - 1:
            tang = (pts[-1] - pts[-2]).normalized()
        else:
            t0 = (pts[i] - pts[i - 1]).normalized()
            t1 = (pts[i + 1] - pts[i]).normalized()
            tang = (t0 + t1)
            tang = tang.normalized() if tang.length > 1e-5 else t0

        # Align cross-section cleanly to rotunda radial direction (so rectangular faces align flush around circle!)
        radial = Vector((p.x - ROT_CX, p.y - ROT_CY, 0.0))
        if radial.length < 1e-4:
            radial = Vector((1.0, 0.0, 0.0))
        else:
            radial.normalize()

        # Side axis perpendicular to tangent and radial (falls back smoothly if tangent is nearly radial)
        side = tang.cross(radial)
        if side.length < 0.15:
            side = tang.cross(Vector((0.0, 0.0, 1.0)))
        side.normalize()
        up = side.cross(tang).normalized()

        ring = [
            bm.verts.new(p - side * hw - up * hh),
            bm.verts.new(p + side * hw - up * hh),
            bm.verts.new(p + side * hw + up * hh),
            bm.verts.new(p - side * hw + up * hh),
        ]
        rings.append(ring)

    for i in range(n - 1):
        a, b = rings[i], rings[i + 1]
        for k in range(4):
            kn = (k + 1) % 4
            bm.faces.new((a[k], a[kn], b[kn], b[k]))
    bm.faces.new((rings[0][3], rings[0][2], rings[0][1], rings[0][0]))
    bm.faces.new((rings[-1][0], rings[-1][1], rings[-1][2], rings[-1][3]))

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()

    obj = bpy.data.objects.new(name, mesh)
    link_obj(obj, col)
    assign_mat(obj, mat)
    if bevel and bevel > 0:
        add_bevel_modifier(obj, width=bevel, segments=1)
    return obj


def create_tube_along_points(name, points, radius, col, mat, profile="RECT", rect_w=0.14, rect_h=0.20, resolution=8):
    if profile == "RECT":
        return create_rect_beam_along_points(name, points, rect_w, rect_h, col, mat, bevel=0.006)

    curve_data = bpy.data.curves.new(name + "_Curve", type="CURVE")
    curve_data.dimensions = "3D"
    curve_data.resolution_u = resolution

    spline = curve_data.splines.new("POLY")
    spline.points.add(len(points) - 1)
    for i, p in enumerate(points):
        spline.points[i].co = (p[0], p[1], p[2], 1.0)

    curve_data.bevel_depth = radius
    curve_data.bevel_resolution = 4
    curve_data.use_fill_caps = True

    obj = bpy.data.objects.new(name, curve_data)
    link_obj(obj, col)
    assign_mat(obj, mat)
    return obj


def add_exact_semicircular_arch_band(bm, cx, y_center, z_spring, rx_in, rx_out, rz_in, rz_out, depth_y, n_seg=12, xform=None):
    """Adds a geometrically exact 3D semicircular arch ring in local coordinates (optionally transformed by xform)."""
    hy = depth_y * 0.5
    front_in, front_out, back_in, back_out = [], [], [], []
    xf = xform if xform is not None else Matrix.Identity(4)

    def vnew(x, y, z):
        return bm.verts.new(xf @ Vector((x, y, z)))

    for i in range(n_seg + 1):
        a = math.pi * (i / n_seg)
        ca, sa = math.cos(a), math.sin(a)
        front_in.append(vnew(cx + ca * rx_in, y_center - hy, z_spring + sa * rz_in))
        front_out.append(vnew(cx + ca * rx_out, y_center - hy, z_spring + sa * rz_out))
        back_in.append(vnew(cx + ca * rx_in, y_center + hy, z_spring + sa * rz_in))
        back_out.append(vnew(cx + ca * rx_out, y_center + hy, z_spring + sa * rz_out))

    for i in range(n_seg):
        j = i + 1
        bm.faces.new((front_in[i], front_out[i], front_out[j], front_in[j]))
        bm.faces.new((back_in[j], back_out[j], back_out[i], back_in[i]))
        bm.faces.new((front_in[i], front_in[j], back_in[j], back_in[i]))
        bm.faces.new((front_out[j], front_out[i], back_out[i], back_out[j]))
    bm.faces.new((front_in[0], back_in[0], back_out[0], front_out[0]))
    bm.faces.new((front_out[n_seg], back_out[n_seg], back_in[n_seg], front_in[n_seg]))


def add_curved_ring_box(bm, r_in, r_out, z_bot, z_top, theta0_deg, theta1_deg, n_seg=24):
    """Builds a true circular arc prism (curved concrete step, curb, plinth, cornice, or wall segment)
    around (ROT_CX, ROT_CY) from theta0_deg to theta1_deg."""
    in_b, in_t, out_b, out_t = [], [], [], []
    for i in range(n_seg + 1):
        th = theta0_deg + (theta1_deg - theta0_deg) * (i / n_seg)
        in_b.append(bm.verts.new(rot_pt(r_in, th, z_bot)))
        in_t.append(bm.verts.new(rot_pt(r_in, th, z_top)))
        out_b.append(bm.verts.new(rot_pt(r_out, th, z_bot)))
        out_t.append(bm.verts.new(rot_pt(r_out, th, z_top)))

    for i in range(n_seg):
        j = i + 1
        bm.faces.new((in_b[i], in_b[j], in_t[j], in_t[i]))      # inner curved wall
        bm.faces.new((out_b[j], out_b[i], out_t[i], out_t[j]))  # outer curved wall
        bm.faces.new((in_t[i], in_t[j], out_t[j], out_t[i]))    # top face
        bm.faces.new((out_b[i], out_b[j], in_b[j], in_b[i]))    # bottom face
    if abs((theta1_deg - theta0_deg) % 360.0) > 1e-3:
        bm.faces.new((in_b[0], in_t[0], out_t[0], out_b[0]))
        bm.faces.new((out_b[n_seg], out_t[n_seg], in_t[n_seg], in_b[n_seg]))


def build_curved_arcade_ring(name, r_ring, z_bot, z_top, theta0_deg, theta1_deg, n_arches, col, mat, thick=0.22):
    """Builds a TRUE CIRCULAR curved arched-arcade clerestory girder or roofline parapet
    following radius r_ring around the rotunda center!"""
    mesh = bpy.data.meshes.new(name + "_Mesh")
    bm = bmesh.new()

    # Smooth curved top & bottom circular chords
    n_chord = max(n_arches * 2, 12)
    add_curved_ring_box(bm, r_ring - thick * 0.5, r_ring + thick * 0.5, z_top - 0.14, z_top + 0.04, theta0_deg, theta1_deg, n_chord)
    add_curved_ring_box(bm, r_ring - thick * 0.45, r_ring + thick * 0.45, z_bot - 0.04, z_bot + 0.10, theta0_deg, theta1_deg, n_chord)

    d_th = (theta1_deg - theta0_deg) / n_arches
    bay_chord = 2.0 * r_ring * math.sin(math.radians(abs(d_th) * 0.5))

    # Vertical posts & exact semicircular arches placed tangentially on every circular bay!
    for i in range(n_arches + 1):
        th_post = theta0_deg + i * d_th
        xf_p = rot_frame_matrix(r_ring, th_post, (z_bot + z_top) * 0.5)
        m_post = xf_p @ Matrix.Diagonal((0.12, thick * 0.88, (z_top - z_bot), 1.0))
        bmesh.ops.create_cube(bm, size=1.0, matrix=m_post)

        if i < n_arches:
            th_mid = theta0_deg + (i + 0.5) * d_th
            xf_m = rot_frame_matrix(r_ring, th_mid, 0.0)
            r_in = max(0.16, (bay_chord - 0.13) * 0.5)
            r_out = r_in + 0.11
            z_spr = z_top - 0.12 - r_in * 0.78
            add_exact_semicircular_arch_band(
                bm, 0.0, 0.0, z_spr,
                rx_in=r_in, rx_out=r_out,
                rz_in=r_in * 0.78, rz_out=r_out * 0.82,
                depth_y=thick * 0.80, n_seg=8, xform=xf_m,
            )

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    link_obj(obj, col)
    assign_mat(obj, mat)
    return obj


def build_courtyard_and_water(mats):
    """Builds the circular flooded polygonal flagstone courtyard basin, realistic shallow water surface,
    and curved circular perimeter concrete walkways & descending stone steps (04.jpg, 05.jpg, 06.png, 07.png!)."""
    col = get_or_create_collection("02_Water_And_Courtyard")
    rng = random.Random(7)

    # 1. Circular Submerged Irregular Flagstone Basin Floor (strictly inside rotunda R <= 19.2m!)
    # Cleanly bisected & cut out inside the demolished pavilion foundation footprint so the deeper
    # sunken flat interior floor (Z = -0.145m) drops cleanly below the outer -0.072m flagstones!
    floor_mesh = bpy.data.meshes.new("Courtyard_SubmergedFloor_Mesh")
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=52, y_segments=52, size=38.4)
    for v in bm.verts:
        r_xy = math.hypot(v.co.x, v.co.y)
        if r_xy > 19.2:
            scale_c = 19.2 / r_xy
            v.co.x *= scale_c
            v.co.y *= scale_c
        v.co.z = -0.072 + rng.uniform(-0.004, 0.004)

    # Local coordinates of the demolished room interior cut-out (floor_obj sits at (ROT_CX, ROT_CY, 0))
    hx0 = (FOUND_X0 + 0.06) - ROT_CX
    hx1 = (FOUND_X1 - 0.06) - ROT_CX
    hy0 = (FOUND_Y0 + 0.06) - ROT_CY
    hy1 = (FOUND_Y1 - 0.06) - ROT_CY
    for p_co, p_no in [
        ((hx0, 0.0, 0.0), (1.0, 0.0, 0.0)),
        ((hx1, 0.0, 0.0), (1.0, 0.0, 0.0)),
        ((0.0, hy0, 0.0), (0.0, 1.0, 0.0)),
        ((0.0, hy1, 0.0), (0.0, 1.0, 0.0)),
    ]:
        geom_all = list(bm.verts) + list(bm.edges) + list(bm.faces)
        bmesh.ops.bisect_plane(bm, geom=geom_all, plane_co=p_co, plane_no=p_no)
    inside_faces = [
        f for f in bm.faces
        if (hx0 + 0.01 < f.calc_center_median().x < hx1 - 0.01)
        and (hy0 + 0.01 < f.calc_center_median().y < hy1 - 0.01)
    ]
    if inside_faces:
        bmesh.ops.delete(bm, geom=inside_faces, context="FACES")

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(floor_mesh)
    bm.free()
    floor_obj = bpy.data.objects.new("Courtyard_SubmergedFloor", floor_mesh)
    floor_obj.location = (ROT_CX, ROT_CY, 0.0)
    link_obj(floor_obj, col)
    assign_mat(floor_obj, mats["flagstones"])

    # 2. Realistic Shallow Water Surface (strictly inside circular flooded basin R <= 19.1m!)
    water_mesh = bpy.data.meshes.new("Courtyard_WaterSurface_Mesh")
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=140, y_segments=140, size=38.2)
    for v in bm.verts:
        r_xy = math.hypot(v.co.x, v.co.y)
        if r_xy > 19.1:
            scale_c = 19.1 / r_xy
            v.co.x *= scale_c
            v.co.y *= scale_c
        wy, wx = v.co.y, v.co.x
        v.co.z = (
            0.0014 * math.sin(wy * 2.4 + math.sin(wx * 0.30) * 1.6)
            + 0.0006 * math.sin(wy * 6.0 + wx * 0.65)
        )
    bm.to_mesh(water_mesh)
    bm.free()
    water_obj = bpy.data.objects.new("Courtyard_WaterSurface", water_mesh)
    water_obj.location = (ROT_CX, ROT_CY, 0.0)
    for poly in water_obj.data.polygons:
        poly.use_smooth = True
    link_obj(water_obj, col)
    assign_mat(water_obj, mats["water"])

    # 2b. Surrounding Earthy/Mossy Exterior Valley Terrain outside the circular rotunda (R = 23m..110m)
    # so the backside & outside of the rotunda sit on natural Japanese earth & grass, NOT endless water!
    ground_mesh = bpy.data.meshes.new("Exterior_ValleyGround_Mesh")
    bm = bmesh.new()
    r_rings = [23.8, 30.0, 42.0, 68.0, 110.0]
    n_ang = 64
    ring_verts = []
    for ri, rad in enumerate(r_rings):
        rv = []
        for ai in range(n_ang):
            th = (ai / n_ang) * 360.0
            # Keep open valley gap (0..48 deg) and conservatory side low so painted mountain forest rises cleanly behind steps!
            if (th < 48.0) or (th > 192.0):
                gz = -0.18 if ri == 0 else -0.35
            else:
                gz = -0.05 if ri == 0 else (0.12 * ri + 0.35 * math.sin(math.radians(th * 3.0)) * ri)
            rv.append(bm.verts.new(rot_pt(rad, th, gz)))
        ring_verts.append(rv)
    for ri in range(len(r_rings) - 1):
        for ai in range(n_ang):
            aj = (ai + 1) % n_ang
            bm.faces.new((ring_verts[ri][ai], ring_verts[ri][aj], ring_verts[ri + 1][aj], ring_verts[ri + 1][ai]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(ground_mesh)
    bm.free()
    ground_obj = bpy.data.objects.new("Exterior_ValleyGround", ground_mesh)
    for poly in ground_obj.data.polygons:
        poly.use_smooth = True
    link_obj(ground_obj, col)
    assign_mat(ground_obj, mats["dirt_rubble"])

    # 3. Curved Circular Perimeter Concrete Apron & Descending Courtyard Steps (360°!)
    conc_mat = mats["concrete_sill"]
    mesh = bpy.data.meshes.new("Courtyard_CircularSteps_Mesh")
    bm = bmesh.new()

    # Continuous 360-degree curved shoreline concrete apron wrapping ALL resort building wings around the full circle!
    add_curved_ring_box(bm, 16.9, 19.8, -0.08, 0.16, 0.0, 360.0, n_seg=80)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()
    steps_obj = bpy.data.objects.new("Courtyard_CircularSteps", mesh)
    link_obj(steps_obj, col)
    assign_mat(steps_obj, conc_mat)

    return col


def dome_point(theta_deg, phi_deg, r_base=R_DOME, z_spring=4.9, dome_h=13.6):
    """Returns a 3D point on the hemispherical dome meridian at azimuth theta_deg and
    elevation phi_deg (0° = vertical springline Z=4.9m, 90° = dome crown Z=18.5m)."""
    t = math.radians(theta_deg)
    p = math.radians(phi_deg)
    r = r_base * math.cos(p)
    z = z_spring + dome_h * math.sin(p)
    return Vector((ROT_CX + r * math.cos(t), ROT_CY + r * math.sin(t), z))


def build_arching_spandrel_bay(name, r_ring, th0_deg, th1_deg, z_col, z_mid, z_top, n_arches, col, mat, mode="INTACT", thick=0.26):
    """Builds ONE bay (between two adjacent dome pillars) of the iconic Victorian arched-spandrel
    clerestory girder shown in 05-frame-arc-support.png & 04.jpg!
    - The bottom chord ARCHES GRACEFULLY UPWARD from z_col (~3.55m) at the two dome pillars to
      z_mid (~4.38m) at mid-span!
    - mode == 'INTACT': full flat top chord + arching bottom chord + graduated semicircular spandrel arches!
    - mode == 'BROKEN_RIB_ONLY': top chord & small arches collapsed away, leaving ONLY the sweeping
      curved bare rusted lower arch rib (with jagged snapped ends, exact match to middle-left & inner-left
      bays in 05-frame-arc-support.png!).
    - mode == 'HALF_BROKEN': partial spandrel arches intact on one side, snapping raggedly mid-bay."""
    mesh = bpy.data.meshes.new(name + "_Mesh")
    bm = bmesh.new()

    def arch_z(t):
        # Smooth upward parabolic arch: t=0 or 1 -> z_col; t=0.5 -> z_mid
        return z_col + (z_mid - z_col) * (1.0 - (2.0 * t - 1.0) ** 2)

    if mode == "BROKEN_RIB_ONLY":
        # Bare sweeping curved arch rib snapping slightly short of one end (exact match to 05-frame-arc-support.png!)
        n_seg = 12
        pts = []
        t_start, t_end = 0.06, 0.96
        for i in range(n_seg + 1):
            t = t_start + (t_end - t_start) * (i / n_seg)
            th = th0_deg + (th1_deg - th0_deg) * t
            z = arch_z(t)
            # Slight downward snap/sag at broken free end (t_start)
            if i == 0:
                z -= 0.14
            pts.append(tuple(rot_pt(r_ring, th, z)))
        bm.free()
        bpy.data.meshes.remove(mesh)
        return create_tube_along_points(name, pts, 0.09, col, mat, profile="RECT", rect_w=0.17, rect_h=0.22, resolution=4)

    # 1. Sweeping upward-arching bottom chord (heavy flanged iron arch beam!)
    n_arc = max(n_arches * 2, 12)
    for i in range(n_arc):
        t0, t1 = i / n_arc, (i + 1) / n_arc
        tm = (t0 + t1) * 0.5
        th0 = th0_deg + (th1_deg - th0_deg) * t0
        th1 = th0_deg + (th1_deg - th0_deg) * t1
        p0 = rot_pt(r_ring, th0, arch_z(t0))
        p1 = rot_pt(r_ring, th1, arch_z(t1))
        seg_v = p1 - p0
        seg_len = seg_v.length
        mid = (p0 + p1) * 0.5
        # Align local X along seg_v, local Z perpendicular upward
        xf_s = rot_frame_matrix(r_ring, (th0 + th1) * 0.5, mid.z)
        slope_ang = math.atan2(p1.z - p0.z, math.hypot(p1.x - p0.x, p1.y - p0.y))
        # Determine sign relative to local +X tangent
        tx_vec = xf_s.to_3x3() @ Vector((1, 0, 0))
        if tx_vec.dot(seg_v) < 0:
            slope_ang = -slope_ang
        m_seg = xf_s @ Matrix.Rotation(-slope_ang, 4, "Y") @ Matrix.Diagonal((seg_len + 0.04, thick * 0.95, 0.19, 1.0))
        bmesh.ops.create_cube(bm, size=1.0, matrix=m_seg)

    # 2. Level top chord beam (trimmed if HALF_BROKEN)
    top_t1 = 0.72 if mode == "HALF_BROKEN" else 1.0
    add_curved_ring_box(
        bm, r_ring - thick * 0.55, r_ring + thick * 0.55,
        z_top - 0.17, z_top + 0.05,
        th0_deg, th0_deg + (th1_deg - th0_deg) * top_t1,
        n_seg=max(8, n_arches * 2),
    )

    # 3. Graduated vertical mullions & smooth semicircular spandrel arches (taller near pillars, shorter at arch crown!)
    d_th = (th1_deg - th0_deg) / n_arches
    bay_chord = 2.0 * r_ring * math.sin(math.radians(abs(d_th) * 0.5))
    max_i = int(n_arches * top_t1)

    for i in range(max_i + 1):
        t = i / n_arches
        th_p = th0_deg + i * d_th
        zb = arch_z(t)
        post_h = max(0.25, z_top - zb)
        xf_p = rot_frame_matrix(r_ring, th_p, zb + post_h * 0.5)
        bmesh.ops.create_cube(bm, size=1.0, matrix=xf_p @ Matrix.Diagonal((0.11, thick * 0.80, post_h, 1.0)))

        if i < max_i:
            tm = (i + 0.5) / n_arches
            th_mid = th0_deg + (i + 0.5) * d_th
            xf_m = rot_frame_matrix(r_ring, th_mid, 0.0)
            zb_m = arch_z(tm)
            avail_h = max(0.22, (z_top - 0.14) - (zb_m + 0.08))
            r_in = max(0.14, (bay_chord - 0.12) * 0.5)
            r_out = r_in + 0.10
            rz_in = min(r_in * 0.82, avail_h * 0.65)
            rz_out = rz_in + 0.10
            z_spr = (z_top - 0.14) - rz_in
            add_exact_semicircular_arch_band(
                bm, 0.0, 0.0, z_spr,
                rx_in=r_in, rx_out=r_out,
                rz_in=rz_in, rz_out=rz_out,
                depth_y=thick * 0.72, n_seg=8, xform=xf_m,
            )

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    link_obj(obj, col)
    assign_mat(obj, mat)
    return obj


def build_rusted_dome_arches(mats):
    """Builds the TRUE 360° CIRCULAR COLLAPSED HEMISPHERICAL STEEL DOME with:
    - THICKER heavy structural steel dome pillars (0.26m x 0.34m lower columns tapering gracefully!)
    - SWEEPING UPWARD-ARCHING Victorian spandrel-arch clerestory girders between every pair of dome
      pillars (with authentically BROKEN bare-arch bays on the left matching 05-frame-arc-support.png!)
    - Concentric circular horizontal purlin rings, curved iron knee-braces, and slender vertical
      glazing mullions between tiers!"""
    col = get_or_create_collection("03_Rusted_Roof_Structure")
    rust = mats["rust_steel"]

    def add_knee_brace(name, p_col, p_beam):
        p0 = Vector(p_col)
        p2 = Vector(p_beam)
        ctrl = p0.lerp(p2, 0.5) + Vector((0, 0, 0.38))
        pts = [tuple((1 - t) ** 2 * p0 + 2 * (1 - t) * t * ctrl + t ** 2 * p2) for t in [i / 6.0 for i in range(7)]]
        create_tube_along_points(name, pts, 0.04, col, rust, profile="RECT", rect_w=0.075, rect_h=0.095, resolution=4)

    # --- 1. 16 Radial Thick Structural Steel Dome Meridian Ribs around the 360° Circle ---
    rib_specs = [
        # (theta_deg, max_phi_deg, drop_tip)
        (11.25,  60.0, 0.55),
        (33.75,  54.0, 0.50),
        (56.25,  46.0, 0.45),
        (78.75,   8.0, 0.30),   # collapsed cleanly beside door right
        (101.25, 11.0, 0.35),   # broken snag just left of door (05-frame-arc-support.png!)
        (123.75, 44.0, 0.45),   # tall left-hero pillar (05-frame-arc-support.png!)
        (146.25, 54.0, 0.55),   # thicker outer-left sweeping pillar
        (168.75, 62.0, 0.50),
        (191.25, 68.0, 0.30),
        (213.75, 34.0, 0.40),   # sunward skylight opening so door stays brightly lit!
        (236.25, 34.0, 0.40),
        (258.75, 62.0, 0.35),
        (281.25, 66.0, 0.35),
        (303.75, 70.0, 0.30),
        (326.25, 72.0, 0.25),
        (348.75, 68.0, 0.35),
    ]

    n_ribs = len(rib_specs)
    for idx, (th, max_phi, drop) in enumerate(rib_specs):
        # A. THICKER Heavy Vertical Base Column (0.28m x 0.36m I-beam + heavy concrete/iron plinth footing!)
        base_pts = [
            tuple(rot_pt(R_DOME, th, -0.10)),
            tuple(rot_pt(R_DOME, th, 2.50)),
            tuple(rot_pt(R_DOME, th, 5.15)),
        ]
        create_tube_along_points(
            f"DomeBaseCol_{idx:02d}_{int(th)}deg",
            base_pts, 0.14, col, rust, profile="RECT", rect_w=0.25, rect_h=0.34, resolution=4,
        )
        # Bolted steel pedestal flange at waterline + reinforced springline capital collar (05-frame-arc-support.png!)
        xf_c = rot_frame_matrix(R_DOME, th, 0.0)
        for c_tag, cz, cs in [("Foot", 0.12, (0.44, 0.52, 0.38)), ("Cap", 3.55, (0.38, 0.46, 0.24)), ("TopCap", 5.15, (0.36, 0.44, 0.22))]:
            cm = bpy.data.meshes.new(f"DomeCol_{c_tag}_{idx:02d}_Mesh")
            bmc = bmesh.new()
            bmesh.ops.create_cube(bmc, size=1.0, matrix=xf_c @ Matrix.Translation((0, 0, cz)) @ Matrix.Diagonal((cs[0], cs[1], cs[2], 1.0)))
            bmc.to_mesh(cm)
            bmc.free()
            co = bpy.data.objects.new(f"DomeCol_{c_tag}_{idx:02d}", cm)
            link_obj(co, col)
            assign_mat(co, rust)

        # B. Curved Hemispherical Upper Dome Meridian Rib (thick lower curve tapering cleanly!)
        arc_pts = [tuple(rot_pt(R_DOME, th, 4.95))]
        n_arc = max(6, int(max_phi / 5.0))
        for s in range(1, n_arc + 1):
            phi = max_phi * (s / n_arc)
            p = dome_point(th, phi)
            if s == n_arc:
                p.z -= drop * 0.45
            arc_pts.append(tuple(p))
        create_tube_along_points(
            f"DomeRib_{idx:02d}_{int(th)}deg",
            arc_pts, 0.11, col, rust, profile="RECT", rect_w=0.20, rect_h=0.28, resolution=6,
        )

    # --- 2. Bay-by-Bay SWEEPING ARCHING SPANDREL GIRDERS (matching 05-frame-arc-support.png red arrow!) ---
    # Every bay spans from rib k to rib k+1 (22.5°), curving smoothly UPWARD in the center!
    # Left bays k=4 (101.25°..123.75°) and k=5 (123.75°..146.25°) are BROKEN bare sweeping arches (05-frame-arc-support.png!),
    # center bay k=3 (78.75°..101.25°) behind the hero door is completely collapsed/open!
    for k in range(n_ribs):
        th_a = rib_specs[k][0]
        th_b = rib_specs[(k + 1) % n_ribs][0]
        th_b_adj = th_b if th_b > th_a else th_b + 360.0

        if k == 3:
            # Center gap directly behind the hero door (78.75°..101.25°): completely collapsed open!
            continue
        elif k in (4, 5):
            # Left bays in 05-frame-arc-support.png: top arches collapsed, leaving dramatic bare sweeping rusted arches!
            mode = "BROKEN_RIB_ONLY"
        elif k == 2:
            # Inner-right bay (56.25°..78.75°): partially broken near the door edge like 02-door-closeup.png!
            mode = "HALF_BROKEN"
        else:
            # Intact sweeping Victorian bridge-arch spandrel girder (red arrow in 05-frame-arc-support.png & 04.jpg!)
            mode = "INTACT"

        build_arching_spandrel_bay(
            f"DomeArchGirder_Bay_{k:02d}",
            r_ring=R_DOME, th0_deg=th_a, th1_deg=th_b_adj,
            z_col=3.55, z_mid=4.38, z_top=5.15, n_arches=7,
            col=col, mat=rust, mode=mode, thick=0.26,
        )

    # --- 3. Concentric Circular Horizontal Dome Purlin Rings, Knee-Braces & Slender Glazing Mullions ---
    ring_phis = [13.0, 26.0, 39.0, 52.0, 65.0]
    for r_i, phi_r in enumerate(ring_phis):
        for k in range(n_ribs):
            th_a, max_a, _ = rib_specs[k]
            th_b, max_b, _ = rib_specs[(k + 1) % n_ribs]
            th_b_adj = th_b if th_b > th_a else th_b + 360.0

            a_ok = max_a >= phi_r + 1.5
            b_ok = max_b >= phi_r + 1.5

            if a_ok and b_ok:
                seg_pts = [tuple(dome_point(th_a + (th_b_adj - th_a) * (t / 6.0), phi_r)) for t in range(7)]
                create_tube_along_points(
                    f"DomeRing_L{r_i}_S{k:02d}",
                    seg_pts, 0.065, col, rust, profile="RECT", rect_w=0.115, rect_h=0.155, resolution=4,
                )
                # Slender rectangular vertical glazing struts between tiers (zero cylindrical rods!)
                if r_i <= 1 and k not in (3, 4):
                    phi_prev = 0.0 if r_i == 0 else ring_phis[r_i - 1]
                    for m_frac in (0.33, 0.67):
                        th_m = th_a + (th_b_adj - th_a) * m_frac
                        p_lo = rot_pt(R_DOME, th_m, 5.15) if r_i == 0 else dome_point(th_m, phi_prev)
                        p_hi = dome_point(th_m, phi_r)
                        create_tube_along_points(
                            f"DomeStrut_L{r_i}_{k}_{int(m_frac*10)}",
                            [tuple(p_lo), tuple(p_hi)], 0.025, col, rust, profile="RECT", rect_w=0.048, rect_h=0.056,
                        )
                if r_i <= 2:
                    add_knee_brace(f"DomeBrace_L{r_i}_{k}A", dome_point(th_a, max(0.0, phi_r - 5.2)), dome_point(th_a + 4.5, phi_r))
                    add_knee_brace(f"DomeBrace_L{r_i}_{k}B", dome_point(th_b_adj, max(0.0, phi_r - 5.2)), dome_point(th_b_adj - 4.5, phi_r))
            elif a_ok and not b_ok:
                stub_pts = [
                    tuple(dome_point(th_a, phi_r)),
                    tuple(dome_point(th_a + 4.5, phi_r)),
                    tuple(dome_point(th_a + 9.5, phi_r) + Vector((0, 0, -0.35))),
                ]
                create_tube_along_points(
                    f"DomeStub_L{r_i}_A{k:02d}",
                    stub_pts, 0.06, col, rust, profile="RECT", rect_w=0.11, rect_h=0.14, resolution=4,
                )
                if r_i <= 2:
                    add_knee_brace(f"DomeBraceStub_L{r_i}_A{k}", dome_point(th_a, max(0.0, phi_r - 5.2)), dome_point(th_a + 4.2, phi_r))
            elif b_ok and not a_ok:
                stub_pts = [
                    tuple(dome_point(th_b_adj, phi_r)),
                    tuple(dome_point(th_b_adj - 4.5, phi_r)),
                    tuple(dome_point(th_b_adj - 9.5, phi_r) + Vector((0, 0, -0.35))),
                ]
                create_tube_along_points(
                    f"DomeStub_L{r_i}_B{k:02d}",
                    stub_pts, 0.06, col, rust, profile="RECT", rect_w=0.11, rect_h=0.14, resolution=4,
                )
                if r_i <= 2:
                    add_knee_brace(f"DomeBraceStub_L{r_i}_B{k}", dome_point(th_b_adj, max(0.0, phi_r - 5.2)), dome_point(th_b_adj - 4.2, phi_r))

    # --- 4. Broken Crown Oculus Ring Arc on the Rear Hemisphere ---
    oc_pts = [tuple(dome_point(188.0 + (352.0 - 188.0) * (i / 18.0), 70.0)) for i in range(19)]
    create_tube_along_points("DomeCrown_OculusArc", oc_pts, 0.09, col, rust, profile="RECT", rect_w=0.16, rect_h=0.22)

    return col


def add_fluted_concave_corbel(bm, xform, cx, y_wall, z_bot, z_top, width=0.72, depth=0.48, n_flutes=6):
    """Builds the iconic Showa-era curved concave FLUTED concrete ornament corbel bracket shown up close
    in references/08-ref.png ('ornament') and flanking the grand doorway in references/details-02.png!"""
    steps = 8
    h_tot = z_top - z_bot

    def y_at(t):
        # Smooth quarter-circle concave sweep projecting boldly outward toward -Y as t goes 0 (bottom) -> 1 (top)
        return y_wall - depth * (1.0 - math.sqrt(max(0.0, 1.0 - t * t)))

    # 1. Curved recessed solid concrete bracket core (recessed slightly inside the flutes for deep shadow grooves!)
    for s in range(steps):
        t0, t1 = s / steps, (s + 1) / steps
        tm = (t0 + t1) * 0.5
        ym = y_at(tm)
        zm = z_bot + h_tot * tm
        seg_h = h_tot / steps + 0.015
        seg_d = abs(y_wall - ym) + 0.14
        y_mid = (y_wall + 0.06 + ym) * 0.5
        bmesh.ops.create_cube(
            bm, size=1.0,
            matrix=xform @ Matrix.Translation((cx, y_mid, zm)) @ Matrix.Diagonal((width * 0.94, seg_d, seg_h, 1.0)),
        )

    # 2. Twin framed side cheek-plates with projecting curved edge molding (matches side profile in 08-ref.png!)
    for side_s in (-1.0, 1.0):
        sx = cx + side_s * (width * 0.47)
        for s in range(steps):
            t0, t1 = s / steps, (s + 1) / steps
            tm = (t0 + t1) * 0.5
            ym = y_at(tm) - 0.042
            zm = z_bot + h_tot * tm
            seg_h = h_tot / steps + 0.018
            seg_d = abs(y_wall - ym) + 0.14
            y_mid = (y_wall + 0.06 + ym) * 0.5
            bmesh.ops.create_cube(
                bm, size=1.0,
                matrix=xform @ Matrix.Translation((sx, y_mid, zm)) @ Matrix.Diagonal((0.065, seg_d, seg_h, 1.0)),
            )

    # 3. Bold projecting vertical architectural flutes/ribs curving along the concave front face (exact 08-ref.png!)
    flute_span = width * 0.74
    flute_w = flute_span / (n_flutes * 1.9)
    for fi in range(n_flutes):
        fx = cx - flute_span * 0.5 + flute_span * (fi / max(1, n_flutes - 1))
        for s in range(steps):
            t0, t1 = s / steps, (s + 1) / steps
            tm = (t0 + t1) * 0.5
            ym = y_at(tm) - 0.046  # projects boldly out for crisp vertical flute highlights & dark grooves!
            zm = z_bot + h_tot * tm
            seg_h = h_tot / steps + 0.018
            bmesh.ops.create_cube(
                bm, size=1.0,
                matrix=xform @ Matrix.Translation((fx, ym, zm)) @ Matrix.Diagonal((flute_w, 0.085, seg_h, 1.0)),
            )

    # 4. Crisp overhanging stepped top abacus cap block directly under the cornice
    bmesh.ops.create_cube(
        bm, size=1.0,
        matrix=xform @ Matrix.Translation((cx, y_wall - depth * 0.54, z_top + 0.05)) @ Matrix.Diagonal((width + 0.10, depth + 0.18, 0.14, 1.0)),
    )


def add_arched_wall_spandrel_and_hood(bm, xform, cx, z_bot, z_wall_top, bay_x0, bay_x1, win_w, z_spr, arch_rz, y_center=0.14, wall_d=0.58):
    """Closes the hollow facade wall cleanly around a curved-top arched window or doorway:
    - Solid side wall cheeks from bay_x0..(cx-r) and (cx+r)..bay_x1
    - Solid curved concrete spandrels filling the upper corners cleanly above the semicircular arch up to z_wall_top
    - Crisp projecting curved concrete arch surround molding + curved rain-drip eyebrow ('curve' in details-02.png!)"""
    r = win_w * 0.5
    # Left & right wall cheeks (only if there is space outside the arched opening)
    w_left = (cx - r) - bay_x0
    if w_left > 0.04:
        bmesh.ops.create_cube(
            bm, size=1.0,
            matrix=xform @ Matrix.Translation((bay_x0 + w_left * 0.5, y_center, (z_bot + z_wall_top) * 0.5))
            @ Matrix.Diagonal((w_left + 0.02, wall_d, z_wall_top - z_bot, 1.0)),
        )
    w_right = bay_x1 - (cx + r)
    if w_right > 0.04:
        bmesh.ops.create_cube(
            bm, size=1.0,
            matrix=xform @ Matrix.Translation((cx + r + w_right * 0.5, y_center, (z_bot + z_wall_top) * 0.5))
            @ Matrix.Diagonal((w_right + 0.02, wall_d, z_wall_top - z_bot, 1.0)),
        )

    # Exact curved spandrel wall mesh above the semicircular arch up to z_wall_top!
    n_seg = 16
    hy = wall_d * 0.5
    f_arc, f_top, b_arc, b_top = [], [], [], []
    for i in range(n_seg + 1):
        a = math.pi * (i / n_seg)  # 0 (right) -> pi (left)
        ax = cx + math.cos(a) * r
        az = z_spr + math.sin(a) * arch_rz
        f_arc.append(bm.verts.new(xform @ Vector((ax, y_center - hy, az))))
        f_top.append(bm.verts.new(xform @ Vector((ax, y_center - hy, z_wall_top))))
        b_arc.append(bm.verts.new(xform @ Vector((ax, y_center + hy, az))))
        b_top.append(bm.verts.new(xform @ Vector((ax, y_center + hy, z_wall_top))))
    for i in range(n_seg):
        j = i + 1
        bm.faces.new((f_arc[i], f_top[i], f_top[j], f_arc[j]))
        bm.faces.new((b_arc[j], b_top[j], b_top[i], b_arc[i]))
        bm.faces.new((f_arc[i], f_arc[j], b_arc[j], b_arc[i]))
        bm.faces.new((f_top[j], f_top[i], b_top[i], b_top[j]))

    # Proud projecting curved concrete arch surround & curved brow hood molding ('curve' arrow in details-02.png!)
    add_exact_semicircular_arch_band(
        bm, cx, y_center - hy - 0.02, z_spr,
        r - 0.01, r + 0.14, arch_rz - 0.01, arch_rz + 0.14,
        depth_y=0.16, n_seg=16, xform=xform,
    )
    add_exact_semicircular_arch_band(
        bm, cx, y_center - hy - 0.09, z_spr,
        r + 0.10, r + 0.22, arch_rz + 0.10, arch_rz + 0.22,
        depth_y=0.20, n_seg=16, xform=xform,
    )


def build_rotunda_window_in_bay(name, xform, local_x, z_bot, w, h, cols, rows, col, mats, arched=False, mahogany_doors=False):
    """Builds detailed Showa-era multi-pane resort windows (with upper louvered 'window vent' transom +
    dense 3-section tall casement panes per details-01.jpg!) OR grand arched mahogany double French doors
    matching details-02.png & 09-inside.png (fine rectangular leaded door panes + central wrought-iron
    scrollwork medallion + vertical sidelights with small centered diamond + concentric+radial fanlight!)."""
    mull_mat = mats["mahogany"] if mahogany_doors else mats["window_mullion"]
    glass_mat = mats["window_glass"]

    def place_local_box(bname, size, loc_xyz, mat, bevel=0.0):
        mesh = bpy.data.meshes.new(bname + "_Mesh")
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1.0)
        m = xform @ Matrix.Translation(loc_xyz) @ Matrix.Diagonal((size[0], size[1], size[2], 1.0))
        bmesh.ops.transform(bm, matrix=m, verts=bm.verts)
        bm.to_mesh(mesh)
        bm.free()
        obj = bpy.data.objects.new(bname, mesh)
        link_obj(obj, col)
        assign_mat(obj, mat)
        if bevel > 0:
            add_bevel_modifier(obj, width=bevel, segments=2)
        return obj

    # Single-plane sky-reflecting courtyard glass:
    # - For arched mahogany double doors: glass fills ONLY the curved fanlight vent arch + left/right sidelights
    #   so the central double doorway opens genuinely into the hollow ruined interior corridor (08-ref.png!)
    g_mesh = bpy.data.meshes.new(f"{name}_Glass_Mesh")
    gbm = bmesh.new()
    hw_g = (w - 0.06) * 0.5
    if arched and mahogany_doors:
        r_g = hw_g
        rz_g = r_g * 0.72
        z_spr_g = z_bot + h - (w * 0.5) * 0.72
        door_hw_g = w * 0.275
        # 1. Curved top fanlight vent arch glass (strictly above z_spr_g!)
        n_ag = 14
        fan_verts = [
            gbm.verts.new(xform @ Vector((local_x + math.cos(math.pi * (i / n_ag)) * r_g, 0.15, z_spr_g + math.sin(math.pi * (i / n_ag)) * rz_g)))
            for i in range(n_ag + 1)
        ]
        gbm.faces.new(fan_verts)
        # 2. Left & right small-diamond sidelight glass strips (central double doorway stays 100% OPEN!)
        for sx0, sx1 in [(local_x - hw_g, local_x - door_hw_g), (local_x + door_hw_g, local_x + hw_g)]:
            sv0 = gbm.verts.new(xform @ Vector((sx0, 0.15, z_bot + 0.04)))
            sv1 = gbm.verts.new(xform @ Vector((sx1, 0.15, z_bot + 0.04)))
            sv2 = gbm.verts.new(xform @ Vector((sx1, 0.15, z_spr_g)))
            sv3 = gbm.verts.new(xform @ Vector((sx0, 0.15, z_spr_g)))
            gbm.faces.new((sv0, sv1, sv2, sv3))
    elif arched:
        # Per-window unique RNG seeded from window name + world position so NO two windows ever break identically!
        pos_w = xform @ Vector((local_x, 0.0, z_bot))
        win_seed = (sum(ord(ch) * (idx + 7) for idx, ch in enumerate(name)) + int(pos_w.x * 97) * 31 + int(pos_w.y * 83) * 17) & 0x7FFFFFFF
        wrng = random.Random(win_seed)

        r_g = hw_g
        rz_g = r_g * 0.72
        z_spr_g = z_bot + h - (w * 0.5) * 0.72
        side_h_g = z_spr_g - (z_bot + 0.03)

        def _add_pane_poly(pts_xz):
            try:
                gbm.faces.new([gbm.verts.new(xform @ Vector((px, 0.15, pz))) for px, pz in pts_xz])
            except ValueError:
                pass

        def _add_jagged_pane(xa, xb, za, zb, rng_p):
            """Builds realistic shattered window glass remnants inside one mullion cell (5 distinct styles)."""
            dx, dz = xb - xa, zb - za
            style = rng_p.randint(0, 4)
            if style == 0:
                # Gravity-slumped jagged teeth sticking up from the bottom sash rail!
                n_t = rng_p.randint(3, 5)
                pts = [(xa, za), (xb, za)]
                for k in range(n_t, -1, -1):
                    u = k / n_t
                    ht = rng_p.uniform(0.10, 0.58) if (k % 2 == 1) else rng_p.uniform(0.05, 0.28)
                    pts.append((xa + dx * u, za + dz * ht))
                _add_pane_poly(pts)
            elif style == 1:
                # Single irregular zigzag corner shard (random corner BL/BR/TL/TR)
                c_id = rng_p.randint(0, 3)
                rx, rz = rng_p.uniform(0.32, 0.78), rng_p.uniform(0.32, 0.78)
                mx, mz = rx * rng_p.uniform(0.35, 0.65), rz * rng_p.uniform(0.35, 0.65)
                if c_id == 0:
                    _add_pane_poly([(xa, za), (xa + dx * rx, za), (xa + dx * mx, za + dz * mz), (xa, za + dz * rz)])
                elif c_id == 1:
                    _add_pane_poly([(xb, za), (xb, za + dz * rz), (xb - dx * mx, za + dz * mz), (xb - dx * rx, za)])
                elif c_id == 2:
                    _add_pane_poly([(xa, zb), (xa, zb - dz * rz), (xa + dx * mx, zb - dz * mz), (xa + dx * rx, zb)])
                else:
                    _add_pane_poly([(xb, zb), (xb - dx * rx, zb), (xb - dx * mx, zb - dz * mz), (xb, zb - dz * rz)])
            elif style == 2:
                # Vertical splinter strip clinging along left or right mullion
                left_side = rng_p.random() < 0.5
                x_wall = xa if left_side else xb
                sgn = 1.0 if left_side else -1.0
                pts = [(x_wall, za)]
                for k in range(4):
                    v = k / 3.0
                    pts.append((x_wall + sgn * dx * rng_p.uniform(0.10, 0.42), za + dz * v))
                pts.append((x_wall, zb))
                if not left_side:
                    pts.reverse()
                _add_pane_poly(pts)
            elif style == 3:
                # Asymmetric opposite/adjacent jagged corner pair with uneven reach
                rx1, rz1 = rng_p.uniform(0.26, 0.62), rng_p.uniform(0.24, 0.56)
                rx2, rz2 = rng_p.uniform(0.22, 0.54), rng_p.uniform(0.26, 0.60)
                if rng_p.random() < 0.5:
                    _add_pane_poly([(xa, za), (xa + dx * rx1, za), (xa + dx * rx1 * 0.42, za + dz * rz1 * 0.55), (xa, za + dz * rz1)])
                    _add_pane_poly([(xb, zb), (xb - dx * rx2, zb), (xb - dx * rx2 * 0.48, zb - dz * rz2 * 0.45), (xb, zb - dz * rz2)])
                else:
                    _add_pane_poly([(xb, za), (xb, za + dz * rz1), (xb - dx * rx1 * 0.45, za + dz * rz1 * 0.52), (xb - dx * rx1, za)])
                    _add_pane_poly([(xa, zb), (xa, zb - dz * rz2), (xa + dx * rx2 * 0.52, zb - dz * rz2 * 0.40), (xa + dx * rx2, zb)])
            else:
                # Smashed center impact: small jagged top + bottom lip remnants
                _add_pane_poly([(xa, za), (xb, za), (xb, za + dz * rng_p.uniform(0.10, 0.24)), (xa + dx * rng_p.uniform(0.35, 0.65), za + dz * rng_p.uniform(0.06, 0.16)), (xa, za + dz * rng_p.uniform(0.12, 0.28))])
                _add_pane_poly([(xa, zb), (xa, zb - dz * rng_p.uniform(0.10, 0.26)), (xa + dx * rng_p.uniform(0.35, 0.65), zb - dz * rng_p.uniform(0.05, 0.15)), (xb, zb - dz * rng_p.uniform(0.10, 0.24)), (xb, zb)])

        # 1. Arched fanlight pie slices (6 radial wedges matching spokes — randomly intact, missing, or chipped!)
        fan_dmg = wrng.random()
        for sp_i in range(6):
            a0 = math.pi * (sp_i / 6.0)
            a1 = math.pi * ((sp_i + 1) / 6.0)
            roll = wrng.random()
            if fan_dmg < 0.35 and roll < 0.22:
                continue  # completely missing pie glass!
            elif fan_dmg < 0.35 and roll < 0.42:
                # Chipped outer rim shard remaining
                am = (a0 + a1) * 0.5
                _add_pane_poly([
                    (local_x + math.cos(a0) * r_g, z_spr_g + math.sin(a0) * rz_g),
                    (local_x + math.cos(a1) * r_g, z_spr_g + math.sin(a1) * rz_g),
                    (local_x + math.cos(am) * r_g * wrng.uniform(0.45, 0.72), z_spr_g + math.sin(am) * rz_g * wrng.uniform(0.45, 0.72)),
                ])
            else:
                pts_w = [(local_x, z_spr_g)]
                for sub_k in range(4):
                    aa = a0 + (a1 - a0) * (sub_k / 3.0)
                    pts_w.append((local_x + math.cos(aa) * r_g, z_spr_g + math.sin(aa) * rz_g))
                _add_pane_poly(pts_w)

        # 2. Lower rectangular grid panes matching exact (cols x rows) mullions!
        dmg_profile = wrng.choices(["mostly_intact", "missing_panes", "shattered", "impact_cluster"], weights=[0.24, 0.34, 0.26, 0.16])[0]
        imp_c = wrng.randrange(max(1, cols))
        imp_r = wrng.randrange(max(1, rows))
        for ci in range(max(1, cols)):
            xa = local_x - hw_g + (2.0 * hw_g) * (ci / max(1, cols))
            xb = local_x - hw_g + (2.0 * hw_g) * ((ci + 1) / max(1, cols))
            for ri in range(max(1, rows)):
                za = (z_bot + 0.03) + side_h_g * (ri / max(1, rows))
                zb = (z_bot + 0.03) + side_h_g * ((ri + 1) / max(1, rows))
                r_p = wrng.random()
                if dmg_profile == "mostly_intact":
                    if r_p < 0.07:
                        continue
                    elif r_p < 0.14:
                        _add_jagged_pane(xa, xb, za, zb, wrng)
                    else:
                        _add_pane_poly([(xa, za), (xb, za), (xb, zb), (xa, zb)])
                elif dmg_profile == "missing_panes":
                    if r_p < 0.32:
                        continue  # whole glass pane completely missing!
                    elif r_p < 0.48:
                        _add_jagged_pane(xa, xb, za, zb, wrng)
                    else:
                        _add_pane_poly([(xa, za), (xb, za), (xb, zb), (xa, zb)])
                elif dmg_profile == "shattered":
                    if r_p < 0.26:
                        continue
                    elif r_p < 0.60:
                        _add_jagged_pane(xa, xb, za, zb, wrng)
                    else:
                        _add_pane_poly([(xa, za), (xb, za), (xb, zb), (xa, zb)])
                else:  # impact_cluster
                    dist = abs(ci - imp_c) + abs(ri - imp_r)
                    if dist == 0:
                        if r_p >= 0.55:
                            _add_jagged_pane(xa, xb, za, zb, wrng)
                    elif dist == 1 and r_p < 0.65:
                        _add_jagged_pane(xa, xb, za, zb, wrng)
                    else:
                        _add_pane_poly([(xa, za), (xb, za), (xb, zb), (xa, zb)])
    else:
        # Per-window unique RNG seeded from window name + world position so EVERY window breaks differently!
        pos_w = xform @ Vector((local_x, 0.0, z_bot))
        win_seed = (sum(ord(ch) * (idx + 11) for idx, ch in enumerate(name)) + int(pos_w.x * 103) * 29 + int(pos_w.y * 79) * 19) & 0x7FFFFFFF
        wrng = random.Random(win_seed)

        def _add_pane_poly_r(pts_xz):
            try:
                gbm.faces.new([gbm.verts.new(xform @ Vector((px, 0.15, pz))) for px, pz in pts_xz])
            except ValueError:
                pass

        def _add_jagged_pane_r(xa, xb, za, zb, rng_p):
            dx, dz = xb - xa, zb - za
            style = rng_p.randint(0, 4)
            if style == 0:
                n_t = rng_p.randint(3, 5)
                pts = [(xa, za), (xb, za)]
                for k in range(n_t, -1, -1):
                    u = k / n_t
                    ht = rng_p.uniform(0.10, 0.60) if (k % 2 == 1) else rng_p.uniform(0.05, 0.28)
                    pts.append((xa + dx * u, za + dz * ht))
                _add_pane_poly_r(pts)
            elif style == 1:
                c_id = rng_p.randint(0, 3)
                rx, rz = rng_p.uniform(0.30, 0.78), rng_p.uniform(0.30, 0.78)
                mx, mz = rx * rng_p.uniform(0.34, 0.66), rz * rng_p.uniform(0.34, 0.66)
                if c_id == 0:
                    _add_pane_poly_r([(xa, za), (xa + dx * rx, za), (xa + dx * mx, za + dz * mz), (xa, za + dz * rz)])
                elif c_id == 1:
                    _add_pane_poly_r([(xb, za), (xb, za + dz * rz), (xb - dx * mx, za + dz * mz), (xb - dx * rx, za)])
                elif c_id == 2:
                    _add_pane_poly_r([(xa, zb), (xa, zb - dz * rz), (xa + dx * mx, zb - dz * mz), (xa + dx * rx, zb)])
                else:
                    _add_pane_poly_r([(xb, zb), (xb - dx * rx, zb), (xb - dx * mx, zb - dz * mz), (xb, zb - dz * rz)])
            elif style == 2:
                left_side = rng_p.random() < 0.5
                x_wall = xa if left_side else xb
                sgn = 1.0 if left_side else -1.0
                pts = [(x_wall, za)]
                for k in range(4):
                    v = k / 3.0
                    pts.append((x_wall + sgn * dx * rng_p.uniform(0.10, 0.44), za + dz * v))
                pts.append((x_wall, zb))
                if not left_side:
                    pts.reverse()
                _add_pane_poly_r(pts)
            elif style == 3:
                rx1, rz1 = rng_p.uniform(0.24, 0.62), rng_p.uniform(0.24, 0.58)
                rx2, rz2 = rng_p.uniform(0.22, 0.56), rng_p.uniform(0.24, 0.60)
                if rng_p.random() < 0.5:
                    _add_pane_poly_r([(xa, za), (xa + dx * rx1, za), (xa + dx * rx1 * 0.44, za + dz * rz1 * 0.55), (xa, za + dz * rz1)])
                    _add_pane_poly_r([(xb, zb), (xb - dx * rx2, zb), (xb - dx * rx2 * 0.46, zb - dz * rz2 * 0.44), (xb, zb - dz * rz2)])
                else:
                    _add_pane_poly_r([(xb, za), (xb, za + dz * rz1), (xb - dx * rx1 * 0.46, za + dz * rz1 * 0.52), (xb - dx * rx1, za)])
                    _add_pane_poly_r([(xa, zb), (xa, zb - dz * rz2), (xa + dx * rx2 * 0.50, zb - dz * rz2 * 0.42), (xa + dx * rx2, zb)])
            else:
                _add_pane_poly_r([(xa, za), (xb, za), (xb, za + dz * rng_p.uniform(0.10, 0.25)), (xa + dx * rng_p.uniform(0.32, 0.68), za + dz * rng_p.uniform(0.05, 0.16)), (xa, za + dz * rng_p.uniform(0.12, 0.28))])
                _add_pane_poly_r([(xa, zb), (xa, zb - dz * rng_p.uniform(0.10, 0.26)), (xa + dx * rng_p.uniform(0.32, 0.68), zb - dz * rng_p.uniform(0.05, 0.16)), (xb, zb - dz * rng_p.uniform(0.10, 0.24)), (xb, zb)])

        dmg_profile = wrng.choices(["mostly_intact", "missing_panes", "shattered", "impact_cluster"], weights=[0.24, 0.34, 0.24, 0.18])[0]

        if h > 1.85 and w > 1.4:
            # Match EXACT Showa window mullion grid:
            # Upper transom strip (24%) + Lower casement grid (n_sec * 2 cols x 4 rows!)
            z_tr = z_bot + h * 0.76
            z_lo0 = z_bot + 0.045
            z_hi1 = z_bot + h - 0.045
            n_sec = 3 if w >= 2.2 else 2
            n_gcols = n_sec * 2
            n_grows = 4
            x0_in = local_x - w * 0.5 + 0.045
            w_in = w - 0.09

            # Upper transom glass panes (n_sec panels — some randomly missing/broken!)
            for si in range(n_sec):
                xa = x0_in + w_in * (si / n_sec)
                xb = x0_in + w_in * ((si + 1) / n_sec)
                rt = wrng.random()
                if dmg_profile in ("missing_panes", "shattered") and rt < 0.24:
                    continue
                elif dmg_profile == "shattered" and rt < 0.42:
                    _add_jagged_pane_r(xa, xb, z_tr, z_hi1, wrng)
                else:
                    _add_pane_poly_r([(xa, z_tr), (xb, z_tr), (xb, z_hi1), (xa, z_hi1)])

            # Lower casement individual glass panes (n_gcols x 4 rows)
            imp_c = wrng.randrange(n_gcols)
            imp_r = wrng.randrange(n_grows)
            # Optionally knock out one full vertical casement sash on heavily damaged windows!
            blown_sec = wrng.randrange(n_sec) if (dmg_profile == "missing_panes" and wrng.random() < 0.38) else -1
            for ci in range(n_gcols):
                xa = x0_in + w_in * (ci / n_gcols)
                xb = x0_in + w_in * ((ci + 1) / n_gcols)
                for ri in range(n_grows):
                    za = z_lo0 + (z_tr - z_lo0) * (ri / n_grows)
                    zb = z_lo0 + (z_tr - z_lo0) * ((ri + 1) / n_grows)
                    rp = wrng.random()
                    if blown_sec >= 0 and (ci // 2) == blown_sec:
                        # Whole casement section mostly blown out, leaving 1-2 jagged edge shards!
                        if rp < 0.72:
                            continue
                        else:
                            _add_jagged_pane_r(xa, xb, za, zb, wrng)
                    elif dmg_profile == "mostly_intact":
                        if rp < 0.06:
                            continue
                        elif rp < 0.12:
                            _add_jagged_pane_r(xa, xb, za, zb, wrng)
                        else:
                            _add_pane_poly_r([(xa, za), (xb, za), (xb, zb), (xa, zb)])
                    elif dmg_profile == "missing_panes":
                        if rp < 0.30:
                            continue
                        elif rp < 0.44:
                            _add_jagged_pane_r(xa, xb, za, zb, wrng)
                        else:
                            _add_pane_poly_r([(xa, za), (xb, za), (xb, zb), (xa, zb)])
                    elif dmg_profile == "shattered":
                        if rp < 0.24:
                            continue
                        elif rp < 0.56:
                            _add_jagged_pane_r(xa, xb, za, zb, wrng)
                        else:
                            _add_pane_poly_r([(xa, za), (xb, za), (xb, zb), (xa, zb)])
                    else:  # impact_cluster: localized smashed hole + jagged neighbor panes!
                        dist = abs(ci - imp_c) + abs(ri - imp_r)
                        if dist == 0:
                            if rp >= 0.65:
                                _add_jagged_pane_r(xa, xb, za, zb, wrng)
                        elif dist == 1:
                            if rp < 0.35:
                                continue
                            elif rp < 0.80:
                                _add_jagged_pane_r(xa, xb, za, zb, wrng)
                            else:
                                _add_pane_poly_r([(xa, za), (xb, za), (xb, zb), (xa, zb)])
                        else:
                            if rp < 0.05:
                                continue
                            else:
                                _add_pane_poly_r([(xa, za), (xb, za), (xb, zb), (xa, zb)])
        else:
            # Shorter 2nd-story clerestory & small windows: subdivide by (cols x rows) with missing & broken panes!
            nc, nr = max(1, cols), max(1, rows)
            x0_in = local_x - hw_g
            w_in = 2.0 * hw_g
            z0_in = z_bot + 0.03
            h_in = h - 0.06
            for ci in range(nc):
                xa = x0_in + w_in * (ci / nc)
                xb = x0_in + w_in * ((ci + 1) / nc)
                for ri in range(nr):
                    za = z0_in + h_in * (ri / nr)
                    zb = z0_in + h_in * ((ri + 1) / nr)
                    rp = wrng.random()
                    if dmg_profile != "mostly_intact" and rp < 0.22:
                        continue  # missing pane!
                    elif dmg_profile in ("shattered", "impact_cluster") and rp < 0.44:
                        _add_jagged_pane_r(xa, xb, za, zb, wrng)
                    else:
                        _add_pane_poly_r([(xa, za), (xb, za), (xb, zb), (xa, zb)])
    bmesh.ops.recalc_face_normals(gbm, faces=gbm.faces)
    gbm.to_mesh(g_mesh)
    gbm.free()
    g_obj = bpy.data.objects.new(f"{name}_Glass", g_mesh)
    link_obj(g_obj, col)
    assign_mat(g_obj, glass_mat)

    mesh = bpy.data.meshes.new(name + "_Mullions_Mesh")
    bm = bmesh.new()
    frame_d = 0.095
    fy = 0.10

    def add_bar(lx, lz, bw, bh, bd=frame_d, ly=fy):
        m = xform @ Matrix.Translation((lx, ly, lz)) @ Matrix.Diagonal((bw, bd, bh, 1.0))
        bmesh.ops.create_cube(bm, size=1.0, matrix=m)

    def add_diag_bar(p0_xz, p1_xz, thick=0.022, bd=0.045, ly=fy):
        p0 = Vector((p0_xz[0], ly, p0_xz[1]))
        p1 = Vector((p1_xz[0], ly, p1_xz[1]))
        mid = (p0 + p1) * 0.5
        dv = p1 - p0
        seg_len = dv.length
        if seg_len < 1e-4:
            return
        ang = math.atan2(dv.x, dv.z)
        m = xform @ Matrix.Translation(mid) @ Matrix.Rotation(ang, 4, "Y") @ Matrix.Diagonal((thick, bd, seg_len, 1.0))
        bmesh.ops.create_cube(bm, size=1.0, matrix=m)

    if arched and mahogany_doors:
        # EXACT GRAND ARCHED RESORT DOUBLE ENTRANCE DOORS (matching 08-ref.png, details-02.png & 09-inside.png!)
        # - Static outer arched frame, curved top fanlight vent arch, and flanking small-diamond sidelights
        # - TWO REAL HINGED SWINGING DOUBLE DOOR LEAVES set HALF-OPEN inward (+Y) into the ruined corridor!
        r = w * 0.5
        z_spr = z_bot + h - r * 0.72
        side_h = z_spr - z_bot
        # Outer arched surround & heavy horizontal transom bar (no bottom sill bar blocking open doorway!)
        add_bar(local_x - w * 0.5 + 0.05, z_bot + side_h * 0.5, 0.10, side_h)
        add_bar(local_x + w * 0.5 - 0.05, z_bot + side_h * 0.5, 0.10, side_h)
        add_bar(local_x, z_spr, w - 0.04, 0.10, bd=0.10)
        add_exact_semicircular_arch_band(
            bm, local_x, fy, z_spr, r - 0.10, r, (r - 0.10) * 0.72, r * 0.72, frame_d, n_seg=16, xform=xform,
        )
        # Curved top fanlight vent arch: concentric INNER semicircular arch ring + 7 radial spokes!
        r_mid = r * 0.55
        add_exact_semicircular_arch_band(
            bm, local_x, fy, z_spr, r_mid - 0.028, r_mid + 0.028, (r_mid - 0.028) * 0.72, (r_mid + 0.028) * 0.72, 0.055, n_seg=14, xform=xform,
        )
        for sp_i in range(1, 8):
            ang = math.pi * (sp_i / 8.0)
            p_in = (local_x, z_spr)
            p_out = (local_x + math.cos(ang) * (r - 0.09), z_spr + math.sin(ang) * (r - 0.09) * 0.72)
            add_diag_bar(p_in, p_out, thick=0.026, bd=0.052)

        # Heavy vertical door-jamb mullions separating central double doors (55%) from left/right sidelights
        door_half_w = w * 0.275
        add_bar(local_x - door_half_w, z_bot + side_h * 0.5, 0.11, side_h, bd=0.14)
        add_bar(local_x + door_half_w, z_bot + side_h * 0.5, 0.11, side_h, bd=0.14)

        kick_h = min(0.96, side_h * 0.43)
        z_gl0 = z_bot + kick_h + 0.075
        gl_h = max(0.4, (z_spr - 0.05) - z_gl0)
        z_gl_mid = z_gl0 + gl_h * 0.5

        # A. Static Flanking Sidelights: 3 narrow vertical strips + SMALL COMPACT CENTERED DIAMOND (details-02.png!)
        for s_dir in (-1.0, 1.0):
            sx_in = local_x + s_dir * (door_half_w + 0.045)
            sx_out = local_x + s_dir * (w * 0.5 - 0.055)
            sx_c = (sx_in + sx_out) * 0.5
            sw = abs(sx_out - sx_in)
            add_bar(sx_c, z_bot + 0.05, sw + 0.04, 0.10)
            add_bar(sx_c, z_bot + kick_h + 0.04, sw + 0.04, 0.075, bd=0.088)
            place_local_box(f"{name}_SideKick_{'L' if s_dir < 0 else 'R'}", (sw, 0.048, kick_h), (sx_c, 0.11, z_bot + kick_h * 0.5 + 0.03), mats["mahogany"], bevel=0.003)
            add_bar(sx_c - sw * 0.28, z_gl_mid, 0.018, gl_h, bd=0.040)
            add_bar(sx_c + sw * 0.28, z_gl_mid, 0.018, gl_h, bd=0.040)
            d_hw = sw * 0.28
            d_hh = gl_h * 0.145
            add_bar(sx_c, (z_gl0 + (z_gl_mid - d_hh)) * 0.5, 0.020, (z_gl_mid - d_hh) - z_gl0, bd=0.042)
            add_bar(sx_c, ((z_gl_mid + d_hh) + (z_gl0 + gl_h)) * 0.5, 0.020, (z_gl0 + gl_h) - (z_gl_mid + d_hh), bd=0.042)
            add_diag_bar((sx_c, z_gl_mid - d_hh), (sx_c + d_hw, z_gl_mid), thick=0.020, bd=0.044)
            add_diag_bar((sx_c + d_hw, z_gl_mid), (sx_c, z_gl_mid + d_hh), thick=0.020, bd=0.044)
            add_diag_bar((sx_c, z_gl_mid + d_hh), (sx_c - d_hw, z_gl_mid), thick=0.020, bd=0.044)
            add_diag_bar((sx_c - d_hw, z_gl_mid), (sx_c, z_gl_mid - d_hh), thick=0.020, bd=0.044)

        # B. TWO REAL HINGED SWINGING DOUBLE DOOR LEAVES (thick solid mahogany, tight jamb fit, half-open inward!)
        leaf_w = door_half_w - 0.016
        leaf_h = side_h - 0.022
        leaf_d = 0.082
        # Left leaf cracked ajar 24° inward (+Z rot swings +X edge into +Y corridor);
        # Right leaf swung half-open 60° inward (-Z rot swings -X edge into +Y corridor)!
        for side_tag, hinge_lx, u_sign, swing_deg in [
            ("L", local_x - door_half_w + 0.042,  1.0,  24.0),
            ("R", local_x + door_half_w - 0.042, -1.0, -60.0),
        ]:
            # Hinged door-leaf pivot transform (in world space, local origin sits right on the hinge pin!)
            xf_hinge = xform @ Matrix.Translation((hinge_lx, fy + 0.02, z_bot + 0.004)) @ Matrix.Rotation(math.radians(swing_deg), 4, "Z")

            lf_mesh = bpy.data.meshes.new(f"{name}_DoorLeaf_{side_tag}_Mesh")
            bml = bmesh.new()

            def lbar(ux, lz, bw, bh, bd=leaf_d):
                bmesh.ops.create_cube(bml, size=1.0, matrix=Matrix.Translation((ux, 0.0, lz)) @ Matrix.Diagonal((bw, bd, bh, 1.0)))

            def ldiag(p0_uz, p1_uz, thick=0.020, bd=0.052):
                p0 = Vector((p0_uz[0], 0.0, p0_uz[1]))
                p1 = Vector((p1_uz[0], 0.0, p1_uz[1]))
                dv = p1 - p0
                if dv.length < 1e-4:
                    return
                ang = math.atan2(dv.x, dv.z)
                bmesh.ops.create_cube(bml, size=1.0, matrix=Matrix.Translation((p0 + p1) * 0.5) @ Matrix.Rotation(ang, 4, "Y") @ Matrix.Diagonal((thick, bd, dv.length, 1.0)))

            u_mid = u_sign * (leaf_w * 0.5)
            # Thick solid outer stiles + top/bottom/lock rails + recessed solid lower mahogany panel
            lbar(u_sign * 0.042, leaf_h * 0.5, 0.084, leaf_h)
            lbar(u_sign * (leaf_w - 0.042), leaf_h * 0.5, 0.084, leaf_h)
            lbar(u_mid, 0.055, leaf_w, 0.110)
            lbar(u_mid, leaf_h - 0.048, leaf_w, 0.096)
            lbar(u_mid, kick_h + 0.036, leaf_w, 0.088)
            lbar(u_mid, kick_h * 0.5 + 0.02, leaf_w - 0.10, kick_h - 0.04, bd=0.054)

            # Upper leaded windowpane 3x4 grid + ornate central circular/oval wrought-iron rosette medallion!
            lgl0 = kick_h + 0.068
            lgl_h = max(0.35, (leaf_h - 0.080) - lgl0)
            lgl_mid = lgl0 + lgl_h * 0.5
            in_w = leaf_w - 0.12
            for cf in (-0.18, 0.18):
                lbar(u_mid + in_w * cf, lgl_mid, 0.018, lgl_h, bd=0.036)
            for rk in (1, 2, 3):
                lbar(u_mid, lgl0 + lgl_h * (rk / 4.0), in_w, 0.018, bd=0.036)
            med_rx = in_w * 0.28
            med_rz = lgl_h * 0.17
            for mi in range(10):
                a0, a1 = math.tau * (mi / 10.0), math.tau * ((mi + 1) / 10.0)
                ldiag((u_mid + math.cos(a0) * med_rx, lgl_mid + math.sin(a0) * med_rz), (u_mid + math.cos(a1) * med_rx, lgl_mid + math.sin(a1) * med_rz))
            ldiag((u_mid - med_rx * 0.65, lgl_mid - med_rz * 0.65), (u_mid + med_rx * 0.65, lgl_mid + med_rz * 0.65), thick=0.014)
            ldiag((u_mid - med_rx * 0.65, lgl_mid + med_rz * 0.65), (u_mid + med_rx * 0.65, lgl_mid - med_rz * 0.65), thick=0.014)

            bmesh.ops.recalc_face_normals(bml, faces=bml.faces)
            bml.to_mesh(lf_mesh)
            bml.free()
            lf_obj = bpy.data.objects.new(f"{name}_DoorLeaf_{side_tag}", lf_mesh)
            lf_obj.matrix_world = xf_hinge
            link_obj(lf_obj, col)
            assign_mat(lf_obj, mats["mahogany"])

            # Swinging door-leaf glass pane + brass pull handles parented to this hinged door leaf!
            lg_mesh = bpy.data.meshes.new(f"{name}_DoorLeafGlass_{side_tag}_Mesh")
            bmg = bmesh.new()
            bmesh.ops.create_cube(bmg, size=1.0, matrix=Matrix.Translation((u_mid, 0.0, lgl_mid)) @ Matrix.Diagonal((in_w, 0.012, lgl_h, 1.0)))
            bmesh.ops.recalc_face_normals(bmg, faces=bmg.faces)
            bmg.to_mesh(lg_mesh)
            bmg.free()
            lg_obj = bpy.data.objects.new(f"{name}_DoorLeafGlass_{side_tag}", lg_mesh)
            lg_obj.parent = lf_obj
            link_obj(lg_obj, col)
            assign_mat(lg_obj, mats["conservatory_glass"])

            hp_mesh = bpy.data.meshes.new(f"{name}_DoorPull_{side_tag}_Mesh")
            bmh = bmesh.new()
            for pys in (-0.045, 0.045):
                bmesh.ops.create_cube(bmh, size=1.0, matrix=Matrix.Translation((u_sign * (leaf_w - 0.075), pys, kick_h + 0.03)) @ Matrix.Diagonal((0.020, 0.036, 0.15, 1.0)))
            bmh.to_mesh(hp_mesh)
            bmh.free()
            hp_obj = bpy.data.objects.new(f"{name}_DoorPull_{side_tag}", hp_mesh)
            hp_obj.parent = lf_obj
            link_obj(hp_obj, col)
            assign_mat(hp_obj, mats["brass"])

    elif arched:
        # Curved-top arched window ('curve' + 'window' in details-02.png: crisp radial arch top + dense 3x5 casement grid!)
        r = w * 0.5
        z_spr = z_bot + h - r * 0.72
        side_h = z_spr - z_bot
        add_bar(local_x - w * 0.5 + 0.045, z_bot + side_h * 0.5, 0.09, side_h)
        add_bar(local_x + w * 0.5 - 0.045, z_bot + side_h * 0.5, 0.09, side_h)
        add_bar(local_x, z_bot + 0.045, w, 0.09)
        add_bar(local_x, z_spr, w - 0.04, 0.068, bd=0.080)
        add_exact_semicircular_arch_band(
            bm, local_x, fy, z_spr, r - 0.09, r, (r - 0.09) * 0.72, r * 0.72, frame_d, n_seg=14, xform=xform,
        )
        for sp_i in range(1, 6):
            ang = math.pi * (sp_i / 6.0)
            p_in = (local_x, z_spr)
            p_out = (local_x + math.cos(ang) * (r - 0.08), z_spr + math.sin(ang) * (r - 0.08) * 0.72)
            add_diag_bar(p_in, p_out, thick=0.024, bd=0.050)
        for c_i in range(1, cols):
            mx = (local_x - w * 0.5) + w * (c_i / cols)
            add_bar(mx, z_bot + side_h * 0.5, 0.028, side_h, bd=0.050)
        for r_i in range(1, rows):
            mz = z_bot + side_h * (r_i / rows)
            add_bar(local_x, mz, w - 0.06, 0.026, bd=0.050)
    else:
        # Outer window frame surround
        add_bar(local_x - w * 0.5 + 0.045, z_bot + h * 0.5, 0.09, h)
        add_bar(local_x + w * 0.5 - 0.045, z_bot + h * 0.5, 0.09, h)
        add_bar(local_x, z_bot + 0.045, w, 0.09)
        add_bar(local_x, z_bot + h - 0.045, w, 0.09)

        if h > 1.85 and w > 1.4:
            # EXACT details-01.jpg SHOWA WINDOW LAYOUT:
            # Top 24% = 'window vent' transom strip with dense vertical vent slats + louvers!
            # Bottom 76% = 'windows' split into 3 chunky casement frames, each with dense 2x4 vertical panes!
            z_tr = z_bot + h * 0.76
            lo_h = z_tr - (z_bot + 0.045)
            hi_h = (z_bot + h - 0.045) - z_tr
            # Thick horizontal transom bar separating lower windows from upper window vent
            add_bar(local_x, z_tr, w - 0.04, 0.095, bd=0.095)

            # Upper 'window vent' transom: dense vertical mini-mullions + 2 horizontal ventilation louver rails!
            n_vent_cols = max(8, int(w * 4.0))
            for vc in range(1, n_vent_cols):
                vx = (local_x - w * 0.5 + 0.045) + (w - 0.09) * (vc / n_vent_cols)
                add_bar(vx, z_tr + hi_h * 0.5, 0.022, hi_h, bd=0.048)
            for vr in (0.34, 0.68):
                add_bar(local_x, z_tr + hi_h * vr, w - 0.08, 0.022, bd=0.045)

            # Lower 'windows': 3 main vertical casement frames + fine 2x4 vertical pane muntins inside each!
            n_sec = 3 if w >= 2.2 else 2
            sec_w = (w - 0.09) / n_sec
            for s_i in range(n_sec):
                sx0 = (local_x - w * 0.5 + 0.045) + s_i * sec_w
                if s_i > 0:
                    # Bold main vertical casement mullion divider
                    add_bar(sx0, z_bot + 0.045 + lo_h * 0.5, 0.072, lo_h, bd=0.088)
                # Fine center vertical sash muntin inside each tall casement section
                add_bar(sx0 + sec_w * 0.5, z_bot + 0.045 + lo_h * 0.5, 0.024, lo_h, bd=0.048)
                # Fine 4-tier horizontal pane sash muntins
                for r_i in range(1, 4):
                    mz = (z_bot + 0.045) + lo_h * (r_i / 4.0)
                    add_bar(sx0 + sec_w * 0.5, mz, sec_w - 0.03, 0.024, bd=0.048)
        else:
            for c_i in range(1, cols):
                mx = (local_x - w * 0.5) + w * (c_i / cols)
                add_bar(mx, z_bot + h * 0.5, 0.040, h - 0.06, bd=0.055)
            for r_i in range(1, rows):
                mz = z_bot + h * (r_i / rows)
                add_bar(local_x, mz, w - 0.06, 0.036, bd=0.055)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()
    mull_obj = bpy.data.objects.new(name + "_Mullions", mesh)
    link_obj(mull_obj, col)
    assign_mat(mull_obj, mull_mat)


def build_curved_resort_wing(name_prefix, theta0_deg, theta1_deg, r_wall, bay_specs, wall_h, col, mats, stucco_mat, trim_mat, has_second_story=False):
    """Builds a TRUE CURVED CIRCULAR section of the abandoned Showa-era hot spring resort:
    - Smooth circular outer core wall, plinth, entablature & projecting cornice
    - Tangential classical pilasters with fluted capitals & stepped corbel brackets (08.png!)
    - Window drip hoods/canopies, vertical rusted drainpipes (08.png & 11.png!)
    - Smooth curved recessed-arch roofline parapet frieze
    - Optional curved 2nd-story setback + clerestory windows + rooftop safety railings!"""
    # 1. Curved hollow perimeter shell: lower dado plinth + upper entablature ONLY (window zone stays genuinely
    # hollow & open into the ruined interior corridor behind the facade, with pilasters framing every bay!)
    shell_mesh = bpy.data.meshes.new(f"{name_prefix}_CurvedShell_Mesh")
    bm = bmesh.new()
    n_seg = max(24, len(bay_specs) * 6)
    d_th_shell = (theta1_deg - theta0_deg) / len(bay_specs)
    # Build lower dado plinth (Z=0..0.88m) ONLY under window bays; leave GRAND_ARCH doorways 100% open to floor (Z=0.16m)!
    for bi_s, bt_s in enumerate(bay_specs):
        ta_s = theta0_deg + bi_s * d_th_shell
        tb_s = ta_s + d_th_shell
        if bt_s == "GRAND_ARCH":
            add_curved_ring_box(bm, r_wall - 0.06, r_wall + 0.56, 0.0, 0.16, ta_s, tb_s, 4)
        else:
            add_curved_ring_box(bm, r_wall - 0.06, r_wall + 0.56, 0.0, 0.88, ta_s, tb_s, 6)
    add_curved_ring_box(bm, r_wall - 0.12, r_wall + 0.56, wall_h - 0.72, wall_h, theta0_deg, theta1_deg, n_seg)  # upper entablature
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(shell_mesh)
    bm.free()
    shell_obj = bpy.data.objects.new(f"{name_prefix}_CurvedShell", shell_mesh)
    link_obj(shell_obj, col)
    assign_mat(shell_obj, stucco_mat)

    # Projecting curved cornice molding (trim material)
    corn_mesh = bpy.data.meshes.new(f"{name_prefix}_Cornice_Mesh")
    bm = bmesh.new()
    add_curved_ring_box(bm, r_wall - 0.42, r_wall + 0.55, wall_h - 0.05, wall_h + 0.22, theta0_deg, theta1_deg, n_seg)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(corn_mesh)
    bm.free()
    corn_obj = bpy.data.objects.new(f"{name_prefix}_Cornice", corn_mesh)
    link_obj(corn_obj, col)
    assign_mat(corn_obj, trim_mat)

    # 2. Curved Arched Roofline Parapet Frieze following circular arc!
    n_parapet = max(8, int(abs(theta1_deg - theta0_deg) / 5.2))
    build_curved_arcade_ring(
        f"{name_prefix}_RoofParapet",
        r_ring=r_wall - 0.02, z_bot=wall_h + 0.22, z_top=wall_h + 1.18,
        theta0_deg=theta0_deg, theta1_deg=theta1_deg, n_arches=n_parapet,
        col=col, mat=stucco_mat, thick=0.26,
    )

    # 3. Classical Pilasters with Stepped Corbel Brackets (08.png!), Window Canopies, Drainpipes & Windows per Bay!
    n_bays = len(bay_specs)
    d_th = (theta1_deg - theta0_deg) / n_bays
    bay_chord = 2.0 * r_wall * math.sin(math.radians(abs(d_th) * 0.5))

    pil_mesh = bpy.data.meshes.new(f"{name_prefix}_Pilasters_Mesh")
    bm_p = bmesh.new()
    pipe_objs = []

    for i in range(n_bays + 1):
        th_p = theta0_deg + i * d_th
        xf = rot_frame_matrix(r_wall, th_p, 0.0)
        # Main pilaster pier (deep structural piers separating bays cleanly into the hollow interior!)
        bmesh.ops.create_cube(bm_p, size=1.0, matrix=xf @ Matrix.Translation((0, 0.14, wall_h * 0.5)) @ Matrix.Diagonal((0.72, 0.84, wall_h - 0.04, 1.0)))
        # Base plinth + sculpted CURVED CONCAVE FLUTED CORBEL ORNAMENT under cornice (exact match to 08-ref.png & details-02.png!)
        bmesh.ops.create_cube(bm_p, size=1.0, matrix=xf @ Matrix.Translation((0, -0.10, 0.36)) @ Matrix.Diagonal((0.78, 0.56, 0.28, 1.0)))
        add_fluted_concave_corbel(bm_p, xf, cx=0.0, y_wall=-0.10, z_bot=wall_h - 0.96, z_top=wall_h - 0.08, width=0.74, depth=0.48, n_flutes=6)

        # Bold paired brown/bronze vertical exterior wall pipes with collar bands (seen prominently in 08.png!)
        if i % 2 == 1 and i < n_bays:
            p_bot = xf @ Vector((0.40, -0.22, 0.15))
            p_top = xf @ Vector((0.40, -0.22, wall_h + 0.12))
            p_bend = xf @ Vector((0.40, 0.18, wall_h + 0.28))
            create_tube_along_points(f"{name_prefix}_BronzeRiser_{i}", [tuple(p_bot), tuple(p_top), tuple(p_bend)], 0.082, col, mats["bronze_pipe"], profile="ROUND")
            # Companion thinner vertical pipe beside the main bronze riser (08.png!)
            c_bot = xf @ Vector((0.56, -0.20, 0.15))
            c_top = xf @ Vector((0.56, -0.20, wall_h + 0.05))
            create_tube_along_points(f"{name_prefix}_ConduitPipe_{i}", [tuple(c_bot), tuple(c_top)], 0.038, col, mats["bronze_pipe"], profile="ROUND")
            # Pipe flange rings, concrete-entry base escutcheon & mounting bracket collars
            for cz, frad, fdep in ((0.18, 0.135, 0.06), (0.95, 0.112, 0.065), (2.25, 0.112, 0.065), (3.55, 0.112, 0.065)):
                cp = xf @ Vector((0.40, -0.22, cz))
                bpy.ops.mesh.primitive_cylinder_add(vertices=16, radius=frad, depth=fdep, location=cp)
                fl = bpy.context.active_object
                fl.name = f"{name_prefix}_PipeCollar_{i}_{cz:.2f}"
                link_obj(fl, col)
                assign_mat(fl, mats["bronze_pipe"])
            # Top coupling cap on companion conduit pipe so it doesn't end as a raw flat cut
            cc_p = xf @ Vector((0.56, -0.20, wall_h + 0.05))
            bpy.ops.mesh.primitive_cylinder_add(vertices=12, radius=0.054, depth=0.045, location=cc_p)
            cc_o = bpy.context.active_object
            cc_o.name = f"{name_prefix}_ConduitCap_{i}"
            link_obj(cc_o, col)
            assign_mat(cc_o, mats["bronze_pipe"])

    bmesh.ops.recalc_face_normals(bm_p, faces=bm_p.faces)
    bm_p.to_mesh(pil_mesh)
    bm_p.free()
    pil_obj = bpy.data.objects.new(f"{name_prefix}_Pilasters", pil_mesh)
    link_obj(pil_obj, col)
    assign_mat(pil_obj, stucco_mat)

    # Populate each bay's windows or grand arched mahogany entrance!
    for b_i, btype in enumerate(bay_specs):
        th_mid = theta0_deg + (b_i + 0.5) * d_th
        xf = rot_frame_matrix(r_wall, th_mid, 0.0)
        win_w = min(bay_chord - 0.72, 3.15)

        if btype == "GRAND_ARCH":
            gw = min(bay_chord - 0.72, 2.75)
            gh = wall_h - 0.92
            z_spr = 0.16 + (gh - 0.10) - (gw - 0.14) * 0.5 * 0.72
            arch_rz = (gw - 0.14) * 0.5 * 0.72
            # Solid curved arch wall spandrel + proud curved surround + deep 'roofing' concrete entrance awning
            # canopy ('08-ref.png' & 'details-02.png') + crisp projecting entrance steps & side curb posts ('stair'!)
            arch_m = bpy.data.meshes.new(f"{name_prefix}_GrandArchSurround_{b_i}_Mesh")
            bm_a = bmesh.new()
            add_arched_wall_spandrel_and_hood(
                bm_a, xf, cx=0.0, z_bot=0.16, z_wall_top=wall_h - 0.68,
                bay_x0=-(bay_chord * 0.5 - 0.32), bay_x1=(bay_chord * 0.5 - 0.32),
                win_w=gw - 0.14, z_spr=z_spr, arch_rz=arch_rz, y_center=0.14, wall_d=0.58,
            )
            # Deep projecting flat concrete entrance canopy roof ('roofing' / 'this above window' in 08-ref.png & details-02.png!)
            z_can = wall_h - 0.62
            bmesh.ops.create_cube(bm_a, size=1.0, matrix=xf @ Matrix.Translation((0.0, -0.46, z_can)) @ Matrix.Diagonal((gw + 1.08, 0.78, 0.18, 1.0)))
            bmesh.ops.create_cube(bm_a, size=1.0, matrix=xf @ Matrix.Translation((0.0, -0.50, z_can + 0.11)) @ Matrix.Diagonal((gw + 1.16, 0.86, 0.09, 1.0)))
            bmesh.ops.create_cube(bm_a, size=1.0, matrix=xf @ Matrix.Translation((0.0, -0.34, z_can - 0.12)) @ Matrix.Diagonal((gw + 0.92, 0.54, 0.08, 1.0)))
            for s_cor in (-1.0, 1.0):
                add_fluted_concave_corbel(bm_a, xf, cx=s_cor * (gw * 0.5 + 0.24), y_wall=-0.10, z_bot=z_can - 0.50, z_top=z_can - 0.08, width=0.22, depth=0.54, n_flutes=3)
            # Crisp concrete entrance threshold steps & tall flanking concrete curb posts visible at waterline ('stair' in details-02.png!)
            bmesh.ops.create_cube(bm_a, size=1.0, matrix=xf @ Matrix.Translation((0.0, -0.46, 0.16)) @ Matrix.Diagonal((gw + 0.16, 0.68, 0.22, 1.0)))
            bmesh.ops.create_cube(bm_a, size=1.0, matrix=xf @ Matrix.Translation((0.0, -0.96, 0.09)) @ Matrix.Diagonal((gw + 0.28, 0.52, 0.20, 1.0)))
            for s_st in (-1.0, 1.0):
                bmesh.ops.create_cube(bm_a, size=1.0, matrix=xf @ Matrix.Translation((s_st * (gw * 0.5 + 0.08), -0.82, 0.34)) @ Matrix.Diagonal((0.20, 0.96, 0.54, 1.0)))
                bmesh.ops.create_cube(bm_a, size=1.0, matrix=xf @ Matrix.Translation((s_st * (gw * 0.5 + 0.08), -1.16, 0.38)) @ Matrix.Diagonal((0.24, 0.24, 0.60, 1.0)))
            bmesh.ops.recalc_face_normals(bm_a, faces=bm_a.faces)
            bm_a.to_mesh(arch_m)
            bm_a.free()
            a_obj = bpy.data.objects.new(f"{name_prefix}_GrandArchSurround_{b_i}", arch_m)
            link_obj(a_obj, col)
            assign_mat(a_obj, stucco_mat)

            build_rotunda_window_in_bay(
                f"{name_prefix}_GrandDoors_{b_i}", xf, 0.0, 0.16, gw - 0.14, gh - 0.10, 4, 4,
                col, mats, arched=True, mahogany_doors=True,
            )
        elif btype == "ARCH_WIN":
            # Dedicated tall narrow CURVED-TOP arched window set inside a solid stucco wall bay
            # with proud curved concrete arch surround & curved brow hood (EXACT 'curve' + 'window' in details-02.png!)
            aw = min(1.52, win_w * 0.50)
            ah = wall_h - 1.72
            z_spr = 0.88 + ah - (aw * 0.5) * 0.72
            arch_rz = (aw * 0.5) * 0.72
            aw_m = bpy.data.meshes.new(f"{name_prefix}_ArchWinWall_{b_i}_Mesh")
            bm_aw = bmesh.new()
            add_arched_wall_spandrel_and_hood(
                bm_aw, xf, cx=0.0, z_bot=0.86, z_wall_top=wall_h - 0.68,
                bay_x0=-(bay_chord * 0.5 - 0.32), bay_x1=(bay_chord * 0.5 - 0.32),
                win_w=aw, z_spr=z_spr, arch_rz=arch_rz, y_center=0.14, wall_d=0.58,
            )
            bmesh.ops.recalc_face_normals(bm_aw, faces=bm_aw.faces)
            bm_aw.to_mesh(aw_m)
            bm_aw.free()
            aw_obj = bpy.data.objects.new(f"{name_prefix}_ArchWinWall_{b_i}", aw_m)
            link_obj(aw_obj, col)
            assign_mat(aw_obj, stucco_mat)

            build_rotunda_window_in_bay(
                f"{name_prefix}_ArchWin_{b_i}", xf, 0.0, 0.88, aw, ah, 3, 5,
                col, mats, arched=True,
            )
        elif btype in ("ARCH_PLUS_RECT", "RECT_PLUS_ARCH"):
            # Tall curved-top window beside a rectangular multi-pane window, with solid curved spandrel wall
            # closing cleanly around the curved-top window ('curve' + 'window' in details-02.png & 02-door-closeup.png!)
            arch_on_right = (btype == "RECT_PLUS_ARCH")  # +X in rot_frame_matrix faces smaller theta (RIGHT in camera view!)
            aw = win_w * 0.36
            rw = win_w * 0.52
            ah = wall_h - 1.72
            ax = (win_w * 0.30) if arch_on_right else (-win_w * 0.30)
            rx = (-win_w * 0.22) if arch_on_right else (win_w * 0.22)
            z_spr = 0.88 + ah - (aw * 0.5) * 0.72
            arch_rz = (aw * 0.5) * 0.72

            sp_m = bpy.data.meshes.new(f"{name_prefix}_ComboArchWall_{b_i}_Mesh")
            bm_sp = bmesh.new()
            bx0 = (ax - aw * 0.5 - 0.14) if arch_on_right else (-(bay_chord * 0.5 - 0.32))
            bx1 = (bay_chord * 0.5 - 0.32) if arch_on_right else (ax + aw * 0.5 + 0.14)
            add_arched_wall_spandrel_and_hood(
                bm_sp, xf, cx=ax, z_bot=0.86, z_wall_top=wall_h - 0.68,
                bay_x0=bx0, bay_x1=bx1, win_w=aw, z_spr=z_spr, arch_rz=arch_rz, y_center=0.14, wall_d=0.58,
            )
            # Deep projecting window brow hood ('this above window' in 08-ref.png!) over the rectangular window side
            z_hd = wall_h - 0.76
            bmesh.ops.create_cube(bm_sp, size=1.0, matrix=xf @ Matrix.Translation((rx, -0.38, z_hd)) @ Matrix.Diagonal((rw + 0.26, 0.62, 0.18, 1.0)))
            bmesh.ops.recalc_face_normals(bm_sp, faces=bm_sp.faces)
            bm_sp.to_mesh(sp_m)
            bm_sp.free()
            sp_obj = bpy.data.objects.new(f"{name_prefix}_ComboArchWall_{b_i}", sp_m)
            link_obj(sp_obj, col)
            assign_mat(sp_obj, stucco_mat)

            build_rotunda_window_in_bay(
                f"{name_prefix}_SideArch_{b_i}", xf, ax, 0.88, aw, ah, 3, 5,
                col, mats, arched=True,
            )
            build_rotunda_window_in_bay(
                f"{name_prefix}_SideRect_{b_i}", xf, rx, 0.88, rw, ah, 3, 4,
                col, mats, arched=False,
            )
        else:  # WIDE_RECT
            # Bold deep projecting concrete window brow canopy ('this above window' in 08-ref.png!)
            # with stepped upper fascia lip, recessed soffit & curved side brackets!
            hood_m = bpy.data.meshes.new(f"{name_prefix}_Hood_{b_i}_Mesh")
            bm_h = bmesh.new()
            z_hd = wall_h - 0.76
            bmesh.ops.create_cube(bm_h, size=1.0, matrix=xf @ Matrix.Translation((0.0, -0.38, z_hd)) @ Matrix.Diagonal((win_w + 0.34, 0.62, 0.18, 1.0)))
            bmesh.ops.create_cube(bm_h, size=1.0, matrix=xf @ Matrix.Translation((0.0, -0.42, z_hd + 0.10)) @ Matrix.Diagonal((win_w + 0.40, 0.68, 0.08, 1.0)))
            bmesh.ops.create_cube(bm_h, size=1.0, matrix=xf @ Matrix.Translation((0.0, -0.26, z_hd - 0.12)) @ Matrix.Diagonal((win_w + 0.22, 0.38, 0.08, 1.0)))
            for s_hc in (-1.0, 1.0):
                bmesh.ops.create_cube(bm_h, size=1.0, matrix=xf @ Matrix.Translation((s_hc * (win_w * 0.5 + 0.08), -0.32, z_hd - 0.16)) @ Matrix.Diagonal((0.16, 0.46, 0.20, 1.0)))
            bmesh.ops.recalc_face_normals(bm_h, faces=bm_h.faces)
            bm_h.to_mesh(hood_m)
            bm_h.free()
            h_obj = bpy.data.objects.new(f"{name_prefix}_Hood_{b_i}", hood_m)
            link_obj(h_obj, col)
            assign_mat(h_obj, trim_mat)

            build_rotunda_window_in_bay(
                f"{name_prefix}_WideWin_{b_i}", xf, 0.0, 0.88, win_w, wall_h - 1.72, 5, 4,
                col, mats, arched=False,
            )

    # 4. Optional Curved 2nd-Story Setback + Clerestory Strip Windows + Slatted Concrete Rooftop Balustrade ('this' in details-01.jpg!)
    if has_second_story:
        r2 = r_wall + 2.1
        th2_a = theta0_deg + 4.0
        th2_b = theta1_deg - 4.0
        s2_mesh = bpy.data.meshes.new(f"{name_prefix}_Story2_Mesh")
        bm2 = bmesh.new()
        add_curved_ring_box(bm2, r2 + 0.38, r2 + 4.4, wall_h + 0.2, wall_h + 2.85, th2_a, th2_b, 28)
        add_curved_ring_box(bm2, r2 - 0.10, r2 + 4.5, wall_h + 2.80, wall_h + 3.05, th2_a, th2_b, 28)
        bmesh.ops.recalc_face_normals(bm2, faces=bm2.faces)
        bm2.to_mesh(s2_mesh)
        bm2.free()
        s2_obj = bpy.data.objects.new(f"{name_prefix}_Story2", s2_mesh)
        link_obj(s2_obj, col)
        assign_mat(s2_obj, stucco_mat)

        # Clerestory horizontal windows on curved 2nd floor
        n_s2 = 6
        d_s2 = (th2_b - th2_a) / n_s2
        for j in range(n_s2):
            th_m = th2_a + (j + 0.5) * d_s2
            xf2 = rot_frame_matrix(r2, th_m, 0.0)
            build_rotunda_window_in_bay(
                f"{name_prefix}_S2Win_{j}", xf2, 0.0, wall_h + 1.15, 2.75, 1.25, 4, 2,
                col, mats, arched=False,
            )

        # Iconic Curved RUSTY METAL PICKET FENCE RAILING along the 2nd-story rooftop edge
        # (EXACT match to 'metal rusty fences' in details-05.png!)
        r_bal = r2 + 0.16
        z_b0 = wall_h + 3.05
        z_b1 = wall_h + 3.98
        bal_mesh = bpy.data.meshes.new(f"{name_prefix}_TopMetalFence_Mesh")
        bm_b = bmesh.new()
        # Slender horizontal bottom rail, mid stringer, and top steel handrail
        add_curved_ring_box(bm_b, r_bal - 0.026, r_bal + 0.026, z_b0 + 0.03, z_b0 + 0.075, th2_a, th2_b, 36)
        add_curved_ring_box(bm_b, r_bal - 0.028, r_bal + 0.028, z_b1 - 0.055, z_b1, th2_a, th2_b, 36)
        # Dense slender vertical iron pickets (~0.17m spacing) + slim structural steel stanchion posts!
        arc_len = r_bal * math.radians(abs(th2_b - th2_a))
        n_bal = max(36, int(arc_len / 0.17))
        bal_h = (z_b1 - 0.04) - (z_b0 + 0.03)
        bal_zc = (z_b0 + 0.03) + bal_h * 0.5
        for bi in range(n_bal + 1):
            th_b = th2_a + (th2_b - th2_a) * (bi / n_bal)
            xf_b = rot_frame_matrix(r_bal, th_b, bal_zc)
            if bi % 11 == 0 or bi == n_bal:
                # Slim square structural iron fence post
                bmesh.ops.create_cube(bm_b, size=1.0, matrix=xf_b @ Matrix.Diagonal((0.052, 0.052, bal_h + 0.08, 1.0)))
            else:
                # Slender vertical rusted metal fence picket bar!
                bmesh.ops.create_cube(bm_b, size=1.0, matrix=xf_b @ Matrix.Diagonal((0.022, 0.024, bal_h + 0.01, 1.0)))
        bmesh.ops.recalc_face_normals(bm_b, faces=bm_b.faces)
        bm_b.to_mesh(bal_mesh)
        bm_b.free()
        bal_obj = bpy.data.objects.new(f"{name_prefix}_TopMetalFence", bal_mesh)
        link_obj(bal_obj, col)
        assign_mat(bal_obj, mats["rust_steel"])


def build_right_conservatory_perimeter(col, mats):
    """Builds the right-side perimeter spanning theta = -28° -> 44° (332° -> 44°),
    closely matching references/04.jpg (source of truth):
    - 5 descending curved concrete stairs rising up to a wide concrete promenade floor (R = 17.85..19.25m, Z = 0.72m)
    - Short imperfect dwarf wall (painted stucco with irregular exposed 3D brick patches showing through) before the concrete frame
    - Bold pale concrete structural frames standing in front of open rusty/weathered metal fence rods (NO glass in fence bays;
      several rods authentically half-broken/snapped/bent!) + thin curved metal arch ribs in upper transom bays
    - Far-right glazed entrance pavilion with dark-framed glass double doors, curved front fascia panel,
      slender curved steel roof-rib frame, sweeping arched canopy band & golden-yellow crest ornaments
    - Small concrete utility buildings, rusted horizontal tank, tall pole, orange cone, rubble, grass & lush bushes!"""
    rng = random.Random(808)
    conc_mat = mats["concrete_sill"]
    brick_mat = mats["brick"]
    mull_mat = mats["window_mullion"]
    glass_mat = mats["conservatory_glass"]
    rust_mat = mats["rust_steel"]
    stucco_l = mats["left_building"]
    dark_mat = mats["dark_interior"]
    mortar_mat = mats["mortar_rubble"]
    gold_mat = mats["gold_ornament"]

    th_min, th_max = -28.0, 44.0
    r_fence = R_WALL + 0.65  # 19.25m -> leaves a generous ~1.4m concrete promenade floor at top of the 5 stairs!

    # 1. FIVE DESCENDING CURVED CONCRETE STAIRS + WIDE TOP PROMENADE FLOORING (04.jpg!)
    #    Stairs climb from waterline (R=16.35m, Z=0.0m) up to wide flat concrete floor (R=17.85..21.8m, Z=0.72m)
    st_mesh = bpy.data.meshes.new("RightConservatory_FiveStairs_Mesh")
    bm_st = bmesh.new()
    step_specs = [
        (16.35, 21.80, -0.08, 0.14),
        (16.72, 21.80,  0.14, 0.28),
        (17.09, 21.80,  0.28, 0.42),
        (17.46, 21.80,  0.42, 0.56),
        (17.83, 21.80,  0.56, 0.72),  # wide concrete flooring/promenade up the stairs before the brick wall!
    ]
    for r0, r1, z0, z1 in step_specs:
        add_curved_ring_box(bm_st, r0, r1, z0, z1, th_min, th_max, n_seg=36)
    # Raised ground terrace pad behind the fence so utility buildings & bushes sit solidly above water
    add_curved_ring_box(bm_st, 21.60, 27.20, -0.10, 0.68, th_min - 2.0, th_max + 1.0, n_seg=32)
    bmesh.ops.recalc_face_normals(bm_st, faces=bm_st.faces)
    bm_st.to_mesh(st_mesh)
    bm_st.free()
    st_obj = bpy.data.objects.new("RightConservatory_FiveStairs", st_mesh)
    link_obj(st_obj, col)
    assign_mat(st_obj, conc_mat)

    # 2. SHORT IMPERFECT PAINTED & EXPOSED-BRICK DWARF WALL BEFORE THE CONCRETE FRAME (04.jpg!)
    #    Real 3-layer construction:
    #    - Inner recessed grey mortar wall core (mats["mortar_rubble"])
    #    - Individual 3D running-bond clay bricks (mats["brick"]) seated on the front face with real recessed mortar joints!
    #    - High-res outer painted plaster coat (mats["left_building"]) with ORGANIC CURVED peeled/broken cutouts
    #      so every broken patch clearly reveals real 3D red-brown bricks & mortar lines underneath!
    r_dwarf = r_fence - 0.16  # sits right in front of / flush with the concrete frame base!
    dw_mortar_m = bpy.data.meshes.new("RightConservatory_DwarfWallMortarCore_Mesh")
    bm_dwm = bmesh.new()
    add_curved_ring_box(bm_dwm, r_dwarf - 0.140, r_dwarf + 0.155, 0.72, 1.34, -10.0, 44.0, n_seg=44)
    bmesh.ops.recalc_face_normals(bm_dwm, faces=bm_dwm.faces)
    bm_dwm.to_mesh(dw_mortar_m)
    bm_dwm.free()
    dwm_obj = bpy.data.objects.new("RightConservatory_DwarfWallMortarCore", dw_mortar_m)
    link_obj(dwm_obj, col)
    assign_mat(dwm_obj, mortar_mat)

    # Outer painted stucco/plaster coat with organic CURVED broken-away cutouts revealing the 3D bricks beneath!
    dw_plaster_m = bpy.data.meshes.new("RightConservatory_DwarfWallPaintedPlaster_Mesh")
    bm_dwp = bmesh.new()
    # Irregular curved spall cutouts: (center_th, center_z, half_th, half_z, phase)
    spall_blobs = [
        (-7.4, 1.04, 2.35, 0.30, 0.4),   # large curved peeled patch behind the orange cone & bush
        (-3.2, 0.90, 1.75, 0.24, 1.9),
        ( 2.8, 1.12, 2.40, 0.28, 3.1),   # sweeping upper-edge curved spall
        ( 6.4, 0.86, 1.60, 0.22, 4.7),
        (12.2, 1.02, 2.10, 0.27, 2.3),
        (19.6, 0.94, 2.65, 0.31, 0.9),   # wide non-uniform curved plaster break
        (24.2, 1.15, 1.55, 0.24, 5.2),
        (31.2, 1.00, 2.45, 0.29, 1.5),
        (38.8, 0.92, 2.30, 0.28, 3.8),
    ]

    def plaster_sdf(th_v, z_v):
        """Returns (min_d, blob_info) where min_d < 1.0 means plaster has peeled away exposing brick."""
        best_d = 999.0
        best_inf = None
        for b in spall_blobs:
            cth, cz, hth, hz, ph = b
            dth = (th_v - cth) / hth
            dz = (z_v - cz) / hz
            ang = math.atan2(dz, dth)
            # Smooth wavy organic curved break contour (natural curving plaster peel lines!)
            wave = (
                1.0
                + 0.24 * math.sin(ang * 2.0 + ph)
                + 0.16 * math.cos(ang * 3.0 - ph * 1.4)
                + 0.09 * math.sin(ang * 5.0 + ph * 0.7)
            )
            nd = math.hypot(dth, dz) / max(0.35, wave)
            if nd < best_d:
                best_d = nd
                best_inf = (b, ang, wave)
        return best_d, best_inf

    # Real 3D running-bond clay bricks built directly inside/around every peeled cutout so individual bricks & mortar lines pop!
    dw_bricks_m = bpy.data.meshes.new("RightConservatory_DwarfWallExposedBricks3D_Mesh")
    bm_dwb = bmesh.new()
    n_courses = 8
    course_h = (1.33 - 0.73) / n_courses
    brick_dth = 0.72  # ~0.24m brick length at R=19.1m
    mortar_gap_th = 0.055
    mortar_gap_z = 0.011
    for ci in range(n_courses):
        zb_lo = 0.73 + ci * course_h + mortar_gap_z * 0.5
        zb_hi = 0.73 + (ci + 1) * course_h - mortar_gap_z * 0.5
        zb_mid = (zb_lo + zb_hi) * 0.5
        stagger = (brick_dth * 0.5) if (ci % 2 == 1) else 0.0
        th_cur = -10.0 + stagger
        while th_cur < 43.8:
            th_b0 = th_cur + mortar_gap_th * 0.5
            th_b1 = min(44.0, th_cur + brick_dth - mortar_gap_th * 0.5)
            th_bm = (th_b0 + th_b1) * 0.5
            th_cur += brick_dth
            nd, _ = plaster_sdf(th_bm, zb_mid)
            if nd < 1.18 and th_b1 > th_b0 + 0.08:
                # Subtle organic per-brick relief depth so exposed brickwork looks tactile & weathered
                r_b_front = r_dwarf - 0.158 - rng.uniform(-0.004, 0.006)
                add_curved_ring_box(bm_dwb, r_b_front, r_dwarf - 0.132, zb_lo, zb_hi, th_b0, th_b1, n_seg=1)
    bmesh.ops.recalc_face_normals(bm_dwb, faces=bm_dwb.faces)
    bm_dwb.to_mesh(dw_bricks_m)
    bm_dwb.free()
    dwb_obj = bpy.data.objects.new("RightConservatory_DwarfWallExposedBricks3D", dw_bricks_m)
    link_obj(dwb_obj, col)
    assign_mat(dwb_obj, mats["brick_washed"])

    n_th_p = 144
    n_z_p = 12
    th_p0, th_p1 = -10.0, 44.0
    z_p0, z_p1 = 0.72, 1.34
    dth_p = (th_p1 - th_p0) / n_th_p
    dz_p = (z_p1 - z_p0) / n_z_p
    r_p_front = r_dwarf - 0.174
    r_p_back = r_dwarf - 0.140

    kept_p = [[False] * n_z_p for _ in range(n_th_p)]
    for it in range(n_th_p):
        tm = th_p0 + (it + 0.5) * dth_p
        for iz in range(n_z_p):
            zm = z_p0 + (iz + 0.5) * dz_p
            nd, _ = plaster_sdf(tm, zm)
            kept_p[it][iz] = (nd >= 1.0)

    vf_p = [[None] * (n_z_p + 1) for _ in range(n_th_p + 1)]
    vb_p = [[None] * (n_z_p + 1) for _ in range(n_th_p + 1)]
    for it in range(n_th_p + 1):
        tv = th_p0 + it * dth_p
        for iz in range(n_z_p + 1):
            zv = z_p0 + iz * dz_p
            adj_k, adj_h = 0, 0
            for dit in (-1, 0):
                for diz in (-1, 0):
                    ci, cj = it + dit, iz + diz
                    if 0 <= ci < n_th_p and 0 <= cj < n_z_p:
                        if kept_p[ci][cj]:
                            adj_k += 1
                        else:
                            adj_h += 1
            if adj_k == 0:
                continue
            th_u, z_u = tv, zv
            r_fu = r_p_front
            if adj_h > 0:
                # Snap boundary vertices directly onto the smooth curved spall line (zero stair-stepping!)
                nd, inf = plaster_sdf(tv, zv)
                if inf is not None and 0.55 < nd < 1.55:
                    (cth, cz, hth, hz, _ph), ang, wave = inf
                    th_u = max(th_p0, min(th_p1, cth + math.cos(ang) * hth * wave))
                    z_u = max(z_p0, min(z_p1, cz + math.sin(ang) * hz * wave))
                r_fu = r_p_front + 0.008  # slightly thinned chipped plaster lip along broken edge!
            vf_p[it][iz] = bm_dwp.verts.new(rot_pt(r_fu, th_u, z_u))
            vb_p[it][iz] = bm_dwp.verts.new(rot_pt(r_p_back, th_u, z_u))

    for it in range(n_th_p):
        for iz in range(n_z_p):
            if not kept_p[it][iz]:
                continue
            f00, f10, f11, f01 = vf_p[it][iz], vf_p[it + 1][iz], vf_p[it + 1][iz + 1], vf_p[it][iz + 1]
            b00, b10, b11, b01 = vb_p[it][iz], vb_p[it + 1][iz], vb_p[it + 1][iz + 1], vb_p[it][iz + 1]
            try:
                bm_dwp.faces.new((f00, f01, f11, f10))  # front curved plaster face (inward toward courtyard)
                bm_dwp.faces.new((b00, b10, b11, b01))
            except ValueError:
                pass
            if it == 0 or not kept_p[it - 1][iz]:
                try: bm_dwp.faces.new((b00, f00, f01, b01))
                except ValueError: pass
            if it == n_th_p - 1 or not kept_p[it + 1][iz]:
                try: bm_dwp.faces.new((b10, b11, f11, f10))
                except ValueError: pass
            if iz == 0 or not kept_p[it][iz - 1]:
                try: bm_dwp.faces.new((b00, b10, f10, f00))
                except ValueError: pass
            if iz == n_z_p - 1 or not kept_p[it][iz + 1]:
                try: bm_dwp.faces.new((b01, f01, f11, b11))
                except ValueError: pass

    bmesh.ops.recalc_face_normals(bm_dwp, faces=bm_dwp.faces)
    bm_dwp.to_mesh(dw_plaster_m)
    bm_dwp.free()
    dwp_obj = bpy.data.objects.new("RightConservatory_DwarfWallPaintedPlaster", dw_plaster_m)
    link_obj(dwp_obj, col)
    assign_mat(dwp_obj, stucco_l)

    # 3. BOLD PALE CONCRETE FRAMES STANDING IN FRONT OF THE METAL RODS (04.jpg!)
    cf_mesh = bpy.data.meshes.new("RightConservatory_ConcreteFrame_Mesh")
    bm_cf = bmesh.new()
    # Weathered concrete coping cap along top of the dwarf wall
    add_curved_ring_box(bm_cf, r_dwarf - 0.21, r_dwarf + 0.21, 1.34, 1.44, -10.0, 44.0, n_seg=32)
    # Left lower fence top concrete beam (theta = 26°..44°, Z = 3.18..3.40m)
    add_curved_ring_box(bm_cf, r_fence - 0.18, r_fence + 0.12, 3.18, 3.40, 26.0, 44.0, n_seg=14)
    # Main taller concrete mid-beam & top lintel beam (theta = -28°..26°)
    add_curved_ring_box(bm_cf, r_fence - 0.18, r_fence + 0.12, 3.16, 3.38, -28.0, 26.0, n_seg=30)
    add_curved_ring_box(bm_cf, r_fence - 0.20, r_fence + 0.14, 4.18, 4.44, -28.0, 26.0, n_seg=30)
    # Bold vertical concrete columns in front of the metal fence plane
    col_angles_tall = [-28.0, -22.0, -16.0, -10.0, -1.0, 8.0, 17.0, 26.0]
    col_angles_low = [35.0, 43.2]
    for th_c in col_angles_tall:
        xf_c = rot_frame_matrix(r_fence - 0.04, th_c, 0.72 + (4.44 - 0.72) * 0.5)
        bmesh.ops.create_cube(bm_cf, size=1.0, matrix=xf_c @ Matrix.Diagonal((0.28, 0.30, 4.44 - 0.72, 1.0)))
    for th_c in col_angles_low:
        xf_c = rot_frame_matrix(r_fence - 0.04, th_c, 0.72 + (3.40 - 0.72) * 0.5)
        bmesh.ops.create_cube(bm_cf, size=1.0, matrix=xf_c @ Matrix.Diagonal((0.26, 0.28, 3.40 - 0.72, 1.0)))
    bmesh.ops.recalc_face_normals(bm_cf, faces=bm_cf.faces)
    bm_cf.to_mesh(cf_mesh)
    bm_cf.free()
    cf_obj = bpy.data.objects.new("RightConservatory_ConcreteFrame", cf_mesh)
    link_obj(cf_obj, col)
    assign_mat(cf_obj, conc_mat)

    # 4. OPEN RUSTY / WEATHERED METAL FENCE RODS (NO GLASS IN FENCE BAYS — SOME HALF-BROKEN!) + CURVED UPPER ARCH RIBS (04.jpg!)
    rods_mesh = bpy.data.meshes.new("RightConservatory_MetalFenceRods_Mesh")
    bm_r = bmesh.new()
    r_rods = r_fence + 0.08  # tucked cleanly behind the front face of the concrete frame!

    def add_open_metal_rod_bay(th_a, th_b, z_bot, z_top, n_rods, has_arch_rib=False, break_prob=0.22):
        d_th = (th_b - th_a) / (n_rods + 1)
        # Slender horizontal steel tie-bars at top & bottom of rod bay
        add_curved_ring_box(bm_r, r_rods - 0.022, r_rods + 0.022, z_bot, z_bot + 0.036, th_a + 0.35, th_b - 0.35, max(4, n_rods))
        add_curved_ring_box(bm_r, r_rods - 0.022, r_rods + 0.022, z_top - 0.036, z_top, th_a + 0.35, th_b - 0.35, max(4, n_rods))
        # Vertical rusty metal rods (some intact, some half-broken/snapped off or slightly bent!)
        for ri in range(1, n_rods + 1):
            th_rod = th_a + ri * d_th
            roll = rng.random()
            if roll < break_prob * 0.35:
                continue  # completely missing rod!
            elif roll < break_prob:
                # Half-broken rod: either lower stub sticking up from bottom OR upper stub hanging from top!
                if rng.random() < 0.65:
                    h_stub = (z_top - z_bot) * rng.uniform(0.28, 0.68)
                    zc = z_bot + h_stub * 0.5
                else:
                    h_stub = (z_top - z_bot) * rng.uniform(0.22, 0.55)
                    zc = z_top - h_stub * 0.5
                tilt_y = rng.uniform(-0.14, 0.14)
                tilt_x = rng.uniform(-0.08, 0.08)
                xf_rod = rot_frame_matrix(r_rods, th_rod, zc) @ Matrix.Rotation(tilt_y, 4, "Y") @ Matrix.Rotation(tilt_x, 4, "X")
                bmesh.ops.create_cube(bm_r, size=1.0, matrix=xf_rod @ Matrix.Diagonal((0.034, 0.034, h_stub, 1.0)))
            else:
                # Intact full-height weathered metal rod
                xf_rod = rot_frame_matrix(r_rods, th_rod, (z_bot + z_top) * 0.5)
                bmesh.ops.create_cube(bm_r, size=1.0, matrix=xf_rod @ Matrix.Diagonal((0.036, 0.036, z_top - z_bot, 1.0)))

        # Thin sweeping curved metal arch rib inside upper transom bay (open air, NO glass!)
        if has_arch_rib:
            n_arc = 12
            for ai in range(n_arc):
                u0, u1 = ai / n_arc, (ai + 1) / n_arc
                ta0 = th_a + 0.35 + (th_b - th_a - 0.70) * u0
                ta1 = th_a + 0.35 + (th_b - th_a - 0.70) * u1
                za0 = z_bot + 0.03 + (z_top - z_bot - 0.08) * (1.0 - (2.0 * u0 - 1.0) ** 2)
                za1 = z_bot + 0.03 + (z_top - z_bot - 0.08) * (1.0 - (2.0 * u1 - 1.0) ** 2)
                p0 = rot_pt(r_rods, ta0, za0)
                p1 = rot_pt(r_rods, ta1, za1)
                dv = p1 - p0
                if dv.length > 1e-4:
                    mid = (p0 + p1) * 0.5
                    rot_q = dv.normalized().to_track_quat("Z", "Y").to_matrix().to_4x4()
                    bmesh.ops.create_cube(bm_r, size=1.0, matrix=Matrix.Translation(mid) @ rot_q @ Matrix.Diagonal((0.044, 0.048, dv.length + 0.02, 1.0)))

    # Left lower metal-rod fence bays (26°..44°: open metal rods with several half-broken!)
    for ta, tb in [(26.0, 35.0), (35.0, 43.2)]:
        add_open_metal_rod_bay(ta, tb, 1.44, 3.18, n_rods=6, has_arch_rib=False, break_prob=0.30)

    # Center tall metal-rod fence bays (-10°..26°: open lower rods + open upper curved arch ribs, ZERO glass!)
    for ta, tb in [(-10.0, -1.0), (-1.0, 8.0), (8.0, 17.0), (17.0, 26.0)]:
        add_open_metal_rod_bay(ta, tb, 1.44, 3.16, n_rods=5, has_arch_rib=False, break_prob=0.22)
        add_open_metal_rod_bay(ta, tb, 3.38, 4.18, n_rods=4, has_arch_rib=True, break_prob=0.18)

    bmesh.ops.recalc_face_normals(bm_r, faces=bm_r.faces)
    bm_r.to_mesh(rods_mesh)
    bm_r.free()
    rods_obj = bpy.data.objects.new("RightConservatory_MetalFenceRods", rods_mesh)
    link_obj(rods_obj, col)
    assign_mat(rods_obj, rust_mat)

    # 5. FAR-RIGHT ENTRANCE PAVILION (theta = -28°..-10°, matching upper-right & lower-right of 04.jpg!):
    #    - Dark-framed GLASS double entrance doors + glazed sidelights (ONLY glass in this section!)
    #    - Curved front fascia panel bowing gracefully in front of / above the glass doors ('panel (curve)')
    #    - Slender curved steel-ribbed entrance roof frame + sweeping arched canopy band + GOLDEN crest ornaments!
    mull_mesh = bpy.data.meshes.new("RightEntrance_MetalFrames_Mesh")
    bm_m = bmesh.new()
    gl_mesh = bpy.data.meshes.new("RightEntrance_DoorGlass_Mesh")
    bm_g = bmesh.new()

    # Sidelight glazed bays (-28°..-22° and -16°..-10°) + upper glazed transom (-28°..-10°)
    for ta, tb in [(-28.0, -22.0), (-16.0, -10.0)]:
        d_s = (tb - ta) / 3.0
        for pi in range(3):
            p0a, p0b = ta + pi * d_s, ta + (pi + 1) * d_s
            if pi > 0:
                xf_sm = rot_frame_matrix(r_fence, p0a, 0.72 + (3.16 - 0.72) * 0.5)
                bmesh.ops.create_cube(bm_m, size=1.0, matrix=xf_sm @ Matrix.Diagonal((0.055, 0.075, 3.16 - 0.72, 1.0)))
            gv = [
                bm_g.verts.new(rot_pt(r_fence, p0a + 0.08, 0.76)),
                bm_g.verts.new(rot_pt(r_fence, p0b - 0.08, 0.76)),
                bm_g.verts.new(rot_pt(r_fence, p0b - 0.08, 3.12)),
                bm_g.verts.new(rot_pt(r_fence, p0a + 0.08, 3.12)),
            ]
            bm_g.faces.new(gv)
    # Slender metal mullions in the upper transom above the entrance (-28°..-10°, Z = 3.38..4.18m)
    for th_tm in (-26.0, -24.0, -20.0, -18.0, -14.0, -12.0):
        xf_tm = rot_frame_matrix(r_fence, th_tm, 3.78)
        bmesh.ops.create_cube(bm_m, size=1.0, matrix=xf_tm @ Matrix.Diagonal((0.048, 0.068, 0.80, 1.0)))

    # Double glass entrance doors (-22°..-16°)
    xf_door = rot_frame_matrix(r_fence, -19.0, 0.72)
    door_w, door_h = 1.92, 2.42
    for sx in (-door_w * 0.5, door_w * 0.5):
        bmesh.ops.create_cube(bm_m, size=1.0, matrix=xf_door @ Matrix.Translation((sx, 0.0, door_h * 0.5)) @ Matrix.Diagonal((0.085, 0.12, door_h, 1.0)))
    bmesh.ops.create_cube(bm_m, size=1.0, matrix=xf_door @ Matrix.Translation((0.0, 0.0, door_h - 0.04)) @ Matrix.Diagonal((door_w + 0.08, 0.12, 0.08, 1.0)))
    for d_i, (dx_c, dy_off) in enumerate([(-door_w * 0.24, 0.0), (door_w * 0.28, 0.08)]):
        lw = door_w * 0.48
        for lsx in (-lw * 0.5 + 0.035, lw * 0.5 - 0.035):
            bmesh.ops.create_cube(bm_m, size=1.0, matrix=xf_door @ Matrix.Translation((dx_c + lsx, dy_off, door_h * 0.5)) @ Matrix.Diagonal((0.07, 0.055, door_h - 0.04, 1.0)))
        for lsz, lsh in [(0.11, 0.18), (door_h * 0.45, 0.055), (door_h - 0.08, 0.08)]:
            bmesh.ops.create_cube(bm_m, size=1.0, matrix=xf_door @ Matrix.Translation((dx_c, dy_off, lsz)) @ Matrix.Diagonal((lw, 0.055, lsh, 1.0)))
        hx = dx_c + (lw * 0.5 - 0.11 if d_i == 0 else -lw * 0.5 + 0.11)
        bmesh.ops.create_cube(bm_m, size=1.0, matrix=xf_door @ Matrix.Translation((hx, dy_off - 0.06, 1.12)) @ Matrix.Diagonal((0.024, 0.035, 0.42, 1.0)))
        bm_g.faces.new([
            bm_g.verts.new(xf_door @ Vector((dx_c - lw * 0.42, dy_off, 0.20))),
            bm_g.verts.new(xf_door @ Vector((dx_c + lw * 0.42, dy_off, 0.20))),
            bm_g.verts.new(xf_door @ Vector((dx_c + lw * 0.42, dy_off, door_h - 0.12))),
            bm_g.verts.new(xf_door @ Vector((dx_c - lw * 0.42, dy_off, door_h - 0.12))),
        ])

    # Slender Curved Steel-Ribbed Entrance Roof Frame WITH FULL FRONT & SIDE STRUCTURAL SUPPORT
    # (Matches 04-annotated.jpg 'front roof support' + 'sign board' AND blender-feedback-front.png!):
    # - Full exterior front portal frame at y = +1.55 (r_vest_back): 4 vertical columns tied together by a
    #   continuous horizontal front header beam at Z = 4.38m + mid side-transom beams + vertical struts rising
    #   from the intermediate columns right up into the curved arch rib (ZERO orphaned floating posts!)
    # - Horizontal front-to-back roof support tie-beams at Z = 4.38m connecting every column from r_fence to r_vest_back
    # - Curved Canopy Band, Golden Inward Ornaments & Curved "NERVA STUFF" Signboard placed cleanly on the
    #   EXTERIOR FRONT ARCH (y = +1.56, facing outside visitors unobstructed by roof ribs!)
    r_vest_back = r_fence + 3.2
    xf_arch = rot_frame_matrix(r_fence + 1.55, -19.0, 0.0)
    arch_span_half = 3.15
    z_arch_spr = 4.38
    arch_rise = 1.48

    # 1. Horizontal eave-beams & front-to-back roof support tie-beams at Z = 4.38m (exact 'front roof support' in 04-annotated.jpg!)
    for sx_e in (-arch_span_half, arch_span_half):
        bmesh.ops.create_cube(bm_m, size=1.0, matrix=xf_arch @ Matrix.Translation((sx_e, 0.0, z_arch_spr)) @ Matrix.Diagonal((0.18, 3.30, 0.18, 1.0)))
        for yp_s in (-1.55, 1.55):
            bmesh.ops.create_cube(bm_m, size=1.0, matrix=xf_arch @ Matrix.Translation((sx_e, yp_s, 0.72 + (z_arch_spr - 0.72) * 0.5)) @ Matrix.Diagonal((0.18, 0.18, z_arch_spr - 0.72, 1.0)))
        # Diagonal knee-braces at BOTH courtyard & exterior portal corners
        sgn = -1.0 if sx_e > 0 else 1.0
        for yp_kb in (-1.55, 1.55):
            p_kb0 = xf_arch @ Vector((sx_e, yp_kb, z_arch_spr - 0.75))
            p_kb1 = xf_arch @ Vector((sx_e + sgn * 0.72, yp_kb, z_arch_spr + 0.42))
            dv_k = p_kb1 - p_kb0
            rot_kb = dv_k.normalized().to_track_quat("Z", "Y").to_matrix().to_4x4()
            bmesh.ops.create_cube(bm_m, size=1.0, matrix=Matrix.Translation((p_kb0 + p_kb1) * 0.5) @ rot_kb @ Matrix.Diagonal((0.08, 0.08, dv_k.length, 1.0)))

    # Continuous horizontal exterior-front header beam (y = +1.55, Z = 4.38m) & intermediate front columns tied
    # solidly into BOTH the horizontal header beam AND the front-to-back tie-beams AND up into the front arch!
    bmesh.ops.create_cube(bm_m, size=1.0, matrix=xf_arch @ Matrix.Translation((0.0, 1.55, z_arch_spr)) @ Matrix.Diagonal((arch_span_half * 2.0 + 0.18, 0.18, 0.18, 1.0)))
    # Horizontal courtyard-side tie-beam at y = -1.55, Z = 4.38m + flat horizontal roof grid cross-bars
    bmesh.ops.create_cube(bm_m, size=1.0, matrix=xf_arch @ Matrix.Translation((0.0, -1.55, z_arch_spr)) @ Matrix.Diagonal((arch_span_half * 2.0 + 0.18, 0.16, 0.16, 1.0)))
    for y_cross in (-0.52, 0.52):
        bmesh.ops.create_cube(bm_m, size=1.0, matrix=xf_arch @ Matrix.Translation((0.0, y_cross, z_arch_spr)) @ Matrix.Diagonal((arch_span_half * 2.0, 0.08, 0.10, 1.0)))

    # Two intermediate exterior front portal columns (x = ±1.12m, flanking the wide central entrance opening!):
    # Each rises cleanly from ground (Z=0.72) -> horizontal front header beam (Z=4.38) -> front-to-back roof tie-beam
    # -> AND continues up as a crisp steel mullion strut straight into the curved arch rib (ZERO floating posts!)
    for sx_mid in (-1.12, 1.12):
        # Vertical front portal column (Z = 0.72..4.38m)
        bmesh.ops.create_cube(bm_m, size=1.0, matrix=xf_arch @ Matrix.Translation((sx_mid, 1.55, 0.72 + (z_arch_spr - 0.72) * 0.5)) @ Matrix.Diagonal((0.15, 0.15, z_arch_spr - 0.72, 1.0)))
        # Horizontal front-to-back roof tie-beam connecting this front column directly to the courtyard frame!
        bmesh.ops.create_cube(bm_m, size=1.0, matrix=xf_arch @ Matrix.Translation((sx_mid, 0.0, z_arch_spr)) @ Matrix.Diagonal((0.11, 3.16, 0.12, 1.0)))
        # Side mid-transom bar closing the outer flank bay (between sx_mid and ±arch_span_half at Z = 3.26m)
        x_flank_mid = (sx_mid + (arch_span_half if sx_mid > 0 else -arch_span_half)) * 0.5
        w_flank = abs(arch_span_half - abs(sx_mid))
        bmesh.ops.create_cube(bm_m, size=1.0, matrix=xf_arch @ Matrix.Translation((x_flank_mid, 1.55, 3.26)) @ Matrix.Diagonal((w_flank, 0.10, 0.10, 1.0)))
        # Upper vertical mullion rising from horizontal beam (Z=4.38) right into the curved arch rib above!
        ang_m = math.acos(max(-0.99, min(0.99, sx_mid / arch_span_half)))
        z_arch_m = z_arch_spr + math.sin(ang_m) * arch_rise
        bmesh.ops.create_cube(bm_m, size=1.0, matrix=xf_arch @ Matrix.Translation((sx_mid, 1.55, (z_arch_spr + z_arch_m) * 0.5)) @ Matrix.Diagonal((0.08, 0.08, max(0.1, z_arch_m - z_arch_spr), 1.0)))
        bmesh.ops.create_cube(bm_m, size=1.0, matrix=xf_arch @ Matrix.Translation((sx_mid, -1.55, (z_arch_spr + z_arch_m) * 0.5)) @ Matrix.Diagonal((0.07, 0.07, max(0.1, z_arch_m - z_arch_spr), 1.0)))

    # Slender steel arched ribs spaced from front to back + fine radial cross-purlin bars (airy conservatory roof frame!)
    for y_rib in (-1.55, -0.78, 0.0, 0.78, 1.55):
        n_rs = 16
        for k in range(n_rs):
            a0 = math.pi * (k / n_rs)
            a1 = math.pi * ((k + 1) / n_rs)
            p0 = xf_arch @ Vector((math.cos(a0) * arch_span_half, y_rib, z_arch_spr + math.sin(a0) * arch_rise))
            p1 = xf_arch @ Vector((math.cos(a1) * arch_span_half, y_rib, z_arch_spr + math.sin(a1) * arch_rise))
            dv = p1 - p0
            if dv.length > 1e-4:
                mid = (p0 + p1) * 0.5
                rot_q = dv.normalized().to_track_quat("Z", "Y").to_matrix().to_4x4()
                bmesh.ops.create_cube(bm_m, size=1.0, matrix=Matrix.Translation(mid) @ rot_q @ Matrix.Diagonal((0.065, 0.082, dv.length + 0.02, 1.0)))
    # 7 slender longitudinal steel purlins tying the arched roof ribs together
    for k in range(1, 8):
        ang = math.pi * (k / 8.0)
        px = math.cos(ang) * arch_span_half
        pz = z_arch_spr + math.sin(ang) * arch_rise
        bmesh.ops.create_cube(
            bm_m, size=1.0,
            matrix=xf_arch @ Matrix.Translation((px, 0.0, pz)) @ Matrix.Rotation(ang - math.pi * 0.5, 4, "Y") @ Matrix.Diagonal((0.052, 3.22, 0.052, 1.0)),
        )

    bmesh.ops.recalc_face_normals(bm_m, faces=bm_m.faces)
    bm_m.to_mesh(mull_mesh)
    bm_m.free()
    mull_obj = bpy.data.objects.new("RightEntrance_MetalFrames", mull_mesh)
    link_obj(mull_obj, col)
    assign_mat(mull_obj, mull_mat)

    bmesh.ops.recalc_face_normals(bm_g, faces=bm_g.faces)
    bm_g.to_mesh(gl_mesh)
    bm_g.free()
    gl_obj = bpy.data.objects.new("RightEntrance_DoorGlass", gl_mesh)
    link_obj(gl_obj, col)
    assign_mat(gl_obj, glass_mat)

    # EXTERIOR FRONT ARCH FEATURES (y_ext = +1.56 -> on the OUTER front of the entrance roof facing outside!):
    # 1) Broad Sweeping Pale Arched Canopy Fascia Band (04-annotated.jpg upper-right!)
    y_ext = 1.56
    arch_mesh = bpy.data.meshes.new("RightEntrance_CurvedCanopyBand_Mesh")
    bm_ar = bmesh.new()
    add_exact_semicircular_arch_band(
        bm_ar, 0.0, y_ext, z_arch_spr,
        rx_in=arch_span_half - 0.34, rx_out=arch_span_half + 0.04,
        rz_in=arch_rise - 0.34, rz_out=arch_rise + 0.04,
        depth_y=0.24, n_seg=18, xform=xf_arch,
    )
    bmesh.ops.recalc_face_normals(bm_ar, faces=bm_ar.faces)
    bm_ar.to_mesh(arch_mesh)
    bm_ar.free()
    arch_obj = bpy.data.objects.new("RightEntrance_CurvedCanopyBand", arch_mesh)
    link_obj(arch_obj, col)
    assign_mat(arch_obj, conc_mat)

    # 2) CURVED BANNER SIGNBOARD PANEL IN THE MIDDLE CROWN OF THE EXTERIOR FRONT ROOF ARCH ('sign board' in 04-annotated.jpg!)
    #    - Classic curved banner shape: smooth arched top & bottom curves with GENTLE near-vertical left/right ends
    #      (x in [-1.72, +1.72]), taller height (0.80m), leaving clean open space on BOTH left & right sides!
    #    - Aged yellowish dirty-white material (mats["signboard_white"]) with organic grime patches + thin brown border frame!
    #    - Raised 3D golden text "NERVA STUFF" curving neatly across the EXTERIOR (+Y/+R) face!
    cp_mesh = bpy.data.meshes.new("RightEntrance_CurvedSignPanel_Mesh")
    bm_cp = bmesh.new()
    bd_mesh = bpy.data.meshes.new("RightEntrance_SignBorder_Mesh")
    bm_bd = bmesh.new()

    n_cp = 18
    sb_rx_top = arch_span_half - 0.34
    sb_rz_top = arch_rise - 0.34
    banner_h = 0.80
    x_half_bot = 1.66   # bottom half-width
    flare_dx = banner_h * math.tan(math.radians(10.0))  # ~10° outward flare (100° outward angle!)
    x_half_top = x_half_bot + flare_dx
    x_half_sb = x_half_bot
    hy_sb = 0.065
    bd_w = 0.048      # crisp thin brown border thickness
    hy_bd = 0.082     # proud by ~1.7cm on both front & back faces

    def banner_top_z(xv):
        u_x = max(-0.98, min(0.98, xv / sb_rx_top))
        return z_arch_spr + math.sqrt(max(0.0, 1.0 - u_x * u_x)) * sb_rz_top

    f_in, f_out, b_in, b_out = [], [], [], []
    # Build curved banner main board (smooth parallel curved top & bottom, left/right ends flared 10° outward!)
    for k in range(n_cp + 1):
        u = k / n_cp
        xk_t = -x_half_top + (2.0 * x_half_top) * u
        xk_b = -x_half_bot + (2.0 * x_half_bot) * u
        zt = banner_top_z(xk_t)
        zb = banner_top_z(xk_b) - banner_h
        f_in.append(bm_cp.verts.new(xf_arch @ Vector((xk_b, y_ext - hy_sb, zb))))
        f_out.append(bm_cp.verts.new(xf_arch @ Vector((xk_t, y_ext - hy_sb, zt))))
        b_in.append(bm_cp.verts.new(xf_arch @ Vector((xk_b, y_ext + hy_sb, zb))))
        b_out.append(bm_cp.verts.new(xf_arch @ Vector((xk_t, y_ext + hy_sb, zt))))
    for k in range(n_cp):
        j = k + 1
        bm_cp.faces.new((f_in[k], f_out[k], f_out[j], f_in[j]))
        bm_cp.faces.new((b_in[j], b_out[j], b_out[k], b_in[k]))
        bm_cp.faces.new((f_in[k], f_in[j], b_in[j], b_in[k]))
        bm_cp.faces.new((f_out[j], f_out[k], b_out[k], b_out[j]))
    bm_cp.faces.new((f_in[0], b_in[0], b_out[0], f_out[0]))
    bm_cp.faces.new((f_out[n_cp], b_out[n_cp], b_in[n_cp], f_in[n_cp]))

    # Thin weathered brown border frame wrapping top curve, bottom curve, and 10°-flared left/right side edges!
    def add_curved_border_strip(x_half_use, z_offset_lo, z_offset_hi):
        tf_lo, tf_hi, tb_lo, tb_hi = [], [], [], []
        for k in range(n_cp + 1):
            u = k / n_cp
            xk = -(x_half_use + bd_w) + 2.0 * (x_half_use + bd_w) * u
            zt = banner_top_z(xk)
            tf_lo.append(bm_bd.verts.new(xf_arch @ Vector((xk, y_ext - hy_bd, zt + z_offset_lo))))
            tf_hi.append(bm_bd.verts.new(xf_arch @ Vector((xk, y_ext - hy_bd, zt + z_offset_hi))))
            tb_lo.append(bm_bd.verts.new(xf_arch @ Vector((xk, y_ext + hy_bd, zt + z_offset_lo))))
            tb_hi.append(bm_bd.verts.new(xf_arch @ Vector((xk, y_ext + hy_bd, zt + z_offset_hi))))
        for k in range(n_cp):
            j = k + 1
            bm_bd.faces.new((tf_lo[k], tf_hi[k], tf_hi[j], tf_lo[j]))
            bm_bd.faces.new((tb_lo[j], tb_hi[j], tb_hi[k], tb_lo[k]))
            bm_bd.faces.new((tf_lo[k], tf_lo[j], tb_lo[j], tb_lo[k]))
            bm_bd.faces.new((tf_hi[j], tf_hi[k], tb_hi[k], tb_hi[j]))
        bm_bd.faces.new((tf_lo[0], tb_lo[0], tb_hi[0], tf_hi[0]))
        bm_bd.faces.new((tf_hi[n_cp], tb_hi[n_cp], tb_lo[n_cp], tf_lo[n_cp]))

    add_curved_border_strip(x_half_top, -bd_w, 0.015)                       # top curved brown border
    add_curved_border_strip(x_half_bot, -banner_h - 0.015, -banner_h + bd_w)  # bottom curved brown border
    # Left & right 10°-flared brown side border bars matching the outward-angled ends!
    for sx_bd in (-1.0, 1.0):
        p_b = xf_arch @ Vector((sx_bd * (x_half_bot + bd_w * 0.5), y_ext, banner_top_z(sx_bd * x_half_bot) - banner_h))
        p_t = xf_arch @ Vector((sx_bd * (x_half_top + bd_w * 0.5), y_ext, banner_top_z(sx_bd * x_half_top)))
        dv_s = p_t - p_b
        rot_s = dv_s.normalized().to_track_quat("Z", "Y").to_matrix().to_4x4()
        bmesh.ops.create_cube(
            bm_bd, size=1.0,
            matrix=Matrix.Translation((p_b + p_t) * 0.5) @ rot_s @ Matrix.Diagonal((bd_w, hy_bd * 2.0, dv_s.length + 0.04, 1.0)),
        )

    bmesh.ops.recalc_face_normals(bm_cp, faces=bm_cp.faces)
    bm_cp.to_mesh(cp_mesh)
    bm_cp.free()
    cp_obj = bpy.data.objects.new("RightEntrance_CurvedSignPanel", cp_mesh)
    link_obj(cp_obj, col)
    assign_mat(cp_obj, mats["signboard_white"])

    bmesh.ops.recalc_face_normals(bm_bd, faces=bm_bd.faces)
    bm_bd.to_mesh(bd_mesh)
    bm_bd.free()
    bd_obj = bpy.data.objects.new("RightEntrance_SignBorder", bd_mesh)
    link_obj(bd_obj, col)
    assign_mat(bd_obj, mats["mahogany"])

    # 3D Raised Curved Building Sign Text: "NERVA STUFF" curving cleanly on the EXTERIOR (+Y/+R) face of the banner!
    sign_str = "NERVA STUFF"
    sign_bm = bmesh.new()
    n_chars = len(sign_str)
    # Viewed from outside (+Y looking toward -Y), left-to-right runs from +x_txt to -x_txt!
    x_txt_half = x_half_sb - 0.28
    depsgraph = bpy.context.evaluated_depsgraph_get()
    for ci, ch in enumerate(sign_str):
        if ch == " ":
            continue
        u_c = ci / max(1, n_chars - 1)
        xc = x_txt_half - (2.0 * x_txt_half) * u_c
        dx = 0.02
        zc = banner_top_z(xc) - banner_h * 0.5
        zp = banner_top_z(xc + dx) - banner_h * 0.5
        zn = banner_top_z(xc - dx) - banner_h * 0.5
        p_w = xf_arch @ Vector((xc, y_ext + hy_sb + 0.016, zc))
        p_prev = xf_arch @ Vector((xc + dx, y_ext + hy_sb + 0.016, zp))
        p_next = xf_arch @ Vector((xc - dx, y_ext + hy_sb + 0.016, zn))
        x_ax = (p_next - p_prev).normalized()
        z_ax = (xf_arch.to_3x3() @ Vector((0.0, 1.0, 0.0))).normalized()  # outward (+R) facing normal!
        y_ax = z_ax.cross(x_ax).normalized()
        x_ax = y_ax.cross(z_ax).normalized()
        m_ch = Matrix.Translation(p_w) @ Matrix((x_ax, y_ax, z_ax)).transposed().to_4x4()

        f_data = bpy.data.curves.new(f"NervaChar_{ci}_Font", type="FONT")
        f_data.body = ch
        f_data.size = 0.42
        f_data.extrude = 0.022
        f_data.bevel_depth = 0.004
        f_data.bevel_resolution = 1
        f_data.align_x = "CENTER"
        f_data.align_y = "CENTER"
        f_data.resolution_u = 6
        f_obj = bpy.data.objects.new(f"NervaChar_{ci}_Tmp", f_data)
        bpy.context.scene.collection.objects.link(f_obj)
        depsgraph.update()
        tmp_mesh = bpy.data.meshes.new_from_object(f_obj.evaluated_get(depsgraph))
        bm_tmp = bmesh.new()
        bm_tmp.from_mesh(tmp_mesh)
        bmesh.ops.transform(bm_tmp, matrix=m_ch, verts=bm_tmp.verts)
        v_map = [sign_bm.verts.new(v.co) for v in bm_tmp.verts]
        for face in bm_tmp.faces:
            try:
                sign_bm.faces.new([v_map[v.index] for v in face.verts])
            except ValueError:
                pass
        bm_tmp.free()
        bpy.data.meshes.remove(tmp_mesh)
        bpy.data.objects.remove(f_obj, do_unlink=True)
        bpy.data.curves.remove(f_data)

    sign_mesh = bpy.data.meshes.new("RightEntrance_SignText_NervaStuff_Mesh")
    bmesh.ops.recalc_face_normals(sign_bm, faces=sign_bm.faces)
    sign_bm.to_mesh(sign_mesh)
    sign_bm.free()
    sign_obj = bpy.data.objects.new("RightEntrance_SignText_NervaStuff", sign_mesh)
    link_obj(sign_obj, col)
    assign_mat(sign_obj, mats["mahogany"])

    # 3) GOLDEN-YELLOW DECORATIVE ORNAMENTS ON THE EXTERIOR FRONT ARCH (y_ext = +1.56, pointing inward/downward from outer rail!)
    orn_mesh = bpy.data.meshes.new("RightEntrance_GoldRoofOrnaments_Mesh")
    bm_orn = bmesh.new()
    rx_rail_in = arch_span_half + 0.44
    rz_rail_in = arch_rise + 0.44
    add_exact_semicircular_arch_band(
        bm_orn, 0.0, y_ext, z_arch_spr,
        rx_in=rx_rail_in, rx_out=rx_rail_in + 0.085,
        rz_in=rz_rail_in, rz_out=rz_rail_in + 0.085,
        depth_y=0.14, n_seg=20, xform=xf_arch,
    )
    n_fins = 11
    for fi in range(n_fins):
        ang = math.pi * (0.10 + 0.80 * (fi / (n_fins - 1)))
        ca, sa = math.cos(ang), math.sin(ang)
        p_outer = Vector((ca * (rx_rail_in + 0.02), y_ext, z_arch_spr + sa * (rz_rail_in + 0.02)))
        p_inner = Vector((ca * (arch_span_half + 0.02), y_ext, z_arch_spr + sa * (arch_rise + 0.02)))
        tang_dir = Vector((-sa, 0.0, ca)).normalized()
        fin_w = 0.21
        fin_t = 0.042
        p_bl = p_outer - tang_dir * fin_w
        p_br = p_outer + tang_dir * fin_w
        p_tip = p_inner
        yf, yb = Vector((0.0, -fin_t, 0.0)), Vector((0.0, fin_t, 0.0))
        vf0 = bm_orn.verts.new(xf_arch @ (p_bl + yf))
        vf1 = bm_orn.verts.new(xf_arch @ (p_br + yf))
        vf2 = bm_orn.verts.new(xf_arch @ (p_tip + yf))
        vb0 = bm_orn.verts.new(xf_arch @ (p_bl + yb))
        vb1 = bm_orn.verts.new(xf_arch @ (p_br + yb))
        vb2 = bm_orn.verts.new(xf_arch @ (p_tip + yb))
        bm_orn.faces.new((vf0, vf1, vf2))
        bm_orn.faces.new((vb1, vb0, vb2))
        bm_orn.faces.new((vf0, vb0, vb1, vf1))
        bm_orn.faces.new((vf1, vb1, vb2, vf2))
        bm_orn.faces.new((vf2, vb2, vb0, vf0))
    bmesh.ops.recalc_face_normals(bm_orn, faces=bm_orn.faces)
    bm_orn.to_mesh(orn_mesh)
    bm_orn.free()
    orn_obj = bpy.data.objects.new("RightEntrance_GoldRoofOrnaments", orn_mesh)
    link_obj(orn_obj, col)
    assign_mat(orn_obj, gold_mat)

    # Weathered Japanese Orange Traffic Cone WITH TWIN REFLECTIVE WHITE STRIPES on the promenade floor (04.jpg!)
    p_cone = rot_pt(18.52, -11.2, 0.72)
    cone_mesh = bpy.data.meshes.new("RightConservatory_TrafficCone_Mesh")
    bm_cn = bmesh.new()
    bmesh.ops.create_cube(bm_cn, size=1.0, matrix=Matrix.Translation((0.0, 0.0, 0.025)) @ Matrix.Diagonal((0.36, 0.36, 0.05, 1.0)))
    bmesh.ops.create_cone(bm_cn, cap_ends=True, cap_tris=False, segments=18, radius1=0.145, radius2=0.032, depth=0.66, matrix=Matrix.Translation((0.0, 0.0, 0.36)))
    bmesh.ops.recalc_face_normals(bm_cn, faces=bm_cn.faces)
    bm_cn.to_mesh(cone_mesh)
    bm_cn.free()
    for poly in cone_mesh.polygons:
        poly.use_smooth = True
    cone_obj = bpy.data.objects.new("RightConservatory_TrafficCone", cone_mesh)
    cone_obj.location = p_cone
    link_obj(cone_obj, col)
    assign_mat(cone_obj, mats["cone_orange"])

    # Two crisp white reflective stripes hugging the tapered safety cone body!
    st_cone_m = bpy.data.meshes.new("RightConservatory_TrafficConeStripes_Mesh")
    bm_cs = bmesh.new()
    for z_lo_s, z_hi_s in ((0.24, 0.35), (0.43, 0.52)):
        # Interpolate exact cone radius (r=0.145 at z=0.03 -> r=0.032 at z=0.69) + 3mm proud collar
        t0 = (z_lo_s - 0.03) / 0.66
        t1 = (z_hi_s - 0.03) / 0.66
        r0_s = 0.145 + (0.032 - 0.145) * t0 + 0.003
        r1_s = 0.145 + (0.032 - 0.145) * t1 + 0.003
        bmesh.ops.create_cone(bm_cs, cap_ends=False, cap_tris=False, segments=18, radius1=r0_s, radius2=r1_s, depth=z_hi_s - z_lo_s, matrix=Matrix.Translation((0.0, 0.0, (z_lo_s + z_hi_s) * 0.5)))
    bmesh.ops.recalc_face_normals(bm_cs, faces=bm_cs.faces)
    bm_cs.to_mesh(st_cone_m)
    bm_cs.free()
    for poly in st_cone_m.polygons:
        poly.use_smooth = True
    cs_obj = bpy.data.objects.new("RightConservatory_TrafficConeStripes", st_cone_m)
    cs_obj.location = p_cone
    link_obj(cs_obj, col)
    assign_mat(cs_obj, mats["cone_white"])

    # 6. SMALL CONCRETE UTILITY / PUMP-HOUSE BUILDINGS (LOWER DOORS) & STANDALONE BOILER TANK (04.jpg left!)
    for sb_name, sb_th, sb_r, sx, sy, sz in [
        ("RightUtilBldg_Left",  36.2, 22.8, 3.65, 2.85, 2.90),
        ("RightUtilBldg_Right", 28.0, 23.2, 3.15, 2.55, 2.70),
    ]:
        p_sb = rot_pt(sb_r, sb_th, 0.68 + sz * 0.5)
        rz_sb = math.radians(sb_th) - math.pi * 0.5
        create_box(sb_name, (sx, sy, sz), p_sb, col, stucco_l, rot=(0, 0, rz_sb), bevel=0.02)
        create_box(f"{sb_name}_RoofCap", (sx + 0.26, sy + 0.26, 0.16), rot_pt(sb_r, sb_th, 0.68 + sz + 0.08), col, conc_mat, rot=(0, 0, rz_sb), bevel=0.01)
        xf_sb = rot_frame_matrix(sb_r, sb_th, 0.68)
        # Lower utility doorway (1.56m tall grounded cleanly on Z=0.68m!) + steel doorframe + slightly ajar metal door leaf
        dh_u, dw_u = 1.56, 0.88
        create_box(f"{sb_name}_DoorVoid", (dw_u, 0.10, dh_u), xf_sb @ Vector((0.35, -sy * 0.5 - 0.01, dh_u * 0.5)), col, dark_mat, rot=(0, 0, rz_sb), bevel=0.0)
        for sx_d in (-dw_u * 0.5 - 0.03, dw_u * 0.5 + 0.03):
            create_box(f"{sb_name}_DoorJamb_{sx_d:.2f}", (0.06, 0.14, dh_u + 0.06), xf_sb @ Vector((0.35 + sx_d, -sy * 0.5 - 0.02, dh_u * 0.5 + 0.02)), col, rust_mat, rot=(0, 0, rz_sb), bevel=0.004)
        create_box(f"{sb_name}_DoorHead", (dw_u + 0.14, 0.16, 0.08), xf_sb @ Vector((0.35, -sy * 0.5 - 0.03, dh_u + 0.04)), col, rust_mat, rot=(0, 0, rz_sb), bevel=0.004)
        xf_ud = xf_sb @ Matrix.Translation((0.35 - dw_u * 0.48, -sy * 0.5 - 0.06, 0.02)) @ Matrix.Rotation(math.radians(-16.0), 4, "Z")
        create_box(f"{sb_name}_MetalDoorLeaf", (dw_u * 0.94, 0.045, dh_u - 0.04), xf_ud @ Vector((dw_u * 0.47, 0.0, (dh_u - 0.04) * 0.5)), col, mats["rooftop_metal"], rot=(0, 0, rz_sb - math.radians(16.0)), bevel=0.004)
        vp0 = xf_sb @ Vector((-sx * 0.30, 0.15, sz + 0.12))
        vp1 = xf_sb @ Vector((-sx * 0.30, 0.15, sz + 1.05))
        create_tube_along_points(f"{sb_name}_VentPipe", [tuple(vp0), tuple(vp1)], 0.055, col, rust_mat, profile="ROUND")

    # Standalone Domed-End Hot-Spring Storage/Pressure Tank sitting cleanly beside RightUtilBldg_Left
    # (pulled cleanly away from RightRotunda's 44° wall, piped directly into the pump-house building & underground valve block!)
    th_tk, r_tk = 40.4, 22.35
    xf_ht = rot_frame_matrix(r_tk, th_tk, 1.40)
    rz_ht = math.radians(th_tk) - math.pi * 0.5
    tk_mesh = bpy.data.meshes.new("RightUtil_StandaloneBoilerTank_Mesh")
    bm_tk = bmesh.new()
    # Horizontal steel tank barrel + twin rounded hemispherical end-domes (clearly a standalone pressure tank, NOT an open pipe!)
    bmesh.ops.create_cone(bm_tk, cap_ends=True, cap_tris=False, segments=22, radius1=0.56, radius2=0.56, depth=1.50, matrix=xf_ht @ Matrix.Rotation(math.pi * 0.5, 4, "Y"))
    for ex_d in (-0.75, 0.75):
        bmesh.ops.create_uvsphere(bm_tk, u_segments=20, v_segments=12, radius=0.555, matrix=xf_ht @ Matrix.Translation((ex_d, 0.0, 0.0)) @ Matrix.Diagonal((0.48, 1.0, 1.0, 1.0)))
    bmesh.ops.recalc_face_normals(bm_tk, faces=bm_tk.faces)
    bm_tk.to_mesh(tk_mesh)
    bm_tk.free()
    for poly in tk_mesh.polygons:
        poly.use_smooth = True
    ht_obj = bpy.data.objects.new("RightUtil_StandaloneBoilerTank", tk_mesh)
    link_obj(ht_obj, col)
    assign_mat(ht_obj, mats["bronze_pipe"])
    for s_off in (-0.48, 0.48):
        create_box(f"RightUtil_TankSaddle_{s_off:.2f}", (0.24, 1.05, 0.62), xf_ht @ Vector((s_off, 0.0, -0.44)), col, conc_mat, rot=(0, 0, rz_ht), bevel=0.01)
    # Supply pipe feeding directly from the tank into RightUtilBldg_Left (pump house) + ground drain pipe into concrete pad!
    create_tube_along_points(
        "RightUtil_TankToPumpHousePipe",
        [tuple(xf_ht @ Vector((0.75, 0.0, 0.12))), tuple(xf_ht @ Vector((1.35, 0.10, 0.12))), tuple(rot_pt(22.5, 37.5, 1.52))],
        0.072, col, mats["bronze_pipe"], profile="ROUND",
    )
    create_tube_along_points(
        "RightUtil_TankGroundFeedPipe",
        [tuple(xf_ht @ Vector((-0.20, 0.0, -0.45))), tuple(xf_ht @ Vector((-0.20, 0.0, -0.82)))],
        0.068, col, mats["bronze_pipe"], profile="ROUND",
    )

    # Tall slender utility pole behind the small concrete buildings
    p_pole_b = rot_pt(25.6, 38.8, 0.65)
    p_pole_t = rot_pt(25.6, 38.8, 8.60)
    create_tube_along_points("RightUtil_TallPole", [tuple(p_pole_b), tuple(p_pole_t)], 0.085, col, rust_mat, profile="ROUND")

    # 7. SCATTERED CONCRETE RUBBLE, DIRT PILES & DAMP MOLD PATCHES ON THE 5 STAIRS, PROMENADE & WALLS (04.jpg!)
    rubble_spots = [
        (40.5, 17.25, 0.30), (38.8, 17.70, 0.44), (36.2, 17.10, 0.28),
        (33.5, 18.25, 0.72), (22.5, 17.20, 0.30), (19.0, 17.65, 0.44),
        (11.5, 17.15, 0.28), ( 3.0, 18.20, 0.72), (-5.5, 17.25, 0.30),
    ]
    for rb_i, (r_th, r_rad, r_z) in enumerate(rubble_spots):
        p_rb = rot_pt(r_rad, r_th, r_z)
        for k in range(5):
            off = Vector((rng.uniform(-0.55, 0.55), rng.uniform(-0.45, 0.45), rng.uniform(0.0, 0.08)))
            sz = (rng.uniform(0.12, 0.34), rng.uniform(0.10, 0.26), rng.uniform(0.06, 0.14))
            create_box(
                f"RightStairRubble_{rb_i:02d}_{k}", sz, p_rb + off, col,
                mortar_mat if k % 2 == 0 else brick_mat,
                rot=(rng.uniform(-0.35, 0.35), rng.uniform(-0.35, 0.35), rng.uniform(0.0, math.tau)),
                bevel=0.008,
            )

    # Organic damp dirt/silt patches hugging the 5 stairs, promenade floor & base of the short dwarf wall!
    stair_dirt_specs = [
        # (theta_deg, r_pos, z_base, sx, sy, h)
        (41.0, 18.65, 0.72, 1.15, 0.52, 0.14),
        (36.0, 17.55, 0.42, 0.95, 0.38, 0.09),
        (31.5, 18.72, 0.72, 1.25, 0.55, 0.16),
        (25.5, 17.15, 0.28, 1.05, 0.36, 0.08),
        (19.5, 18.70, 0.72, 1.35, 0.58, 0.18),
        (12.5, 18.75, 0.72, 1.10, 0.50, 0.14),
        ( 6.0, 17.48, 0.42, 0.95, 0.36, 0.09),
        ( 2.2, 18.70, 0.72, 1.30, 0.54, 0.16),
        (-4.5, 18.72, 0.72, 1.20, 0.52, 0.15),
        (-8.2, 17.20, 0.28, 0.90, 0.34, 0.08),
        (-13.2, 18.60, 0.72, 1.15, 0.52, 0.13),
    ]
    for sd_i, (th_d, r_d, z_d, sx_d, sy_d, h_d) in enumerate(stair_dirt_specs):
        dm = bpy.data.meshes.new(f"RightStairDirt_{sd_i:02d}_Mesh")
        bmd = bmesh.new()
        n_a = 14
        r_steps_d = [0.28, 0.62, 0.92, 1.15]
        cv = bmd.verts.new((0.0, 0.0, h_d))
        r_all = []
        for rs_i, rf in enumerate(r_steps_d):
            rv = []
            for ai in range(n_a):
                ang = (ai / n_a) * math.tau
                jx = sx_d * rf * rng.uniform(0.80, 1.20)
                jy = sy_d * rf * rng.uniform(0.80, 1.20)
                vz = -0.02 if rs_i == len(r_steps_d) - 1 else h_d * max(0.0, 1.0 - (rf / 1.15) ** 1.5) * rng.uniform(0.82, 1.16)
                rv.append(bmd.verts.new((math.cos(ang) * jx, math.sin(ang) * jy, vz)))
            r_all.append(rv)
        for ai in range(n_a):
            aj = (ai + 1) % n_a
            bmd.faces.new((cv, r_all[0][ai], r_all[0][aj]))
        for rs_i in range(len(r_steps_d) - 1):
            for ai in range(n_a):
                aj = (ai + 1) % n_a
                bmd.faces.new((r_all[rs_i][ai], r_all[rs_i + 1][ai], r_all[rs_i + 1][aj], r_all[rs_i][aj]))
        bmesh.ops.recalc_face_normals(bmd, faces=bmd.faces)
        bmd.to_mesh(dm)
        bmd.free()
        for poly in dm.polygons:
            poly.use_smooth = True
        do = bpy.data.objects.new(f"RightStairDirt_{sd_i:02d}", dm)
        do.location = rot_pt(r_d, th_d, z_d)
        do.rotation_euler = (0.0, 0.0, math.radians(th_d) - math.pi * 0.5 + rng.uniform(-0.18, 0.18))
        link_obj(do, col)
        assign_mat(do, mats["dirt_rubble"])

    # Organic weathered mold / grime patches clinging to stair treads, promenade floor & lower concrete columns!
    mold_patch_specs = [
        # Horizontal floor/stair mold stains: (th, r, z, rx, ry, is_vertical)
        (39.0, 16.85, 0.146, 1.35, 0.42, False),
        (34.0, 18.25, 0.726, 1.45, 0.55, False),
        (26.5, 17.52, 0.426, 1.25, 0.36, False),
        (20.0, 18.30, 0.726, 1.55, 0.58, False),
        (13.0, 16.95, 0.146, 1.40, 0.40, False),
        ( 5.5, 18.35, 0.726, 1.45, 0.52, False),
        (-2.0, 17.55, 0.426, 1.30, 0.36, False),
        (-9.5, 18.30, 0.726, 1.35, 0.48, False),
        (-17.0, 16.95, 0.146, 1.25, 0.38, False),
        # Vertical weathered grime/mold streaks on concrete columns & beams!
        (35.0, r_fence - 0.195, 1.75, 0.13, 0.72, True),
        (26.0, r_fence - 0.195, 2.05, 0.14, 0.92, True),
        (17.0, r_fence - 0.195, 1.85, 0.14, 0.85, True),
        ( 8.0, r_fence - 0.195, 2.20, 0.13, 0.95, True),
        (-1.0, r_fence - 0.195, 1.95, 0.14, 0.88, True),
        (-10.0, r_fence - 0.195, 1.70, 0.14, 0.80, True),
    ]
    for mp_i, (th_m, r_m, z_m, rx_m, ry_m, is_vert) in enumerate(mold_patch_specs):
        mm = bpy.data.meshes.new(f"RightStairMoldPatch_{mp_i:02d}_Mesh")
        bmm = bmesh.new()
        n_v = 14
        if not is_vert:
            cv = bmm.verts.new((0.0, 0.0, 0.008))
            ring = [bmm.verts.new((math.cos(k / n_v * math.tau) * rx_m * rng.uniform(0.65, 1.18), math.sin(k / n_v * math.tau) * ry_m * rng.uniform(0.65, 1.18), 0.002)) for k in range(n_v)]
            for k in range(n_v):
                bmm.faces.new((cv, ring[k], ring[(k + 1) % n_v]))
        else:
            cv = bmm.verts.new((0.0, -0.008, 0.0))
            ring = [bmm.verts.new((math.cos(k / n_v * math.tau) * rx_m * rng.uniform(0.70, 1.12), -0.004, math.sin(k / n_v * math.tau) * ry_m * rng.uniform(0.65, 1.18))) for k in range(n_v)]
            for k in range(n_v):
                bmm.faces.new((cv, ring[k], ring[(k + 1) % n_v]))
        bmesh.ops.recalc_face_normals(bmm, faces=bmm.faces)
        bmm.to_mesh(mm)
        bmm.free()
        mo = bpy.data.objects.new(f"RightStairMoldPatch_{mp_i:02d}", mm)
        mo.matrix_world = rot_frame_matrix(r_m, th_m, z_m)
        link_obj(mo, col)
        assign_mat(mo, mats["interior_mold"])

    # 8. LUSH BUSHES & WILD GRASS ON THE 5 STAIRS, PROMENADE FLOOR & BEHIND THE METAL FENCE (04.jpg!)
    stair_bush_specs = [
        (38.2, 17.45, 0.40, 1.15, 0.86, 811),
        (35.0, 18.40, 0.70, 0.95, 0.65, 812),
        (27.0, 17.15, 0.26, 0.90, 0.52, 813),
        (17.5, 17.55, 0.42, 1.10, 0.72, 814),
        ( 9.5, 17.05, 0.24, 0.85, 0.46, 815),
        ( 1.5, 18.30, 0.70, 1.05, 0.68, 816),
        (-6.0, 17.10, 0.26, 0.95, 0.54, 817),
        (-13.8, 18.45, 0.70, 1.20, 0.96, 818),  # lush bush right next to the orange cone & glass entrance!
        (-24.5, 17.35, 0.38, 1.00, 0.62, 819),
    ]
    for sb_i, (th_b, r_b, z_b, rad_b, h_b, sd_b) in enumerate(stair_bush_specs):
        pb = rot_pt(r_b, th_b, z_b)
        build_leafy_shrub_clump(f"RightStairGrassBush_{sb_i:02d}", (pb.x, pb.y, pb.z), rad_b, rad_b * 0.62, h_b, col, mats["bush_foliage"], seed=sd_b)

    behind_fence_foliage = [
        (33.0, 22.3, 0.68, 1.65, 1.75, 831),
        (23.5, 22.5, 0.68, 2.05, 2.20, 832),
        (15.0, 22.1, 0.68, 2.15, 2.45, 833),
        ( 6.5, 22.7, 0.68, 2.25, 2.60, 834),
        (-2.5, 22.3, 0.68, 2.10, 2.35, 835),
        (-11.0, 22.9, 0.68, 1.85, 2.15, 836),
        (-22.5, 23.3, 0.68, 1.95, 2.30, 837),
        (29.0, 26.0, 0.68, 2.60, 3.25, 838),
        (12.0, 26.3, 0.68, 2.85, 3.60, 839),
        (-4.0, 26.0, 0.68, 2.75, 3.45, 840),
    ]
    for bg_i, (th_bg, r_bg, z_bg, rad_bg, h_bg, sd_bg) in enumerate(behind_fence_foliage):
        pbg = rot_pt(r_bg, th_bg, z_bg)
        build_leafy_shrub_clump(f"RightBehindFenceFoliage_{bg_i:02d}", (pbg.x, pbg.y, pbg.z), rad_bg, rad_bg * 0.80, h_bg, col, mats["bush_foliage"], seed=sd_bg)


def build_resort_buildings(mats):
    """Builds the FULL 360° CIRCULAR ROTUNDA RESORT COMPLEX:
    - Left-Back Curved 2-Story Shaded Resort Wing (grand arched mahogany entrance, arched window,
      wide windows, curved roof parapet, curved 2nd story, cylindrical water tower tank & penthouses)
    - Center-Back Curved Recessed Junction (arched corridor door peeking right of hero door!)
    - Right-Back Curved Sunlit Cream 1-Story Wing (arched inner window, wide sky-reflecting windows,
      curved arched parapet, small rooftop water tank)
    - Far-Right Open Valley View (utility boxes behind curved descending steps)
    - Opposite-Side Curved Glass Conservatory Atrium Wall (04.jpg, 06.png, 07.png!)"""
    col = get_or_create_collection("04_Resort_Buildings")
    mat_left = mats["left_building"]
    mat_right = mats["right_building"]
    mat_trim = mats["right_trim"]
    mat_metal = mats["rooftop_metal"]
    mat_rust = mats["rust_steel"]

    # 1. LEFT-BACK CURVED 2-STORY SHADED WING (theta = 97° -> 193°, 8 curved bays!)
    # bay 0 (97°..109°): WIDE_RECT | bay 1 (109°..121°): GRAND_ARCH (door+stair+roofing) |
    # bay 2 (121°..133°): RECT_PLUS_ARCH (curved-top window right next to grand arch + wide window, details-02.png!)
    build_curved_resort_wing(
        "LeftRotunda",
        theta0_deg=97.0, theta1_deg=193.0, r_wall=R_WALL,
        bay_specs=["WIDE_RECT", "GRAND_ARCH", "RECT_PLUS_ARCH", "WIDE_RECT", "WIDE_RECT", "WIDE_RECT", "WIDE_RECT", "WIDE_RECT"],
        wall_h=4.72, col=col, mats=mats, stucco_mat=mat_left, trim_mat=mat_left, has_second_story=True,
    )

    # Iconic Rooftop Water Tower Tank + Mechanical Penthouses + Ladder sitting on curved 2nd-story roof!
    # Positioned around theta = 114°..136° (matches 01.jpg, 02.png, 05.jpg!)
    r_roof = R_WALL + 3.4
    p_tank = rot_pt(r_roof, 121.0, 8.72)
    bpy.ops.mesh.primitive_cylinder_add(vertices=28, radius=1.12, depth=2.05, location=p_tank)
    t1 = bpy.context.active_object
    t1.name = "LeftRoof_WaterTank_Cyl"
    bpy.ops.object.shade_smooth()
    link_obj(t1, col)
    assign_mat(t1, mat_metal)

    bpy.ops.mesh.primitive_cylinder_add(vertices=28, radius=1.22, depth=0.14, location=(p_tank.x, p_tank.y, 9.78))
    c1 = bpy.context.active_object
    c1.name = "LeftRoof_WaterTank_Cap"
    link_obj(c1, col)
    assign_mat(c1, mat_metal)

    bpy.ops.mesh.primitive_cylinder_add(vertices=20, radius=0.52, depth=0.38, location=(p_tank.x, p_tank.y, 9.98))
    h1 = bpy.context.active_object
    h1.name = "LeftRoof_WaterTank_Hatch"
    link_obj(h1, col)
    assign_mat(h1, mat_metal)

    # Flanking rectangular mechanical penthouses aligned tangentially to the circular roof
    for pname, th_p, sx, sy, sz in [
        ("LeftRoof_TankBox_L", 132.5, 3.2, 2.3, 1.95),
        ("LeftRoof_TankBox_R", 111.5, 2.8, 2.2, 1.85),
    ]:
        pos = rot_pt(r_roof + 0.2, th_p, 8.65)
        rot_z = math.radians(th_p) - math.pi * 0.5
        create_box(pname, (sx, sy, sz), pos, col, mat_metal, rot=(0, 0, rot_z), bevel=0.02)

    # Vertical rooftop rusted steel access ladder visible next to the cylindrical tank (01/02/05!)
    xf_lad = rot_frame_matrix(r_roof - 0.95, 115.0, 7.65)
    for lx in (-0.22, 0.22):
        create_tube_along_points(
            f"LeftRoof_LadderRail_{lx:.2f}",
            [tuple(xf_lad @ Vector((lx, 0, 0.0))), tuple(xf_lad @ Vector((lx, 0, 2.45)))],
            0.024, col, mat_rust, profile="ROUND",
        )
    for ri in range(7):
        rz = 0.25 + ri * 0.34
        create_tube_along_points(
            f"LeftRoof_LadderRung_{ri}",
            [tuple(xf_lad @ Vector((-0.24, 0, rz))), tuple(xf_lad @ Vector((0.24, 0, rz)))],
            0.018, col, mat_rust, profile="ROUND",
        )

    # 2. CENTER-BACK CURVED RECESSED ALCOVE (theta = 82° -> 97°, hollow front shell so interior gallery flows continuously!)
    # Recessed curved wall cleanly bridged with solid return walls to LeftRotunda (97°) & RightRotunda (82°) (ZERO gaps!),
    # featuring a centered curved-top multi-pane WINDOW (NOT a door!) completely clear of both wing corners!
    r_cen = R_WALL + 0.85
    cen_mesh = bpy.data.meshes.new("CenterRotunda_Wall_Mesh")
    bm_c = bmesh.new()
    # Continuous lower concrete dado/sill wall (Z = 0.0..0.88m) & upper entablature/cornice (Z = 3.84..4.72m) spanning full 82°..97°!
    add_curved_ring_box(bm_c, r_cen - 0.08, r_cen + 0.48, 0.0,  0.88, 81.8, 97.2, 10)
    add_curved_ring_box(bm_c, r_cen - 0.08, r_cen + 0.48, 3.82, 4.60, 81.8, 97.2, 10)
    add_curved_ring_box(bm_c, r_cen - 0.28, r_cen + 0.56, 4.46, 4.72, 81.6, 97.4, 12)
    # Continuous exterior concrete windowsill ledge under the recessed curved-top window
    add_curved_ring_box(bm_c, r_cen - 0.24, r_cen + 0.25, 0.78, 0.90, 82.0, 97.0, 10)
    # Solid radial return walls closing BOTH junctions (theta = 82.0° and 97.0°) from R_WALL back to r_cen (ZERO vertical gaps!)
    for th_ret in (82.0, 97.0):
        xf_ret = rot_frame_matrix((R_WALL + r_cen) * 0.5 + 0.12, th_ret, 2.34)
        bmesh.ops.create_cube(bm_c, size=1.0, matrix=xf_ret @ Matrix.Diagonal((0.46, (r_cen - R_WALL) + 0.90, 4.68, 1.0)))

    # Solid curved-arch spandrel wall + flanking piers + proud curved brow hood centered at theta = 89.5°!
    # Full chord across 82°..97° is ~5.08m; window width 1.72m leaves ~1.68m solid wall on BOTH sides (ZERO cutoff!)
    xf_cw = rot_frame_matrix(r_cen, 89.5, 0.0)
    cw_w = 1.72
    cw_h = 2.86
    cw_z_bot = 0.88
    cw_arch_rz = (cw_w * 0.5) * 0.72
    cw_z_spr = cw_z_bot + cw_h - cw_arch_rz
    add_arched_wall_spandrel_and_hood(
        bm_c, xf_cw, cx=0.0, z_bot=cw_z_bot - 0.02, z_wall_top=3.86,
        bay_x0=-2.62, bay_x1=2.62,
        win_w=cw_w, z_spr=cw_z_spr, arch_rz=cw_arch_rz, y_center=0.18, wall_d=0.62,
    )
    bmesh.ops.recalc_face_normals(bm_c, faces=bm_c.faces)
    bm_c.to_mesh(cen_mesh)
    bm_c.free()
    cen_obj = bpy.data.objects.new("CenterRotunda_Wall", cen_mesh)
    link_obj(cen_obj, col)
    assign_mat(cen_obj, mat_left)

    # Centered curved-top multi-pane arched WINDOW (NOT mahogany doors!) set cleanly inside the recessed spandrel wall!
    build_rotunda_window_in_bay(
        "CenterRotunda_ArchWindow", xf_cw, 0.0, cw_z_bot, cw_w, cw_h, 3, 5,
        col, mats, arched=True, mahogany_doors=False,
    )

    # 3. RIGHT-BACK CURVED SUNLIT CREAM 1-STORY WING (theta = 44° -> 82°, 4 curved bays!)
    # bay 3 (72.5°..82°): GRAND_ARCH (09-inside.png door!) | bay 2 (63°..72.5°): ARCH_PLUS_RECT (curved window beside grand arch + rectangular window!)
    build_curved_resort_wing(
        "RightRotunda",
        theta0_deg=44.0, theta1_deg=82.0, r_wall=R_WALL,
        bay_specs=["WIDE_RECT", "WIDE_RECT", "ARCH_PLUS_RECT", "GRAND_ARCH"],
        wall_h=4.50, col=col, mats=mats, stucco_mat=mat_right, trim_mat=mat_trim, has_second_story=False,
    )

    # Small cylindrical rooftop water tank & utility penthouse peeking above right sunlit building (02.png & 05.jpg!)
    p_rt = rot_pt(R_WALL + 2.8, 58.0, 5.95)
    bpy.ops.mesh.primitive_cylinder_add(vertices=24, radius=0.84, depth=1.60, location=p_rt)
    rt = bpy.context.active_object
    rt.name = "RightRoof_WaterTank"
    bpy.ops.object.shade_smooth()
    link_obj(rt, col)
    assign_mat(rt, mat_metal)
    create_box(
        "RightRoof_UtilBox", (1.9, 1.5, 1.25), rot_pt(R_WALL + 3.0, 51.0, 5.65),
        col, mat_metal, rot=(0, 0, math.radians(51.0) - math.pi * 0.5), bevel=0.01,
    )

    # 4. RIGHT-SIDE GLASS & METAL CONSERVATORY FENCE, 5 CONCRETE STAIRS, SMALL UTILITY BUILDINGS & ENTRANCE ARCH
    #    (theta = -28° -> 44° == 332° -> 44°, directly matching details-08.jpeg & details-08-nonannotated.jpeg!)
    #    - 5 descending curved concrete steps into the flooded courtyard with scattered rubble, grass & bushes
    #    - Brick & concrete dwarf wall + pale concrete piers/beams + tall green-teal metal conservatory mullions & glass
    #    - Sweeping curved metal arch ribs in the upper transom bays ('metal fences' in details-08.jpeg)
    #    - Far-right glazed entrance vestibule with double glass doors ('door?'), overhead metal-frame glazing ('metal frame?'),
    #      sweeping curved arch awning portal ('build this too'), and weathered orange safety cone
    #    - Two weathered concrete utility/pump-house sheds ('small building?') + rusted horizontal boiler tank behind the left fence
    build_right_conservatory_perimeter(col, mats)

    # Solid stucco radial end-wall capping RightRotunda cleanly at theta = 44.0° (visible on far-left of details-08.jpeg!)
    xf_rend = rot_frame_matrix(R_WALL + 2.85, 44.0, 2.25)
    create_box(
        "RightRotunda_EndCapWall", (0.46, 5.90, 4.56),
        xf_rend.to_translation(), col, mat_right,
        rot=(0, 0, math.radians(44.0) - math.pi * 0.5), bevel=0.015,
    )

    # 5. OPPOSITE-SIDE FULL 2-STORY MATCHING SHOWA RESORT WINGS (theta = 193°..332°, preserving Cam_Behind_Horizontal & details-07.png!)
    #    Directly matches details-07.png ('some building again here, a bit taller' + 'the mountain behind')
    #    with creative abandoned hot-spring resort decay: projecting broken 2nd-story balconies, tilted rooftop
    #    onsen signboard lattice frame, stilted water towers & overhead steam pipe bridge, sagging debris & vines!
    build_curved_resort_wing(
        "SouthWestRotunda",
        theta0_deg=193.0, theta1_deg=278.5, r_wall=R_WALL,
        bay_specs=["WIDE_RECT", "WIDE_RECT", "ARCH_WIN", "GRAND_ARCH", "RECT_PLUS_ARCH", "WIDE_RECT", "WIDE_RECT"],
        wall_h=4.72, col=col, mats=mats, stucco_mat=mat_left, trim_mat=mat_left, has_second_story=True,
    )
    build_curved_resort_wing(
        "SouthEastRotunda",
        theta0_deg=278.5, theta1_deg=332.0, r_wall=R_WALL,
        bay_specs=["WIDE_RECT", "ARCH_PLUS_RECT", "GRAND_ARCH", "ARCH_WIN", "WIDE_RECT"],
        wall_h=4.72, col=col, mats=mats, stucco_mat=mat_right, trim_mat=mat_trim, has_second_story=True,
    )

    # Solid enclosed rear wall, interior floor, flat roof deck & 332° end-cap behind SouthWest/SouthEast wings (193°..332°)
    sb_mesh = bpy.data.meshes.new("SouthRotunda_EnclosedBackAndRoof_Mesh")
    bm_sb = bmesh.new()
    add_curved_ring_box(bm_sb, R_WALL + 5.35, R_WALL + 5.80, -0.08, 4.78, 193.0, 332.0, 40)
    add_curved_ring_box(bm_sb, R_WALL + 0.45, R_WALL + 5.55, -0.08, 0.16, 193.0, 332.0, 40)
    add_curved_ring_box(bm_sb, R_WALL + 0.45, R_WALL + 5.75, 4.54,  4.80, 193.0, 332.0, 40)
    bmesh.ops.recalc_face_normals(bm_sb, faces=bm_sb.faces)
    bm_sb.to_mesh(sb_mesh)
    bm_sb.free()
    sb_obj = bpy.data.objects.new("SouthRotunda_EnclosedBackAndRoof", sb_mesh)
    link_obj(sb_obj, col)
    assign_mat(sb_obj, mats["interior_mold"])

    xf_send = rot_frame_matrix(R_WALL + 2.85, 332.0, 2.36)
    create_box(
        "SouthEastRotunda_EndCapWall", (0.46, 5.90, 4.78),
        xf_send.to_translation(), col, mat_right,
        rot=(0, 0, math.radians(332.0) - math.pi * 0.5), bevel=0.015,
    )

    # --- CREATIVE ABANDONED DETAILS ON THE BEHIND/OPPOSITE RESORT BUILDINGS (theta = 193°..332°) ---
    # A. Projecting 2nd-story curved resort balconies with broken/bent rusted steel railings!
    for bal_tag, b_th0, b_th1 in [("SW", 214.0, 250.0), ("SE", 294.0, 326.0)]:
        bm_bal = bmesh.new()
        # Projecting cantilevered balcony concrete slab + underside support corbels
        add_curved_ring_box(bm_bal, R_WALL - 0.85, R_WALL + 0.25, 4.62, 4.86, b_th0, b_th1, 14)
        bal_m = bpy.data.meshes.new(f"SouthBalcony_Slab_{bal_tag}_Mesh")
        bmesh.ops.recalc_face_normals(bm_bal, faces=bm_bal.faces)
        bm_bal.to_mesh(bal_m)
        bm_bal.free()
        bal_o = bpy.data.objects.new(f"SouthBalcony_Slab_{bal_tag}", bal_m)
        link_obj(bal_o, col)
        assign_mat(bal_o, mat_left if bal_tag == "SW" else mat_trim)

        # Rusted iron balcony railing with one sagging/broken middle section!
        bm_rail = bmesh.new()
        r_r = R_WALL - 0.78
        add_curved_ring_box(bm_rail, r_r - 0.025, r_r + 0.025, 5.72, 5.78, b_th0, (b_th0 + b_th1) * 0.5 - 3.5, 10)
        add_curved_ring_box(bm_rail, r_r - 0.025, r_r + 0.025, 5.72, 5.78, (b_th0 + b_th1) * 0.5 + 3.5, b_th1, 10)
        n_bp = 28
        for k in range(n_bp + 1):
            th_k = b_th0 + (b_th1 - b_th0) * (k / n_bp)
            mid_dist = abs(th_k - (b_th0 + b_th1) * 0.5)
            tilt_x = math.radians(28.0) if mid_dist < 3.8 else 0.0
            xf_k = rot_frame_matrix(r_r, th_k, 5.30) @ Matrix.Rotation(tilt_x, 4, "X")
            bmesh.ops.create_cube(bm_rail, size=1.0, matrix=xf_k @ Matrix.Diagonal((0.028, 0.028, 0.92, 1.0)))
        rail_m = bpy.data.meshes.new(f"SouthBalcony_Rail_{bal_tag}_Mesh")
        bmesh.ops.recalc_face_normals(bm_rail, faces=bm_rail.faces)
        bm_rail.to_mesh(rail_m)
        bm_rail.free()
        rail_o = bpy.data.objects.new(f"SouthBalcony_Rail_{bal_tag}", rail_m)
        link_obj(rail_o, col)
        assign_mat(rail_o, mat_rust)

    # B. Tilted Abandoned Showa Onsen Rooftop Signboard Lattice Frame (perched above theta=262°!)
    xf_sign = rot_frame_matrix(R_WALL + 2.35, 262.0, 8.85) @ Matrix.Rotation(math.radians(-6.5), 4, "Y")
    sg_m = bpy.data.meshes.new("SouthRoof_OnsenSignFrame_Mesh")
    bm_sg = bmesh.new()
    # 4 vertical rusted steel lattice legs + 3 horizontal sign cross-rails + diagonal wind braces
    for sx in (-3.2, -1.1, 1.1, 3.2):
        bmesh.ops.create_cube(bm_sg, size=1.0, matrix=xf_sign @ Matrix.Translation((sx, 0.0, 0.0)) @ Matrix.Diagonal((0.10, 0.10, 2.55, 1.0)))
        bmesh.ops.create_cube(bm_sg, size=1.0, matrix=xf_sign @ Matrix.Translation((sx, 0.75, -0.25)) @ Matrix.Rotation(math.radians(22), 4, "X") @ Matrix.Diagonal((0.07, 0.07, 2.25, 1.0)))
    for sz in (-0.75, 0.25, 1.15):
        bmesh.ops.create_cube(bm_sg, size=1.0, matrix=xf_sign @ Matrix.Translation((0.0, 0.0, sz)) @ Matrix.Diagonal((6.75, 0.08, 0.09, 1.0)))
    # 3 weathered remaining crooked metal signboard backing panels (leaving broken gaps where old panels fell off!)
    for px_s, pw_s, rt_s in [(-2.15, 1.85, 0.04), (0.05, 1.92, -0.09), (2.20, 1.45, 0.14)]:
        bmesh.ops.create_cube(bm_sg, size=1.0, matrix=xf_sign @ Matrix.Translation((px_s, -0.06, 0.25)) @ Matrix.Rotation(rt_s, 4, "Y") @ Matrix.Diagonal((pw_s, 0.04, 1.65, 1.0)))
    bmesh.ops.recalc_face_normals(bm_sg, faces=bm_sg.faces)
    bm_sg.to_mesh(sg_m)
    bm_sg.free()
    sg_o = bpy.data.objects.new("SouthRoof_OnsenSignFrame", sg_m)
    link_obj(sg_o, col)
    assign_mat(sg_o, mat_rust)

    # C. Twin Stilted Cylindrical Hot-Spring Water Towers + Rooftop Penthouses + Overhead Steam Pipe Bridge!
    for wt_tag, wt_th in [("SW", 220.0), ("SE", 322.0)]:
        p_wt = rot_pt(R_WALL + 3.4, wt_th, 9.25)
        bpy.ops.mesh.primitive_cylinder_add(vertices=24, radius=1.05, depth=1.95, location=p_wt)
        wt_o = bpy.context.active_object
        wt_o.name = f"SouthRoof_WaterTank_{wt_tag}"
        bpy.ops.object.shade_smooth()
        link_obj(wt_o, col)
        assign_mat(wt_o, mat_metal)
        # 4 rusted steel support stilts under each rooftop water tank
        for leg_a in (0, 90, 180, 270):
            la = math.radians(leg_a)
            lp0 = p_wt + Vector((math.cos(la) * 0.78, math.sin(la) * 0.78, -1.65))
            lp1 = p_wt + Vector((math.cos(la) * 0.78, math.sin(la) * 0.78, -0.85))
            create_tube_along_points(f"SouthRoof_TankLeg_{wt_tag}_{leg_a}", [tuple(lp0), tuple(lp1)], 0.055, col, mat_rust, profile="ROUND")

    for sp_name, sp_th, sp_sz in [
        ("SouthRoof_Penthouse_W", 236.0, (3.2, 2.3, 1.85)),
        ("SouthRoof_Penthouse_M", 284.0, (2.6, 2.1, 1.60)),
        ("SouthRoof_Penthouse_E", 316.0, (3.0, 2.2, 1.75)),
    ]:
        create_box(
            sp_name, sp_sz, rot_pt(R_WALL + 3.6, sp_th, 8.55),
            col, mat_metal, rot=(0, 0, math.radians(sp_th) - math.pi * 0.5), bevel=0.02,
        )

    # Overhead oxidized bronze thermal steam pipe running along the 2nd-story roof edge between penthouses
    south_steam_pts = [tuple(rot_pt(R_WALL + 2.35, 222.0 + (322.0 - 222.0) * (k / 12.0), 8.20)) for k in range(13)]
    create_tube_along_points("SouthRoof_SteamManifold", south_steam_pts, 0.11, col, mats["bronze_pipe"], profile="ROUND")

    # D. Abandoned Overturned Wooden Resort Benches & Fallen Parapet Masonry Rubble along the Behind Shoreline!
    for bn_i, (bn_th, bn_r, bn_tilt) in enumerate([(208.0, 17.65, 0.35), (254.0, 17.55, -0.22), (312.0, 17.60, 0.42), (282.0, 17.60, -0.28)]):
        xf_bn = rot_frame_matrix(bn_r, bn_th, 0.36) @ Matrix.Rotation(bn_tilt, 4, "X") @ Matrix.Rotation(math.radians(15 * (bn_i - 1)), 4, "Z")
        bm_bn = bmesh.new()
        # Bench seat slats + backrest slats + 2 rusted iron side frames
        for sy_b in (-0.16, 0.0, 0.16):
            bmesh.ops.create_cube(bm_bn, size=1.0, matrix=xf_bn @ Matrix.Translation((0.0, sy_b, 0.0)) @ Matrix.Diagonal((1.65, 0.11, 0.038, 1.0)))
        for sz_b in (0.18, 0.34, 0.48):
            bmesh.ops.create_cube(bm_bn, size=1.0, matrix=xf_bn @ Matrix.Translation((0.0, 0.24, sz_b)) @ Matrix.Rotation(math.radians(-14), 4, "X") @ Matrix.Diagonal((1.65, 0.036, 0.10, 1.0)))
        for sx_b in (-0.68, 0.68):
            bmesh.ops.create_cube(bm_bn, size=1.0, matrix=xf_bn @ Matrix.Translation((sx_b, 0.0, -0.18)) @ Matrix.Diagonal((0.055, 0.44, 0.38, 1.0)))
        bn_m = bpy.data.meshes.new(f"AbandonedBench_{bn_i}_Mesh")
        bmesh.ops.recalc_face_normals(bm_bn, faces=bm_bn.faces)
        bm_bn.to_mesh(bn_m)
        bm_bn.free()
        bn_o = bpy.data.objects.new(f"AbandonedBench_{bn_i}", bn_m)
        link_obj(bn_o, col)
        assign_mat(bn_o, mats["mahogany"])

    return col


def build_leafy_shrub_clump(name, center, radius_x, radius_y, height, col, mat, seed=1):
    rng = random.Random(seed)
    mesh = bpy.data.meshes.new(name + "_Mesh")
    bm = bmesh.new()

    cx, cy, cz = center
    n_leaves = max(170, min(420, int(185 * (radius_x * height))))
    sub_centers = [
        Vector((
            cx + rng.uniform(-radius_x * 0.50, radius_x * 0.50),
            cy + rng.uniform(-radius_y * 0.42, radius_y * 0.42),
            cz + rng.uniform(-0.01, height * 0.22),
        ))
        for _ in range(5)
    ]

    for _ in range(n_leaves):
        sc = rng.choice(sub_centers)
        theta = rng.uniform(0.0, math.tau)
        phi = rng.uniform(0.10, math.pi * 0.62)
        r = rng.uniform(0.14, 0.68) * max(radius_x, height) * 0.62
        pos = sc + Vector((
            math.cos(theta) * math.sin(phi) * r * 1.06,
            math.sin(theta) * math.sin(phi) * r * 0.82,
            math.cos(phi) * r * (height / max(0.5, radius_x)) * 0.82,
        ))
        if pos.z < cz - 0.02:
            pos.z = cz + rng.uniform(-0.02, 0.06)

        lw = rng.uniform(0.052, 0.105)
        ll = rng.uniform(0.14, 0.28)
        arch = rng.uniform(0.018, 0.046)
        cup = rng.uniform(0.008, 0.022)
        rot = Euler((rng.uniform(-0.85, 0.85), rng.uniform(-0.75, 0.75), theta + rng.uniform(-0.8, 0.8)), "XYZ").to_matrix().to_4x4()
        xf = Matrix.Translation(pos) @ rot
        # Sculpted botanical leaf blade: tapered petiole -> cupped mid-blade with raised V-midrib -> drooping pointed tip!
        v_base = bm.verts.new(xf @ Vector((0.0, 0.0, 0.0)))
        v_m1   = bm.verts.new(xf @ Vector((0.0, ll * 0.34, arch * 0.85)))
        v_m2   = bm.verts.new(xf @ Vector((0.0, ll * 0.70, arch * 0.55)))
        v_tip  = bm.verts.new(xf @ Vector((0.0, ll, -arch * 0.65)))
        v_l1   = bm.verts.new(xf @ Vector((-lw * 0.88, ll * 0.32, arch * 0.85 + cup)))
        v_l2   = bm.verts.new(xf @ Vector((-lw * 0.62, ll * 0.68, arch * 0.50 + cup * 0.6)))
        v_r1   = bm.verts.new(xf @ Vector(( lw * 0.88, ll * 0.32, arch * 0.85 + cup)))
        v_r2   = bm.verts.new(xf @ Vector(( lw * 0.62, ll * 0.68, arch * 0.50 + cup * 0.6)))
        bm.faces.new((v_base, v_l1, v_m1))
        bm.faces.new((v_m1, v_l1, v_l2, v_m2))
        bm.faces.new((v_m2, v_l2, v_tip))
        bm.faces.new((v_base, v_m1, v_r1))
        bm.faces.new((v_m1, v_m2, v_r2, v_r1))
        bm.faces.new((v_m2, v_tip, v_r2))

    for _ in range(44):
        gx = cx + rng.uniform(-radius_x * 0.76, radius_x * 0.76)
        gy = cy + rng.uniform(-radius_y * 0.66, radius_y * 0.66)
        gh = rng.uniform(0.24, min(height * 0.92, 0.78))
        gw = rng.uniform(0.013, 0.024)
        ga = rng.uniform(0.0, math.tau)
        lean = rng.uniform(0.14, 0.38)
        dx, dy = math.cos(ga), math.sin(ga)
        px, py = -dy * gw, dx * gw
        # Graceful 3-segment parabolic arched grass blade rooted 5cm into concrete/ground!
        gz0 = cz - 0.05
        b0 = bm.verts.new((gx - px, gy - py, gz0))
        b1 = bm.verts.new((gx + px, gy + py, gz0))
        s1_0 = bm.verts.new((gx + dx * lean * 0.16 - px * 0.82, gy + dy * lean * 0.16 - py * 0.82, cz + gh * 0.36))
        s1_1 = bm.verts.new((gx + dx * lean * 0.16 + px * 0.82, gy + dy * lean * 0.16 + py * 0.82, cz + gh * 0.36))
        s2_0 = bm.verts.new((gx + dx * lean * 0.54 - px * 0.48, gy + dy * lean * 0.54 - py * 0.48, cz + gh * 0.76))
        s2_1 = bm.verts.new((gx + dx * lean * 0.54 + px * 0.48, gy + dy * lean * 0.54 + py * 0.48, cz + gh * 0.76))
        tip = bm.verts.new((gx + dx * lean, gy + dy * lean, cz + gh * 0.96))
        bm.faces.new((b0, b1, s1_1, s1_0))
        bm.faces.new((s1_0, s1_1, s2_1, s2_0))
        bm.faces.new((s2_0, s2_1, tip))

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()
    for poly in mesh.polygons:
        poly.use_smooth = True
    obj = bpy.data.objects.new(name, mesh)
    link_obj(obj, col)
    assign_mat(obj, mat)
    return obj


def build_patio_umbrella(col, mats):
    """High-detail fallen weathered turquoise patio parasol (matches 05.jpg & 02-door-closeup.png!):
    - Turned pole with ribbed grip handle, rounded base ferrule/pommel (NO raw cutoff!), sliding runner sleeve,
      top notch hub, and turned conical apex finial cap
    - 8 underside steel canopy ribs, 8 diagonal stretcher struts, and metallic rib-tip caps
    - 16-segment scalloped/billowed fabric canopy with subtle concave fabric sag between ribs + hanging valance fringe!"""
    base_pos = rot_pt(16.65, 65.5, 0.06)
    tilt = Euler((math.radians(-16.0), math.radians(24.0), math.radians(-12.0)), "XYZ")
    xf_u = Matrix.Translation(base_pos) @ tilt.to_matrix().to_4x4()

    sides = 8
    r_outer, r_mid = 1.28, 0.66
    z_can = 1.18
    z_apex = z_can + 0.44
    z_runner = z_can - 0.16

    # 1. Detailed Pole, Turned Ribbed Handle + Rounded Pommel Cap (zero cutoff!), Runner Sleeve, Top Finial & 8 Steel Ribs/Stretchers!
    p_mesh = bpy.data.meshes.new("PatioUmbrella_Pole_Mesh")
    bmp = bmesh.new()
    # Main aluminum/steel shaft (z = 0.24 .. z_apex)
    bmesh.ops.create_cone(bmp, cap_ends=True, cap_tris=False, segments=18, radius1=0.025, radius2=0.023, depth=z_apex - 0.22, matrix=xf_u @ Matrix.Translation((0, 0, (0.22 + z_apex) * 0.5)))
    # Turned ribbed wooden/metal bottom grip handle + stepped brass collar + rounded bottom pommel ferrule!
    handle_profile = [
        (0.00, 0.008),  # rounded bottom ferrule tip
        (0.015, 0.022),
        (0.035, 0.032),  # bulbous pommel end
        (0.065, 0.035),
        (0.095, 0.030),  # ergonomic grip waist
        (0.145, 0.032),
        (0.195, 0.030),
        (0.225, 0.034),  # upper handle bolster ring
        (0.245, 0.027),  # metal ferrule transition onto shaft
    ]
    n_hl = 18
    h_rings = []
    for hz, hrad in handle_profile:
        h_rings.append([bmp.verts.new(xf_u @ Vector((math.cos(k / n_hl * math.tau) * hrad, math.sin(k / n_hl * math.tau) * hrad, hz))) for k in range(n_hl)])
    for ri in range(len(h_rings) - 1):
        for k in range(n_hl):
            kn = (k + 1) % n_hl
            bmp.faces.new((h_rings[ri][k], h_rings[ri][kn], h_rings[ri + 1][kn], h_rings[ri + 1][k]))
    bmp.faces.new(list(reversed(h_rings[0])))
    bmp.faces.new(h_rings[-1])

    # Sliding runner collar + upper crown notch hub + turned conical top apex finial cap!
    bmesh.ops.create_cone(bmp, cap_ends=True, cap_tris=False, segments=18, radius1=0.042, radius2=0.038, depth=0.085, matrix=xf_u @ Matrix.Translation((0, 0, z_runner)))
    bmesh.ops.create_cone(bmp, cap_ends=True, cap_tris=False, segments=18, radius1=0.044, radius2=0.036, depth=0.055, matrix=xf_u @ Matrix.Translation((0, 0, z_apex - 0.05)))
    bmesh.ops.create_cone(bmp, cap_ends=True, cap_tris=False, segments=18, radius1=0.048, radius2=0.014, depth=0.095, matrix=xf_u @ Matrix.Translation((0, 0, z_apex + 0.048)))
    bmesh.ops.create_uvsphere(bmp, u_segments=12, v_segments=8, radius=0.017, matrix=xf_u @ Matrix.Translation((0, 0, z_apex + 0.098)))

    # 8 Visible Underside Steel Canopy Ribs + 8 Diagonal Stretcher Struts + Rib Tip Ferrules!
    def add_strut(p0_l, p1_l, rad_s):
        dv = p1_l - p0_l
        if dv.length < 1e-4:
            return
        mid = (p0_l + p1_l) * 0.5
        rot_q = dv.normalized().to_track_quat("Z", "Y").to_matrix().to_4x4()
        bmesh.ops.create_cone(bmp, cap_ends=True, cap_tris=False, segments=8, radius1=rad_s, radius2=rad_s, depth=dv.length, matrix=xf_u @ Matrix.Translation(mid) @ rot_q)

    for i in range(sides):
        ang = (i / sides) * math.tau
        ca, sa = math.cos(ang), math.sin(ang)
        p_top = Vector((ca * 0.035, sa * 0.035, z_apex - 0.03))
        p_mid = Vector((ca * r_mid, sa * r_mid, z_can + 0.22))
        p_tip = Vector((ca * (r_outer + 0.025), sa * (r_outer + 0.025), z_can - 0.135))
        p_run = Vector((ca * 0.036, sa * 0.036, z_runner))
        add_strut(p_top, p_mid, 0.0085)
        add_strut(p_mid, p_tip, 0.0075)
        add_strut(p_run, p_mid, 0.0075)
        # Small metal tip ball ferrule at each rib corner
        bmesh.ops.create_uvsphere(bmp, u_segments=8, v_segments=6, radius=0.013, matrix=xf_u @ Matrix.Translation(p_tip))

    bmesh.ops.recalc_face_normals(bmp, faces=bmp.faces)
    bmp.to_mesh(p_mesh)
    bmp.free()
    for poly in p_mesh.polygons:
        poly.use_smooth = True
    pole = bpy.data.objects.new("PatioUmbrella_Pole", p_mesh)
    link_obj(pole, col)
    assign_mat(pole, mats["rooftop_metal"])

    # 2. 16-Segment Scalloped Billowed Fabric Canopy + Hanging Valance Skirt (concave sag between each of the 8 ribs!)
    mesh = bpy.data.meshes.new("PatioUmbrella_Canopy_Mesh")
    bm = bmesh.new()
    n_seg = sides * 2  # 16 radial segments: alternating rib spine (even) & gently sagging fabric midpoint (odd)!
    apex = bm.verts.new(xf_u @ Vector((0.0, 0.0, z_apex + 0.005)))
    mid_ring, out_ring, val_ring = [], [], []
    for i in range(n_seg):
        ang = (i / n_seg) * math.tau
        ca, sa = math.cos(ang), math.sin(ang)
        is_between = (i % 2 == 1)
        # Slight realistic concave fabric droop between steel ribs!
        r_m = r_mid * (0.965 if is_between else 1.0)
        z_m = z_can + (0.215 if is_between else 0.245)
        r_o = r_outer * (0.955 if is_between else 1.0)
        z_o = z_can - (0.095 if is_between else 0.125)
        # Short hanging scalloped fabric valance skirt around the outer rim
        z_v = z_o - (0.105 if is_between else 0.145)
        mid_ring.append(bm.verts.new(xf_u @ Vector((ca * r_m, sa * r_m, z_m))))
        out_ring.append(bm.verts.new(xf_u @ Vector((ca * r_o, sa * r_o, z_o))))
        val_ring.append(bm.verts.new(xf_u @ Vector((ca * (r_o + 0.015), sa * (r_o + 0.015), z_v))))

    for i in range(n_seg):
        j = (i + 1) % n_seg
        bm.faces.new((apex, mid_ring[i], mid_ring[j]))
        bm.faces.new((mid_ring[i], out_ring[i], out_ring[j], mid_ring[j]))
        bm.faces.new((out_ring[i], val_ring[i], val_ring[j], out_ring[j]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()
    for poly in mesh.polygons:
        poly.use_smooth = True

    canopy = bpy.data.objects.new("PatioUmbrella_Canopy", mesh)
    link_obj(canopy, col)
    assign_mat(canopy, mats["umbrella"])
    mod = canopy.modifiers.new("Solidify", "SOLIDIFY")
    mod.thickness = 0.014


def build_vintage_lamppost(name, theta_deg, col, mats):
    """Retro Showa twin-globe iron courtyard lamppost seen in 04.jpg & 10.png!"""
    xf = rot_frame_matrix(17.1, theta_deg, 0.15)
    pole_pts = [tuple(xf @ Vector((0, 0, 0.0))), tuple(xf @ Vector((0, 0, 3.65)))]
    create_tube_along_points(f"{name}_Pole", pole_pts, 0.045, col, mats["rust_steel"], profile="ROUND")
    for s_i, sx in enumerate((-1.0, 1.0)):
        arm_pts = [
            tuple(xf @ Vector((0.0, 0.0, 3.25))),
            tuple(xf @ Vector((sx * 0.28, 0.0, 3.62))),
            tuple(xf @ Vector((sx * 0.52, 0.0, 3.45))),
        ]
        create_tube_along_points(f"{name}_Arm_{s_i}", arm_pts, 0.022, col, mats["rust_steel"], profile="ROUND")
        g_pos = xf @ Vector((sx * 0.52, 0.0, 3.30))
        bpy.ops.mesh.primitive_uv_sphere_add(segments=16, ring_count=10, radius=0.14, location=g_pos)
        globe = bpy.context.active_object
        globe.name = f"{name}_Globe_{s_i}"
        bpy.ops.object.shade_smooth()
        link_obj(globe, col)
        assign_mat(globe, mats["conservatory_glass"])


def build_foliage_and_props(mats):
    """Populates climbing ivy on curved dome ribs & rooflines, circular shoreline shrubs,
    vintage lampposts (04.jpg, 10.png), tilted AC units & pipes (11.png), patio umbrella, and water debris."""
    col = get_or_create_collection("05_Foliage_And_Props")

    # 1. Climbing ivy wrapping up key curved dome steel ribs!
    for v_i, (th, z_max, seed) in enumerate([
        (123.75, 7.2, 301),
        (101.25, 5.2, 302),
        (56.25,  6.8, 303),
        (33.75,  5.6, 304),
        (11.25,  4.8, 305),
        (146.25, 6.4, 306),
    ]):
        pts = []
        for s in range(6):
            frac = s / 5.0
            z = 0.05 + frac * z_max
            if z <= 4.9:
                p = rot_pt(R_DOME - 0.12, th + math.sin(s * 1.9) * 0.8, z)
            else:
                phi = math.degrees(math.asin(min(0.9, (z - 4.9) / 13.6)))
                p = dome_point(th + math.sin(s * 1.9) * 0.8, phi)
            pts.append(tuple(p))
        build_vine_with_leaves(f"DomeRibVine_{v_i}", pts, col, mats, radius=0.025, leaf_density=13, leaf_scale=2.2, seed=seed)

    # Cascading sunlit vines along the curved Right & Left Rooflines and Right Arched-Arcade Ring!
    right_roof_pts = [tuple(rot_pt(R_WALL - 0.15, 45.0 + (80.0 - 45.0) * (k / 7.0), 5.45 + math.sin(k) * 0.10)) for k in range(8)]
    build_vine_with_leaves("RoofVine_RightArc", right_roof_pts, col, mats, radius=0.032, leaf_density=11, leaf_scale=2.7, seed=310)

    arcade_vine_pts = [tuple(rot_pt(R_DOME - 0.12, 12.0 + (54.0 - 12.0) * (k / 6.0), 4.98 + math.sin(k) * 0.08)) for k in range(7)]
    build_vine_with_leaves("RoofVine_RightArcade", arcade_vine_pts, col, mats, radius=0.028, leaf_density=10, leaf_scale=2.5, seed=311)

    left_roof_pts = [tuple(rot_pt(R_WALL - 0.15, 102.0 + (152.0 - 102.0) * (k / 6.0), 5.75 + math.sin(k) * 0.10)) for k in range(7)]
    build_vine_with_leaves("RoofVine_LeftArc", left_roof_pts, col, mats, radius=0.028, leaf_density=9, leaf_scale=2.4, seed=312)

    # 2. Multi-Leaf Shoreline Shrubs & Grasses seated solidly ON the concrete apron & steps (ZERO floating over water!)
    # Format: (theta_deg, radius_m, z_base, rad_spread, height_m, seed)
    shrub_angles = [
        # Sunlit lush right arc seated firmly on the R=16.9..19.8m concrete apron (top Z=0.16)
        (76.0, 17.65, 0.14, 1.10, 0.82, 401),
        (67.0, 17.60, 0.14, 1.35, 0.94, 402),
        (56.0, 17.65, 0.14, 1.40, 0.98, 403),
        (45.5, 17.75, 0.14, 1.30, 0.96, 404),
        # Shaded left shoreline clumps seated on concrete apron
        (100.0, 17.70, 0.14, 1.10, 0.80, 411),
        (110.0, 17.75, 0.14, 1.25, 0.84, 412),
        (127.0, 17.70, 0.14, 1.35, 0.88, 413),
        (142.0, 17.70, 0.14, 1.40, 0.90, 414),
        (158.0, 17.70, 0.14, 1.40, 0.86, 415),
        # Center-back corner & opposite resort apron weeds
        (83.5, 18.25, 0.14, 1.00, 0.78, 421),
        (215.0, 17.55, 0.16, 1.25, 0.84, 422),
        (245.0, 17.55, 0.16, 1.30, 0.88, 423),
        (305.0, 17.55, 0.16, 1.30, 0.86, 424),
        (325.0, 17.55, 0.16, 1.25, 0.84, 425),
    ]
    for s_i, (th, r_s, z_s, rad, h_s, sd) in enumerate(shrub_angles):
        p = rot_pt(r_s, th, z_s)
        build_leafy_shrub_clump(f"ShoreBush_{s_i:02d}", (p.x, p.y, p.z), rad, rad * 0.58, h_s, col, mats["bush_foliage"], seed=sd)

    # 2b. Dense Low Wall-Base Grass & Wild Weed Verge hugging resort wall/apron/step edges
    #     (softens & hides hard concrete wall/step junctions while keeping both grand staircases 100% unobstructed!)
    wall_verge_specs = [
        # Right cream wing wall-base grass verge (44°..71°, clear of right entrance stairs at 72.5°..82°!)
        (46.0, 18.15, 0.14, 1.05, 0.54, 441),
        (51.5, 18.10, 0.14, 1.15, 0.58, 442),
        (61.5, 18.05, 0.14, 1.20, 0.62, 443),
        (70.0, 18.10, 0.14, 0.95, 0.52, 444),
        # Center recessed alcove wall-base verge (83.5°..96.5°)
        (86.5, 18.85, 0.14, 1.05, 0.52, 445),
        (92.5, 18.85, 0.14, 1.10, 0.54, 446),
        # Left shaded wing wall-base verge (98°..107° & 122.5°..168°, clear of left entrance stairs at 109°..121°!)
        (104.0, 18.10, 0.14, 1.05, 0.54, 447),
        (124.0, 18.10, 0.14, 1.05, 0.56, 448),
        (135.5, 18.10, 0.14, 1.20, 0.58, 449),
        (150.0, 18.10, 0.14, 1.25, 0.56, 450),
        (166.0, 18.10, 0.14, 1.20, 0.54, 451),
        # Opposite 2-story resort wing wall-base grass tufts (193°..332°, seated squarely on Z=0.16 apron!)
        (198.0, 18.05, 0.14, 1.15, 0.62, 455),
        (212.0, 18.05, 0.14, 1.25, 0.68, 460),
        (228.0, 18.05, 0.14, 1.20, 0.64, 456),
        (246.0, 18.05, 0.14, 1.15, 0.60, 461),
        (264.0, 18.05, 0.14, 1.25, 0.66, 462),
        (288.0, 18.05, 0.14, 1.20, 0.64, 457),
        (304.0, 18.05, 0.14, 1.25, 0.68, 463),
        (322.0, 18.05, 0.14, 1.15, 0.62, 458),
        # Wild overgrown bushes sprouting out of broken resort windowsills & rooftop parapet cracks!
        (58.0,  18.42, 0.90, 0.72, 0.68, 470),
        (131.0, 18.42, 0.90, 0.75, 0.65, 471),
        (147.0, 18.42, 0.90, 0.72, 0.64, 472),
        (218.0, 18.42, 0.90, 0.75, 0.66, 473),
        (312.0, 18.42, 0.90, 0.78, 0.68, 474),
        (54.0,  18.55, 4.68, 1.05, 0.85, 475),
        (68.0,  18.55, 4.68, 0.95, 0.78, 476),
        (134.0, 18.55, 4.92, 1.10, 0.88, 477),
        (298.0, 18.55, 4.92, 1.05, 0.84, 478),
        (324.0, 18.55, 4.92, 1.00, 0.80, 479),
        # Wild bushes spilling over the broken 2nd-story south balconies!
        (232.0, 17.55, 4.92, 1.15, 0.88, 490),
        (314.0, 17.55, 4.92, 1.15, 0.86, 491),
    ]
    for v_i, (th, r_v, z_v, rad, h_v, sd) in enumerate(wall_verge_specs):
        pv = rot_pt(r_v, th, z_v)
        build_leafy_shrub_clump(f"WallEdgeGrass_{v_i:02d}", (pv.x, pv.y, pv.z), rad, rad * 0.52, h_v, col, mats["bush_foliage"], seed=sd)

    # 2c. Extra Cascading Abandoned Wall Vines draping down across exterior facades, broken balconies & rooftop sign!
    for wv_i, (th_wv, r_wv, z_top_wv, z_bot_wv, sd_wv) in enumerate([
        (51.0,  R_WALL - 0.16, 4.85, 0.65, 481),
        (63.5,  R_WALL - 0.16, 4.85, 1.10, 482),
        (98.5,  R_WALL - 0.16, 5.05, 0.85, 483),
        (128.5, R_WALL - 0.16, 5.05, 0.75, 484),
        (145.0, R_WALL - 0.16, 5.05, 1.05, 485),
        (206.0, R_WALL - 0.16, 5.05, 0.95, 486),
        (294.0, R_WALL - 0.16, 5.05, 0.85, 487),
        (325.0, R_WALL - 0.16, 5.05, 0.90, 488),
        # Cascading over broken 2nd-story south balconies!
        (225.0, R_WALL - 1.52, 5.10, 2.05, 494),
        (242.0, R_WALL - 1.52, 5.10, 2.45, 495),
        (306.0, R_WALL - 1.52, 5.10, 2.15, 496),
        (320.0, R_WALL - 1.52, 5.10, 2.55, 497),
        # Climbing the tilted rooftop onsen signboard!
        (262.0, R_WALL - 0.05, 10.65, 7.65, 498),
    ]):
        wv_pts = [
            tuple(rot_pt(r_wv, th_wv + math.sin(k * 1.3 + wv_i) * 0.65, z_top_wv - (z_top_wv - z_bot_wv) * (k / 6.0)))
            for k in range(7)
        ]
        build_vine_with_leaves(f"FacadeHangVine_{wv_i:02d}", wv_pts, col, mats, radius=0.020, leaf_density=16, leaf_scale=2.0, seed=sd_wv)

    # 2d. Random Piles of Damp Dirt & Crumbled Plaster hugging exterior resort walls all around the courtyard!
    dirt_rng = random.Random(7731)
    wall_dirt_specs = [
        # (theta_deg, r_pos, sx, sy, height) — all seated firmly on Z=0.16 apron, keeping grand doorways clear!
        (52.5,  18.20, 1.30, 0.65, 0.28),
        (65.0,  18.22, 1.10, 0.58, 0.25),
        (88.0,  19.00, 1.15, 0.60, 0.26),  # recessed center alcove wall base
        (103.5, 18.20, 1.20, 0.62, 0.28),
        (125.5, 18.22, 1.35, 0.68, 0.32),
        (140.0, 18.20, 1.15, 0.60, 0.26),
        (156.5, 18.22, 1.25, 0.64, 0.29),
        (174.0, 18.20, 1.10, 0.58, 0.24),
        # Behind 2-story buildings (SouthWest & SouthEast wings, 193°..332°)
        (203.0, 18.20, 1.30, 0.66, 0.30),
        (221.0, 18.22, 1.15, 0.60, 0.26),
        (241.0, 18.20, 1.35, 0.68, 0.32),
        (260.0, 18.22, 1.20, 0.62, 0.28),
        (292.0, 18.20, 1.30, 0.66, 0.30),
        (316.0, 18.22, 1.18, 0.62, 0.27),
        (327.0, 18.20, 1.15, 0.60, 0.25),
    ]
    for dp_i, (th_d, r_d, sx_d, sy_d, h_d) in enumerate(wall_dirt_specs):
        dm = bpy.data.meshes.new(f"WallDirtPile_{dp_i:02d}_Mesh")
        bmd = bmesh.new()
        n_ang = 16
        r_steps = [0.25, 0.58, 0.88, 1.15]
        center_v = bmd.verts.new((0.0, 0.0, h_d))
        rings_v = []
        for rs_i, rf in enumerate(r_steps):
            rv = []
            for a_i in range(n_ang):
                ang = (a_i / n_ang) * math.tau
                jx = sx_d * rf * dirt_rng.uniform(0.82, 1.18)
                jy = sy_d * rf * dirt_rng.uniform(0.82, 1.18)
                if rs_i == len(r_steps) - 1:
                    vz = -0.025  # tucks cleanly into the concrete apron
                else:
                    fall = max(0.0, 1.0 - (rf / 1.15) ** 1.55)
                    vz = h_d * fall + dirt_rng.uniform(-0.025, 0.045) * fall
                rv.append(bmd.verts.new((math.cos(ang) * jx, math.sin(ang) * jy, vz)))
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
        for poly in dm.polygons:
            poly.use_smooth = True
        d_obj = bpy.data.objects.new(f"WallDirtPile_{dp_i:02d}", dm)
        d_obj.location = rot_pt(r_d, th_d, 0.16)
        d_obj.rotation_euler = (0.0, 0.0, math.radians(th_d) - math.pi * 0.5 + dirt_rng.uniform(-0.22, 0.22))
        link_obj(d_obj, col)
        assign_mat(d_obj, mats["dirt_rubble"])

        # 3 small half-buried broken masonry chunks nestled inside each wall-base dirt pile
        xf_dp = rot_frame_matrix(r_d, th_d, 0.16)
        for ck in range(3):
            c_loc = xf_dp @ Vector((dirt_rng.uniform(-0.55 * sx_d, 0.55 * sx_d), dirt_rng.uniform(-0.40 * sy_d, 0.35 * sy_d), dirt_rng.uniform(0.03, h_d * 0.65)))
            c_sz = (dirt_rng.uniform(0.11, 0.26), dirt_rng.uniform(0.09, 0.20), dirt_rng.uniform(0.06, 0.13))
            create_box(
                f"WallDirtChunk_{dp_i:02d}_{ck}", c_sz, c_loc, col,
                mats["mortar_rubble"] if ck % 2 == 0 else mats["brick"],
                rot=(dirt_rng.uniform(-0.4, 0.4), dirt_rng.uniform(-0.4, 0.4), dirt_rng.uniform(0.0, math.tau)),
                bevel=0.008,
            )

    # 2e. Real 3D Exterior Cracked-Plaster Spall Patches flush against 1st-story resort walls!
    #     (Strictly seated flush on each wing's exact inner facade radius: R_WALL=18.60 or center R=19.45!)
    spall_rng = random.Random(8842)
    ext_spall_specs = [
        # (theta_deg, r_wall_face, z_mid, width_m, height_m, exposed_brick)
        (86.2,  19.43, 1.85, 0.72, 0.48, True),   # Center recessed alcove cracked plaster breakout
        (93.8,  19.43, 2.65, 0.62, 0.42, False),
        (106.5, 18.58, 2.20, 0.76, 0.52, True),   # Left shaded wing deep masonry spall
        (148.5, 18.58, 1.55, 0.68, 0.48, False),
        (61.0,  18.58, 3.85, 0.66, 0.42, True),   # Right sunlit cream wing cracked stucco patch
        (48.5,  18.58, 1.65, 0.64, 0.44, False),
        # Behind 2-story buildings (strictly flush on 1st-story R=18.58m facade!)
        (216.0, 18.58, 2.10, 0.78, 0.54, True),
        (257.0, 18.58, 2.75, 0.72, 0.48, False),
        (319.5, 18.58, 1.90, 0.76, 0.52, True),
    ]
    for sp_i, (th_s, r_s, z_s, w_s, h_s, use_brick) in enumerate(ext_spall_specs):
        spm = bpy.data.meshes.new(f"ExteriorWallSpall_{sp_i:02d}_Mesh")
        bm_sp = bmesh.new()
        # Thin jagged polygonal plaster-breakout patch hugging the curved wall face cleanly
        n_v = 14
        cv_f = bm_sp.verts.new((0.0, -0.016, 0.0))
        cv_b = bm_sp.verts.new((0.0,  0.024, 0.0))
        f_ring, b_ring = [], []
        for k in range(n_v):
            a = (k / n_v) * math.tau
            jag = spall_rng.uniform(0.45, 1.18)
            rx = (w_s * 0.5) * jag
            rz = (h_s * 0.5) * jag
            px = math.cos(a) * rx
            pz = math.sin(a) * rz
            f_ring.append(bm_sp.verts.new((px, -0.012 + spall_rng.uniform(-0.005, 0.005), pz)))
            b_ring.append(bm_sp.verts.new((px,  0.024, pz)))
        for k in range(n_v):
            kn = (k + 1) % n_v
            bm_sp.faces.new((cv_f, f_ring[k], f_ring[kn]))
            bm_sp.faces.new((cv_b, b_ring[kn], b_ring[k]))
            bm_sp.faces.new((f_ring[k], b_ring[k], b_ring[kn], f_ring[kn]))
        bmesh.ops.recalc_face_normals(bm_sp, faces=bm_sp.faces)
        bm_sp.to_mesh(spm)
        bm_sp.free()
        sp_o = bpy.data.objects.new(f"ExteriorWallSpall_{sp_i:02d}", spm)
        sp_o.matrix_world = rot_frame_matrix(r_s, th_s, z_s)
        link_obj(sp_o, col)
        assign_mat(sp_o, mats["brick"] if use_brick else mats["mortar_rubble"])

    # 3. Patio Umbrella on Right Shoreline!
    build_patio_umbrella(col, mats)

    # 4. Vintage Twin-Globe Lampposts around the Circular Courtyard (seen in 04.jpg, details-08.jpeg & 10.png!)
    for l_i, th_l in enumerate([130.0, 48.0, 212.0, 324.0]):
        build_vintage_lamppost(f"VintageLamp_{l_i}", th_l, col, mats)
    # Iconic 3-lamp vintage lamppost on the right promenade floor (exact 3 'lamps' in 04-annotated.jpg!)
    xf_rlamp = rot_frame_matrix(18.45, 24.5, 0.72)
    create_tube_along_points("VintageLamp_RightStairs_Pole", [tuple(xf_rlamp @ Vector((0, 0, 0.0))), tuple(xf_rlamp @ Vector((0, 0, 3.65)))], 0.045, col, mats["rust_steel"], profile="ROUND")
    # Center top lantern + left & right sweeping curved lamp arms (3 globes total!)
    for s_i, (sx, arm_z, g_z) in enumerate([(-1.0, 3.12, 3.06), (0.0, 3.55, 3.62), (1.0, 3.12, 3.06)]):
        if sx != 0.0:
            arm_pts = [tuple(xf_rlamp @ Vector((0.0, 0.0, arm_z))), tuple(xf_rlamp @ Vector((sx * 0.30, 0.0, arm_z + 0.42))), tuple(xf_rlamp @ Vector((sx * 0.56, 0.0, arm_z + 0.14)))]
            create_tube_along_points(f"VintageLamp_RightStairs_Arm_{s_i}", arm_pts, 0.022, col, mats["rust_steel"], profile="ROUND")
        gx = sx * 0.56
        # Lantern cap + frosted globe
        bpy.ops.mesh.primitive_cone_add(vertices=12, radius1=0.17, radius2=0.03, depth=0.10, location=xf_rlamp @ Vector((gx, 0.0, g_z + 0.14)))
        cap_l = bpy.context.active_object
        cap_l.name = f"VintageLamp_RightStairs_Cap_{s_i}"
        link_obj(cap_l, col)
        assign_mat(cap_l, mats["rust_steel"])
        bpy.ops.mesh.primitive_uv_sphere_add(segments=16, ring_count=10, radius=0.13, location=xf_rlamp @ Vector((gx, 0.0, g_z)))
        gl = bpy.context.active_object
        gl.name = f"VintageLamp_RightStairs_Globe_{s_i}"
        bpy.ops.object.shade_smooth()
        link_obj(gl, col)
        assign_mat(gl, mats["conservatory_glass"])

    # 5. Detailed Broken AC Units & Heavy Flanged Bronze Thermal Pipes are built in geometry_ruins_detail.py!

    # 6. Collapsed Dome Steel Wreckage & Half-Submerged Ruin Debris in Courtyard Water & Along Shoreline!
    #    Realistic bent/curved fallen dome meridian ribs, broken purlin bars & concrete rubble chunks from the collapsed roof!
    for dname, dsize, dloc, drot in [
        ("WaterDebris_1", (1.85, 0.11, 0.11), (5.2, 8.8, 0.04), (0.06, -0.20, 0.38)),
        ("WaterDebris_2", (1.25, 0.09, 0.09), (6.0, 9.2, 0.02), (-0.08, 0.16, -0.52)),
        ("WaterDebris_3", (2.10, 0.12, 0.12), (9.8, 12.2, 0.06), (0.04, -0.14, 0.22)),
        ("WaterDebris_4", (2.65, 0.14, 0.18), (-7.8, 10.5, 0.08), (0.12, 0.18, 0.65)),
        ("WaterDebris_5", (1.95, 0.10, 0.12), (-9.2, 11.4, 0.05), (-0.10, -0.15, -0.42)),
        ("WaterDebris_6", (2.40, 0.13, 0.16), (11.5, 6.2, 0.10), (0.08, 0.22, 1.12)),
        ("WaterDebris_7", (1.70, 0.09, 0.10), (-11.2, -3.5, 0.04), (0.05, -0.18, 0.85)),
        ("WaterDebris_8", (2.25, 0.12, 0.14), (8.4, -7.8, 0.06), (-0.06, 0.14, -0.75)),
    ]:
        create_box(dname, dsize, dloc, col, mats["rust_steel"], rot=drot, bevel=0.008)

    # Bent curved fallen dome steel rib arcs crashed half-submerged in the flooded basin & against right shoreline steps!
    fallen_ribs = [
        ("FallenDomeRib_Right", [
            (7.4, 11.2, -0.06), (8.6, 12.1, 0.34), (9.9, 12.8, 0.48), (11.3, 13.4, 0.12),
        ], 0.18, 0.24),
        ("FallenDomeRib_Left", [
            (-8.8, 12.2, -0.05), (-7.5, 13.1, 0.42), (-6.1, 13.8, 0.38), (-4.9, 14.3, -0.04),
        ], 0.18, 0.24),
        ("FallenDomeRib_FarRightSteps", [
            (13.2, 4.8, 0.02), (14.4, 5.5, 0.56), (15.6, 6.1, 0.82), (16.7, 6.6, 0.46),
        ], 0.16, 0.22),
        ("FallenDomeRib_SouthWest", [
            (-9.8, -7.2, -0.05), (-8.4, -8.3, 0.36), (-7.0, -9.1, 0.28), (-5.8, -9.6, -0.04),
        ], 0.16, 0.22),
    ]
    for rname, rpts, rw, rh in fallen_ribs:
        create_rect_beam_along_points(rname, rpts, rw, rh, col, mats["rust_steel"])

    return col


def build_distant_hills(mats):
    """Lush Japanese mountain ridges wrapping around the valley outside the rotunda:
    - Far-right sunlit forested hill rising clearly through the open gap (05.jpg right, 06.png left!)
    - Subtle green ridge behind the far-left rooftop (01.jpg!)
    - Lush rolling forested mountain range behind the opposite glass conservatory (04.jpg, 06.png, 07.png!)
    - Leaves the center sky directly behind the door 100% open to showcase the summer clouds!"""
    col = get_or_create_collection("06_Distant_Hills")
    rng = random.Random(99)

    def make_ridge_arc(name, th0_deg, th1_deg, r_near, r_far, max_h, peak_th_deg, sigma_deg):
        mesh = bpy.data.meshes.new(name + "_Mesh")
        bm = bmesh.new()
        bmesh.ops.create_grid(bm, x_segments=48, y_segments=14, size=1.0)
        for v in bm.verts:
            u = v.co.x + 0.5
            w = v.co.y + 0.5
            th = th0_deg + u * (th1_deg - th0_deg)
            rad = r_near + w * (r_far - r_near)
            env = math.exp(-((th - peak_th_deg) / sigma_deg) ** 2)
            edge_fade = min(1.0, min(u, 1.0 - u) * 5.0)
            canopy = 0.70 * math.sin(th * 0.45) + 0.45 * math.cos(th * 1.15 + rad * 0.2) + rng.uniform(-0.25, 0.25)
            wz = -1.2 + (0.25 + 0.75 * w) * (max_h * env * edge_fade) + canopy * env * edge_fade
            v.co = rot_pt(rad, th, wz)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.to_mesh(mesh)
        bm.free()
        obj = bpy.data.objects.new(name, mesh)
        for poly in obj.data.polygons:
            poly.use_smooth = True
        link_obj(obj, col)
        assign_mat(obj, mats["hills"])
        return obj

    # 1. Far-right sunlit mountain ridge visible through the open gap (theta = 4°..44°) in 05.jpg!
    #    (Floating HillTrees_R_0..4 removed; 3D ridges stay lightweight & clean for Three.js/GLB export!)
    h_right = make_ridge_arc("DistantHill_FarRight", -8.0, 50.0, 25.5, 58.0, max_h=9.4, peak_th_deg=26.0, sigma_deg=17.0)

    # 2. Subtle forested green ridge peeking gently behind the far-left rooftop (01.jpg!)
    h_left = make_ridge_arc("DistantHill_FarLeft", 122.0, 195.0, 36.0, 72.0, max_h=10.8, peak_th_deg=155.0, sigma_deg=20.0)

    # 3. Verdant forested hillside behind the opposite conservatory arc (matches 04.jpg, 06.png, 07.png!)
    h_opp = make_ridge_arc("DistantHill_OppositeValley", 190.0, 355.0, 34.0, 82.0, max_h=15.5, peak_th_deg=255.0, sigma_deg=55.0)

    # 4. RENDER-ONLY Static Painted Shinkai Mountain Panorama Backdrop (excluded from GLB export!)
    #    Wraps seamlessly across the open valley gap & opposite glass conservatory (theta = 186° -> 412° = 52°),
    #    leaving the center sky behind the hero door & resort wings (52°..186°) 100% open to procedural sky & clouds!
    backdrop_mat = mats.get("mountain_backdrop")
    if backdrop_mat is not None:
        # Hide 3D procedural hills from Blender Cycles renders (export_glb.py re-enables them for Three.js!)
        for h_obj in (h_right, h_left, h_opp):
            h_obj.hide_render = True
            h_obj.visible_camera = False
            h_obj.visible_glossy = False
            h_obj.visible_shadow = False

        bd_mesh = bpy.data.meshes.new("MountainBackdrop_RenderOnly_Mesh")
        bm_bd = bmesh.new()
        uv_layer = bm_bd.loops.layers.uv.verify()

        th_start = 184.0
        th_end = 412.0   # 412° == 52° (tucks smoothly behind right cream wing corner!)
        n_seg = 96
        r_bd = 38.0
        z_bot = -1.2
        u_repeats = 1.6  # crisp natural tree scale wrapping smoothly across 228°!

        bot_v, top_v = [], []
        for i in range(n_seg + 1):
            frac = i / n_seg
            th = th_start + (th_end - th_start) * frac
            # Gently taper mountain backdrop height down over the last 14° at both ends behind the buildings,
            # rising taller behind the 2-story opposite resort wings (195°..355°, 'the mountain behind' in details-07.png!)
            end_fade = min(1.0, min(th - th_start, th_end - th) / 14.0)
            opp_boost = 4.2 if (195.0 <= th <= 360.0) else 0.0
            z_top = 4.6 + (11.4 + opp_boost) * (0.25 + 0.75 * end_fade)
            bot_v.append(bm_bd.verts.new(rot_pt(r_bd, th, z_bot)))
            top_v.append(bm_bd.verts.new(rot_pt(r_bd, th, z_top)))

        for i in range(n_seg):
            u0 = (i / n_seg) * u_repeats
            u1 = ((i + 1) / n_seg) * u_repeats
            # Inward-facing quad toward rotunda center
            f = bm_bd.faces.new((bot_v[i], bot_v[i + 1], top_v[i + 1], top_v[i]))
            f.loops[0][uv_layer].uv = (u0, 0.0)
            f.loops[1][uv_layer].uv = (u1, 0.0)
            f.loops[2][uv_layer].uv = (u1, 1.0)
            f.loops[3][uv_layer].uv = (u0, 1.0)

        bmesh.ops.recalc_face_normals(bm_bd, faces=bm_bd.faces)
        bm_bd.to_mesh(bd_mesh)
        bm_bd.free()

        bd_obj = bpy.data.objects.new("MountainBackdrop_RenderOnly", bd_mesh)
        for poly in bd_obj.data.polygons:
            poly.use_smooth = True
        link_obj(bd_obj, col)
        assign_mat(bd_obj, backdrop_mat)
        # Render-only backdrop: visible directly, through glass & in water reflections, never casts shadows!
        bd_obj.visible_shadow = False
        bd_obj.visible_diffuse = False
        bd_obj.visible_camera = True
        bd_obj.visible_glossy = True
        bd_obj.visible_transmission = True

    return col


def build_shinkai_3d_clouds(mats):
    return None
