/**
 * AudioManager — automatically loads user SFX from webapp/assets/sfx/ (.mp3, .wav, .ogg, .m4a)
 * with calibrated subtle volumes and exact door-close "dubb" thud synchronization.
 */

// Exact timestamp in door-close.mp3 where the soft wooden closing "dubb" latch thud starts
const DOOR_CLOSE_THUD_OFFSET_SEC = 2.04;

export class AudioManager {
  constructor() {
    this.ctx = null;
    this.masterGain = null;
    this.muted = true;
    this.initialized = false;

    this.buffers = {
      footstepWater: [],
      footstepInterior: [],
      doorKnob: null,
      doorOpen: null,
      doorClose: null,
      ambientCourtyard: null,
      ambientInterior: null,
    };

    // Active continuous door sound handle (for hold-to-open/close fade-in/out)
    this.activeDoorNode = null;
    this.activeDoorGain = null;

    // Optional ambient loop handles
    this.ambCourtyardGain = null;
    this.ambInteriorGain = null;
    this.interiorBlend = 0;

    this.noiseBuffer = null;
  }

  async init() {
    if (this.initialized) {
      if (this.ctx && this.ctx.state === "suspended") {
        await this.ctx.resume();
      }
      return;
    }

    const AudioCtx = window.AudioContext || window.webkitAudioContext;
    this.ctx = new AudioCtx();
    this.masterGain = this.ctx.createGain();
    this.masterGain.gain.value = this.muted ? 0 : 0.9;
    this.masterGain.connect(this.ctx.destination);

    this.noiseBuffer = this.createNoiseBuffer(1.5);
    this.initialized = true;

    await this.loadAllCustomSfx();
    this.startAmbientLoopsIfPresent();
  }

  setMuted(muted) {
    this.muted = muted;
    if (this.masterGain && this.ctx) {
      this.masterGain.gain.setTargetAtTime(muted ? 0 : 0.9, this.ctx.currentTime, 0.04);
    }
  }

  toggleMute() {
    this.setMuted(!this.muted);
    return this.muted;
  }

  async tryDecodeFile(url) {
    try {
      const res = await fetch(url);
      if (!res.ok) return null;
      const contentType = res.headers.get("content-type") || "";
      if (contentType.includes("text/html")) return null;
      const arr = await res.arrayBuffer();
      return await this.ctx.decodeAudioData(arr);
    } catch {
      return null;
    }
  }

  getAvailableSfxFiles() {
    return typeof __SFX_MANIFEST__ !== "undefined" && Array.isArray(__SFX_MANIFEST__)
      ? __SFX_MANIFEST__
      : null;
  }

  async tryLoadCue(baseName) {
    const base = import.meta.env.BASE_URL;
    const manifest = this.getAvailableSfxFiles();
    if (manifest) {
      const match = manifest.find((f) => {
        const dot = f.lastIndexOf(".");
        return dot > 0 && f.slice(0, dot).toLowerCase() === baseName.toLowerCase();
      });
      if (!match) return null;
      return await this.tryDecodeFile(`${base}assets/sfx/${match}`);
    }
    for (const ext of [".mp3", ".wav", ".ogg", ".m4a"]) {
      const buf = await this.tryDecodeFile(`${base}assets/sfx/${baseName}${ext}`);
      if (buf) return buf;
    }
    return null;
  }

  async tryLoadVariations(baseName) {
    const manifest = this.getAvailableSfxFiles();
    if (manifest) {
      const baseLower = baseName.toLowerCase();
      const matches = manifest.filter((f) => {
        const dot = f.lastIndexOf(".");
        if (dot <= 0) return false;
        const stem = f.slice(0, dot).toLowerCase();
        return stem === baseLower || stem.startsWith(`${baseLower}-`);
      });
      const base = import.meta.env.BASE_URL;
      const results = await Promise.all(
        matches.map((f) => this.tryDecodeFile(`${base}assets/sfx/${f}`))
      );
      return results.filter(Boolean);
    }

    const list = [];
    const candidates = [`${baseName}-1`, `${baseName}-2`, `${baseName}-3`, baseName];
    const results = await Promise.all(candidates.map((c) => this.tryLoadCue(c)));
    for (const buf of results) {
      if (buf) list.push(buf);
    }
    return list;
  }

