#!/usr/bin/env node
/**
 * QLineMC 15 Kanal Sosyal Medya & AI Video Yönetim Paneli Sunucusu
 * Sıfır harici npm bağımlılığı — doğrudan Node.js ile çalışır.
 * Varsayılan adres: http://localhost:3845
 */

const http = require("http");
const fs = require("fs");
const path = require("path");
const crypto = require("crypto");
const zlib = require("zlib");
const os = require("os");
const { spawn } = require("child_process");

const ROOT_DIR = path.resolve(__dirname, "..");

// Dahili sıfır-bağımlılık .env yükleyici
(function loadDotEnv() {
  const envPath = path.join(ROOT_DIR, ".env");
  if (!fs.existsSync(envPath)) return;
  for (const rawLine of fs.readFileSync(envPath, "utf-8").split(/\r?\n/)) {
    const line = rawLine.trim();
    if (!line || line.startsWith("#")) continue;
    const eq = line.indexOf("=");
    if (eq === -1) continue;
    const key = line.slice(0, eq).trim();
    let val = line.slice(eq + 1).trim();
    if ((val.startsWith('"') && val.endsWith('"')) || (val.startsWith("'") && val.endsWith("'"))) {
      val = val.slice(1, -1);
    }
    if (key === "GEMINI_API_KEY" && val.startsWith("BURAYA_")) continue;
    if (key && process.env[key] === undefined) {
      process.env[key] = val;
    }
  }
})();

const PORT = Number(process.env.PORT || 3221);
const HOST = process.env.HOST || (process.env.VDS_PUBLIC === "1" ? "0.0.0.0" : "127.0.0.1");
const PY_BIN = process.env.PYTHON_BIN || (process.platform === "win32" ? "python" : "python3");
const AUTH_ENABLED = process.env.PANEL_AUTH_DISABLED !== "1";
const PANEL_PASSWORD = (process.env.PANEL_PASSWORD || "").trim() || "QLineMC2026!";
const SESSION_COOKIE = "qline_session";
const SESSION_TTL_MS = 7 * 24 * 60 * 60 * 1000;
const SESSION_SECRET_PATH = path.join(ROOT_DIR, "data", ".session_secret");

function getSessionSecret() {
  if (fs.existsSync(SESSION_SECRET_PATH)) {
    return fs.readFileSync(SESSION_SECRET_PATH, "utf-8").trim();
  }
  const sec = crypto.randomBytes(32).toString("hex");
  fs.mkdirSync(path.dirname(SESSION_SECRET_PATH), { recursive: true });
  fs.writeFileSync(SESSION_SECRET_PATH, sec, "utf-8");
  return sec;
}
const SESSION_SECRET = getSessionSecret();
const loginAttempts = new Map();

function sha256Buf(str) {
  return crypto.createHash("sha256").update(String(str)).digest();
}

function verifyPassword(input) {
  return crypto.timingSafeEqual(sha256Buf(input || ""), sha256Buf(PANEL_PASSWORD));
}

function createSessionToken() {
  const exp = String(Date.now() + SESSION_TTL_MS);
  const sig = crypto.createHmac("sha256", SESSION_SECRET).update(`${exp}:${PANEL_PASSWORD}`).digest("hex");
  return `${exp}.${sig}`;
}

function parseCookies(req) {
  const out = {};
  const raw = req.headers.cookie || "";
  for (const part of raw.split(";")) {
    const idx = part.indexOf("=");
    if (idx > 0) {
      out[part.slice(0, idx).trim()] = decodeURIComponent(part.slice(idx + 1).trim());
    }
  }
  return out;
}

function isAuthenticated(req) {
  if (!AUTH_ENABLED) return true;
  const cookies = parseCookies(req);
  const tok = cookies[SESSION_COOKIE];
  if (!tok || !tok.includes(".")) return false;
  const [exp, sig] = tok.split(".");
  if (!exp || !sig || Number(exp) < Date.now()) return false;
  const expected = crypto.createHmac("sha256", SESSION_SECRET).update(`${exp}:${PANEL_PASSWORD}`).digest("hex");
  if (sig.length !== expected.length) return false;
  return crypto.timingSafeEqual(Buffer.from(sig), Buffer.from(expected));
}

function checkRateLimit(ip) {
  const now = Date.now();
  const rec = loginAttempts.get(ip) || { count: 0, resetAt: now + 5 * 60 * 1000 };
  if (now > rec.resetAt) {
    rec.count = 0;
    rec.resetAt = now + 5 * 60 * 1000;
  }
  loginAttempts.set(ip, rec);
  return rec;
}

const PUBLIC_DIR = path.join(__dirname, "public");
const DB_PATH = path.join(ROOT_DIR, "data", "db.json");
const OUTPUTS_DIR = path.join(ROOT_DIR, "outputs");
const GAMEPLAY_DIR = path.join(ROOT_DIR, "assets", "gameplay");
const RAW_DIR = path.join(ROOT_DIR, "assets", "raw_captures");
const SNAP_DIR = path.join(ROOT_DIR, "assets", "snapshots");
const REPOS_DIR = path.join(ROOT_DIR, "repos");
const ENGINE_DIR = path.join(ROOT_DIR, "video-engine");
const CAMERA_DIR = path.join(ROOT_DIR, "camera-eye");
const HABITAT_DIR = path.join(ROOT_DIR, "vds-habitat");
const LAUNCHER_DIR = path.join(HABITAT_DIR, "launcher");
const CAM_CFG_PATH = path.join(ROOT_DIR, "data", "camera_config.json");
const autopilotNotify = require(path.join(HABITAT_DIR, "autopilot_daemon.js"));

fs.mkdirSync(OUTPUTS_DIR, { recursive: true });
fs.mkdirSync(GAMEPLAY_DIR, { recursive: true });
fs.mkdirSync(RAW_DIR, { recursive: true });
fs.mkdirSync(SNAP_DIR, { recursive: true });

const MIME = {
  ".html": "text/html; charset=utf-8",
  ".css": "text/css; charset=utf-8",
  ".js": "application/javascript; charset=utf-8",
  ".json": "application/json; charset=utf-8",
  ".png": "image/png",
  ".jpg": "image/jpeg",
  ".svg": "image/svg+xml",
  ".mp4": "video/mp4",
  ".mp3": "audio/mpeg",
};

function readDb() {
  return JSON.parse(fs.readFileSync(DB_PATH, "utf-8"));
}

function writeJsonAtomic(filePath, data) {
  const tmpPath = `${filePath}.tmp.${process.pid}.${Date.now()}`;
  fs.writeFileSync(tmpPath, JSON.stringify(data, null, 2), "utf-8");
  fs.renameSync(tmpPath, filePath);
}

function writeDb(data) {
  writeJsonAtomic(DB_PATH, data);
  invalidateCache();
}

// Akıllı TTL Bellek Önbelleği (15sn telemetride gereksiz Python süreç açılımını engeller)
const apiCache = new Map();
const cacheStats = { hits: 0, misses: 0 };

// === CANLI İŞLEM & YAYIN MONİTÖRÜ (SSE + Gerçek Zamanlı Log Akışı) ===
const PLUGIN_INTEL_PATH = path.join(ROOT_DIR, "data", "plugin_intelligence.json");
const liveOps = {
  activeJob: {
    id: null,
    type: "idle",
    title: "Sistem hazır — beklemede",
    stage: "Boşta",
    progress: 0,
    status: "idle",
    startedAt: null,
    updatedAt: new Date().toISOString(),
    finishedAt: null,
    resultUrl: null,
    error: null,
  },
  recentJobs: [],
  logs: [
    {
      ts: new Date().toISOString(),
      level: "info",
      stage: "Sistem",
      text: "QLineMC Canlı Operasyon Monitörü hazır. Tüm çekim, harita tarama, MC açılış ve plugin analizleri buradan canlı izlenir.",
    },
  ],
};
const sseClients = new Set();

function broadcastOps() {
  const payload = `event: ops\ndata: ${JSON.stringify({ activeJob: liveOps.activeJob, logs: liveOps.logs.slice(0, 45), recentJobs: liveOps.recentJobs.slice(0, 8) })}\n\n`;
  for (const client of sseClients) {
    try {
      client.write(payload);
    } catch {
      sseClients.delete(client);
    }
  }
}

function pushOpLog(text, level = "info", stage = "") {
  const clean = String(text || "").trim();
  if (!clean) return;
  liveOps.logs.unshift({
    ts: new Date().toISOString(),
    level,
    stage: stage || liveOps.activeJob.stage || "Sistem",
    text: clean.slice(0, 400),
  });
  liveOps.logs = liveOps.logs.slice(0, 80);
  broadcastOps();
}

function updateLiveJob(patch) {
  liveOps.activeJob = {
    ...liveOps.activeJob,
    ...patch,
    updatedAt: new Date().toISOString(),
  };
  broadcastOps();
}

function startLiveJob(type, title, stage = "Başlatılıyor") {
  const job = {
    id: `job-${Date.now()}`,
    type,
    title,
    stage,
    progress: 8,
    status: "running",
    startedAt: new Date().toISOString(),
    updatedAt: new Date().toISOString(),
    finishedAt: null,
    resultUrl: null,
    error: null,
  };
  liveOps.activeJob = job;
  pushOpLog(`▶ Başladı: ${title}`, "info", stage);
  return job;
}

function finishLiveJob(ok, summary, resultUrl = null) {
  const now = new Date().toISOString();
  liveOps.activeJob = {
    ...liveOps.activeJob,
    status: ok ? "done" : "error",
    stage: ok ? "Tamamlandı" : "Hata",
    progress: ok ? 100 : liveOps.activeJob.progress,
    finishedAt: now,
    updatedAt: now,
    resultUrl: resultUrl || liveOps.activeJob.resultUrl,
    error: ok ? null : String(summary || "Bilinmeyen hata"),
  };
  liveOps.recentJobs.unshift({ ...liveOps.activeJob });
  liveOps.recentJobs = liveOps.recentJobs.slice(0, 12);
  pushOpLog(ok ? `✓ Tamamlandı: ${summary}` : `✕ Hata: ${summary}`, ok ? "success" : "error", ok ? "Bitti" : "Hata");
}

function runPythonLive(scriptName, args, baseDir, stageLabel) {
  return new Promise((resolve, reject) => {
    const scriptPath = path.join(baseDir, scriptName);
    const proc = spawn(PY_BIN, [scriptPath, ...args], {
      cwd: ROOT_DIR,
      env: { ...process.env, PYTHONIOENCODING: "utf-8", PYTHONUNBUFFERED: "1" },
    });
    let stdout = "";
    let stderr = "";
    const handleChunk = (chunk, isErr) => {
      const s = chunk.toString("utf-8");
      if (isErr) stderr += s;
      else stdout += s;
      for (const line of s.split(/\r?\n/)) {
        const t = line.trim();
        if (!t || t.startsWith("{") || t.startsWith("}") || t.startsWith('"')) continue;
        const stepM = t.match(/^\[(\d)\/(\d)\]\s*(.+)/);
        if (stepM) {
          const cur = Number(stepM[1]);
          const tot = Math.max(1, Number(stepM[2]));
          const pct = Math.min(95, Math.max(12, Math.round(((cur + 0.5) / (tot + 0.5)) * 100)));
          updateLiveJob({ stage: stepM[3].slice(0, 72), progress: pct });
        }
        pushOpLog(t, isErr ? "warn" : "info", stageLabel);
      }
    };
    proc.stdout.on("data", (d) => handleChunk(d, false));
    proc.stderr.on("data", (d) => handleChunk(d, true));
    proc.on("close", (code) => {
      if (code !== 0) {
        return reject(new Error(stderr.trim() || stdout.trim() || `Python çıkışı: ${code}`));
      }
      const trimmed = stdout.trim();
      const jsonStart = trimmed.lastIndexOf("\n{");
      const candidate = jsonStart !== -1 ? trimmed.slice(jsonStart + 1) : trimmed;
      try {
        resolve(JSON.parse(candidate));
      } catch {
        try {
          resolve(JSON.parse(trimmed));
        } catch {
          resolve({ raw: trimmed });
        }
      }
    });
    proc.on("error", reject);
  });
}

