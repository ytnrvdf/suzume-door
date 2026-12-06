import * as THREE from "three";
import { getSharedNoiseTexture } from "./noiseTexture.js";

// Shared uniforms driven every frame from main.js for animated Cycles-style upward water-bounce caustics & Shinkai rim light
export const shinkaiMaterialUniforms = {
  uTime: { value: 0 },
  uSunDir: { value: new THREE.Vector3(-0.52, 0.73, 0.44).normalize() },
  uNoiseTex: { value: getSharedNoiseTexture() },
  uEverAfterDoorMode: { value: 0.0 },
};

// Vertical wall materials whose Cycles-baked swatches encode height-based waterline moss (V=0 bottom -> V=1 top)
const VERTICAL_GRADIENT_MATS = new Set([
  "Mat_ResortStucco_Left",
  "Mat_ResortStucco_Right",
  "Mat_ResortTrim_Sage",
  "Mat_InteriorMoldWall",
  "Mat_InteriorDado",
  "Mat_BrokenAC",
]);

// Per-material dirty brownish weathering profiles injected at runtime (no GLB rebuild needed!)
// warmTint: multiplies base color toward aged dusty/brownish tone
// dirtStrength: intensity of vertical rainwater brown streaks & patchy grime blotches
// waterlineStrength: dark muddy brown-olive grime rising from the flooded water (Y=0..1.25m)
const WALL_WEATHERING_PROFILES = {
  Mat_ResortStucco_Right: {
    // Neutralized weathered limestone-stone tint (prevents flat yellow-cream look, matches suzume_hero_16x9.png!)
    warmTint: new THREE.Color(0xc8ccc4),
    dirtColor: new THREE.Color(0x302e26),
    mossColor: new THREE.Color(0x22301f),
    dirtStrength: 0.64,
    waterlineStrength: 0.66,
  },
  Mat_ResortStucco_Left: {
    warmTint: new THREE.Color(0xb8c0be), // Cool weathered slate-concrete
    dirtColor: new THREE.Color(0x2b2923),
    mossColor: new THREE.Color(0x1e2c22),
    dirtStrength: 0.62,
    waterlineStrength: 0.70,
  },
  Mat_ResortTrim_Sage: {
    warmTint: new THREE.Color(0xb4beb2), // Weathered cool stone-sage trim
    dirtColor: new THREE.Color(0x2e2d24),
    mossColor: new THREE.Color(0x22301e),
    dirtStrength: 0.56,
    waterlineStrength: 0.60,
  },
  Mat_InteriorMoldWall: {
    warmTint: new THREE.Color(0xc8b596), // Damp stained brownish-beige interior plaster
    dirtColor: new THREE.Color(0x3d2a18),
    mossColor: new THREE.Color(0x273320),
    dirtStrength: 0.68,
    waterlineStrength: 0.52,
  },
  Mat_InteriorDado: {
    warmTint: new THREE.Color(0xb8aa96),
    dirtColor: new THREE.Color(0x362618),
    mossColor: new THREE.Color(0x222d20),
    dirtStrength: 0.50,
    waterlineStrength: 0.45,
  },
  Mat_ConcreteSill: {
    warmTint: new THREE.Color(0xcbbca4), // Dirty brownish weathered concrete walkways & sills
    dirtColor: new THREE.Color(0x453220),
    mossColor: new THREE.Color(0x293622),
    dirtStrength: 0.55,
    waterlineStrength: 0.65,
  },
  Mat_MortarRubble: {
    warmTint: new THREE.Color(0xc6b499),
    dirtColor: new THREE.Color(0x46321e),
    mossColor: new THREE.Color(0x2b3622),
    dirtStrength: 0.50,
    waterlineStrength: 0.45,
  },
  Mat_BrickCement: {
    warmTint: new THREE.Color(0xc9b89e),
    dirtColor: new THREE.Color(0x4a3520),
    mossColor: new THREE.Color(0x2c3622),
    dirtStrength: 0.48,
    waterlineStrength: 0.42,
  },
  Mat_BrokenAC: {
    warmTint: new THREE.Color(0xd2bfa0), // Rusted dirty brownish-beige AC casings
    dirtColor: new THREE.Color(0x4e321a),
    mossColor: new THREE.Color(0x2d3522),
    dirtStrength: 0.58,
    waterlineStrength: 0.35,
  },
};

/**
 * Injects world-space procedural brownish dirt, rainwater grime streaks, blotchy plaster stains,
 * and damp waterline weathering directly into Three.js MeshStandardMaterial without rebuilding the GLB!
 */
