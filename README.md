# Suzume — Flooded Rotunda Courtyard (Blender 5.2 + Three.js Walkthrough)

Procedural **Blender 5.2** architectural scene and interactive first-person **Three.js** web walkthrough inspired by the abandoned flooded hot-spring resort rotunda in *Suzume*, generated using **Gemini 4 Neon**.

> **Disclaimer:** This is an unofficial, non-commercial fan project created as a personal hobby and learning exercise. It is not affiliated with, endorsed by, or associated with Makoto Shinkai, CoMix Wave Films, or the official *Suzume* (*すずめの戸締まり*) production.

*The raw source footprint is roughly ~557 KB for the core Blender scene-generation scripts (~618 KB including export/render helpers) and ~232 KB for the Three.js web app code (excluding the exported `.glb` and media assets).*

## 1. Blender Pipeline

Build or rebuild `blender/suzume_door_scene.blend` from scratch (requires Blender 5.2+):

```bash
blender -b --python blender/build_suzume_scene.py
```

Render stills or animations with `blender/render_scene.py` (cross-platform; auto-enables GPU if available and works locally or on Google Colab):

```bash
# Render selected cameras (see the script header for presets & options)
blender -b blender/suzume_door_scene.blend --python blender/render_scene.py -- \
    --cameras hero,closeup --res 1920x1080 --samples 64 --out renders

# Render all still cameras
blender -b blender/suzume_door_scene.blend --python blender/render_scene.py -- --mode stills --samples 64 --out renders
```

Export the `.blend` scene to `.glb` for the Three.js web app (output: `webapp/public/models/suzume_scene.glb`):

```bash
# Full Cycles PBR texture bake (recommended)
blender -b --python blender/export_glb.py

# Fast unbaked export for quick layout checks
blender -b --python blender/export_glb.py -- --fast
```

## 2. Interactive Three.js WebApp

The pre-built `suzume_scene.glb` (and `suzume_door_scene.blend`) are hosted on the repository's **GitHub Releases** page so you don't need to build them from scratch:

1. Download `suzume_scene.glb` from the latest **GitHub Release** and place it at `webapp/public/models/suzume_scene.glb` *(or export it yourself with `blender/export_glb.py`)*.
   - *(Optional)* You can also download `suzume_door_scene.blend` from the same release and place it at `blender/suzume_door_scene.blend` to open or render it directly in Blender.
2. Start the web app:

```bash
cd webapp
npm install
npm run dev
```

See [`webapp/README.md`](webapp/README.md) for walkthrough controls and drop-in SFX filenames (`webapp/assets/sfx/`).

## License

Code in this repository is released under the [MIT License](LICENSE). See [CONTRIBUTING.md](CONTRIBUTING.md) regarding contributions.
