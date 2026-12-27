#!/usr/bin/env node
/**
 * QLineMC Şifreli NPM Kurulum & Başlatma Sihirbazı (`npm run setup`)
 * -------------------------------------------------------------------
 * - Panel giriş şifresi (PANEL_PASSWORD) ve GEMINI_API_KEY için güvenli `.env` oluşturur.
 * - Şifreyi gizli/güvenli şekilde alır veya otomatik kriptografik şifre üretir (chmod 600).
 * - `camera-eye/actor_bots` npm bağımlılıklarını kurar.
 * - CC0 + Minecraft SFX paketini ve QLineSoft v1.0 shader'ını senkronlar.
 * - Opsiyonel `--non-interactive --password "..." --port 3221` parametrelerini destekler.
 */

const fs = require("fs");
const path = require("path");
const crypto = require("crypto");
const readline = require("readline");
const { spawnSync } = require("child_process");

const ROOT_DIR = path.resolve(__dirname, "..");
const ENV_PATH = path.join(ROOT_DIR, ".env");
const PY_BIN = process.env.PYTHON_BIN || (process.platform === "win32" ? "python" : "python3");

function parseArgs() {
  const args = process.argv.slice(2);
  const out = { nonInteractive: false, password: "", port: "3221", host: "0.0.0.0", apiKey: "" };
  for (let i = 0; i < args.length; i++) {
    if (args[i] === "--non-interactive" || args[i] === "-y") out.nonInteractive = true;
    else if (args[i] === "--password") out.password = args[++i] || "";
    else if (args[i] === "--port") out.port = args[++i] || "3221";
    else if (args[i] === "--host") out.host = args[++i] || "0.0.0.0";
    else if (args[i] === "--api-key") out.apiKey = args[++i] || "";
  }
  return out;
}

function readExistingEnv() {
  const map = {};
  if (!fs.existsSync(ENV_PATH)) return map;
  for (const ln of fs.readFileSync(ENV_PATH, "utf-8").split(/\r?\n/)) {
    const t = ln.trim();
    if (!t || t.startsWith("#") || !t.includes("=")) continue;
    const eq = t.indexOf("=");
    map[t.slice(0, eq).trim()] = t.slice(eq + 1).trim().replace(/^["']|["']$/g, "");
  }
  return map;
}

function ask(rl, q) {
  return new Promise((resolve) => rl.question(q, (ans) => resolve(ans.trim())));
}

function runStep(label, bin, args, cwd = ROOT_DIR) {
  console.log(`\n[STEP] ${label}`);
  const r = spawnSync(bin, args, { cwd, stdio: "inherit", shell: process.platform === "win32" });
  if (r.status !== 0) {
    console.warn(`[UYARI] ${label} çıkış kodu: ${r.status}`);
  }
}

async function main() {
  const opts = parseArgs();
  const existing = readExistingEnv();

  console.log("===============================================================");
  console.log("  QLineMC Living Core — Şifreli NPM Kurulum Sihirbazı (v2.1)");
  console.log("===============================================================");

  let panelPass = opts.password || process.env.PANEL_PASSWORD || "";
  let apiKey = opts.apiKey || process.env.GEMINI_API_KEY || existing.GEMINI_API_KEY || "";
  let port = opts.port || existing.PORT || "3221";
  let host = opts.host || existing.HOST || "0.0.0.0";

  if (!opts.nonInteractive && process.stdin.isTTY) {
    const rl = readline.createInterface({ input: process.stdin, output: process.stdout });
    const pAns = await ask(rl, `1) Panel giriş şifresi (boş = otomatik güçlü şifre üret): `);
    panelPass = pAns || panelPass;
    const portAns = await ask(rl, `2) Panel portu [${port}]: `);
    if (portAns) port = portAns;
    if (!apiKey) {
      apiKey = await ask(rl, `3) GEMINI_API_KEY (mevcut değilse girin): `);
    } else {
      console.log(`3) GEMINI_API_KEY mevcut ortamdan otomatik alındı (${apiKey.slice(0, 6)}...${apiKey.slice(-4)}).`);
    }
    rl.close();
  }

  if (!panelPass) {
    panelPass = existing.PANEL_PASSWORD && existing.PANEL_PASSWORD !== "QLineMC2026!"
      ? existing.PANEL_PASSWORD
      : `QLine-${crypto.randomBytes(5).toString("hex")}`;
  }

  const envLines = [
    "# QLineMC Living Core — Şifreli Kurulum Ortam Dosyası (Git'e gönderilmez)",
    `GEMINI_API_KEY=${apiKey}`,
    `PANEL_PASSWORD=${panelPass}`,
    `HOST=${host}`,
    `PORT=${port}`,
  ];
  fs.writeFileSync(ENV_PATH, envLines.join("\n") + "\n", { encoding: "utf-8", mode: 0o600 });
  if (process.platform !== "win32") {
    try { fs.chmodSync(ENV_PATH, 0o600); } catch {}
  }

  // Bot motoru npm bağımlılıkları
  runStep("Mineflayer + Pathfinder 3D Harita Botları (npm install)", "npm", ["install", "--no-audit", "--no-fund"], path.join(ROOT_DIR, "camera-eye", "actor_bots"));
  // Ses paketleri + shader
  runStep("CC0 Viral + Minecraft SFX Paketi Senkronizasyonu", PY_BIN, ["video-engine/sfx_pack_manager.py", "--action", "sync"]);
  runStep("QLineSoft v1.0 GLSL Shader Derleme", PY_BIN, ["vds-habitat/launcher/qline_launcher.py", "--action", "build-shader"]);

  console.log("\n===============================================================");
  console.log("  ✓ ŞİFRELİ NPM KURULUMU TAMAMLANDI!");
  console.log(`  Panel Portu   : ${port} (http://<IP>:${port})`);
  console.log(`  Giriş Şifresi : ${panelPass}`);
  console.log("  Başlatmak için: npm start   (7/24 Otopilot: npm run autopilot)");
  console.log("===============================================================");
}

main().catch((e) => {
  console.error("[HATA]", e.message);
  process.exit(1);
});