function applyDirtyWallWeathering(mat, profile, cacheKey) {
  mat.customProgramCacheKey = () => `suzume_dirty_wall_${cacheKey}`;

  mat.onBeforeCompile = (shader) => {
    shader.uniforms.uWarmTint = { value: profile.warmTint };
    shader.uniforms.uDirtColor = { value: profile.dirtColor };
    shader.uniforms.uMossColor = { value: profile.mossColor };
    shader.uniforms.uDirtStrength = { value: profile.dirtStrength };
    shader.uniforms.uWaterlineStrength = { value: profile.waterlineStrength };
    shader.uniforms.uTime = shinkaiMaterialUniforms.uTime;
    shader.uniforms.uSunDir = shinkaiMaterialUniforms.uSunDir;
    shader.uniforms.uNoiseTex = shinkaiMaterialUniforms.uNoiseTex;

    shader.vertexShader = shader.vertexShader
      .replace(
        "#include <common>",
        `#include <common>
        varying vec3 vWeatherWorldPos;
        varying vec3 vWeatherWorldNormal;`
      )
      .replace(
        "#include <begin_vertex>",
        `#include <begin_vertex>
        vec4 _wPos = modelMatrix * vec4(transformed, 1.0);
        vWeatherWorldPos = _wPos.xyz;
        vWeatherWorldNormal = normalize(mat3(modelMatrix) * objectNormal);`
      );

    shader.fragmentShader = shader.fragmentShader
      .replace(
        "#include <common>",
        `#include <common>
        uniform vec3 uWarmTint;
        uniform vec3 uDirtColor;
        uniform vec3 uMossColor;
        uniform float uDirtStrength;
        uniform float uWaterlineStrength;
        uniform float uTime;
        uniform vec3 uSunDir;
        uniform sampler2D uNoiseTex;
        varying vec3 vWeatherWorldPos;
        varying vec3 vWeatherWorldNormal;

        float _wNoise(vec2 p) {
          return texture2D(uNoiseTex, p * 0.125).r;
        }
        float _wFbm(vec2 p) {
          return texture2D(uNoiseTex, p * 0.16).g;
        }`
      )
      .replace(
        "#include <map_fragment>",
        `#include <map_fragment>
        {
          // Continuous cylindrical + triplanar-like coordinate around the rotunda walls
          float wallU = atan(vWeatherWorldPos.x, vWeatherWorldPos.z) * 5.8 + (vWeatherWorldPos.x + vWeatherWorldPos.z) * 0.28;
          float wallY = vWeatherWorldPos.y;

          // 1. Multi-scale organic grime, brushstroke grain & aged stucco unevenness
          float blotch      = _wFbm(vec2(wallU * 0.34, wallY * 0.40));
          float detailGrime = _wFbm(vec2(wallU * 1.85, wallY * 1.95));
          // Subtle painterly directional stucco/brushstroke micro-grain (breaks up flat CG look!)
          float brushGrain  = _wNoise(vec2(wallU * 9.5 + wallY * 2.2, wallY * 3.8)) * 0.55
                            + _wNoise(vec2(wallU * 22.0, wallY * 22.0)) * 0.45;

          // 2. Vertical rainwater brown grime streaks + pale chalky mineral efflorescence streaks
          float streak      = _wFbm(vec2(wallU * 1.65, wallY * 0.20));
          float streakMask  = smoothstep(0.45, 0.78, streak) * (0.55 + 0.45 * detailGrime);
          float chalkStreak = smoothstep(0.64, 0.86, _wFbm(vec2(wallU * 2.4 + 5.1, wallY * 0.28)));

          // 3. Peeling stucco patches revealing darker raw weathered concrete underneath (with crisp edge shadow!)
          float peelField   = _wFbm(vec2(wallU * 0.78 + 3.2, wallY * 0.85 - 1.4));
          float peelInner   = smoothstep(0.63, 0.68, peelField);
          float peelEdge    = smoothstep(0.59, 0.635, peelField) * (1.0 - peelInner);

          // 4. Fine hairline plaster cracks
          float crackDist   = abs(_wNoise(vec2(wallU * 1.6 + blotch * 1.4, wallY * 1.5 - blotch * 1.1)) - 0.5);
          float hairlineCrk = (1.0 - smoothstep(0.0, 0.024, crackDist)) * smoothstep(0.35, 0.75, detailGrime);

          // 5. Shinkai architectural height gradient + dark rain-drip shadow aprons under eaves/cornices!
          float hNorm = clamp(wallY / 8.5, 0.0, 1.0);
          vec3 heightGrade = mix(vec3(0.76, 0.82, 0.86), vec3(1.03, 0.99, 0.93), smoothstep(0.0, 0.32, hNorm));
          heightGrade = mix(heightGrade, vec3(1.08, 1.06, 1.03), smoothstep(0.52, 0.95, hNorm));
          float eaveShadow1 = exp(-pow((wallY - 4.45) * 2.6, 2.0)) * 0.26 * (0.6 + 0.4 * streak);
          float eaveShadow2 = exp(-pow((wallY - 8.05) * 2.4, 2.0)) * 0.22 * (0.6 + 0.4 * streak);

          // 6. Waterline muddy brown-olive grime & damp mineral stains rising from Y = 0
          float wlJitter      = (_wNoise(vec2(wallU * 0.9, 1.7)) - 0.5) * 0.55;
          float waterlineMask = (1.0 - smoothstep(-0.05, 1.30 + wlJitter, wallY)) * uWaterlineStrength;

          // 7. Upward-facing horizontal ledges collect extra dusty brown dirt
          float ledgeDirt = smoothstep(0.45, 0.92, vWeatherWorldNormal.y) * 0.38;

          // Apply weathered stone tint + slightly desaturate overly creamy baked albedo + height gradient
          float _baseLum = dot(diffuseColor.rgb, vec3(0.2126, 0.7152, 0.0722));
          diffuseColor.rgb = mix(vec3(_baseLum), diffuseColor.rgb, 0.74);
          diffuseColor.rgb *= uWarmTint * heightGrade;
          diffuseColor.rgb *= (0.85 + 0.30 * brushGrain);

          // Exposed raw grey-brown concrete inside peeling stucco patches + crisp edge shadow
          vec3 rawConcrete = mix(vec3(0.24, 0.23, 0.21), vec3(0.35, 0.31, 0.26), detailGrime);
          diffuseColor.rgb = mix(diffuseColor.rgb, rawConcrete, peelInner * uDirtStrength * 0.82);
          diffuseColor.rgb *= (1.0 - peelEdge * 0.34);

          // Layer earthy brown rainwater streaks, blotches & ledge dirt
          float totalBrownDirt = clamp(
            (smoothstep(0.32, 0.78, blotch) * 0.48 + streakMask * 0.62 + ledgeDirt) * uDirtStrength,
            0.0,
            0.74
          );
          vec3 earthyDirt = mix(uDirtColor, uDirtColor * vec3(1.24, 0.98, 0.76), detailGrime);
          diffuseColor.rgb = mix(diffuseColor.rgb, earthyDirt, totalBrownDirt);

          // Subtle pale chalky water-mineral efflorescence streaks
          diffuseColor.rgb = mix(diffuseColor.rgb, vec3(0.78, 0.75, 0.68), chalkStreak * 0.18 * (1.0 - waterlineMask));

          // Under-eave drip darkening & fine hairline cracks
          diffuseColor.rgb *= (1.0 - eaveShadow1 - eaveShadow2);
          diffuseColor.rgb = mix(diffuseColor.rgb, uDirtColor * 0.38, hairlineCrk * 0.45);

          // Layer damp brown-olive & moss grime near the flooded waterline
          vec3 wlCol = mix(uDirtColor * 0.62, uMossColor, smoothstep(0.32, 0.72, detailGrime));
          diffuseColor.rgb = mix(diffuseColor.rgb, wlCol, clamp(waterlineMask * (0.68 + 0.32 * blotch), 0.0, 0.76));
        }`
      )
      .replace(
        "#include <roughnessmap_fragment>",
        `#include <roughnessmap_fragment>
        {
          float _rU = atan(vWeatherWorldPos.x, vWeatherWorldPos.z) * 5.8 + (vWeatherWorldPos.x + vWeatherWorldPos.z) * 0.28;
          float _rN = _wNoise(vec2(_rU * 1.4, vWeatherWorldPos.y * 1.2));
          float _wlWet = (1.0 - smoothstep(-0.02, 0.65, vWeatherWorldPos.y)) * uWaterlineStrength;
          // Dusty dry grime increases roughness; damp waterline slightly lowers roughness for wet sheen
          roughnessFactor = clamp(roughnessFactor + (_rN - 0.42) * 0.16 - _wlWet * 0.26, 0.22, 0.98);
        }`
      )
      .replace(
        "#include <normal_fragment_maps>",
        `#include <normal_fragment_maps>
        {
          // Screen-space procedural stucco plaster micro-grain & chipped mortar bump so walls catch real grazing light!
          float _bU = atan(vWeatherWorldPos.x, vWeatherWorldPos.z) * 5.8 + (vWeatherWorldPos.x + vWeatherWorldPos.z) * 0.28;
          float _bY = vWeatherWorldPos.y;
          float _stuccoH = _wNoise(vec2(_bU * 14.0, _bY * 14.0)) * 0.45
                         + _wNoise(vec2(_bU * 4.2,  _bY * 4.2))  * 0.55;
          // Subtle horizontal Showa concrete formwork / plaster seam every ~1.4m
          float _seam = smoothstep(0.95, 1.0, abs(sin(_bY * 2.25)));
          float _hTotal = _stuccoH - _seam * 0.35;
          vec3 _dPosX = dFdx(vWeatherWorldPos);
          vec3 _dPosY = dFdy(vWeatherWorldPos);
          float _dHx = dFdx(_hTotal);
          float _dHy = dFdy(_hTotal);
          vec3 _surfGrad = normalize(cross(_dPosX, _dPosY) + vec3(0.0, 0.0, 1e-5));
          vec3 _bump = (_dPosX * _dHx + _dPosY * _dHy) * 0.32;
          normal = normalize(normal - _bump * (1.0 - abs(_surfGrad.y) * 0.3));
        }`
      )
      .replace(
        "#include <dithering_fragment>",
        `{
          // Cycles-inspired upward turquoise water-bounce GI & animated caustic shimmer on lower walls/arches!
          float _hFade = (1.0 - smoothstep(0.0, 5.8, vWeatherWorldPos.y)) * smoothstep(-0.2, 0.08, vWeatherWorldPos.y);
          float _inCourtyard = 1.0 - smoothstep(16.5, 20.5, length(vWeatherWorldPos.xz - vec2(0.0, -1.2)));
          vec3 _wN = normalize(vWeatherWorldNormal);
          float _downFacing = clamp(-_wN.y * 0.65 + 0.55, 0.0, 1.0);
          float _c1 = _wNoise(vWeatherWorldPos.xz * 1.15 + vec2(uTime * 0.36, -uTime * 0.26) + vWeatherWorldPos.y * 0.45);
          float _c2 = _wNoise(vWeatherWorldPos.xz * 1.55 - vec2(uTime * 0.28,  uTime * 0.34) - vWeatherWorldPos.y * 0.35);
          float _caustic = pow(clamp(1.0 - abs(_c1 - _c2) * 3.8, 0.0001, 1.0), 2.5);
          vec3 _waterBounce = vec3(0.032, 0.125, 0.155) * (0.45 + 0.85 * _caustic);
          gl_FragColor.rgb += _waterBounce * _hFade * _downFacing * _inCourtyard * 0.22;

          // Makoto Shinkai chromatic light/shadow shift:
          // Deep cool slate-teal in shadow; crisp neutral-warm sunlit stone in direct sun (no flat yellow wash!)
          vec3 _V = normalize(cameraPosition - vWeatherWorldPos);
          float _ndSun = dot(_wN, normalize(uSunDir));
          float _sunFace = smoothstep(-0.22, 0.62, _ndSun);
          float _sunZone = smoothstep(-3.5, 2.8, vWeatherWorldPos.x);
          float _litFactor = _sunFace * (0.28 + 0.72 * _sunZone);
          vec3 _shinkaiGrade = mix(vec3(0.72, 0.88, 1.08), vec3(1.03, 1.01, 0.96), _litFactor);
          gl_FragColor.rgb *= _shinkaiGrade;

          // Subtle Shinkai golden sunlight grazing rim on sunlit wall/trim edges
          float _rim = pow(clamp(1.0 - max(dot(_wN, _V), 0.0), 0.0001, 1.0), 3.2);
          gl_FragColor.rgb += vec3(1.0, 0.93, 0.74) * _rim * _litFactor * 0.09;

          // Push aerial perspective out to distant structures only (never milky-haze the 18m rotunda walls!)
          float _camDist = length(cameraPosition - vWeatherWorldPos);
          float _aerial = smoothstep(34.0, 92.0, _camDist) * 0.12;
          gl_FragColor.rgb = mix(gl_FragColor.rgb, vec3(0.28, 0.56, 0.88), _aerial);
        }
        #include <dithering_fragment>`
      );
  };
}