setInterval(() => {
  for (const client of sseClients) {
    try {
      client.write(": ping\n\n");
    } catch {
      sseClients.delete(client);
    }
  }
}, 30000);

const SOCIAL_APIS_PATH = path.join(ROOT_DIR, "data", "social_apis.json");

function readSocialApis() {
  const def = {
    publicBaseUrl: "",
    discord: { botToken: "", channelId: "", webhookUrl: "" },
    youtube: { enabled: false, clientSecretPath: "data/credentials/youtube_client_secret.json", tokenPath: "data/credentials/youtube_token.json", privacy: "public" },
    instagram: { enabled: false, accessToken: "", igUserId: "" },
    tiktok: { enabled: false, accessToken: "", privacyLevel: "PUBLIC_TO_EVERYONE", postMode: "direct" },
    channelOverrides: {},
  };
  if (!fs.existsSync(SOCIAL_APIS_PATH)) return def;
  try {
    const d = JSON.parse(fs.readFileSync(SOCIAL_APIS_PATH, "utf-8"));
    return {
      ...def,
      ...d,
      discord: { ...def.discord, ...(d.discord || {}) },
      youtube: { ...def.youtube, ...(d.youtube || {}) },
      instagram: { ...def.instagram, ...(d.instagram || {}) },
      tiktok: { ...def.tiktok, ...(d.tiktok || {}) },
    };
  } catch {
    return def;
  }
}

function maskSecret(s) {
  const v = String(s || "").trim();
  if (!v) return "";
  if (v.length <= 10) return "••••••";
  return `${v.slice(0, 5)}••••${v.slice(-4)}`;
}

function computeNextTimerSlot(hours = [12, 17, 21]) {
  const sorted = [...new Set((hours || [12, 17, 21]).map(Number).filter((n) => Number.isInteger(n) && n >= 0 && n <= 23))].sort((a, b) => a - b);
  if (!sorted.length) return { nextSlotLabel: "-", secondsUntil: null };
  const trDate = new Date(Date.now() + 3 * 3600 * 1000);
  const curH = trDate.getUTCHours();
  const curM = trDate.getUTCMinutes();
  const curS = trDate.getUTCSeconds();
  let targetH = sorted.find((h) => h > curH || (h === curH && curM === 0 && curS < 10));
  let dayOffset = 0;
  if (targetH === undefined) {
    targetH = sorted[0];
    dayOffset = 1;
  }
  const diffSec = Math.max(0, dayOffset * 86400 + targetH * 3600 - (curH * 3600 + curM * 60 + curS));
  return {
    nextSlotLabel: `${dayOffset === 0 ? "Bugün" : "Yarın"} ${String(targetH).padStart(2, "0")}:00 TR`,
    nextHour: targetH,
    secondsUntil: diffSec,
  };
}

function getCached(key) {
  const entry = apiCache.get(key);
  if (entry && entry.exp > Date.now()) {
    cacheStats.hits += 1;
    return entry.val;
  }
  if (entry) apiCache.delete(key);
  cacheStats.misses += 1;
  return null;
}

function setCached(key, val, ttlMs) {
  apiCache.set(key, { val, exp: Date.now() + ttlMs });
}

function invalidateCache(prefix = "") {
  if (!prefix) {
    apiCache.clear();
    return;
  }
  for (const k of apiCache.keys()) {
    if (k.startsWith(prefix)) apiCache.delete(k);
  }
}

function sendJson(res, status, obj, req = null) {
  const raw = Buffer.from(JSON.stringify(obj, null, 2), "utf-8");
  const acceptEnc = String(req?.headers?.["accept-encoding"] || "");
  if (raw.length > 1024 && acceptEnc.includes("gzip")) {
    const gz = zlib.gzipSync(raw, { level: 6 });
    res.writeHead(status, {
      "Content-Type": "application/json; charset=utf-8",
      "Content-Encoding": "gzip",
      "Vary": "Accept-Encoding",
      "Cache-Control": "no-store",
      "Content-Length": gz.length,
    });
    return res.end(gz);
  }
  res.writeHead(status, {
    "Content-Type": "application/json; charset=utf-8",
    "Cache-Control": "no-store",
    "Content-Length": raw.length,
  });
  res.end(raw);
}

function readBody(req) {
  return new Promise((resolve, reject) => {
    let data = "";
    req.on("data", (chunk) => {
      data += chunk;
      if (data.length > 5 * 1024 * 1024) {
        reject(new Error("Payload too large"));
      }
    });
    req.on("end", () => {
      if (!data.trim()) return resolve({});
      try {
        resolve(JSON.parse(data));
      } catch (e) {
        reject(new Error("Invalid JSON"));
      }
    });
    req.on("error", reject);
  });
}

function runPython(scriptName, args, baseDir = ENGINE_DIR) {
  return new Promise((resolve, reject) => {
    const scriptPath = path.join(baseDir, scriptName);
    const proc = spawn(PY_BIN, [scriptPath, ...args], {
      cwd: ROOT_DIR,
      env: { ...process.env, PYTHONIOENCODING: "utf-8" },
    });
    let stdout = "";
    let stderr = "";
    proc.stdout.on("data", (d) => (stdout += d.toString("utf-8")));
    proc.stderr.on("data", (d) => (stderr += d.toString("utf-8")));
    proc.on("close", (code) => {
      if (code !== 0) {
        return reject(new Error(stderr.trim() || stdout.trim() || `Python çıkışı: ${code}`));
      }
      const trimmed = stdout.trim();
      const jsonStart = trimmed.lastIndexOf("\n{");
      const candidate = jsonStart !== -1 ? trimmed.slice(jsonStart + 1) : trimmed;
      try {
        resolve(JSON.parse(candidate));
      } catch {
        try {
          resolve(JSON.parse(trimmed));
        } catch {
          resolve({ raw: trimmed });
        }
      }
    });
    proc.on("error", reject);
  });
}

function readCamConfig() {
  if (fs.existsSync(CAM_CFG_PATH)) {
    return JSON.parse(fs.readFileSync(CAM_CFG_PATH, "utf-8"));
  }
  return {
    host: "127.0.0.1",
    port: 25575,
    password: "",
    cameraAccount: "QLineCam",
    defaultMode: "TrapPvP",
  };
}

function getSystemInfo() {
  const outputs = fs.existsSync(OUTPUTS_DIR)
    ? fs
        .readdirSync(OUTPUTS_DIR)
        .filter((f) => f.endsWith(".mp4"))
        .map((f) => {
          const st = fs.statSync(path.join(OUTPUTS_DIR, f));
          return {
            name: f,
            url: `/outputs/${encodeURIComponent(f)}`,
            sizeMB: Number((st.size / (1024 * 1024)).toFixed(2)),
            updatedAt: st.mtime.toISOString(),
          };
        })
        .sort((a, b) => b.updatedAt.localeCompare(a.updatedAt))
    : [];

  const gameplayClips = fs.existsSync(GAMEPLAY_DIR)
    ? fs.readdirSync(GAMEPLAY_DIR).filter((f) => /\.(mp4|mov|mkv)$/i.test(f))
    : [];

  const repos = fs.existsSync(REPOS_DIR)
    ? fs
        .readdirSync(REPOS_DIR, { withFileTypes: true })
        .filter((d) => d.isDirectory())
        .map((d) => d.name)
    : [];

  return {
    rootDir: ROOT_DIR,
    geminiApiKeySet: Boolean(process.env.GEMINI_API_KEY),
    outputs,
    gameplayClips,
    repos,
    skillPaths: [
      path.join(ROOT_DIR, ".agents", "skills", "qlinemc-social-media", "SKILL.md"),
      path.join(process.env.USERPROFILE || "", ".gemini", "config", "skills", "qlinemc-social-media", "SKILL.md"),
    ],
  };
}

function serveVideoWithRange(req, res, filePath) {
  if (!fs.existsSync(filePath)) {
    res.writeHead(404);
    return res.end("Not found");
  }
  const stat = fs.statSync(filePath);
  const total = stat.size;
  const range = req.headers.range;
  if (range) {
    const [startStr, endStr] = range.replace(/bytes=/, "").split("-");
    const start = parseInt(startStr, 10);
    const end = endStr ? parseInt(endStr, 10) : total - 1;
    const chunkSize = end - start + 1;
    res.writeHead(206, {
      "Content-Range": `bytes ${start}-${end}/${total}`,
      "Accept-Ranges": "bytes",
      "Content-Length": chunkSize,
      "Content-Type": "video/mp4",
    });
    fs.createReadStream(filePath, { start, end }).pipe(res);
  } else {
    res.writeHead(200, {
      "Content-Length": total,
      "Content-Type": "video/mp4",
      "Accept-Ranges": "bytes",
    });
    fs.createReadStream(filePath).pipe(res);
  }
}

