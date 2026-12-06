"""Builds the dedicated EEVEE-native Suzume scene (`blender/suzume_door_scene_eevee.blend`).

Reuses all shared geometry, animation, cameras & compositor from `blender/scripts/`
and applies `blender/scripts/eevee_overrides.py` on top without touching the Cycles `.blend`.

Usage:
    blender -b --python blender/build_suzume_eevee.py
"""

import os
import sys

sys.dont_write_bytecode = True

import bpy

BLENDER_DIR = os.path.dirname(os.path.abspath(__file__))
SCRIPTS_DIR = os.path.join(BLENDER_DIR, "scripts")
for _p in (BLENDER_DIR, SCRIPTS_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from build_suzume_scene import build_core_scene  # noqa: E402
from eevee_overrides import apply_eevee_setup  # noqa: E402


def main():
    default_out = os.path.join(BLENDER_DIR, "suzume_door_scene_eevee.blend")
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    save_path = default_out
    if "--save" in argv:
        save_path = argv[argv.index("--save") + 1]

    scene, mats, _cams = build_core_scene()
    apply_eevee_setup(scene, mats)

    bpy.context.preferences.filepaths.save_version = 0
    try:
        bpy.ops.file.pack_all()
    except Exception as exc:
        print(f"[Suzume EEVEE] Warning: could not pack external textures: {exc}")
    bpy.ops.wm.save_as_mainfile(filepath=save_path)
    print(f"[Suzume EEVEE] Saved EEVEE scene to {save_path}")


if __name__ == "__main__":
    main()
