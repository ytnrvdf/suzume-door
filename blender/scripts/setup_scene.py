import bpy
import math
from mathutils import Vector

from geometry_door import get_or_create_collection, link_obj, assign_mat
from geometry_environment import rot_pt
from materials import new_mat, add_node, set_color_ramp


def point_object_at(obj, target_pt):
    direction = Vector(target_pt) - obj.location
    rot_quat = direction.to_track_quat("-Z", "Y")
    obj.rotation_euler = rot_quat.to_euler()


def build_cloud_shadow_gobo(col):
    """Soft-feathered overhead cloud-shadow caster (visible ONLY to shadow rays!)
    shading the Left Resort Building (Y=18.4, X=-26..-2) in rich cool Shinkai blue shadow
    while leaving the Hero Door (0,0) and Right Resort Building (+2.6..+16.4) bathed in golden sun!"""
    mat = new_mat("Mat_CloudShadowGobo")
    nt = mat.node_tree
    links = nt.links

    out = add_node(nt, "ShaderNodeOutputMaterial", (600, 0))
    transp = add_node(nt, "ShaderNodeBsdfTransparent", (120, 120))
    diff = add_node(nt, "ShaderNodeBsdfDiffuse", (120, -100))
    diff.inputs["Color"].default_value = (0.0, 0.0, 0.0, 1.0)

    tc = add_node(nt, "ShaderNodeTexCoord", (-650, 0))
    sep = add_node(nt, "ShaderNodeSeparateXYZ", (-440, 60))
    links.new(tc.outputs["UV"], sep.inputs["Vector"])

    noise = add_node(nt, "ShaderNodeTexNoise", (-440, -140))
    noise.inputs["Scale"].default_value = 3.2
    noise.inputs["Detail"].default_value = 5.0
    links.new(tc.outputs["UV"], noise.inputs["Vector"])

    mul_n = add_node(nt, "ShaderNodeMath", (-240, -120))
    mul_n.operation = "MULTIPLY"
    mul_n.inputs[1].default_value = 0.12
    links.new(noise.outputs["Fac"], mul_n.inputs[0])

    add_u = add_node(nt, "ShaderNodeMath", (-60, 40))
    add_u.operation = "ADD"
    links.new(sep.outputs["X"], add_u.inputs[0])
    links.new(mul_n.outputs["Value"], add_u.inputs[1])

    # Crisp-yet-soft cloud shadow over left building, fading cleanly into direct sunlight before the right building!
    ramp = add_node(nt, "ShaderNodeValToRGB", (120, 280))
    set_color_ramp(ramp, [
        (0.00, (0.04, 0.04, 0.04, 1.0)),
        (0.76, (0.10, 0.10, 0.10, 1.0)),
        (0.96, (1.00, 1.00, 1.00, 1.0)),
    ])
    links.new(add_u.outputs["Value"], ramp.inputs["Fac"])

    mix = add_node(nt, "ShaderNodeMixShader", (380, 40))
    links.new(ramp.outputs["Color"], mix.inputs["Fac"])
    links.new(diff.outputs["BSDF"], mix.inputs[1])
    links.new(transp.outputs["BSDF"], mix.inputs[2])
    links.new(mix.outputs["Shader"], out.inputs["Surface"])

    bpy.ops.mesh.primitive_plane_add(size=1.0, location=(-26.5, 0.5, 22.0))
    gobo = bpy.context.active_object
    gobo.name = "CloudShadow_LeftWingGobo"
    gobo.scale = (23.0, 21.0, 1.0)
    link_obj(gobo, col)
    assign_mat(gobo, mat)

    gobo.visible_camera = False
    gobo.visible_diffuse = False
    gobo.visible_glossy = False
    gobo.visible_transmission = False
    gobo.visible_volume_scatter = False
    gobo.visible_shadow = True
    return gobo