function csvEscape(v) {
  const s = String(v ?? "").replace(/"/g, '""');
  return `"${s}"`;
}

const server = http.createServer(async (req, res) => {
  try {
    const parsed = new URL(req.url, `http://localhost:${PORT}`);
    const pathname = decodeURIComponent(parsed.pathname);

    // === KİMLİK DOĞRULAMA (GİRİŞ ŞİFRESİ) UÇ NOKTALARI ===
    if (pathname === "/api/auth/status" && req.method === "GET") {
      return sendJson(res, 200, { authEnabled: AUTH_ENABLED, authenticated: isAuthenticated(req) });
    }

    if (pathname === "/api/auth/login" && req.method === "POST") {
      const ip = req.socket.remoteAddress || "unknown";
      const lim = checkRateLimit(ip);
      if (lim.count >= 10) {
        return sendJson(res, 429, { error: "Çok fazla hatalı deneme. 5 dakika sonra tekrar deneyin." });
      }
      const body = await readBody(req);
      if (!verifyPassword(body.password)) {
        lim.count += 1;
        return sendJson(res, 401, { error: "Hatalı şifre. Lütfen tekrar deneyin." });
      }
      lim.count = 0;
      const token = createSessionToken();
      res.writeHead(200, {
        "Content-Type": "application/json; charset=utf-8",
        "Set-Cookie": `${SESSION_COOKIE}=${encodeURIComponent(token)}; HttpOnly; SameSite=Lax; Path=/; Max-Age=${Math.floor(SESSION_TTL_MS / 1000)}`,
        "Cache-Control": "no-store",
      });
      return res.end(JSON.stringify({ ok: true }));
    }

    if (pathname === "/api/auth/logout" && req.method === "POST") {
      res.writeHead(200, {
        "Content-Type": "application/json; charset=utf-8",
        "Set-Cookie": `${SESSION_COOKIE}=; HttpOnly; SameSite=Lax; Path=/; Max-Age=0`,
      });
      return res.end(JSON.stringify({ ok: true }));
    }

    if (pathname === "/login" && req.method === "GET") {
      if (isAuthenticated(req)) {
        res.writeHead(302, { Location: "/" });
        return res.end();
      }
      const loginFile = path.join(PUBLIC_DIR, "login.html");
      res.writeHead(200, { "Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-store" });
      return fs.createReadStream(loginFile).pipe(res);
    }

    // İmzalı geçici MP4 erişimi (yalnızca Meta Instagram Graph / TikTok API video çekimi için, 45 dk geçerli!)
    const pubMediaMatch = pathname.match(/^\/public-media\/(\d+)\.([a-f0-9]{64})\/([^/]+)$/);
    if (pubMediaMatch && req.method === "GET") {
      const [, expStr, sig, rawName] = pubMediaMatch;
      const safeName = path.basename(decodeURIComponent(rawName));
      const expected = crypto.createHmac("sha256", SESSION_SECRET).update(`${expStr}:${safeName}`).digest("hex");
      const validTime = Number(expStr) * 1000 > Date.now();
      const validSig = sig.length === expected.length && crypto.timingSafeEqual(Buffer.from(sig), Buffer.from(expected));
      if (!validTime || !validSig) {
        return sendJson(res, 403, { error: "Geçersiz veya süresi dolmuş medya imzası." });
      }
      return serveVideoWithRange(req, res, path.join(OUTPUTS_DIR, safeName));
    }

    // Giriş sayfasının ihtiyaç duyduğu statik dosyalar hariç tüm isteklerde oturum zorunlu!
    const publicAssets = new Set(["/logo.png", "/styles.css"]);
    if (!publicAssets.has(pathname) && !isAuthenticated(req)) {
      if (pathname.startsWith("/api/") || pathname.startsWith("/outputs/") || pathname.startsWith("/raw/") || pathname.startsWith("/snapshots/")) {
        return sendJson(res, 401, { error: "Oturum gerekli. Lütfen giriş yapın.", loginUrl: "/login" });
      }
      res.writeHead(302, { Location: "/login" });
      return res.end();
    }

    // === CANLI OPERASYON MONİTÖRÜ (SSE + CANLI MC EKRAN + ANLIK TEST VİDEOSU) ===
    if (pathname === "/api/live/status" && req.method === "GET") {
      return sendJson(
        res,
        200,
        {
          ok: true,
          activeJob: liveOps.activeJob,
          recentJobs: liveOps.recentJobs.slice(0, 8),
          logs: liveOps.logs.slice(0, 50),
          serverTime: new Date().toISOString(),
        },
        req
      );
    }

    if (pathname === "/api/live/stream" && req.method === "GET") {
      res.writeHead(200, {
        "Content-Type": "text/event-stream; charset=utf-8",
        "Cache-Control": "no-cache, no-transform",
        "Connection": "keep-alive",
        "X-Accel-Buffering": "no",
      });
      res.write(`event: ops\ndata: ${JSON.stringify({ activeJob: liveOps.activeJob, logs: liveOps.logs.slice(0, 45), recentJobs: liveOps.recentJobs.slice(0, 8) })}\n\n`);
      sseClients.add(res);
      req.on("close", () => sseClients.delete(res));
      return;
    }

    if (pathname === "/api/live/mc-preview" && req.method === "POST") {
      const body = await readBody(req);
      pushOpLog("📸 Canlı Minecraft / Xvfb ekran görüntüsü alınıyor...", "info", "MC Gözü");
      const args = ["--action", "snapshot", "--out", path.join(SNAP_DIR, "live_mc_preview.png")];
      if (body.title) args.push("--title", String(body.title));
      const snap = await runPython("mc_capture.py", args, CAMERA_DIR);
      const winInfo = await runPython("mc_capture.py", ["--action", "windows"], CAMERA_DIR).catch(() => ({ windows: [] }));
      pushOpLog(`✓ Canlı ekran güncellendi (${snap.source || snap.platform || "ok"})`, "success", "MC Gözü");
      return sendJson(
        res,
        200,
        {
          ok: true,
          snapshotUrl: `/snapshots/live_mc_preview.png?t=${Date.now()}`,
          source: snap.source,
          platform: snap.platform,
          windows: winInfo.windows || [],
        },
        req
      );
    }

    if (pathname === "/api/live/test-video" && req.method === "POST") {
      if (liveOps.activeJob.status === "running") {
        return sendJson(res, 409, { error: `Şu an başka bir işlem çalışıyor: ${liveOps.activeJob.title}` }, req);
      }
      const body = await readBody(req);
      const outName = `qlinemc_live_test_${Date.now()}.mp4`;
      const outPath = path.join(OUTPUTS_DIR, outName);
      const rawClips = fs
        .readdirSync(RAW_DIR)
        .filter((f) => /\.mp4$/i.test(f))
        .map((f) => ({ name: f, mtime: fs.statSync(path.join(RAW_DIR, f)).mtimeMs }))
        .sort((a, b) => b.mtime - a.mtime);

      const job = startLiveJob("test_video", "Pro Viral Kurgu Test Videosu (-16 LUFS)", "Ses & Görsel Hazırlık");
      (async () => {
        try {
          let resData;
          if (rawClips.length > 0 && body.mode !== "scenes") {
            const rawPath = path.join(RAW_DIR, rawClips[0].name);
            pushOpLog(`Ham kayıt seçildi: ${rawClips[0].name} -> AI Yönetmen v2.1 başlıyor`, "info", "Pro Kurgu");
            resData = await runPythonLive(
              "ai_director.py",
              [
                "--input", rawPath,
                "--output", outPath,
                "--game-mode", String(body.gameMode || "TrapPvP"),
                "--voice", String(body.voice || "enerjik_erkek"),
                "--hint", String(body.hint || "QLineMC TrapPvP canlı test videosu"),
              ],
              ENGINE_DIR,
              "Pro Kurgu"
            );
          } else {
            const scDir = path.join(ROOT_DIR, "assets", "scenes", "trappvp_tuzak");
            const scenes = fs.readdirSync(scDir).filter((f) => /\.(jpg|jpeg|png)$/i.test(f)).sort().map((f) => path.join(scDir, f));
            resData = await runPythonLive(
              "cinematic_scenes.py",
              [
                "--script", "Full Netherite oyuncu köprüden koştu, gizli piston tuzağını fark etmedi bile! QLineMC TrapPvP arenasında zeka her zaman kazanır!",
                "--scenes", ...scenes,
                "--output", outPath,
                "--badge-sub", "QLINEMC TRAPPVP",
                "--server-ip", "play.qlinemc.net",
                "--hook-header", "GİZLİ PİSTON TUZAĞI!",
                "--voice", "enerjik_erkek",
              ],
              ENGINE_DIR,
              "Sinematik Kurgu"
            );
          }
          const db = readDb();
          const plan = resData.plan || {};
          db.videos.unshift({
            id: `vid-${Date.now()}`,
            title: plan.title || "QLineMC Canlı Test Videosu",
            pillarId: "trappvp",
            format: "skit",
            gameMode: String(body.gameMode || "TrapPvP"),
            status: "Render Hazır",
            targetChannels: ["ch-trap-tt", "ch-trap-ig", "ch-trap-yt"],
            hook: plan.hook || "",
            scriptText: (plan.cuts || []).map((c) => c.narration_tr).join(" "),
            caption: plan.caption_tiktok || "",
            captionInstagram: plan.caption_instagram || "",
            hashtags: plan.hashtags || ["#minecraft", "#trappvp", "#qlinemc"],
            badgeTop: "PLAY.QLINEMC.NET",
            badgeSub: plan.badge_sub || "QLINEMC TRAPPVP",
            canlandirma: false,
            outputFile: `/outputs/${encodeURIComponent(outName)}`,
            createdAt: new Date().toISOString(),
          });
          writeDb(db);
          finishLiveJob(true, `Video hazır: ${outName} (${resData.duration || "?"} sn, -16 LUFS)`, `/outputs/${encodeURIComponent(outName)}`);
          const vUrl = autopilotNotify.makeSignedVideoUrl(outName);
          autopilotNotify.pushNotification(
            "success",
            `🎬 Yeni Test Videosu Hazır: ${plan.title || "QLineMC TrapPvP"}`,
            `Video üretildi ve -16 LUFS sesle kurgulandı (${resData.duration || "?"} sn).`,
            [
              { name: "🎥 Video İzle / İndir URL", value: `[Videoyu Aç (${outName})](${vUrl})\n${vUrl}`, inline: false },
              { name: "🖥️ Panel", value: autopilotNotify.getPanelBaseUrl(), inline: true },
            ],
            vUrl
          ).catch(() => {});
        } catch (err) {
          finishLiveJob(false, err.message);
        }
      })();
      return sendJson(res, 202, { ok: true, job, message: "Canlı test videosu arka planda başlatıldı — ilerlemeyi monitörden izleyebilirsiniz." }, req);
    }

    // === ÇOKLU PLATFORM API KASASI (YouTube / Instagram Graph / TikTok) ===
    if (pathname === "/api/social-apis/config" && req.method === "GET") {
      const cfg = readSocialApis();
      let liveStatus = {};
      try {
        liveStatus = await runPython("social_publisher.py", ["--action", "status"], ENGINE_DIR);
      } catch (e) {
        liveStatus = { ok: false, error: e.message };
      }
      return sendJson(
        res,
        200,
        {
          ok: true,
          geminiConfigured: Boolean(process.env.GEMINI_API_KEY && !process.env.GEMINI_API_KEY.startsWith("BURAYA_")),
          geminiKeyMasked: maskSecret(process.env.GEMINI_API_KEY || ""),
          publicBaseUrl: cfg.publicBaseUrl || "",
          discord: {
            channelId: cfg.discord?.channelId || "",
            botTokenMasked: maskSecret(cfg.discord?.botToken || ""),
            webhookUrl: cfg.discord?.webhookUrl || "",
            botConfigured: Boolean(cfg.discord?.botToken && cfg.discord?.channelId),
            webhookConfigured: Boolean(cfg.discord?.webhookUrl),
          },
          youtube: {
            enabled: Boolean(cfg.youtube.enabled),
            privacy: cfg.youtube.privacy || "public",
            configured: Boolean(liveStatus?.platforms?.youtube?.configured),
          },
          instagram: {
            enabled: Boolean(cfg.instagram.enabled),
            igUserId: cfg.instagram.igUserId || "",
            accessTokenMasked: maskSecret(cfg.instagram.accessToken),
            configured: Boolean(cfg.instagram.accessToken && cfg.instagram.igUserId),
          },
          tiktok: {
            enabled: Boolean(cfg.tiktok.enabled),
            postMode: cfg.tiktok.postMode || "direct",
            privacyLevel: cfg.tiktok.privacyLevel || "PUBLIC_TO_EVERYONE",
            accessTokenMasked: maskSecret(cfg.tiktok.accessToken),
            configured: Boolean(cfg.tiktok.accessToken),
          },
          activeChannelsByPlatform: liveStatus.activeChannelsByPlatform || { TikTok: 0, Instagram: 0, YouTube: 0 },
          totalActiveChannels: liveStatus.totalActiveChannels || 0,
        },
        req
      );
    }

    if (pathname === "/api/social-apis/config" && req.method === "POST") {
      const body = await readBody(req);
      const cur = readSocialApis();
      const cleanSecret = (incoming, existing) => {
        const s = String(incoming ?? "").trim();
        if (!s || s.includes("••••")) return existing || "";
        return s;
      };
      const next = {
        ...cur,
        publicBaseUrl: String(body.publicBaseUrl ?? cur.publicBaseUrl ?? "").trim().replace(/\/+$/, ""),
        discord: {
          ...cur.discord,
          botToken: cleanSecret(body.discord?.botToken, cur.discord?.botToken),
          channelId: String(body.discord?.channelId ?? cur.discord?.channelId ?? "").replace(/\D/g, ""),
          webhookUrl: String(body.discord?.webhookUrl ?? cur.discord?.webhookUrl ?? "").trim(),
        },
        youtube: {
          ...cur.youtube,
          enabled: body.youtube?.enabled !== undefined ? Boolean(body.youtube.enabled) : cur.youtube.enabled,
          privacy: String(body.youtube?.privacy || cur.youtube.privacy || "public"),
        },
        instagram: {
          ...cur.instagram,
          enabled: body.instagram?.enabled !== undefined ? Boolean(body.instagram.enabled) : cur.instagram.enabled,
          igUserId: String(body.instagram?.igUserId ?? cur.instagram.igUserId ?? "").trim(),
          accessToken: cleanSecret(body.instagram?.accessToken, cur.instagram.accessToken),
        },
        tiktok: {
          ...cur.tiktok,
          enabled: body.tiktok?.enabled !== undefined ? Boolean(body.tiktok.enabled) : cur.tiktok.enabled,
          postMode: String(body.tiktok?.postMode || cur.tiktok.postMode || "direct"),
          privacyLevel: String(body.tiktok?.privacyLevel || cur.tiktok.privacyLevel || "PUBLIC_TO_EVERYONE"),
          accessToken: cleanSecret(body.tiktok?.accessToken, cur.tiktok.accessToken),
        },
      };
      // Opsiyonel GEMINI_API_KEY canlı güncelleme (.env + process.env, restart gerektirmez!)
      if (body.geminiApiKey && String(body.geminiApiKey).trim() && !String(body.geminiApiKey).includes("••••")) {
        const gKey = String(body.geminiApiKey).trim();
        process.env.GEMINI_API_KEY = gKey;
        const envPath = path.join(ROOT_DIR, ".env");
        let lines = fs.existsSync(envPath) ? fs.readFileSync(envPath, "utf-8").split(/\r?\n/) : [];
        let found = false;
        lines = lines.map((ln) => {
          if (ln.trim().startsWith("GEMINI_API_KEY=")) {
            found = true;
            return `GEMINI_API_KEY=${gKey}`;
          }
          return ln;
        });
        if (!found) lines.push(`GEMINI_API_KEY=${gKey}`);
        fs.writeFileSync(envPath, lines.filter((l, i, a) => !(i === a.length - 1 && l === "")).join("\n") + "\n", { encoding: "utf-8", mode: 0o600 });
        if (process.platform !== "win32") {
          try { fs.chmodSync(envPath, 0o600); } catch {}
        }
      }
      // Opsiyonel YouTube client_secret.json yapıştırma desteği
      if (body.youtube?.clientSecretJson && String(body.youtube.clientSecretJson).trim().startsWith("{")) {
        const credDir = path.join(ROOT_DIR, "data", "credentials");
        fs.mkdirSync(credDir, { recursive: true });
        fs.writeFileSync(path.join(credDir, "youtube_client_secret.json"), String(body.youtube.clientSecretJson).trim(), "utf-8");
      }
      writeJsonAtomic(SOCIAL_APIS_PATH, next);
      if (process.platform !== "win32") {
        try { fs.chmodSync(SOCIAL_APIS_PATH, 0o600); } catch {}
      }
      pushOpLog("🔑 Platform API ayarları kaydedildi (YouTube/IG/TikTok).", "success", "API Kasa");
      return sendJson(res, 200, { ok: true, saved: true }, req);
    }

    if (pathname === "/api/social-apis/publish-latest" && req.method === "POST") {
      const body = await readBody(req);
      const outputs = getSystemInfo().outputs;
      if (!outputs.length) return sendJson(res, 404, { error: "Paylaşılacak kurgulu video bulunamadı." }, req);
      const latest = outputs[0];
      const db = readDb();
      const vidRec = (db.videos || []).find((v) => v.outputFile === latest.url) || {};
      const dryRun = Boolean(body.dryRun);
      startLiveJob("social_publish", `${dryRun ? "[TEST] " : ""}Aktif Hesaplara Paylaşım: ${latest.name}`, "API Gönderimi");
      try {
        const args = [
          "--action", "publish",
          "--video", path.join(OUTPUTS_DIR, latest.name),
          "--title", String(vidRec.title || "QLineMC TrapPvP"),
          "--caption-tiktok", String(vidRec.caption || "QLineMC TrapPvP! IP: play.qlinemc.net #minecraft #trappvp #qlinemc"),
          "--caption-instagram", String(vidRec.captionInstagram || "QLineMC TrapPvP! Sunucu: QLineMC #minecraft #trappvp #qlinemc"),
        ];
        if (dryRun) args.push("--dry-run");
        const pubRes = await runPython("social_publisher.py", args, ENGINE_DIR);
        finishLiveJob(true, `Paylaşım tamamlandı: ${pubRes.published_count || 0}/${pubRes.active_channels_found || 0} aktif kanal`);
        if (!dryRun) {
          const { fields, videoUrl } = autopilotNotify.formatPublishFields(pubRes, latest.name);
          autopilotNotify.pushNotification(
            "success",
            `🚀 Video Yayınlandı: ${vidRec.title || latest.name}`,
            `Aktif hesaplara paylaşım tamamlandı (**${pubRes.published_count || 0}/${pubRes.active_channels_found || 0}** kanal).`,
            fields,
            videoUrl
          ).catch(() => {});
        }
        return sendJson(res, 200, pubRes, req);
      } catch (err) {
        finishLiveJob(false, err.message);
        return sendJson(res, 500, { ok: false, error: err.message }, req);
      }
    }

    // === OTOMATİK SUNUCU, HARİTA & PLUGİN KEŞFİ (MCSManager İsimleri + Çoklu Sunucu) ===
    if (pathname === "/api/auto-discover/mc-servers" && req.method === "GET") {
      const skipNames = new Set([
        "node_modules", ".git", ".venv", "mc-runtime", "assets", "cache", "libraries",
        "versions", "logs", "crash-reports", "bundler", "proc", "sys", "dev", "run",
        "usr", "lib", "lib64", "bin", "sbin", "boot", "snap", "tmp",
      ]);

      // MCSManager gerçek sunucu isimlerini (nickname) InstanceConfig JSON'larından oku!
      const mcsmNamesByCwd = new Map();
      const mcsmNamesByUuid = new Map();
      if (process.platform === "linux") {
        for (const cfgDir of ["/opt/mcsmanager/daemon/data/InstanceConfig", "/opt/mcsmanager/data/InstanceConfig"]) {
          if (!fs.existsSync(cfgDir)) continue;
          try {
            for (const f of fs.readdirSync(cfgDir)) {
              if (!f.endsWith(".json")) continue;
              try {
                const j = JSON.parse(fs.readFileSync(path.join(cfgDir, f), "utf-8"));
                const nick = String(j.nickname || j.name || "").trim();
                const uuid = f.replace(/\.json$/i, "");
                if (nick) {
                  mcsmNamesByUuid.set(uuid, nick);
                  if (j.cwd) mcsmNamesByCwd.set(path.resolve(String(j.cwd)), nick);
                }
              } catch {}
            }
          } catch {}
        }
      }

      const runningCwds = new Set();
      if (process.platform === "linux" && fs.existsSync("/proc")) {
        try {
          for (const pid of fs.readdirSync("/proc")) {
            if (!/^\d+$/.test(pid)) continue;
            try {
              const cmd = fs.readFileSync(`/proc/${pid}/cmdline`, "utf-8").replace(/\0/g, " ");
              if (!/java/i.test(cmd)) continue;
              if (!/(paper|purpur|spigot|bukkit|fabric|forge|velocity|bungee|waterfall|minecraft|server\.jar|nogui)/i.test(cmd)) continue;
              const cwd = fs.readlinkSync(`/proc/${pid}/cwd`);
              if (cwd && !cwd.startsWith(path.join(ROOT_DIR, "vds-habitat"))) {
                runningCwds.add(path.resolve(cwd));
              }
            } catch {}
          }
        } catch {}
      }

      const candidateDirs = new Set([...runningCwds, ...mcsmNamesByCwd.keys()]);
      const roots =
        process.platform === "linux"
          ? [
              "/opt/mcsmanager/daemon/data/InstanceData",
              "/opt/mcsmanager",
              "/var/lib/pterodactyl/volumes",
              "/root",
              "/home",
              "/opt",
              "/srv",
              "/var/games",
              "/minecraft",
              path.join(ROOT_DIR, "test-server"),
            ]
          : [path.join(ROOT_DIR, "test-server"), "C:\\mc", "C:\\Minecraft"];

      let inspected = 0;
      const MAX_INSPECT = 800;
      const queue = [];
      for (const r of roots) {
        if (fs.existsSync(r)) queue.push({ dir: r, depth: 0 });
      }
      const visited = new Set();
      while (queue.length && inspected < MAX_INSPECT) {
        const { dir, depth } = queue.shift();
        const norm = path.resolve(dir);
        if (visited.has(norm)) continue;
        visited.add(norm);
        inspected += 1;

        let entries;
        try {
          entries = fs.readdirSync(norm, { withFileTypes: true });
        } catch {
          continue;
        }
        const names = new Set(entries.map((e) => e.name));
        const hasProps = names.has("server.properties");
        const hasPlugins = names.has("plugins");
        const hasLevel = names.has("level.dat");
        if (hasProps || hasPlugins) {
          candidateDirs.add(norm);
          continue;
        }
        if (hasLevel) {
          candidateDirs.add(path.dirname(norm));
          continue;
        }
        if (depth >= 4) continue;
        for (const ent of entries) {
          if (!ent.isDirectory()) continue;
          if (ent.name.startsWith(".") || skipNames.has(ent.name)) continue;
          queue.push({ dir: path.join(norm, ent.name), depth: depth + 1 });
        }
      }

      const servers = [];
      for (const sDirRaw of candidateDirs) {
        const sDir = path.resolve(sDirRaw);
        if (!fs.existsSync(sDir)) continue;
        let port = "";
        let motd = "";
        let levelName = "";
        const propsPath = path.join(sDir, "server.properties");
        if (fs.existsSync(propsPath)) {
          try {
            const raw = fs.readFileSync(propsPath, "utf-8");
            for (const ln of raw.split(/\r?\n/)) {
              const m = ln.match(/^\s*([a-zA-Z0-9._-]+)\s*=\s*(.*)$/);
              if (!m) continue;
              if (m[1] === "server-port") port = m[2].trim();
              if (m[1] === "motd") motd = m[2].trim().replace(/\\u00A7.|§./g, "").slice(0, 48);
              if (m[1] === "level-name") levelName = m[2].trim();
            }
          } catch {}
        }

        const pluginsDir = path.join(sDir, "plugins");
        let pluginJarCount = 0;
        let pluginTags = [];
        if (fs.existsSync(pluginsDir)) {
          try {
            const jars = fs.readdirSync(pluginsDir).filter((f) => f.toLowerCase().endsWith(".jar"));
            pluginJarCount = jars.length;
            pluginTags = jars
              .map((j) => j.replace(/\.jar$/i, "").replace(/[-_ ]v?\d[\d._a-zA-Z+-]*$/, "").trim())
              .filter(Boolean)
              .slice(0, 5);
          } catch {}
        }

        const worlds = [];
        try {
          for (const ent of fs.readdirSync(sDir, { withFileTypes: true })) {
            if (!ent.isDirectory()) continue;
            const wPath = path.join(sDir, ent.name);
            if (fs.existsSync(path.join(wPath, "level.dat"))) {
              let regionCount = 0;
              let sizeBytes = 0;
              const regDir = path.join(wPath, "region");
              if (fs.existsSync(regDir)) {
                try {
                  const mcas = fs.readdirSync(regDir).filter((f) => f.endsWith(".mca"));
                  regionCount = mcas.length;
                  for (const m of mcas.slice(0, 200)) {
                    try { sizeBytes += fs.statSync(path.join(regDir, m)).size; } catch {}
                  }
                } catch {}
              }
              const low = ent.name.toLowerCase();
              const isNetherOrEnd = low.endsWith("_nether") || low.endsWith("_the_end") || low === "dim-1" || low === "dim1";
              const dimension = low.endsWith("_nether") ? "Nether" : low.endsWith("_the_end") ? "End" : "Ana Dünya";
              worlds.push({
                name: ent.name,
                path: wPath,
                regionCount,
                sizeMB: Number((sizeBytes / (1024 * 1024)).toFixed(1)),
                dimension,
                isNetherOrEnd,
              });
            }
          }
          worlds.sort((a, b) => Number(a.isNetherOrEnd) - Number(b.isNetherOrEnd) || b.sizeMB - a.sizeMB || b.regionCount - a.regionCount);
        } catch {}

        if (!worlds.length && !pluginJarCount && !fs.existsSync(propsPath)) continue;
        const isStudio = sDir === path.resolve(path.join(ROOT_DIR, "test-server"));
        const baseName = path.basename(sDir);
        const mcsmNick = mcsmNamesByCwd.get(sDir) || mcsmNamesByUuid.get(baseName) || "";
        const label = isStudio
          ? "QLineMC Yerel Stüdyo"
          : (mcsmNick || motd || (baseName.length > 20 ? `Sunucu (${levelName || baseName.slice(0, 8)})` : baseName));

        servers.push({
          id: Buffer.from(sDir).toString("base64").slice(0, 20),
          name: label,
          mcsmNickname: mcsmNick,
          serverDir: sDir,
          running: runningCwds.has(sDir),
          isStudio,
          port,
          pluginsDir: fs.existsSync(pluginsDir) ? pluginsDir : "",
          pluginJarCount,
          pluginTags,
          worlds,
        });
      }

      servers.sort((a, b) => Number(b.running) - Number(a.running) || Number(a.isStudio) - Number(b.isStudio) || b.worlds.length - a.worlds.length || b.pluginJarCount - a.pluginJarCount);
      return sendJson(res, 200, { ok: true, count: servers.length, servers }, req);
    }

    // === SUNUCU PLUGİN OKUMA & ANLAMA API (PluginInspector) ===
    if (pathname === "/api/plugins/status" && req.method === "GET") {
      if (fs.existsSync(PLUGIN_INTEL_PATH)) {
        return sendJson(res, 200, JSON.parse(fs.readFileSync(PLUGIN_INTEL_PATH, "utf-8")), req);
      }
      try {
        const resScan = await runPython("plugin_inspector.py", [], CAMERA_DIR);
        return sendJson(res, 200, resScan, req);
      } catch (e) {
        return sendJson(res, 200, { ok: false, plugin_count: 0, plugins: [], insights: [], error: e.message }, req);
      }
    }

    if (pathname === "/api/plugins/scan" && req.method === "POST") {
      const body = await readBody(req);
      const targetDir = String(body.dir || path.join(ROOT_DIR, "test-server", "plugins")).trim();
      startLiveJob("plugin_scan", `Sunucu Plugin Analizi (${targetDir})`, "JAR & Config Okunuyor");
      try {
        const result = await runPython("plugin_inspector.py", ["--dir", targetDir], CAMERA_DIR);
        finishLiveJob(true, `${result.plugin_count} plugin, ${result.command_count} komut ve yapılandırma okundu.`);
        return sendJson(res, 200, result, req);
      } catch (err) {
        finishLiveJob(false, err.message);
        return sendJson(res, 400, { ok: false, error: err.message }, req);
      }
    }

    // API endpoints
    if (pathname === "/api/state" && req.method === "GET") {
      return sendJson(res, 200, { db: readDb(), system: getSystemInfo() }, req);
    }

    // === 15-KANAL E-POSTA & ALİAS MATRİSİ OLUŞTURUCU (Cloudflare / cPanel / Gmail +Alias) ===
    if (pathname === "/api/channels/generate-emails" && req.method === "POST") {
      const body = await readBody(req);
      const mode = body.mode === "gmail_plus" ? "gmail_plus" : "domain_alias";
      const granularity = body.granularity === "per_pillar" ? "per_pillar" : "per_channel";
      const domain = String(body.domain || "qlinemc.net")
        .trim()
        .toLowerCase()
        .replace(/^https?:\/\//, "")
        .replace(/^@/, "")
        .replace(/[^a-z0-9.-]/g, "") || "qlinemc.net";
      const baseEmail = String(body.baseEmail || "").trim().toLowerCase();
      const forwardTo = String(body.forwardTo || baseEmail || "").trim().toLowerCase();

      if (mode === "gmail_plus" && (!baseEmail || !baseEmail.includes("@"))) {
        return sendJson(res, 400, { error: "Gmail +Alias modu için geçerli bir ana e-posta adresi (örn: adiniz@gmail.com) girin." }, req);
      }

      const [gUser, gDom] = baseEmail.includes("@") ? baseEmail.split("@") : ["qlinemc", "gmail.com"];
      const platSlug = { TikTok: "tt", Instagram: "ig", YouTube: "yt" };
      const pillarSlug = { main: "resmi", trappvp: "trappvp", pvp: "pvp", stories: "hikaye", guides: "rehber" };

      const db = readDb();
      const generated = [];
      db.channels.forEach((ch, idx) => {
        const pSlug = pillarSlug[ch.pillarId] || ch.pillarId || `grup${idx + 1}`;
        const pl = platSlug[ch.platform] || "medya";
        let email = "";
        if (mode === "domain_alias") {
          email = granularity === "per_pillar" ? `${pSlug}@${domain}` : `${pSlug}.${pl}@${domain}`;
        } else {
          const tag = granularity === "per_pillar" ? `qline.${pSlug}` : `qline.${pSlug}.${pl}`;
          email = `${gUser}+${tag}@${gDom}`;
        }
        ch.ownerEmail = email;
        ch.credentialRef = ch.credentialRef || `Vault / QLineMC-${String(idx + 1).padStart(2, "0")}`;
        generated.push({
          id: ch.id,
          platform: ch.platform,
          handle: ch.handle,
          email,
          forwardTo: forwardTo || "(Ana gelen kutunuz)",
          credentialRef: ch.credentialRef,
        });
      });

      db.emailMatrixConfig = {
        mode,
        granularity,
        domain,
        forwardTo,
        updatedAt: new Date().toISOString(),
      };
      writeDb(db);
      return sendJson(res, 200, { ok: true, count: generated.length, mode, domain, forwardTo, generated }, req);
    }

    if (pathname === "/api/channels/export-mail-routing" && req.method === "GET") {
      const db = readDb();
      const fwd = db.emailMatrixConfig?.forwardTo || "ana-epostaniz@gmail.com";
      const header = ["Kanal_ID", "Platform", "Handle", "Olusturulan_Eposta", "Yonlendirme_Hedefi", "Kasa_Ref", "Durum"];
      const seen = new Set();
      const rows = [];
      for (const c of db.channels) {
        const em = c.ownerEmail || "";
        rows.push([c.id, c.platform, c.handle, em, fwd, c.credentialRef || "", seen.has(em) ? "Ortak Alias" : "Benzersiz"].map(csvEscape).join(","));
        if (em) seen.add(em);
      }
      const csv = "\uFEFF" + [header.map(csvEscape).join(","), ...rows].join("\n");
      res.writeHead(200, {
        "Content-Type": "text/csv; charset=utf-8",
        "Content-Disposition": 'attachment; filename="qlinemc-mail-routing.csv"',
      });
      return res.end(csv);
    }

    if (pathname === "/api/export-csv" && req.method === "GET") {
      const db = readDb();
      const header = [
        "ID",
        "Konsept",
        "Platform",
        "Kanal Adı",
        "Handle",
        "URL",
        "Durum",
        "E-Posta",
        "Kasa Referansı",
        "API Bağlı",
        "Paylaşım Takvimi",
        "Takipçi",
        "İzlenme",
        "Beğeni",
        "Video Sayısı",
        "Biyografi",
        "Notlar",
      ];
      const pillarMap = Object.fromEntries(db.pillars.map((p) => [p.id, p.name]));
      const rows = db.channels.map((c) =>
        [
          c.id,
          pillarMap[c.pillarId] || c.pillarId,
          c.platform,
          c.name,
          c.handle,
          c.url,
          c.status,
          c.ownerEmail,
          c.credentialRef,
          c.apiConnected ? "Evet" : "Hayır",
          c.postingSchedule,
          c.metrics?.followers || 0,
          c.metrics?.views || 0,
          c.metrics?.likes || 0,
          c.metrics?.videosPublished || 0,
          (c.bio || "").replace(/\n/g, " | "),
          c.notes || "",
        ]
          .map(csvEscape)
          .join(",")
      );
      const csv = "\uFEFF" + [header.map(csvEscape).join(","), ...rows].join("\n");
      res.writeHead(200, {
        "Content-Type": "text/csv; charset=utf-8",
        "Content-Disposition": 'attachment; filename="qlinemc-15-kanallar.csv"',
      });
      return res.end(csv);
    }

    if (pathname === "/api/channels" && req.method === "POST") {
      const body = await readBody(req);
      const db = readDb();
      const newCh = {
        id: `ch-${Date.now()}`,
        pillarId: body.pillarId || "main",
        platform: body.platform || "TikTok",
        name: body.name || "Yeni QLineMC Kanalı",
        handle: body.handle || "@qlinemc.yeni",
        url: body.url || "",
        status: body.status || "Kurulum Bekliyor",
        ownerEmail: body.ownerEmail || "",
        credentialRef: body.credentialRef || "",
        apiConnected: Boolean(body.apiConnected),
        bio: body.bio || "",
        postingSchedule: body.postingSchedule || "Her gün 19:00",
        hashtags: Array.isArray(body.hashtags) ? body.hashtags : ["#minecraft", "#qlinemc"],
        metrics: {
          followers: Number(body.metrics?.followers || 0),
          views: Number(body.metrics?.views || 0),
          likes: Number(body.metrics?.likes || 0),
          videosPublished: Number(body.metrics?.videosPublished || 0),
        },
        notes: body.notes || "",
      };
      db.channels.push(newCh);
      writeDb(db);
      return sendJson(res, 201, newCh);
    }

    const chMatch = pathname.match(/^\/api\/channels\/([^/]+)$/);
    if (chMatch) {
      const id = chMatch[1];
      const db = readDb();
      const idx = db.channels.findIndex((c) => c.id === id);
      if (idx === -1) return sendJson(res, 404, { error: "Kanal bulunamadı" });

      if (req.method === "PUT") {
        const body = await readBody(req);
        const cur = db.channels[idx];
        db.channels[idx] = {
          ...cur,
          ...body,
          id: cur.id,
          metrics: {
            followers: Number(body.metrics?.followers ?? cur.metrics?.followers ?? 0),
            views: Number(body.metrics?.views ?? cur.metrics?.views ?? 0),
            likes: Number(body.metrics?.likes ?? cur.metrics?.likes ?? 0),
            videosPublished: Number(body.metrics?.videosPublished ?? cur.metrics?.videosPublished ?? 0),
          },
        };
        writeDb(db);
        return sendJson(res, 200, db.channels[idx]);
      }

      if (req.method === "DELETE") {
        db.channels.splice(idx, 1);
        writeDb(db);
        return sendJson(res, 200, { ok: true });
      }
    }

    if (pathname === "/api/videos" && req.method === "POST") {
      const body = await readBody(req);
      const db = readDb();
      const vid = {
        id: `vid-${Date.now()}`,
        title: body.title || "Yeni QLineMC Videosu",
        pillarId: body.pillarId || "skyblock",
        format: body.format || "skit",
        gameMode: body.gameMode || "Skyblock",
        status: body.status || "Senaryo Hazır",
        targetChannels: Array.isArray(body.targetChannels) ? body.targetChannels : [],
        hook: body.hook || "",
        scriptText: body.scriptText || "",
        caption: body.caption || "",
        hashtags: Array.isArray(body.hashtags) ? body.hashtags : ["#minecraft", "#qlinemc"],
        badgeTop: body.badgeTop || "PLAY.QLINEMC.NET",
        badgeSub: body.badgeSub || "QLINEMC SKYBLOCK",
        canlandirma: Boolean(body.canlandirma),
        videoPrompt: body.videoPrompt || "",
        outputFile: body.outputFile || "",
        scheduledFor: body.scheduledFor || "",
        createdAt: new Date().toISOString(),
      };
      db.videos.unshift(vid);
      writeDb(db);
      return sendJson(res, 201, vid);
    }

    const vidMatch = pathname.match(/^\/api\/videos\/([^/]+)$/);
    if (vidMatch) {
      const id = vidMatch[1];
      const db = readDb();
      const idx = db.videos.findIndex((v) => v.id === id);
      if (idx === -1) return sendJson(res, 404, { error: "Video bulunamadı" });

      if (req.method === "PUT") {
        const body = await readBody(req);
        db.videos[idx] = { ...db.videos[idx], ...body, id };
        writeDb(db);
        return sendJson(res, 200, db.videos[idx]);
      }

      if (req.method === "DELETE") {
        db.videos.splice(idx, 1);
        writeDb(db);
        return sendJson(res, 200, { ok: true });
      }
    }

    if (pathname === "/api/generate-script" && req.method === "POST") {
      const body = await readBody(req);
      const args = [
        "--topic",
        String(body.topic || "QLineMC Skyblock sürpriz etkinlik"),
        "--format",
        String(body.format || "skit"),
        "--mode",
        String(body.gameMode || "Skyblock"),
        "--platform",
        String(body.platform || "TikTok"),
      ];
      if (body.offline) args.push("--offline");
      const result = await runPython("script_generator.py", args);
      return sendJson(res, 200, result);
    }

    if (pathname === "/api/render-video" && req.method === "POST") {
      const body = await readBody(req);
      if (!body.scriptText || !String(body.scriptText).trim()) {
        return sendJson(res, 400, { error: "Senaryo metni (scriptText) boş olamaz." });
      }
      const slug = String(body.title || "qlinemc_pro")
        .toLowerCase()
        .replace(/[^a-z0-9]+/g, "_")
        .replace(/^_|_$/g, "")
        .slice(0, 32);
      const fileName = `${slug || "qlinemc"}_${Date.now()}.mp4`;
      const outPath = path.join(OUTPUTS_DIR, fileName);
      const renderMode = String(body.renderMode || "omni_pro");

      let result;
      if (renderMode === "cinematic_pro") {
        const scDir = path.join(ROOT_DIR, "assets", "scenes", "trappvp_tuzak");
        const fallbackDir = path.join(ROOT_DIR, "assets", "scenes", "skyblock_yumurta");
        const useDir = fs.existsSync(scDir) ? scDir : fallbackDir;
        const scenes = fs
          .readdirSync(useDir)
          .filter((f) => /\.(jpg|jpeg|png)$/i.test(f))
          .sort()
          .map((f) => path.join(useDir, f));
        const args = [
          "--script",
          String(body.scriptText),
          "--scenes",
          ...scenes,
          "--output",
          outPath,
          "--badge-sub",
          String(body.badgeSub || "QLINEMC TRAPPVP"),
          "--server-ip",
          String(body.badgeTop || "play.qlinemc.net").toLowerCase(),
          "--voice",
          String(body.voice || "komedi_skec"),
        ];
        if (body.hookHeader) args.push("--hook-header", String(body.hookHeader));
        if (body.canlandirma) args.push("--canlandirma");
        result = await runPython("cinematic_scenes.py", args);
      } else if (renderMode === "omni_pro" || renderMode === "gameplay_pro") {
        const args = [
          "--script",
          String(body.scriptText),
          "--output",
          outPath,
          "--source",
          renderMode === "gameplay_pro" ? "gameplay" : "omni_pro",
          "--game-mode",
          String(body.gameMode || "Skyblock"),
          "--badge-sub",
          String(body.badgeSub || "QLINEMC SKYBLOCK"),
          "--server-ip",
          String(body.badgeTop || "play.qlinemc.net").toLowerCase(),
          "--voice",
          String(body.voice || "enerjik_erkek"),
          "--resolution",
          String(body.resolution || "720p"),
        ];
        if (body.hookHeader) args.push("--hook-header", String(body.hookHeader));
        if (body.canlandirma) args.push("--canlandirma");
        if (body.gameplayClip) args.push("--gameplay-clip", path.join(GAMEPLAY_DIR, path.basename(body.gameplayClip)));
        result = await runPython("pro_studio.py", args);
      } else {
        const args = [
          "--script",
          String(body.scriptText),
          "--output",
          outPath,
          "--mode",
          renderMode,
          "--game-mode",
          String(body.gameMode || "Skyblock"),
          "--badge-top",
          String(body.badgeTop || "PLAY.QLINEMC.NET"),
          "--badge-sub",
          String(body.badgeSub || "QLINEMC SKYBLOCK"),
          "--voice",
          body.voice === "samimi_kadin" ? "female" : "male",
          "--rate",
          String(body.rate || "+10%"),
        ];
        if (body.hookHeader) args.push("--hook-header", String(body.hookHeader));
        if (body.canlandirma) args.push("--canlandirma");
        if (body.gameplayClip) args.push("--gameplay-clip", path.join(GAMEPLAY_DIR, path.basename(body.gameplayClip)));
        if (body.videoPrompt) args.push("--ai-prompt", String(body.videoPrompt));
        result = await runPython("video_composer.py", args);
      }

      if (body.videoId) {
        const db = readDb();
        const v = db.videos.find((item) => item.id === body.videoId);
        if (v) {
          v.outputFile = `/outputs/${encodeURIComponent(fileName)}`;
          v.status = "Render Hazır";
          writeDb(db);
        }
      }
      const stVidUrl = autopilotNotify.makeSignedVideoUrl(fileName);
      autopilotNotify.pushNotification(
        "success",
        `🎬 Stüdyo Videosu Hazır: ${body.title || fileName}`,
        `9:16 MP4 render tamamlandı (${result?.duration || "?"} sn).`,
        [
          { name: "🎥 Video İzle / İndir URL", value: `[Videoyu Aç (${fileName})](${stVidUrl})\n${stVidUrl}`, inline: false },
          { name: "🖥️ Panel", value: autopilotNotify.getPanelBaseUrl(), inline: true },
        ],
        stVidUrl
      ).catch(() => {});

      return sendJson(res, 200, {
        ...result,
        fileName,
        videoUrl: `/outputs/${encodeURIComponent(fileName)}`,
      });
    }

    // === YAŞAM ALANI (VDS CORE), QLINESOFT SHADER & KOD KİLİTLİ LAUNCHER API ===
    if (pathname === "/api/habitat/status" && req.method === "GET") {
      const fresh = parsed.searchParams.get("fresh") === "1";
      let launcher = fresh ? null : getCached("habitat:launcher");
      if (!launcher) {
        try {
          launcher = await runPython("qline_launcher.py", ["--action", "status"], LAUNCHER_DIR);
          setCached("habitat:launcher", launcher, 45000);
        } catch (e) {
          launcher = { ok: false, error: e.message };
        }
      }
      const totalMem = os.totalmem();
      const freeMem = os.freemem();
      return sendJson(
        res,
        200,
        {
          os: `${os.type()} ${os.release()} (${os.arch()})`,
          hostname: os.hostname(),
          cpus: os.cpus().length,
          ramTotalGB: Number((totalMem / 1024 ** 3).toFixed(1)),
          ramUsedGB: Number(((totalMem - freeMem) / 1024 ** 3).toFixed(1)),
          ramPct: Math.round(((totalMem - freeMem) / totalMem) * 100),
          uptimeMin: Math.round(os.uptime() / 60),
          vdsScriptPath: path.join(HABITAT_DIR, "setup-vds-windows-server.ps1"),
          optimization: {
            gzipEnabled: true,
            etagEnabled: true,
            atomicJson: true,
            cacheHits: cacheStats.hits,
            cacheMisses: cacheStats.misses,
          },
          launcher,
        },
        req
      );
    }

    if (pathname === "/api/habitat/optimize" && req.method === "POST") {
      invalidateCache();
      const gov = await runPython("adaptive_governor.py", ["--apply", "--prune-raw"], HABITAT_DIR);
      return sendJson(res, 200, { ok: true, governor: gov, cacheStats }, req);
    }

    if (pathname === "/api/habitat/set-shader" && req.method === "POST") {
      const body = await readBody(req);
      const secPath = path.join(LAUNCHER_DIR, ".launcher_secret");
      const token = fs.existsSync(secPath) ? fs.readFileSync(secPath, "utf-8").trim() : "";
      const result = await runPython(
        "qline_launcher.py",
        ["--action", "set-shader", "--token", token, "--shader", String(body.shader || "")],
        LAUNCHER_DIR
      );
      invalidateCache("habitat:");
      return sendJson(res, 200, result, req);
    }

    if (pathname === "/api/habitat/shader" && req.method === "POST") {
      const body = await readBody(req);
      const secPath = path.join(LAUNCHER_DIR, ".launcher_secret");
      const token = fs.existsSync(secPath) ? fs.readFileSync(secPath, "utf-8").trim() : "";
      const args = [
        "--action", "tune-shader",
        "--token", token,
        "--warmth", String(body.warmth ?? 1.04),
        "--bloom", String(body.bloom ?? 0.22),
        "--saturation", String(body.saturation ?? 1.16),
        "--vignette", String(body.vignette ?? 0.24),
      ];
      const result = await runPython("qline_launcher.py", args, LAUNCHER_DIR);
      invalidateCache("habitat:");
      return sendJson(res, 200, result, req);
    }

    if (pathname === "/api/autopilot" && req.method === "GET") {
      const ap = path.join(ROOT_DIR, "data", "autopilot.json");
      const raw = fs.existsSync(ap) ? JSON.parse(fs.readFileSync(ap, "utf-8")) : { enabled: false, notifications: [] };
      const apis = readSocialApis();
      const hours = raw.scheduleHours || [12, 17, 21];
      return sendJson(
        res,
        200,
        {
          autoPublish: true,
          lowResourceMode: true,
          productionMode: "auto_smart",
          ...raw,
          discordWebhookUrl: apis.discord?.webhookUrl || raw.discordWebhookUrl || "",
          discordChannelId: apis.discord?.channelId || "",
          discordBotTokenMasked: maskSecret(apis.discord?.botToken || ""),
          discordBotConfigured: Boolean(apis.discord?.botToken && apis.discord?.channelId),
          timer: computeNextTimerSlot(hours),
          panelRssMB: Math.round(process.memoryUsage().rss / (1024 * 1024)),
        },
        req
      );
    }

    if (pathname === "/api/autopilot/config" && req.method === "POST") {
      const body = await readBody(req);
      const ap = path.join(ROOT_DIR, "data", "autopilot.json");
      const cur = fs.existsSync(ap) ? JSON.parse(fs.readFileSync(ap, "utf-8")) : { notifications: [] };
      const hours = String(body.scheduleHours ?? (cur.scheduleHours || [12, 17, 21]).join(","))
        .split(",")
        .map((s) => Number(s.trim()))
        .filter((n) => Number.isInteger(n) && n >= 0 && n <= 23);
      const validModes = new Set(["low_cpu_cinematic", "auto_smart", "real_mc_capture"]);
      const next = {
        ...cur,
        enabled: body.enabled !== undefined ? Boolean(body.enabled) : Boolean(cur.enabled),
        autoPublish: body.autoPublish !== undefined ? Boolean(body.autoPublish) : (cur.autoPublish !== false),
        lowResourceMode: body.lowResourceMode !== undefined ? Boolean(body.lowResourceMode) : true,
        productionMode: validModes.has(body.productionMode) ? body.productionMode : (cur.productionMode || "auto_smart"),
        scheduleHours: hours.length ? hours : [12, 17, 21],
      };
      // Gizli Discord Bot Token + Kanal ID + Webhook'u güvenli (gitignored, chmod 600) social_apis.json kasasına kaydet!
      if (body.discordWebhookUrl !== undefined || body.discordBotToken !== undefined || body.discordChannelId !== undefined) {
        const curApi = readSocialApis();
        const incomingBot = String(body.discordBotToken ?? "").trim();
        curApi.discord = {
          ...(curApi.discord || {}),
          botToken: incomingBot && !incomingBot.includes("••••") ? incomingBot : (curApi.discord?.botToken || ""),
          channelId: body.discordChannelId !== undefined ? String(body.discordChannelId).replace(/\D/g, "") : (curApi.discord?.channelId || ""),
          webhookUrl: body.discordWebhookUrl !== undefined ? String(body.discordWebhookUrl).trim() : (curApi.discord?.webhookUrl || ""),
        };
        writeJsonAtomic(SOCIAL_APIS_PATH, curApi);
        if (process.platform !== "win32") {
          try { fs.chmodSync(SOCIAL_APIS_PATH, 0o600); } catch {}
        }
      }
      writeJsonAtomic(ap, next);
      pushOpLog(
        next.enabled
          ? `🟢 OTONOM SİSTEM AÇILDI! Saatler: ${next.scheduleHours.join(", ")} TR • Mod: ${next.productionMode} • Oto-Paylaşım: ${next.autoPublish ? "AÇIK" : "KAPALI"}`
          : "⏸️ Otonom Sistem durduruldu (bekleme modunda).",
        next.enabled ? "success" : "warn",
        "Otopilot"
      );
      return sendJson(res, 200, { ok: true, autopilot: { ...next, timer: computeNextTimerSlot(next.scheduleHours) } }, req);
    }

    if (pathname === "/api/autopilot/test-notify" && req.method === "POST") {
      const daemon = path.join(HABITAT_DIR, "autopilot_daemon.js");
      const out = await new Promise((resolve, reject) => {
        const p = spawn("node", [daemon, "--notify-test"], { cwd: ROOT_DIR });
        let s = "", e = "";
        p.stdout.on("data", (d) => (s += d.toString("utf-8")));
        p.stderr.on("data", (d) => (e += d.toString("utf-8")));
        p.on("close", (code) => (code === 0 ? resolve(JSON.parse(s.trim())) : reject(new Error(e || s))));
      });
      return sendJson(res, 200, out);
    }

    if (pathname === "/api/autopilot/run-now" && req.method === "POST") {
      const daemon = path.join(HABITAT_DIR, "autopilot_daemon.js");
      spawn("node", [daemon, "--run-now"], { cwd: ROOT_DIR, detached: true, stdio: "ignore" }).unref();
      return sendJson(res, 200, { ok: true, message: "Otopilot çekim döngüsü arka planda başlatıldı!" });
    }

    if (pathname === "/api/habitat/balance" && req.method === "POST") {
      const result = await runPython("adaptive_governor.py", ["--apply"], HABITAT_DIR);
      return sendJson(res, 200, result);
    }

    if (pathname === "/api/habitat/build-arena" && req.method === "POST") {
      const result = await runPython("build_trappvp_arena.py", [], CAMERA_DIR);
      return sendJson(res, 200, result);
    }

    if (pathname === "/api/habitat/launcher" && req.method === "POST") {
      const body = await readBody(req);
      const secPath = path.join(LAUNCHER_DIR, ".launcher_secret");
      const token = fs.existsSync(secPath) ? fs.readFileSync(secPath, "utf-8").trim() : "";
      const action = body.action === "stop" ? "stop" : "launch";
      const args = ["--action", action, "--token", token];
      if (action === "launch") {
        args.push("--server", String(body.server || "127.0.0.1:25565"));
        args.push("--profile", String(body.profile || "QLineCam"));
        if (body.softwareGl) args.push("--software-gl");
        startLiveJob("mc_launch", `Bağımsız Minecraft Kamera Başlatılıyor (${body.server || "127.0.0.1:25565"})`, "QLineBotLauncher v2.0");
      } else {
        pushOpLog("■ QLineBotLauncher kapatılıyor...", "info", "MC Launcher");
      }
      const result = await runPython("qline_launcher.py", args, LAUNCHER_DIR);
      invalidateCache("habitat:");
      if (action === "launch") {
        finishLiveJob(Boolean(result.ok), result.ok ? `Minecraft açıldı (PID ${result.pid}, Shader: ${result.shader})` : (result.error || "Başlatılamadı"));
      } else {
        pushOpLog("✓ QLineBotLauncher temizce durduruldu.", "success", "MC Launcher");
      }
      return sendJson(res, 200, result, req);
    }

    // === CANLI GÖZ, RCON KAMERA & AI YÖNETMEN API ===
    if (pathname === "/api/eye/status" && req.method === "GET") {
      const fresh = parsed.searchParams.get("fresh") === "1";
      let winInfo = fresh ? null : getCached("eye:windows");
      if (!winInfo) {
        winInfo = { windows: [], selected: "" };
        try {
          winInfo = await runPython("mc_capture.py", ["--action", "windows"], CAMERA_DIR);
          setCached("eye:windows", winInfo, 30000);
        } catch {}
      }
      const rawClips = fs
        .readdirSync(RAW_DIR)
        .filter((f) => /\.(mp4|mov|mkv)$/i.test(f))
        .map((f) => {
          const st = fs.statSync(path.join(RAW_DIR, f));
          return {
            name: f,
            url: `/raw/${encodeURIComponent(f)}`,
            sizeMB: Number((st.size / (1024 * 1024)).toFixed(2)),
            updatedAt: st.mtime.toISOString(),
          };
        })
        .sort((a, b) => b.updatedAt.localeCompare(a.updatedAt));
      const snaps = fs
        .readdirSync(SNAP_DIR)
        .filter((f) => /\.(png|jpg)$/i.test(f))
        .map((f) => ({ name: f, url: `/snapshots/${encodeURIComponent(f)}`, mtime: fs.statSync(path.join(SNAP_DIR, f)).mtimeMs }))
        .sort((a, b) => b.mtime - a.mtime);
      return sendJson(res, 200, {
        config: readCamConfig(),
        windows: winInfo.windows || [],
        selectedWindow: winInfo.selected || "",
        rawClips,
        latestSnapshot: snaps[0] || null,
      });
    }

    if (pathname === "/api/eye/config" && req.method === "POST") {
      const body = await readBody(req);
      const cfg = {
        ...readCamConfig(),
        host: String(body.host || "127.0.0.1").trim(),
        port: Number(body.port || 25575),
        password: String(body.password ?? ""),
        cameraAccount: String(body.cameraAccount || "QLineCam").trim(),
        defaultMode: String(body.defaultMode || "TrapPvP"),
      };
      fs.writeFileSync(CAM_CFG_PATH, JSON.stringify(cfg, null, 2), "utf-8");
      return sendJson(res, 200, { ok: true, config: cfg });
    }

    if (pathname === "/api/eye/rcon" && req.method === "POST") {
      const body = await readBody(req);
      const args = ["--action", String(body.action || "test")];
      if (body.host) args.push("--host", String(body.host));
      if (body.port) args.push("--port", String(body.port));
      if (body.password) args.push("--password", String(body.password));
      if (body.cam) args.push("--cam", String(body.cam));
      if (body.target) args.push("--target", String(body.target));
      if (body.command) args.push("--command", String(body.command));
      if (body.x !== undefined) args.push("--x", String(body.x), "--y", String(body.y ?? 80), "--z", String(body.z ?? 0));
      if (body.duration) args.push("--duration", String(body.duration));
      const result = await runPython("rcon_director.py", args, CAMERA_DIR);
      return sendJson(res, 200, result);
    }

    if (pathname === "/api/eye/snapshot" && req.method === "POST") {
      const body = await readBody(req);
      const args = ["--action", "snapshot"];
      if (body.title) args.push("--title", String(body.title));
      if (body.analyze !== false) args.push("--analyze");
      const result = await runPython("mc_capture.py", args, CAMERA_DIR);
      const name = path.basename(result.snapshot_path || "");
      return sendJson(res, 200, { ...result, snapshotUrl: name ? `/snapshots/${encodeURIComponent(name)}` : "" });
    }

    if (pathname === "/api/eye/record" && req.method === "POST") {
      const body = await readBody(req);
      const args = [
        "--action", "record",
        "--duration", String(Math.max(5, Math.min(120, Number(body.duration || 15)))),
        "--fps", String(Number(body.fps || 30)),
      ];
      if (body.title) args.push("--title", String(body.title));
      const rec = await runPython("mc_capture.py", args, CAMERA_DIR);

      if (body.autoDirect !== false && rec.raw_path) {
        const outName = `qlinemc_directed_${Date.now()}.mp4`;
        const outPath = path.join(OUTPUTS_DIR, outName);
        const dirRes = await runPython("ai_director.py", [
          "--input", rec.raw_path,
          "--output", outPath,
          "--game-mode", String(body.gameMode || "TrapPvP"),
          "--voice", String(body.voice || "enerjik_erkek"),
          "--hint", String(body.hint || ""),
        ]);
        const db = readDb();
        const plan = dirRes.plan || {};
        db.videos.unshift({
          id: `vid-${Date.now()}`,
          title: plan.title || `QLineMC ${body.gameMode || "TrapPvP"} Canlı Kayıt`,
          pillarId: "trappvp",
          format: "skit",
          gameMode: String(body.gameMode || "TrapPvP"),
          status: "Render Hazır",
          targetChannels: ["ch-trap-tt", "ch-trap-ig", "ch-trap-yt"],
          hook: plan.hook || "",
          scriptText: (plan.cuts || []).map((c) => c.narration_tr).join(" "),
          caption: plan.caption_tiktok || "",
          captionInstagram: plan.caption_instagram || "",
          hashtags: plan.hashtags || ["#minecraft", "#trappvp", "#qlinemc"],
          badgeTop: "PLAY.QLINEMC.NET",
          badgeSub: plan.badge_sub || "QLINEMC TRAPPVP",
          canlandirma: Boolean(plan.canlandirma),
          outputFile: `/outputs/${encodeURIComponent(outName)}`,
          createdAt: new Date().toISOString(),
        });
        writeDb(db);
        return sendJson(res, 200, { recording: rec, directed: { ...dirRes, videoUrl: `/outputs/${encodeURIComponent(outName)}`, fileName: outName } });
      }
      return sendJson(res, 200, { recording: rec });
    }

    if (pathname === "/api/eye/terrain" && req.method === "GET") {
      const tp = path.join(ROOT_DIR, "data", "terrain_profiles.json");
      if (!fs.existsSync(tp)) return sendJson(res, 200, { zones: {}, active_zone: null });
      return sendJson(res, 200, JSON.parse(fs.readFileSync(tp, "utf-8")));
    }

    if (pathname === "/api/map-adapter/summary" && req.method === "GET") {
      const fresh = parsed.searchParams.get("fresh") === "1";
      let result = fresh ? null : getCached("map:summary");
      if (!result) {
        result = await runPython("map_adapter.py", ["--action", "summary"], CAMERA_DIR);
        setCached("map:summary", result, 60000);
      }
      return sendJson(res, 200, result, req);
    }

    if (pathname === "/api/map-adapter/scan" && req.method === "POST") {
      const body = await readBody(req);
      const cfg = readCamConfig();
      const host = String(body.host || cfg.host || "127.0.0.1").trim();
      const port = String(Number(body.port || 25565));
      const zone = String(body.zone || "custom_map").trim().replace(/[^a-zA-Z0-9_-]/g, "_");
      const radius = String(Math.max(12, Math.min(34, Number(body.radius || 24))));
      startLiveJob("map_scan", `3D Harita Tarama (${host}:${port} / ${zone})`, "QLineScout Bağlanıyor");
      try {
        const result = await runPython(
          "map_adapter.py",
          ["--action", "scan", "--host", host, "--port", port, "--zone", zone, "--radius", radius],
          CAMERA_DIR
        );
        invalidateCache("map:");
        finishLiveJob(true, `Harita algılandı: ${result.profile?.terrain_class || zone} (${result.profile?.stats?.clear_camera_angles || 0} kamera açısı)`);
        return sendJson(res, 200, result, req);
      } catch (err) {
        finishLiveJob(false, err.message);
        return sendJson(res, 500, { ok: false, error: err.message }, req);
      }
    }

    if (pathname === "/api/map-adapter/scan-all-studio" && req.method === "POST") {
      const cfg = readCamConfig();
      const host = String(cfg.host || "127.0.0.1").trim();
      const result = await runPython(
        "map_adapter.py",
        ["--action", "scan-all-studio", "--host", host, "--port", "25565"],
        CAMERA_DIR
      );
      invalidateCache("map:");
      return sendJson(res, 200, result, req);
    }

    if (pathname === "/api/map-adapter/set-active" && req.method === "POST") {
      const body = await readBody(req);
      const tp = path.join(ROOT_DIR, "data", "terrain_profiles.json");
      if (!fs.existsSync(tp)) return sendJson(res, 404, { error: "Henüz harita profili yok." }, req);
      const store = JSON.parse(fs.readFileSync(tp, "utf-8"));
      const zone = String(body.zone || "");
      if (!store.zones?.[zone]) return sendJson(res, 404, { error: "Bölge bulunamadı." }, req);
      store.active_zone = zone;
      writeJsonAtomic(tp, store);
      invalidateCache("map:");
      return sendJson(res, 200, { ok: true, active_zone: zone }, req);
    }

    if (pathname === "/api/eye/scan-terrain" && req.method === "POST") {
      const body = await readBody(req);
      const cfg = readCamConfig();
      const zone = String(body.zone || "winter_citadel");
      const mapperPath = path.join(CAMERA_DIR, "actor_bots", "terrain_mapper.js");
      const result = await new Promise((resolve, reject) => {
        const proc = spawn("node", [mapperPath, "--host", cfg.host || "127.0.0.1", "--port", "25565", "--zone", zone], {
          cwd: ROOT_DIR,
        });
        let out = "", err = "";
        proc.stdout.on("data", (d) => (out += d.toString("utf-8")));
        proc.stderr.on("data", (d) => (err += d.toString("utf-8")));
        proc.on("close", (code) => {
          if (code !== 0) return reject(new Error(err || out || `Exit ${code}`));
          try { resolve(JSON.parse(out.trim())); } catch { resolve({ ok: true, raw: out }); }
        });
      });
      return sendJson(res, 200, result);
    }

    if (pathname === "/api/map-adapter/import-map" && req.method === "POST") {
      const body = await readBody(req);
      const source = String(body.source || "").trim();
      const zone = String(body.zone || "qlinemc_real_map").trim().replace(/[^a-zA-Z0-9_-]/g, "_");
      if (!source) return sendJson(res, 400, { error: "Harita .zip veya klasör yolu (source) zorunludur." }, req);
      startLiveJob("map_import", `Gerçek Sunucu Haritası İçe Aktarılıyor (${zone})`, "Harita Kopyalanıyor");
      try {
        const args = ["--source", source, "--zone", zone];
        if (body.scan) args.push("--scan");
        const result = await runPython("import_server_map.py", args, CAMERA_DIR);
        invalidateCache("map:");
        finishLiveJob(true, `Harita aktarıldı (${result.region_files || 0} region, zone: ${zone})`);
        return sendJson(res, 200, result, req);
      } catch (err) {
        finishLiveJob(false, err.message);
        return sendJson(res, 400, { ok: false, error: err.message }, req);
      }
    }

    if (pathname === "/api/eye/autonomous" && req.method === "POST") {
      const body = await readBody(req);
      const args = [
        "--duration", String(Math.max(10, Math.min(60, Number(body.duration || 18)))),
      ];
      if (body.launchPrism) args.push("--launch-prism");
      if (body.actorsOnly) args.push("--actors-only");
      if (body.autoEdit !== false) args.push("--auto-edit");
      const result = await runPython("autonomous_shoot.py", args, CAMERA_DIR);
      return sendJson(res, 200, result, req);
    }

    if (pathname === "/api/eye/direct" && req.method === "POST") {
      const body = await readBody(req);
      const safeRaw = path.basename(String(body.rawFile || ""));
      const rawPath = path.join(RAW_DIR, safeRaw);
      if (!safeRaw || !fs.existsSync(rawPath)) {
        return sendJson(res, 404, { error: "Ham klip bulunamadı." });
      }
      const outName = `qlinemc_directed_${Date.now()}.mp4`;
      const outPath = path.join(OUTPUTS_DIR, outName);
      const dirRes = await runPython("ai_director.py", [
        "--input", rawPath,
        "--output", outPath,
        "--game-mode", String(body.gameMode || "TrapPvP"),
        "--voice", String(body.voice || "enerjik_erkek"),
        "--hint", String(body.hint || ""),
      ]);
      const db = readDb();
      const plan = dirRes.plan || {};
      db.videos.unshift({
        id: `vid-${Date.now()}`,
        title: plan.title || safeRaw,
        pillarId: "trappvp",
        format: "skit",
        gameMode: String(body.gameMode || "TrapPvP"),
        status: "Render Hazır",
        targetChannels: ["ch-trap-tt", "ch-trap-ig", "ch-trap-yt"],
        hook: plan.hook || "",
        scriptText: (plan.cuts || []).map((c) => c.narration_tr).join(" "),
        caption: plan.caption_tiktok || "",
        captionInstagram: plan.caption_instagram || "",
        hashtags: plan.hashtags || ["#minecraft", "#trappvp", "#qlinemc"],
        badgeTop: "PLAY.QLINEMC.NET",
        badgeSub: plan.badge_sub || "QLINEMC TRAPPVP",
        canlandirma: Boolean(plan.canlandirma),
        outputFile: `/outputs/${encodeURIComponent(outName)}`,
        createdAt: new Date().toISOString(),
      });
      writeDb(db);
      return sendJson(res, 200, { ...dirRes, fileName: outName, videoUrl: `/outputs/${encodeURIComponent(outName)}` });
    }

    // Üretilen MP4 çıktıları, ham klipler ve ekran görüntüleri
    if (pathname.startsWith("/outputs/")) {
      const safeName = path.basename(pathname.slice("/outputs/".length));
      return serveVideoWithRange(req, res, path.join(OUTPUTS_DIR, safeName));
    }
    if (pathname.startsWith("/raw/")) {
      const safeName = path.basename(pathname.slice("/raw/".length));
      return serveVideoWithRange(req, res, path.join(RAW_DIR, safeName));
    }
    if (pathname.startsWith("/snapshots/")) {
      const safeName = path.basename(pathname.slice("/snapshots/".length));
      const snapPath = path.join(SNAP_DIR, safeName);
      if (!fs.existsSync(snapPath)) {
        res.writeHead(404);
        return res.end("Not found");
      }
      res.writeHead(200, { "Content-Type": safeName.endsWith(".jpg") ? "image/jpeg" : "image/png" });
      return fs.createReadStream(snapPath).pipe(res);
    }

    // Statik ön yüz dosyaları (ETag + 304 Not Modified + Gzip sıkıştırma)
    const relPath = pathname === "/" ? "index.html" : pathname.replace(/^\/+/, "");
    const filePath = path.resolve(PUBLIC_DIR, relPath);
    if (!filePath.startsWith(PUBLIC_DIR) || !fs.existsSync(filePath) || fs.statSync(filePath).isDirectory()) {
      res.writeHead(404, { "Content-Type": "text/plain; charset=utf-8" });
      return res.end("404 Not Found");
    }
    const stat = fs.statSync(filePath);
    const ext = path.extname(filePath).toLowerCase();
    const etag = `W/"${stat.size}-${Math.floor(stat.mtimeMs)}"`;
    const isMedia = ext === ".png" || ext === ".jpg" || ext === ".svg";
    const cacheCtrl = isMedia ? "public, max-age=86400" : "no-cache";
    if (req.headers["if-none-match"] === etag) {
      res.writeHead(304, { ETag: etag, "Cache-Control": cacheCtrl });
      return res.end();
    }
    const compressible = ext === ".html" || ext === ".css" || ext === ".js" || ext === ".json" || ext === ".svg";
    const acceptEnc = String(req.headers["accept-encoding"] || "");
    if (compressible && stat.size > 1024 && acceptEnc.includes("gzip")) {
      const gz = zlib.gzipSync(fs.readFileSync(filePath), { level: 6 });
      res.writeHead(200, {
        "Content-Type": MIME[ext] || "application/octet-stream",
        "Content-Encoding": "gzip",
        "Vary": "Accept-Encoding",
        "ETag": etag,
        "Cache-Control": cacheCtrl,
        "Content-Length": gz.length,
      });
      return res.end(gz);
    }
    res.writeHead(200, {
      "Content-Type": MIME[ext] || "application/octet-stream",
      "ETag": etag,
      "Cache-Control": cacheCtrl,
      "Content-Length": stat.size,
    });
    fs.createReadStream(filePath).pipe(res);
  } catch (err) {
    sendJson(res, 500, { error: err.message || "Sunucu hatası" });
  }
});

server.listen(PORT, HOST, () => {
  console.log(`QLineMC Sosyal Medya Yönetim Paneli hazır: http://${HOST === "0.0.0.0" ? "localhost" : HOST}:${PORT}`);
});
