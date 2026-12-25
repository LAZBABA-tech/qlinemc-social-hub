#!/usr/bin/env node
/**
 * QLineMC 15 Kanal Sosyal Medya & AI Video Yönetim Paneli Sunucusu
 * Sıfır harici npm bağımlılığı — doğrudan Node.js ile çalışır.
 * Varsayılan adres: http://localhost:3845
 */

const http = require("http");
const fs = require("fs");
const path = require("path");
const { spawn } = require("child_process");

const PORT = Number(process.env.PORT || 3845);
const HOST = process.env.HOST || (process.env.VDS_PUBLIC === "1" ? "0.0.0.0" : "127.0.0.1");
const PY_BIN = process.env.PYTHON_BIN || (process.platform === "win32" ? "python" : "python3");
const ROOT_DIR = path.resolve(__dirname, "..");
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

function writeDb(data) {
  fs.writeFileSync(DB_PATH, JSON.stringify(data, null, 2), "utf-8");
}

function sendJson(res, status, obj) {
  const body = JSON.stringify(obj, null, 2);
  res.writeHead(status, {
    "Content-Type": "application/json; charset=utf-8",
    "Cache-Control": "no-store",
  });
  res.end(body);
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

    // API endpoints
    if (pathname === "/api/state" && req.method === "GET") {
      return sendJson(res, 200, { db: readDb(), system: getSystemInfo() });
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

      return sendJson(res, 200, {
        ...result,
        fileName,
        videoUrl: `/outputs/${encodeURIComponent(fileName)}`,
      });
    }

    // === YAŞAM ALANI (VDS CORE), QLINESOFT SHADER & KOD KİLİTLİ LAUNCHER API ===
    if (pathname === "/api/habitat/status" && req.method === "GET") {
      const os = require("os");
      let launcher = {};
      try {
        launcher = await runPython("qline_launcher.py", ["--action", "status"], LAUNCHER_DIR);
      } catch (e) {
        launcher = { ok: false, error: e.message };
      }
      const totalMem = os.totalmem();
      const freeMem = os.freemem();
      return sendJson(res, 200, {
        os: `${os.type()} ${os.release()} (${os.arch()})`,
        hostname: os.hostname(),
        cpus: os.cpus().length,
        ramTotalGB: Number((totalMem / 1024 ** 3).toFixed(1)),
        ramUsedGB: Number(((totalMem - freeMem) / 1024 ** 3).toFixed(1)),
        ramPct: Math.round(((totalMem - freeMem) / totalMem) * 100),
        uptimeMin: Math.round(os.uptime() / 60),
        vdsScriptPath: path.join(HABITAT_DIR, "setup-vds-windows-server.ps1"),
        launcher,
      });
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
      return sendJson(res, 200, result);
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
      return sendJson(res, 200, result);
    }

    if (pathname === "/api/autopilot" && req.method === "GET") {
      const ap = path.join(ROOT_DIR, "data", "autopilot.json");
      return sendJson(res, 200, fs.existsSync(ap) ? JSON.parse(fs.readFileSync(ap, "utf-8")) : { enabled: false, notifications: [] });
    }

    if (pathname === "/api/autopilot/config" && req.method === "POST") {
      const body = await readBody(req);
      const ap = path.join(ROOT_DIR, "data", "autopilot.json");
      const cur = fs.existsSync(ap) ? JSON.parse(fs.readFileSync(ap, "utf-8")) : { notifications: [] };
      const hours = String(body.scheduleHours ?? (cur.scheduleHours || [12, 17, 21]).join(","))
        .split(",")
        .map((s) => Number(s.trim()))
        .filter((n) => Number.isInteger(n) && n >= 0 && n <= 23);
      const next = {
        ...cur,
        enabled: body.enabled !== undefined ? Boolean(body.enabled) : cur.enabled,
        scheduleHours: hours.length ? hours : [12, 17, 21],
        discordWebhookUrl: String(body.discordWebhookUrl ?? cur.discordWebhookUrl ?? "").trim(),
      };
      fs.writeFileSync(ap, JSON.stringify(next, null, 2), "utf-8");
      return sendJson(res, 200, { ok: true, autopilot: next });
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
        args.push("--profile", String(body.profile || "zenginadamlar"));
        if (body.softwareGl) args.push("--software-gl");
      }
      const result = await runPython("qline_launcher.py", args, LAUNCHER_DIR);
      return sendJson(res, 200, result);
    }

    // === CANLI GÖZ, RCON KAMERA & AI YÖNETMEN API ===
    if (pathname === "/api/eye/status" && req.method === "GET") {
      let winInfo = { windows: [], selected: "" };
      try {
        winInfo = await runPython("mc_capture.py", ["--action", "windows"], CAMERA_DIR);
      } catch {}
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

      if (body.autoDirect && rec.raw_path) {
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
      const result = await runPython("map_adapter.py", ["--action", "summary"], CAMERA_DIR);
      return sendJson(res, 200, result);
    }

    if (pathname === "/api/map-adapter/scan" && req.method === "POST") {
      const body = await readBody(req);
      const cfg = readCamConfig();
      const host = String(body.host || cfg.host || "127.0.0.1").trim();
      const port = String(Number(body.port || 25565));
      const zone = String(body.zone || "custom_map").trim().replace(/[^a-zA-Z0-9_-]/g, "_");
      const radius = String(Math.max(12, Math.min(34, Number(body.radius || 24))));
      const result = await runPython(
        "map_adapter.py",
        ["--action", "scan", "--host", host, "--port", port, "--zone", zone, "--radius", radius],
        CAMERA_DIR
      );
      return sendJson(res, 200, result);
    }

    if (pathname === "/api/map-adapter/scan-all-studio" && req.method === "POST") {
      const cfg = readCamConfig();
      const host = String(cfg.host || "127.0.0.1").trim();
      const result = await runPython(
        "map_adapter.py",
        ["--action", "scan-all-studio", "--host", host, "--port", "25565"],
        CAMERA_DIR
      );
      return sendJson(res, 200, result);
    }

    if (pathname === "/api/map-adapter/set-active" && req.method === "POST") {
      const body = await readBody(req);
      const tp = path.join(ROOT_DIR, "data", "terrain_profiles.json");
      if (!fs.existsSync(tp)) return sendJson(res, 404, { error: "Henüz harita profili yok." });
      const store = JSON.parse(fs.readFileSync(tp, "utf-8"));
      const zone = String(body.zone || "");
      if (!store.zones?.[zone]) return sendJson(res, 404, { error: "Bölge bulunamadı." });
      store.active_zone = zone;
      fs.writeFileSync(tp, JSON.stringify(store, null, 2), "utf-8");
      return sendJson(res, 200, { ok: true, active_zone: zone });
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

    if (pathname === "/api/eye/autonomous" && req.method === "POST") {
      const body = await readBody(req);
      const args = [
        "--duration", String(Math.max(10, Math.min(60, Number(body.duration || 18)))),
      ];
      if (body.launchPrism) args.push("--launch-prism");
      if (body.actorsOnly) args.push("--actors-only");
      if (body.autoEdit) args.push("--auto-edit");
      const result = await runPython("autonomous_shoot.py", args, CAMERA_DIR);
      return sendJson(res, 200, result);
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

    // Statik ön yüz dosyaları
    const relPath = pathname === "/" ? "index.html" : pathname.replace(/^\/+/, "");
    const filePath = path.resolve(PUBLIC_DIR, relPath);
    if (!filePath.startsWith(PUBLIC_DIR) || !fs.existsSync(filePath) || fs.statSync(filePath).isDirectory()) {
      res.writeHead(404, { "Content-Type": "text/plain; charset=utf-8" });
      return res.end("404 Not Found");
    }
    const ext = path.extname(filePath).toLowerCase();
    res.writeHead(200, { "Content-Type": MIME[ext] || "application/octet-stream" });
    fs.createReadStream(filePath).pipe(res);
  } catch (err) {
    sendJson(res, 500, { error: err.message || "Sunucu hatası" });
  }
});

server.listen(PORT, HOST, () => {
  console.log(`QLineMC Sosyal Medya Yönetim Paneli hazır: http://${HOST === "0.0.0.0" ? "localhost" : HOST}:${PORT}`);
});
