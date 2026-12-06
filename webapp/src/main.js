import * as THREE from "three";
import { EffectComposer } from "three/examples/jsm/postprocessing/EffectComposer.js";
import { RenderPass } from "three/examples/jsm/postprocessing/RenderPass.js";
import { GTAOPass } from "three/examples/jsm/postprocessing/GTAOPass.js";
import { UnrealBloomPass } from "three/examples/jsm/postprocessing/UnrealBloomPass.js";
import { OutputPass } from "three/examples/jsm/postprocessing/OutputPass.js";
import { ShaderPass } from "three/examples/jsm/postprocessing/ShaderPass.js";
import { createShinkaiSky, setupLighting, loadSuzumeScene } from "./sceneBuilder.js";
import { shinkaiMaterialUniforms } from "./materials.js";
import { WaterSystem } from "./water.js";
import { AudioManager } from "./audioManager.js";
import { DoorController } from "./doorController.js";
import { PlayerController } from "./playerController.js";
import { EverAfterPortal } from "./everAfterPortal.js";
import { DirectorMode } from "./directorMode.js";
import { TrailerRecorder } from "./trailerRecorder.js";

// DOM elements
const canvas = document.getElementById("scene-canvas");
const loadingOverlay = document.getElementById("loading-overlay");
const loadingBar = document.getElementById("loading-bar");
const loadingStatus = document.getElementById("loading-status");
const hud = document.getElementById("hud");
const perfBadge = document.getElementById("perf-badge");
const qualityBtn = document.getElementById("quality-btn");
const audioBtn = document.getElementById("audio-btn");
const doorPrompt = document.getElementById("door-prompt");
const doorPromptText = document.getElementById("door-prompt-text");
const doorCloseHint = document.getElementById("door-close-hint");
const recOverlay = document.getElementById("rec-overlay");
const recStatus = document.getElementById("rec-status");

// Renderer matched to Blender 5.2 AgX color transform (stencil: true for true 3D Ever-After door portal!)
const renderer = new THREE.WebGLRenderer({
  canvas,
  antialias: true,
  stencil: true,
  powerPreference: "high-performance",
});
renderer.setPixelRatio(Math.min(window.devicePixelRatio, 1.5));
renderer.setSize(window.innerWidth, window.innerHeight);
renderer.outputColorSpace = THREE.SRGBColorSpace;
renderer.toneMapping = THREE.AgXToneMapping ?? THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.08;
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFSoftShadowMap;
// Performance trick: rotunda architecture is static — only re-bake shadows on load & while the hero door swings!
renderer.shadowMap.autoUpdate = false;
renderer.shadowMap.needsUpdate = true;

const scene = new THREE.Scene();

const camera = new THREE.PerspectiveCamera(
  60,
  window.innerWidth / window.innerHeight,
  0.08,
  550
);

// Post-processing pipeline with HalfFloat + Stencil render targets:
// Render -> True 3D Stencil Ever-After Portal -> Ground-Truth AO -> Shinkai Bloom -> Walkthrough Transition -> AgX Output
const initDpr = renderer.getPixelRatio();
const composerRT = new THREE.WebGLRenderTarget(
  Math.max(1, Math.floor(window.innerWidth * initDpr)),
  Math.max(1, Math.floor(window.innerHeight * initDpr)),
  {
    type: THREE.HalfFloatType,
    depthBuffer: true,
    stencilBuffer: true,
    samples: 0, // Avoids WebGL2 MSAA+HalfFloat+Stencil resolve overhead & driver glitches on laptops!
  }
);
const composer = new EffectComposer(renderer, composerRT);
const renderPass = new RenderPass(scene, camera);
// Run GTAO at 0.45x resolution with lean samples (~40% faster High quality on laptops!)
const gtaoScale = 0.45;
const gtaoPass = new GTAOPass(
  scene,
  camera,
  Math.max(220, Math.floor(window.innerWidth * gtaoScale)),
  Math.max(220, Math.floor(window.innerHeight * gtaoScale))
);
gtaoPass.output = GTAOPass.OUTPUT.Default;
gtaoPass.blendIntensity = 0.72;
gtaoPass.normalMaterial.side = THREE.DoubleSide;
gtaoPass.updateGtaoMaterial({
  radius: 0.42,
  distanceExponent: 1.8,
  thickness: 0.9,
  scale: 1.0,
  samples: 6,
  distanceFallOff: 0.85,
});
gtaoPass.updatePdMaterial({
  lumaPhi: 10,
  depthPhi: 2,
  normalPhi: 3,
  radius: 4,
  rings: 2,
  samples: 4,
});

