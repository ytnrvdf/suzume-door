import * as THREE from "three";
import { getSharedNoiseTexture } from "./noiseTexture.js";

const MAX_RIPPLES = 8;

const WATER_VERTEX_SHADER = /* glsl */ `
  uniform float uTime;
  uniform vec4 uRipples[${MAX_RIPPLES}]; // (x, z, startTime, strength)
  uniform float uWaveScale;
  uniform mat4 uTextureMatrix;

  varying vec3 vWorldPos;
  varying vec4 vReflectCoord;

  float computeWaveHeight(vec2 p, float t) {
    float h = 0.0;
    // Gentle summer breeze swells across the flooded rotunda
    h += sin(p.x * 1.05 + p.y * 0.62 + t * 1.25) * 0.0065;
    h += sin(p.x * -0.78 + p.y * 1.38 - t * 1.05) * 0.0050;
    h += cos(p.x * 2.05 - p.y * 1.65 + t * 1.75) * 0.0028;

    // Subtle concentric rings radiating from the freestanding hero door at (0, 0)
    float dDoor = length(p);
    h += sin(dDoor * 8.0 - t * 2.2) * exp(-dDoor * 0.34) * 0.0032;

    // Interactive expanding footstep & door-swing ripples
    for (int i = 0; i < ${MAX_RIPPLES}; i++) {
      vec4 rip = uRipples[i];
      float age = t - rip.z;
      if (rip.w > 0.001 && age > 0.0 && age < 3.6) {
        float dist = length(p - rip.xy);
        float radius = age * 1.45;
        float ringEnv = exp(-pow((dist - radius) * 3.4, 2.0));
        float timeFade = exp(-age * 1.25) * smoothstep(0.0, 0.08, age);
        h += sin((dist - radius) * 16.0) * ringEnv * timeFade * rip.w * 0.014;
      }
    }

    return h * uWaveScale;
  }

  void main() {
    vec4 worldPosition = modelMatrix * vec4(position, 1.0);
    float h = computeWaveHeight(worldPosition.xz, uTime);
    worldPosition.y += h;

    vWorldPos = worldPosition.xyz;
    vReflectCoord = uTextureMatrix * worldPosition;

    gl_Position = projectionMatrix * viewMatrix * worldPosition;
  }
`;

