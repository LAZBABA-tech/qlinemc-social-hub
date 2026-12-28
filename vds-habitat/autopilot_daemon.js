#!/usr/bin/env node
/**
 * QLineMC Ultra-Düşük Kaynaklı 7/24 Zamanlayıcı & Sıfır-Dokunuş Otomatik Paylaşım Motoru
 * (vds-habitat/autopilot_daemon.js v2.2)
 * --------------------------------------------------------------------------------------
 * - Boşta ~0.1% CPU ve <35 MB RAM kullanır (her 60 sn hafif saat kontrolü).
 * - Siteden "SİSTEMİ AÇ" şalteri aktif edildiğinde her gün belirlenen saatlerde
 *   (varsayılan 12:00, 17:00, 21:00 Europe/Istanbul) otomatik uyanır:
 *     1) Düşük öncelikli (`nice -n 15`) ortam dengeleme + geçici dosya temizliği.
 *     2) Seçilen üretim moduna göre (low_cpu_cinematic | auto_smart | real_mc_capture)
 *        temiz -16 LUFS Pro Viral 9:16 video üretir (ana MC sunucusunu yormaz!).
 *     3) `autoPublish` açıksa `social_publisher.py` ile tüm AKTİF + API bağlı
 *        YouTube Shorts, Instagram Reels (linksiz!) ve TikTok hesaplarına otomatik paylaşır!
 *     4) Panel bildirim akışına ve Discord Webhook'a özet rapor bırakır.
 */

const fs = require("fs");
const path = require("path");
const https = require("https");
const { spawn } = require("child_process");

const ROOT_DIR = path.resolve(__dirname, "..");

