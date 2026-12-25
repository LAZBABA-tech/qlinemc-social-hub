#!/usr/bin/env node
/**
 * QLineMC Yeni Nesil Akıllı Minecraft Aktör Bot Sistemi (camera-eye/actor_bots/pro_actors.js)
 * Gerçek TrapPvP oyuncuları gibi davranır:
 *   - Canlı oyuncu göz teması (lookAt tracking)
 *   - Gerçekçi strafe (sağ-sol kaçış), W-tap ve jump-crit (zıplayarak kritik vuruş)
 *   - Koordinat duyarlı tuzak sinyali: Aktör tam köprü ortasındaki tuzağa bastığında
 *     stdout'a `EVENT:TRAP_TRIGGER` basar -> orkestratör tam o milisaniyede tuzağı patlatır!
 *   - 3 senaryo: bridge_trap | pvp_duel | ambush_3v1
 */

const mineflayer = require("mineflayer");

function parseArgs() {
  const args = process.argv.slice(2);
  const out = { host: "127.0.0.1", port: 25565, version: "1.21.4", scenario: "bridge_trap", hold: 20 };
  for (let i = 0; i < args.length; i++) {
    if (args[i] === "--host") out.host = args[++i];
    else if (args[i] === "--port") out.port = Number(args[++i]);
    else if (args[i] === "--version") out.version = args[++i];
    else if (args[i] === "--scenario") out.scenario = args[++i];
    else if (args[i] === "--hold") out.hold = Number(args[++i]);
  }
  return out;
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

function spawnActor(username, opts) {
  return new Promise((resolve, reject) => {
    const bot = mineflayer.createBot({
      host: opts.host,
      port: opts.port,
      username,
      version: opts.version,
      auth: "offline",
      hideErrors: false,
    });
    const timer = setTimeout(() => reject(new Error(`${username} spawn timeout`)), 22000);
    bot.once("spawn", () => {
      clearTimeout(timer);
      console.log(`EVENT:SPAWN:${username}`, flushSafe());
      resolve(bot);
    });
    bot.on("error", (e) => console.error(`[ERR ${username}]`, e.message));
  });
}

function flushSafe() {
  return "";
}

async function lookAtOther(bot, other) {
  if (!bot?.entity || !other?.entity) return;
  try {
    const tgt = other.entity.position.offset(0, 1.55, 0);
    await bot.lookAt(tgt, true);
  } catch {}
}

async function jumpCritStrike(bot, other, strikes = 3) {
  for (let i = 0; i < strikes; i++) {
    await lookAtOther(bot, other);
    bot.setControlState("jump", true);
    await sleep(160);
    bot.setControlState("jump", false);
    await sleep(110); // düşüş anı -> Minecraft kritik vuruş penceresi!
    bot.swingArm("right");
    await sleep(220);
  }
}

async function runBridgeTrap(rich, trapper) {
  console.log("EVENT:PHASE:BAIT");
  // 1. Tuzakçı yem koyup shift-spam + kılıç savurarak ZenginPvP'yi kışkırtır
  for (let i = 0; i < 5; i++) {
    await lookAtOther(trapper, rich);
    await lookAtOther(rich, trapper);
    trapper.setControlState("sneak", true);
    trapper.swingArm("right");
    await sleep(200);
    trapper.setControlState("sneak", false);
    await sleep(180);
  }

  console.log("EVENT:PHASE:CHARGE");
  // 2. ZenginPvP strafe + sprint + jump-crit ile köprüden saldırıya geçer!
  let trapFired = false;
  rich.setControlState("sprint", true);
  rich.setControlState("forward", true);

  for (let step = 0; step < 34; step++) {
    await lookAtOther(rich, trapper);
    await lookAtOther(trapper, rich);

    // Hafif gerçekçi strafe & kılıç sallama
    if (step % 6 === 0) rich.setControlState("left", true);
    if (step % 6 === 2) { rich.setControlState("left", false); rich.setControlState("right", true); }
    if (step % 6 === 4) rich.setControlState("right", false);
    if (step % 5 === 0) {
      rich.setControlState("jump", true);
      rich.swingArm("right");
      setTimeout(() => rich.setControlState("jump", false), 150);
    }

    // Tuzakçı geri adım atıp kaçıyormuş gibi yapar!
    if (step > 4 && step < 18) {
      trapper.setControlState("back", true);
    } else {
      trapper.setControlState("back", false);
    }

    // KOORDİNAT DUYARLI TETİKLEME: ZenginPvP köprü ortasındaki tuzak karesine (-2 <= z <= 2) girince ANINDA patlat!
    const pos = rich.entity?.position;
    if (!trapFired && pos && pos.z >= -2.4 && pos.z <= 2.4 && pos.y > -35) {
      trapFired = true;
      console.log(`EVENT:TRAP_TRIGGER:x=${pos.x.toFixed(1)},y=${pos.y.toFixed(1)},z=${pos.z.toFixed(1)}`);
      rich.setControlState("left", false);
      rich.setControlState("right", false);
      rich.setControlState("forward", false);
      rich.setControlState("sprint", false);
      break;
    }
    await sleep(130);
  }

  if (!trapFired) {
    console.log("EVENT:TRAP_TRIGGER:fallback");
  }
  rich.clearControlStates();
  trapper.clearControlStates();

  // 3. Tuzakçı çukurun kenarına yaklaşıp düşen ZenginPvP'ye bakarak zafer kutlar!
  console.log("EVENT:PHASE:VICTORY");
  for (let i = 0; i < 10; i++) {
    await lookAtOther(trapper, rich);
    trapper.setControlState("jump", i % 2 === 0);
    trapper.swingArm("right");
    await sleep(280);
  }
  trapper.clearControlStates();
}

async function runPvpDuel(rich, trapper) {
  console.log("EVENT:PHASE:DUEL_START");
  for (let round = 0; round < 3; round++) {
    rich.setControlState("sprint", true);
    rich.setControlState("forward", true);
    trapper.setControlState("sprint", true);
    trapper.setControlState("forward", true);
    await sleep(550);
    rich.clearControlStates();
    trapper.clearControlStates();
    await Promise.all([jumpCritStrike(rich, trapper, 3), jumpCritStrike(trapper, rich, 3)]);
    rich.setControlState("left", true);
    trapper.setControlState("right", true);
    await sleep(450);
    rich.clearControlStates();
    trapper.clearControlStates();
  }
  console.log("EVENT:TRAP_TRIGGER:duel_climax");
}

async function main() {
  const opts = parseArgs();
  const bots = [];
  try {
    const rich = await spawnActor("ZenginPvP", opts);
    bots.push(rich);
    await sleep(500);
    const trapper = await spawnActor("TuzakciPRO", opts);
    bots.push(trapper);

    if (opts.scenario === "ambush_3v1") {
      await sleep(400);
      const ally = await spawnActor("DestekPvP", opts);
      bots.push(ally);
    }

    // RCON'un zırhları giydirmesi için kısa bekleme
    await sleep(1400);

    if (opts.scenario === "pvp_duel") {
      await runPvpDuel(rich, trapper);
    } else {
      await runBridgeTrap(rich, trapper);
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
  console.error("[PRO_ACTORS_ERR]", err.message);
  process.exit(1);
});
