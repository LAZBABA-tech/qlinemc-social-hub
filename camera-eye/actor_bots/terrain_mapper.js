#!/usr/bin/env node
/**
 * QLineMC Evrensel 3D Harita Adaptasyon & Arazi Tanımlama Motoru v2.0
 * (camera-eye/actor_bots/terrain_mapper.js)
 * -------------------------------------------------------------------------------------
 * Herhangi bir Minecraft sunucusuna (yerel test stüdyosu veya gerçek play.qlinemc.net)
 * QLineScout botuyla bağlanır, etrafındaki 3D blok dünyasını tarar ve haritaya tam adapte olur:
 *   1. Çoklu Harita Sınıflandırma (TRAPPVP_BRIDGE_CANYON, GLADIATOR_PVP_COLOSSEUM,
 *      RICH_VS_POOR_VALLEY, SKY_ISLAND_VOID, TOWER_PARKOUR, LAVA_HAZARD_ARENA, OPEN_PVP_ARENA)
 *   2. Tuzak Noktaları (sticky_piston / redstone_wire / pressure_plate / tripwire kümeleri)
 *   3. Tehlike Isı Haritası (lav havuzları, ateş, ≥6 blok uçurum/void kenarları)
 *   4. Güvenli PvP Savaş Noktaları (safe_combat_waypoints) + Çatışma Tavan/Zemin Profili
 *   5. Sıralı Sinematik Kamera Spline Keyframe'leri (Line-of-Sight açık, duvar dışı açılar)
 *   6. Panelde canlı çizim için 27×27 Top-Down Radar Grid (`radar_grid`)
 *
 * Çıktı: `data/terrain_profiles.json`
 */

const fs = require("fs");
const path = require("path");
const mineflayer = require("mineflayer");
const { Vec3 } = require("vec3");

const ROOT_DIR = path.resolve(__dirname, "..", "..");
const OUT_FILE = path.join(ROOT_DIR, "data", "terrain_profiles.json");

