# Suzume — Flooded Rotunda Interactive Walkthrough (Three.js)

First-person walkable Three.js web app built directly from `suzume_door_scene.blend`, generated using **Gemini 4 Neon**.

*The raw web app source code is roughly ~232 KB (excluding the exported `.glb` and media assets).*

## Features

- **Real-Time Waving Fresnel Water**: Custom GLSL waving surface with breeze swells, animated caustics, sky reflections, and expanding circular ripples around your footsteps and the swinging hero door.
- **Subtle Walking Head-Bob**: Gentle vertical top-down bounce and soft sway synchronized to each footstep.
- **Hold-to-Open / Close Hero Door**: Approach the freestanding door and **hold `E`** to turn the antique brass doorknob (`DoorHandle_Pivot`) and slowly swing the weathered door (`Door_HingePivot`) inward. Hold **`Q`** (or hold **`E`** when fully open) to pull it slowly closed. Once opened, you can walk right through the doorway!
- **Strict Inside-Only Walkable Bounds**: Explore the entire flooded circular rotunda courtyard and climb the steps through either half-open grand arched mahogany entrance into the hollow ruined resort gallery (`Ruined Gallery`) — while staying strictly enclosed inside the rotunda (no clipping outside through gaps or rear wall breaches).
- **Drop-In SFX Folder (`assets/sfx/`)**: The original sound effects were generated with ElevenLabs, but you can swap in any `.mp3` / `.wav` audio files (recorded or generated on any platform) — with built-in Web Audio fallback synthesis for any missing file.

## Quick Start

> Download `suzume_scene.glb` from the repository's latest **GitHub Release** and place it at `webapp/public/models/suzume_scene.glb` (or generate it yourself via `blender/export_glb.py` — see "Updating After Editing" below).

```bash
cd webapp
npm install
npm run dev
```

Then open the URL printed by Vite (default `http://localhost:5173`).

## Controls

| Key / Input | Action |
| --- | --- |
| `W A S D` / Arrow Keys | Walk |
| `Click & Drag` | Look around |
| `Shift` | Brisk walk |
| `Hold E` | Turn doorknob & slowly open hero door (or pull closed when fully open) |
| `Hold Q` | Slowly pull hero door closed from any angle |
| `0` | Play cinematic Director Mode walkthrough |
| `9` / `Shift + 0` | Record Director Mode frame-by-frame to `.webm` |
| `G` | Cycle graphics quality (`High` / `Medium` / `Low`) |
| `M` | Toggle sound on / off (off by default) |
| `ESC` | Stop Director Mode / cancel recording |

## Sound Effects (`assets/sfx/`)

The original sound effects were generated with ElevenLabs, though you can use any `.mp3` or `.wav` sound effects (from any platform or your own recordings) by placing them in `webapp/assets/sfx/` with these filenames. Short example prompts for generating replacements are included in [`assets/sfx/prompts.txt`](assets/sfx/prompts.txt).

| Filename | Trigger |
| --- | --- |
| `footstep-water.mp3` *(or `-1.mp3`, `-2.mp3`, `-3.mp3`)* | Walking through the flooded courtyard & interior rainwater puddles |
| `footstep-interior.mp3` *(or `-1.mp3`, `-2.mp3`, `-3.mp3`)* | Walking inside the ruined resort corridor & concrete steps |
| `door-knob.mp3` | Turning the antique brass doorknob & releasing the latch |
| `door-open.mp3` | Holding `E` to slowly creak the wooden door open |
| `door-close.mp3` | Holding `Q` (or `E` when open) to slowly close the door |
| `ambient-courtyard.mp3` *(optional)* | Looping outdoor summer courtyard ambience |
| `ambient-interior.mp3` *(optional)* | Looping hollow ruined gallery room tone |

## Updating After Editing `blender/suzume_door_scene.blend`

Whenever you tweak geometry or details in Blender, re-run the exporter from the repository root to refresh `webapp/public/models/suzume_scene.glb`:

```bash
blender -b --python blender/export_glb.py

# or, for a quick geometry-only export without PBR baking
blender -b --python blender/export_glb.py -- --fast
```

## Disclaimer

This is an unofficial, non-commercial fan project created as a personal hobby and learning exercise. It is not affiliated with, endorsed by, or associated with Makoto Shinkai, CoMix Wave Films, or the official *Suzume* (*すずめの戸締まり*) production.