  async loadAllCustomSfx() {
    const [waterSteps, interiorSteps, knob, open, close, ambOut, ambIn] = await Promise.all([
      this.tryLoadVariations("footstep-water"),
      this.tryLoadVariations("footstep-interior"),
      this.tryLoadCue("door-knob"),
      this.tryLoadCue("door-open"),
      this.tryLoadCue("door-close"),
      this.tryLoadCue("ambient-courtyard"),
      this.tryLoadCue("ambient-interior"),
    ]);

    this.buffers.footstepWater = waterSteps;
    this.buffers.footstepInterior = interiorSteps;
    this.buffers.doorKnob = knob;
    this.buffers.doorOpen = open;
    this.buffers.doorClose = close;
    this.buffers.ambientCourtyard = ambOut;
    this.buffers.ambientInterior = ambIn;
  }

  startAmbientLoopsIfPresent() {
    if (!this.ctx) return;
    if (this.buffers.ambientCourtyard) {
      const src = this.ctx.createBufferSource();
      src.buffer = this.buffers.ambientCourtyard;
      src.loop = true;
      this.ambCourtyardGain = this.ctx.createGain();
      this.ambCourtyardGain.gain.value = 0.24;
      src.connect(this.ambCourtyardGain);
      this.ambCourtyardGain.connect(this.masterGain);
      src.start();
    }
    if (this.buffers.ambientInterior) {
      const src = this.ctx.createBufferSource();
      src.buffer = this.buffers.ambientInterior;
      src.loop = true;
      this.ambInteriorGain = this.ctx.createGain();
      this.ambInteriorGain.gain.value = 0.0;
      src.connect(this.ambInteriorGain);
      this.ambInteriorGain.connect(this.masterGain);
      src.start();
    }
  }

  setInteriorBlend(target, dt) {
    this.interiorBlend += (target - this.interiorBlend) * Math.min(1, dt * 3.0);
    if (!this.ctx) return;
    const now = this.ctx.currentTime;
    if (this.ambCourtyardGain) {
      this.ambCourtyardGain.gain.setTargetAtTime(0.24 * (1 - this.interiorBlend * 0.65), now, 0.15);
    }
    if (this.ambInteriorGain) {
      this.ambInteriorGain.gain.setTargetAtTime(0.26 * this.interiorBlend, now, 0.15);
    }
  }

  playBufferOneShot(buffer, volume = 0.25, rateJitter = 0.08, offsetSec = 0) {
    if (!this.ctx || !buffer) return;
    const src = this.ctx.createBufferSource();
    src.buffer = buffer;
    src.playbackRate.value = 1.0 + (Math.random() * 2 - 1) * rateJitter;

    const gain = this.ctx.createGain();
    gain.gain.value = volume;

    src.connect(gain);
    gain.connect(this.masterGain);
    src.start(0, Math.min(offsetSec, Math.max(0, buffer.duration - 0.05)));
  }

  /**
   * Subtle atmospheric footsteps.
   * surface: "water" | "interior"
   */
  playFootstep(surface, intensity = 0.8) {
    if (!this.ctx || this.muted) return;

    if (surface === "water") {
      const pool = this.buffers.footstepWater;
      if (pool.length > 0) {
        const pick = pool[Math.floor(Math.random() * pool.length)];
        this.playBufferOneShot(pick, 0.12 * intensity, 0.08);
      } else {
        this.synthWaterStep(intensity * 0.25);
      }
    } else {
      const pool = this.buffers.footstepInterior;
      if (pool.length > 0) {
        const pick = pool[Math.floor(Math.random() * pool.length)];
        this.playBufferOneShot(pick, 0.11 * intensity, 0.08);
      } else {
        this.synthInteriorStep(intensity * 0.25);
      }
    }
  }

  playDoorKnob() {
    if (!this.ctx || this.muted) return;
    if (this.buffers.doorKnob) {
      this.playBufferOneShot(this.buffers.doorKnob, 0.14, 0.03);
    } else {
      this.synthDoorKnob();
    }
  }