const WATER_FRAGMENT_SHADER = /* glsl */ `
  uniform float uTime;
  uniform sampler2D uReflectionMap;
  uniform sampler2D uNoiseTex;
  uniform float uUsePlanarReflect;
  uniform vec3 uSunDir;
  uniform vec3 uSunColor;
  uniform vec3 uSkyZenith;
  uniform vec3 uSkyHorizon;
  uniform vec3 uShallowColor;
  uniform vec3 uDeepColor;
  uniform vec4 uRipples[${MAX_RIPPLES}];
  uniform float uWaveScale;
  uniform float uBaseOpacity;

  varying vec3 vWorldPos;
  varying vec4 vReflectCoord;

  // Single-fetch hardware tileable noise & 4-octave FBM (replaces 12+ per-pixel FBM loops!)
  float noise(vec2 p) {
    return texture2D(uNoiseTex, p * 0.125).r;
  }

  float fbm(vec2 p) {
    return texture2D(uNoiseTex, p * 0.14).g;
  }

  float sampleHeight(vec2 p, float t) {
    float h = 0.0;
    // Breeze swells & elongated horizontal wind-ripple bands (matches Cycles water!)
    h += sin(p.x * 1.05 + p.y * 0.62 + t * 1.25) * 0.0085;
    h += sin(p.x * -0.78 + p.y * 1.38 - t * 1.05) * 0.0065;
    h += cos(p.x * 2.15 - p.y * 1.65 + t * 1.75) * 0.0036;
    // Subtle anisotropic capillary ripples
    h += (fbm(vec2(p.x * 1.6, p.y * 3.1) + vec2(t * 0.24, t * 0.18)) - 0.5) * 0.011;
    h += (fbm(vec2(p.x * 3.8, p.y * 5.2) - vec2(t * 0.32, -t * 0.22)) - 0.5) * 0.0048;

    // Concentric ripples around freestanding hero door
    float dDoor = length(p);
    h += sin(dDoor * 8.0 - t * 2.2) * exp(-dDoor * 0.34) * 0.0042;

    // Interactive footstep & door ripples
    for (int i = 0; i < ${MAX_RIPPLES}; i++) {
      vec4 rip = uRipples[i];
      float age = t - rip.z;
      if (rip.w > 0.001 && age > 0.0 && age < 3.6) {
        float dist = length(p - rip.xy);
        float radius = age * 1.45;
        float ringEnv = exp(-pow((dist - radius) * 3.2, 2.0));
        float timeFade = exp(-age * 1.25) * smoothstep(0.0, 0.08, age);
        h += sin((dist - radius) * 16.0) * ringEnv * timeFade * rip.w * 0.022;
      }
    }

    return h * uWaveScale;
  }

  void main() {
    vec2 p = vWorldPos.xz;

    // Smooth wave normal for realistic rippling mirror reflection
    float eps = 0.04;
    float hC = sampleHeight(p, uTime);
    float hX = sampleHeight(p + vec2(eps, 0.0), uTime);
    float hZ = sampleHeight(p + vec2(0.0, eps), uTime);
    vec3 N = normalize(vec3(hC - hX, eps * 0.92, hC - hZ));

    vec3 V = normalize(cameraPosition - vWorldPos);
    float NdotV = clamp(dot(N, V), 0.001, 1.0);

    // Physical Schlick Fresnel (IOR 1.333): safe clamp >= 1e-4 prevents D3D11 pow(<=0, 4.1) NaN!
    float fresnel = 0.025 + 0.975 * pow(clamp(1.0 - NdotV, 0.0001, 1.0), 4.1);
    fresnel = clamp(fresnel * 1.12, 0.08, 0.95);

    // Organic murky silt & stagnant surface-film masks (not too clean/mirror-perfect — believable abandoned rainwater!)
    float distFromCenter = length(p - vec2(0.0, -1.2));
    float shoreBias = smoothstep(10.5, 17.8, distFromCenter) * 0.42;
    float ruinBias  = (1.0 - smoothstep(0.6, 3.8, length(p - vec2(-0.6, 0.0)))) * 0.28;

    float siltMacro = fbm(p * 0.15 + vec2(2.7, -1.9));
    float siltSwirl = fbm(p * 0.48 + vec2(siltMacro * 1.35 + uTime * 0.008, -uTime * 0.006));
    float murkMask  = clamp(smoothstep(0.42, 0.80, siltMacro * 0.62 + siltSwirl * 0.38 + shoreBias + ruinBias), 0.0, 0.76);

    // Subtle patchy dusty pollen / oily stagnant surface film in pockets (softens mirror perfection!)
    float filmNoise = fbm(p * 0.34 + vec2(-4.2, 6.1) + vec2(uTime * 0.005, 0.0));
    float filmMask  = smoothstep(0.60, 0.85, filmNoise) * (0.40 + 0.60 * murkMask);

    // 1. Sample real-time planar mirror reflection (crisp in clear pockets, softly diffused in murky/filmy patches!)
    vec3 reflCol;
    if (uUsePlanarReflect > 0.5) {
      vec2 baseUV = vReflectCoord.xy / max(vReflectCoord.w, 0.0001);
      vec2 distort = vec2(N.x * 0.032, N.z * 0.052);
      vec2 reflUV = clamp(baseUV + distort, vec2(0.003), vec2(0.997));
      vec3 crispRefl = texture2D(uReflectionMap, reflUV).rgb;

      // 4-tap soft diffusion blur for murky/filmy water zones so reflections feel slightly hazy & imperfect
      float blurRad = (0.0045 + 0.0085 * murkMask) * max(murkMask, filmMask);
      if (blurRad > 0.001) {
        vec3 blurred = (
          texture2D(uReflectionMap, clamp(reflUV + vec2( blurRad,  blurRad * 0.7), vec2(0.003), vec2(0.997))).rgb +
          texture2D(uReflectionMap, clamp(reflUV + vec2(-blurRad,  blurRad * 0.7), vec2(0.003), vec2(0.997))).rgb +
          texture2D(uReflectionMap, clamp(reflUV + vec2( blurRad, -blurRad * 0.7), vec2(0.003), vec2(0.997))).rgb +
          texture2D(uReflectionMap, clamp(reflUV + vec2(-blurRad, -blurRad * 0.7), vec2(0.003), vec2(0.997))).rgb
        ) * 0.25;
        reflCol = mix(crispRefl, blurred, clamp(murkMask * 0.72 + filmMask * 0.55, 0.0, 0.90));
      } else {
        reflCol = crispRefl;
      }

      // Slight dirty yellowish-olive reflection tint in murky zones vs cool emerald-azure in clearer zones
      vec3 clearReflTint = vec3(0.90, 0.96, 0.96);
      vec3 murkyReflTint = vec3(0.94, 0.92, 0.76);
      reflCol *= mix(clearReflTint, murkyReflTint, murkMask * 0.65);
    } else {
      vec3 R = reflect(-V, N);
      float skyElev = clamp(R.y, 0.0001, 1.0);
      reflCol = mix(uSkyHorizon, uSkyZenith, pow(skyElev, 0.55));
    }

    // 2. Sun specular sparkle glints (softened in murky/filmy patches!)
    vec3 L = normalize(uSunDir);
    vec3 H = normalize(L + V);
    float specBroad = pow(clamp(dot(N, H), 0.0001, 1.0), 120.0) * 0.34;
    float specTight = pow(clamp(dot(N, H), 0.0001, 1.0), 580.0) * 1.45 * (1.0 - filmMask * 0.65);
    vec3 sunGlint = uSunColor * (specBroad + specTight) * (1.0 - murkMask * 0.35);

    // 3. Shallow water body tint: deep Cycles emerald-teal left, warm sunlit olive-teal right (suzume_hero_16x9.png!)
    float sunSide = smoothstep(-5.5, 4.5, p.x);
    vec3 shadedBody = vec3(0.012, 0.072, 0.082);
    vec3 sunlitBody = vec3(0.068, 0.112, 0.068);
    vec3 waterBody = mix(shadedBody, sunlitBody, sunSide);

    // Cloudy suspended yellowish-ochre & muddy brown silt in murky patches
    vec3 yellowMurk = mix(vec3(0.048, 0.068, 0.036), vec3(0.165, 0.145, 0.056), sunSide);
    vec3 brownSilt  = mix(vec3(0.036, 0.038, 0.024), vec3(0.108, 0.088, 0.042), sunSide);
    vec3 siltCol = mix(yellowMurk, brownSilt, smoothstep(0.35, 0.78, siltSwirl));
    waterBody = mix(waterBody, siltCol, murkMask * 0.82);

    // Subtle pale dusty-yellowish film sheen in stagnant pockets
    waterBody = mix(waterBody, vec3(0.20, 0.19, 0.11) * (0.55 + 0.45 * sunSide), filmMask * 0.32);

    // Deeper slate tint inside the sunken demolished pavilion footprint
    float inSunken = step(-0.96, p.x) * step(p.x, 6.60) * step(-6.40, p.y) * step(p.y, 0.0);
    waterBody = mix(waterBody, uDeepColor, inSunken * 0.38);

    // Delicate sunlit underwater caustic shimmer (stronger in clearer pockets, muted in murky silt)
    float c1 = fbm(p * 3.0 + vec2(uTime * 0.38, -uTime * 0.28));
    float c2 = fbm(p * 3.6 - vec2(uTime * 0.31, uTime * 0.36));
    float caustic = pow(clamp(1.0 - abs(c1 - c2) * 4.2, 0.0001, 1.0), 3.0);
    waterBody += vec3(0.13, 0.16, 0.09) * caustic * (0.22 + 0.52 * sunSide) * (1.0 - murkMask * 0.72);

    // Dampen mirror Fresnel slightly in murky/filmy patches while preserving jewel-like Cycles sky/dome reflections!
    float effectiveFresnel = fresnel * (1.0 - murkMask * 0.28 - filmMask * 0.18);
    vec3 color = mix(waterBody, reflCol, effectiveFresnel) + sunGlint;

    // Clearer pockets reveal submerged flagstones below; murky silt patches turn cloudier & more opaque!
    float localBaseOpacity = mix(uBaseOpacity, 0.72, murkMask * 0.58 + filmMask * 0.18);
    float alpha = mix(localBaseOpacity, 0.95, effectiveFresnel);
    alpha = clamp(alpha + specTight * 0.15, 0.28, 0.97);

    gl_FragColor = vec4(color, alpha);
  }
`;