def setup_lighting_and_cameras(scene):
    col = get_or_create_collection("07_Lighting_And_Cameras")
    # Put daytime sun + cloud gobo inside a child sub-collection so EverAfter_View can exclude daytime sunlight cleanly!
    sun_col = bpy.data.collections.get("Daytime_Sun_Lights")
    if sun_col is None:
        sun_col = bpy.data.collections.new("Daytime_Sun_Lights")
        col.children.link(sun_col)

    # 1. Strong Golden Japanese Summer Sunlight from Upper-Left-Front!
    sun_data = bpy.data.lights.new(name="Sun_SummerKey", type="SUN")
    sun_data.energy = 8.4
    sun_data.color = (1.0, 0.945, 0.81)  # warm summer sunlight contrasting with rich blue shadows!
    sun_data.angle = math.radians(0.95)
    sun_obj = bpy.data.objects.new(name="Sun_SummerKey", object_data=sun_data)
    sun_obj.location = (-12.0, -10.0, 18.0)
    sun_dir = Vector((0.52, 0.44, -0.73)).normalized()
    sun_obj.rotation_euler = sun_dir.to_track_quat("-Z", "Y").to_euler()
    link_obj(sun_obj, sun_col)

    # 2. Invisible Overhead Cloud-Shadow Gobo for the Left Building
    build_cloud_shadow_gobo(sun_col)

    # 3. Eight Cameras covering ALL courtyard reference angles + 09-inside.png curved gallery & exterior backside!
    # Cam_Interior_Hall stands near the outer wall at theta=63° looking counter-clockwise toward theta=85°:
    # Left = sunlit multi-pane window + dark foreground vent + dark dado + thick column + grand arched mahogany doors;
    # Upper-Right = double jagged collapsed concrete ceiling holes with bent rebar opening to blue sky (exact 09-inside.png!)
    p_in_cam = rot_pt(23.1, 63.0, 1.58)
    p_in_tgt = rot_pt(20.6, 83.5, 2.05)
    # Frame the curved rear rotunda facade squarely (chipped breach, rear windows, boiler pipes, stack & stairs — ZERO empty flat land horizon!)
    p_bk_cam = rot_pt(34.2, 66.0, 2.85)
    p_bk_tgt = rot_pt(24.2, 74.5, 2.45)

    cam_specs = [
        # Wide 16:9 hero shot matching 05.jpg: full curved rotunda, soaring dome ribs, door+reflection & far-right hills!
        ("Cam_Hero_Wide",     (0.0, -9.5, 1.32),   (0.0, 6.0, 2.38),  22.5, 0.045, True),
        # Square 1:1 poster matching 02.png
        ("Cam_Poster_Square", (0.0, -8.4, 1.32),   (0.0, 6.0, 2.05),  29.0, 0.02, False),
        # Detailed front close-up matching 02-door-closeup.png (frames ENTIRE door, keyhole, chipped frame, paint & rubble!)
        ("Cam_Door_Closeup",   (0.0, -5.25, 1.24),  (0.0, 1.0, 1.20),  37.0, 0.0, False),
        # Eye-level front view right in front of the door when swung ~3/4 open (-78 deg) into Ever-After!
        ("Cam_Door_FrontOpen", (-0.42, -4.65, 1.24), (0.04, 0.55, 1.18), 33.0, 0.0, False),
        # Elevated 3/4 view matching 03.jpg (showcases crystal-clear water over submerged flagstones & brick L-ruin!)
        ("Cam_Overhead_3Q",   (-2.4, -3.9, 3.65),  (0.05, 0.25, 0.82), 35.0, 0.0, False),
        # Side profile matching 04.jpg
        ("Cam_Side_Profile",  (-7.2, -0.35, 1.22), (0.0, 0.45, 1.28), 36.0, 0.0, False),
        # Wide sweeping circular rotunda & hemispherical dome view matching 06.png & 07.png!
        ("Cam_Rotunda_Wide",  (-13.6, -5.6, 2.25), (3.0, 5.5, 4.30),  21.5, 0.04, False),
        # Inside the hollow ruined resort corridor (inspired by 09-inside.png: collapsed ceiling, rebar, mold, glass & vines!)
        ("Cam_Interior_Hall",     tuple(p_in_cam),     tuple(p_in_tgt),     24.0, 0.02, False),
        # Outside behind the circular rotunda (cracked exterior wall breaches, boiler pipes, rusted stairs, rubble & AC units!)
        ("Cam_Exterior_Back",     tuple(p_bk_cam),     tuple(p_bk_tgt),     30.0, 0.02, False),
        # Behind the hero door — horizontal eye-level looking back across the flooded courtyard & opposite glass conservatory!
        ("Cam_Behind_Horizontal", (0.0, 7.6, 1.32),    (0.0, -4.0, 1.55),   24.0, 0.03, False),
        # Behind the hero door — ~45-degree elevated 3/4 angle showcasing back of door, brick corner & submerged foundation!
        ("Cam_Behind_45",         (2.4, 5.6, 5.85),    (0.65, 0.45, 0.72),  30.0, 0.0,  False),
    ]
    cams = {}
    for cname, cloc, ctgt, lens, shift_y, active in cam_specs:
        cdata = bpy.data.cameras.new(cname + "_Data")
        cdata.lens = lens
        cdata.sensor_width = 36.0
        cdata.shift_y = shift_y
        cdata.clip_start = 0.05
        cdata.clip_end = 600.0
        cobj = bpy.data.objects.new(cname, cdata)
        cobj.location = Vector(cloc)
        point_object_at(cobj, ctgt)
        link_obj(cobj, col)
        cams[cname] = cobj
        if active:
            scene.camera = cobj

    # 4. Cinematic 5-Shot Animated Camera Reel (Frames 1..480 @ 24 fps = 20s, stored in .blend!)
    setup_cinematic_reel(scene, col)

    return cams