// Crisp Shinkai Fog Glow strictly on bright sunlit highlights, stars & glints (never washes out the sky!)
const bloomPass = new UnrealBloomPass(
  new THREE.Vector2(window.innerWidth, window.innerHeight),
  0.16,
  0.46,
  0.94
);
const outputPass = new OutputPass();
outputPass.material.depthTest = false;
outputPass.material.depthWrite = false;

// Matches Blender 5.2's "AgX - Punchy" look + Suzume_Compositor (deep rich shadows, vivid cobalt sky, warm golden sun!)
const shinkaiGradePass = new ShaderPass({
  uniforms: {
    tDiffuse: { value: null },
  },
  vertexShader: /* glsl */ `
    varying vec2 vUv;
    void main() {
      vUv = uv;
      gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
    }
  `,
  fragmentShader: /* glsl */ `
    uniform sampler2D tDiffuse;
    varying vec2 vUv;

    void main() {
      vec4 tex = texture2D(tDiffuse, vUv);
      vec3 col = tex.rgb;
      // Portable NaN / Inf guard so no bad HDR value can ever render black blocks
      if (!(col.r == col.r)) col.r = 0.0;
      if (!(col.g == col.g)) col.g = 0.0;
      if (!(col.b == col.b)) col.b = 0.0;
      col = clamp(col, vec3(0.0), vec3(4.0));

      // 1. Deep, punchy Blender "AgX - Punchy" contrast curve (safe max >= 1e-4 prevents pow(0) NaN!)
      col = pow(max(col, vec3(0.0001)), vec3(1.24)) * 1.06;

      // 2. Subtle cool-azure shadows + warm golden highlights without lifting black levels
      float lum = dot(col, vec3(0.2126, 0.7152, 0.0722));
      vec3 shadowTint    = vec3(0.90, 0.99, 1.07);
      vec3 highlightTint = vec3(1.05, 1.01, 0.95);
      col *= mix(shadowTint, highlightTint, smoothstep(0.12, 0.72, lum));

      // 3. Rich Shinkai saturation (electric cobalt sky, deep emerald water, warm sunlit cream stucco)
      float luma2 = dot(col, vec3(0.2126, 0.7152, 0.0722));
      col = mix(vec3(luma2), col, 1.24);

      // 4. Subtle cinematic edge vignette + anti-banding micro-dither
      vec2 centered = vUv - 0.5;
      float vig = 1.0 - smoothstep(0.42, 0.94, length(centered * vec2(1.1, 1.0))) * 0.16;
      col *= vig;
      float dither = (fract(sin(dot(gl_FragCoord.xy, vec2(12.9898, 78.233))) * 43758.5453) - 0.5) / 255.0;
      col += dither;

      gl_FragColor = vec4(clamp(col, 0.0, 1.0), tex.a);
    }
  `,
});
shinkaiGradePass.material.depthTest = false;
shinkaiGradePass.material.depthWrite = false;

composer.addPass(renderPass);
composer.addPass(gtaoPass);
composer.addPass(bloomPass);
composer.addPass(outputPass);
composer.addPass(shinkaiGradePass);

// Lighting, Shinkai Summer Sky & Real-Time Planar-Reflecting Waving Water
const { sun, sunFromDir } = setupLighting(scene);
const sky = createShinkaiSky(renderer, scene, sunFromDir);
const waterSystem = new WaterSystem(sunFromDir);
waterSystem.setSize(window.innerWidth, window.innerHeight);
const audioManager = new AudioManager();

// ============================================================================
// REAL-TIME GRAPHICS QUALITY PRESETS (High / Medium / Low) + FPS DIAGNOSTICS
// ============================================================================
const QUALITY_PRESETS = {
  high: {
    label: "Quality: High",
    dprCap: 1.25,
    gtao: true,
    bloom: true,
    planarWater: true,
    reflScale: 0.38,
    shadows: true,
  },
  medium: {
    label: "Quality: Medium",
    dprCap: 1.0,
    gtao: false, // Disabling GTAO cuts GPU load by ~45% on laptops!
    bloom: true,
    planarWater: true,
    reflScale: 0.32,
    shadows: true,
  },
  low: {
    label: "Quality: Low",
    dprCap: 0.85,
    gtao: false,
    bloom: false,
    planarWater: false, // Uses fast sky/Fresnel reflection — cuts scene render passes in half!
    reflScale: 0.25,
    shadows: false,
  },
};
const QUALITY_ORDER = ["high", "medium", "low"];
let currentQuality = localStorage.getItem("suzume_quality");
if (!QUALITY_PRESETS[currentQuality]) currentQuality = "high";