export class WaterSystem {
  constructor(sunDirection) {
    this.time = 0;
    this.ripples = Array.from({ length: MAX_RIPPLES }, () => new THREE.Vector4(0, 0, -100, 0));
    this.rippleCursor = 0;

    // Real-time planar reflection target (linear HalfFloat + stencil so 3D Ever-After portal reflects cleanly!)
    this.reflectionRT = new THREE.WebGLRenderTarget(1024, 1024, {
      minFilter: THREE.LinearFilter,
      magFilter: THREE.LinearFilter,
      type: THREE.HalfFloatType,
      depthBuffer: true,
      stencilBuffer: true,
    });
    this.reflectionRT.texture.generateMipmaps = false;

    this.textureMatrix = new THREE.Matrix4();
    this.virtualCamera = new THREE.PerspectiveCamera();
    this.clipPlane = new THREE.Plane(new THREE.Vector3(0, 1, 0), 0.0);
    this.waterMeshes = [];

    // Reusable reflection math temporaries (zero per-frame GC allocation!)
    this._normal = new THREE.Vector3(0, 1, 0);
    this._reflectorPos = new THREE.Vector3(0, 0, 0);
    this._camPos = new THREE.Vector3();
    this._view = new THREE.Vector3();
    this._target = new THREE.Vector3();
    this._lookAtPos = new THREE.Vector3();
    this._rotMat = new THREE.Matrix4();
    this._clipVec = new THREE.Vector4();
    this._q = new THREE.Vector4();
    // Smart reflection caching: skip redundant full-scene reflection passes when camera & door are still
    this._lastCamPos = new THREE.Vector3(999, 999, 999);
    this._lastCamQuat = new THREE.Quaternion();
    this._reflCooldown = 0;
    this._frameParity = 0;
    this.planarEnabled = true;
    this.reflectionScale = 0.42;

    this.courtyardUniforms = {
      uTime: { value: 0 },
      uReflectionMap: { value: this.reflectionRT.texture },
      uNoiseTex: { value: getSharedNoiseTexture() },
      uUsePlanarReflect: { value: 1.0 },
      uTextureMatrix: { value: this.textureMatrix },
      uSunDir: { value: sunDirection.clone().normalize() },
      uSunColor: { value: new THREE.Color(0xfff4d6) },
      uSkyZenith: { value: new THREE.Color(0x0436c2) },
      uSkyHorizon: { value: new THREE.Color(0x38aef8) },
      uShallowColor: { value: new THREE.Color(0x0c3c42) },
      uDeepColor: { value: new THREE.Color(0x08262b) },
      uRipples: { value: this.ripples },
      uWaveScale: { value: 1.0 },
      uBaseOpacity: { value: 0.30 },
    };

    this.puddleUniforms = {
      ...this.courtyardUniforms,
      uUsePlanarReflect: { value: 0.0 },
      uWaveScale: { value: 0.28 },
      uBaseOpacity: { value: 0.52 },
    };

    this.courtyardMaterial = new THREE.ShaderMaterial({
      vertexShader: WATER_VERTEX_SHADER,
      fragmentShader: WATER_FRAGMENT_SHADER,
      uniforms: this.courtyardUniforms,
      transparent: true,
      depthWrite: false,
      side: THREE.DoubleSide,
    });

    this.puddleMaterial = new THREE.ShaderMaterial({
      vertexShader: WATER_VERTEX_SHADER,
      fragmentShader: WATER_FRAGMENT_SHADER,
      uniforms: this.puddleUniforms,
      transparent: true,
      depthWrite: false,
      side: THREE.DoubleSide,
    });
  }