def setup_cinematic_reel(scene, col):
    """Creates a multi-scene cinematic walkthrough film stored directly inside suzume_door_scene.blend
    using Timeline Camera Markers + animated door rig (1..2880 = original 2-min reel, 2881..3408 = bonus scenes):
      Scene 1 (   1.. 480, 20s): Eye-level waterfront stroll across the flooded courtyard
      Scene 2 ( 481.. 936, 19s): Slow human-pace walkthrough inside the ruined moldy interior corridor
      Scene 3 ( 937..1320, 16s): Courtyard walk behind the closed door showcasing the 2-story rear buildings
      Scene 4 (1321..2112, 33s): Cut in front of the door -> approach -> knob turns & door creaks open by itself -> step close & look around inside 3D Ever-After!
      Scene 5 (2113..2472, 15s): Tight elevated front-hemisphere orbit above the open Ever-After door
      Scene 6 (2473..2880, 17s): Tight mid-height circular rotunda orbit (door closed) settling on iconic finale
      Scene 7 (2881..3168, 12s): Walk through ruined sunlit interior corridor, out the half-open mahogany double doors & toward the lone white door!
      Scene 8 (3169..3408, 10s): Cinematic rack-focus through the broken arched window from foreground dirty glass/mullions to the lone white door!
      Scene 9 (3409..3540, 5.5s): Fast dynamic anime swoop from high 45° top-left down to waterline below the closed door, easing smoothly into an upward tilt toward the shining sun & dome!
      Scene 10 (3541..3612, 3.0s): Cinematic climb up the sunlit rear service staircase (avoiding empty left side), stepping onto the 1-story roof to sweep across the flooded rotunda and lock focus onto the lone white door in the middle!"""
    scene.frame_start = 1
    scene.frame_end = 3612
    scene.frame_current = 1
    scene.render.fps = 24

    def make_path_cam(name, waypoints, shift_y=0.02, walk_bob_amp=0.0, walk_bob_freq=1.65, bob_end_frame=None):
        """Creates a smooth multi-waypoint camera bound to a Timeline Camera Marker at waypoints[0][0].
        waypoints: list of (frame, (lx, ly, lz), (tx, ty, tz), lens_mm)."""
        f0 = waypoints[0][0]
        cdata = bpy.data.cameras.new(name + "_Data")
        cdata.lens = waypoints[0][3]
        cdata.sensor_width = 36.0
        cdata.shift_y = shift_y
        cdata.clip_start = 0.05
        cdata.clip_end = 600.0
        cobj = bpy.data.objects.new(name, cdata)
        link_obj(cobj, col)

        tgt = bpy.data.objects.new(name + "_Target", None)
        tgt.empty_display_type = "PLAIN_AXES"
        tgt.empty_display_size = 0.2
        link_obj(tgt, col)

        trk = cobj.constraints.new(type="TRACK_TO")
        trk.target = tgt
        trk.track_axis = "TRACK_NEGATIVE_Z"
        trk.up_axis = "UP_Y"

        for fr, loc, look, lens_mm in waypoints:
            cobj.location = Vector(loc)
            cobj.keyframe_insert(data_path="location", frame=fr)
            tgt.location = Vector(look)
            tgt.keyframe_insert(data_path="location", frame=fr)
            cdata.lens = lens_mm
            cdata.keyframe_insert(data_path="lens", frame=fr)

        # Optional subtle organic walking head-bob on Z (sampled smoothly every 12 frames while walking!)
        if walk_bob_amp > 0.0:
            f_start = waypoints[0][0]
            f_stop = bob_end_frame if bob_end_frame is not None else waypoints[-1][0]
            # Insert intermediate Z bob offsets along piecewise-linear interpolated waypoint Z
            for fr in range(f_start + 12, f_stop, 12):
                # Find enclosing waypoint segment
                z_base = waypoints[0][2] if False else waypoints[0][1][2]
                for wi in range(len(waypoints) - 1):
                    fa, la = waypoints[wi][0], waypoints[wi][1]
                    fb, lb = waypoints[wi + 1][0], waypoints[wi + 1][1]
                    if fa <= fr <= fb:
                        u = (fr - fa) / max(1, fb - fa)
                        z_base = la[2] + (lb[2] - la[2]) * u
                        break
                t_sec = (fr - f_start) / 24.0
                # Gentle fade-out over the last 1.5s before stopping so pause feels natural
                fade = min(1.0, max(0.0, (f_stop - fr) / 36.0)) * min(1.0, (fr - f_start) / 24.0)
                cobj.location.z = z_base + math.sin(t_sec * math.tau * walk_bob_freq) * walk_bob_amp * fade
                cobj.keyframe_insert(data_path="location", index=2, frame=fr)

        m = scene.timeline_markers.new(name, frame=f0)
        m.camera = cobj
        return cobj

    # -------------------------------------------------------------------------
    # SCENE 1 (1..480, 20s): Eye-level Waterfront Stroll Across the Flooded Rotunda
    # -------------------------------------------------------------------------
    make_path_cam(
        "Cam_Cine_01_CourtyardWalk",
        [
            (1,   (-9.6, -5.8, 1.48), (-1.5,  6.5, 2.55), 24.0),
            (160, (-7.2, -7.8, 1.48), ( 0.8,  5.5, 2.35), 25.0),
            (320, (-3.6, -8.8, 1.46), ( 1.8,  3.8, 1.95), 26.5),
            (480, ( 1.2, -8.5, 1.45), ( 0.2,  1.2, 1.55), 28.0),
        ],
        shift_y=0.035, walk_bob_amp=0.018, walk_bob_freq=1.55,
    )

    # -------------------------------------------------------------------------
    # SCENE 2 (481..936, 19s): Slow Walkthrough Inside the Ruined Moldy Corridor
    # -------------------------------------------------------------------------
    p2_0, t2_0 = rot_pt(22.9, 57.5, 1.58), rot_pt(21.2, 74.0, 1.95)
    p2_1, t2_1 = rot_pt(22.4, 65.5, 1.58), rot_pt(21.6, 80.5, 2.85)  # glance up toward collapsed rebar sky crater!
    p2_2, t2_2 = rot_pt(21.8, 74.5, 1.58), rot_pt(21.0, 91.5, 2.15)  # glide past sunlit window & fallen steel
    p2_3, t2_3 = rot_pt(21.6, 83.5, 1.56), rot_pt(21.5, 102.0, 1.75) # approach far arched corridor door
    make_path_cam(
        "Cam_Cine_02_InteriorWalk",
        [
            (481, tuple(p2_0), tuple(t2_0), 24.0),
            (635, tuple(p2_1), tuple(t2_1), 24.0),
            (790, tuple(p2_2), tuple(t2_2), 25.5),
            (936, tuple(p2_3), tuple(t2_3), 27.0),
        ],
        shift_y=0.02, walk_bob_amp=0.016, walk_bob_freq=1.45,
    )

    # -------------------------------------------------------------------------
    # SCENE 3 (937..1320, 16s): Stroll Behind the Closed Door (Showcasing Behind 2-Story Wings!)
    # -------------------------------------------------------------------------
    make_path_cam(
        "Cam_Cine_03_BehindWalk",
        [
            (937,  ( 4.8, 8.2, 1.48), (-1.2, -3.5, 1.85), 24.0),
            (1065, ( 1.5, 7.6, 1.46), (-0.4, -4.5, 2.05), 24.5),
            (1195, (-1.8, 6.8, 1.44), ( 0.2, -5.0, 1.75), 25.5),
            (1320, (-4.2, 5.2, 1.42), ( 0.4, -1.5, 1.38), 27.0),
        ],
        shift_y=0.03, walk_bob_amp=0.016, walk_bob_freq=1.50,
    )

    # -------------------------------------------------------------------------
    # SCENE 4 (1321..2112, 33s): Cut in Front of Door -> Walk Up -> Door Opens By Itself -> Peek & Look Around Inside Ever-After!
    # -------------------------------------------------------------------------
    make_path_cam(
        "Cam_Cine_04_FrontApproachAndPeek",
        [
            # Walk steadily straight toward the lone white door across the flooded stones
            (1321, ( 0.00, -7.20, 1.44), ( 0.00,  0.20, 1.25), 31.0),
            (1495, (-0.14, -3.35, 1.34), (-0.06,  0.15, 1.18), 32.0),
            # Pause in awe as brass doorknob turns & door slowly creaks slightly open by itself!
            (1640, (-0.18, -2.95, 1.30), (-0.08,  0.40, 1.16), 33.0),
            # Step cautiously closer right up to the glowing threshold as the door opens ~3/4 wide
            (1820, (-0.14, -1.48, 1.26), (-0.05,  6.50, 1.22), 30.0),
            # Look around inside the 3D Ever-After world (left meadow -> up to twinkling stars -> right open door & horizon -> center!)
            (1900, (-0.12, -1.42, 1.26), (-2.10, 10.00, 1.05), 29.0),
            (1985, (-0.15, -1.38, 1.28), (-0.35, 11.50, 3.35), 28.5),
            (2055, (-0.20, -1.42, 1.27), ( 1.45,  9.50, 1.55), 29.5),
            (2112, (-0.18, -1.52, 1.26), ( 0.00, 10.00, 1.42), 30.0),
        ],
        shift_y=0.0, walk_bob_amp=0.015, walk_bob_freq=1.55, bob_end_frame=1815,
    )

    # -------------------------------------------------------------------------
    # SCENE 5 (2113..2472, 15s): Tight Elevated Front-Hemisphere Orbit Above the Open Door
    # (Stays strictly on front side Y < 0 & low-mid Z <= 4.35m so portal & backdrop tricks stay 100% hidden!)
    # -------------------------------------------------------------------------
    s5_pts = []
    for k, fr in enumerate((2113, 2203, 2293, 2383, 2472)):
        u = k / 4.0
        ang_deg = -132.0 + u * 58.0  # -132° -> -74° (always looking cleanly through front of open door!)
        rad = 4.25 + 0.45 * math.sin(u * math.pi)
        lz = 3.05 + u * 1.25
        lx = math.cos(math.radians(ang_deg)) * rad
        ly = math.sin(math.radians(ang_deg)) * rad
        s5_pts.append((fr, (lx, ly, lz), (0.04, 0.45, 0.96), 34.0 - u * 2.0))
    make_path_cam("Cam_Cine_05_OverheadDoorOrbit", s5_pts, shift_y=0.0)

    # -------------------------------------------------------------------------
    # SCENE 6 (2473..2880, 17s): Tight Elevated Rotunda Orbit (Door Closed) -> Iconic Finale
    # (Strictly inside R <= 8.6m & Z <= 5.0m so camera NEVER rises above roofs or sees outside tricks!)
    # -------------------------------------------------------------------------
    s6_pts = []
    for k, fr in enumerate((2473, 2555, 2637, 2719, 2800, 2880)):
        u = k / 5.0
        ang_deg = 22.0 - u * 112.0  # +22° (right courtyard) sweeping smoothly around front to -90° (hero center!)
        rad = 7.4 + u * 1.4         # 7.4m -> 8.8m (always safely inside R_DOME = 15.8m)
        lz = 4.65 * (1.0 - u) + 1.55 * u + 0.55 * math.sin(u * math.pi)
        lx = math.cos(math.radians(ang_deg)) * rad
        ly = math.sin(math.radians(ang_deg)) * rad
        tz = 1.65 + u * 0.65
        s6_pts.append((fr, (lx, ly, lz), (0.0, 2.5 + u * 3.0, tz), 24.5 - u * 1.5))
    make_path_cam("Cam_Cine_06_RotundaOrbitFinale", s6_pts, shift_y=0.04)

    # -------------------------------------------------------------------------
    # SCENE 7 (2881..3168, 12s): Walk Through Ruined Interior -> Out Half-Open Mahogany Doors -> Toward Hero Door!
    # -------------------------------------------------------------------------
    p7_0, t7_0 = rot_pt(22.0, 68.5, 1.54), rot_pt(18.6, 76.6, 1.48)  # inside ruined sunlit corridor approaching arch
    p7_1, t7_1 = rot_pt(20.0, 75.8, 1.52), (0.2, 1.2, 1.32)          # turning straight toward open mahogany double doors
    p7_2, t7_2 = rot_pt(17.5, 76.0, 1.48), (0.0, 0.2, 1.28)          # stepping cleanly THROUGH the open doorway (clear of 78.75° dome rib!)
    p7_3, t7_3 = rot_pt(11.6, 71.2, 1.44), (0.0, 0.0, 1.25)          # walking out across flooded flagstones with wide courtyard reveal
    p7_4, t7_4 = (2.6, 5.4, 1.42),         (0.0, 0.0, 1.24)          # approaching the lone white door in the sunlit water
    make_path_cam(
        "Cam_Cine_07_InteriorOutToDoor",
        [
            (2881, tuple(p7_0), tuple(t7_0), 25.0),
            (2960, tuple(p7_1), tuple(t7_1), 25.5),
            (3018, tuple(p7_2), tuple(t7_2), 26.0),
            (3092, tuple(p7_3), tuple(t7_3), 27.5),
            (3168, tuple(p7_4), tuple(t7_4), 30.0),
        ],
        shift_y=0.02, walk_bob_amp=0.016, walk_bob_freq=1.55,
    )

    # -------------------------------------------------------------------------
    # SCENE 8 (3169..3408, 10s): Cinematic Rack-Focus From Broken Arched Window -> Hero White Door!
    # Positioned ~2.3m behind CenterRotunda_ArchWindow (theta=89.5°, R=19.45m) so the full weathered
    # arched window surround, mullions & broken glass frame the lone white door cleanly WITHOUT a
    # center mullion bisecting the door, pulling focus smoothly from 2.35m -> 22.9m (f/1.4)!
    # -------------------------------------------------------------------------
    p8_0 = rot_pt(21.80, 88.2, 1.72)
    p8_1 = rot_pt(21.72, 88.6, 1.68)
    p8_2 = rot_pt(21.64, 89.0, 1.64)
    cam8 = make_path_cam(
        "Cam_Cine_08_WindowRackFocus",
        [
            (3169, tuple(p8_0), (0.0, 0.0, 1.26), 38.0),
            (3288, tuple(p8_1), (0.0, 0.0, 1.24), 41.0),
            (3408, tuple(p8_2), (0.0, 0.0, 1.22), 44.0),
        ],
        shift_y=0.0,
    )
    cam8.data.dof.use_dof = True
    cam8.data.dof.aperture_fstop = 1.4
    cam8.data.dof.aperture_blades = 7
    for fr_f, dist_m in (
        (3169, 2.35),   # crisp focus on foreground arched window surround, mullions & dirty/broken glass!
        (3235, 2.30),   # hold 2.75s on weathered window while gently drifting
        (3336, 22.88),  # 4.2s silky cinematic rack-focus pull out to the lone white door!
        (3408, 22.80),  # hold 3.0s razor-sharp on the lone white door framed in soft window bokeh
    ):
        cam8.data.dof.focus_distance = dist_m
        cam8.data.dof.keyframe_insert(data_path="focus_distance", frame=fr_f)

    # -------------------------------------------------------------------------
    # SCENE 9 (3409..3540, 5.5s): Fast Dynamic Swoop Orbit -> Low Below Door -> Smooth Slow Tilt Up to Shining Sun & Dome!
    # Shared between Cycles and EEVEE! Starts high ~45° top-left of the closed door, swoops fast down
    # around the front-right to waterline level below the door, then eases smoothly into a dramatic
    # low-angle upward gaze past the white door & rusted dome ribs straight into the shining golden sun!
    # -------------------------------------------------------------------------
    make_path_cam(
        "Cam_Cine_09_FastSwoopToSun",
        [
            (3409, (-3.65, -3.40, 4.15), ( 0.00,  0.00, 1.08), 28.0),  # high ~45° top-left
            (3440, ( 2.05, -3.35, 1.85), ( 0.00,  0.00, 1.15), 25.5),  # fast swoop across front-right
            (3472, ( 3.45,  1.65, 0.36), (-0.35, -0.25, 1.35), 23.0),  # diving low to waterline around right side
            (3504, ( 2.65,  2.85, 0.24), (-1.45, -1.20, 2.55), 21.5),  # low & slightly farther back: full door, ivy leaves & dome!
            (3540, ( 2.40,  2.65, 0.22), (-1.85, -1.55, 2.95), 21.0),  # smooth slow ease-out: golden sun diffraction crowning the door & leaves!
        ],
        shift_y=0.0,
    )

    # -------------------------------------------------------------------------
    # SCENE 10 (3541..3612, 3.0s = 72 frames @ 24fps): Cinematic Rear Service Stair Climb -> Rooftop Reveal -> Lock on Hero Door!
    # Starts at the foot of BackStairs_RightSunlit looking up the stairs & rear wall (never looking left into empty yard),
    # glides rapidly up to the 1st-story flat roof deck, sweeps across the flooded circular rotunda, and focuses on the lone white door!
    # -------------------------------------------------------------------------
    p10_0, t10_0 = rot_pt(25.84, 90.2, 1.55), rot_pt(25.20, 77.0, 4.40)  # bottom of rear stairs looking up & slightly right at wall/landing
    p10_1, t10_1 = rot_pt(25.84, 83.2, 3.78), rot_pt(24.55, 74.8, 5.25)  # gliding cleanly up the rusted stairs toward landing & boiler stack
    p10_2, t10_2 = rot_pt(24.30, 76.5, 6.08), rot_pt(10.50, 108.0, 3.30) # stepping onto roof bridge: wide sweep right-to-center over rotunda
    p10_3, t10_3 = rot_pt(20.60, 76.5, 6.38), (2.20, 2.40, 1.85)         # sweeping across shimmering flooded courtyard (clear of 5.68m parapet!)
    p10_4, t10_4 = rot_pt(19.35, 76.5, 6.38), (0.00, 0.00, 1.25)         # locking cleanly onto the lone white hero door in the middle!
    make_path_cam(
        "Cam_Cine_10_RearStairClimb",
        [
            (3541, tuple(p10_0), tuple(t10_0), 26.0),
            (3563, tuple(p10_1), tuple(t10_1), 25.0),
            (3581, tuple(p10_2), tuple(t10_2), 24.5),
            (3597, tuple(p10_3), tuple(t10_3), 27.5),
            (3612, tuple(p10_4), tuple(t10_4), 34.0),
        ],
        shift_y=0.0,
    )

    # -------------------------------------------------------------------------
    # ANIMATED HERO DOOR RIG (Brass Knob Self-Turn + Mysterious Creak Open -> Wide Open -> Closed!)
    # -------------------------------------------------------------------------
    knob_piv = bpy.data.objects.get("DoorHandle_Pivot")
    if knob_piv is not None:
        for fr, deg in (
            (1,    0.0),
            (1515, 0.0),
            (1542, -38.0),  # brass knob turns slowly by itself!
            (1568, -32.0),
            (1590, 0.0),    # clicks back gently as latch releases
            (2880, 0.0),
            (3612, 0.0),
        ):
            knob_piv.rotation_euler.y = math.radians(deg)
            knob_piv.keyframe_insert(data_path="rotation_euler", index=1, frame=fr)
        knob_piv.rotation_euler.y = 0.0

    hinge_piv = bpy.data.objects.get("Door_HingePivot")
    if hinge_piv is not None:
        for fr, deg in (
            (1,    0.0),
            (1545, 0.0),    # closed during Scenes 1, 2, 3 and front walk-up
            (1640, -24.0),  # creaks slightly open by itself!
            (1690, -28.0),  # brief mysterious pause as starlight spills out
            (1805, -74.0),  # swings gently ~3/4 open as camera steps up to peek inside!
            (2472, -74.0),  # stays open through Scene 4 look-around & Scene 5 front overhead orbit
            (2473, 0.0),    # snaps cleanly closed on the cut to Scene 6 rotunda orbit
            (2880, 0.0),
            (3612, 0.0),
        ):
            hinge_piv.rotation_euler.z = math.radians(deg)
            hinge_piv.keyframe_insert(data_path="rotation_euler", index=2, frame=fr)
        hinge_piv.rotation_euler.z = 0.0


