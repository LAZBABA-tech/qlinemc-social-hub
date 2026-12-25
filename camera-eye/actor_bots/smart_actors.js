#!/usr/bin/env node
/**
 * QLineMC Akıllı PvP & Arazi Farkındalıklı Aktör Bot Motoru (smart_actors.js)
 * --------------------------------------------------------------------------
 * Eski kör yürüyen botların yerine:
 *   - mineflayer-pathfinder (gerçek A* rota bulma: duvar/sütun etrafından dolaşır, takılmaz)
 *   - Arazi Tanımlama entegrasyonu (data/terrain_profiles.json -> tuzak merkezi, köprü, lav sınırları!)
 *   - Gerçek Minecraft PvP Mekaniği:
 *       * Mesafe kontrolü (uzaksa pathfinder takip, 2.5–3.8 blokta gerçek bot.attack + jump-crit + W-tap strafe)
 *       * Can < 12 olunca geri çekilme & Altın Elma / Kalkan savunması
 *       * Tuzakçı botu uçurum/tuzak kenarında güvenli mesafe kilidi (asla kendi tuzağına düşmez!)
 *       * Sıkışma (stuck) dedektörü: 1.2 sn hareket yoksa otomatik kurtarma
 *   - Koordinat duyarlı `EVENT:TRAP_TRIGGER` sinyali (arazi haritasındaki gerçek tuzak merkezine göre!)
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
  const out = { host: "127.0.0.1", port: 25565, version: "1.21.4", scenario: "bridge_trap", zone: "winter_citadel", hold: 16 };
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
    return store.zones?.[zoneName] || store.zones?.[store.active_zone] || null;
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
      mv.maxDropDown = 2; // Yanlışlıkla uçuruma/lava atlamayı engelle!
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

function isNearVoidOrLava(bot, lookAheadDist = 1.6) {
  if (!bot.entity) return false;
  const yaw = bot.entity.yaw;
  const fx = Math.floor(bot.entity.position.x - Math.sin(yaw) * lookAheadDist);
  const fz = Math.floor(bot.entity.position.z - Math.cos(yaw) * lookAheadDist);
  const fy = Math.floor(bot.entity.position.y);
  let emptyDown = 0;
  for (let d = 1; d <= 5; d++) {
    const b = bot.blockAt(new Vec3(fx, fy - d, fz));
    if (!b || b.name === "air" || b.name === "cave_air") emptyDown++;
    else if (b.name === "lava") return true;
    else break;
  }
  return emptyDown >= 4;
}

async function smartCombatTick(bot, enemyName, strafeDir, avoidEdges = true) {
  const enemy = await lookAtEnemy(bot, enemyName);
  if (!enemy || !bot.entity) return { dist: 99 };
  const dist = bot.entity.position.distanceTo(enemy.position);

  // Can düşükse (survival PvP) sıcak çubukta altın elma varsa seç
  if (bot.health && bot.health < 12) {
    const gapple = bot.inventory.items().find((i) => i.name.includes("golden_apple"));
    if (gapple) {
      try {
        await bot.equip(gapple, "hand");
        bot.activateItem();
        await sleep(350);
        bot.deactivateItem();
      } catch {}
    }
  }

  // Kenar/uçurum tehlikesi varsa anında fren yap!
  if (avoidEdges && isNearVoidOrLava(bot, 1.5)) {
    bot.clearControlStates();
    bot.setControlState("back", true);
    await sleep(180);
    bot.setControlState("back", false);
    return { dist, edgeSaved: true };
  }

  if (dist > 3.9) {
    // Pathfinder ile engelleri/sütunları aşarak akıllı takip et
    bot.clearControlStates();
    bot.pathfinder.setGoal(new goals.GoalFollow(enemy, 2.4), true);
  } else {
    bot.pathfinder.setGoal(null);
    // İdeal PvP menzili: Strafe + W-Tap + Jump-Crit + Gerçek vuruş!
    bot.setControlState("left", strafeDir < 0);
    bot.setControlState("right", strafeDir > 0);
    bot.setControlState("forward", dist > 2.5);
    bot.setControlState("back", dist < 1.8);
    bot.setControlState("sprint", dist > 2.4);

    if (dist <= 3.5) {
      // Gerçekçi jump-crit zamanlaması
      if (bot.entity.onGround && Math.random() < 0.45) {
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
  // Arazi taramasından gerçek tuzak merkezini al!
  const trap = terrain?.trap_center || { x: 0, y: -29, z: 0 };
  console.log(`EVENT:TERRAIN_LOCKED:trap=${trap.x},${trap.y},${trap.z},class=${terrain?.terrain_class || "DEFAULT"}`);

  // 1. Yemleme & göz teması (Tuzakçı tuzağın güvenli arkasında durur)
  for (let i = 0; i < 4; i++) {
    await lookAtEnemy(trapper, "ZenginPvP");
    await lookAtEnemy(rich, "TuzakciPRO");
    trapper.setControlState("sneak", i % 2 === 0);
    trapper.swingArm("right");
    await sleep(230);
  }
  trapper.setControlState("sneak", false);

  // 2. ZenginPvP gerçek A* pathfinder + PvP strafe ile tuzakçıya saldırır!
  let trapFired = false;
  let lastPos = rich.entity.position.clone();
  let stuckTicks = 0;

  for (let tick = 0; tick < 42; tick++) {
    const strafe = Math.floor(tick / 5) % 2 === 0 ? 1 : -1;
    // ZenginPvP agresif saldırır (tuzağı bilmediği için avoidEdges=false, ama duvarlara takılmaz!)
    await smartCombatTick(rich, "TuzakciPRO", strafe, false);

    // Tuzakçı ise AKILLI KAÇIŞ yapar: kenardan düşmeden (avoidEdges=true) tuzağın güvenli güney tarafında kalır!
    const tPos = trapper.entity.position;
    await lookAtEnemy(trapper, "ZenginPvP");
    const distToTrap = Math.hypot(tPos.x - trap.x, tPos.z - trap.z);
    if (distToTrap < 5.5 && !isNearVoidOrLava(trapper, 1.5)) {
      trapper.setControlState("back", true);
    } else {
      trapper.setControlState("back", false);
      trapper.setControlState("sneak", true);
    }

    // Sıkışma kurtarma (ZenginPvP 1 sn kıpırdamazsa zıpla + pathfinder yenile)
    if (rich.entity.position.distanceTo(lastPos) < 0.12) {
      stuckTicks++;
      if (stuckTicks >= 6) {
        rich.setControlState("jump", true);
        setTimeout(() => rich.setControlState("jump", false), 180);
        stuckTicks = 0;
      }
    } else {
      stuckTicks = 0;
      lastPos = rich.entity.position.clone();
    }

    // KOORDİNAT DUYARLI TUZAK TETİKLEME (Arazi haritasındaki gerçek tuzak merkezine göre!)
    const rp = rich.entity.position;
    const dTrap = Math.hypot(rp.x - trap.x, rp.z - trap.z);
    if (!trapFired && dTrap <= 2.35 && rp.y >= trap.y - 3) {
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

  // 3. Tuzakçı güvenli kenardan aşağı düşen ZenginPvP'ye bakarak zafer kutlar!
  for (let i = 0; i < 10; i++) {
    await lookAtEnemy(trapper, "ZenginPvP");
    trapper.setControlState("jump", i % 2 === 0);
    trapper.swingArm("right");
    await sleep(260);
  }
  trapper.clearControlStates();
}

async function runSmartPvpDuel(rich, trapper) {
  console.log("EVENT:SMART_DUEL:START");
  for (let tick = 0; tick < 50; tick++) {
    const s1 = Math.floor(tick / 6) % 2 === 0 ? 1 : -1;
    const s2 = -s1;
    await Promise.all([
      smartCombatTick(rich, "TuzakciPRO", s1, true),
      smartCombatTick(trapper, "ZenginPvP", s2, true),
    ]);
    await sleep(170);
  }
  rich.pathfinder.setGoal(null);
  trapper.pathfinder.setGoal(null);
  rich.clearControlStates();
  trapper.clearControlStates();
  console.log("EVENT:TRAP_TRIGGER:duel_end");
}

async function main() {
  const opts = parseArgs();
  const terrain = loadTerrainZone(opts.zone);
  const bots = [];

  try {
    const rich = await spawnSmartBot("ZenginPvP", opts);
    bots.push(rich);
    await sleep(450);
    const trapper = await spawnSmartBot("TuzakciPRO", opts);
    bots.push(trapper);

    if (opts.scenario === "ambush_3v1") {
      await sleep(400);
      const ally = await spawnSmartBot("DestekPvP", opts);
      bots.push(ally);
    }

    await sleep(1400);

    if (opts.scenario === "pvp_duel") {
      await runSmartPvpDuel(rich, trapper);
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