/**
 * Makoto Shinkai painterly oxidized steel & flaky multi-tone rust shader for dome girders,
 * rooftop picket fences, window mullions & bronze pipes (zero GLB rebuild needed!):
 * - Multi-tone weathered blue-grey iron, peeling primer, crusty dark oxide & burnt-orange flaky rust
 * - True metallic vs. matte-rust roughness/metalness contrast + pitted corrosion micro-bump
 * - Upward turquoise water-bounce caustics + Shinkai cool-shadow / warm-sunlit edge rim!
 */
function applyShinkaiRustedMetal(mat, cacheKey, isBronze = false) {
  mat.customProgramCacheKey = () => `suzume_rusted_metal_${cacheKey}`;

  mat.onBeforeCompile = (shader) => {
    shader.uniforms.uTime = shinkaiMaterialUniforms.uTime;
    shader.uniforms.uSunDir = shinkaiMaterialUniforms.uSunDir;
    shader.uniforms.uNoiseTex = shinkaiMaterialUniforms.uNoiseTex;
    shader.uniforms.uIsBronze = { value: isBronze ? 1.0 : 0.0 };

    shader.vertexShader = shader.vertexShader
      .replace(
        "#include <common>",
        `#include <common>
        varying vec3 vMetalWorldPos;
        varying vec3 vMetalWorldNormal;`
      )
      .replace(
        "#include <begin_vertex>",
        `#include <begin_vertex>
        vMetalWorldPos = (modelMatrix * vec4(transformed, 1.0)).xyz;
        vMetalWorldNormal = normalize(mat3(modelMatrix) * objectNormal);`
      );

    shader.fragmentShader = shader.fragmentShader
      .replace(
        "#include <common>",
        `#include <common>
        uniform float uTime;
        uniform vec3 uSunDir;
        uniform sampler2D uNoiseTex;
        uniform float uIsBronze;
        varying vec3 vMetalWorldPos;
        varying vec3 vMetalWorldNormal;

        float _mNoise(vec2 p) {
          return texture2D(uNoiseTex, p * 0.125).r;
        }
        float _mFbm(vec2 p) {
          return texture2D(uNoiseTex, p * 0.16).b;
        }`
      )
      .replace(
        "#include <map_fragment>",
        `#include <map_fragment>
        {
          // Continuous 3D-projected coordinates so curved dome ribs & vertical columns never stretch
          vec2 mUv = vec2(vMetalWorldPos.x * 0.75 + vMetalWorldPos.z * 0.65, vMetalWorldPos.y);
          float macroRust = _mFbm(mUv * 0.85);
          float flakeRust = _mFbm(mUv * 3.8 + vec2(macroRust * 1.4));
          float pitGrain  = _mNoise(mUv * 18.0);
          float dripRust  = smoothstep(0.52, 0.84, _mFbm(vec2(mUv.x * 3.2, mUv.y * 0.35)));

          // Upward-facing flanges & lower waterline steel corrode more heavily
          float upFlange = smoothstep(0.25, 0.85, vMetalWorldNormal.y) * 0.28;
          float wetBase  = (1.0 - smoothstep(0.0, 1.8, vMetalWorldPos.y)) * 0.32;
          float rustMask = clamp(smoothstep(0.32, 0.72, macroRust * 0.62 + flakeRust * 0.38 + upFlange + wetBase), 0.0, 1.0);
          float orangeBloom = smoothstep(0.54, 0.84, flakeRust) * rustMask;

          if (uIsBronze > 0.5) {
            // Aged hot-spring bronze pipe: dark tarnished bronze + verdigris teal patina + rust streaks
            vec3 darkBronze = vec3(0.20, 0.12, 0.07);
            vec3 verdigris  = vec3(0.14, 0.34, 0.28);
            vec3 warmCopper = vec3(0.42, 0.23, 0.12);
            vec3 bCol = mix(darkBronze, warmCopper, smoothstep(0.35, 0.75, macroRust));
            bCol = mix(bCol, verdigris, smoothstep(0.52, 0.82, flakeRust + wetBase * 0.6) * 0.65);
            bCol *= (0.84 + 0.32 * pitGrain);
            diffuseColor.rgb = mix(diffuseColor.rgb * 0.55, bCol, 0.78);
          } else {
            // Oxidized blue-grey bare iron + faded industrial primer + dark crust oxide + warm orange rust blooms
            vec3 bareIron    = vec3(0.22, 0.26, 0.30);
            vec3 fadedPrimer = vec3(0.30, 0.35, 0.34);
            vec3 darkOxide   = vec3(0.14, 0.07, 0.045);
            vec3 orangeRust  = vec3(0.46, 0.19, 0.075);

            vec3 baseMetal = mix(bareIron, fadedPrimer, smoothstep(0.35, 0.72, macroRust));
            vec3 rustCol   = mix(darkOxide, orangeRust, orangeBloom * 0.85 + dripRust * 0.25);
            vec3 finalCol  = mix(baseMetal, rustCol, rustMask * 0.88);
            finalCol *= (0.82 + 0.36 * pitGrain);

            diffuseColor.rgb = mix(diffuseColor.rgb * 0.45, finalCol, 0.82);
          }
        }`
      )
      .replace(
        "#include <roughnessmap_fragment>",
        `#include <roughnessmap_fragment>
        {
          vec2 _mrUv = vec2(vMetalWorldPos.x * 0.75 + vMetalWorldPos.z * 0.65, vMetalWorldPos.y);
          float _rMask = smoothstep(0.34, 0.72, _mFbm(_mrUv * 1.4));
          // Bare oxidized iron stays semi-glossy (0.36) to catch sky/sun glints; crusty rust is matte (0.88)!
          roughnessFactor = mix(0.34, 0.88, _rMask);
        }`
      )
      .replace(
        "#include <metalnessmap_fragment>",
        `#include <metalnessmap_fragment>
        {
          vec2 _mmUv = vec2(vMetalWorldPos.x * 0.75 + vMetalWorldPos.z * 0.65, vMetalWorldPos.y);
          float _rMask = smoothstep(0.34, 0.72, _mFbm(_mmUv * 1.4));
          // Exposed metal stays metallic (0.72); flaky rust crust turns non-metallic dielectric (0.05)!
          metalnessFactor = mix(0.72, 0.05, _rMask);
        }`
      )
      .replace(
        "#include <normal_fragment_maps>",
        `#include <normal_fragment_maps>
        {
          vec2 _mbUv = vec2(vMetalWorldPos.x * 0.75 + vMetalWorldPos.z * 0.65, vMetalWorldPos.y);
          float _pitH = _mNoise(_mbUv * 22.0) * 0.45 + _mFbm(_mbUv * 4.5) * 0.55;
          vec3 _dPX = dFdx(vMetalWorldPos);
          vec3 _dPY = dFdy(vMetalWorldPos);
          vec3 _bump = (_dPX * dFdx(_pitH) + _dPY * dFdy(_pitH)) * 0.38;
          normal = normalize(normal - _bump);
        }`
      )
      .replace(
        "#include <dithering_fragment>",
        `{
          // Upward turquoise water-bounce caustics on lower dome arches & pipes
          float _hFade = (1.0 - smoothstep(0.0, 6.8, vMetalWorldPos.y)) * smoothstep(-0.2, 0.05, vMetalWorldPos.y);
          vec3 _wN = normalize(vMetalWorldNormal);
          float _downFacing = clamp(-_wN.y * 0.72 + 0.48, 0.0, 1.0);
          float _c1 = _mNoise(vMetalWorldPos.xz * 1.25 + vec2(uTime * 0.38, -uTime * 0.28) + vMetalWorldPos.y * 0.4);
          float _c2 = _mNoise(vMetalWorldPos.xz * 1.65 - vec2(uTime * 0.30,  uTime * 0.36) - vMetalWorldPos.y * 0.35);
          float _caustic = pow(clamp(1.0 - abs(_c1 - _c2) * 3.8, 0.0001, 1.0), 2.5);
          gl_FragColor.rgb += vec3(0.05, 0.20, 0.24) * (0.45 + 0.85 * _caustic) * _hFade * _downFacing * 0.55;

          // Makoto Shinkai cool-cobalt shadow vs warm-golden sunlit metal rim!
          vec3 _V = normalize(cameraPosition - vMetalWorldPos);
          float _sunFace = smoothstep(-0.2, 0.65, dot(_wN, normalize(uSunDir)));
          float _sunZone = smoothstep(-3.0, 2.5, vMetalWorldPos.x);
          float _lit = _sunFace * (0.35 + 0.65 * _sunZone);
          gl_FragColor.rgb *= mix(vec3(0.84, 0.96, 1.15), vec3(1.08, 1.01, 0.90), _lit);

          float _rim = pow(clamp(1.0 - max(dot(_wN, _V), 0.0), 0.0001, 1.0), 2.8);
          gl_FragColor.rgb += vec3(1.0, 0.92, 0.74) * _rim * _lit * 0.20;
        }
        #include <dithering_fragment>`
      );
  };
}

