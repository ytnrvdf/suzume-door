import * as THREE from "three";

/**
 * Generates a single 256x256 seamless tileable RGBA noise texture once at startup (<3ms)
 * to replace expensive per-pixel FBM & 3x3 Voronoi loops across materials, water, and sky shaders:
 *  - R: smooth tileable single-octave value noise
 *  - G: 4-octave tileable FBM (primary macro/detail noise)
 *  - B: phase-shifted 4-octave tileable FBM (secondary / curl / detail)
 *  - A: tileable Smooth-Voronoi cellular puff field (for crisp cauliflower cumulus clouds!)
 */
let _sharedNoiseTexture = null;

function hash2DPeriodic(ix, iy, period, seed) {
  const x = ((ix % period) + period) % period;
  const y = ((iy % period) + period) % period;
  let n = Math.imul(x, 374761393) + Math.imul(y, 668265263) + Math.imul(seed, 1442695041);
  n = (n ^ (n >>> 13)) | 0;
  n = Math.imul(n, 1274126177);
  return ((n ^ (n >>> 16)) >>> 0) / 4294967296;
}

function tileableValueNoise(u, v, freq, seed) {
  const x = u * freq;
  const y = v * freq;
  const ix = Math.floor(x);
  const iy = Math.floor(y);
  const fx = x - ix;
  const fy = y - iy;
  const sx = fx * fx * (3 - 2 * fx);
  const sy = fy * fy * (3 - 2 * fy);

  const a = hash2DPeriodic(ix, iy, freq, seed);
  const b = hash2DPeriodic(ix + 1, iy, freq, seed);
  const c = hash2DPeriodic(ix, iy + 1, freq, seed);
  const d = hash2DPeriodic(ix + 1, iy + 1, freq, seed);

  const ab = a + (b - a) * sx;
  const cd = c + (d - c) * sx;
  return ab + (cd - ab) * sy;
}

function tileableFbm(u, v, baseFreq, octaves, seed) {
  let sum = 0;
  let amp = 0.5;
  let norm = 0;
  let freq = baseFreq;
  for (let o = 0; o < octaves; o++) {
    sum += tileableValueNoise(u, v, freq, seed + o * 31) * amp;
    norm += amp;
    freq *= 2;
    amp *= 0.5;
  }
  return sum / norm;
}

function tileableSmoothVoronoiPuff(u, v, freq, seed) {
  const x = u * freq;
  const y = v * freq;
  const ix = Math.floor(x);
  const iy = Math.floor(y);
  const fx = x - ix;
  const fy = y - iy;

  let res = 8.0;
  for (let j = -1; j <= 1; j++) {
    for (let i = -1; i <= 1; i++) {
      const ox = hash2DPeriodic(ix + i, iy + j, freq, seed);
      const oy = hash2DPeriodic(ix + i, iy + j, freq, seed + 97);
      const rx = i + ox - fx;
      const ry = j + oy - fy;
      const d = Math.hypot(rx, ry);
      const h = Math.max(0, Math.min(1, 0.5 + (0.5 * (res - d)) / 0.35));
      res = res * (1 - h) + d * h - 0.35 * h * (1 - h);
    }
  }
  return Math.max(0, Math.min(1, 1.0 - res));
}

export function getSharedNoiseTexture() {
  if (_sharedNoiseTexture) return _sharedNoiseTexture;

  const size = 256;
  const data = new Uint8Array(size * size * 4);

  for (let y = 0; y < size; y++) {
    const v = y / size;
    for (let x = 0; x < size; x++) {
      const u = x / size;
      const idx = (y * size + x) * 4;

      const r = tileableValueNoise(u, v, 8, 11);
      const g = tileableFbm(u, v, 4, 4, 29);
      const b = tileableFbm(u, v, 6, 4, 73);
      const a = tileableSmoothVoronoiPuff(u, v, 6, 131);

      data[idx] = Math.round(r * 255);
      data[idx + 1] = Math.round(g * 255);
      data[idx + 2] = Math.round(b * 255);
      data[idx + 3] = Math.round(a * 255);
    }
  }

  const tex = new THREE.DataTexture(data, size, size, THREE.RGBAFormat);
  tex.wrapS = THREE.RepeatWrapping;
  tex.wrapT = THREE.RepeatWrapping;
  tex.magFilter = THREE.LinearFilter;
  tex.minFilter = THREE.LinearMipmapLinearFilter;
  tex.generateMipmaps = true;
  tex.colorSpace = THREE.NoColorSpace;
  tex.needsUpdate = true;

  _sharedNoiseTexture = tex;
  return tex;
}
