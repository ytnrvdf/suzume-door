# AGENTS.md — Suzume Flooded Rotunda Courtyard Project

Reference guide for AI agents and collaborators working in this repository.

## Environment & Tooling

- **Blender Version**: **Blender 5.2+ LTS** (scripts use Blender 5.x APIs).
- **Blender Executable**: Expected on `PATH` as `blender` (or invoke it by full path).
- **Cycles Render Config**:
  - Works on both GPU and CPU (`CYCLES` with **Adaptive Sampling** `use_adaptive_sampling = True`, `adaptive_threshold = 0.015–0.02`, and **OpenImageDenoise** `use_denoising = True`, `denoiser = 'OPENIMAGEDENOISE'`).
  - **EEVEE** (`BLENDER_EEVEE`) is available for fast viewport previews, while **Cycles** is used for physically accurate Fresnel water reflections, refraction, and shadow-ray caustics.
- **WebApp Stack**: Node.js 20+ (`npm`), Vite, and Three.js inside `webapp/`.
- **Optional CLI Tools**: `python`, `ffmpeg` (useful for converting AVIF reference stills that may carry a `.jpg` extension).

## Workspace Hygiene Rules

- Keep the repository root and `blender/` free of temporary/junk files:
  - `blender/build_suzume_scene.py` and `blender/export_glb.py` set `sys.dont_write_bytecode = True` (no `blender/scripts/__pycache__/` folders).
  - `blender/build_suzume_scene.py` sets `bpy.context.preferences.filepaths.save_version = 0` before saving (no `.blend1` backup files).
  - Direct intermediate preview renders to an external scratch/temp directory rather than `renders/`.

## Blender 5.2 API Nuances (Important!)

Blender 5.x introduced breaking API changes compared to Blender 3.x/4.x scripts:

1. **Compositor Node Tree**:
   - `scene.node_tree` no longer exists and `scene.use_nodes` is deprecated (slated for removal in 6.0).
   - Create a `CompositorNodeTree` node group and assign it to `scene.compositing_node_group`:
     ```python
     ng = bpy.data.node_groups.new("Suzume_Compositor", "CompositorNodeTree")
     scene.compositing_node_group = ng
     ng.interface.new_socket(name="Image", in_out="OUTPUT", socket_type="NodeSocketColor")
     out = ng.nodes.new("NodeGroupOutput")
     ```
   - `CompositorNodeGlare` and `CompositorNodeColorBalance` expose settings as **input sockets** (not node attributes), with Title Case menu strings (e.g., `glare.inputs["Type"].default_value = "Fog Glow"`, `glare.inputs["Quality"].default_value = "High"`).
   - Math/Mix/MapRange nodes inside compositor trees use the unified shader node IDs (`ShaderNodeMapRange`, `ShaderNodeMath`, `ShaderNodeMix`).
2. **Sky Texture (`ShaderNodeTexSky`)**:
   - `sky_type` enum items are `['SINGLE_SCATTERING', 'MULTIPLE_SCATTERING', 'PREETHAM', 'HOSEK_WILKIE']` (`NISHITA` was replaced by `SINGLE_SCATTERING` / `MULTIPLE_SCATTERING`).
3. **Color Management**:
   - Default `view_transform` is `'AgX'` (valid looks include `'AgX - Punchy'`, `'AgX - Medium High Contrast'`, `'None'`). AgX desaturates high-emission blues (> 1.0), so vivid anime-style cobalt skies should keep World background strength around `1.1–1.2` with saturated linear blues.

## Architectural Layout (360° Circular Rotunda & Collapsed Dome)

The abandoned hot spring resort courtyard is modeled as a **full 360° circular rotunda** centered at `(0.0, 1.2)` around the freestanding door at `(0.0, 0.0, 0.0)`:

