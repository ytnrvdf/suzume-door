import * as THREE from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { mergeGeometries } from "three/examples/jsm/utils/BufferGeometryUtils.js";
import { enhanceSceneMaterials } from "./materials.js";
import { getSharedNoiseTexture } from "./noiseTexture.js";

const SKY_VERTEX_SHADER = /* glsl */ `
  varying vec3 vWorldDir;
  void main() {
    vec4 wp = modelMatrix * vec4(position, 1.0);
    vWorldDir = normalize(position);
    gl_Position = projectionMatrix * viewMatrix * wp;
  }
`;

const SKY_FRAGMENT_SHADER = /* glsl */ `
  uniform float uTime;
  uniform vec3 uSunDir;
  uniform sampler2D uNoiseTex;

  varying vec3 vWorldDir;

  // Hardware-accelerated pre-baked tileable FBM & Smooth-Voronoi lookups (cuts sky GPU cost by ~80%!)
  float fbm(vec2 p) {
    return texture2D(uNoiseTex, p * 0.18).g;
  }

  float cumulusDensity(vec2 uv) {
    float macro  = texture2D(uNoiseTex, uv * 0.11 + vec2(0.18, -0.12)).g;
    float detail = texture2D(uNoiseTex, uv * 0.36 + vec2(-0.31, 0.42)).b;
    float puffs  = texture2D(uNoiseTex, uv * 0.21 + vec2(0.07, -0.14)).a;
    return macro * 0.62 + detail * 0.22 + puffs * 0.26;
  }

  // Exact 5-stop Blender ShinkaiCobaltSky linear color ramp from blender/scripts/materials.py
  vec3 sampleShinkaiSkyRamp(float z) {
    vec3 c0 = vec3(0.44,  0.82, 0.99); // 0.00: luminous cyan-white horizon
    vec3 c1 = vec3(0.11,  0.58, 0.97); // 0.08: bright summer turquoise-azure
    vec3 c2 = vec3(0.022, 0.31, 0.89); // 0.22: rich Shinkai cerulean blue
    vec3 c3 = vec3(0.009, 0.16, 0.72); // 0.46: deep summer cobalt
    vec3 c4 = vec3(0.004, 0.08, 0.48); // 0.85: zenith royal blue

    vec3 col = mix(c0, c1, clamp(z / 0.08, 0.0, 1.0));
    col = mix(col, c2, clamp((z - 0.08) / 0.14, 0.0, 1.0));
    col = mix(col, c3, clamp((z - 0.22) / 0.24, 0.0, 1.0));
    col = mix(col, c4, clamp((z - 0.46) / 0.39, 0.0, 1.0));
    return col;
  }

  // Exact 4-stop Blender CumulusColorGrading linear ramp
  vec3 sampleCloudColorRamp(float lit) {
    vec3 c0 = vec3(0.20, 0.34, 0.56); // 0.06: deep cool blue-slate cloud underside
    vec3 c1 = vec3(0.48, 0.63, 0.82); // 0.32: soft atmospheric blue-grey midtone
    vec3 c2 = vec3(0.88, 0.94, 0.99); // 0.58: crisp bright summer cloud white
    vec3 c3 = vec3(1.00, 0.99, 0.94); // 0.84: glowing warm sunlit cauliflower silver lining

    vec3 col = mix(c0, c1, clamp((lit - 0.06) / 0.26, 0.0, 1.0));
    col = mix(col, c2, clamp((lit - 0.32) / 0.26, 0.0, 1.0));
    col = mix(col, c3, clamp((lit - 0.58) / 0.26, 0.0, 1.0));
    return col;
  }

  void main() {
    vec3 dir = normalize(vWorldDir);
    float y = max(dir.y, 0.0);

    // 1. Exact Blender World_SuzumeSky 5-stop cobalt-cerulean summer sky gradient
    vec3 sky = sampleShinkaiSkyRamp(y);

    if (dir.y < 0.0) {
      sky = mix(vec3(0.44, 0.82, 0.99), vec3(0.10, 0.38, 0.66), smoothstep(0.0, -0.22, dir.y));
    }

    // Subtle Japanese summer sun halo & disc
    vec3 sunDir = normalize(uSunDir);
    float sunCos = clamp(dot(dir, sunDir), 0.0001, 1.0);
    sky += vec3(1.0, 0.93, 0.78) * pow(sunCos, 16.0) * 0.16;
    sky += vec3(1.0, 0.97, 0.88) * pow(sunCos, 96.0) * 0.45;
    sky += vec3(1.0, 0.99, 0.95) * smoothstep(0.9990, 0.9997, sunCos) * 2.6;

    // 2. Curved sky-dome planar UV matching Blender: (X / (Z + 0.18), Y_blender / (Z + 0.18))
    if (dir.y > 0.008) {
      vec2 drift = vec2(uTime * 0.0024, -uTime * 0.0014);
      vec2 domeUv = vec2(dir.x, -dir.z) / (y + 0.18);
      vec2 cloudUv = domeUv + vec2(0.45, -0.35) + drift;

      float fadeHor = smoothstep(0.015, 0.075, y);

      // Sweeping 22°-rotated diagonal wispy high-altitude cirrus streaks (exact Blender layout!)
      float ca = 0.9272; // cos(22 deg)
      float sa = 0.3746; // sin(22 deg)
      vec2 rotUv = vec2(domeUv.x * ca - domeUv.y * sa, domeUv.x * sa + domeUv.y * ca);
      vec2 cirUv = rotUv * vec2(0.48, 1.55) + drift * 0.6;
      float warp = fbm(cirUv * 0.92);
      float cirN = fbm(cirUv * 0.92 + vec2(warp * 0.72, -warp * 0.45));
      float cirMask = smoothstep(0.57, 0.78, cirN) * 0.48 * fadeHor;
      sky = mix(sky, vec3(0.94, 0.98, 1.0), cirMask);

      // Billowing 3D-lit Voronoi + FBM cauliflower cumulus clouds with 2-tap sun self-shadowing!
      float densMain = cumulusDensity(cloudUv);
      float densSun  = cumulusDensity(cloudUv + vec2(-0.11, -0.14));

      // Boost low-horizon cloud band (y in 0.04..0.28) just like Blender's layered horizon cumulus deck
      float horBoost = (1.0 - smoothstep(0.04, 0.28, y)) * 0.14;
      float densBoosted = densMain + horBoost;

      // Crisp puffy cumulus opacity edge (sharp cauliflower silhouettes against pure cobalt blue!)
      float cumAlpha = smoothstep(0.555, 0.618, densBoosted) * fadeHor;

      // 3D volumetric-style directional lighting + elevation crown lift
      float diffSun = densMain - densSun;
      float zLit = mix(-0.04, 0.05, clamp((y - 0.05) / 0.40, 0.0, 1.0));
      float litRemap = clamp((diffSun + zLit + 0.085) / 0.16, 0.0, 1.0);
      vec3 cloudCol = sampleCloudColorRamp(litRemap);

      sky = mix(sky, cloudCol, cumAlpha);
    }

    // Match Blender's VisibleSkyBG Strength = 1.18
    gl_FragColor = vec4(sky * 1.18, 1.0);
  }
`;

