import os
import sys

# Never write __pycache__ bytecode files into the project workspace
sys.dont_write_bytecode = True

import bpy

# Ensure blender/scripts directory is on sys.path
BLENDER_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_DIR = os.path.dirname(BLENDER_DIR)
SCRIPTS_DIR = os.path.join(BLENDER_DIR, "scripts")
if SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, SCRIPTS_DIR)

from materials import build_all_materials, build_shinkai_world_sky
from geometry_door import build_hero_door_assembly
from geometry_environment import (
    build_courtyard_and_water,
    build_rusted_dome_arches,
    build_resort_buildings,
    build_foliage_and_props,
    build_distant_hills,
    build_shinkai_3d_clouds,
)
from geometry_ruins_detail import (
    build_broken_ac_units_and_bronze_pipes,
    build_rotunda_interior_and_backside,
)
from setup_scene import setup_lighting_and_cameras, setup_render_and_compositor


def reset_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def parse_cli_args():
    argv = sys.argv
    if "--" in argv:
        args = argv[argv.index("--") + 1:]
    else:
        args = []
    opts = {
        "render": False,
        "camera": "Cam_Hero_Wide",
        "samples": 48,
        "res_x": 1280,
        "res_y": 720,
        "output": os.path.join(PROJECT_DIR, "renders", "test_render.png"),
        "save_blend": os.path.join(BLENDER_DIR, "suzume_door_scene.blend"),
    }
    i = 0
    while i < len(args):
        a = args[i]
        if a == "--render":
            opts["render"] = True
        elif a == "--camera" and i + 1 < len(args):
            opts["camera"] = args[i + 1]
            i += 1
        elif a == "--samples" and i + 1 < len(args):
            opts["samples"] = int(args[i + 1])
            i += 1
        elif a == "--res" and i + 1 < len(args):
            w, h = args[i + 1].lower().split("x")
            opts["res_x"], opts["res_y"] = int(w), int(h)
            i += 1
        elif a == "--output" and i + 1 < len(args):
            opts["output"] = args[i + 1]
            i += 1
        elif a == "--save" and i + 1 < len(args):
            opts["save_blend"] = args[i + 1]
            i += 1
        i += 1
    return opts


def build_core_scene(samples=48, res_x=1280, res_y=720):
    """Builds the shared Suzume geometry, procedural materials, sky, cameras, animation & compositor."""
    reset_scene()
    scene = bpy.context.scene

    print("[Suzume] Building procedural PBR materials & Makoto Shinkai sky...")
    mats = build_all_materials()
    build_shinkai_world_sky(scene)

    print("[Suzume] Building hero freestanding 6-panel door, brick ruins & ivy...")
    build_hero_door_assembly(mats)

    print("[Suzume] Building flooded flagstone courtyard & realistic water...")
    build_courtyard_and_water(mats)

    print("[Suzume] Building sweeping rusted greenhouse dome roof ribs...")
    build_rusted_dome_arches(mats)

    print("[Suzume] Building abandoned hot spring resort wings...")
    build_resort_buildings(mats)

    print("[Suzume] Building climbing vines, shoreline bushes, umbrella & debris...")
    build_foliage_and_props(mats)

    print("[Suzume] Building broken AC units, bronze thermal pipes, ruined interior & backside...")
    build_broken_ac_units_and_bronze_pipes(mats)
    build_rotunda_interior_and_backside(mats)

    print("[Suzume] Building distant forested Japanese hills & 3D cumulus clouds...")
    build_distant_hills(mats)
    build_shinkai_3d_clouds(mats)

    print("[Suzume] Setting up summer sunlight, cameras & Blender 5.2 compositor...")
    cams = setup_lighting_and_cameras(scene)
    setup_render_and_compositor(scene, samples=samples, res_x=res_x, res_y=res_y)
    return scene, mats, cams


def main():
    opts = parse_cli_args()
    scene, _mats, cams = build_core_scene(samples=opts["samples"], res_x=opts["res_x"], res_y=opts["res_y"])

    if opts["camera"] in cams:
        scene.camera = cams[opts["camera"]]

    if opts["save_blend"]:
        # Prevent Blender from creating .blend1 backup files and pack textures so .blend is 100% self-contained for Colab!
        bpy.context.preferences.filepaths.save_version = 0
        os.makedirs(os.path.dirname(os.path.abspath(opts["save_blend"])), exist_ok=True)
        try:
            bpy.ops.file.pack_all()
        except Exception:
            pass
        bpy.ops.wm.save_as_mainfile(filepath=opts["save_blend"])
        print(f"[Suzume] Saved scene to {opts['save_blend']}")

    if opts["render"]:
        os.makedirs(os.path.dirname(os.path.abspath(opts["output"])), exist_ok=True)
        scene.render.filepath = opts["output"]
        print(f"[Suzume] Rendering {opts['camera']} ({opts['res_x']}x{opts['res_y']} @ {opts['samples']} spp) -> {opts['output']}")
        bpy.ops.render.render(write_still=True)
        print(f"[Suzume] Render complete: {opts['output']}")


if __name__ == "__main__":
    main()
