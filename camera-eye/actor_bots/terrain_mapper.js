#!/usr/bin/env node
/**
 * QLineMC 3D Otomatik Arazi Tanımlama Sistemi (camera-eye/actor_bots/terrain_mapper.js)
 * -------------------------------------------------------------------------------------
 * Herhangi bir Minecraft sunucusuna (test sunucusu veya gerçek play.qlinemc.net)
 * QLineScout botuyla girer, etrafındaki 3D blok dünyasını tarar ve otomatik sınıflandırır:
 *   1. Tuzak Noktaları (sticky_piston / redstone_wire / pressure_plate kümeleri)
 *   2. Tehlike Alanları (lava havuzları ve ≥8 blok ani uçurum/kanyon düşüşleri)
 *   3. Köprü / Dar Geçitler (altı boşluk veya lav olan geçilebilir taş/tahta hatlar)
 *   4. Güvenli PvP & Doğuş Noktaları (düz, tavanı açık, tehlikesiz bloklar)
 *   5. İlgi Noktaları / Landmark'lar (sandık, zümrüt, altın, elmas yoğunluğu -> Ganimet/Arena/Malikane)
 *   6. Engellenmemiş Sinematik Kamera Noktaları (Line-of-Sight açık, duvar içine girmeyen açılar!)
 *
 * Çıktıyı `data/terrain_profiles.json` içine kaydeder -> Akıllı botlar ve QLineCam doğrudan buradan beslenir.
 */

const fs = require("fs");
const path = require("path");
const mineflayer = require("mineflayer");
const { Vec3 } = require("vec3");

const ROOT_DIR = path.resolve(__dirname, "..", "..");
const OUT_FILE = path.join(ROOT_DIR, "data", "terrain_profiles.json");