def enable_cycles_gpu(scene):
    """Enables the fastest available Cycles GPU backend with automatic CPU fallback."""
    prefs = bpy.context.preferences.addons.get("cycles")
    if not prefs:
        scene.cycles.device = "CPU"
        print("[Render] Cycles addon preferences unavailable; using CPU.", flush=True)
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
            print(f"[Render] Using Cycles GPU ({backend}): {names}", flush=True)
            return

    cprefs.compute_device_type = "NONE"
    scene.cycles.device = "CPU"
    print("[Render] No compatible GPU found; using Cycles CPU.", flush=True)


def setup_render_and_compositor(scene, samples=64, res_x=1280, res_y=720):
    scene.render.engine = "CYCLES"
    enable_cycles_gpu(scene)
    scene.cycles.samples = samples
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.018
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.max_bounces = 8
    scene.cycles.diffuse_bounces = 4
    scene.cycles.glossy_bounces = 4
    scene.cycles.transmission_bounces = 6
    scene.cycles.transparent_max_bounces = 10
    scene.cycles.volume_bounces = 1
    scene.cycles.caustics_reflective = False
    scene.cycles.caustics_refractive = False
    scene.cycles.sample_clamp_indirect = 8.0

    scene.render.resolution_x = res_x
    scene.render.resolution_y = res_y
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"

    # AgX with punchy vibrant contrast!
    scene.view_settings.view_transform = "AgX"
    for look_choice in ("AgX - Punchy", "AgX - Medium High Contrast", "None"):
        try:
            scene.view_settings.look = look_choice
            break
        except TypeError:
            continue
    scene.view_settings.exposure = 0.12
    scene.view_settings.gamma = 1.0

    # Configure Two ViewLayers for the TRUE 3D Ever-After Door Portal:
    # - Main_World: Normal flooded Suzume courtyard + Holdout doorframe aperture (excludes 09_EverAfter_World)
    # - EverAfter_View: Real 3D open white door leaf + 3D Ever-After meadow, violet flowers & starry sky dome!
    main_vl = scene.view_layers[0]
    main_vl.name = "Main_World"
    main_vl.use_pass_mist = True
    has_ever_after = "09_EverAfter_World" in bpy.data.collections
    if has_ever_after:
        for lc in main_vl.layer_collection.children:
            if lc.collection.name == "09_EverAfter_World":
                lc.exclude = True
            elif lc.collection.name == "10_Portal_Mask":
                lc.exclude = False

        ever_vl = scene.view_layers.new("EverAfter_View")
        ever_vl.samples = 24
        keep_ever = {"01_Hero_Door", "07_Lighting_And_Cameras", "09_EverAfter_World"}
        for lc in ever_vl.layer_collection.children:
            lc.exclude = lc.collection.name not in keep_ever
            # Exclude daytime summer Sun_SummerKey so the open door leaf inside Ever-After is lit
            # purely by dreamy Ever-After twilight sky/horizon lights (ZERO harsh daytime doorframe shadow!)
            if lc.collection.name == "07_Lighting_And_Cameras":
                for sub_lc in lc.children:
                    if sub_lc.collection.name == "Daytime_Sun_Lights":
                        sub_lc.exclude = True

    if scene.world:
        scene.world.mist_settings.use_mist = True
        scene.world.mist_settings.start = 11.5    # crystal clear up through the hero door (~9m)
        scene.world.mist_settings.depth = 52.0    # delicate cyan-blue atmospheric depth over the distant resort & hills!
        scene.world.mist_settings.falloff = "QUADRATIC"

    # Blender 5.2 Compositor Node Tree:
    # Main_World (with Mist) + Holdout Alpha-Composite over EverAfter_View -> Fog Glow -> Color Balance -> Vibrance
    ng = bpy.data.node_groups.new("Suzume_Compositor", "CompositorNodeTree")
    scene.compositing_node_group = ng
    ng.interface.new_socket(name="Image", in_out="OUTPUT", socket_type="NodeSocketColor")

    rl = ng.nodes.new("CompositorNodeRLayers")
    rl.location = (-1040, 80)
    rl.scene = scene
    rl.layer = main_vl.name

    # Subtle cyan-white aerial haze on distant buildings (leaves sky, foreground & Holdout portal hole 100% crisp!)
    mist_range = ng.nodes.new("ShaderNodeMapRange")
    mist_range.location = (-780, -260)
    mist_range.inputs["From Min"].default_value = 0.0
    mist_range.inputs["From Max"].default_value = 0.65
    mist_range.inputs["To Min"].default_value = 0.0
    mist_range.inputs["To Max"].default_value = 0.16

    sky_cut = ng.nodes.new("ShaderNodeMath")
    sky_cut.location = (-780, -480)
    sky_cut.operation = "LESS_THAN"
    sky_cut.inputs[1].default_value = 0.92

    mist_fac0 = ng.nodes.new("ShaderNodeMath")
    mist_fac0.location = (-580, -320)
    mist_fac0.operation = "MULTIPLY"

    # Multiply Mist by Main_World Alpha so transparent Holdout portal pixels stay strictly (0,0,0,0) before composite!
    mist_fac = ng.nodes.new("ShaderNodeMath")
    mist_fac.location = (-400, -320)
    mist_fac.operation = "MULTIPLY"

    mist_mix = ng.nodes.new("ShaderNodeMix")
    mist_mix.data_type = "RGBA"
    mist_mix.location = (-560, 80)
    mist_mix.inputs["B"].default_value = (0.58, 0.86, 1.0, 1.0)

    # Dreamy Shinkai Fog Glow around sunlit white door, pulsating Ever-After stars, clouds & water glints
    glare = ng.nodes.new("CompositorNodeGlare")
    glare.location = (-60, 40)
    for gtype in ("Fog Glow", "Bloom", "Streaks"):
        try:
            glare.inputs["Type"].default_value = gtype
            break
        except TypeError:
            continue
    for qual in ("High", "Medium"):
        try:
            glare.inputs["Quality"].default_value = qual
            break
        except TypeError:
            continue
    if "Threshold" in glare.inputs:
        glare.inputs["Threshold"].default_value = 0.72
    if "Strength" in glare.inputs:
        glare.inputs["Strength"].default_value = 0.48
    if "Size" in glare.inputs:
        glare.inputs["Size"].default_value = 0.80
    if "Tint" in glare.inputs:
        glare.inputs["Tint"].default_value = (0.86, 0.96, 1.0, 1.0)

    # Subtle Shinkai Color Balance: rich cool azure shadows + luminous warm sunlit highlights
    cb = ng.nodes.new("CompositorNodeColorBalance")
    cb.location = (220, 40)
    if "Factor" in cb.inputs:
        cb.inputs["Factor"].default_value = 0.42
    for inp in cb.inputs:
        if inp.name == "Lift" and inp.type == "RGBA":
            inp.default_value = (0.94, 0.99, 1.05, 1.0)
        elif inp.name == "Gamma" and inp.type == "RGBA":
            inp.default_value = (0.99, 1.01, 1.03, 1.0)
        elif inp.name == "Gain" and inp.type == "RGBA":
            inp.default_value = (1.04, 1.02, 0.98, 1.0)

    hsv = ng.nodes.new("CompositorNodeHueSat")
    hsv.location = (480, 40)
    if "Saturation" in hsv.inputs:
        hsv.inputs["Saturation"].default_value = 1.13

    out = ng.nodes.new("NodeGroupOutput")
    out.location = (740, 40)

    if "Mist" in rl.outputs:
        ng.links.new(rl.outputs["Mist"], mist_range.inputs["Value"])
        ng.links.new(rl.outputs["Mist"], sky_cut.inputs[0])
        ng.links.new(mist_range.outputs["Result"], mist_fac0.inputs[0])
        ng.links.new(sky_cut.outputs["Value"], mist_fac0.inputs[1])
        ng.links.new(mist_fac0.outputs["Value"], mist_fac.inputs[0])
        ng.links.new(rl.outputs["Alpha"], mist_fac.inputs[1])
        ng.links.new(mist_fac.outputs["Value"], mist_mix.inputs["Factor"])
        ng.links.new(rl.outputs["Image"], mist_mix.inputs["A"])
        main_img_sock = mist_mix.outputs["Result"]
    else:
        main_img_sock = rl.outputs["Image"]

    if has_ever_after:
        # Native Blender 5.2 AlphaOver: places premultiplied Main_World (Holdout alpha=0 inside doorway)
        # cleanly OVER EverAfter_View (real 3D open white door leaf + 3D meadow + starry sky dome!) with Alpha=1.0!
        rl_ever = ng.nodes.new("CompositorNodeRLayers")
        rl_ever.location = (-1040, 420)
        rl_ever.scene = scene
        rl_ever.layer = "EverAfter_View"

        alpha_over = ng.nodes.new("CompositorNodeAlphaOver")
        alpha_over.location = (-280, 140)
        alpha_over.inputs["Factor"].default_value = 1.0
        ng.links.new(rl_ever.outputs["Image"], alpha_over.inputs["Background"])
        ng.links.new(main_img_sock, alpha_over.inputs["Foreground"])
        ng.links.new(alpha_over.outputs["Image"], glare.inputs["Image"])
    else:
        ng.links.new(main_img_sock, glare.inputs["Image"])

    ng.links.new(glare.outputs["Image"], cb.inputs["Image"])
    ng.links.new(cb.outputs["Image"], hsv.inputs["Image"])
    ng.links.new(hsv.outputs["Image"], out.inputs["Image"])