/**
 * Adds Cycles-style upward turquoise water-bounce caustics & warm sunlight rim highlights
 * to hero door, rusted steel dome ribs, and brick rubble without modifying their baked UV atlases!
 */
function applyShinkaiWaterBounce(mat, cacheKey, bounceIntensity = 0.45) {
  mat.customProgramCacheKey = () => `suzume_water_bounce_${cacheKey}`;

  mat.onBeforeCompile = (shader) => {
    shader.uniforms.uTime = shinkaiMaterialUniforms.uTime;
    shader.uniforms.uSunDir = shinkaiMaterialUniforms.uSunDir;
    shader.uniforms.uNoiseTex = shinkaiMaterialUniforms.uNoiseTex;
    shader.uniforms.uEverAfterDoorMode = shinkaiMaterialUniforms.uEverAfterDoorMode;
    shader.uniforms.uBounceIntensity = { value: bounceIntensity };

    shader.vertexShader = shader.vertexShader
      .replace(
        "#include <common>",
        `#include <common>
        varying vec3 vGiWorldPos;
        varying vec3 vGiWorldNormal;`
      )
      .replace(
        "#include <begin_vertex>",
        `#include <begin_vertex>
        vGiWorldPos = (modelMatrix * vec4(transformed, 1.0)).xyz;
        vGiWorldNormal = normalize(mat3(modelMatrix) * objectNormal);`
      );

    shader.fragmentShader = shader.fragmentShader
      .replace(
        "#include <common>",
        `#include <common>
        uniform float uTime;
        uniform vec3 uSunDir;
        uniform sampler2D uNoiseTex;
        uniform float uEverAfterDoorMode;
        uniform float uBounceIntensity;
        varying vec3 vGiWorldPos;
        varying vec3 vGiWorldNormal;

        float _giNoise(vec2 p) {
          return texture2D(uNoiseTex, p * 0.125).r;
        }`
      )
      .replace(
        "#include <dithering_fragment>",
        `{
          vec3 _wN = normalize(vGiWorldNormal);
          vec3 _V = normalize(cameraPosition - vGiWorldPos);
          float _rim = pow(clamp(1.0 - max(dot(_wN, _V), 0.0), 0.0001, 1.0), 3.0);
          float _ea = clamp(uEverAfterDoorMode, 0.0, 1.0);

          // Outside sunlit courtyard water-caustics + warm sun rim
          float _hFade = (1.0 - smoothstep(0.0, 6.2, vGiWorldPos.y)) * smoothstep(-0.2, 0.05, vGiWorldPos.y);
          float _downOut = clamp(-_wN.y * 0.72 + 0.50, 0.0, 1.0);
          float _c1 = _giNoise(vGiWorldPos.xz * 1.25 + vec2(uTime * 0.38, -uTime * 0.28) + vGiWorldPos.y * 0.4);
          float _c2 = _giNoise(vGiWorldPos.xz * 1.65 - vec2(uTime * 0.30,  uTime * 0.36) - vGiWorldPos.y * 0.35);
          float _caustic = pow(clamp(1.0 - abs(_c1 - _c2) * 3.8, 0.0001, 1.0), 2.5);
          vec3 _waterBounce = vec3(0.05, 0.19, 0.22) * (0.48 + 0.85 * _caustic);
          float _sunFace = smoothstep(-0.1, 0.65, dot(_wN, normalize(uSunDir)));
          vec3 _outsideCol = gl_FragColor.rgb
            + _waterBounce * _hFade * _downOut * uBounceIntensity
            + vec3(1.0, 0.93, 0.76) * _rim * _sunFace * 0.14;

          // Inside Ever-After twilight mood + warm outside doorway daylight spill on faces angled toward +Z
          float _downIn = clamp(-_wN.y * 0.6 + 0.45, 0.0, 1.0);
          vec3 _meadowBounce = vec3(0.022, 0.068, 0.072) * _downIn * (1.0 - smoothstep(0.0, 2.4, vGiWorldPos.y));
          vec3 _twilightRim = vec3(0.46, 0.50, 0.72) * _rim * 0.14;
          float _doorwaySpill = smoothstep(-0.15, 0.85, dot(_wN, normalize(vec3(-0.22, 0.28, 0.93))));
          vec3 _insideTint = mix(vec3(0.92, 0.94, 1.03), vec3(1.01, 0.99, 0.97), _doorwaySpill * 0.65);
          vec3 _everAfterCol = gl_FragColor.rgb * _insideTint + _meadowBounce + _twilightRim * (1.0 - _doorwaySpill * 0.45);

          gl_FragColor.rgb = mix(_outsideCol, _everAfterCol, _ea);
        }
        #include <dithering_fragment>`
      );
  };
}

