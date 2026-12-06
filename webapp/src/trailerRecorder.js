/**
 * Zero-dependency WebCodecs VP9/VP8 -> WebM frame-by-frame offline trailer recorder.
 * Steps the 3D scene deterministically at an exact fixed framerate (30 FPS) so even a slow
 * 10-15 FPS laptop produces a 100% butter-smooth, lag-free 30 FPS .webm trailer video!
 */

function ebmlVint(val) {
  if (val < 0x7f) return new Uint8Array([val | 0x80]);
  if (val < 0x3fff) return new Uint8Array([(val >> 8) | 0x40, val & 0xff]);
  if (val < 0x1fffff) return new Uint8Array([(val >> 16) | 0x20, (val >> 8) & 0xff, val & 0xff]);
  return new Uint8Array([
    (val >>> 24) | 0x10,
    (val >> 16) & 0xff,
    (val >> 8) & 0xff,
    val & 0xff,
  ]);
}

function ebmlUint(val) {
  if (val === 0) return new Uint8Array([0]);
  const bytes = [];
  let v = val;
  while (v > 0) {
    bytes.unshift(v & 0xff);
    v = Math.floor(v / 256);
  }
  return new Uint8Array(bytes);
}

function ebmlFloat64(val) {
  const buf = new ArrayBuffer(8);
  new DataView(buf).setFloat64(0, val, false);
  return new Uint8Array(buf);
}

function ebmlStr(str) {
  return new TextEncoder().encode(str);
}

function concatBytes(parts) {
  let total = 0;
  for (const p of parts) total += p.length;
  const out = new Uint8Array(total);
  let off = 0;
  for (const p of parts) {
    out.set(p, off);
    off += p.length;
  }
  return out;
}

function ebmlEl(idBytes, payload) {
  return concatBytes([new Uint8Array(idBytes), ebmlVint(payload.length), payload]);
}

function buildWebMBlob(chunks, width, height, codecId, durationMs) {
  const ebmlHeader = ebmlEl(
    [0x1a, 0x45, 0xdf, 0xa3],
    concatBytes([
      ebmlEl([0x42, 0x86], ebmlUint(1)), // EBMLVersion
      ebmlEl([0x42, 0xf7], ebmlUint(1)), // EBMLReadVersion
      ebmlEl([0x42, 0xf2], ebmlUint(4)), // EBMLMaxIDLength
      ebmlEl([0x42, 0xf3], ebmlUint(8)), // EBMLMaxSizeLength
      ebmlEl([0x42, 0x82], ebmlStr("webm")),
      ebmlEl([0x42, 0x87], ebmlUint(4)), // DocTypeVersion
      ebmlEl([0x42, 0x85], ebmlUint(2)), // DocTypeReadVersion
    ])
  );

  // Segment Info (TimecodeScale = 1,000,000 ns = 1 ms)
  const info = ebmlEl(
    [0x15, 0x49, 0xa9, 0x66],
    concatBytes([
      ebmlEl([0x2a, 0xd7, 0xb1], ebmlUint(1000000)),
      ebmlEl([0x44, 0x89], ebmlFloat64(durationMs)),
      ebmlEl([0x4d, 0x80], ebmlStr("SuzumeTrailerRecorder")),
      ebmlEl([0x57, 0x41], ebmlStr("SuzumeTrailerRecorder")),
    ])
  );

  // Video Track Entry
  const videoSettings = ebmlEl(
    [0xe0],
    concatBytes([
      ebmlEl([0xb0], ebmlUint(width)),
      ebmlEl([0xba], ebmlUint(height)),
    ])
  );
  const trackEntry = ebmlEl(
    [0xae],
    concatBytes([
      ebmlEl([0xd7], ebmlUint(1)), // TrackNumber
      ebmlEl([0x73, 0xc5], ebmlUint(1)), // TrackUID
      ebmlEl([0x83], ebmlUint(1)), // TrackType = video
      ebmlEl([0x86], ebmlStr(codecId)), // CodecID ("V_VP9" or "V_VP8")
      videoSettings,
    ])
  );
  const tracks = ebmlEl([0x16, 0x54, 0xae, 0x6b], trackEntry);

  // Group SimpleBlocks into Clusters (new cluster every keyframe or > 4s)
  const clusters = [];
  let clusterStartMs = 0;
  let clusterBlocks = [];

  const flushCluster = () => {
    if (clusterBlocks.length === 0) return;
    const payload = concatBytes([ebmlEl([0xe7], ebmlUint(clusterStartMs)), ...clusterBlocks]);
    clusters.push(ebmlEl([0x1f, 0x43, 0xb6, 0x75], payload));
    clusterBlocks = [];
  };

  for (const ch of chunks) {
    const tsMs = Math.max(0, Math.round(ch.timestampUs / 1000));
    if (
      clusterBlocks.length > 0 &&
      (ch.isKey || tsMs - clusterStartMs >= 4000)
    ) {
      flushCluster();
    }
    if (clusterBlocks.length === 0) {
      clusterStartMs = tsMs;
    }
    const relMs = Math.max(-32768, Math.min(32767, tsMs - clusterStartMs));
    const header = new Uint8Array(4);
    header[0] = 0x81; // Track 1 (VINT)
    header[1] = (relMs >> 8) & 0xff;
    header[2] = relMs & 0xff;
    header[3] = ch.isKey ? 0x80 : 0x00; // Flags (0x80 = keyframe)
    clusterBlocks.push(ebmlEl([0xa3], concatBytes([header, ch.data])));
  }
  flushCluster();

  const segmentBody = concatBytes([info, tracks, ...clusters]);
  // Segment with unknown size (0x01ffffffffffffff) for clean streaming compatibility
  const segmentHeader = new Uint8Array([
    0x18, 0x53, 0x80, 0x67,
    0x01, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff,
  ]);

  return new Blob([ebmlHeader, segmentHeader, segmentBody], { type: "video/webm" });
}

