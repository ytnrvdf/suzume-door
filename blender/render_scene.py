"""Cross-platform Blender CLI script for rendering stills and animations (local, GPU workstation, or Google Colab).

Auto-enables GPU rendering (OPTIX / CUDA / HIP / METAL) when available and falls back to CPU.

Examples (local):
  # Render all still cameras
  blender -b blender/suzume_door_scene.blend --python blender/render_scene.py -- --mode stills --samples 64 --out renders

  # Render specific still cameras at Full HD (1920x1080; poster stays 1080x1080 square)
  blender -b blender/suzume_door_scene.blend --python blender/render_scene.py -- --cameras hero,interior,behind,open --res 1920x1080 --samples 64

  # Render the full 2-minute 6-scene cinematic walkthrough (frames 1..2880 @ 24 fps, auto-resumable!)
  blender -b blender/suzume_door_scene.blend --python blender/render_scene.py -- --mode animation --res 1280x720 --samples 48 --out frames

On Google Colab (Linux), upload `blender/suzume_door_scene.blend` and `blender/render_scene.py`
to `/content/` and run the same commands pointing to `/content/...`.
"""

import argparse
import math
import os
import sys

sys.dont_write_bytecode = True

import bpy

# 12 camera presets:
# shortcut -> (BlenderCameraName, Filename, DefaultW, DefaultH, DefaultDoorAngleDeg)
CATALOG = {
    "hero":       ("Cam_Hero_Wide",         "suzume_hero_16x9.png",         1600, 900,  0.0),
    "rotunda":    ("Cam_Rotunda_Wide",      "suzume_rotunda_dome.png",      1280, 720,  0.0),
    "interior":   ("Cam_Interior_Hall",     "suzume_interior_hall.png",     1280, 720,  0.0),
    "closeup":    ("Cam_Door_Closeup",      "suzume_door_closeup.png",      1280, 720,  0.0),
    "front_open": ("Cam_Door_FrontOpen",    "suzume_door_front_open.png",   1280, 720, -78.0),
    "overhead":   ("Cam_Overhead_3Q",       "suzume_overhead_water.png",    1280, 720,  0.0),
    "open":       ("Cam_Overhead_3Q",       "suzume_door_open.png",         1280, 720, -62.0),
    "side":       ("Cam_Side_Profile",      "suzume_side_profile.png",      1280, 720,  0.0),
    "poster":     ("Cam_Poster_Square",     "suzume_poster_1x1.png",        1080, 1080, 0.0),
    "backside":   ("Cam_Exterior_Back",     "suzume_exterior_back.png",     1280, 720,  0.0),
    "behind":     ("Cam_Behind_Horizontal", "suzume_behind_horizontal.png", 1280, 720,  0.0),
    "behind45":   ("Cam_Behind_45",         "suzume_behind_45.png",         1280, 720,  0.0),
}


def enable_best_cycles_gpu():
    """Enable OPTIX (preferred on NVIDIA L4/T4/A100) or CUDA GPU rendering if available."""
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    prefs = bpy.context.preferences.addons.get("cycles")
    if prefs is None:
        return "CPU"
    cprefs = prefs.preferences
    for backend in ("OPTIX", "CUDA", "HIP", "METAL"):
        try:
            cprefs.compute_device_type = backend
            cprefs.get_devices()
            gpu_found = False
            for d in cprefs.devices:
                if d.type == backend:
                    d.use = True
                    gpu_found = True
                else:
                    d.use = False
            if gpu_found:
                scene.cycles.device = "GPU"
                print(f"[Suzume Colab] Enabled Cycles GPU ({backend})")
                return backend
        except Exception:
            continue
    scene.cycles.device = "CPU"
    print("[Suzume Colab] No GPU detected; falling back to Cycles CPU")
    return "CPU"


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser(description="Render Suzume stills or cinematic animation on Colab.")
    p.add_argument("--mode", choices=["stills", "animation"], default="stills",
                   help="Render still cameras (default) or the cinematic walkthrough.")
    p.add_argument("--engine", choices=["auto", "cycles", "eevee"], default="auto",
                   help="Render engine: 'auto' uses the .blend file's saved engine (default).")
    p.add_argument("--cameras", default="all",
                   help="Comma-separated shortcuts for --mode stills (default: all).")
    p.add_argument("--res", default="",
                   help="Optional WIDTHxHEIGHT override, e.g. 1920x1080 or 1280x720.")
    p.add_argument("--samples", type=int, default=64,
                   help="Cycles sample count (default: 64).")
    p.add_argument("--door-angle", type=float, default=None,
                   help="Optional door swing angle override in degrees for open-door presets (defaults: -78 for front_open, -62 for open).")
    p.add_argument("--start", type=int, default=None,
                   help="Optional start frame override for --mode animation (default: 1).")
    p.add_argument("--end", type=int, default=None,
                   help="Optional end frame override for --mode animation (default: 2880).")
    p.add_argument("--step", type=int, default=1,
                   help="Frame step for --mode animation (use e.g. 24 or 48 for quick preview tests!).")
    p.add_argument("--no-resume", action="store_true",
                   help="Re-render existing frames instead of skipping already-rendered frame_XXXX.png files.")
    p.add_argument("--out", default="/content/renders",
                   help="Output directory (default: /content/renders).")
    return p.parse_args(argv)