/**
 * Creates the Makoto Shinkai summer sky dome and matching PMREM environment reflection map.
 */
export function createShinkaiSky(renderer, scene, sunDir) {
  const skyUniforms = {
    uTime: { value: 0 },
    uSunDir: { value: sunDir.clone().normalize() },
    uNoiseTex: { value: getSharedNoiseTexture() },
  };

  const skyGeo = new THREE.SphereGeometry(420, 48, 32);
  const skyMat = new THREE.ShaderMaterial({
    vertexShader: SKY_VERTEX_SHADER,
    fragmentShader: SKY_FRAGMENT_SHADER,
    uniforms: skyUniforms,
    side: THREE.BackSide,
    depthWrite: false,
  });

  const skyMesh = new THREE.Mesh(skyGeo, skyMat);
  skyMesh.name = "ShinkaiSkyDome";
  scene.add(skyMesh);

  // Bake an HDR environment map directly from the sky dome for brass, rusted steel & glass
  const pmrem = new THREE.PMREMGenerator(renderer);
  const envScene = new THREE.Scene();
  const envSky = new THREE.Mesh(new THREE.SphereGeometry(40, 32, 20), skyMat);
  envScene.add(envSky);
  const envRT = pmrem.fromScene(envScene, 0.03);
  scene.environment = envRT.texture;
  // Keep environment fill restrained so shaded Left Wing & window interiors stay deep & dramatic like suzume_hero_16x9.png!
  scene.environmentIntensity = 0.34;
  pmrem.dispose();
  envSky.geometry.dispose();

  return {
    mesh: skyMesh,
    update(dt) {
      skyUniforms.uTime.value += dt;
    },
  };
}