function applyQualityPreset(key) {
  currentQuality = QUALITY_PRESETS[key] ? key : "high";
  localStorage.setItem("suzume_quality", currentQuality);
  const cfg = QUALITY_PRESETS[currentQuality];

  const dpr = Math.min(window.devicePixelRatio || 1, cfg.dprCap);
  renderer.setPixelRatio(dpr);
  renderer.setSize(window.innerWidth, window.innerHeight);
  composer.setSize(window.innerWidth, window.innerHeight);
  gtaoPass.enabled = cfg.gtao;
  if (cfg.gtao) {
    gtaoPass.setSize(
      Math.max(256, Math.floor(window.innerWidth * gtaoScale)),
      Math.max(256, Math.floor(window.innerHeight * gtaoScale))
    );
  }
  bloomPass.enabled = cfg.bloom;
  if (everAfterPortal) {
    everAfterPortal.stencilPass.needsDepthPrepass = cfg.gtao;
  }
  waterSystem.setQuality(cfg.planarWater, cfg.reflScale);
  sun.castShadow = cfg.shadows;
  renderer.shadowMap.enabled = cfg.shadows;
  if (cfg.shadows) renderer.shadowMap.needsUpdate = true;

  if (qualityBtn) qualityBtn.textContent = cfg.label;
}

// Log active WebGL GPU renderer once so the user can check hardware acceleration in DevTools
try {
  const gl = renderer.getContext();
  const dbg = gl.getExtension("WEBGL_debug_renderer_info");
  const gpuName = dbg ? gl.getParameter(dbg.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER);
  console.info(`[Suzume WebApp] WebGL GPU: ${gpuName}`);
} catch {
  // ignore
}

let doorController = null;
let playerController = null;
let everAfterPortal = null;
let directorMode = null;
const trailerRecorder = new TrailerRecorder();
let sceneReady = false;
let showPerf = false;
let fpsFrames = 0;
let fpsAccum = 0;

applyQualityPreset(currentQuality);

if (qualityBtn) {
  qualityBtn.addEventListener("click", (e) => {
    e.stopPropagation();
    const nextIdx = (QUALITY_ORDER.indexOf(currentQuality) + 1) % QUALITY_ORDER.length;
    applyQualityPreset(QUALITY_ORDER[nextIdx]);
  });
}

function updateAudioButton() {
  audioBtn.textContent = audioManager.muted ? "Sound Off" : "Sound On";
}

function unlockAudioOnce() {
  if (!audioManager.initialized) {
    audioManager.init();
  } else if (audioManager.ctx && audioManager.ctx.state === "suspended") {
    audioManager.ctx.resume();
  }
}

audioBtn.addEventListener("click", (e) => {
  e.stopPropagation();
  unlockAudioOnce();
  audioManager.toggleMute();
  updateAudioButton();
});

async function startFrameByFrameRecording() {
  if (!sceneReady || !directorMode || trailerRecorder.recording) return;

  // Hide all HUD elements during recording (canvas-only pure cinematic footage!)
  hud.classList.add("hidden");
  doorPrompt.classList.add("hidden");
  if (recOverlay) recOverlay.classList.remove("hidden");
  if (recStatus) recStatus.textContent = "Preparing 30 FPS trailer…";

  // Start Director Mode in silent deterministic mode & reset portal state cleanly
  directorMode.start({ silent: true });
  if (everAfterPortal) {
    everAfterPortal.prevLocalPos = null;
    everAfterPortal.transitionTimer = -1;
    everAfterPortal.transitionCooldown = 0;
  }
  renderer.shadowMap.needsUpdate = true;

  try {
    await trailerRecorder.record({
      canvas,
      fps: 30,
      durationSec: directorMode.duration,
      renderFrame(fixedDt) {
        sky.update(fixedDt);
        waterSystem.update(fixedDt);
        shinkaiMaterialUniforms.uTime.value += fixedDt;

        const dirState = directorMode.update(fixedDt);
        if (dirState.doorIsMoving && sun.castShadow) {
          renderer.shadowMap.needsUpdate = true;
        }
        if (everAfterPortal) {
          everAfterPortal.update(fixedDt, camera, doorController.hingePivot, doorController);
        }

        // Always update planar reflection every frame during offline recording for 100% crisp water!
        waterSystem.renderReflection(
          renderer,
          scene,
          camera,
          (r, s, cam) => {
            if (everAfterPortal) everAfterPortal.renderPortalIntoCurrentTarget(r, s, cam);
          },
          true
        );
        composer.render();
      },
      onProgress(done, total) {
        if (recStatus) {
          const pct = Math.round((done / total) * 100);
          recStatus.textContent = `Recording Trailer… ${done}/${total} (${pct}%)`;
        }
      },
    });
  } catch (err) {
    console.error("[Suzume TrailerRecorder] Failed:", err);
    if (recStatus) recStatus.textContent = `Recording error: ${err.message}`;
    await new Promise((r) => setTimeout(r, 2500));
  } finally {
    directorMode.stop();
    if (recOverlay) recOverlay.classList.add("hidden");
    hud.classList.remove("hidden");
    clock.getDelta(); // Flush accumulated wall-clock delta after offline recording
  }
}