- **Flooded Stone Basin & Ruined Pavilion Foundation**: Circular basin (`R = 18.2m`) with submerged irregular polygonal flagstones (`Scale = 2.95`, `Z = -0.072m`), physically realistic blue-green + subtle earthy-brown shallow water (`Z = 0.0m`, `IOR = 1.333`), curved concentric perimeter concrete walkways & descending steps, plus the expanded rectangular submerged foundation footprint (`X ∈ [-0.96, 6.60], Y ∈ [0.0, 6.40]`) behind/beside the hero door with subtle wet dark-slate underwater curbs (`Mat_SubmergedFoundation`), submerged foundation bricks, and a deeper (`Z = -0.145m`) flat patternless interior floor slab (`DoorFoundation_InteriorFloorSlab` / `Mat_SubmergedInteriorSlab`) cleanly cut into `Courtyard_SubmergedFloor`.
- **Collapsed Hemispherical Steel Dome (`R_DOME = 15.8m`)**:
  - 16 radially spaced crisp flat-faced **rectangular** structural steel dome columns (`0.25m × 0.34m`), curved meridian ribs (`0.20m × 0.28m`, `Z = 4.9m → 18.5m`), purlin rings, knee-braces, and rectangular glazing struts (`create_rect_beam_along_points`) in weathered oxidized grey-iron + flaky dark rust (`Mat_RustedSteel`), plus **upward-arching spandrel bridge girders** spanning between pillars (`Z = 3.55m → 4.38m`) with graduated semicircular arches.
  - Select left-side bays (`k = 4, 5`) have broken bare lower arch ribs where the upper spandrel arches collapsed, bay `k = 2` is half-broken, and the center-front crown above the hero door (`θ = 78.75°..101.25°`) and sunward skylight gap (`θ = 213.75°..236.25°`) are collapsed cleanly so golden sunlight bathes the door and cumulus clouds frame the sky.
- **Curved Resort Perimeter (`R_WALL = 18.6m`)**:
  - **Left-Back 2-Story Shaded Wing (`θ = 97°..193°`)**: Curved Showa-era facade with classical pilasters & fluted concrete corbel ornaments, dense 3-section multi-pane casement windows with upper louvered window-vent transoms & deep projecting concrete brow canopies, tall narrow curved-top arched window beside the grand entrance, grand arched entrance (`θ = 109°..121°`) with hinged half-open mahogany double French doors (`24°` left / `60°` right inward swing) opening into the hollow ruined interior corridor, flanking small-diamond sidelights, curved fanlight vent arch, projecting concrete entrance canopy & unobstructed waterline steps, curved arched 1st-story parapet, curved 2nd-story clerestory terrace topped by slender rusted metal rooftop picket fences (`LeftRotunda_TopMetalFence`), cylindrical rooftop water tower tank, rectangular penthouses & access ladder.
  - **Center-Back Recessed Alcove (`θ = 82°..97°`)**: Recessed curved hallway wall (`R = 19.45m`) sealed to both wings with solid radial return walls and a centered curved-top multi-pane arched window (`CenterRotunda_ArchWindow`).
  - **Right-Back Sunlit Cream Wing (`θ = 44°..82°`)**: Warm butter-cream stucco with sage trim, curved fluted corbel ornaments, hinged half-open grand arched corner double French doorway (`θ = 72.5°..82°`), curved-top arched side window, wide multi-pane casement + louvered vent resort windows with deep brow canopies, curved arched parapet with cascading vines, rooftop water tank, and fallen mud-stained turquoise patio umbrella on the shoreline.
  - **Far-Right Open Valley Gap (`θ = 4°..44°`)**: Curved descending concrete steps, weathered utility boxes, and open view under the circular rusted arcade girder toward sunlit green forested mountain hills.
  - **Opposite Curved Glass Conservatory (`θ = 194°..362°`)**: Curved concrete/brick dwarf wall, tall steel-framed translucent conservatory glass bays with semicircular transoms, concentric stone steps, and vintage twin-globe iron lampposts.

## Openable Door Rig & WebGL / Three.js Export Readiness

The hero door is hierarchically rigged in `01_Hero_Door` for both Blender animation and interactive first-person WebGL/Three.js export (`.glb`/`.gltf`):