/**
 * Procedural cracked dirty concrete, muddy brown dust & damp water-stain floor shader
 * for Mat_InteriorDirtyFloor (exported untextured in the GLB) — zero GLB rebuild needed!
 */
function applyDirtyInteriorFloor(mat) {
  mat.color.setHex(0x6e6456);
  mat.roughness = 0.86;
  mat.metalness = 0.0;
  mat.envMapIntensity = 0.72;
  mat.customProgramCacheKey = () => "suzume_dirty_interior_floor";

  mat.onBeforeCompile = (shader) => {
    shader.uniforms.uNoiseTex = shinkaiMaterialUniforms.uNoiseTex;
    shader.vertexShader = shader.vertexShader
      .replace(
        "#include <common>",
        `#include <common>
        varying vec3 vFloorWorldPos;`
      )
      .replace(
        "#include <begin_vertex>",
        `#include <begin_vertex>
        vFloorWorldPos = (modelMatrix * vec4(transformed, 1.0)).xyz;`
      );

    shader.fragmentShader = shader.fragmentShader
      .replace(
        "#include <common>",
        `#include <common>
        uniform sampler2D uNoiseTex;
        varying vec3 vFloorWorldPos;

        float _fNoise(vec2 p) {
          return texture2D(uNoiseTex, p * 0.125).r;
        }
        float _fFbm(vec2 p) {
          return texture2D(uNoiseTex, p * 0.16).g;
        }`
      )
      .replace(
        "#include <map_fragment>",
        `#include <map_fragment>
        {
          vec2 xz = vFloorWorldPos.xz;
          float broad = _fFbm(xz * 0.34);
          float grit  = _fFbm(xz * 2.10);
          float fine  = _fNoise(xz * 8.5);

          // Cracked concrete & dark damp stain patches
          float crackLine = abs(_fNoise(xz * 1.45 + vec2(broad * 1.3)) - 0.5);
          float crack = 1.0 - smoothstep(0.0, 0.042, crackLine);

          vec3 baseConcrete = vec3(0.32, 0.29, 0.25);
          vec3 dustyPlaster = vec3(0.46, 0.41, 0.33);
          vec3 muddyDirt    = vec3(0.20, 0.14, 0.09);
          vec3 dampMoss     = vec3(0.14, 0.19, 0.13);

          vec3 col = mix(baseConcrete, dustyPlaster, smoothstep(0.35, 0.72, broad) * 0.65);
          col = mix(col, muddyDirt, smoothstep(0.44, 0.80, grit) * 0.72);
          col = mix(col, dampMoss, smoothstep(0.58, 0.85, _fFbm(xz * 0.65 + 4.2)) * 0.45);
          col *= (0.86 + 0.28 * fine);
          col = mix(col, vec3(0.09, 0.07, 0.06), crack * 0.58);

          diffuseColor.rgb = col;
        }`
      )
      .replace(
        "#include <roughnessmap_fragment>",
        `#include <roughnessmap_fragment>
        {
          float _damp = smoothstep(0.52, 0.82, _fFbm(vFloorWorldPos.xz * 0.55 + 2.1));
          roughnessFactor = mix(0.92, 0.42, _damp);
        }`
      );
  };
}