  /**
   * Starts smooth low-volume (~30%) creaking audio while holding E / Q.
   * For closing, loops ONLY the pre-thud creak section so the closing "dubb" never plays early!
   */
  startDoorMotion(mode) {
    if (!this.ctx || this.muted) return;
    this.stopDoorMotion();

    const customBuf = mode === "open" ? this.buffers.doorOpen : this.buffers.doorClose;
    const now = this.ctx.currentTime;

    if (customBuf) {
      const src = this.ctx.createBufferSource();
      src.buffer = customBuf;

      if (mode === "close" && customBuf.duration > DOOR_CLOSE_THUD_OFFSET_SEC + 0.15) {
        // Loop ONLY the quiet creak portion (0.04s .. 1.96s) while the door is still swinging shut!
        src.loop = true;
        src.loopStart = 0.04;
        src.loopEnd = DOOR_CLOSE_THUD_OFFSET_SEC - 0.08;
      } else {
        src.loop = customBuf.duration < 1.8;
      }

      const gain = this.ctx.createGain();
      gain.gain.setValueAtTime(0.001, now);
      gain.gain.linearRampToValueAtTime(0.11, now + 0.10);

      src.connect(gain);
      gain.connect(this.masterGain);
      src.start(0, mode === "close" ? 0.04 : 0);

      this.activeDoorNode = src;
      this.activeDoorGain = gain;
    } else {
      this.startSynthDoorCreak(mode);
    }
  }

  stopDoorMotion() {
    if (!this.ctx) return;
    const now = this.ctx.currentTime;
    if (this.activeDoorGain) {
      try {
        this.activeDoorGain.gain.cancelScheduledValues(now);
        this.activeDoorGain.gain.setTargetAtTime(0.0001, now, 0.055);
      } catch {
        // ignore
      }
    }
    if (this.activeDoorNode) {
      const node = this.activeDoorNode;
      setTimeout(() => {
        try {
          node.stop();
        } catch {
          // ignore
        }
      }, 200);
    }
    this.activeDoorNode = null;
    this.activeDoorGain = null;
  }

  /**
   * Fires at the EXACT moment the door finishes closing into the frame (openFraction === 0):
   * plays the exact "dubb" latch thud section from door-close.mp3 at calibrated ~30% volume!
   */
  playDoorLatchShut() {
    if (!this.ctx || this.muted) return;
    this.stopDoorMotion();
    const closeBuf = this.buffers.doorClose;
    if (closeBuf && closeBuf.duration > DOOR_CLOSE_THUD_OFFSET_SEC + 0.15) {
      this.playBufferOneShot(closeBuf, 0.12, 0.02, DOOR_CLOSE_THUD_OFFSET_SEC);
    } else {
      this.synthDoorCloseThud();
    }
  }

  // =========================================================================
  // Built-in Web Audio Fallback Synthesis (only if custom file is absent)
  // =========================================================================

  createNoiseBuffer(seconds) {
    const length = Math.floor(this.ctx.sampleRate * seconds);
    const buf = this.ctx.createBuffer(1, length, this.ctx.sampleRate);
    const data = buf.getChannelData(0);
    for (let i = 0; i < length; i++) {
      data[i] = Math.random() * 2 - 1;
    }
    return buf;
  }

  synthWaterStep(intensity = 0.4) {
    const now = this.ctx.currentTime;
    const src = this.ctx.createBufferSource();
    src.buffer = this.noiseBuffer;

    const filter = this.ctx.createBiquadFilter();
    filter.type = "bandpass";
    filter.frequency.setValueAtTime(650 + Math.random() * 260, now);
    filter.frequency.exponentialRampToValueAtTime(1650 + Math.random() * 400, now + 0.14);
    filter.Q.value = 1.4;

    const gain = this.ctx.createGain();
    gain.gain.setValueAtTime(0.001, now);
    gain.gain.linearRampToValueAtTime(0.18 * intensity, now + 0.025);
    gain.gain.exponentialRampToValueAtTime(0.001, now + 0.24);

    src.connect(filter);
    filter.connect(gain);
    gain.connect(this.masterGain);
    src.start(now);
    src.stop(now + 0.26);
  }

  synthInteriorStep(intensity = 0.4) {
    const now = this.ctx.currentTime;
    const osc = this.ctx.createOscillator();
    osc.type = "triangle";
    osc.frequency.setValueAtTime(140 + Math.random() * 35, now);
    osc.frequency.exponentialRampToValueAtTime(52, now + 0.075);

    const oscGain = this.ctx.createGain();
    oscGain.gain.setValueAtTime(0.14 * intensity, now);
    oscGain.gain.exponentialRampToValueAtTime(0.001, now + 0.085);

    osc.connect(oscGain);
    oscGain.connect(this.masterGain);
    osc.start(now);
    osc.stop(now + 0.09);
  }

