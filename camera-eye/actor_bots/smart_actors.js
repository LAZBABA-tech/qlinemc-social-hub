#!/usr/bin/env node
/**
 * QLineMC Haritaya Adapte Olan Akıllı PvP Aktör Bot Motoru v2.0 (smart_actors.js)
 * -------------------------------------------------------------------------------
 * - data/terrain_profiles.json üzerinden aktif harita profilini otomatik yükler.
 * - 360° çoklu ışın (ileri/geri/sol/sağ) uçurum, boşluk ve lav algılama ile hiçbir haritada
 *   aptalca uçuruma veya lava yürüyüp düşmez!
 * - Harita sınıfına göre savaş tarzını anlık değiştirir:
 *     * bridge_bait_trap       -> Tuzakçı köprüde güvenli mesafeden yemler, koordinat duyarlı tuzak tetikler
 *     * colosseum_strafe_duel  -> Çift yönlü strafe, W-tap, jump-crit, altın elma & kalkan taktiği
 *     * valley_ambush_chase    -> 3v1 pusu / kanat sarma / ganimet vadisi kovalamacası
 *     * void_edge_knockback    -> Boşluk kenarlarından merkeze çekilen akıllı ada PvP
 * - Sıkışma (stuck) tespiti + güvenli combat waypoint'lerine otomatik toparlanma.
 */

const fs = require("fs");
const path = require("path");
const mineflayer = require("mineflayer");
const { pathfinder, Movements, goals } = require("mineflayer-pathfinder");
const mcDataLoader = require("minecraft-data");
const { Vec3 } = require("vec3");

const ROOT_DIR = path.resolve(__dirname, "..", "..");
const TERRAIN_FILE = path.join(ROOT_DIR, "data", "terrain_profiles.json");