def main():
    args = parse_args()
    os.makedirs(args.out, exist_ok=True)

    scene = bpy.context.scene
    if args.engine == "cycles":
        scene.render.engine = "CYCLES"
    elif args.engine == "eevee":
        scene.render.engine = "BLENDER_EEVEE"

    if scene.render.engine == "CYCLES":
        enable_best_cycles_gpu()
        scene.cycles.samples = args.samples
        scene.cycles.use_adaptive_sampling = True
        scene.cycles.adaptive_threshold = 0.02
        scene.cycles.use_denoising = True
        scene.cycles.denoiser = "OPENIMAGEDENOISE"
    else:
        print(f"[Suzume Colab] Using EEVEE ({args.samples} TAA samples)", flush=True)
        if hasattr(scene.eevee, "taa_render_samples"):
            scene.eevee.taa_render_samples = args.samples

    scene.render.image_settings.file_format = "PNG"
    # Use CPU compositor on headless Linux/Colab so Blender 5.2 never hangs with EGL_BAD_MATCH
    if hasattr(scene.render, "compositor_device"):
        scene.render.compositor_device = "CPU"

    override_w = override_h = 0
    if args.res:
        parts = args.res.lower().split("x")
        if len(parts) != 2:
            raise ValueError(f"Invalid --res '{args.res}', expected WIDTHxHEIGHT (e.g. 1920x1080)")
        override_w, override_h = int(parts[0]), int(parts[1])

    if args.mode == "animation":
        if override_w > 0:
            scene.render.resolution_x = override_w
            scene.render.resolution_y = override_h
        f_start = args.start if args.start is not None else scene.frame_start
        f_end = args.end if args.end is not None else scene.frame_end
        f_step = max(1, args.step)
        pivot = bpy.data.objects.get("Door_HingePivot")
        ever_vl = scene.view_layers.get("EverAfter_View")
        # Sort timeline camera markers so every frame uses its exact cut camera!
        cam_markers = sorted(
            [(m.frame, m.camera) for m in scene.timeline_markers if m.camera is not None],
            key=lambda x: x[0],
        )

        frames = list(range(f_start, f_end + 1, f_step))
        # Fast single directory listing (much faster than 2,000+ os.path.exists calls over Google Drive FUSE!)
        existing = set()
        if not args.no_resume:
            for fn in os.listdir(args.out):
                if fn.startswith("frame_") and fn.endswith(".png"):
                    existing.add(fn)
        todo = [fr for fr in frames if f"frame_{fr:04d}.png" not in existing]
        skipped = len(frames) - len(todo)
        print(
            f"[Suzume Colab] Rendering cinematic walkthrough: {len(todo)} frame(s) to render "
            f"(skipped {skipped} existing, range {f_start}..{f_end}, step {f_step}, "
            f"{scene.render.resolution_x}x{scene.render.resolution_y} @ {args.samples} spp) -> {args.out}",
            flush=True,
        )
        rendered = 0
        for fr in todo:
            out_path = os.path.join(args.out, f"frame_{fr:04d}.png")
            scene.frame_set(fr)
            # Activate the timeline marker camera for this frame
            active_cam = None
            for mf, mcam in cam_markers:
                if mf <= fr:
                    active_cam = mcam
                else:
                    break
            if active_cam is not None:
                scene.camera = active_cam
            # Auto-toggle EverAfter_View ONLY on frames where the door is actually open (saves ~35% GPU time!)
            if ever_vl is not None and pivot is not None:
                ever_vl.use = (abs(math.degrees(pivot.rotation_euler.z)) > 0.5)
            scene.render.filepath = out_path
            bpy.ops.render.render(write_still=True)
            rendered += 1
            if rendered == 1 or rendered % 12 == 0 or fr == todo[-1]:
                print(f"[Suzume Colab] Progress: frame {fr}/{f_end} (rendered={rendered}/{len(todo)}, skipped={skipped})", flush=True)
        print(f"[Suzume Colab] Animation complete! rendered={rendered}, skipped={skipped} -> {args.out}", flush=True)
        return

    # Still camera batch mode: clear timeline camera markers in memory so frame 1's marker
    # never hijacks manual camera selection.
    for m in scene.timeline_markers:
        m.camera = None

    req = [tok.strip().lower() for tok in args.cameras.split(",") if tok.strip()]
    keys = list(CATALOG.keys()) if ("all" in req or not req) else req

    pivot = bpy.data.objects.get("Door_HingePivot")
    if pivot is not None and pivot.animation_data:
        pivot.animation_data_clear()  # prevent frame-1 keyframe (0 deg) from snapping open-door stills shut!
    knob_piv = bpy.data.objects.get("DoorHandle_Pivot")
    if knob_piv is not None and knob_piv.animation_data:
        knob_piv.animation_data_clear()
    ever_vl = scene.view_layers.get("EverAfter_View")

    for k in keys:
        if k not in CATALOG:
            raise ValueError(f"Unknown camera shortcut '{k}'. Valid options: {', '.join(CATALOG.keys())}")
        cam_name, fname, def_w, def_h, def_ang = CATALOG[k]
        if override_w > 0:
            if k == "poster":
                sq = min(override_w, override_h)
                w, h = sq, sq
            else:
                w, h = override_w, override_h
        else:
            w, h = def_w, def_h

        ang = (args.door_angle if args.door_angle is not None else def_ang) if abs(def_ang) > 1.0 else 0.0
        if pivot is not None:
            pivot.rotation_euler.z = math.radians(ang)
            bpy.context.view_layer.update()
        if ever_vl is not None:
            ever_vl.use = (abs(ang) > 1.0)

        scene.camera = bpy.data.objects[cam_name]
        scene.render.resolution_x = w
        scene.render.resolution_y = h
        out_path = os.path.join(args.out, fname)
        scene.render.filepath = out_path
        print(f"[Suzume Colab] Rendering {k} ({cam_name}, {w}x{h} @ {args.samples} spp) -> {out_path}")
        bpy.ops.render.render(write_still=True)

    print(f"[Suzume Colab] Done! Rendered {len(keys)} still(s) into {args.out}")


if __name__ == "__main__":
    main()