- `HeroDoor_Root` *(Empty at `(0, 0, 0)`)* — parent of the static outer frame, casings, rabbet stops, brass jamb strike plate, and barrel hinges.
- `Door_HingePivot` *(Empty at `(0.512, 0.015, 0.0)` on the right barrel-hinge pin axis)* — parent of the entire 6-panel door leaf, escutcheon plates, recessed keyhole, edge mortise plate & spring latch bolt. Constrained via `LIMIT_ROTATION` (`Z ∈ [-110°, 0°]` local in Blender; `Y ∈ [-110°, 0°]` in Three.js Y-up) so it swings cleanly inward with zero clipping while keeping grain-aligned peeling paint locked to the leaf.
- `DoorHandle_Pivot` *(Empty at `(-0.456, -0.012, 1.124)` on the knob spindle axis, parented to `Door_HingePivot`)* — parent of both front and back brass doorknobs (`LIMIT_ROTATION` `Y ∈ [-45°, +45°]` local in Blender; `Z` in Three.js Y-up) for first-person hand-turn interaction before swinging the door open.
- **Water & Time-of-Day Notes for Three.js**: `Courtyard_WaterSurface` (`Z = 0.0m`) is a standalone mesh cleanly separated from the bisected `Courtyard_SubmergedFloor` (`Z = -0.072m`) and sunken `DoorFoundation_InteriorFloorSlab` (`Z = -0.145m`), so `webapp/src/water.js` swaps it directly for a real-time GLSL waving Fresnel/ripple shader. All lighting is dynamic (no baked lightmaps), ready for afternoon, night, or gloomy sky swaps in WebGL.

## Project Structure

- `blender/`
  - `build_suzume_scene.py` — Reproducible Blender 5.2 CLI entrypoint (`sys.dont_write_bytecode = True`, `save_version = 0`); builds `blender/suzume_door_scene.blend`.
  - `export_glb.py` — Exports `blender/suzume_door_scene.blend` to `webapp/public/models/suzume_scene.glb` (bakes Cycles PBR textures by default or use `-- --fast` for an unbaked geometry-only export; excludes shadow-ray-only gobos, converts curves to meshes, generates box-projected UVs, and preserves rig pivots and material names). **Re-run after every `.blend` change and upload the updated `.glb` to GitHub Releases (`suzume_scene.glb` is gitignored and fetched automatically by GitHub Pages).**
  - `build_suzume_eevee.py` — Builds the EEVEE-native variant `blender/suzume_door_scene_eevee.blend` by applying `scripts/eevee_overrides.py` on top of the shared scene.
  - `render_scene.py` — Cross-platform still/animation render script (auto-enables GPU if available; works locally or on Google Colab).
  - `suzume_door_scene.blend`, `suzume_door_scene_eevee.blend` — Generated Blender scenes (gitignored).
  - `textures/` — Painted backdrop images (`mountain_valley_backdrop.png`, `ever_after_world.png`) and their generation prompts (`prompts.txt`) used by the scene and the export.
  - `scripts/`
    - `materials.py` — Procedural PBR shaders for peeling white door paint (`Mat_Door_WeatheredWhite` & `_Horiz`), aged brass, weathered bricks, mortar cores, damp soil, concrete sill, submerged foundations/flagstones/interior slab, slate dado, flanged bronze thermal pipes, broken AC casings, moldy interior walls, shattered glass shards, mahogany, conservatory/resort glass, waving water, oxidized steel, patio umbrella, resort stucco, foliage, and the summer sky World shader.
    - `geometry_door.py` — Openable freestanding 6-panel recessed wooden door rigged via `HeroDoor_Root` → `Door_HingePivot` → `DoorHandle_Pivot`, crumbled/tapered concrete sill, expanded submerged pavilion foundation & sunken interior floor slab, running-bond stacked clay brick corner & right stub, sparse fallen half-bricks, dirt mounds, and 3D climbing ivy vines.
    - `geometry_environment.py` — Full 360° circular flooded rotunda basin, curved perimeter steps, flat-faced rectangular steel dome columns/ribs/purlins/struts with upward-arching spandrel girders, hollow curved Left/Center/Right resort wings, 2nd-story rusted metal rooftop picket fences, opposite glass conservatory, shoreline shrubs, vintage lampposts, fallen patio umbrella, submerged debris, and 360° valley hills.
    - `geometry_ruins_detail.py` — Broken outdoor AC condenser units, flanged bronze hot-spring thermal pipes, hollow ruined curved interior gallery (collapsed ceiling craters with bent rusted rebar, wainscoting dado, embossed window surrounds & sills, gallery columns, vintage ceiling lamps, far-end corridor door & arch niche, rainwater puddles, rubble heaps, shattered glass shards, hanging vines), and detailed exterior rotunda backside.
    - `eevee_overrides.py` — EEVEE-specific material/lighting overrides applied by `build_suzume_eevee.py`.
    - `setup_scene.py` — Golden summer sun key light, shadow-only overhead cloud gobo, 10 reference & exploration cameras, Cycles + OIDN config, Mist Pass setup, and Blender 5.2 Compositor grading/bloom.