  attachToScene(root) {
    this.waterMeshes = [];
    root.traverse((obj) => {
      if (!obj.isMesh) return;

      if (obj.name === "Courtyard_WaterSurface") {
        const waveGeo = this.createSubdividedDisc(18.55, 112);
        obj.geometry.dispose();
        obj.geometry = waveGeo;
        obj.material = this.courtyardMaterial;
        obj.renderOrder = 2;
        obj.receiveShadow = false;
        obj.castShadow = false;
        this.waterMeshes.push(obj);
      } else if (obj.name.startsWith("InteriorPuddle_")) {
        obj.material = this.puddleMaterial;
        obj.renderOrder = 2;
        obj.castShadow = false;
        this.waterMeshes.push(obj);
      }
    });
  }

  createSubdividedDisc(radius, segments) {
    const geo = new THREE.PlaneGeometry(radius * 2, radius * 2, segments, segments);
    geo.rotateX(-Math.PI / 2);
    const pos = geo.attributes.position;
    for (let i = 0; i < pos.count; i++) {
      const x = pos.getX(i);
      const z = pos.getZ(i);
      const r = Math.hypot(x, z);
      if (r > radius) {
        const s = radius / r;
        pos.setX(i, x * s);
        pos.setZ(i, z * s);
      }
    }
    pos.needsUpdate = true;
    geo.computeVertexNormals();
    return geo;
  }