/**
 * Realistic aged Showa-era abandoned window & conservatory glass shader:
 * - Physical Fresnel (deep dark interior straight-on -> sharp sky/cloud reflection at grazing angles!)
 * - Dusty rainwater streaks, foggy mineral buildup & subtle green-teal soda-lime glass tint
 * - Eliminates the flat "baby-blue plastic sheet" look without rebuilding the GLB!
 */
function applyRealisticAgedGlass(mat, isConservatory) {
  // Deep dark interior cavity straight-on (matches moody dark windows in suzume_hero_16x9.png!)
  mat.color.setHex(isConservatory ? 0x0c1b24 : 0x040b12);
  mat.transparent = true;
  mat.opacity = isConservatory ? 0.56 : 0.78;
  mat.roughness = 0.08;
  mat.metalness = 0.12;
  mat.envMapIntensity = isConservatory ? 2.4 : 2.8;
  mat.depthWrite = false;
  mat.customProgramCacheKey = () => `suzume_aged_glass_${isConservatory ? "cons" : "win"}`;

  mat.onBeforeCompile = (shader) => {
    shader.uniforms.uIsConservatory = { value: isConservatory ? 1.0 : 0.0 };
    shader.uniforms.uNoiseTex = shinkaiMaterialUniforms.uNoiseTex;

    shader.vertexShader = shader.vertexShader
      .replace(
        "#include <common>",
        `#include <common>
        varying vec3 vGlassWorldPos;
        varying vec3 vGlassWorldNormal;`
      )
      .replace(
        "#include <begin_vertex>",
        `#include <begin_vertex>
        vGlassWorldPos = (modelMatrix * vec4(transformed, 1.0)).xyz;
        vGlassWorldNormal = normalize(mat3(modelMatrix) * objectNormal);`
      );

    shader.fragmentShader = shader.fragmentShader
      .replace(
        "#include <common>",
        `#include <common>
        uniform float uIsConservatory;
        uniform sampler2D uNoiseTex;
        varying vec3 vGlassWorldPos;
        varying vec3 vGlassWorldNormal;

        float _glNoise(vec2 p) {
          return texture2D(uNoiseTex, p * 0.125).r;
        }`
      )
      .replace(
        "#include <roughnessmap_fragment>",
        `#include <roughnessmap_fragment>
        {
          float _gU = atan(vGlassWorldPos.x, vGlassWorldPos.z) * 14.0 + (vGlassWorldPos.x + vGlassWorldPos.z) * 0.8;
          float _gY = vGlassWorldPos.y;
          float _dust = _glNoise(vec2(_gU * 0.9, _gY * 1.1)) * 0.6 + _glNoise(vec2(_gU * 3.1, _gY * 0.45)) * 0.4;
          float _streak = smoothstep(0.55, 0.84, _glNoise(vec2(_gU * 4.5, _gY * 0.35)));
          float _grime = clamp((_dust - 0.32) * 1.3 + _streak * 0.55, 0.0, 1.0);
          // Clean glass spots stay mirror-glossy (0.04); dusty/water-streaked patches turn hazy frosted (0.48)
          roughnessFactor = mix(0.04, 0.48, _grime);
        }`
      )
      .replace(
        "#include <dithering_fragment>",
        `{
          vec3 _V = normalize(cameraPosition - vGlassWorldPos);
          vec3 _N = normalize(vGlassWorldNormal);
          float _ndv = clamp(abs(dot(_N, _V)), 0.0, 1.0);
          // True glass Fresnel (IOR ~1.52): safe clamp >= 1e-4 prevents D3D11 pow(negative, 3.6) NaN!
          float _fresnel = 0.06 + 0.94 * pow(clamp(1.0 - _ndv, 0.0001, 1.0), 3.6);

          float _gU = atan(vGlassWorldPos.x, vGlassWorldPos.z) * 14.0 + (vGlassWorldPos.x + vGlassWorldPos.z) * 0.8;
          float _gY = vGlassWorldPos.y;
          float _dust = _glNoise(vec2(_gU * 0.9, _gY * 1.1)) * 0.6 + _glNoise(vec2(_gU * 3.1, _gY * 0.45)) * 0.4;
          float _streak = smoothstep(0.56, 0.85, _glNoise(vec2(_gU * 4.5, _gY * 0.35)));
          float _grime = clamp((_dust - 0.35) * 1.2 + _streak * 0.5, 0.0, 1.0);

          // Subtle dusty ochre-grey film on dirty glass areas
          vec3 _dustTint = vec3(0.42, 0.44, 0.38);
          gl_FragColor.rgb = mix(gl_FragColor.rgb, _dustTint, _grime * 0.30);

          // Crisp anime sky-blue reflection sheen at grazing angles
          vec3 _skyRefl = mix(vec3(0.18, 0.48, 0.85), vec3(0.75, 0.90, 1.0), smoothstep(0.15, 0.85, _fresnel));
          gl_FragColor.rgb = mix(gl_FragColor.rgb, gl_FragColor.rgb + _skyRefl * 0.65, _fresnel * (1.0 - _grime * 0.45));

          // Opacity follows physical Fresnel + dusty grime buildup
          float _baseAlpha = mix(0.22, 0.42, 1.0 - uIsConservatory);
          gl_FragColor.a = clamp(_baseAlpha + _fresnel * 0.54 + _grime * 0.24, 0.16, 0.92);
        }
        #include <dithering_fragment>`
      );
  };
}