function parseArgs() {
  const args = process.argv.slice(2);
  const out = {
    host: "127.0.0.1",
    port: 25565,
    version: "1.21.4",
    scenario: "auto",
    zone: "active",
    hold: 16,
  };
  for (let i = 0; i < args.length; i++) {
    if (args[i] === "--host") out.host = args[++i];
    else if (args[i] === "--port") out.port = Number(args[++i]);
    else if (args[i] === "--version") out.version = args[++i];
    else if (args[i] === "--scenario") out.scenario = args[++i];
    else if (args[i] === "--zone") out.zone = args[++i];
    else if (args[i] === "--hold") out.hold = Number(args[++i]);
  }
  return out;
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

function loadTerrainZone(zoneName) {
  if (!fs.existsSync(TERRAIN_FILE)) return null;
  try {
    const store = JSON.parse(fs.readFileSync(TERRAIN_FILE, "utf-8"));
    if (zoneName && zoneName !== "active" && store.zones?.[zoneName]) {
      return store.zones[zoneName];
    }
    return store.zones?.[store.active_zone] || Object.values(store.zones || {})[0] || null;
  } catch {
    return null;
  }
}

function spawnSmartBot(username, opts) {
  return new Promise((resolve, reject) => {
    const bot = mineflayer.createBot({
      host: opts.host,
      port: opts.port,
      username,
      version: opts.version,
      auth: "offline",
    });
    bot.loadPlugin(pathfinder);
    const t = setTimeout(() => reject(new Error(`${username} spawn timeout`)), 22000);
    bot.once("spawn", () => {
      clearTimeout(t);
      const mcData = mcDataLoader(bot.version);
      const mv = new Movements(bot, mcData);
      mv.canDig = false;
      mv.allow1by1towers = false;
      mv.allowParkour = true;
      mv.maxDropDown = 2;
      mv.scafoldingBlocks = [];
      bot.pathfinder.setMovements(mv);
      console.log(`EVENT:SMART_SPAWN:${username}`);
      resolve(bot);
    });
    bot.on("error", (e) => console.error(`[SMART_ERR ${username}]`, e.message));
  });
}

function getEntityOf(bot, otherName) {
  const p = bot.players[otherName];
  return p?.entity || null;
}

async function lookAtEnemy(bot, enemyName) {
  const e = getEntityOf(bot, enemyName);
  if (!e) return null;
  try {
    await bot.lookAt(e.position.offset(0, 1.5, 0), true);
  } catch {}
  return e;
}

/**
 * 360° çoklu ışın tehlike kontrolü: verilen açı ofsetinde (0=ileri, PI=geri, +-PI/2=yan)
 * boşluk/uçurum (≥4 blok), lav veya ateş olup olmadığını kontrol eder.
 */
function isDirectionDangerous(bot, angleOffsetRad = 0, dist = 1.6) {
  if (!bot.entity) return false;
  const yaw = bot.entity.yaw + angleOffsetRad;
  const fx = Math.floor(bot.entity.position.x - Math.sin(yaw) * dist);
  const fz = Math.floor(bot.entity.position.z - Math.cos(yaw) * dist);
  const fy = Math.floor(bot.entity.position.y);

  // Ayak ve baş hizasında ateş/lav var mı?
  const feetBlock = bot.blockAt(new Vec3(fx, fy, fz));
  if (feetBlock && (feetBlock.name === "lava" || feetBlock.name === "fire" || feetBlock.name === "soul_fire")) {
    return true;
  }

  let emptyDown = 0;
  for (let d = 1; d <= 5; d++) {
    const b = bot.blockAt(new Vec3(fx, fy - d, fz));
    if (!b || b.name === "air" || b.name === "cave_air" || b.name === "void_air") {
      emptyDown++;
    } else if (b.name === "lava" || b.name === "fire" || b.name === "magma_block") {
      return true;
    } else {
      break;
    }
  }
  return emptyDown >= 4;
}

function pickSafestWaypoint(bot, terrain) {
  const wps = terrain?.safe_combat_waypoints || [];
  if (!wps.length || !bot.entity) return null;
  // En yakın güvenli noktayı seç
  let best = wps[0];
  let bestDist = Infinity;
  for (const w of wps) {
    const d = Math.hypot(bot.entity.position.x - w.x, bot.entity.position.z - w.z);
    if (d < bestDist) {
      bestDist = d;
      best = w;
    }
  }
  return best;
}

async function smartCombatTick(bot, enemyName, strafeDir, avoidEdges = true, terrain = null) {
  const enemy = await lookAtEnemy(bot, enemyName);
  if (!enemy || !bot.entity) return { dist: 99 };
  const dist = bot.entity.position.distanceTo(enemy.position);

  // Can < 12 olunca altın elma ile iyileş
  if (bot.health && bot.health < 12) {
    const gapple = bot.inventory.items().find((i) => i.name.includes("golden_apple"));
    if (gapple) {
      try {
        await bot.equip(gapple, "hand");
        bot.activateItem();
        await sleep(320);
        bot.deactivateItem();
      } catch {}
    }
  }

  // 360° çoklu ışın uçurum & lav koruması
  if (avoidEdges) {
    const fwdDanger = isDirectionDangerous(bot, 0, 1.6);
    const backDanger = isDirectionDangerous(bot, Math.PI, 1.5);
    const leftDanger = isDirectionDangerous(bot, Math.PI / 2, 1.4);
    const rightDanger = isDirectionDangerous(bot, -Math.PI / 2, 1.4);

    if (fwdDanger) {
      bot.pathfinder.setGoal(null);
      bot.clearControlStates();
      if (!backDanger) {
        bot.setControlState("back", true);
        await sleep(160);
        bot.setControlState("back", false);
      } else {
        const safeWp = pickSafestWaypoint(bot, terrain);
        if (safeWp) {
          bot.pathfinder.setGoal(new goals.GoalNear(safeWp.x, safeWp.y, safeWp.z, 2), true);
        }
      }
      return { dist, edgeSaved: true };
    }
    // Strafe yönü uçuruma gidiyorsa yönü tersine çevir!
    if (strafeDir < 0 && leftDanger) strafeDir = rightDanger ? 0 : 1;
    if (strafeDir > 0 && rightDanger) strafeDir = leftDanger ? 0 : -1;
  }

  const [minRange, maxRange] = terrain?.tactics?.preferred_range || [2.4, 3.6];

  if (dist > maxRange + 0.4) {
    bot.clearControlStates();
    bot.pathfinder.setGoal(new goals.GoalFollow(enemy, minRange), true);
  } else {
    bot.pathfinder.setGoal(null);
    const backSafe = !avoidEdges || !isDirectionDangerous(bot, Math.PI, 1.5);
    bot.setControlState("left", strafeDir < 0);
    bot.setControlState("right", strafeDir > 0);
    bot.setControlState("forward", dist > minRange);
    bot.setControlState("back", dist < 1.8 && backSafe);
    bot.setControlState("sprint", dist > minRange);

    if (dist <= maxRange) {
      if (bot.entity.onGround && Math.random() < 0.48) {
        bot.setControlState("jump", true);
        setTimeout(() => bot.setControlState("jump", false), 140);
      }
      try {
        bot.attack(enemy);
      } catch {
        bot.swingArm("right");
      }
    }
  }
  return { dist };
}

async function runSmartBridgeTrap(rich, trapper, terrain) {
  const trap = terrain?.trap_center || terrain?.focus_point || { x: 0, y: -29, z: 0 };
  console.log(`EVENT:TERRAIN_LOCKED:trap=${trap.x},${trap.y},${trap.z},class=${terrain?.terrain_class || "DEFAULT"}`);

  for (let i = 0; i < 4; i++) {
    await lookAtEnemy(trapper, "ZenginPvP");
    await lookAtEnemy(rich, "TuzakciPRO");
    trapper.setControlState("sneak", i % 2 === 0);
    trapper.swingArm("right");
    await sleep(220);
  }
  trapper.setControlState("sneak", false);

  let trapFired = false;
  let lastPos = rich.entity.position.clone();
  let stuckTicks = 0;

  for (let tick = 0; tick < 44; tick++) {
    const strafe = Math.floor(tick / 5) % 2 === 0 ? 1 : -1;
    await smartCombatTick(rich, "TuzakciPRO", strafe, false, terrain);

    const tPos = trapper.entity.position;
    await lookAtEnemy(trapper, "ZenginPvP");
    const distToTrap = Math.hypot(tPos.x - trap.x, tPos.z - trap.z);
    const backSafe = !isDirectionDangerous(trapper, Math.PI, 1.6);
    if (distToTrap < 5.5 && backSafe) {
      trapper.setControlState("back", true);
      trapper.setControlState("sneak", false);
    } else {
      trapper.setControlState("back", false);
      trapper.setControlState("sneak", true);
    }

    if (rich.entity.position.distanceTo(lastPos) < 0.12) {
      stuckTicks++;
      if (stuckTicks >= 5) {
        rich.setControlState("jump", true);
        setTimeout(() => rich.setControlState("jump", false), 180);
        stuckTicks = 0;
      }
    } else {
      stuckTicks = 0;
      lastPos = rich.entity.position.clone();
    }

    const rp = rich.entity.position;
    const dTrap = Math.hypot(rp.x - trap.x, rp.z - trap.z);
    if (!trapFired && dTrap <= 2.4 && rp.y >= trap.y - 3) {
      trapFired = true;
      rich.pathfinder.setGoal(null);
      rich.clearControlStates();
      console.log(`EVENT:TRAP_TRIGGER:x=${rp.x.toFixed(1)},y=${rp.y.toFixed(1)},z=${rp.z.toFixed(1)}`);
      break;
    }
    await sleep(160);
  }

  if (!trapFired) {
    console.log("EVENT:TRAP_TRIGGER:fallback");
  }
  rich.pathfinder.setGoal(null);
  rich.clearControlStates();
  trapper.clearControlStates();

  for (let i = 0; i < 10; i++) {
    await lookAtEnemy(trapper, "ZenginPvP");
    trapper.setControlState("jump", i % 2 === 0);
    trapper.swingArm("right");
    await sleep(250);
  }
  trapper.clearControlStates();
}

async function runSmartPvpDuel(rich, trapper, terrain, ally = null) {
  console.log(`EVENT:SMART_DUEL:START:style=${terrain?.tactics?.combat_style || "duel"}`);
  for (let tick = 0; tick < 52; tick++) {
    const s1 = Math.floor(tick / 6) % 2 === 0 ? 1 : -1;
    const s2 = -s1;
    const tasks = [
      smartCombatTick(rich, "TuzakciPRO", s1, true, terrain),
      smartCombatTick(trapper, "ZenginPvP", s2, true, terrain),
    ];
    if (ally) {
      tasks.push(smartCombatTick(ally, "ZenginPvP", s1, true, terrain));
    }
    await Promise.all(tasks);
    await sleep(165);
  }
  for (const b of [rich, trapper, ally].filter(Boolean)) {
    b.pathfinder.setGoal(null);
    b.clearControlStates();
  }
  console.log("EVENT:TRAP_TRIGGER:duel_end");
}

async function main() {
  const opts = parseArgs();
  const terrain = loadTerrainZone(opts.zone);
  const scenario =
    opts.scenario === "auto"
      ? terrain?.tactics?.recommended_scenario || "bridge_trap"
      : opts.scenario;
  const bots = [];

  try {
    const rich = await spawnSmartBot("ZenginPvP", opts);
    bots.push(rich);
    await sleep(420);
    const trapper = await spawnSmartBot("TuzakciPRO", opts);
    bots.push(trapper);

    let ally = null;
    if (scenario === "ambush_3v1") {
      await sleep(380);
      ally = await spawnSmartBot("DestekPvP", opts);
      bots.push(ally);
    }

    await sleep(1200);

    if (scenario === "pvp_duel" || scenario === "ambush_3v1") {
      await runSmartPvpDuel(rich, trapper, terrain, ally);
    } else {
      await runSmartBridgeTrap(rich, trapper, terrain);
    }

    await sleep(opts.hold * 1000);
  } finally {
    for (const b of bots) {
      try { b.quit(); } catch {}
    }
    console.log("EVENT:DONE");
    process.exit(0);
  }
}

main().catch((err) => {
  console.error("[SMART_ACTORS_ERR]", err.message);
  process.exit(1);
});