- `webapp/` — Interactive first-person Three.js + Vite walkthrough:
  - `public/models/suzume_scene.glb` — Exported scene (gitignored; hosted on GitHub Releases and downloaded automatically by GitHub Pages).
  - `public/textures/ever_after_world.png` — Painted Ever-After twilight panorama used by the stencil portal.
  - `assets/sfx/` — Drop-in `.mp3`/`.wav` sound effects + `prompts.txt`.
  - `src/`
    - `main.js` — Scene bootstrap, `EffectComposer` post-processing (`GTAOPass`, `EverAfterStencilPass`, `UnrealBloomPass`, walkthrough transition, `shinkaiGradePass`, `OutputPass`), live Quality Preset switcher (`High`/`Medium`/`Low`, `G` key), `F` FPS badge, and `0` / `9` Director & Recorder hotkeys.
    - `sceneBuilder.js` — GLB loader, static mesh batch-merging by material (`mergeStaticSceneMeshes`), golden summer lighting rig, and procedural Shinkai 5-stop sky dome.
    - `materials.js` — Runtime PBR/shader enhancements (weathered limestone walls, oxidized steel/rust, Fresnel aged glass, cracked muddy interior floor, upward water-bounce caustics + smooth `uEverAfterDoorMode` blend, and fallbacks for untextured GLB materials).
    - `water.js` — Real-time GLSL waving Fresnel water with planar reflections, murky olive-silt pockets, and footstep/door ripple rings.
    - `everAfterPortal.js` — Two-sided 3D stencil-buffer Ever-After portal (curved `R = 45 m` sky dome + animated stars, seamless painting-matched meadow ground, 6,500 instanced swaying grass tufts, 620 wildflowers, starlight motes, dedicated shadow-free Ever-After + outside-spill door lighting on `DOOR_LEAF_LAYER = 2`, and jelly walkthrough refraction pass).
    - `doorController.js` & `playerController.js` — Hold `E`/`Q` doorknob & inward hinge rig, click-and-drag camera look, head-bob walking, and strict indoor rotunda/corridor collision bounds.
    - `audioManager.js` — Muted-by-default Web Audio manager loading drop-in `assets/sfx/` files with procedural fallback synthesis.
    - `directorMode.js` & `trailerRecorder.js` — 40.5 s cinematic auto-walkthrough (`0` key) and zero-dependency WebCodecs VP9/VP8 offline frame-by-frame `.webm` recorder (`9` / `Shift+0`).
    - `noiseTexture.js` — Shared seamless `256×256` RGBA tileable noise + Voronoi `DataTexture` reused across shaders.
- `renders/` — Final showcase PNG renders (gitignored).
- `references/` — Visual reference stills (gitignored).
- `.github/workflows/deploy-pages.yml` — Automated GitHub Pages build and deployment for `webapp/`.

## Scene Collections & Cameras

### Collections
- `01_Hero_Door` — Door leaf, non-overlapping frame/casing, brass doorknob & keyhole escutcheon, hinges, chipped concrete L-sill, fractured brick/mortar rubble, climbing ivy
- `02_Water_And_Courtyard` — Submerged flagstone floor (`Z = -0.072m`), water surface (`Z = 0.0m`), 360° circular concrete steps & aprons
- `03_Rusted_Roof_Structure` — 16 circular hemispherical dome ribs, concentric circular purlin rings, knee-braces, circular arched-arcade clerestory ring & broken left sagging girder
- `04_Resort_Buildings` — Curved Left 2-story wing + rooftop tanks, recessed center junction, curved Right sunlit wing, far-right utility boxes, opposite curved glass conservatory
- `05_Foliage_And_Props` — Dome/roofline climbing vines, circular multi-leaf shoreline shrubs, vintage twin-globe lampposts, tilted AC units & shoreline pipes, tilted patio umbrella, submerged debris
- `06_Distant_Hills` — Far-right, far-left, and opposite valley forested mountain ridges + ridge tree clusters
- `07_Lighting_And_Cameras` — `Sun_SummerKey`, `CloudShadow_LeftWingGobo` (shadow-ray only), and all 10 cameras
- `08_Interior_And_Backside` — Hollow curved ruined interior corridor & exterior rotunda backside

