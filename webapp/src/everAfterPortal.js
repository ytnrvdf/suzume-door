import * as THREE from "three";
import { Pass } from "three/examples/jsm/postprocessing/Pass.js";
import { ShaderPass } from "three/examples/jsm/postprocessing/ShaderPass.js";
import { getSharedNoiseTexture } from "./noiseTexture.js";
import { shinkaiMaterialUniforms } from "./materials.js";

// Exact inner doorframe aperture matching blender/scripts/geometry_door.py
// (Three.js Y-up: front of door faces +Z, door leaf swings inward into -Z)
const APERTURE_W = 1.036;
const APERTURE_H = 2.224;
const THRESHOLD_Y = 0.080; // Top of DoorFrame_Threshold (z0=0.032 + thresh_h=0.048)
const PORTAL_CENTER_Y = THRESHOLD_Y + APERTURE_H * 0.5; // 1.192
const PORTAL_Z = 0.036; // Flush right behind front rabbet stop (+0.042)

const OPEN_THRESHOLD_RAD = 0.04;
const DOOR_LEAF_LAYER = 2;
const DOOR_OCCLUDER_LAYER = 3;

function mulberry32(seed) {
  let a = seed >>> 0;
  return function () {
    a |= 0;
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function gaussRng(rng) {
  const u1 = Math.max(1e-6, rng());
  const u2 = rng();
  return Math.sqrt(-2.0 * Math.log(u1)) * Math.cos(Math.PI * 2 * u2);
}

// Low gently sloping twilight meadow valley height (flush with sill base -> blends into painted hills!)
function blenderMeadowHeight(wx, distOut, sideSign) {
  const slopeDown = distOut * 0.055;
  const rollAmp = Math.min(1.0, Math.max(0.0, (distOut - 1.5) / 14.0));
  const farDip = Math.max(0.0, (distOut - 18.0) / 22.0) * 1.8;
  const phase = sideSign > 0 ? 0.5 : -0.9;
  const hills =
    0.15 * Math.sin(wx * 0.18 + phase) * Math.cos(distOut * 0.14) +
    0.10 * Math.sin(distOut * 0.22 - 0.8);
  return THRESHOLD_Y - 0.068 - slopeDown + rollAmp * hills - farDip;
}

// ============================================================================
// 1. BLENDER-MATCHED 3D CURVED EVER-AFTER SKY PANORAMA DOME (R = 45m)
//    - Eye-level doorway view (-18°..+18°) maps cleanly onto ever_after_world.png (v 0.0..0.96)
//    - Upper zenith (+18°..+75°) blends seamlessly into 3D procedural twilight indigo-magenta
//      nebula wisps + pinpoint starfield + big sparkling pulsating ~50° 4-point cross stars!
// ============================================================================
function buildBlenderSkyDomeGeometry(sideSign) {
  const isFront = sideSign > 0;
  const rDome = 45.0;
  const nAz = 48;
  const az0 = THREE.MathUtils.degToRad(2.0);
  const az1 = THREE.MathUtils.degToRad(178.0);

  const elUvRings = [];
  for (let k = 0; k <= 16; k++) {
    const f = k / 16.0;
    elUvRings.push([THREE.MathUtils.degToRad(-18.0 + 36.0 * f), 0.96 * f]);
  }
  for (let k = 1; k <= 6; k++) {
    const f = k / 6.0;
    elUvRings.push([THREE.MathUtils.degToRad(18.0 + 57.0 * f), 0.96 + 0.038 * f]);
  }

  const nEl = elUvRings.length;
  const positions = [];
  const uvs = [];
  const indices = [];

  for (let ie = 0; ie < nEl; ie++) {
    const [el, vUv] = elUvRings[ie];
    const ce = Math.cos(el);
    const se = Math.sin(el);
    for (let ia = 0; ia <= nAz; ia++) {
      const fu = ia / nAz;
      const az = az1 + (az0 - az1) * fu;
      // Blender (cos(az)*ce*R, sin(az)*ce*R, 1.2 + se*R) -> Three.js Y-up:
      // Front side extends into -Z; Back side mirrors to extend into +Z!
      const px = Math.cos(az) * ce * rDome * sideSign;
      const py = 1.2 + se * rDome;
      const pz = -Math.sin(az) * ce * rDome * sideSign;
      positions.push(px, py, pz);
      uvs.push(isFront ? fu : 1.0 - fu, vUv);
    }
  }

  const stride = nAz + 1;
  for (let ie = 0; ie < nEl - 1; ie++) {
    for (let ia = 0; ia < nAz; ia++) {
      const a = ie * stride + ia;
      const b = a + 1;
      const c = (ie + 1) * stride + ia + 1;
      const d = (ie + 1) * stride + ia;
      indices.push(a, b, c, a, c, d);
    }
  }

  const geo = new THREE.BufferGeometry();
  geo.setAttribute("position", new THREE.Float32BufferAttribute(positions, 3));
  geo.setAttribute("uv", new THREE.Float32BufferAttribute(uvs, 2));
  geo.setIndex(indices);
  return geo;
}

const EVER_AFTER_SKY_VERT = /* glsl */ `
  varying vec2 vUv;
  varying vec3 vLocalPos;
  void main() {
    vUv = uv;
    vLocalPos = position;
    gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
  }
`;

const EVER_AFTER_SKY_FRAG = /* glsl */ `
  uniform sampler2D uEverAfterTex;
  uniform sampler2D uNoiseTex;
  uniform float uTime;
  uniform float uSideSign; // +1.0 = front (-Z), -1.0 = back (+Z)

  varying vec2 vUv;
  varying vec3 vLocalPos;

  float hash12(vec2 p) {
    vec3 p3 = fract(vec3(p.xyx) * 0.1031);
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.x + p3.y) * p3.z);
  }

  vec3 crossStar(vec2 uv, vec2 center, float size, float phase, float speed, vec3 tint) {
    vec2 d = uv - center;
    d.x *= 1.777;
    float wave = 0.5 + 0.5 * sin(uTime * speed + phase);
    float shimmer = 0.84 + 0.16 * sin(uTime * (speed * 2.31) + phase * 1.8);
    float amp = (0.50 + 0.65 * wave) * shimmer;
    float s = size * (0.78 + 0.34 * wave);
    float ax = abs(d.x) / max(s, 1e-4);
    float ay = abs(d.y) / max(s, 1e-4);

    float spikeH = exp(-ay * 10.0) * exp(-ax * 1.45);
    float spikeV = exp(-ax * 10.0) * exp(-ay * 1.45);
    vec2 r45 = vec2(d.x + d.y, d.x - d.y) * 0.7071 / max(s, 1e-4);
    float diag = exp(-abs(r45.x) * 13.5) * exp(-abs(r45.y) * 4.0)
               + exp(-abs(r45.y) * 13.5) * exp(-abs(r45.x) * 4.0);
    float dist = length(d) / max(s, 1e-4);
    float core = exp(-dist * 5.0);
    float halo = exp(-dist * 1.45) * 0.38;

    float intensity = (spikeH + spikeV) * 0.98 + diag * 0.28 + core * 1.7 + halo;
    vec3 starCol = mix(tint, vec3(1.0, 0.99, 1.0), clamp(core * 0.85, 0.0, 1.0));
    return starCol * intensity * amp * 1.45;
  }

  // Big sparkling pulsating 4-point star in true spherical degrees (azDeg, elDeg) around ~50 deg!
  vec3 bigSparklingStar(vec2 azElDeg, vec2 centerDeg, float radiusDeg, float phase, float speed, vec3 tint) {
    vec2 d = azElDeg - centerDeg;
    d.x *= cos(radians(centerDeg.y));
    float wave = 0.5 + 0.5 * sin(uTime * speed + phase);
    float sparkleFlicker = 0.80 + 0.20 * sin(uTime * (speed * 2.75) + phase * 2.1);
    float amp = (0.48 + 0.72 * wave) * sparkleFlicker;

    float s = radiusDeg * (0.64 + 0.76 * wave);
    float ax = abs(d.x) / max(s, 1e-4);
    float ay = abs(d.y) / max(s, 1e-4);
    float spikeH = exp(-ay * 9.5) * exp(-ax * 1.18);
    float spikeV = exp(-ax * 9.5) * exp(-ay * 1.18);

    vec2 r45 = vec2(d.x + d.y, d.x - d.y) * 0.7071 / max(s, 1e-4);
    float diag = exp(-abs(r45.x) * 12.5) * exp(-abs(r45.y) * 3.1)
               + exp(-abs(r45.y) * 12.5) * exp(-abs(r45.x) * 3.1);

    float dist = length(d) / max(s, 1e-4);
    float core = exp(-dist * 5.2);
    float innerHalo = exp(-dist * 2.15) * 0.42;
    float outerHalo = exp(-dist * 1.05) * 0.14;

    float intensity = (spikeH + spikeV) * 1.05 + diag * 0.30 + core * 1.65 + innerHalo + outerHalo;
    vec3 starCol = mix(tint, vec3(1.0, 0.995, 1.0), clamp(core * 0.88 + (spikeH + spikeV) * 0.22, 0.0, 1.0));
    return starCol * intensity * amp * 1.02;
  }

  void main() {
    float isBack = step(0.0, -uSideSign);

    // 1. Sample Blender-mapped curved panorama UV of ever_after_world.png
    vec2 panoUv = vec2(clamp(vUv.x, 0.004, 0.996), clamp(vUv.y, 0.004, 0.996));
    vec3 panoCol = texture2D(uEverAfterTex, panoUv).rgb;

    // 2. Seamless 3D procedural twilight indigo-magenta nebula for the upper zenith (v > 0.78, matches materials.py!)
    vec3 dir = normalize(vLocalPos - vec3(0.0, 1.2, 0.0));
    float forwardZ = -dir.z * uSideSign;
    float sideX = dir.x * uSideSign;
    float az = atan(sideX, forwardZ);
    float el = asin(clamp(dir.y, -1.0, 1.0));
    vec2 azElDeg = vec2(degrees(az), degrees(el));

    vec2 nebUv = vec2(az * 0.22 + isBack * 0.37, el * 0.34);
    float n1 = texture2D(uNoiseTex, nebUv + vec2(uTime * 0.001, 0.0)).g;
    float n2 = texture2D(uNoiseTex, nebUv * 2.1 + vec2(n1 * 0.35, -n1 * 0.28)).b;
    float nebFac = clamp(n1 * 0.62 + n2 * 0.38, 0.0, 1.0);

    vec3 zDark = vec3(0.014, 0.028, 0.110);
    vec3 zMid  = vec3(0.048, 0.052, 0.195);
    vec3 zNeb  = isBack > 0.5 ? vec3(0.20, 0.09, 0.26) : vec3(0.165, 0.088, 0.275);
    vec3 zenithCol = mix(zDark, zMid, smoothstep(0.26, 0.58, nebFac));
    zenithCol = mix(zenithCol, zNeb, smoothstep(0.56, 0.86, nebFac));

    float zenBlend = smoothstep(0.76, 0.93, vUv.y);
    vec3 col = mix(panoCol, zenithCol, zenBlend);

    // Rich Shinkai twilight contrast (safe max >= 1e-4 prevents D3D11 pow(0) NaN!)
    col = pow(max(col, vec3(0.0001)), vec3(1.16)) * 1.16;
    if (isBack > 0.5) {
      vec3 duskShift = mix(vec3(1.08, 0.90, 1.15), vec3(0.88, 0.86, 1.14), smoothstep(0.0, 0.45, el));
      col *= duskShift;
    }

    // 3. Eye-level doorway 4-point cross stars + big sparkling ~50° celestial crown stars!
    float skyMask = smoothstep(0.42, 0.54, vUv.y);
    if (skyMask > 0.001) {
      vec3 stars = vec3(0.0);

      if (isBack < 0.5) {
        // Eye-level doorway cross stars (visible straight through the open door!)
        stars += crossStar(panoUv, vec2(0.435, 0.725), 0.028, 0.4, 1.35, vec3(0.86, 0.94, 1.00));
        stars += crossStar(panoUv, vec2(0.535, 0.810), 0.023, 1.9, 1.70, vec3(0.94, 0.88, 1.00));
        stars += crossStar(panoUv, vec2(0.355, 0.775), 0.020, 3.2, 1.55, vec3(0.82, 0.90, 1.00));
        stars += crossStar(panoUv, vec2(0.615, 0.715), 0.021, 4.7, 1.45, vec3(0.78, 0.95, 1.00));
        stars += crossStar(panoUv, vec2(0.490, 0.640), 0.017, 2.5, 1.95, vec3(0.90, 0.94, 1.00));
        stars += crossStar(panoUv, vec2(0.400, 0.655), 0.016, 5.4, 2.10, vec3(0.96, 0.88, 1.00));
        stars += crossStar(panoUv, vec2(0.575, 0.660), 0.015, 0.9, 1.80, vec3(0.80, 0.94, 1.00));

        // Big sparkling pulsating stars lowered into comfortable doorway view (9°..25° elevation!)
        stars += bigSparklingStar(azElDeg, vec2( -5.0, 14.5), 3.4, 0.3, 1.55, vec3(0.88, 0.95, 1.00));
        stars += bigSparklingStar(azElDeg, vec2(  9.0, 17.5), 3.1, 1.8, 1.85, vec3(0.95, 0.89, 1.00));
        stars += bigSparklingStar(azElDeg, vec2(-15.5, 12.5), 2.9, 3.1, 1.65, vec3(0.82, 0.94, 1.00));
        stars += bigSparklingStar(azElDeg, vec2(  2.0, 10.0), 2.7, 4.6, 2.05, vec3(0.98, 0.94, 1.00));
        stars += bigSparklingStar(azElDeg, vec2( 19.0, 13.5), 3.0, 2.4, 1.45, vec3(0.82, 0.96, 1.00));
        stars += bigSparklingStar(azElDeg, vec2(-10.5, 21.5), 2.9, 5.2, 2.15, vec3(0.94, 0.88, 1.00));
        stars += bigSparklingStar(azElDeg, vec2(  4.5, 24.5), 2.8, 0.9, 1.90, vec3(0.86, 0.95, 1.00));
        stars += bigSparklingStar(azElDeg, vec2(-25.0, 16.5), 2.9, 3.9, 1.70, vec3(0.90, 0.90, 1.00));
        stars += bigSparklingStar(azElDeg, vec2( 14.5,  9.5), 2.5, 1.3, 2.25, vec3(0.80, 0.95, 1.00));
        stars += bigSparklingStar(azElDeg, vec2( -1.5, 19.5), 2.5, 5.8, 2.40, vec3(0.96, 0.92, 1.00));
      } else {
        stars += crossStar(panoUv, vec2(0.555, 0.750), 0.028, 1.1, 1.40, vec3(1.00, 0.92, 0.96));
        stars += crossStar(panoUv, vec2(0.425, 0.825), 0.023, 2.7, 1.65, vec3(0.90, 0.88, 1.00));
        stars += crossStar(panoUv, vec2(0.640, 0.790), 0.021, 4.0, 1.50, vec3(0.98, 0.90, 0.86));
        stars += crossStar(panoUv, vec2(0.350, 0.715), 0.021, 0.6, 1.75, vec3(0.84, 0.94, 1.00));
        stars += crossStar(panoUv, vec2(0.505, 0.665), 0.018, 3.4, 1.90, vec3(0.96, 0.88, 1.00));
        stars += crossStar(panoUv, vec2(0.600, 0.660), 0.016, 5.1, 2.05, vec3(0.86, 0.94, 1.00));
        stars += crossStar(panoUv, vec2(0.450, 0.700), 0.016, 1.8, 2.20, vec3(1.00, 0.95, 0.88));

        // Opposite-angle big sparkling stars lowered to 9°..25° elevation!
        stars += bigSparklingStar(azElDeg, vec2(  6.0, 15.0), 3.4, 0.8, 1.50, vec3(1.00, 0.92, 0.96));
        stars += bigSparklingStar(azElDeg, vec2( -9.0, 18.0), 3.1, 2.3, 1.80, vec3(0.90, 0.88, 1.00));
        stars += bigSparklingStar(azElDeg, vec2( 16.5, 12.5), 2.9, 3.7, 1.65, vec3(1.00, 0.92, 0.86));
        stars += bigSparklingStar(azElDeg, vec2( -2.5, 10.0), 2.7, 5.0, 2.10, vec3(0.84, 0.94, 1.00));
        stars += bigSparklingStar(azElDeg, vec2(-19.0, 14.0), 3.0, 1.5, 1.45, vec3(0.96, 0.88, 1.00));
        stars += bigSparklingStar(azElDeg, vec2( 11.0, 22.0), 2.9, 4.4, 2.00, vec3(0.88, 0.94, 1.00));
        stars += bigSparklingStar(azElDeg, vec2( -4.0, 25.0), 2.8, 2.8, 1.95, vec3(1.00, 0.95, 0.88));
        stars += bigSparklingStar(azElDeg, vec2( 25.0, 16.5), 2.9, 0.4, 1.70, vec3(0.94, 0.88, 1.00));
        stars += bigSparklingStar(azElDeg, vec2(-14.0,  9.5), 2.5, 3.2, 2.20, vec3(0.84, 0.95, 1.00));
        stars += bigSparklingStar(azElDeg, vec2(  1.5, 19.5), 2.5, 5.6, 2.35, vec3(0.98, 0.90, 1.00));
      }

      // Twinkling white-to-bright pinpoint stardust (strictly positive 0.35..1.35 — NEVER turns black!)
      vec2 grid = azElDeg * vec2(0.55, 0.55);
      vec2 cell = floor(grid);
      vec2 local = fract(grid) - 0.5;
      float rnd = hash12(cell + isBack * 17.3);
      if (rnd > 0.82) {
        vec2 offset = vec2(hash12(cell + 7.1), hash12(cell + 13.7)) - 0.5;
        float dist = length(local - offset * 0.55);
        float tw = 0.35 + 1.00 * (0.5 + 0.5 * sin(uTime * (2.2 + rnd * 3.6) + rnd * 40.0));
        stars += vec3(0.92, 0.95, 1.0) * exp(-dist * 16.0) * tw * 0.92;
      }

      col += stars * skyMask;
    }

    gl_FragColor = vec4(clamp(col, vec3(0.0), vec3(8.0)), 1.0);
  }
`;

// ============================================================================
// 2. BLENDER-MATCHED 3D WEDGE/FAN ROLLING TWILIGHT MEADOW GROUND (0.014m .. 44m)
//    Pure rich procedural twilight emerald-teal hills (matches Mat_EverAfterGround_RenderOnly!)
//    blending seamlessly into misty blue-violet horizon fog & the R=45m curved sky dome!
// ============================================================================
function buildBlenderMeadowWedgeGeometry(sideSign) {
  const nx = 32;
  const ny = 36;
  const positions = [];
  const indices = [];

  for (let iy = 0; iy <= ny; iy++) {
    const fy = iy / ny;
    // Start slightly in front (-0.04) and extend wide (halfSpanX = 16m -> 60m) so ground NEVER cuts off from steep side angles!
    const distOut = -0.04 + Math.pow(fy, 1.65) * 44.2;
    const z = sideSign > 0 ? PORTAL_Z - distOut : PORTAL_Z + distOut;
    const halfSpanX = 16.0 + fy * 44.0;

    for (let ix = 0; ix <= nx; ix++) {
      const fx = (ix / nx) * 2.0 - 1.0;
      const wx = fx * halfSpanX;
      const wy = blenderMeadowHeight(wx, Math.max(0.0, distOut), sideSign);
      positions.push(wx, wy, z);
    }
  }

  const stride = nx + 1;
  for (let iy = 0; iy < ny; iy++) {
    for (let ix = 0; ix < nx; ix++) {
      const a = iy * stride + ix;
      const b = a + 1;
      const c = (iy + 1) * stride + ix + 1;
      const d = (iy + 1) * stride + ix;
      if (sideSign > 0) {
        indices.push(a, b, c, a, c, d);
      } else {
        indices.push(a, c, b, a, d, c);
      }
    }
  }

  const geo = new THREE.BufferGeometry();
  geo.setAttribute("position", new THREE.Float32BufferAttribute(positions, 3));
  geo.setIndex(indices);
  geo.computeVertexNormals();
  return geo;
}

const MEADOW_GROUND_VERT = /* glsl */ `
  varying vec3 vWorldPos;
  varying vec3 vNormal;

  void main() {
    vec4 wp = modelMatrix * vec4(position, 1.0);
    vWorldPos = wp.xyz;
    vNormal = normalize(mat3(modelMatrix) * normal);
    gl_Position = projectionMatrix * viewMatrix * wp;
  }
`;

const MEADOW_GROUND_FRAG = /* glsl */ `
  uniform sampler2D uEverAfterTex;
  uniform sampler2D uNoiseTex;
  uniform float uTime;
  uniform float uSideSign; // +1.0 = front (-Z), -1.0 = back (+Z)

  varying vec3 vWorldPos;
  varying vec3 vNormal;

  // Sample the exact sky-dome background pixel directly behind this ground point for a 100% seamless horizon!
  vec3 sampleExactSkyDomeBehind(vec3 worldPos, float isBack) {
    vec3 C = vec3(0.0, 1.2, 0.0);
    vec3 O = cameraPosition - C;
    vec3 D = normalize(worldPos - cameraPosition);
    float b = dot(O, D);
    float c = dot(O, O) - 2025.0; // R = 45m -> 45^2 = 2025
    float t = -b + sqrt(max(b * b - c, 0.0001));
    vec3 hitDir = normalize(O + D * t);

    float forwardZ = -hitDir.z * uSideSign;
    float sideX = hitDir.x * uSideSign;
    float az = atan(forwardZ, sideX);
    float fu = clamp((radians(178.0) - az) / radians(176.0), 0.004, 0.996);
    float u = isBack > 0.5 ? (1.0 - fu) : fu;

    float elDeg = degrees(asin(clamp(hitDir.y, -1.0, 1.0)));
    float v = clamp((elDeg + 18.0) / 36.0 * 0.96, 0.004, 0.996);

    vec3 bg = texture2D(uEverAfterTex, vec2(u, v)).rgb;
    bg = pow(max(bg, vec3(0.0001)), vec3(1.16)) * 1.16;
    if (isBack > 0.5) {
      float el = asin(clamp(hitDir.y, -1.0, 1.0));
      vec3 duskShift = mix(vec3(1.08, 0.90, 1.15), vec3(0.88, 0.86, 1.14), smoothstep(0.0, 0.45, el));
      bg *= duskShift;
    }
    return bg;
  }

  void main() {
    vec2 xz = vWorldPos.xz;
    float distOut = max(0.0, (PORTAL_Z_CONST - vWorldPos.z) * uSideSign);
    float isBack = step(0.0, -uSideSign);

    // Smoothly dissolve far edge into the painted meadow of ever_after_world.png (zero visible horizon seam!)
    float edgeAlpha = 1.0 - smoothstep(11.0, 22.0, distOut);
    if (edgeAlpha < 0.01) discard;

    // 1. Sample the lush grassy meadow band (v: 0.05..0.34) of ever_after_world.png directly
    //    so the 3D ground ALWAYS matches the exact dark twilight teal-green hue & linear luminance of the painting!
    vec2 windShift = vec2(sin(uTime * 0.65 + xz.y * 0.6) * 0.012, 0.0);
    vec2 patchUv = vec2(
      fract(xz.x * 0.14 + 0.5 + windShift.x),
      0.06 + fract(distOut * 0.085 + 0.12) * 0.25
    );
    // Mirror-fold U so tiling across wide X has zero seams
    patchUv.x = 0.08 + abs(patchUv.x * 2.0 - 1.0) * 0.84;
    vec3 paintedGrass = texture2D(uEverAfterTex, patchUv).rgb;
    paintedGrass = pow(max(paintedGrass, vec3(0.0001)), vec3(1.18)) * 1.02;

    // 2. Add busy micro grass-blade carpet texture & swaying shadows so the ground looks thick between 3D tufts!
    float nMacro = texture2D(uNoiseTex, xz * 0.11 + vec2(uTime * 0.006, 0.0)).g;
    float nBlades = texture2D(uNoiseTex, xz * vec2(1.9, 1.1) + vec2(uTime * 0.025, 0.0)).r;
    float nFine = texture2D(uNoiseTex, xz * 4.2).b;
    float tuftShade = 0.62 + 0.56 * clamp(nMacro * 0.45 + nBlades * 0.35 + nFine * 0.20, 0.0, 1.0);

    vec3 meadowCol = paintedGrass * tuftShade;

    // Subtle illusion of busy distant tiny white/lavender flower flecks & blade highlights in the far field!
    float speck = smoothstep(0.84, 0.96, nFine * nBlades) * smoothstep(2.0, 8.5, distOut) * (1.0 - smoothstep(10.0, 17.0, distOut));
    meadowCol += mix(vec3(0.35, 0.36, 0.58), vec3(0.60, 0.64, 0.70), nMacro) * speck * 0.22;

    if (isBack > 0.5) {
      meadowCol *= vec3(1.04, 0.92, 1.12);
    }

    // Subtle grounding shadow right under the wooden threshold sill
    float sillShadow = smoothstep(0.0, 0.32, distOut);
    meadowCol *= mix(0.58, 1.0, sillShadow);

    // 3. Crossfade smoothly into the EXACT pixel-matched sky-dome meadow behind it before alpha fades!
    vec3 exactBg = sampleExactSkyDomeBehind(vWorldPos, isBack);
    float bgBlend = smoothstep(4.5, 14.5, distOut);
    vec3 col = mix(meadowCol, exactBg, bgBlend);

    gl_FragColor = vec4(col, edgeAlpha);
  }
`.replace("PORTAL_Z_CONST", PORTAL_Z.toFixed(4));

// ============================================================================
// 3. INSTANCED 3D SWAYING GRASS & CLUSTERED VIOLET WILDFLOWERS SHADERS
// ============================================================================
const INSTANCED_FLORA_VERT = /* glsl */ `
  attribute float aPhase;
  attribute vec3 aTint;
  attribute float aHeightFrac;
  attribute float aIsCenter;

  uniform float uTime;

  varying vec3 vColor;
  varying float vHeightFrac;
  varying float vIsCenter;
  varying float vDistOut;
  varying float vWorldX;

  void main() {
    vColor = aTint;
    vHeightFrac = aHeightFrac;
    vIsCenter = aIsCenter;

    vec3 localPos = position;
    float bend = aHeightFrac * aHeightFrac;

    vec3 instOrigin = vec3(instanceMatrix[3][0], instanceMatrix[3][1], instanceMatrix[3][2]);
    float windX = sin(uTime * 1.80 + aPhase + instOrigin.x * 1.1 + instOrigin.z * 0.8) * 0.026
                + sin(uTime * 3.15 + aPhase * 1.6) * 0.006;
    float windZ = cos(uTime * 1.35 + aPhase * 1.2 + instOrigin.x * 0.8) * 0.016;

    vec4 worldPos = modelMatrix * instanceMatrix * vec4(localPos, 1.0);
    worldPos.x += windX * bend;
    worldPos.z += windZ * bend;

    vDistOut = length(worldPos.xz);
    vWorldX = worldPos.x;
    gl_Position = projectionMatrix * viewMatrix * worldPos;
  }
`;

const INSTANCED_FLORA_FRAG = /* glsl */ `
  uniform float uGlowBoost;
  uniform float uIsFlower;
  uniform vec3 uFogTint;
  uniform float uSideSign;

  varying vec3 vColor;
  varying float vHeightFrac;
  varying float vIsCenter;
  varying float vDistOut;
  varying float vWorldX;

  void main() {
    vec3 col;
    if (uIsFlower > 0.5) {
      vec3 centerCol = vec3(1.0, 0.96, 0.86);
      vec3 petalCol = vColor * mix(0.84, 1.20, vHeightFrac);
      col = mix(petalCol, centerCol, smoothstep(0.35, 0.85, vIsCenter)) * uGlowBoost;
    } else {
      // Linear-accurate dark twilight pine-teal roots -> painting-matched teal-green mid -> soft moonlit sage-teal tips!
      vec3 rootTint = vec3(0.005, 0.017, 0.020);
      vec3 tipTint  = vColor * 1.52 + vec3(0.012, 0.028, 0.032);
      col = mix(rootTint, vColor, smoothstep(0.0, 0.44, vHeightFrac));
      col = mix(col, tipTint, smoothstep(0.56, 1.0, vHeightFrac)) * uGlowBoost;
    }

    // Blend distant grass smoothly into the exact linear dark teal-sage color of the painting's mid-ground meadow!
    float fogFactor = smoothstep(5.5, 16.5, vDistOut) * 0.85;
    col = mix(col, uFogTint, fogFactor);

    gl_FragColor = vec4(col, 1.0);
  }
`;

// ============================================================================
// 4. FLOATING 3D TWILIGHT STARLIGHT MOTES SHADER
// ============================================================================
const MOTES_VERT = /* glsl */ `
  attribute float aPhase;
  attribute float aSize;
  uniform float uTime;
  varying float vAlpha;

  void main() {
    vec3 pos = position;
    pos.y += mod(uTime * 0.14 + aPhase, 2.4);
    pos.x += sin(uTime * 0.75 + aPhase * 3.1) * 0.16;
    pos.z += cos(uTime * 0.60 + aPhase * 2.3) * 0.15;

    float life = fract((uTime * 0.14 + aPhase) / 2.4);
    vAlpha = sin(life * 3.14159) * (0.55 + 0.45 * sin(uTime * 3.0 + aPhase * 7.0));

    vec4 mvPos = modelViewMatrix * vec4(pos, 1.0);
    gl_PointSize = aSize * (200.0 / max(-mvPos.z, 0.5));
    gl_Position = projectionMatrix * mvPos;
  }
`;

const MOTES_FRAG = /* glsl */ `
  uniform vec3 uMoteTint;
  varying float vAlpha;
  void main() {
    vec2 d = gl_PointCoord - 0.5;
    float r = length(d);
    if (r > 0.5) discard;
    float glow = exp(-r * 6.5);
    vec3 col = mix(uMoteTint, vec3(1.0, 0.95, 1.0), glow);
    gl_FragColor = vec4(col * 1.35, glow * vAlpha * 0.80);
  }
`;

// ============================================================================
// 5. FULLSCREEN DEPTH-CLEAR QUAD (clears depth to far plane 1.0 inside stencil == 1)
// ============================================================================
const DEPTH_CLEAR_VERT = /* glsl */ `
  void main() {
    gl_Position = vec4(position.xy, 1.0, 1.0);
  }
`;

const DEPTH_CLEAR_FRAG = /* glsl */ `
  void main() {
    gl_FragColor = vec4(0.0);
  }
`;

// ============================================================================
// 6. TRANSPARENT RANDOM "JELLY" & TWILIGHT WALKTHROUGH TRANSITION PASS
// ============================================================================
const WALKTHROUGH_TRANSITION_SHADER = {
  uniforms: {
    tDiffuse: { value: null },
    uTime: { value: 0 },
    uIntensity: { value: 0 },
    uSeed: { value: 1.0 },
    uAspect: { value: 1.777 },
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
    uniform float uTime;
    uniform float uIntensity;
    uniform float uSeed;
    uniform float uAspect;

    varying vec2 vUv;

    float hash21(vec2 p) {
      p = fract(p * vec2(234.34, 435.345));
      p += dot(p, p + 34.23);
      return fract(p.x * p.y);
    }

    float vnoise(vec2 p) {
      vec2 i = floor(p);
      vec2 f = fract(p);
      f = f * f * (3.0 - 2.0 * f);
      float a = hash21(i);
      float b = hash21(i + vec2(1.0, 0.0));
      float c = hash21(i + vec2(0.0, 1.0));
      float d = hash21(i + vec2(1.0, 1.0));
      return mix(mix(a, b, f.x), mix(c, d, f.x), f.y);
    }

    float jellyHeight(vec2 uv, float t, float seed) {
      vec2 p = (uv - 0.5) * vec2(uAspect, 1.0);
      float r = length(p);
      float bulge = sin(r * 7.5 - t * 9.0 + seed) * exp(-r * 1.2) * 0.42;
      vec2 warp = vec2(
        sin(t * 3.5 + seed * 1.3 + p.y * 3.2),
        cos(t * 3.0 - seed * 0.9 + p.x * 3.0)
      ) * 0.22;
      float b1 = vnoise(p * 3.0 + warp + vec2(seed * 2.3, -seed * 1.7) + vec2(t * 0.80, -t * 0.60));
      float b2 = vnoise(p * 6.0 - warp * 1.2 + vec2(-seed * 3.1, seed * 2.8) + vec2(-t * 1.0, t * 0.85));
      return bulge + b1 * 0.65 + b2 * 0.35;
    }

    float sparkle(vec2 uv, vec2 pos, float size, float phase) {
      vec2 d = (uv - pos) * vec2(uAspect, 1.0);
      float ax = abs(d.x) / size;
      float ay = abs(d.y) / size;
      float crossS = exp(-ay * 9.0) * exp(-ax * 1.6) + exp(-ax * 9.0) * exp(-ay * 1.6);
      float core = exp(-length(d) / size * 4.5);
      return (crossS * 0.8 + core * 1.2) * (0.6 + 0.4 * sin(uTime * 10.0 + phase));
    }

    void main() {
      if (uIntensity <= 0.001) {
        gl_FragColor = texture2D(tDiffuse, vUv);
        return;
      }

      float intensity = clamp(uIntensity, 0.0, 1.0);
      float eps = 0.008;
      float hC = jellyHeight(vUv, uTime, uSeed);
      float hX = jellyHeight(vUv + vec2(eps, 0.0), uTime, uSeed);
      float hY = jellyHeight(vUv + vec2(0.0, eps), uTime, uSeed);
      vec2 grad = vec2(hX - hC, hY - hC) / eps;

      vec2 baseOff = grad * (0.014 * intensity);
      vec2 dispOff = grad * (0.0038 * intensity);

      float rCol = texture2D(tDiffuse, clamp(vUv + baseOff + dispOff, 0.002, 0.998)).r;
      float gCol = texture2D(tDiffuse, clamp(vUv + baseOff,           0.002, 0.998)).g;
      float bCol = texture2D(tDiffuse, clamp(vUv + baseOff - dispOff, 0.002, 0.998)).b;
      vec3 col = vec3(rCol, gCol, bCol);

      vec3 normal = normalize(vec3(-grad.x * 0.78, -grad.y * 0.78, 1.0));
      float spec1 = pow(clamp(dot(normal, normalize(vec3(0.45, 0.65, 0.62))), 0.0001, 1.0), 14.0);
      float spec2 = pow(clamp(dot(normal, normalize(vec3(-0.55, -0.35, 0.75))), 0.0001, 1.0), 10.0);
      float fresnel = pow(clamp(1.0 - normal.z, 0.0001, 1.0), 1.8);
      col += (vec3(0.68, 0.84, 1.0) * spec1 * 0.30
            + vec3(0.84, 0.68, 1.0) * spec2 * 0.22
            + vec3(0.55, 0.72, 1.0) * fresnel * 0.26) * intensity;

      vec2 centered = vUv - 0.5;
      float vig = smoothstep(0.20, 0.84, length(centered * vec2(1.15, 1.0)));
      vec3 twilightTint = mix(vec3(0.18, 0.20, 0.56), vec3(0.48, 0.32, 0.78), vUv.y);
      col = mix(col, col * 0.76 + twilightTint * 0.46, vig * intensity * 0.52);

      float starSum = 0.0;
      for (int i = 0; i < 6; i++) {
        float fi = float(i);
        vec2 sPos = vec2(
          fract(hash21(vec2(fi + 1.3, uSeed * 0.37)) + sin(uTime * 0.6 + fi) * 0.03),
          fract(hash21(vec2(fi + 9.7, uSeed * 0.71)) + cos(uTime * 0.5 + fi * 1.4) * 0.03)
        );
        float sSize = 0.013 + 0.010 * hash21(vec2(fi, uSeed));
        starSum += sparkle(vUv, sPos, sSize, fi * 2.1 + uSeed);
      }
      col += vec3(0.86, 0.90, 1.0) * starSum * intensity * 0.40;

      gl_FragColor = vec4(clamp(col, vec3(0.0), vec3(8.0)), 1.0);
    }
  `,
};

// ============================================================================
// GEOMETRY BUILDERS FOR INSTANCED 3D GRASS TUFTS & 5-PETAL VIOLET WILDFLOWERS
// ============================================================================
function createGrassTuftGeometry() {
  const positions = [];
  const heightFracs = [];
  const isCenters = [];
  const segs = 3;

  const blades = [
    { yaw:  0.00, lean: 0.24, w: 0.0175, h: 1.00, ox:  0.000, oz:  0.000 },
    { yaw:  1.10, lean: 0.28, w: 0.0160, h: 0.90, ox: -0.016, oz:  0.012 },
    { yaw:  2.20, lean: 0.26, w: 0.0155, h: 0.82, ox:  0.016, oz:  0.010 },
    { yaw: -1.05, lean: 0.29, w: 0.0150, h: 0.78, ox:  0.015, oz: -0.014 },
    { yaw: -2.15, lean: 0.27, w: 0.0145, h: 0.70, ox: -0.015, oz: -0.012 },
    { yaw:  3.10, lean: 0.31, w: 0.0140, h: 0.62, ox:  0.004, oz: -0.018 },
  ];

  for (const b of blades) {
    const cy = Math.cos(b.yaw);
    const sy = Math.sin(b.yaw);
    const px = -sy;
    const pz = cy;

    for (let s = 0; s < segs; s++) {
      const f0 = s / segs;
      const f1 = (s + 1) / segs;
      const w0 = b.w * (1.0 - f0 * 0.90);
      const w1 = b.w * (1.0 - f1 * 0.90);
      const c0 = f0 * f0 * b.lean;
      const c1 = f1 * f1 * b.lean;

      const x0 = b.ox + cy * c0;
      const z0 = b.oz + sy * c0;
      const x1 = b.ox + cy * c1;
      const z1 = b.oz + sy * c1;
      const y0 = f0 * b.h;
      const y1 = f1 * b.h;

      positions.push(
        x0 - px * w0, y0, z0 - pz * w0,
        x0 + px * w0, y0, z0 + pz * w0,
        x1 + px * w1, y1, z1 + pz * w1,
        x0 - px * w0, y0, z0 - pz * w0,
        x1 + px * w1, y1, z1 + pz * w1,
        x1 - px * w1, y1, z1 - pz * w1
      );
      heightFracs.push(f0, f0, f1, f0, f1, f1);
      isCenters.push(0, 0, 0, 0, 0, 0);
    }
  }

  const geo = new THREE.BufferGeometry();
  geo.setAttribute("position", new THREE.Float32BufferAttribute(positions, 3));
  geo.setAttribute("aHeightFrac", new THREE.Float32BufferAttribute(heightFracs, 1));
  geo.setAttribute("aIsCenter", new THREE.Float32BufferAttribute(isCenters, 1));
  return geo;
}

function createWildflowerBlossomGeometry(tiltTowardZSign = 1.0) {
  const positions = [];
  const heightFracs = [];
  const isCenters = [];

  const tilt = 0.45 * tiltTowardZSign;
  const cosT = Math.cos(tilt);
  const sinT = Math.sin(tilt);
  const toWorld = (lx, ly, lz) => [lx, ly * cosT - lz * sinT, ly * sinT + lz * cosT];

  for (let p = 0; p < 5; p++) {
    const ang = (p * Math.PI * 2) / 5;
    const ca = Math.cos(ang);
    const sa = Math.sin(ang);
    const px = -sa;
    const pz = ca;

    const c0 = toWorld(0, 0.02, 0);
    const innerL = toWorld(ca * 0.26 + px * 0.16, 0.08, sa * 0.26 + pz * 0.16);
    const innerR = toWorld(ca * 0.26 - px * 0.16, 0.08, sa * 0.26 - pz * 0.16);
    const midL = toWorld(ca * 0.68 + px * 0.34, 0.18, sa * 0.68 + pz * 0.34);
    const midR = toWorld(ca * 0.68 - px * 0.34, 0.18, sa * 0.68 - pz * 0.34);
    const tip = toWorld(ca * 1.00, 0.22, sa * 1.00);

    positions.push(...c0, ...innerL, ...innerR);
    heightFracs.push(1.0, 1.0, 1.0);
    isCenters.push(1.0, 0.55, 0.55);

    positions.push(...innerL, ...midL, ...midR, ...innerL, ...midR, ...innerR);
    heightFracs.push(1.0, 1.0, 1.0, 1.0, 1.0, 1.0);
    isCenters.push(0.15, 0.0, 0.0, 0.15, 0.0, 0.15);

    positions.push(...midL, ...tip, ...midR);
    heightFracs.push(1.0, 1.0, 1.0);
    isCenters.push(0.0, 0.0, 0.0);
  }

  const geo = new THREE.BufferGeometry();
  geo.setAttribute("position", new THREE.Float32BufferAttribute(positions, 3));
  geo.setAttribute("aHeightFrac", new THREE.Float32BufferAttribute(heightFracs, 1));
  geo.setAttribute("aIsCenter", new THREE.Float32BufferAttribute(isCenters, 1));
  return geo;
}

function createFlowerStemGeometry() {
  const sw = 0.0032;
  const positions = [
    -sw, 0, 0,  sw, 0, 0,  sw * 0.65, 1, 0,
    -sw, 0, 0,  sw * 0.65, 1, 0,  -sw * 0.65, 1, 0,
    0, 0.36, 0,  0.024, 0.48, 0.009,  0.008, 0.54, 0.004,
    0, 0.44, 0, -0.022, 0.56, -0.008, -0.007, 0.60, -0.003,
  ];
  const heightFracs = [0, 0, 1, 0, 1, 1, 0.36, 0.50, 0.54, 0.44, 0.56, 0.60];
  const isCenters = new Array(12).fill(0);
  const geo = new THREE.BufferGeometry();
  geo.setAttribute("position", new THREE.Float32BufferAttribute(positions, 3));
  geo.setAttribute("aHeightFrac", new THREE.Float32BufferAttribute(heightFracs, 1));
  geo.setAttribute("aIsCenter", new THREE.Float32BufferAttribute(isCenters, 1));
  return geo;
}

function applyPortalStencil(mat) {
  mat.stencilWrite = true;
  mat.stencilWriteMask = 0x00;
  mat.stencilRef = 1;
  mat.stencilFunc = THREE.EqualStencilFunc;
  mat.stencilFuncMask = 0xff;
  mat.stencilFail = THREE.KeepStencilOp;
  mat.stencilZFail = THREE.KeepStencilOp;
  mat.stencilZPass = THREE.KeepStencilOp;
  return mat;
}

/**
 * Builds one complete Blender-matched 3D Ever-After sub-world:
 *  - R = 45m curved panorama sky dome with seamless zenith nebula & animated stars
 *  - 32x36 perspective wedge rolling emerald-teal meadow terrain (0.014m .. 44m)
 *  - 900 instanced 3-blade swaying grass tufts (2,700 blades) fanning across the doorway cone (0.02m .. 10.5m)
 *  - 240 dainty 5-petal luminous violet-periwinkle wildflowers blooming in 18 organic clusters
 *  - 42 floating twilight starlight motes
 */
function buildEverAfterSubWorld(everAfterTex, sideSign) {
  const isFront = sideSign > 0;
  const rng = mulberry32(isFront ? 20221111 : 11112022);
  const dummy = new THREE.Object3D();
  const noiseTex = getSharedNoiseTexture();

  const subScene = new THREE.Scene();
  const root = new THREE.Group();
  root.name = isFront ? "EverAfter_SubWorld_Front" : "EverAfter_SubWorld_Back";
  subScene.add(root);

  // Painting-matched dark twilight teal-sage meadow mist (keeps far grass blending invisibly into ever_after_world.png!)
  const fogColor = new THREE.Color(isFront ? 0x2d5e5e : 0x355869);
  const uniforms = {
    sky: {
      uEverAfterTex: { value: everAfterTex },
      uNoiseTex: { value: noiseTex },
      uTime: { value: 0 },
      uSideSign: { value: sideSign },
    },
    meadow: {
      uEverAfterTex: { value: everAfterTex },
      uNoiseTex: { value: noiseTex },
      uTime: { value: 0 },
      uSideSign: { value: sideSign },
    },
    grass: {
      uTime: { value: 0 },
      uGlowBoost: { value: isFront ? 1.04 : 1.02 },
      uIsFlower: { value: 0.0 },
      uFogTint: { value: fogColor },
      uSideSign: { value: sideSign },
    },
    flower: {
      uTime: { value: 0 },
      uGlowBoost: { value: 1.32 },
      uIsFlower: { value: 1.0 },
      uFogTint: { value: fogColor },
      uSideSign: { value: sideSign },
    },
    motes: {
      uTime: { value: 0 },
      uMoteTint: { value: new THREE.Color(isFront ? 0xc2b8ff : 0xe4beff) },
    },
  };

  // A. Blender R=45m Curved Ever-After Sky Panorama Dome
  const skyGeo = buildBlenderSkyDomeGeometry(sideSign);
  const skyMat = applyPortalStencil(
    new THREE.ShaderMaterial({
      vertexShader: EVER_AFTER_SKY_VERT,
      fragmentShader: EVER_AFTER_SKY_FRAG,
      uniforms: uniforms.sky,
      side: THREE.DoubleSide,
      depthWrite: false,
      depthTest: true,
    })
  );
  const skyDome = new THREE.Mesh(skyGeo, skyMat);
  skyDome.renderOrder = 0;
  root.add(skyDome);

  // B. Low Gently Sloping Twilight Meadow Ground (-0.04m .. 22m, pixel-matched & seamlessly dissolved into painted hills!)
  const groundGeo = buildBlenderMeadowWedgeGeometry(sideSign);
  const groundMat = applyPortalStencil(
    new THREE.ShaderMaterial({
      vertexShader: MEADOW_GROUND_VERT,
      fragmentShader: MEADOW_GROUND_FRAG,
      uniforms: uniforms.meadow,
      side: THREE.DoubleSide,
      transparent: true,
      depthWrite: true,
      depthTest: true,
    })
  );
  const meadowMesh = new THREE.Mesh(groundGeo, groundMat);
  meadowMesh.frustumCulled = false;
  meadowMesh.renderOrder = 1;
  root.add(meadowMesh);

  // C. Lush Busy Twilight Grass Carpet (6,500 6-blade tufts = 39,000 curved blades in 1 single draw call!)
  const GRASS_COUNT = 6500;
  const grassGeo = createGrassTuftGeometry();
  const grassPhases = new Float32Array(GRASS_COUNT);
  const grassTints = new Float32Array(GRASS_COUNT * 3);
  // Dark twilight teal-green palette matched directly to ever_after_world.png's painted meadow!
  const grassPalette = [
    new THREE.Color(0x0d2d2c),
    new THREE.Color(0x143f3b),
    new THREE.Color(0x1c5048),
    new THREE.Color(0x103635),
    new THREE.Color(0x235e52),
    new THREE.Color(0x2b685a),
  ];
  const silverPlumeCol = new THREE.Color(0x5e7d7e);

  const grassMat = applyPortalStencil(
    new THREE.ShaderMaterial({
      vertexShader: INSTANCED_FLORA_VERT,
      fragmentShader: INSTANCED_FLORA_FRAG,
      uniforms: uniforms.grass,
      side: THREE.DoubleSide,
      depthWrite: true,
      depthTest: true,
    })
  );

  const grassInst = new THREE.InstancedMesh(grassGeo, grassMat, GRASS_COUNT);
  grassInst.frustumCulled = false;
  grassInst.renderOrder = 2;

  for (let i = 0; i < GRASS_COUNT; i++) {
    let x, distOut, hScale, xzS;
    const isPlume = rng() < 0.055;
    if (i < 2600) {
      // Extra-dense thick foreground grass carpet right behind the doorway & open door leaf (0.02m .. 2.8m)
      distOut = 0.02 + Math.pow(rng(), 1.32) * 2.78;
      const maxX = 2.4 + distOut * 1.05;
      x = (rng() * 2.0 - 1.0) * maxX;
      hScale = (isPlume ? 0.22 : 0.10) + rng() * 0.20;
      xzS = 0.95 + rng() * 0.65;
    } else if (i < 5000) {
      // Busy lush mid-ground meadow filling steep side angles (2.0m .. 7.8m)
      const fyM = Math.pow(rng(), 1.22);
      distOut = 2.0 + fyM * 5.8;
      const maxX = 3.5 + distOut * 1.20;
      x = (rng() * 2.0 - 1.0) * maxX;
      hScale = (isPlume ? 0.30 : 0.18) + rng() * 0.26;
      xzS = 1.20 + rng() * 0.78;
    } else {
      // Sweeping busy distant grass clumps blending seamlessly into the painted green meadow hills (6.5m .. 16.5m)
      const fyF = Math.pow(rng(), 1.30);
      distOut = 6.5 + fyF * 10.0;
      const maxX = 4.8 + distOut * 1.28;
      x = (rng() * 2.0 - 1.0) * maxX;
      hScale = (0.28 + rng() * 0.32) * (1.0 + fyF * 0.28);
      xzS = 1.65 + rng() * 1.15;
    }

    const z = isFront ? PORTAL_Z - distOut : PORTAL_Z + distOut;
    const y = blenderMeadowHeight(x, distOut, sideSign) - 0.018;
    dummy.position.set(x, y, z);
    dummy.rotation.set(
      (rng() - 0.5) * (isPlume ? 0.36 : 0.20),
      rng() * Math.PI * 2,
      (rng() - 0.5) * (isPlume ? 0.36 : 0.20)
    );
    dummy.scale.set(xzS, hScale, xzS);
    dummy.updateMatrix();
    grassInst.setMatrixAt(i, dummy.matrix);

    grassPhases[i] = rng() * Math.PI * 2;
    const col = isPlume ? silverPlumeCol : grassPalette[Math.floor(rng() * grassPalette.length)];
    grassTints[i * 3] = col.r;
    grassTints[i * 3 + 1] = col.g;
    grassTints[i * 3 + 2] = col.b;
  }

  grassGeo.setAttribute("aPhase", new THREE.InstancedBufferAttribute(grassPhases, 1));
  grassGeo.setAttribute("aTint", new THREE.InstancedBufferAttribute(grassTints, 3));
  grassInst.instanceMatrix.needsUpdate = true;
  root.add(grassInst);

  // D. Short Doorway-Frame Wildflowers + Lush Clustered Meadow Blooms (620 blooms!)
  const FLOWER_COUNT = 620;
  const stemGeo = createFlowerStemGeometry();
  const blossomGeo = createWildflowerBlossomGeometry(sideSign);

  const fPhases = new Float32Array(FLOWER_COUNT);
  const stemTints = new Float32Array(FLOWER_COUNT * 3);
  const petalTints = new Float32Array(FLOWER_COUNT * 3);

  // Matched directly to ever_after_world.png: soft periwinkle-violet, orchid lavender, and crisp white clusters!
  const petalPalette = isFront
    ? [
        new THREE.Color(0x6d62e8),
        new THREE.Color(0x8e7ef6),
        new THREE.Color(0xb4a4ff),
        new THREE.Color(0xdcd6ff),
        new THREE.Color(0xf6f8ff),
        new THREE.Color(0xffffff),
      ]
    : [
        new THREE.Color(0x8060f0),
        new THREE.Color(0xa680ff),
        new THREE.Color(0xc8a4ff),
        new THREE.Color(0xe6d4ff),
        new THREE.Color(0xf8f2ff),
        new THREE.Color(0xffffff),
      ];
  const stemCol = new THREE.Color(0x1b4c48);

  const stemMat = applyPortalStencil(
    new THREE.ShaderMaterial({
      vertexShader: INSTANCED_FLORA_VERT,
      fragmentShader: INSTANCED_FLORA_FRAG,
      uniforms: uniforms.grass,
      side: THREE.DoubleSide,
      depthWrite: true,
      depthTest: true,
    })
  );
  const blossomMat = applyPortalStencil(
    new THREE.ShaderMaterial({
      vertexShader: INSTANCED_FLORA_VERT,
      fragmentShader: INSTANCED_FLORA_FRAG,
      uniforms: uniforms.flower,
      side: THREE.DoubleSide,
      depthWrite: true,
      depthTest: true,
    })
  );

  const stemInst = new THREE.InstancedMesh(stemGeo, stemMat, FLOWER_COUNT);
  const blossomInst = new THREE.InstancedMesh(blossomGeo, blossomMat, FLOWER_COUNT);
  stemInst.frustumCulled = false;
  blossomInst.frustumCulled = false;
  stemInst.renderOrder = 2;
  blossomInst.renderOrder = 3;

  // Dedicated doorway-frame edge clusters (left jamb, right jamb, and along bottom sill!)
  const frameClusters = [
    [-0.46, 0.10],
    [-0.32, 0.16],
    [-0.14, 0.12],
    [ 0.12, 0.11],
    [ 0.34, 0.15],
    [ 0.46, 0.09],
    [-0.50, 0.34],
    [ 0.48, 0.36],
  ];
  const nearClusters = [];
  for (let c = 0; c < 14; c++) {
    nearClusters.push([
      (rng() * 2.0 - 1.0) * 2.8,
      0.55 + rng() * 2.1,
    ]);
  }
  const midClusters = [];
  for (let c = 0; c < 18; c++) {
    midClusters.push([
      (rng() * 2.0 - 1.0) * 7.8,
      2.2 + rng() * 8.8,
    ]);
  }

  for (let i = 0; i < FLOWER_COUNT; i++) {
    let x, distOut, stemH, flowerRadius;
    if (i < 160) {
      // Short dainty wildflowers peeking right along the doorway frame & bottom threshold sill!
      const [cx, cd] = frameClusters[Math.floor(rng() * frameClusters.length)];
      x = cx + gaussRng(rng) * 0.11;
      distOut = Math.max(0.03, cd + gaussRng(rng) * 0.12);
      stemH = 0.048 + rng() * 0.068; // Short (5-11.5cm)
      flowerRadius = 0.010 + rng() * 0.006;
    } else if (i < 360) {
      const [cx, cd] = nearClusters[Math.floor(rng() * nearClusters.length)];
      x = cx + gaussRng(rng) * 0.20;
      distOut = Math.max(0.35, cd + gaussRng(rng) * 0.20);
      stemH = 0.11 + rng() * 0.15;
      flowerRadius = 0.013 + rng() * 0.008;
    } else {
      const [cx, cd] = midClusters[Math.floor(rng() * midClusters.length)];
      x = cx + gaussRng(rng) * 0.58;
      distOut = Math.max(1.5, cd + gaussRng(rng) * 0.58);
      stemH = 0.17 + rng() * 0.22;
      flowerRadius = 0.019 + rng() * 0.014;
    }

    const z = isFront ? PORTAL_Z - distOut : PORTAL_Z + distOut;
    const y = blenderMeadowHeight(x, distOut, sideSign) - 0.014;
    const yaw = rng() * Math.PI * 2;

    dummy.position.set(x, y, z);
    dummy.rotation.set(0, yaw, 0);
    dummy.scale.set(1.0, stemH, 1.0);
    dummy.updateMatrix();
    stemInst.setMatrixAt(i, dummy.matrix);

    dummy.position.set(x, y + stemH, z);
    dummy.rotation.set((rng() - 0.5) * 0.24, (rng() - 0.5) * 0.9, (rng() - 0.5) * 0.24);
    dummy.scale.set(flowerRadius, flowerRadius, flowerRadius);
    dummy.updateMatrix();
    blossomInst.setMatrixAt(i, dummy.matrix);

    fPhases[i] = rng() * Math.PI * 2;
    stemTints[i * 3] = stemCol.r;
    stemTints[i * 3 + 1] = stemCol.g;
    stemTints[i * 3 + 2] = stemCol.b;

    const pCol = petalPalette[Math.floor(rng() * petalPalette.length)];
    petalTints[i * 3] = pCol.r;
    petalTints[i * 3 + 1] = pCol.g;
    petalTints[i * 3 + 2] = pCol.b;
  }

  stemGeo.setAttribute("aPhase", new THREE.InstancedBufferAttribute(fPhases, 1));
  stemGeo.setAttribute("aTint", new THREE.InstancedBufferAttribute(stemTints, 3));
  blossomGeo.setAttribute("aPhase", new THREE.InstancedBufferAttribute(fPhases, 1));
  blossomGeo.setAttribute("aTint", new THREE.InstancedBufferAttribute(petalTints, 3));
  stemInst.instanceMatrix.needsUpdate = true;
  blossomInst.instanceMatrix.needsUpdate = true;
  root.add(stemInst);
  root.add(blossomInst);

  // E. Floating 3D Twilight Starlight Motes (42 motes)
  const MOTE_COUNT = 42;
  const mPos = new Float32Array(MOTE_COUNT * 3);
  const mPhases = new Float32Array(MOTE_COUNT);
  const mSizes = new Float32Array(MOTE_COUNT);
  for (let i = 0; i < MOTE_COUNT; i++) {
    const distOut = 0.8 + rng() * 12.0;
    const z = isFront ? PORTAL_Z - distOut : PORTAL_Z + distOut;
    const x = (rng() - 0.5) * (2.4 + distOut * 0.60);
    const y = blenderMeadowHeight(x, distOut, sideSign) + 0.14 + rng() * 1.35;
    mPos[i * 3] = x;
    mPos[i * 3 + 1] = y;
    mPos[i * 3 + 2] = z;
    mPhases[i] = rng() * 10.0;
    mSizes[i] = 0.24 + rng() * 0.45;
  }

  const moteGeo = new THREE.BufferGeometry();
  moteGeo.setAttribute("position", new THREE.Float32BufferAttribute(mPos, 3));
  moteGeo.setAttribute("aPhase", new THREE.Float32BufferAttribute(mPhases, 1));
  moteGeo.setAttribute("aSize", new THREE.Float32BufferAttribute(mSizes, 1));

  const moteMat = applyPortalStencil(
    new THREE.ShaderMaterial({
      vertexShader: MOTES_VERT,
      fragmentShader: MOTES_FRAG,
      uniforms: uniforms.motes,
      transparent: true,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    })
  );

  const motes = new THREE.Points(moteGeo, moteMat);
  motes.renderOrder = 3;
  root.add(motes);

  return { scene: subScene, root, uniforms };
}

// ============================================================================
// CUSTOM EFFECTCOMPOSER PASS FOR TWO-SIDED 3D STENCIL PORTAL RENDERING
// ============================================================================
class EverAfterStencilPass extends Pass {
  constructor(portalController, mainScene, camera) {
    super();
    this.portal = portalController;
    this.mainScene = mainScene;
    this.camera = camera;
    this.needsDepthPrepass = true;
    this.needsSwap = false;
    this.clear = false;
  }

  render(renderer, _writeBuffer, readBuffer) {
    if (!this.portal.isOpen) return;

    const prevRT = renderer.getRenderTarget();
    renderer.setRenderTarget(this.renderToScreen ? null : readBuffer);
    this.portal.renderPortalIntoCurrentTarget(renderer, this.mainScene, this.camera, this.needsDepthPrepass);
    renderer.setRenderTarget(prevRT);
  }
}

// ============================================================================
// MAIN TRUE 3D STENCIL-BUFFER EVER-AFTER PORTAL CONTROLLER
// ============================================================================
export class EverAfterPortal {
  constructor(mainScene, doorRoot, hingePivot, audioManager, camera) {
    this.mainScene = mainScene;
    this.doorRoot = doorRoot || mainScene;
    this.hingePivot = hingePivot;
    this.audio = audioManager;

    this.time = 0;
    this.isOpen = false;

    this.transitionTimer = -1;
    this.transitionDuration = 0.56;
    this.transitionCooldown = 0;
    this.prevLocalPos = null;

    this._invMatrix = new THREE.Matrix4();
    this._tmpLocal = new THREE.Vector3();
    this._tmpDir = new THREE.Vector3();
    this._tmpPortalCenter = new THREE.Vector3();

    this.doorLeafMaterials = [];
    this.registerDoorLeafLayer();

    const texLoader = new THREE.TextureLoader();
    const everAfterTex = texLoader.load(`${import.meta.env.BASE_URL}textures/ever_after_world.png`);
    everAfterTex.colorSpace = THREE.SRGBColorSpace;
    everAfterTex.wrapS = THREE.ClampToEdgeWrapping;
    everAfterTex.wrapT = THREE.ClampToEdgeWrapping;
    everAfterTex.anisotropy = 8;

    // 1. Two-Sided Stencil Aperture Mask
    this.stencilMaskScene = new THREE.Scene();
    const maskGeo = new THREE.PlaneGeometry(APERTURE_W, APERTURE_H);
    const maskMat = new THREE.MeshBasicMaterial({
      colorWrite: false,
      depthWrite: false,
      depthTest: true,
      side: THREE.DoubleSide,
      stencilWrite: true,
      stencilWriteMask: 0xff,
      stencilRef: 1,
      stencilFunc: THREE.AlwaysStencilFunc,
      stencilFuncMask: 0xff,
      stencilFail: THREE.KeepStencilOp,
      stencilZFail: THREE.KeepStencilOp,
      stencilZPass: THREE.ReplaceStencilOp,
    });
    this.stencilMaskMesh = new THREE.Mesh(maskGeo, maskMat);
    this.stencilMaskMesh.name = "EverAfter_StencilAperture";
    this.stencilMaskMesh.position.set(0, PORTAL_CENTER_Y, PORTAL_Z);
    this.stencilMaskScene.add(this.stencilMaskMesh);

    // 2. Fullscreen Far-Plane Depth Clear Quad (strictly inside stencil == 1)
    this.depthClearScene = new THREE.Scene();
    this.depthClearCamera = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1);
    const depthClearMat = applyPortalStencil(
      new THREE.ShaderMaterial({
        vertexShader: DEPTH_CLEAR_VERT,
        fragmentShader: DEPTH_CLEAR_FRAG,
        colorWrite: false,
        depthWrite: true,
        depthTest: true,
        depthFunc: THREE.AlwaysDepth,
      })
    );
    const depthClearQuad = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), depthClearMat);
    depthClearQuad.frustumCulled = false;
    this.depthClearScene.add(depthClearQuad);

    this.depthOnlyMat = new THREE.MeshBasicMaterial({
      colorWrite: false,
      depthWrite: true,
      depthTest: true,
      side: THREE.DoubleSide,
    });

    // 3. Blender-Matched Front (-Z) & Back (+Z) 3D Ever-After Sub-Worlds
    this.frontWorld = buildEverAfterSubWorld(everAfterTex, +1.0);
    this.backWorld = buildEverAfterSubWorld(everAfterTex, -1.0);

    // 4. EffectComposer Passes
    this.stencilPass = new EverAfterStencilPass(this, mainScene, camera);
    this.transitionPass = new ShaderPass(WALKTHROUGH_TRANSITION_SHADER);
    this.transitionPass.material.depthTest = false;
    this.transitionPass.material.depthWrite = false;
    this.transitionPass.enabled = false;
    this.transitionPass.uniforms.uAspect.value = window.innerWidth / Math.max(1, window.innerHeight);
  }

  registerDoorLeafLayer() {
    const seen = new Set();
    const addToDoorLeafLayer = (obj) => {
      if (!obj.isMesh) return;
      obj.layers.enable(DOOR_LEAF_LAYER);
      const mats = Array.isArray(obj.material) ? obj.material : [obj.material];
      for (const m of mats) {
        if (m && !seen.has(m)) {
          seen.add(m);
          this.doorLeafMaterials.push(m);
        }
      }
    };

    if (this.hingePivot) {
      this.hingePivot.traverse(addToDoorLeafLayer);
    }
    // Static inner-jamb hardware sitting behind PORTAL_Z (+0.036) inside the aperture:
    // re-render the 3 barrel hinges & brass strike plate inside stencil == 1 so they never vanish from the front!
    if (this.doorRoot) {
      this.doorRoot.traverse((obj) => {
        if (!obj.isMesh) return;
        const name = obj.name || "";
        if (name.startsWith("DoorHinge") || name === "DoorFrame_StrikePlate") {
          addToDoorLeafLayer(obj);
        }
      });
    }

    // Dedicated Ever-After + Outside-Doorway-Spill lighting rig on DOOR_LEAF_LAYER ONLY:
    // - Never affects the sunlit outside courtyard (layer 0)
    // - Never casts daytime doorframe shadows onto the door leaf standing inside the Ever-After!
    // - Smoothly blends from exact outside afternoon sunlight (at 2° crack — zero snap!) into
    //   a natural mix of warm outside daylight pouring THROUGH the doorway (+Z) + cool Ever-After
    //   starlight from inside (-Z) as the door swings deeper into the Ever-After!
    this.doorOpenBlend = 0.0;
    this._hemiSkyOutside = new THREE.Color(0x5c96e8);
    this._hemiSkyInside = new THREE.Color(0xdce2ff);
    this._hemiGndOutside = new THREE.Color(0x16444e);
    this._hemiGndInside = new THREE.Color(0x204246);

    this.eaHemi = new THREE.HemisphereLight(0x5c96e8, 0x16444e, 0.95);
    this.eaHemi.name = "EverAfter_DoorHemiLight";
    this.eaHemi.layers.set(DOOR_LEAF_LAYER);
    this.mainScene.add(this.eaHemi);

    // Exact same direction as outside Sun_SummerKey (-0.52, 0.73, 0.44), castShadow = false:
    // pours warm outside sunlight through the open doorway onto the door face angled toward outside!
    this.eaOutsideSun = new THREE.DirectionalLight(0xfff0c8, 4.35);
    this.eaOutsideSun.name = "EverAfter_OutsideSunSpill";
    this.eaOutsideSun.position.set(-10.4, 14.6, 8.8);
    this.eaOutsideSun.castShadow = false;
    this.eaOutsideSun.layers.set(DOOR_LEAF_LAYER);
    this.mainScene.add(this.eaOutsideSun);

    // Soft warm daylight bounce coming directly through the open doorframe from the courtyard (+Z)
    this.eaDoorwayBounce = new THREE.DirectionalLight(0xfff3d8, 0.35);
    this.eaDoorwayBounce.name = "EverAfter_DoorwayBounce";
    this.eaDoorwayBounce.position.set(0.0, 1.6, 6.0);
    this.eaDoorwayBounce.castShadow = false;
    this.eaDoorwayBounce.layers.set(DOOR_LEAF_LAYER);
    this.mainScene.add(this.eaDoorwayBounce);

    this.eaVioletKey = new THREE.DirectionalLight(0xe6e0ff, 0.0);
    this.eaVioletKey.name = "EverAfter_DoorVioletKey";
    this.eaVioletKey.position.set(-5.0, 8.0, -7.0);
    this.eaVioletKey.castShadow = false;
    this.eaVioletKey.layers.set(DOOR_LEAF_LAYER);
    this.mainScene.add(this.eaVioletKey);

    this.eaCyanRim = new THREE.DirectionalLight(0xc4ebff, 0.0);
    this.eaCyanRim.name = "EverAfter_DoorCyanRim";
    this.eaCyanRim.position.set(7.5, 3.8, -5.0);
    this.eaCyanRim.castShadow = false;
    this.eaCyanRim.layers.set(DOOR_LEAF_LAYER);
    this.mainScene.add(this.eaCyanRim);

    this.mainScene.updateMatrixWorld(true);
    const doorOrigin = new THREE.Vector3();
    if (this.doorRoot) {
      this.doorRoot.getWorldPosition(doorOrigin);
      this.doorRoot.traverse((obj) => {
        if (obj.isMesh) obj.layers.enable(DOOR_OCCLUDER_LAYER);
      });
    }
    const tmpBox = new THREE.Box3();
    const tmpCenter = new THREE.Vector3();
    this.mainScene.traverse((obj) => {
      if (!obj.isMesh) return;
      const name = obj.name || "";
      if (name === "ShinkaiSkyDome" || name === "Courtyard_WaterSurface" || name.startsWith("InteriorPuddle_")) {
        return;
      }
      tmpBox.setFromObject(obj);
      if (!tmpBox.isEmpty()) {
        tmpBox.getCenter(tmpCenter);
        if (tmpCenter.distanceTo(doorOrigin) < 3.6) {
          obj.layers.enable(DOOR_OCCLUDER_LAYER);
        }
      }
    });
  }

  setSize(width, height) {
    this.transitionPass.uniforms.uAspect.value = width / Math.max(1, height);
  }

  renderPortalIntoCurrentTarget(renderer, mainScene, camera, needsDepthPrepass = false) {
    if (!this.isOpen) return;

    this.doorRoot.updateMatrixWorld();
    this._invMatrix.copy(this.doorRoot.matrixWorld).invert();
    this._tmpLocal.copy(camera.position).applyMatrix4(this._invMatrix);

    const distFromPlane = Math.abs(this._tmpLocal.z - PORTAL_Z);
    if (distFromPlane < 0.11 && Math.abs(this._tmpLocal.x) < 0.75) return;

    this._tmpPortalCenter.set(0, PORTAL_CENTER_Y, PORTAL_Z).applyMatrix4(this.doorRoot.matrixWorld);
    camera.getWorldDirection(this._tmpDir);
    const toPortal = this._tmpPortalCenter.sub(camera.position).normalize();
    if (this._tmpDir.dot(toPortal) < -0.25) return;

    const viewedFromFront = this._tmpLocal.z >= PORTAL_Z;
    const activeWorld = viewedFromFront ? this.frontWorld : this.backWorld;

    this.stencilMaskScene.matrixAutoUpdate = false;
    this.stencilMaskScene.matrix.copy(this.doorRoot.matrixWorld);
    this.stencilMaskScene.matrixWorld.copy(this.doorRoot.matrixWorld);
    this.stencilMaskScene.updateMatrixWorld(true);

    activeWorld.root.matrixAutoUpdate = false;
    activeWorld.root.matrix.copy(this.doorRoot.matrixWorld);
    activeWorld.root.matrixWorld.copy(this.doorRoot.matrixWorld);
    activeWorld.scene.updateMatrixWorld(true);

    const prevAutoClear = renderer.autoClear;
    const prevShadowAuto = renderer.shadowMap.autoUpdate;
    const prevLayersMask = camera.layers.mask;
    renderer.autoClear = false;
    renderer.shadowMap.autoUpdate = false;

    if (needsDepthPrepass) {
      const prevOverride = mainScene.overrideMaterial;
      renderer.clearDepth();
      mainScene.overrideMaterial = this.depthOnlyMat;
      camera.layers.set(DOOR_OCCLUDER_LAYER);
      renderer.render(mainScene, camera);
      camera.layers.mask = prevLayersMask;
      mainScene.overrideMaterial = prevOverride;
    }

    renderer.state.buffers.stencil.setMask(0xff);
    renderer.clearStencil();
    renderer.render(this.stencilMaskScene, camera);

    renderer.render(this.depthClearScene, this.depthClearCamera);
    renderer.render(activeWorld.scene, camera);

    if (viewedFromFront && this.doorLeafMaterials.length > 0) {
      for (const m of this.doorLeafMaterials) {
        m.stencilWrite = true;
        m.stencilWriteMask = 0x00;
        m.stencilRef = 1;
        m.stencilFunc = THREE.EqualStencilFunc;
        m.stencilFuncMask = 0xff;
        m.stencilFail = THREE.KeepStencilOp;
        m.stencilZFail = THREE.KeepStencilOp;
        m.stencilZPass = THREE.KeepStencilOp;
      }

      // Render the open door leaf inside the Ever-After stencil using our smoothly blended
      // outside-daylight-spill + Ever-After twilight lighting rig (zero abrupt snap & zero daytime doorframe shadows!)
      const prevEnv = mainScene.environment;
      const prevFog = mainScene.fog;
      mainScene.environment = null;
      mainScene.fog = null;
      shinkaiMaterialUniforms.uEverAfterDoorMode.value = this.doorOpenBlend;

      camera.layers.set(DOOR_LEAF_LAYER);
      renderer.render(mainScene, camera);

      shinkaiMaterialUniforms.uEverAfterDoorMode.value = 0.0;
      mainScene.environment = prevEnv;
      mainScene.fog = prevFog;

      for (const m of this.doorLeafMaterials) {
        m.stencilWrite = false;
        m.stencilWriteMask = 0xff;
        m.stencilFunc = THREE.AlwaysStencilFunc;
      }
      camera.layers.mask = prevLayersMask;
    }

    renderer.state.buffers.color.setMask(true);
    renderer.state.buffers.depth.setMask(true);
    renderer.state.buffers.depth.setFunc(THREE.LessEqualDepth);
    renderer.state.buffers.stencil.setMask(0xff);
    renderer.state.buffers.stencil.setTest(false);
    renderer.shadowMap.autoUpdate = prevShadowAuto;
    renderer.autoClear = prevAutoClear;
  }

  triggerWalkthroughPulse() {
    this.transitionTimer = 0.0;
    this.transitionCooldown = 0.65;
    this.transitionPass.uniforms.uSeed.value = Math.random() * 100.0 + 1.0;
    if (this.audio && typeof this.audio.playPortalCross === "function") {
      this.audio.playPortalCross();
    }
  }

  update(dt, camera, hingePivot, doorController) {
    const safeDt = Math.min(dt, 0.05);
    this.time += safeDt;

    const swingAngle = hingePivot ? Math.abs(hingePivot.rotation.y) : 0;
    this.isOpen = swingAngle > OPEN_THRESHOLD_RAD;

    // Smoothly transition door leaf lighting as it opens (2.3° -> 48°):
    // starts matched to outside sunlight (zero snap!) and settles into a natural blend of
    // warm outside daylight pouring through the doorway + cool Ever-After twilight from inside!
    const b = THREE.MathUtils.smoothstep(swingAngle, OPEN_THRESHOLD_RAD, 0.85);
    this.doorOpenBlend = b;
    if (this.eaHemi) {
      this.eaHemi.color.lerpColors(this._hemiSkyOutside, this._hemiSkyInside, b);
      this.eaHemi.groundColor.lerpColors(this._hemiGndOutside, this._hemiGndInside, b);
      this.eaHemi.intensity = THREE.MathUtils.lerp(0.95, 0.85, b);
      this.eaOutsideSun.intensity = THREE.MathUtils.lerp(4.35, 1.55, b);
      this.eaDoorwayBounce.intensity = THREE.MathUtils.lerp(0.30, 0.55, b);
      this.eaVioletKey.intensity = THREE.MathUtils.lerp(0.0, 1.05, b);
      this.eaCyanRim.intensity = THREE.MathUtils.lerp(0.0, 0.52, b);
    }

    for (const world of [this.frontWorld, this.backWorld]) {
      world.uniforms.sky.uTime.value = this.time;
      world.uniforms.meadow.uTime.value = this.time;
      world.uniforms.grass.uTime.value = this.time;
      world.uniforms.flower.uTime.value = this.time;
      world.uniforms.motes.uTime.value = this.time;
    }

    this.doorRoot.updateMatrixWorld();
    this._invMatrix.copy(this.doorRoot.matrixWorld).invert();
    this._tmpLocal.copy(camera.position).applyMatrix4(this._invMatrix);
    const localX = this._tmpLocal.x;
    const localZ = this._tmpLocal.z;

    const isPassable = doorController ? doorController.isPassable() : swingAngle > 0.6;

    if (this.transitionCooldown > 0) {
      this.transitionCooldown = Math.max(0, this.transitionCooldown - safeDt);
    }

    if (
      this.prevLocalPos !== null &&
      isPassable &&
      this.transitionCooldown <= 0 &&
      Math.abs(localX) < 0.58 &&
      Math.abs(this.prevLocalPos.x) < 0.65
    ) {
      const crossedFrontToBack = this.prevLocalPos.z >= PORTAL_Z && localZ < PORTAL_Z;
      const crossedBackToFront = this.prevLocalPos.z <= PORTAL_Z && localZ > PORTAL_Z;
      if (crossedFrontToBack || crossedBackToFront) {
        this.triggerWalkthroughPulse();
      }
    }

    if (!this.prevLocalPos) {
      this.prevLocalPos = new THREE.Vector3();
    }
    this.prevLocalPos.copy(this._tmpLocal);

    let pulseIntensity = 0.0;
    if (this.transitionTimer >= 0) {
      this.transitionTimer += safeDt;
      const p = this.transitionTimer / this.transitionDuration;
      if (p >= 1.0) {
        this.transitionTimer = -1;
        pulseIntensity = 0.0;
      } else {
        const attack = THREE.MathUtils.smoothstep(p, 0.0, 0.14);
        const decay = 1.0 - THREE.MathUtils.smoothstep(p, 0.22, 1.0);
        pulseIntensity = THREE.MathUtils.clamp(attack * decay, 0.0, 1.0);
      }
    }

    this.transitionPass.uniforms.uTime.value = this.time;
    this.transitionPass.uniforms.uIntensity.value = pulseIntensity;
    this.transitionPass.enabled = pulseIntensity > 0.002;
  }
}