  setQuality(planarEnabled, reflectionScale = 0.42) {
    this.planarEnabled = planarEnabled;
    this.reflectionScale = reflectionScale;
    this.courtyardUniforms.uUsePlanarReflect.value = planarEnabled ? 1.0 : 0.0;
    this.setSize(window.innerWidth, window.innerHeight);
  }

  setSize(width, height) {
    const rw = Math.min(768, Math.max(200, Math.floor(width * this.reflectionScale)));
    const rh = Math.min(768, Math.max(200, Math.floor(height * this.reflectionScale)));
    this.reflectionRT.setSize(rw, rh);
    this._lastCamPos.set(999, 999, 999);
  }

  /**
   * Renders the mirrored rotunda (Hero Door, Dome, Buildings, Sky & Clouds) into uReflectionMap
   * using exact Three.js Reflector virtual-camera + oblique near-plane clipping.
   * Skips redundant renders when camera & door are stationary (refreshing gently every 0.25s for clouds).
   */
  renderReflection(renderer, scene, camera, onAfterRender = null, forceUpdate = false) {
    if (!this.planarEnabled || this.waterMeshes.length === 0) return;

    camera.updateMatrixWorld();
    this._camPos.setFromMatrixPosition(camera.matrixWorld);
    if (this._camPos.y <= 0.02) return;

    const camMoved =
      this._camPos.distanceToSquared(this._lastCamPos) > 1e-5 ||
      1.0 - Math.abs(camera.quaternion.dot(this._lastCamQuat)) > 1e-5;
    this._frameParity = (this._frameParity + 1) & 1;

    if (!forceUpdate) {
      if (!camMoved && this.time - this._reflCooldown < 0.28) {
        return;
      }
      // When moving smoothly, updating planar reflections every 2nd frame (~30Hz) looks seamless on rippling water
      if (camMoved && this._frameParity === 1 && this.time - this._reflCooldown < 0.05) {
        return;
      }
    }
    this._lastCamPos.copy(this._camPos);
    this._lastCamQuat.copy(camera.quaternion);
    this._reflCooldown = this.time;

    // Reflect camera position across horizontal water plane Y = 0
    this._view.subVectors(this._reflectorPos, this._camPos);
    this._view.reflect(this._normal).negate();
    this._view.add(this._reflectorPos);

    this._rotMat.extractRotation(camera.matrixWorld);
    this._lookAtPos.set(0, 0, -1).applyMatrix4(this._rotMat).add(this._camPos);

    this._target.subVectors(this._reflectorPos, this._lookAtPos);
    this._target.reflect(this._normal).negate();
    this._target.add(this._reflectorPos);

    this.virtualCamera.position.copy(this._view);
    this.virtualCamera.up.set(0, 1, 0).applyMatrix4(this._rotMat).reflect(this._normal);
    this.virtualCamera.lookAt(this._target);
    this.virtualCamera.fov = camera.fov;
    this.virtualCamera.aspect = camera.aspect;
    this.virtualCamera.near = camera.near;
    this.virtualCamera.far = camera.far;
    this.virtualCamera.updateMatrixWorld();
    this.virtualCamera.projectionMatrix.copy(camera.projectionMatrix);

    // Build texture projection matrix mapping world coords -> reflection UV
    this.textureMatrix.set(
      0.5, 0.0, 0.0, 0.5,
      0.0, 0.5, 0.0, 0.5,
      0.0, 0.0, 0.5, 0.5,
      0.0, 0.0, 0.0, 1.0
    );
    this.textureMatrix.multiply(this.virtualCamera.projectionMatrix);
    this.textureMatrix.multiply(this.virtualCamera.matrixWorldInverse);

    // Oblique frustum clipping at Y = 0 so submerged geometry below water doesn't corrupt mirror reflections
    const clipPlane = this.clipPlane.clone();
    clipPlane.applyMatrix4(this.virtualCamera.matrixWorldInverse);
    this._clipVec.set(clipPlane.normal.x, clipPlane.normal.y, clipPlane.normal.z, clipPlane.constant);

    const projMat = this.virtualCamera.projectionMatrix;
    this._q.x = (Math.sign(this._clipVec.x) + projMat.elements[8]) / projMat.elements[0];
    this._q.y = (Math.sign(this._clipVec.y) + projMat.elements[9]) / projMat.elements[5];
    this._q.z = -1.0;
    this._q.w = (1.0 + projMat.elements[10]) / projMat.elements[14];
    this._clipVec.multiplyScalar(2.0 / this._clipVec.dot(this._q));
    projMat.elements[2] = this._clipVec.x;
    projMat.elements[6] = this._clipVec.y;
    projMat.elements[10] = this._clipVec.z + 1.0 - 0.003;
    projMat.elements[14] = this._clipVec.w;

    // Hide water meshes and render HDR linear reflection pass
    for (const m of this.waterMeshes) m.visible = false;
    const prevRT = renderer.getRenderTarget();
    const prevShadowAuto = renderer.shadowMap.autoUpdate;
    const prevToneMapping = renderer.toneMapping;

    renderer.shadowMap.autoUpdate = false;
    renderer.toneMapping = THREE.NoToneMapping;
    renderer.setRenderTarget(this.reflectionRT);
    renderer.state.buffers.depth.setMask(true);
    renderer.clear();
    renderer.render(scene, this.virtualCamera);
    if (onAfterRender) {
      onAfterRender(renderer, scene, this.virtualCamera);
    }

    renderer.setRenderTarget(prevRT);
    renderer.toneMapping = prevToneMapping;
    renderer.shadowMap.autoUpdate = prevShadowAuto;
    for (const m of this.waterMeshes) m.visible = true;
  }

  spawnRipple(x, z, strength = 1.0) {
    this.ripples[this.rippleCursor].set(x, z, this.time, strength);
    this.rippleCursor = (this.rippleCursor + 1) % MAX_RIPPLES;
  }

  update(dt) {
    this.time += dt;
    this.courtyardUniforms.uTime.value = this.time;
  }
}