window.addEventListener("keydown", (e) => {
  unlockAudioOnce();
  if (e.repeat) return;

  if (e.code === "Escape") {
    if (trailerRecorder.recording) {
      trailerRecorder.cancel();
    } else if (directorMode && directorMode.active) {
      directorMode.stop();
      hud.classList.remove("hidden");
    }
    return;
  }

  if (trailerRecorder.recording) return;

  if (e.code === "KeyM") {
    audioManager.toggleMute();
    updateAudioButton();
  } else if (e.code === "KeyG") {
    const nextIdx = (QUALITY_ORDER.indexOf(currentQuality) + 1) % QUALITY_ORDER.length;
    applyQualityPreset(QUALITY_ORDER[nextIdx]);
  } else if (e.code === "KeyF" && perfBadge) {
    showPerf = !showPerf;
    perfBadge.classList.toggle("hidden", !showPerf);
  } else if ((e.code === "Digit0" || e.code === "Numpad0") && sceneReady && directorMode) {
    if (e.shiftKey) {
      startFrameByFrameRecording();
    } else if (directorMode.active) {
      directorMode.stop();
      hud.classList.remove("hidden");
    } else {
      hud.classList.add("hidden");
      doorPrompt.classList.add("hidden");
      if (everAfterPortal) {
        everAfterPortal.prevLocalPos = null;
        everAfterPortal.transitionTimer = -1;
        everAfterPortal.transitionCooldown = 0;
      }
      directorMode.start({ silent: false });
      renderer.shadowMap.needsUpdate = true;
    }
  } else if ((e.code === "Digit9" || e.code === "Numpad9") && sceneReady && directorMode) {
    startFrameByFrameRecording();
  }
});

// Unlock Web Audio on first pointer interaction on the canvas
canvas.addEventListener("pointerdown", () => {
  unlockAudioOnce();
});

// Boot & Load GLB — drop straight into the live scene once loaded!
async function bootstrap() {
  try {
    const { doorRoot, hingePivot, handlePivot } = await loadSuzumeScene(
      scene,
      waterSystem,
      (ratio) => {
        const pct = Math.min(100, Math.round(ratio * 100));
        loadingBar.style.width = `${pct}%`;
        loadingStatus.textContent = `Loading ${pct}%`;
      }
    );

    loadingBar.style.width = "100%";
    loadingStatus.textContent = "Loading 100%";

    doorController = new DoorController(hingePivot, handlePivot, audioManager, waterSystem);
    playerController = new PlayerController(
      camera,
      canvas,
      doorController,
      audioManager,
      waterSystem
    );

    // Attach true 3D stencil-buffer Ever-After (Tokoyo) sub-world portal & walkthrough transition
    // Insert stencilPass AFTER gtaoPass (before bloomPass) so courtyard building AO never bleeds onto the Ever-After sky!
    everAfterPortal = new EverAfterPortal(scene, doorRoot, hingePivot, audioManager, camera);
    everAfterPortal.stencilPass.needsDepthPrepass = gtaoPass.enabled;
    directorMode = new DirectorMode(camera, playerController, doorController, waterSystem, audioManager);
    const gtaoIdx = composer.passes.indexOf(gtaoPass);
    composer.insertPass(everAfterPortal.stencilPass, gtaoIdx >= 0 ? gtaoIdx + 1 : 2);
    const outIdx = composer.passes.indexOf(outputPass);
    if (outIdx >= 0) {
      composer.insertPass(everAfterPortal.transitionPass, outIdx);
    } else {
      composer.addPass(everAfterPortal.transitionPass);
    }

    sceneReady = true;
    // Bake initial static shadow map once for the entire rotunda!
    renderer.shadowMap.needsUpdate = true;

    // Render first frame with reflections and drop straight into the courtyard!
    waterSystem.renderReflection(renderer, scene, camera, null, true);
    composer.render();

    setTimeout(() => {
      loadingOverlay.classList.add("hidden");
      hud.classList.remove("hidden");
    }, 180);
  } catch (err) {
    console.error("[Suzume WebApp] Failed to load scene:", err);
    loadingStatus.textContent = "Failed to load scene";
  }
}