  synthDoorKnob() {
    const now = this.ctx.currentTime;
    for (const offset of [0, 0.065]) {
      const osc = this.ctx.createOscillator();
      osc.type = "square";
      osc.frequency.setValueAtTime(offset === 0 ? 1450 : 980, now + offset);
      osc.frequency.exponentialRampToValueAtTime(320, now + offset + 0.032);
      const bp = this.ctx.createBiquadFilter();
      bp.type = "bandpass";
      bp.frequency.value = 1600;
      bp.Q.value = 3.0;
      const gain = this.ctx.createGain();
      gain.gain.setValueAtTime(0.06, now + offset);
      gain.gain.exponentialRampToValueAtTime(0.001, now + offset + 0.04);
      osc.connect(bp);
      bp.connect(gain);
      gain.connect(this.masterGain);
      osc.start(now + offset);
      osc.stop(now + offset + 0.045);
    }
  }

  startSynthDoorCreak(mode) {
    const now = this.ctx.currentTime;
    const osc = this.ctx.createOscillator();
    osc.type = "sawtooth";
    osc.frequency.setValueAtTime(mode === "open" ? 132 : 168, now);
    osc.frequency.linearRampToValueAtTime(mode === "open" ? 186 : 118, now + 2.4);
    const bp = this.ctx.createBiquadFilter();
    bp.type = "bandpass";
    bp.frequency.value = 460;
    bp.Q.value = 6.0;
    const gain = this.ctx.createGain();
    gain.gain.setValueAtTime(0.001, now);
    gain.gain.linearRampToValueAtTime(0.022, now + 0.16);
    osc.connect(bp);
    bp.connect(gain);
    gain.connect(this.masterGain);
    osc.start(now);
    this.activeDoorNode = osc;
    this.activeDoorGain = gain;
  }

  synthDoorCloseThud() {
    const now = this.ctx.currentTime;
    const osc = this.ctx.createOscillator();
    osc.type = "sine";
    osc.frequency.setValueAtTime(115, now);
    osc.frequency.exponentialRampToValueAtTime(38, now + 0.16);
    const gain = this.ctx.createGain();
    gain.gain.setValueAtTime(0.11, now);
    gain.gain.exponentialRampToValueAtTime(0.001, now + 0.18);
    osc.connect(gain);
    gain.connect(this.masterGain);
    osc.start(now);
    osc.stop(now + 0.2);
  }

  /**
   * Subtle dreamy crystalline shimmer + soft liquid swell when stepping through the Ever-After portal.
   */
  playPortalCross() {
    if (!this.initialized || !this.ctx || this.muted) return;
    if (this.ctx.state === "suspended") this.ctx.resume();

    const now = this.ctx.currentTime;
    // Ethereal Suzume twilight chord harmonics (F#5, C#6, G#6, B6)
    const freqs = [739.99, 1108.73, 1661.22, 1975.53];
    freqs.forEach((freq, i) => {
      const osc = this.ctx.createOscillator();
      osc.type = i % 2 === 0 ? "sine" : "triangle";
      osc.frequency.setValueAtTime(freq * 0.985, now + i * 0.045);
      osc.frequency.exponentialRampToValueAtTime(freq, now + i * 0.045 + 0.28);

      const gain = this.ctx.createGain();
      const peak = 0.022 / (1 + i * 0.45);
      gain.gain.setValueAtTime(0.0001, now + i * 0.045);
      gain.gain.linearRampToValueAtTime(peak, now + i * 0.045 + 0.14);
      gain.gain.exponentialRampToValueAtTime(0.0001, now + i * 0.045 + 1.25);

      osc.connect(gain);
      gain.connect(this.masterGain);
      osc.start(now + i * 0.045);
      osc.stop(now + i * 0.045 + 1.3);
    });

    // Soft filtered air/liquid whoosh as you pass through the transparent jelly membrane
    if (this.noiseBuffer) {
      const src = this.ctx.createBufferSource();
      src.buffer = this.noiseBuffer;
      const bp = this.ctx.createBiquadFilter();
      bp.type = "bandpass";
      bp.frequency.setValueAtTime(320, now);
      bp.frequency.exponentialRampToValueAtTime(1150, now + 0.28);
      bp.frequency.exponentialRampToValueAtTime(420, now + 1.05);
      bp.Q.value = 2.6;

      const gain = this.ctx.createGain();
      gain.gain.setValueAtTime(0.0001, now);
      gain.gain.linearRampToValueAtTime(0.055, now + 0.16);
      gain.gain.exponentialRampToValueAtTime(0.0001, now + 1.1);

      src.connect(bp);
      bp.connect(gain);
      gain.connect(this.masterGain);
      src.start(now);
      src.stop(now + 1.15);
    }
  }
}