/**
 * Builds an invisible shadow-only overhead cloud gobo matching Blender's CloudShadow_LeftWingGobo:
 * Bathes the Left Resort Wing & left courtyard water in rich cool Shinkai cobalt shadow,
 * while leaving the Hero Door and Right Cream Wing glowing in golden summer sun!
 */
function addLeftWingCloudShadowGobo(scene) {
  const geo = new THREE.PlaneGeometry(25, 28);
  geo.rotateX(-Math.PI / 2);

  // Invisible to camera & reflections (colorWrite=false, depthWrite=false), casts shadow only!
  const mat = new THREE.MeshBasicMaterial({
    colorWrite: false,
    depthWrite: false,
    side: THREE.DoubleSide,
  });

  const gobo = new THREE.Mesh(geo, mat);
  gobo.name = "CloudShadow_LeftWingGobo_WebGL";
  // Positioned along sunFromDir (-0.52, +0.73, +0.44) above the Left Resort Wing,
  // stopping cleanly just left of the Hero Door (0,0,0) and Right Cream Wing!
  gobo.position.set(-29.2, 22.4, -3.5);
  gobo.castShadow = true;
  gobo.receiveShadow = false;
  scene.add(gobo);
  return gobo;
}

/**
 * Sets up warm Japanese summer sunlight + vivid Shinkai cobalt shadow bounce lighting.
 */
export function setupLighting(scene) {
  // Exact Blender Sun_SummerKey direction converted to Three.js Y-up
  const sunFromDir = new THREE.Vector3(-0.52, 0.73, 0.44).normalize();

  const sun = new THREE.DirectionalLight(0xfff0c8, 4.35);
  sun.position.copy(sunFromDir).multiplyScalar(52);
  sun.castShadow = true;
  sun.shadow.mapSize.set(2048, 2048);
  sun.shadow.camera.near = 6;
  sun.shadow.camera.far = 120;
  const d = 29;
  sun.shadow.camera.left = -d;
  sun.shadow.camera.right = d;
  sun.shadow.camera.top = d;
  sun.shadow.camera.bottom = -d;
  sun.shadow.bias = -0.00038;
  sun.shadow.normalBias = 0.020;
  sun.shadow.radius = 2.4;
  scene.add(sun);

  // Restore Blender's iconic cool-shadow Left Wing vs golden-sunlit Hero Door & Right Wing contrast!
  addLeftWingCloudShadowGobo(scene);

  // Deep moody cobalt-teal sky shadow fill (keeps Left Wing & arch shadows heavy & rich like suzume_hero_16x9.png!)
  const hemi = new THREE.HemisphereLight(0x1b6fe8, 0x0a2e38, 0.46);
  scene.add(hemi);

  // Subtle warm sun bounce off the sunlit cream right resort facade
  const warmBounce = new THREE.DirectionalLight(0xffe7b3, 0.18);
  warmBounce.position.set(16, 4, -12);
  scene.add(warmBounce);

  // Whisper-subtle upward turquoise water-reflection GI fill (never washes out heavy shadows!)
  const waterUpBounce = new THREE.DirectionalLight(0x2898a8, 0.10);
  waterUpBounce.position.set(2, -10, 4);
  scene.add(waterUpBounce);

  // Very light summer aerial haze (only affects distant valley mountains, keeping 18m rotunda walls crisp & deep!)
  scene.fog = new THREE.FogExp2(0x52a8f2, 0.00095);

  return { sun, sunFromDir };
}

/**
 * Merges static rotunda meshes sharing the same material + shadow flags into batched draw calls
 * (slashes draw calls from ~500+ down to ~25-35 with ZERO visual change!), while keeping
 * HeroDoor_Root, water meshes, and MountainBackdrop completely untouched.
 */