export class TrailerRecorder {
  constructor() {
    this.recording = false;
    this.cancelled = false;
  }

  cancel() {
    if (this.recording) {
      this.cancelled = true;
    }
  }

  /**
   * Renders & encodes a deterministic frame-by-frame 30 FPS WebM trailer!
   * @param {Object} opts
   * @param {HTMLCanvasElement} opts.canvas
   * @param {number} opts.fps
   * @param {number} opts.durationSec
   * @param {(dt: number, frameIdx: number) => void} opts.renderFrame
   * @param {(frameIdx: number, totalFrames: number) => void} opts.onProgress
   */
  async record({ canvas, fps = 30, durationSec = 16.5, renderFrame, onProgress }) {
    if (this.recording) return null;
    if (typeof window.VideoEncoder === "undefined" || typeof window.VideoFrame === "undefined") {
      throw new Error("WebCodecs VideoEncoder is not supported in this browser (please use Chrome or Edge).");
    }

    this.recording = true;
    this.cancelled = false;

    // Ensure even dimensions for VP9/VP8 encoders
    const width = canvas.width & ~1;
    const height = canvas.height & ~1;
    const totalFrames = Math.ceil(durationSec * fps);
    const dt = 1 / fps;
    const frameDurationUs = Math.round(1_000_000 / fps);

    // Prefer VP9 (crisp anime colors), fall back to VP8 if unavailable
    let selectedCodec = "vp09.00.10.08";
    let codecId = "V_VP9";
    const vp9Check = await VideoEncoder.isConfigSupported({
      codec: selectedCodec,
      width,
      height,
      bitrate: 10_000_000,
      framerate: fps,
    }).catch(() => ({ supported: false }));

    if (!vp9Check || !vp9Check.supported) {
      selectedCodec = "vp8";
      codecId = "V_VP8";
    }

    const encodedChunks = [];
    let encoderErr = null;

    const encoder = new VideoEncoder({
      output: (chunk) => {
        const data = new Uint8Array(chunk.byteLength);
        chunk.copyTo(data);
        encodedChunks.push({
          data,
          timestampUs: chunk.timestamp,
          isKey: chunk.type === "key",
        });
      },
      error: (err) => {
        encoderErr = err;
      },
    });

    encoder.configure({
      codec: selectedCodec,
      width,
      height,
      bitrate: 10_000_000,
      framerate: fps,
    });

    try {
      for (let i = 0; i < totalFrames; i++) {
        if (this.cancelled || encoderErr) break;

        // Render exact deterministic frame at fixed dt!
        renderFrame(dt, i);

        // Capture frame immediately from WebGL canvas with exact synthetic timestamp
        const timestampUs = i * frameDurationUs;
        const frame = new VideoFrame(canvas, {
          timestamp: timestampUs,
          duration: frameDurationUs,
        });
        const isKeyFrame = i % (fps * 2) === 0;
        encoder.encode(frame, { keyFrame: isKeyFrame });
        frame.close();

        if (onProgress) onProgress(i + 1, totalFrames);

        // Keep UI responsive & prevent encoder queue backpressure
        if (encoder.encodeQueueSize > 8 || i % 2 === 0) {
          await new Promise((r) => setTimeout(r, 0));
        }
      }

      if (!this.cancelled && !encoderErr) {
        await encoder.flush();
      }
    } finally {
      try {
        encoder.close();
      } catch {
        // ignore
      }
      this.recording = false;
    }

    if (encoderErr) throw encoderErr;
    if (this.cancelled || encodedChunks.length === 0) return null;

    const blob = buildWebMBlob(encodedChunks, width, height, codecId, durationSec * 1000);
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `suzume-trailer-${fps}fps.webm`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 10000);
    return blob;
  }
}