function configureTexture(tex, wrapS, wrapT) {
  if (!tex) return;
  tex.wrapS = wrapS;
  tex.wrapT = wrapT;
  tex.anisotropy = 8;
  tex.needsUpdate = true;
}

/**
 * Configures real Blender Cycles-baked PBR textures (Base Color, Normal, Roughness, Metallic, AO)
 * plus the painted Shinkai mountain panorama and translucent glass exported in suzume_scene.glb.
 */
export function enhanceSceneMaterials(root) {
  const visitedMats = new Map();

  const toRemove = [];
  root.traverse((obj) => {
    const name = obj.name || "";
    // Hide/remove Cycles render-only Ever-After helper meshes exported from Blender
    // (the WebApp renders its own real-time 3D stencil-buffer Ever-After portal!)
    if (
      name.startsWith("EverAfter_") ||
      name.includes("PortalMask_RenderOnly")
    ) {
      obj.visible = false;
      toRemove.push(obj);
      return;
    }

    if (!obj.isMesh || !obj.material) return;
    const isWater = name === "Courtyard_WaterSurface" || name.startsWith("InteriorPuddle_");
    const isBackdrop = name === "MountainBackdrop_RenderOnly";
    const isHill = name.startsWith("DistantHill_");
    const matName0 = Array.isArray(obj.material) ? obj.material[0]?.name : obj.material.name;
    const isGlass =
      matName0 === "Mat_ConservatoryGlass" ||
      matName0 === "Mat_ResortWindowGlass" ||
      matName0 === "Mat_BrokenGlassShards";

    // Handle painted Shinkai mountain panorama (matches Blender's emission + straight-alpha sky cutout!)
    if (isBackdrop) {
      const srcMat = Array.isArray(obj.material) ? obj.material[0] : obj.material;
      const tex = srcMat?.map || srcMat?.emissiveMap || null;
      if (tex) {
        tex.wrapS = THREE.RepeatWrapping;
        tex.wrapT = THREE.ClampToEdgeWrapping;
        tex.colorSpace = THREE.SRGBColorSpace;
        tex.anisotropy = 8;
        tex.needsUpdate = true;
      }
      obj.material = new THREE.MeshBasicMaterial({
        map: tex,
        color: new THREE.Color(0xf4f9ff), // subtle bright aerial harmony with Shinkai sky
        transparent: true,
        alphaTest: 0.04,
        depthWrite: false,
        side: THREE.DoubleSide,
        fog: true,
      });
      obj.castShadow = false;
      obj.receiveShadow = false;
      obj.renderOrder = 0;
      return;
    }

    if (!isWater) {
      obj.receiveShadow = !isHill;
      obj.castShadow =
        !isHill &&
        !isGlass &&
        name !== "Courtyard_SubmergedFloor" &&
        name !== "DoorFoundation_InteriorFloorSlab";
    }

    const mats = Array.isArray(obj.material) ? obj.material : [obj.material];
    for (const mat of mats) {
      if (!mat || visitedMats.has(mat.uuid)) continue;
      visitedMats.set(mat.uuid, true);

      const mName = mat.name || "";

      // Render architectural, door, brick, dome & foliage meshes double-sided (matches Blender Cycles!)
      mat.side = THREE.DoubleSide;

      // Glass materials (realistic aged Showa glass with Fresnel sky reflection + dusty rainwater grime!)
      if (mName === "Mat_ConservatoryGlass" || mName === "Mat_ResortWindowGlass") {
        applyRealisticAgedGlass(mat, mName === "Mat_ConservatoryGlass");
        mat.needsUpdate = true;
        continue;
      }

      if (mName === "Mat_BrokenGlassShards") {
        mat.color.setHex(0xcff0fa);
        mat.transparent = true;
        mat.opacity = 0.62;
        mat.roughness = 0.06;
        mat.metalness = 0.25;
        mat.envMapIntensity = 2.0;
        mat.needsUpdate = true;
        continue;
      }

      // Untextured interior corridor floor exported in GLB -> procedural cracked muddy concrete!
      if (mName === "Mat_InteriorDirtyFloor" || name === "Interior_CorridorFloor") {
        applyDirtyInteriorFloor(mat);
        mat.needsUpdate = true;
        continue;
      }

      // Untextured right-side washed-out brick dwarf wall, traffic cone, signboard & gold ornament
      // (exported as flat [0.5, 0.5, 0.5] grey in GLB -> restored to exact Blender materials.py colors & weathering!)
      if (mName === "Mat_Brick_WashedOut") {
        mat.color.setRGB(0.38, 0.24, 0.19);
        mat.roughness = 0.88;
        mat.metalness = 0.0;
        mat.envMapIntensity = 0.72;
        applyDirtyWallWeathering(
          mat,
          {
            warmTint: new THREE.Color(0xd8c6bc),
            dirtColor: new THREE.Color(0x3a261c),
            mossColor: new THREE.Color(0x283422),
            dirtStrength: 0.55,
            waterlineStrength: 0.58,
          },
          mName
        );
        mat.needsUpdate = true;
        continue;
      }

      if (mName === "Mat_TrafficCone_Orange") {
        mat.color.setRGB(0.72, 0.14, 0.03);
        mat.roughness = 0.56;
        mat.metalness = 0.0;
        mat.envMapIntensity = 0.85;
        applyDirtyWallWeathering(
          mat,
          {
            warmTint: new THREE.Color(0xf2e4d8),
            dirtColor: new THREE.Color(0x3b2618),
            mossColor: new THREE.Color(0x2a2d1c),
            dirtStrength: 0.28,
            waterlineStrength: 0.42,
          },
          mName
        );
        mat.needsUpdate = true;
        continue;
      }

      if (mName === "Mat_TrafficCone_WhiteStripe") {
        mat.color.setRGB(0.86, 0.87, 0.84);
        mat.roughness = 0.32;
        mat.metalness = 0.05;
        mat.envMapIntensity = 1.25;
        mat.needsUpdate = true;
        continue;
      }

      if (mName === "Mat_Signboard_DirtyWhite") {
        mat.color.setRGB(0.78, 0.74, 0.58);
        mat.roughness = 0.84;
        mat.metalness = 0.0;
        mat.envMapIntensity = 0.75;
        applyDirtyWallWeathering(
          mat,
          {
            warmTint: new THREE.Color(0xefe6cc),
            dirtColor: new THREE.Color(0x4a3822),
            mossColor: new THREE.Color(0x2c3624),
            dirtStrength: 0.45,
            waterlineStrength: 0.25,
          },
          mName
        );
        mat.needsUpdate = true;
        continue;
      }

      if (mName === "Mat_RightArchGoldOrnament") {
        mat.color.setRGB(0.76, 0.56, 0.13);
        mat.roughness = 0.48;
        mat.metalness = 0.25;
        mat.envMapIntensity = 1.15;
        mat.needsUpdate = true;
        continue;
      }

      // Baked Hero UV Atlases (Door Leaf, Door Frame, Brick/Sill Rubble, Patio Umbrella)
      if (mName.startsWith("Mat_Baked_")) {
        configureTexture(mat.map, THREE.ClampToEdgeWrapping, THREE.ClampToEdgeWrapping);
        configureTexture(mat.normalMap, THREE.ClampToEdgeWrapping, THREE.ClampToEdgeWrapping);
        configureTexture(mat.roughnessMap, THREE.ClampToEdgeWrapping, THREE.ClampToEdgeWrapping);
        configureTexture(mat.metalnessMap, THREE.ClampToEdgeWrapping, THREE.ClampToEdgeWrapping);
        configureTexture(mat.aoMap, THREE.ClampToEdgeWrapping, THREE.ClampToEdgeWrapping);

        if (mat.aoMap) {
          mat.aoMapIntensity = 0.92;
        }
        if (mat.normalScale) {
          mat.normalScale.set(1.05, 1.05);
        }
        mat.envMapIntensity = 0.95;
        applyShinkaiWaterBounce(mat, mName, 0.36);
        mat.needsUpdate = true;
        continue;
      }

      // Swatch-Baked Cycles PBR Materials (seamless mirrored repeat across the 360° rotunda!)
      if (mat.map) {
        const wrapS = THREE.MirroredRepeatWrapping;
        const wrapT = VERTICAL_GRADIENT_MATS.has(mName)
          ? THREE.ClampToEdgeWrapping
          : THREE.MirroredRepeatWrapping;

        configureTexture(mat.map, wrapS, wrapT);
        configureTexture(mat.normalMap, wrapS, wrapT);
        configureTexture(mat.roughnessMap, wrapS, wrapT);
        configureTexture(mat.metalnessMap, wrapS, wrapT);

        if (mName === "Mat_AgedBrass" || mName === "Mat_BronzePipe" || mName === "Mat_RustedSteel") {
          mat.envMapIntensity = 1.25;
        } else if (mName === "Mat_SubmergedFlagstones") {
          mat.envMapIntensity = 0.65;
        } else {
          mat.envMapIntensity = 0.85;
        }

        // Inject painterly weathering, oxidized rust & water-bounce GI without rebuilding GLB
        const weatherProfile = WALL_WEATHERING_PROFILES[mName];
        if (weatherProfile) {
          applyDirtyWallWeathering(mat, weatherProfile, mName);
        } else if (
          mName === "Mat_RustedSteel" ||
          mName === "Mat_RooftopMetal" ||
          mName === "Mat_WindowMullions" ||
          mName === "Mat_BronzePipe"
        ) {
          applyShinkaiRustedMetal(mat, mName, mName === "Mat_BronzePipe");
        } else if (mName === "Mat_WeatheredBrick" || mName === "Mat_ResortMahogany") {
          applyShinkaiWaterBounce(mat, mName, 0.38);
        }

        mat.needsUpdate = true;
      } else if (WALL_WEATHERING_PROFILES[mName]) {
        applyDirtyWallWeathering(mat, WALL_WEATHERING_PROFILES[mName], mName);
        mat.needsUpdate = true;
      } else if (
        mName === "Mat_RustedSteel" ||
        mName === "Mat_RooftopMetal" ||
        mName === "Mat_WindowMullions" ||
        mName === "Mat_BronzePipe"
      ) {
        applyShinkaiRustedMetal(mat, mName, mName === "Mat_BronzePipe");
        mat.needsUpdate = true;
      }
    }
  });

  // Detach Blender's Cycles-only EverAfter helper objects completely from the WebGL scene graph
  for (const obj of toRemove) {
    if (obj.parent) obj.parent.remove(obj);
  }
}