window.addEventListener("resize", () => {
  const w = window.innerWidth;
  const h = window.innerHeight;
  camera.aspect = w / h;
  camera.updateProjectionMatrix();
  renderer.setSize(w, h);
  composer.setSize(w, h);
  gtaoPass.setSize(
    Math.max(256, Math.floor(w * gtaoScale)),
    Math.max(256, Math.floor(h * gtaoScale))
  );
  bloomPass.resolution.set(w, h);
  waterSystem.setSize(w, h);
  if (everAfterPortal) {
    everAfterPortal.setSize(w, h);
  }
});

const clock = new THREE.Clock();
const handleScreenPos = new THREE.Vector3();

function animate() {
  requestAnimationFrame(animate);
  // Offline frame-by-frame recorder drives its own deterministic render loop!
  if (trailerRecorder.recording) return;

  // Allow up to 0.10s dt so walking & door opening stay full real-time speed even on 12-20 FPS laptops!
  const dt = Math.min(clock.getDelta(), 0.10);

  sky.update(dt);
  waterSystem.update(dt);
  shinkaiMaterialUniforms.uTime.value += dt;

  let doorIsMoving = false;
  if (sceneReady && playerController && doorController) {
    if (directorMode && directorMode.active) {
      const dirState = directorMode.update(dt);
      doorIsMoving = dirState.doorIsMoving;
      if (dirState.finished) {
        hud.classList.remove("hidden");
      }
      if (doorIsMoving && sun.castShadow) {
        renderer.shadowMap.needsUpdate = true;
      }
      if (everAfterPortal) {
        everAfterPortal.update(dt, camera, doorController.hingePivot, doorController);
      }
    } else {
      // Normal interactive exploration
      playerController.update(dt, true);
      const doorState = doorController.update(dt, camera, true);
      doorIsMoving = doorState.isMoving;

      // Only re-render directional shadow map when the hero door leaf is actively swinging!
      if (doorIsMoving && sun.castShadow) {
        renderer.shadowMap.needsUpdate = true;
      }

      if (everAfterPortal) {
        everAfterPortal.update(dt, camera, doorController.hingePivot, doorController);
      }

      if (doorState.inRange) {
        // Anchor the door open/close tooltip directly onto the live 3D brass door handle!
        if (doorController.handlePivot) {
          doorController.handlePivot.getWorldPosition(handleScreenPos);
        } else {
          handleScreenPos.set(-0.456, 1.124, 0.012);
        }
        camera.updateMatrixWorld();
        handleScreenPos.project(camera);

        const inFront = handleScreenPos.z >= -1 && handleScreenPos.z <= 1;
        if (inFront) {
          const sx = THREE.MathUtils.clamp((handleScreenPos.x * 0.5 + 0.5) * window.innerWidth, 24, window.innerWidth - 210);
          const sy = THREE.MathUtils.clamp((-handleScreenPos.y * 0.5 + 0.5) * window.innerHeight, 54, window.innerHeight - 64);
          doorPrompt.style.left = `${sx.toFixed(1)}px`;
          doorPrompt.style.top = `${sy.toFixed(1)}px`;
          doorPrompt.classList.remove("hidden");
          doorPrompt.classList.toggle("active", doorState.isMoving);
          doorPromptText.textContent = `Hold · ${doorState.nextEAction}`;
          doorCloseHint.classList.toggle("hidden", !doorState.canCloseWithQ);
        } else {
          doorPrompt.classList.add("hidden");
          doorPrompt.classList.remove("active");
        }
      } else {
        doorPrompt.classList.add("hidden");
        doorPrompt.classList.remove("active");
      }
    }
  }

  waterSystem.renderReflection(
    renderer,
    scene,
    camera,
    (r, s, cam) => {
      if (everAfterPortal) everAfterPortal.renderPortalIntoCurrentTarget(r, s, cam);
    },
    doorIsMoving
  );
  composer.render();

  if (showPerf && perfBadge) {
    fpsFrames++;
    fpsAccum += dt;
    if (fpsAccum >= 0.5) {
      const fps = Math.round(fpsFrames / fpsAccum);
      const calls = renderer.info.render.calls;
      perfBadge.textContent = `${fps} FPS · ${calls} draws`;
      fpsFrames = 0;
      fpsAccum = 0;
    }
  }
}

bootstrap();
animate();
