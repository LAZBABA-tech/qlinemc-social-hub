#!/usr/bin/env node
/**
 * QLineMC VDS 7/24 Otopilot & Bildirim Motoru (vds-habitat/autopilot_daemon.js)
 * -----------------------------------------------------------------------------
 * Antigravity kapalıyken bile Windows Server VDS üzerinde 7/24 çalışır:
 *  - Belirlenen saatlerde (varsayılan 12:00, 17:00, 21:00 Europe/Istanbul) uyanır.
 *  - 1) adaptive_governor.py --apply ile ortamı dengeler.
 *  - 2) Sıradaki senaryoyu seçer (bridge_trap -> pvp_duel -> ambush_3v1).
 *  - 3) Bağımsız QLineBotLauncher v2.0 + smart_actors.js + ai_director.py ile 9:16 video üretir.
 *  - 4) Panel bildirim akışına (data/autopilot.json) ve Discord Webhook'a anında bildirim gönderir!
 *
 * Kullanım:
 *   node autopilot_daemon.js              # 7/24 zamanlayıcı döngüsü (her 30 sn saat kontrolü)
 *   node autopilot_daemon.js --run-now    # Anında 1 otopilot çekimi tetikler
 *   node autopilot_daemon.js --notify-test # Bildirim / Discord Webhook testi yapar
 */

const fs = require("fs");
const path = require("path");
const https = require("https");
const { spawn } = require("child_process");

const ROOT_DIR = path.resolve(__dirname, "..");
const PY_BIN = process.env.PYTHON_BIN || (process.platform === "win32" ? "python" : "python3");
const STATE_PATH = path.join(ROOT_DIR, "data", "autopilot.json");
const GOVERNOR_SCRIPT = path.join(ROOT_DIR, "vds-habitat", "adaptive_governor.py");
const AUTO_SHOOT_SCRIPT = path.join(ROOT_DIR, "camera-eye", "autonomous_shoot.py");

function readState() {
  if (!fs.existsSync(STATE_PATH)) {
    return {
      enabled: true,
      timezone: "Europe/Istanbul",
      scheduleHours: [12, 17, 21],
      discordWebhookUrl: "",
      rotation: ["bridge_trap", "pvp_duel", "ambush_3v1"],
      nextIndex: 0,
      lastRunAt: null,
      lastRunSlot: null,
      notifications: [],
    };
  }
  return JSON.parse(fs.readFileSync(STATE_PATH, "utf-8"));
}

function writeState(st) {
  st.notifications = (st.notifications || []).slice(0, 40);
  fs.writeFileSync(STATE_PATH, JSON.stringify(st, null, 2), "utf-8");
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
        headers: {
          "Content-Type": "application/json",
          "Content-Length": Buffer.byteLength(payload),
        },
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

function runCmd(bin, args) {
  return new Promise((resolve, reject) => {
    const p = spawn(bin, args, { cwd: ROOT_DIR, env: { ...process.env, PYTHONIOENCODING: "utf-8" } });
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

async function pushNotification(level, title, message, fields = []) {
  const st = readState();
  const entry = {
    id: `notif-${Date.now()}`,
    time: new Date().toISOString(),
    level,
    title,
    message,
  };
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

  await pushNotification(
    "info",
    `🎬 Otopilot Video Çekimi Başladı (${scenario})`,
    `Tetikleyici: ${triggerSource} • Önce ortam dengeleniyor, ardından bağımsız QLineBotLauncher + Akıllı Botlar ile 9:16 video üretilecek.`
  );

  try {
    await runCmd(PY_BIN, [GOVERNOR_SCRIPT, "--apply"]);
    const rawOut = await runCmd(PY_BIN, [
      AUTO_SHOOT_SCRIPT,
      "--launch-prism",
      "--scenario",
      scenario,
      "--duration",
      "14",
      "--auto-edit",
      "--close-cam",
    ]);

    const idx = rawOut.lastIndexOf("\n{");
    let parsed = {};
    try {
      parsed = JSON.parse(idx !== -1 ? rawOut.slice(idx + 1) : rawOut);
    } catch {}

    const cur = readState();
    cur.nextIndex = (cur.nextIndex + 1) % rot.length;
    cur.lastRunAt = new Date().toISOString();
    writeState(cur);

    const dir = parsed.directed || {};
    const notif = await pushNotification(
      "success",
      `✅ Yeni QLineMC Videosu Hazır: ${dir.title || scenario}`,
      `Dosya: ${dir.fileName || "outputs/"} (${dir.duration || "?"} sn)\nÖzet: ${dir.visual_summary || "Kurgulandı ve yönetim paneline eklendi."}`,
      [
        { name: "Senaryo", value: scenario, inline: true },
        { name: "Panel", value: `http://localhost:${process.env.PORT || 3221}`, inline: true },
      ]
    );
    return { ok: true, scenario, directed: dir, notif };
  } catch (err) {
    await pushNotification("error", `⚠️ Otopilot Çekim Uyarısı (${scenario})`, String(err.message).slice(0, 500));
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

async function daemonLoop() {
  console.log("[QLineMC Otopilot] 7/24 zamanlayıcı aktif (Europe/Istanbul).");
  setInterval(async () => {
    const st = readState();
    if (!st.enabled) return;
    const { hour, minute, slotKey } = getIstanbulSlot();
    if ((st.scheduleHours || [12, 17, 21]).includes(hour) && minute <= 2 && st.lastRunSlot !== slotKey) {
      st.lastRunSlot = slotKey;
      writeState(st);
      await executeCycle(`vds-cron:${slotKey}`);
    }
  }, 30000);
}

async function main() {
  const args = process.argv.slice(2);
  if (args.includes("--notify-test")) {
    const res = await pushNotification(
      "info",
      "🔔 QLineMC Otopilot Bildirim Testi",
      "Bildirim ve zamanlayıcı hattı aktif! Günde 3 kez (12:00, 17:00, 21:00 TR) yeni video üretildiğinde buradan haber alacaksın."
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