function parseArgs() {
  const args = process.argv.slice(2);
  const out = { host: "127.0.0.1", port: 25565, version: "1.21.4", radius: 26, zoneName: "active_zone" };
  for (let i = 0; i < args.length; i++) {
    if (args[i] === "--host") out.host = args[++i];
    else if (args[i] === "--port") out.port = Number(args[++i]);
    else if (args[i] === "--version") out.version = args[++i];
    else if (args[i] === "--radius") out.radius = Number(args[++i]);
    else if (args[i] === "--zone") out.zoneName = args[++i];
  }
  return out;
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

function isSolid(b) {
  return b && b.boundingBox === "block" && !b.name.includes("air") && !b.name.includes("water") && !b.name.includes("lava");
}

function isPassable(b) {
  return !b || b.name === "air" || b.name === "cave_air" || b.name === "snow" || b.name.includes("pressure_plate") || b.name === "redstone_wire";
}

function hasLineOfSight(bot, from, to) {
  const steps = 16;
  for (let i = 1; i < steps; i++) {
    const t = i / steps;
    const px = Math.floor(from.x + (to.x - from.x) * t);
    const py = Math.floor(from.y + (to.y - from.y) * t);
    const pz = Math.floor(from.z + (to.z - from.z) * t);
    const b = bot.blockAt(new Vec3(px, py, pz));
    if (isSolid(b)) return false;
  }
  return true;
}

function scanTerrain(bot, radius, zoneName) {
  const origin = bot.entity.position.floored();
  const traps = [];
  const lavaTiles = [];
  const bridges = [];
  const safeSpawns = [];
  const lootChests = [];
  const blockCounts = {};

  const minY = Math.max(-62, origin.y - 34);
  const maxY = Math.min(200, origin.y + 18);

  for (let dx = -radius; dx <= radius; dx++) {
    for (let dz = -radius; dz <= radius; dz++) {
      const wx = origin.x + dx;
      const wz = origin.z + dz;
      for (let wy = maxY; wy >= minY; wy--) {
        const b = bot.blockAt(new Vec3(wx, wy, wz));
        if (!b || b.name === "air" || b.name === "cave_air") continue;

        blockCounts[b.name] = (blockCounts[b.name] || 0) + 1;

        if (b.name === "sticky_piston" || b.name === "stone_pressure_plate" || b.name === "redstone_wire") {
          traps.push({ x: wx, y: wy, z: wz, type: b.name });
        }
        if (b.name === "lava") {
          lavaTiles.push({ x: wx, y: wy, z: wz });
        }
        if (b.name === "chest" || b.name === "trapped_chest") {
          lootChests.push({ x: wx, y: wy, z: wz });
        }

        // İlk katı yüzey: köprü mü, güvenli düzlük mü kontrol et
        if (isSolid(b)) {
          const above1 = bot.blockAt(new Vec3(wx, wy + 1, wz));
          const above2 = bot.blockAt(new Vec3(wx, wy + 2, wz));
          if (isPassable(above1) && isPassable(above2)) {
            // Altında 6+ blok boşluk varsa -> KÖPRÜ / TEHLİKELİ GEÇİT!
            let airBelow = 0;
            for (let d = 1; d <= 8; d++) {
              const below = bot.blockAt(new Vec3(wx, wy - d, wz));
              if (!below || below.name === "air" || below.name === "cave_air") airBelow++;
              else break;
            }
            if (airBelow >= 6) {
              bridges.push({ x: wx, y: wy + 1, z: wz });
            } else if (Math.abs(wy - origin.y) <= 4) {
              // Yanında lav yoksa güvenli PvP / doğuş noktası
              const n1 = bot.blockAt(new Vec3(wx + 1, wy, wz));
              const n2 = bot.blockAt(new Vec3(wx - 1, wy, wz));
              if (n1?.name !== "lava" && n2?.name !== "lava") {
                safeSpawns.push({ x: wx, y: wy + 1, z: wz });
              }
            }
          }
          break; // Bu (x,z) kolonu için en üst yüzeyi bulduk (aşağıdaki ganimet odasını da kontrol etmek için sadece büyük atlama yapma)
        }
      }
    }
  }

  // Tuzak merkezi hesapla
  let trapCenter = null;
  if (traps.length >= 2) {
    const ax = traps.reduce((s, p) => s + p.x, 0) / traps.length;
    const ay = traps.reduce((s, p) => s + p.y, 0) / traps.length;
    const az = traps.reduce((s, p) => s + p.z, 0) / traps.length;
    trapCenter = { x: Number(ax.toFixed(1)), y: Number(ay.toFixed(1)), z: Number(az.toFixed(1)), blocks: traps.length };
  }

  // Arazi tipini otomatik sınıflandır!
  let terrainClass = "OPEN_ARENA";
  if (trapCenter && bridges.length >= 12) terrainClass = "TRAPPVP_BRIDGE_CANYON";
  else if ((blockCounts.gold_block || 0) >= 20 && (blockCounts.diamond_block || 0) >= 4) terrainClass = "RICH_VS_POOR_VALLEY";
  else if ((blockCounts.quartz_bricks || 0) >= 40 || (blockCounts.red_nether_bricks || 0) >= 30) terrainClass = "GLADIATOR_PVP_COLOSSEUM";
  else if (lavaTiles.length >= 30) terrainClass = "LAVA_HAZARD_ARENA";

  // Aksiyon odak noktası
  const focus = trapCenter || { x: origin.x, y: origin.y + 1, z: origin.z };

  // Line-of-Sight açık, duvarın içine GİRMEYEN optimal sinematik kamera noktaları hesapla!
  const cameraPoints = [];
  for (let deg = 0; deg < 360; deg += 45) {
    const rad = (deg * Math.PI) / 180;
    const cx = Math.round(focus.x + Math.cos(rad) * 10);
    const cz = Math.round(focus.z + Math.sin(rad) * 10);
    const cy = Math.round(focus.y + 5);
    const camPos = { x: cx, y: cy, z: cz };
    const camBlock = bot.blockAt(new Vec3(cx, cy, cz));
    if (isPassable(camBlock) && hasLineOfSight(bot, camPos, focus)) {
      cameraPoints.push({ ...camPos, angle_deg: deg, clear_los: true });
    }
  }

  // Güvenli spawnlardan birbirine zıt 2 iyi başlangıç noktası seç
  const sortedSafe = safeSpawns.sort((a, b) => a.z - b.z);
  const actorSpawns = sortedSafe.length >= 2
    ? [sortedSafe[Math.floor(sortedSafe.length * 0.15)], sortedSafe[Math.floor(sortedSafe.length * 0.85)]]
    : [{ x: origin.x, y: origin.y, z: origin.z - 5 }, { x: origin.x, y: origin.y, z: origin.z + 5 }];

  return {
    zone_name: zoneName,
    terrain_class: terrainClass,
    scanned_at: new Date().toISOString(),
    origin: { x: origin.x, y: origin.y, z: origin.z },
    radius,
    focus_point: focus,
    trap_center: trapCenter,
    stats: {
      trap_blocks: traps.length,
      bridge_tiles: bridges.length,
      lava_hazards: lavaTiles.length,
      loot_chests: lootChests.length,
      safe_tiles: safeSpawns.length,
      clear_camera_angles: cameraPoints.length,
    },
    actor_spawns: actorSpawns,
    loot_chests: lootChests.slice(0, 8),
    camera_points: cameraPoints,
    avoid_lava_bbox: lavaTiles.length
      ? {
          minY: Math.min(...lavaTiles.map((p) => p.y)),
          maxY: Math.max(...lavaTiles.map((p) => p.y)),
          count: lavaTiles.length,
        }
      : null,
  };
}

async function main() {
  const opts = parseArgs();
  const bot = mineflayer.createBot({
    host: opts.host,
    port: opts.port,
    username: "QLineScout",
    version: opts.version,
    auth: "offline",
  });

  await new Promise((resolve, reject) => {
    const t = setTimeout(() => reject(new Error("QLineScout bağlanma zaman aşımı")), 20000);
    bot.once("spawn", () => {
      clearTimeout(t);
      resolve();
    });
    bot.on("error", reject);
  });

  await sleep(1800); // Chunk verilerinin tam gelmesi
  const profile = scanTerrain(bot, opts.radius, opts.zoneName);
  bot.quit();

  let store = { updated_at: "", zones: {} };
  if (fs.existsSync(OUT_FILE)) {
    try {
      store = JSON.parse(fs.readFileSync(OUT_FILE, "utf-8"));
    } catch {}
  }
  store.updated_at = new Date().toISOString();
  store.active_zone = opts.zoneName;
  store.zones[opts.zoneName] = profile;
  fs.mkdirSync(path.dirname(OUT_FILE), { recursive: true });
  fs.writeFileSync(OUT_FILE, JSON.stringify(store, null, 2), "utf-8");

  console.log(JSON.stringify({ ok: true, profile }, null, 2));
  process.exit(0);
}

main().catch((err) => {
  console.error(JSON.stringify({ ok: false, error: err.message }));
  process.exit(1);
});