// Dahili sıfır-bağımlılık .env yükleyici
(function loadDotEnv() {
  const envPath = path.join(ROOT_DIR, ".env");
  if (!fs.existsSync(envPath)) return;
  for (const rawLine of fs.readFileSync(envPath, "utf-8").split(/\r?\n/)) {
    const line = rawLine.trim();
    if (!line || line.startsWith("#") || !line.includes("=")) continue;
    const eq = line.indexOf("=");
    const key = line.slice(0, eq).trim();
    const val = line.slice(eq + 1).trim().replace(/^["']|["']$/g, "");
    if (key && process.env[key] === undefined) process.env[key] = val;
  }
})();

const PY_BIN = process.env.PYTHON_BIN || (process.platform === "win32" ? "python" : "python3");
const STATE_PATH = path.join(ROOT_DIR, "data", "autopilot.json");
const GOVERNOR_SCRIPT = path.join(ROOT_DIR, "vds-habitat", "adaptive_governor.py");
const AUTO_SHOOT_SCRIPT = path.join(ROOT_DIR, "camera-eye", "autonomous_shoot.py");
const AI_DIRECTOR_SCRIPT = path.join(ROOT_DIR, "video-engine", "ai_director.py");
const CINEMATIC_SCRIPT = path.join(ROOT_DIR, "video-engine", "cinematic_scenes.py");
const SCRIPT_GEN = path.join(ROOT_DIR, "video-engine", "script_generator.py");
const PUBLISHER_SCRIPT = path.join(ROOT_DIR, "video-engine", "social_publisher.py");
const RAW_DIR = path.join(ROOT_DIR, "assets", "raw_captures");
const OUT_DIR = path.join(ROOT_DIR, "outputs");

function defaultState() {
  return {
    enabled: false,
    autoPublish: true,
    lowResourceMode: true,
    productionMode: "auto_smart", // low_cpu_cinematic | auto_smart | real_mc_capture
    timezone: "Europe/Istanbul",
    scheduleHours: [12, 17, 21],
    discordWebhookUrl: "",
    rotation: ["bridge_trap", "pvp_duel", "ambush_3v1"],
    nextIndex: 0,
    lastRunAt: null,
    lastRunSlot: null,
    lastPublishSummary: null,
    notifications: [],
  };
}

function readState() {
  const def = defaultState();
  if (!fs.existsSync(STATE_PATH)) return def;
  try {
    return { ...def, ...JSON.parse(fs.readFileSync(STATE_PATH, "utf-8")) };
  } catch {
    return def;
  }
}

function writeState(st) {
  st.notifications = (st.notifications || []).slice(0, 40);
  const tmp = `${STATE_PATH}.tmp.${process.pid}`;
  fs.writeFileSync(tmp, JSON.stringify(st, null, 2), "utf-8");
  fs.renameSync(tmp, STATE_PATH);
}

function computeNextRunInfo(hours = [12, 17, 21]) {
  const sorted = [...new Set((hours || [12, 17, 21]).map(Number).filter((n) => Number.isInteger(n) && n >= 0 && n <= 23))].sort((a, b) => a - b);
  if (!sorted.length) return { nextSlotLabel: "-", secondsUntil: null };

  const now = new Date();
  // Istanbul = UTC+3 (sabit DST yok)
  const trNowMs = now.getTime() + 3 * 3600 * 1000;
  const trDate = new Date(trNowMs);
  const curH = trDate.getUTCHours();
  const curM = trDate.getUTCMinutes();
  const curS = trDate.getUTCSeconds();

  let targetH = sorted.find((h) => h > curH || (h === curH && curM === 0 && curS < 10));
  let dayOffset = 0;
  if (targetH === undefined) {
    targetH = sorted[0];
    dayOffset = 1;
  }
  const secToday = curH * 3600 + curM * 60 + curS;
  const targetSec = dayOffset * 86400 + targetH * 3600;
  const diffSec = Math.max(0, targetSec - secToday);
  const label = `${dayOffset === 0 ? "Bugün" : "Yarın"} ${String(targetH).padStart(2, "0")}:00 TR`;
  return { nextSlotLabel: label, nextHour: targetH, secondsUntil: diffSec };
}

function sendDiscordWebhook(webhookUrl, title, description, fields = [], color = 0x10d98a) {
  return new Promise((resolve) => {
    if (!webhookUrl || !webhookUrl.startsWith("https://")) {
      return resolve({ sent: false, reason: "Webhook URL ayarlı değil" });
    }
    const payload = JSON.stringify({
      username: "QLineMC Otopilot",
      embeds: [
        {
          title,
          description,
          color,
          fields,
          footer: { text: "QLineMC Living Core • play.qlinemc.net" },
          timestamp: new Date().toISOString(),
        },
      ],
    });
    const url = new URL(webhookUrl);
    const req = https.request(
      {
        hostname: url.hostname,
        path: url.pathname + url.search,
        method: "POST",
        headers: { "Content-Type": "application/json", "Content-Length": Buffer.byteLength(payload) },
        timeout: 8000,
      },
      (res) => {
        res.resume();
        resolve({ sent: res.statusCode >= 200 && res.statusCode < 300, status: res.statusCode });
      }
    );
    req.on("error", (e) => resolve({ sent: false, reason: e.message }));
    req.write(payload);
    req.end();
  });
}

function runCmdLowPriority(bin, args) {
  return new Promise((resolve, reject) => {
    let execBin = bin;
    let execArgs = args;
    // Linux Ubuntu sunucuda ana Minecraft sunucusuna 0 lag için nice -n 15 ile çalıştır!
    if (process.platform !== "win32") {
      execBin = "nice";
      execArgs = ["-n", "15", bin, ...args];
    }
    const p = spawn(execBin, execArgs, {
      cwd: ROOT_DIR,
      env: { ...process.env, PYTHONIOENCODING: "utf-8", OMP_NUM_THREADS: "2" },
    });
    let out = "", err = "";
    p.stdout.on("data", (d) => (out += d.toString("utf-8")));
    p.stderr.on("data", (d) => (err += d.toString("utf-8")));
    p.on("close", (code) => {
      if (code !== 0) return reject(new Error(err.trim() || out.trim() || `Exit ${code}`));
      resolve(out.trim());
    });
    p.on("error", reject);
  });
}

function parseLastJson(str) {
  const idx = str.lastIndexOf("\n{");
  try {
    return JSON.parse(idx !== -1 ? str.slice(idx + 1) : str);
  } catch {
    return {};
  }
}

async function pushNotification(level, title, message, fields = []) {
  const st = readState();
  const entry = { id: `notif-${Date.now()}`, time: new Date().toISOString(), level, title, message };
  st.notifications = [entry, ...(st.notifications || [])].slice(0, 40);
  writeState(st);
  const color = level === "error" ? 0xf43f5e : level === "success" ? 0x10d98a : 0xfacc15;
  const wh = await sendDiscordWebhook(st.discordWebhookUrl, title, message, fields, color);
  return { entry, discord: wh };
}

async function executeCycle(triggerSource = "schedule") {
  const st = readState();
  const rot = st.rotation?.length ? st.rotation : ["bridge_trap", "pvp_duel", "ambush_3v1"];
  const scenario = rot[st.nextIndex % rot.length];
  const mode = st.productionMode || "auto_smart";

  await pushNotification(
    "info",
    `🎬 Otopilot Döngüsü Başladı (${scenario})`,
    `Mod: ${mode} • Tetikleyici: ${triggerSource} • Düşük kaynak (nice/2-thread) ile temiz -16 LUFS video hazırlanıyor.`
  );

  try {
    // 1. Düşük kaynak ortam dengeleme + eski çöp temizliği
    await runCmdLowPriority(PY_BIN, [GOVERNOR_SCRIPT, "--apply", "--prune-raw"]);

    let videoPath = "";
    let title = `QLineMC TrapPvP (${scenario})`;
    let captionTt = `QLineMC TrapPvP heyecanı! IP: play.qlinemc.net #minecraft #trappvp #qlinemc`;
    let captionIg = `QLineMC TrapPvP heyecanı! Sunucu: QLineMC #minecraft #trappvp #qlinemc`;
    let duration = 0;

    fs.mkdirSync(OUT_DIR, { recursive: true });
    const outFile = path.join(OUT_DIR, `qlinemc_auto_${scenario}_${Date.now()}.mp4`);

    // 2. Seçilen moda göre video üret (HER ZAMAN temiz -16 LUFS Pro Edit!)
    if (mode === "real_mc_capture") {
      const rawOut = await runCmdLowPriority(PY_BIN, [
        AUTO_SHOOT_SCRIPT, "--launch-prism", "--scenario", scenario, "--duration", "14", "--auto-edit", "--close-cam",
      ]);
      const parsed = parseLastJson(rawOut);
      const dir = parsed.directed || {};
      videoPath = dir.output_path || "";
      title = dir.title || title;
      captionIg = dir.caption_instagram || captionIg;
      duration = dir.duration || 14;
    } else {
      // auto_smart veya low_cpu_cinematic: varsa ham oyun kaydından AI Yönetmen Pro Edit, yoksa 3D shader sinematik!
      const rawClips = fs.existsSync(RAW_DIR)
        ? fs.readdirSync(RAW_DIR).filter((f) => /\.mp4$/i.test(f)).map((f) => ({ name: f, mtime: fs.statSync(path.join(RAW_DIR, f)).mtimeMs })).sort((a, b) => b.mtime - a.mtime)
        : [];

      if (mode === "auto_smart" && rawClips.length > 0) {
        const pickClip = rawClips[st.nextIndex % rawClips.length];
        const rawOut = await runCmdLowPriority(PY_BIN, [
          AI_DIRECTOR_SCRIPT,
          "--input", path.join(RAW_DIR, pickClip.name),
          "--output", outFile,
          "--game-mode", "TrapPvP",
          "--voice", "enerjik_erkek",
          "--hint", `QLineMC ${scenario} günlük otonom video`,
        ]);
        const parsed = parseLastJson(rawOut);
        const plan = parsed.plan || {};
        videoPath = parsed.output_path || outFile;
        title = plan.title || title;
        captionTt = plan.caption_tiktok || captionTt;
        captionIg = plan.caption_instagram || captionIg;
        duration = parsed.duration || 15;
      } else {
        // Sıfır MC RAM yüküyle 3D Shader + Gemini TTS + -16 LUFS Master
        const ttOut = parseLastJson(await runCmdLowPriority(PY_BIN, [SCRIPT_GEN, "--topic", `QLineMC TrapPvP ${scenario}`, "--format", "skit", "--mode", "TrapPvP", "--platform", "TikTok"]));
        const igOut = parseLastJson(await runCmdLowPriority(PY_BIN, [SCRIPT_GEN, "--topic", `QLineMC TrapPvP ${scenario}`, "--format", "skit", "--mode", "TrapPvP", "--platform", "Instagram"]));
        const spoken = ttOut.script_spoken || ttOut.script_text || "Full Netherite oyuncu köprüden koştu, gizli piston tuzağını fark etmedi bile! QLineMC TrapPvP arenasında hemen katıl!";
        const scDir = path.join(ROOT_DIR, "assets", "scenes", "trappvp_tuzak");
        const scenes = fs.readdirSync(scDir).filter((f) => /\.(jpg|jpeg|png)$/i.test(f)).sort().map((f) => path.join(scDir, f));
        const cinOut = parseLastJson(await runCmdLowPriority(PY_BIN, [
          CINEMATIC_SCRIPT,
          "--script", spoken,
          "--scenes", ...scenes,
          "--output", outFile,
          "--badge-sub", "QLINEMC TRAPPVP",
          "--server-ip", "play.qlinemc.net",
          "--hook-header", "GİZLİ PİSTON TUZAĞI!",
          "--voice", "enerjik_erkek",
        ]));
        videoPath = cinOut.output_path || outFile;
        title = ttOut.title || title;
        captionTt = ttOut.caption || captionTt;
        captionIg = igOut.caption || captionIg;
        duration = cinOut.duration || 12;
      }
    }

    // 3. Aktif hesaplara resmi API ile otomatik paylaşım!
    let pubRes = { published_count: 0, active_channels_found: 0, results: [] };
    if (st.autoPublish && videoPath && fs.existsSync(videoPath)) {
      const pubOut = await runCmdLowPriority(PY_BIN, [
        PUBLISHER_SCRIPT,
        "--action", "publish",
        "--video", videoPath,
        "--title", title,
        "--caption-tiktok", captionTt,
        "--caption-instagram", captionIg,
        "--pillar", "trappvp",
      ]);
      pubRes = parseLastJson(pubOut);
    }

    const cur = readState();
    cur.nextIndex = (cur.nextIndex + 1) % rot.length;
    cur.lastRunAt = new Date().toISOString();
    cur.lastPublishSummary = {
      video: path.basename(videoPath || ""),
      title,
      publishedCount: pubRes.published_count || 0,
      activeChannels: pubRes.active_channels_found || 0,
      at: cur.lastRunAt,
    };
    writeState(cur);

    const notif = await pushNotification(
      "success",
      `✅ Video Hazır & Paylaşıldı: ${title}`,
      `Dosya: ${path.basename(videoPath)} (${duration} sn, -16 LUFS)\nAktif Hesap Paylaşımı: ${pubRes.published_count || 0}/${pubRes.active_channels_found || 0} kanal`,
      [
        { name: "Senaryo", value: scenario, inline: true },
        { name: "Paylaşılan", value: `${pubRes.published_count || 0} kanal`, inline: true },
        { name: "Panel", value: `http://localhost:${process.env.PORT || 3221}`, inline: true },
      ]
    );
    return { ok: true, scenario, videoPath, title, duration, publish: pubRes, notif };
  } catch (err) {
    await pushNotification("error", `⚠️ Otopilot Döngü Uyarısı (${scenario})`, String(err.message).slice(0, 500));
    return { ok: false, scenario, error: err.message };
  }
}

function getIstanbulSlot() {
  const now = new Date();
  const fmt = new Intl.DateTimeFormat("en-GB", {
    timeZone: "Europe/Istanbul",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  });
  const parts = Object.fromEntries(fmt.formatToParts(now).map((p) => [p.type, p.value]));
  return {
    hour: Number(parts.hour),
    minute: Number(parts.minute),
    slotKey: `${parts.year}-${parts.month}-${parts.day} ${parts.hour}:00`,
  };
}

let cycleRunning = false;
async function daemonLoop() {
  console.log("[QLineMC Otopilot v2.2] Ultra-düşük kaynaklı 7/24 zamanlayıcı hazır (60 sn kontrol, Europe/Istanbul).");
  setInterval(async () => {
    if (cycleRunning) return;
    const st = readState();
    if (!st.enabled) return;
    const { hour, minute, slotKey } = getIstanbulSlot();
    if ((st.scheduleHours || [12, 17, 21]).includes(hour) && minute <= 2 && st.lastRunSlot !== slotKey) {
      st.lastRunSlot = slotKey;
      writeState(st);
      cycleRunning = true;
      try {
        await executeCycle(`timer:${slotKey}`);
      } finally {
        cycleRunning = false;
      }
    }
  }, 60000);
}

async function main() {
  const args = process.argv.slice(2);
  if (args.includes("--next-info")) {
    const st = readState();
    console.log(JSON.stringify({ enabled: st.enabled, ...computeNextRunInfo(st.scheduleHours) }, null, 2));
    return;
  }
  if (args.includes("--notify-test")) {
    const res = await pushNotification(
      "info",
      "🔔 QLineMC Otopilot Bildirim Testi",
      "Düşük kaynaklı zamanlayıcı ve paylaşım hattı aktif!"
    );
    console.log(JSON.stringify({ ok: true, ...res }, null, 2));
    return;
  }
  if (args.includes("--run-now")) {
    const res = await executeCycle("manual-trigger");
    console.log(JSON.stringify(res, null, 2));
    return;
  }
  await daemonLoop();
}

main().catch((e) => {
  console.error(e);
  process.exit(1);
});