function parseArgs() {
  const args = process.argv.slice(2);
  const out = {
    host: "127.0.0.1",
    port: 25565,
    version: "1.21.4",
    radius: 26,
    zoneName: "active_zone",
    botName: "QLineScout",
    delay: 2400,
  };
  for (let i = 0; i < args.length; i++) {
    if (args[i] === "--host") out.host = args[++i];
    else if (args[i] === "--port") out.port = Number(args[++i]);
    else if (args[i] === "--version") out.version = args[++i];
    else if (args[i] === "--radius") out.radius = Number(args[++i]);
    else if (args[i] === "--zone") out.zoneName = args[++i];
    else if (args[i] === "--bot") out.botName = args[++i];
    else if (args[i] === "--delay") out.delay = Number(args[++i]);
  }
  return out;
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

function isSolid(b) {
  return (
    b &&
    b.boundingBox === "block" &&
    !b.name.includes("air") &&
    !b.name.includes("water") &&
    !b.name.includes("lava") &&
    !b.name.includes("fire")
  );
}

function isPassable(b) {
  return (
    !b ||
    b.name === "air" ||
    b.name === "cave_air" ||
    b.name === "void_air" ||
    b.name === "snow" ||
    b.name.includes("pressure_plate") ||
    b.name === "redstone_wire" ||
    b.name.includes("carpet") ||
    b.name.includes("tripwire") ||
    b.name.includes("torch") ||
    b.name.includes("lantern")
  );
}

function isHazardBlock(b) {
  if (!b) return false;
  return b.name === "lava" || b.name === "fire" || b.name === "soul_fire" || b.name === "magma_block" || b.name === "cactus";
}

function isTrapBlock(b) {
  if (!b) return false;
  return (
    b.name === "sticky_piston" ||
    b.name === "piston" ||
    b.name.includes("pressure_plate") ||
    b.name === "redstone_wire" ||
    b.name === "tripwire_hook" ||
    b.name === "tnt"
  );
}

function hasLineOfSight(bot, from, to) {
  const steps = 18;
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

function computeYawPitch(from, to) {
  const dx = to.x - from.x;
  const dy = to.y - from.y;
  const dz = to.z - from.z;
  const horiz = Math.hypot(dx, dz) || 0.001;
  const yaw = ((-Math.atan2(dx, dz) * 180) / Math.PI + 360) % 360;
  const pitch = (-Math.atan2(dy, horiz) * 180) / Math.PI;
  return { yaw: Number(yaw.toFixed(1)), pitch: Number(pitch.toFixed(1)) };
}

function pickSpreadWaypoints(points, count = 8) {
  if (points.length <= count) return points;
  const picked = [];
  const step = Math.max(1, Math.floor(points.length / count));
  for (let i = 0; i < points.length && picked.length < count; i += step) {
    picked.push(points[i]);
  }
  return picked;
}

function buildTactics(terrainClass, hasTrap) {
  switch (terrainClass) {
    case "TRAPPVP_BRIDGE_CANYON":
      return {
        combat_style: "bridge_bait_trap",
        recommended_scenario: "bridge_trap",
        recommended_cam_path: "trappvp",
        avoid_edges_attacker: false,
        avoid_edges_defender: true,
        preferred_range: [2.2, 3.6],
        summary_tr: "Dar köprü & gizli tuzak haritası: Tuzakçı kenar kilidiyle yemler, saldırgan köprü ekseninde baskı kurar.",
      };
    case "GLADIATOR_PVP_COLOSSEUM":
      return {
        combat_style: "colosseum_strafe_duel",
        recommended_scenario: "pvp_duel",
        recommended_cam_path: "duel",
        avoid_edges_attacker: true,
        avoid_edges_defender: true,
        preferred_range: [2.4, 3.5],
        summary_tr: "Geniş düello arenası: Çift yönlü dairesel strafe, W-tap ve jump-crit komboları optimize edildi.",
      };
    case "RICH_VS_POOR_VALLEY":
      return {
        combat_style: "valley_ambush_chase",
        recommended_scenario: "ambush_3v1",
        recommended_cam_path: "richpoor",
        avoid_edges_attacker: true,
        avoid_edges_defender: true,
        preferred_range: [2.5, 4.0],
        summary_tr: "Hikaye & malikane vadisi: Ganimet odaklı kovalama, 3v1 pusu ve geniş açılı sinematik takip aktif.",
      };
    case "SKY_ISLAND_VOID":
      return {
        combat_style: "void_edge_knockback",
        recommended_scenario: hasTrap ? "bridge_trap" : "pvp_duel",
        recommended_cam_path: "orbit",
        avoid_edges_attacker: true,
        avoid_edges_defender: true,
        preferred_range: [2.0, 3.2],
        summary_tr: "Uçurum/ada haritası: 360° boşluk koruması maksimumda, merkez hakimiyeti ve knockback savunması aktif.",
      };
    case "TOWER_PARKOUR":
      return {
        combat_style: "vertical_chase",
        recommended_scenario: "pvp_duel",
        recommended_cam_path: "dive",
        avoid_edges_attacker: true,
        avoid_edges_defender: true,
        preferred_range: [2.2, 3.4],
        summary_tr: "Dikey kule / parkur haritası: Yüksek irtifa düşüş koruması ve dikey dalış kamera yolu seçildi.",
      };
    default:
      return {
        combat_style: hasTrap ? "bridge_bait_trap" : "open_skirmish",
        recommended_scenario: hasTrap ? "bridge_trap" : "pvp_duel",
        recommended_cam_path: "orbit",
        avoid_edges_attacker: true,
        avoid_edges_defender: true,
        preferred_range: [2.4, 3.6],
        summary_tr: "Açık PvP arenası: Adaptif engelden kaçınma, güvenli rota noktaları ve 360° orbit kamera aktif.",
      };
  }
}

function scanTerrain(bot, radius, zoneName, host, port) {
  const origin = bot.entity.position.floored();
  const traps = [];
  const lavaTiles = [];
  const voidColumns = [];
  const bridges = [];
  const safeSpawns = [];
  const lootChests = [];
  const groundYs = [];
  const blockCounts = {};

  const minY = Math.max(-62, origin.y - 34);
  const maxY = Math.min(220, origin.y + 22);

  // 27x27 top-down radar grid (step = 2 blocks when radius=26)
  const gridSize = 27;
  const gridStep = Math.max(1, Math.round((radius * 2) / (gridSize - 1)));
  const halfGrid = Math.floor(gridSize / 2);
  const radarGrid = Array.from({ length: gridSize }, () => Array(gridSize).fill("V"));

  for (let dx = -radius; dx <= radius; dx++) {
    for (let dz = -radius; dz <= radius; dz++) {
      const wx = origin.x + dx;
      const wz = origin.z + dz;
      let foundSurface = false;
      let colCell = "V";

      for (let wy = maxY; wy >= minY; wy--) {
        const b = bot.blockAt(new Vec3(wx, wy, wz));
        if (!b || b.name === "air" || b.name === "cave_air" || b.name === "void_air") continue;

        blockCounts[b.name] = (blockCounts[b.name] || 0) + 1;

        if (isTrapBlock(b)) {
          traps.push({ x: wx, y: wy, z: wz, type: b.name });
          colCell = "T";
        }
        if (isHazardBlock(b)) {
          lavaTiles.push({ x: wx, y: wy, z: wz, type: b.name });
          if (colCell !== "T") colCell = "L";
        }
        if (b.name === "chest" || b.name === "trapped_chest" || b.name === "barrel" || b.name === "ender_chest") {
          lootChests.push({ x: wx, y: wy, z: wz });
          if (colCell === "V") colCell = "C";
        }

        if (!foundSurface && isSolid(b)) {
          const above1 = bot.blockAt(new Vec3(wx, wy + 1, wz));
          const above2 = bot.blockAt(new Vec3(wx, wy + 2, wz));

          // Tavan/kemer bloklarını atlayıp oyuncu seviyesine yakın gerçek yürüyüş zeminini bul!
          if (wy > origin.y + 7 && !(isPassable(above1) && isPassable(above2))) {
            continue;
          }
          foundSurface = true;
          groundYs.push(wy);

          if (isPassable(above1) && isPassable(above2)) {
            let airBelow = 0;
            for (let d = 1; d <= 8; d++) {
              const below = bot.blockAt(new Vec3(wx, wy - d, wz));
              if (!below || below.name === "air" || below.name === "cave_air" || below.name === "void_air") {
                airBelow++;
              } else {
                break;
              }
            }
            if (airBelow >= 5) {
              bridges.push({ x: wx, y: wy + 1, z: wz });
              if (colCell === "V") colCell = "B";
            } else if (Math.abs(wy - origin.y) <= 5) {
              const neighbors = [
                bot.blockAt(new Vec3(wx + 1, wy, wz)),
                bot.blockAt(new Vec3(wx - 1, wy, wz)),
                bot.blockAt(new Vec3(wx, wy, wz + 1)),
                bot.blockAt(new Vec3(wx, wy, wz - 1)),
              ];
              const safeFromHazard = neighbors.every((nb) => !isHazardBlock(nb));
              if (safeFromHazard) {
                safeSpawns.push({ x: wx, y: wy + 1, z: wz });
                if (colCell === "V") colCell = "S";
              } else if (colCell === "V") {
                colCell = "L";
              }
            } else if (wy > origin.y + 5) {
              if (colCell === "V") colCell = "W";
            } else if (colCell === "V") {
              colCell = "V";
            }
          } else {
            if (colCell === "V") colCell = "W";
          }
          // Yüzeyin altındaki tuzak, sandık ve imza bloklarını da yakalamak için 6 blok daha tara
          for (let sub = 1; sub <= 6; sub++) {
            const sb = bot.blockAt(new Vec3(wx, wy - sub, wz));
            if (!sb || sb.name === "air" || sb.name === "cave_air") continue;
            blockCounts[sb.name] = (blockCounts[sb.name] || 0) + 1;
            if (isTrapBlock(sb)) {
              traps.push({ x: wx, y: wy - sub, z: wz, type: sb.name });
              colCell = "T";
            } else if (isHazardBlock(sb) && colCell === "V") {
              lavaTiles.push({ x: wx, y: wy - sub, z: wz, type: sb.name });
              colCell = "L";
            }
          }
          break;
        }
      }

      if (!foundSurface) {
        voidColumns.push({ x: wx, z: wz });
      }

      const gx = Math.round(dx / gridStep) + halfGrid;
      const gz = Math.round(dz / gridStep) + halfGrid;
      if (gx >= 0 && gx < gridSize && gz >= 0 && gz < gridSize) {
        const prio = { T: 6, C: 5, L: 4, B: 3, S: 2, W: 1, V: 0 };
        if ((prio[colCell] || 0) >= (prio[radarGrid[gz][gx]] || 0)) {
          radarGrid[gz][gx] = colCell;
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
    trapCenter = {
      x: Number(ax.toFixed(1)),
      y: Number(ay.toFixed(1)),
      z: Number(az.toFixed(1)),
      blocks: traps.length,
    };
  }

  // Zemin yükseklik profili
  groundYs.sort((a, b) => a - b);
  const minGroundY = groundYs.length ? groundYs[0] : origin.y;
  const medianGroundY = groundYs.length ? groundYs[Math.floor(groundYs.length / 2)] : origin.y;
  const maxGroundY = groundYs.length ? groundYs[groundYs.length - 1] : origin.y;
  const ySpread = maxGroundY - minGroundY;

  // Evrensel arazi sınıflandırma
  const totalCols = (radius * 2 + 1) * (radius * 2 + 1);
  const voidRatio = voidColumns.length / Math.max(1, totalCols);
  let terrainClass = "OPEN_PVP_ARENA";

  const hasPistonTrap = traps.some((t) => t.type.includes("piston") || t.type === "redstone_wire");
  if ((trapCenter && (hasPistonTrap || traps.length >= 6)) && bridges.length >= 10) {
    terrainClass = "TRAPPVP_BRIDGE_CANYON";
  } else if ((blockCounts.gold_block || 0) >= 18 && (blockCounts.diamond_block || 0) >= 6) {
    terrainClass = "RICH_VS_POOR_VALLEY";
  } else if ((blockCounts.quartz_bricks || 0) >= 35 || (blockCounts.red_nether_bricks || 0) >= 25 || (blockCounts.polished_blackstone_bricks || 0) >= 60) {
    terrainClass = "GLADIATOR_PVP_COLOSSEUM";
  } else if (voidRatio > 0.35 && safeSpawns.length >= 15) {
    terrainClass = "SKY_ISLAND_VOID";
  } else if (ySpread >= 18 && bridges.length >= 6) {
    terrainClass = "TOWER_PARKOUR";
  } else if (lavaTiles.length >= 25) {
    terrainClass = "LAVA_HAZARD_ARENA";
  }

  const focus = trapCenter
    ? { x: trapCenter.x, y: Number((trapCenter.y + 2.2).toFixed(1)), z: trapCenter.z }
    : { x: origin.x, y: medianGroundY + 2, z: origin.z };
  const tactics = buildTactics(terrainClass, Boolean(trapCenter && hasPistonTrap));

  // Çoklu yarıçap ve yükseklikte Line-of-Sight açık, duvar dışı sinematik kamera noktaları
  const cameraPoints = [];
  const ringConfigs = [
    { r: 9, dy: 4 },
    { r: 12, dy: 6 },
    { r: 7, dy: 2 },
  ];
  for (let deg = 0; deg < 360; deg += 30) {
    const rad = (deg * Math.PI) / 180;
    for (const rc of ringConfigs) {
      const cx = Math.round(focus.x + Math.cos(rad) * rc.r);
      const cz = Math.round(focus.z + Math.sin(rad) * rc.r);
      const cy = Math.round(focus.y + rc.dy);
      const camPos = { x: cx, y: cy, z: cz };
      const camBlock = bot.blockAt(new Vec3(cx, cy, cz));
      const camHead = bot.blockAt(new Vec3(cx, cy + 1, cz));
      if (isPassable(camBlock) && isPassable(camHead) && hasLineOfSight(bot, camPos, focus)) {
        const angles = computeYawPitch(camPos, focus);
        cameraPoints.push({ ...camPos, ...angles, angle_deg: deg, radius: rc.r, clear_los: true });
        break;
      }
    }
  }

  // Radar üzerine kamera noktalarını işaretle (tuzak/sandık ezilmeden)
  for (const cp of cameraPoints) {
    const gx = Math.round((cp.x - origin.x) / gridStep) + halfGrid;
    const gz = Math.round((cp.z - origin.z) / gridStep) + halfGrid;
    if (gx >= 0 && gx < gridSize && gz >= 0 && gz < gridSize) {
      if (radarGrid[gz][gx] === "V" || radarGrid[gz][gx] === "W" || radarGrid[gz][gx] === "S") {
        radarGrid[gz][gx] = "K";
      }
    }
  }

  // Güvenli spawnlardan birbirine zıt 2 başlangıç noktası + 8 savaş/devriye waypoint'i
  const sortedSafe = [...safeSpawns].sort((a, b) => a.z - b.z || a.x - b.x);
  const actorSpawns =
    sortedSafe.length >= 2
      ? [
          sortedSafe[Math.floor(sortedSafe.length * 0.14)],
          sortedSafe[Math.floor(sortedSafe.length * 0.86)],
        ]
      : [
          { x: origin.x, y: origin.y, z: origin.z - 5 },
          { x: origin.x, y: origin.y, z: origin.z + 5 },
        ];
  const safeCombatWaypoints = pickSpreadWaypoints(sortedSafe, 8);

  return {
    version: "2.0",
    zone_name: zoneName,
    server: `${host}:${port}`,
    terrain_class: terrainClass,
    scanned_at: new Date().toISOString(),
    origin: { x: origin.x, y: origin.y, z: origin.z },
    radius,
    focus_point: focus,
    trap_center: trapCenter,
    height_profile: {
      min_ground_y: minGroundY,
      median_ground_y: medianGroundY,
      max_ground_y: maxGroundY,
      y_spread: ySpread,
    },
    tactics,
    stats: {
      trap_blocks: traps.length,
      bridge_tiles: bridges.length,
      lava_hazards: lavaTiles.length,
      void_columns: voidColumns.length,
      loot_chests: lootChests.length,
      safe_tiles: safeSpawns.length,
      clear_camera_angles: cameraPoints.length,
    },
    actor_spawns: actorSpawns,
    safe_combat_waypoints: safeCombatWaypoints,
    loot_chests: lootChests.slice(0, 8),
    camera_points: cameraPoints,
    radar: {
      size: gridSize,
      step: gridStep,
      rows: radarGrid.map((r) => r.join("")),
      legend: {
        S: "Güvenli Zemin",
        B: "Köprü / Geçit",
        T: "Tuzak / Redstone",
        L: "Lav / Tehlike",
        C: "Ganimet Sandığı",
        K: "Açık Kamera Noktası",
        W: "Duvar / Yapı",
        V: "Boşluk / Uçurum",
      },
    },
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
    username: opts.botName,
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

  await sleep(opts.delay);
  const profile = scanTerrain(bot, opts.radius, opts.zoneName, opts.host, opts.port);
  bot.quit();

  let store = { updated_at: "", active_zone: opts.zoneName, zones: {} };
  if (fs.existsSync(OUT_FILE)) {
    try {
      store = JSON.parse(fs.readFileSync(OUT_FILE, "utf-8"));
    } catch {}
  }
  store.updated_at = new Date().toISOString();
  store.active_zone = opts.zoneName;
  store.zones = store.zones || {};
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