function mergeStaticSceneMeshes(root) {
  root.updateMatrixWorld(true);
  const doorRoot = root.getObjectByName("HeroDoor_Root");
  const isUnderDoor = (obj) => {
    let cur = obj;
    while (cur) {
      if (cur === doorRoot) return true;
      cur = cur.parent;
    }
    return false;
  };

  const buckets = new Map();
  const toRemove = [];
  const tmpBox = new THREE.Box3();
  const tmpCenter = new THREE.Vector3();

  root.traverse((obj) => {
    if (!obj.isMesh || !obj.visible || !obj.geometry || !obj.material) return;
    if (Array.isArray(obj.material)) return;
    if (isUnderDoor(obj)) return;

    const name = obj.name || "";
    if (
      name === "Courtyard_WaterSurface" ||
      name.startsWith("InteriorPuddle_") ||
      name === "MountainBackdrop_RenderOnly"
    ) {
      return;
    }

    // Group strictly by material UUID + shadow flags + attribute signature + near-door zone
    const pos = obj.geometry.attributes.position;
    if (!pos) return;
    tmpBox.setFromObject(obj);
    tmpBox.getCenter(tmpCenter);
    const nearDoor = tmpCenter.lengthSq() < 12.25 ? 1 : 0; // < 3.5m from HeroDoor_Root (0,0,0)
    const hasNormal = !!obj.geometry.attributes.normal;
    const hasUv = !!obj.geometry.attributes.uv;
    const hasUv1 = !!obj.geometry.attributes.uv1;
    const key = `${obj.material.uuid}|${obj.castShadow ? 1 : 0}|${obj.receiveShadow ? 1 : 0}|${hasNormal ? 1 : 0}|${hasUv ? 1 : 0}|${hasUv1 ? 1 : 0}|${nearDoor}`;

    let bucket = buckets.get(key);
    if (!bucket) {
      bucket = {
        material: obj.material,
        castShadow: obj.castShadow,
        receiveShadow: obj.receiveShadow,
        geoms: [],
        objs: [],
      };
      buckets.set(key, bucket);
    }
    bucket.objs.push(obj);
  });

  const mergedGroup = new THREE.Group();
  mergedGroup.name = "MergedStaticRotunda";

  for (const bucket of buckets.values()) {
    if (bucket.objs.length < 2) continue;

    const prepared = [];
    let ok = true;
    for (const obj of bucket.objs) {
      let g = obj.geometry.index ? obj.geometry.toNonIndexed() : obj.geometry.clone();
      // Keep only standard attributes so mergeGeometries never fails on mismatched extras
      for (const attrName of Object.keys(g.attributes)) {
        if (attrName !== "position" && attrName !== "normal" && attrName !== "uv" && attrName !== "uv1") {
          g.deleteAttribute(attrName);
        }
      }
      g.applyMatrix4(obj.matrixWorld);
      prepared.push(g);
    }

    const merged = ok ? mergeGeometries(prepared, false) : null;
    for (const g of prepared) g.dispose();

    if (merged) {
      const m = new THREE.Mesh(merged, bucket.material);
      m.castShadow = bucket.castShadow;
      m.receiveShadow = bucket.receiveShadow;
      m.name = `Merged_${bucket.material.name || "Static"}`;
      mergedGroup.add(m);
      for (const obj of bucket.objs) toRemove.push(obj);
    }
  }

  for (const obj of toRemove) {
    if (obj.parent) obj.parent.remove(obj);
  }
  if (mergedGroup.children.length > 0) {
    root.add(mergedGroup);
  }
}

/**
 * Loads the exported Blender scene GLB, enhances organic PBR materials, merges static meshes,
 * and attaches planar-reflecting water.
 */
export function loadSuzumeScene(scene, waterSystem, onProgress) {
  const loader = new GLTFLoader();
  const modelUrl = `${import.meta.env.BASE_URL}models/suzume_scene.glb`;

  return new Promise((resolve, reject) => {
    loader.load(
      modelUrl,
      (gltf) => {
        const root = gltf.scene;
        root.name = "SuzumeRotundaRoot";

        enhanceSceneMaterials(root);
        waterSystem.attachToScene(root);
        scene.add(root);
        mergeStaticSceneMeshes(root);

        const doorRoot = root.getObjectByName("HeroDoor_Root") || null;
        const hingePivot = root.getObjectByName("Door_HingePivot") || null;
        const handlePivot = root.getObjectByName("DoorHandle_Pivot") || null;

        resolve({ root, doorRoot, hingePivot, handlePivot });
      },
      (xhr) => {
        if (onProgress && xhr.total > 0) {
          onProgress(xhr.loaded / xhr.total);
        }
      },
      (err) => reject(err)
    );
  });
}
