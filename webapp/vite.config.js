import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { defineConfig } from "vite";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const ASSETS_DIR = path.resolve(__dirname, "assets");
const SFX_DIR = path.resolve(ASSETS_DIR, "sfx");
const AUDIO_EXTS = new Set([".mp3", ".wav", ".ogg", ".m4a"]);

function listSfxFiles() {
  if (!fs.existsSync(SFX_DIR)) return [];
  return fs
    .readdirSync(SFX_DIR)
    .filter((name) => AUDIO_EXTS.has(path.extname(name).toLowerCase()))
    .sort();
}

const MIME_TYPES = {
  ".glb": "model/gltf-binary",
  ".gltf": "model/gltf+json",
  ".mp3": "audio/mpeg",
  ".wav": "audio/wav",
  ".ogg": "audio/ogg",
  ".m4a": "audio/mp4",
  ".png": "image/png",
  ".jpg": "image/jpeg",
  ".webp": "image/webp",
  ".txt": "text/plain; charset=utf-8",
};

function serveAssetsPlugin() {
  return {
    name: "serve-and-copy-assets",
    configureServer(server) {
      server.middlewares.use("/assets", (req, res, next) => {
        if (!req.url) return next();
        const urlPath = decodeURIComponent(req.url.split("?")[0]);
        const normalized = path.normalize(urlPath).replace(/^(\.\.(\/|\\|$))+/, "");
        const filePath = path.join(ASSETS_DIR, normalized);

        if (!filePath.startsWith(ASSETS_DIR)) {
          res.statusCode = 403;
          res.end("Forbidden");
          return;
        }

        if (!fs.existsSync(filePath) || fs.statSync(filePath).isDirectory()) {
          // Explicit 404 (prevents Vite SPA fallback returning index.html for optional SFX files)
          res.statusCode = 404;
          res.end("Not Found");
          return;
        }

        const stat = fs.statSync(filePath);
        const ext = path.extname(filePath).toLowerCase();
        res.setHeader("Content-Type", MIME_TYPES[ext] || "application/octet-stream");
        res.setHeader("Content-Length", stat.size);
        res.setHeader("Cache-Control", "no-cache");
        if (req.method === "HEAD") {
          res.end();
          return;
        }
        fs.createReadStream(filePath).pipe(res);
      });
    },
    closeBundle() {
      const distAssets = path.resolve(__dirname, "dist", "assets");
      if (fs.existsSync(ASSETS_DIR)) {
        fs.cpSync(ASSETS_DIR, distAssets, { recursive: true });
      }
    },
  };
}

export default defineConfig({
  base: process.env.VITE_BASE || "./",
  publicDir: "public",
  define: {
    __SFX_MANIFEST__: JSON.stringify(listSfxFiles()),
  },
  plugins: [serveAssetsPlugin()],
  server: {
    port: 5173,
    open: false,
  },
  build: {
    outDir: "dist",
    assetsDir: "bundle",
  },
});