### Cameras
| Camera Name | Shortcut | Notes |
| --- | --- | --- |
| `Cam_Hero_Wide` *(active default)* | `hero` | 22.5 mm lens, sweeping curved rotunda & dome ribs, full door & reflection, far-right valley hills |
| `Cam_Poster_Square` | `poster` | 29 mm lens, centered 1:1 square poster framing |
| `Cam_Door_Closeup` | `closeup` | 37 mm lens, full freestanding door, chipped frame, keyhole escutcheon, peeling paint & brick rubble |
| `Cam_Overhead_3Q` | `overhead` / `open` | 35 mm lens, elevated view showcasing crystal-clear water, submerged flagstones & L-shaped brick ruin |
| `Cam_Side_Profile` | `side` | 36 mm lens, edge-on door profile, brick wall ruin & opposite glass conservatory |
| `Cam_Rotunda_Wide` | `rotunda` | 21.5 mm lens, wide circular rotunda overview showing hemispherical dome ribs, arched ring & glass atrium |
| `Cam_Interior_Hall` | `interior` | 24 mm lens, inside the sunlit hollow ruined resort corridor with collapsed rebar ceiling, mold & glass shards |
| `Cam_Exterior_Back` | `backside` | 25 mm lens, outside behind the circular rotunda showing cracked rear wall breaches, rusted stairs & boiler stacks |
| `Cam_Behind_Horizontal` | `behind` | 24 mm lens, horizontal eye-level shot from behind the hero door looking across the courtyard & glass conservatory |
| `Cam_Behind_45` | `behind45` | 30 mm lens, ~45° elevated 3/4 view from behind the door showing door back, brick corner & submerged foundation |

## Common CLI Commands

Render cameras via the cross-platform Blender script (also usable on Google Colab):
```bash
blender -b blender/suzume_door_scene.blend --python blender/render_scene.py -- --cameras hero,closeup --res 1920x1080 --samples 64 --out renders
```

Rebuild `.blend` cleanly via Blender CLI (without `.blend1` or `__pycache__`):
```bash
blender -b --python blender/build_suzume_scene.py
```

Export `.glb` for the Three.js web app (`webapp/public/models/suzume_scene.glb`):
```bash
blender -b --python blender/export_glb.py
```

Run or build the Three.js web app:
```bash
cd webapp
npm install
npm run dev      # local development server
npm run build    # production build to webapp/dist
```

## Prompts & Regenerating Assets

- **Painted Backdrop Textures (`blender/textures/prompts.txt`)**:
  - Stores the image generation prompts for `ever_after_world.png` and `mountain_valley_backdrop.png`.
  - When regenerating or adding a new painted texture (e.g., via Antigravity's image generator or another tool), update `blender/textures/prompts.txt` with the new prompt so future iterations stay reproducible.
  - If `ever_after_world.png` is updated, copy it to `webapp/public/textures/ever_after_world.png` as well; if `mountain_valley_backdrop.png` is updated, re-run `blender/export_glb.py` so the updated backdrop is packed into `suzume_scene.glb`.
- **Sound Effects (`webapp/assets/sfx/prompts.txt`)**:
  - Stores short generation prompts for each walkthrough SFX cue (`footstep-water`, `footstep-interior`, `door-knob`, `door-open`, `door-close`, `ambient-courtyard`, `ambient-interior`).
  - No API is required: you can ask the user to drop in any `.mp3` / `.wav` files they already have, downloaded from a sound library, or generated via ElevenLabs (web UI) or any other platform (though hunting down exact matching stock sounds is usually harder than generating them from `prompts.txt`).
  - As an optional automated example, sounds can also be generated via the **ElevenLabs Sound Effects API** (`POST https://api.elevenlabs.io/v1/sound-generation` with `xi-api-key: $ELEVENLABS_API_KEY` and JSON body `{"text": "<prompt>", "duration_seconds": ...}`), saving the output directly into `webapp/assets/sfx/` using the expected filenames.
  - Whenever you tweak or add an SFX prompt, keep `webapp/assets/sfx/prompts.txt` updated.

## Performance Tips
- Fast CPU iteration previews: `960x540` at `24` samples with OpenImageDenoise (write previews to an external scratch directory).
- Use the built-in **Cycles Mist Pass** (`view_layers[0].use_pass_mist = True`) composited in `Suzume_Compositor` instead of 3D `Principled Volume` mist boxes for zero-noise aerial haze at negligible render cost.
- Keep `CumulusDetail` noise `Detail` at `7.5` in `World_SuzumeSky` (higher octaves significantly increase CPU render time for negligible visual change).
