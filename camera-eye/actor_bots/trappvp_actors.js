#!/usr/bin/env node
/**
 * QLineMC Otonom Minecraft Aktör Bot Motoru (Mineflayer)
 * Test sunucusuna gerçek oyuncular gibi davranan 2 canlı aktör sokar:
 *   - ZenginPvP: Tam Netherite setle köprüde koşar, kılıç sallar, tuzağa düşer
 *   - TuzakciPRO: Karşı uçta shift-spam ile kışkırtır, tuzak açılınca zafer kutlar
 *
 * Kullanım:
 *   node trappvp_actors.js --host 127.0.0.1 --port 25565 --hold 35
 */

const mineflayer = require("mineflayer");

function parseArgs() {
  const args = process.argv.slice(2);
  const out = { host: "127.0.0.1", port: 25565, version: "1.21.4", hold: 30, play: true };
  for (let i = 0; i < args.length; i++) {
    if (args[i] === "--host") out.host = args[++i];
    else if (args[i] === "--port") out.port = Number(args[++i]);
    else if (args[i] === "--version") out.version = args[++i];
    else if (args[i] === "--hold") out.hold = Number(args[++i]);
    else if (args[i] === "--standby") out.play = false;
  }
  return out;
}

function sleep(ms) {
  return new Promise((r) => setTimeout(r, ms));
}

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
    const timer = setTimeout(() => reject(new Error(`${username} spawn timeout`)), 20000);
    bot.once("spawn", () => {
      clearTimeout(timer);
      console.log(`[ACTOR] ${username} sunucuya girdi!`, bot.entity.position);
      resolve(bot);
    });
    bot.on("kicked", (reason) => console.log(`[KICK] ${username}:`, reason));
    bot.on("error", (err) => console.error(`[ERR] ${username}:`, err.message));
  });
}

async function runScene() {
  const opts = parseArgs();
  console.log(`[SCENE] TrapPvP aktörleri bağlanıyor -> ${opts.host}:${opts.port} (${opts.version})`);

  const rich = await spawnActor("ZenginPvP", opts);
  await sleep(700);
  const trapper = await spawnActor("TuzakciPRO", opts);

  if (opts.play) {
    // 1. Kışkırtma (TuzakciPRO shift-spam + kol sallama)
    console.log("[SCENE] 1/3 — TuzakciPRO kışkırtıyor...");
    for (let i = 0; i < 6; i++) {
      trapper.setControlState("sneak", true);
      trapper.swingArm("right");
      await sleep(220);
      trapper.setControlState("sneak", false);
      await sleep(220);
    }

    // 2. ZenginPvP köprüden güneye (+Z) doğru son hız koşar ve kılıç sallar!
    console.log("[SCENE] 2/3 — ZenginPvP kılıç sallayarak tuzağa doğru koşuyor!");
    await rich.look(Math.PI, 0, true); // +Z yönü (köprü boyunca)
    rich.setControlState("sprint", true);
    rich.setControlState("forward", true);
    for (let i = 0; i < 12; i++) {
      rich.swingArm("right");
      await sleep(250);
    }
    rich.setControlState("forward", false);
    rich.setControlState("sprint", false);

    // 3. TuzakciPRO zafer zıplaması!
    console.log("[SCENE] 3/3 — TuzakciPRO zafer kutluyor!");
    for (let i = 0; i < 8; i++) {
      trapper.setControlState("jump", true);
      trapper.swingArm("right");
      await sleep(320);
      trapper.setControlState("jump", false);
      await sleep(220);
    }
  }

  console.log(`[SCENE] Aktörler ${opts.hold} saniye sahnede tutuluyor...`);
  await sleep(opts.hold * 1000);

  rich.quit();
  trapper.quit();
  console.log("[SCENE] Aktörler temizce ayrıldı.");
  process.exit(0);
}

runScene().catch((err) => {
  console.error("[SCENE ERROR]", err.message);
  process.exit(1);
});
