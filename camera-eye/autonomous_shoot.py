#!/usr/bin/env python3
"""
QLineMC %100 OTONOM (Sıfır İnsan) Minecraft Çekim & Kurgu Orkestratörü
1. PrismLauncher'ı Offline kamera profiliyle (--profile zenginadamlar --server 127.0.0.1:25565) başlatır.
2. RCON üzerinden kamera hesabı sunucuya bağlanana kadar bekler, OP ve spectator verir.
3. Minecraft penceresini öne getirip F1 ile HUD'u gizler.
4. Mineflayer ile 2 canlı oyuncu aktörü (ZenginPvP & TuzakciPRO) sunucuya sokup giydirir.
5. FFmpeg gdigrab ile gerçek Minecraft penceresini 9:16 (1080x1920 30fps) kaydederken
   RCON ile piston tuzağını patlatır ve kamerayı sinematik şekilde hareket ettirir!
6. Kayıt bitince kamera penceresini temizce kapatır ve ai_director.py (Gemini Video Vision +
   Gemini 3.8 TTS + resmi QLINE logosu + sarı vurgulu altyazı) ile yayına hazır MP4 çıkarır.
"""

import argparse
import ctypes
import json
import subprocess
import sys
import threading
import time
from pathlib import Path

from mc_capture import list_minecraft_windows, record_minecraft
from rcon_director import MinecraftRCON, load_config

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR / "vds-habitat" / "launcher"))
from qline_launcher import ensure_secret, launch_standalone

ACTOR_SCRIPT = ROOT_DIR / "camera-eye" / "actor_bots" / "smart_actors.js"
DIRECTOR_SCRIPT = ROOT_DIR / "video-engine" / "ai_director.py"
DB_PATH = ROOT_DIR / "data" / "db.json"
RAW_DIR = ROOT_DIR / "assets" / "raw_captures"
OUT_DIR = ROOT_DIR / "outputs"

IS_WIN = sys.platform == "win32"
user32 = ctypes.windll.user32 if IS_WIN else None
WM_KEYDOWN = 0x0100
WM_KEYUP = 0x0101
WM_CLOSE = 0x0010
VK_F1 = 0x70
VK_ESCAPE = 0x1B


HWND_TOPMOST = -1
HWND_NOTOPMOST = -2
SWP_NOMOVE = 0x0002
SWP_NOSIZE = 0x0001
SWP_SHOWWINDOW = 0x0040


def focus_and_hide_hud(hwnd: int) -> None:
    try:
        if IS_WIN and user32 is not None:
            user32.ShowWindow(hwnd, 9)  # SW_RESTORE
            user32.SetWindowPos(hwnd, HWND_TOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_SHOWWINDOW)
            user32.SetForegroundWindow(hwnd)
            time.sleep(0.6)
            user32.PostMessageW(hwnd, WM_KEYDOWN, VK_F1, 0)
            time.sleep(0.08)
            user32.PostMessageW(hwnd, WM_KEYUP, VK_F1, 0)
            time.sleep(0.3)
        else:
            import os, shutil
            if shutil.which("xdotool"):
                env = {**os.environ, "DISPLAY": os.environ.get("DISPLAY") or ":99"}
                if hwnd:
                    subprocess.run(["xdotool", "windowfocus", str(hwnd)], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                subprocess.run(["xdotool", "key", "F1"], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                time.sleep(0.3)
    except Exception:
        pass


def reset_and_equip_actors(rcon: MinecraftRCON) -> None:
    cmds = [
        "time set 6000",
        "weather clear",
        "fill -1 -30 -1 1 -30 1 minecraft:mossy_stone_bricks",
        "setblock 0 -29 -2 minecraft:stone_pressure_plate",
        "kill @e[type=minecraft:armor_stand]",
        "gamemode survival ZenginPvP",
        "gamemode survival TuzakciPRO",
        "tp ZenginPvP 0 -29 -10 0 0",
        "tp TuzakciPRO 0 -29 9 180 0",
        "item replace entity ZenginPvP armor.head with minecraft:netherite_helmet",
        "item replace entity ZenginPvP armor.chest with minecraft:netherite_chestplate",
        "item replace entity ZenginPvP armor.legs with minecraft:netherite_leggings",
        "item replace entity ZenginPvP armor.feet with minecraft:netherite_boots",
        "item replace entity ZenginPvP weapon.mainhand with minecraft:netherite_sword",
        "item replace entity ZenginPvP weapon.offhand with minecraft:totem_of_undying",
        "item replace entity TuzakciPRO armor.head with minecraft:iron_helmet",
        "item replace entity TuzakciPRO armor.chest with minecraft:iron_chestplate",
        "item replace entity TuzakciPRO armor.legs with minecraft:iron_leggings",
        "item replace entity TuzakciPRO armor.feet with minecraft:iron_boots",
        "item replace entity TuzakciPRO weapon.mainhand with minecraft:diamond_pickaxe",
        "item replace entity TuzakciPRO weapon.offhand with minecraft:redstone_torch",
    ]
    for c in cmds:
        rcon.command(c)


def trigger_trap_drop(rcon: MinecraftRCON) -> None:
    cmds = [
        "fill -1 -30 -1 1 -30 1 minecraft:air",
        "playsound minecraft:block.piston.retract master @a 0 -29 0 2 0.8",
        "particle minecraft:explosion_emitter 0 -29 0 1 0.5 1 0.1 3 force",
        "particle minecraft:flame 0 -29 0 1.5 1 1.5 0.08 50 force",
        'summon minecraft:item 0 -57 0 {Item:{id:"minecraft:netherite_chestplate",count:1},PickupDelay:32767,Age:-32768}',
        'summon minecraft:item 1 -57 0 {Item:{id:"minecraft:totem_of_undying",count:1},PickupDelay:32767,Age:-32768}',
        'summon minecraft:item -1 -57 1 {Item:{id:"minecraft:netherite_sword",count:1},PickupDelay:32767,Age:-32768}',
    ]
    for c in cmds:
        rcon.command(c)


def ensure_camera_in_server(
    rcon: MinecraftRCON, cam_player: str, _instance_name: str, server_addr: str, launch_cam: bool
) -> tuple[dict | None, bool]:
    """Kendi bağımsız QLineBotLauncher v2.0 (0 PrismLauncher) ile kamerayı başlatıp sunucu girişini doğrular."""
    launched_by_us = False
    wins = list_minecraft_windows()
    if not wins and launch_cam:
        print(f"[AUTO] Bağımsız QLineBotLauncher v2.0 başlatılıyor: profile={cam_player}, server={server_addr}", flush=True)
        launch_standalone(server=server_addr, username=cam_player, software_gl=False)
        launched_by_us = True

    win_info = None
    for _ in range(90):
        wins = list_minecraft_windows()
        if wins:
            win_info = wins[0]
        online = rcon.command("list")
        if cam_player.lower() in online.lower() and win_info:
            print(f"[AUTO] Bağımsız Kamera ({cam_player}) sunucuya bağlandı! Pencere: {win_info['title']}", flush=True)
            time.sleep(6.0)
            return win_info, launched_by_us
        time.sleep(1.5)
    return win_info, launched_by_us


def main():
    parser = argparse.ArgumentParser(description="QLineMC %100 Otonom Sahne Çekim & Kurgu")
    parser.add_argument("--server-host", default="127.0.0.1")
    parser.add_argument("--server-port", type=int, default=25565)
    parser.add_argument("--duration", type=int, default=18)
    parser.add_argument("--launch-prism", action="store_true")
    parser.add_argument("--instance", default="")
    parser.add_argument("--actors-only", action="store_true")
    parser.add_argument("--auto-edit", action="store_true", default=True, help="Varsayılan AÇIK: her çekim otomatik Pro Viral Kurgu v2.1'den geçer")
    parser.add_argument("--no-edit", action="store_true", help="Sadece test için otomatik kurguyu devre dışı bırak")
    parser.add_argument("--close-cam", action="store_true", help="Kayıt bitince otomatik açılan Minecraft penceresini kapat")
    parser.add_argument("--scenario", default="bridge_trap", choices=["bridge_trap", "pvp_duel", "ambush_3v1"])
    args = parser.parse_args()

    cfg = load_config()
    cam = cfg.get("cameraAccount", "zenginadamlar")
    instance = args.instance or cfg.get("prismInstance", "QLineCam-Studio")

    with MinecraftRCON(cfg["host"], int(cfg["port"]), cfg["password"]) as rcon:
        rcon.command(f"op {cam}")
        rcon.command("fill -1 -30 -1 1 -30 1 minecraft:mossy_stone_bricks")

        if args.actors_only:
            actor_proc = subprocess.Popen(
                ["node", str(ACTOR_SCRIPT), "--host", args.server_host, "--port", str(args.server_port), "--hold", str(args.duration)],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            time.sleep(4.5)
            reset_and_equip_actors(rcon)
            time.sleep(3.5)
            trigger_trap_drop(rcon)
            time.sleep(4)
            online = rcon.command("list")
            actor_proc.terminate()
            print(json.dumps({"ok": True, "mode": "actors_only", "online": online}, ensure_ascii=False, indent=2))
            return

        # 1. Kamera istemcisini başlat & sunucuya girişini bekle
        print("[1/5] Otonom Minecraft kamerası sunucuya bağlanıyor...", flush=True)
        win_info, launched_by_us = ensure_camera_in_server(
            rcon, cam, instance, f"{args.server_host}:{args.server_port}", args.launch_prism
        )
        if not win_info:
            raise RuntimeError("Minecraft kamera penceresi açılamadı veya sunucuya bağlanamadı.")

        # Kamerayı spectator + başlangıç sinematik açısına al ve HUD'u gizle
        rcon.command(f"gamemode spectator {cam}")
        rcon.command(f"effect give {cam} minecraft:night_vision 9999 0 true")
        rcon.command(f"tp {cam} 7 -23 -6 48 24")
        focus_and_hide_hud(win_info["hwnd"])

        # 2. Akıllı Pro Aktör botları başlat (ZenginPvP & TuzakciPRO — strafe, jump-crit, koordinat tetikli!)
        print(f"[2/5] Akıllı Pro Aktör botları ({args.scenario}) sahneye giriyor...", flush=True)
        actor_proc = subprocess.Popen(
            [
                "node", str(ACTOR_SCRIPT),
                "--host", args.server_host,
                "--port", str(args.server_port),
                "--scenario", args.scenario,
                "--hold", str(args.duration + 4),
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
        )
        time.sleep(3.2)
        reset_and_equip_actors(rcon)
        if args.scenario == "ambush_3v1":
            rcon.command("gamemode survival DestekPvP")
            rcon.command("tp DestekPvP 2 -29 8 180 0")
            rcon.command("item replace entity DestekPvP armor.chest with minecraft:diamond_chestplate")
            rcon.command("item replace entity DestekPvP weapon.mainhand with minecraft:diamond_sword")

        # 3. 9:16 Kayıt + 20-TPS QLineCam Smooth Spline Kamera + Koordinat Duyarlı Tuzak Patlatma!
        RAW_DIR.mkdir(parents=True, exist_ok=True)
        raw_out = RAW_DIR / f"auto_mc_trappvp_{int(time.time())}.mp4"
        print(f"[3/5] Gerçek QLineSoft Shader'lı 9:16 kayıt + 20-TPS QLineCam başlıyor ({args.duration} sn)...", flush=True)

        rec_result = {}
        rec_err = []

        def _do_rec():
            try:
                rec_result.update(record_minecraft(win_info["title"], raw_out, duration=args.duration, fps=30, vertical_crop=True, hwnd=win_info["hwnd"]))
            except Exception as exc:
                rec_err.append(str(exc))

        rcon.command("qcam trap close")
        rcon.command(f"qcam path {cam} trappvp {args.duration} ZenginPvP")
        time.sleep(0.2)

        t = threading.Thread(target=_do_rec)
        t.start()

        # Aktör botun tam tuzağa bastığı EVENT:TRAP_TRIGGER sinyalini dinle!
        triggered = False
        wait_deadline = time.time() + min(9.0, args.duration - 4)
        if actor_proc.stdout:
            while time.time() < wait_deadline:
                line = actor_proc.stdout.readline()
                if not line:
                    time.sleep(0.05)
                    continue
                if "EVENT:TRAP_TRIGGER" in line:
                    print(f"      [ACTION] Koordinat sinyali alındı ({line.strip()}) -> /qcam trap open!", flush=True)
                    rcon.command("qcam trap open")
                    trigger_trap_drop(rcon)
                    triggered = True
                    break
        if not triggered:
            print("      [ACTION] Zamanlayıcı fallback -> /qcam trap open!", flush=True)
            rcon.command("qcam trap open")
            trigger_trap_drop(rcon)

        t.join()
        rcon.command(f"qcam stop {cam}")
        actor_proc.terminate()

        if launched_by_us and args.close_cam:
            try:
                if IS_WIN and user32 is not None and win_info.get("hwnd"):
                    user32.PostMessageW(win_info["hwnd"], WM_CLOSE, 0, 0)
                else:
                    from qline_launcher import read_state, save_state
                    import os, signal
                    st = read_state()
                    if st.get("pid"):
                        os.kill(int(st["pid"]), signal.SIGTERM)
                    save_state({"running": False, "pid": None})
            except Exception:
                pass

        if rec_err:
            raise RuntimeError(f"Kayıt hatası: {rec_err[0]}")

    summary = {"ok": True, "recording": rec_result}

    # 4. AI Yönetmen Gözü ile ham Minecraft kaydını izleyip kurgula (VARSAYILAN HER ZAMAN AÇIK!)
    if (args.auto_edit and not args.no_edit) and raw_out.exists():
        print("[4/5] AI Yönetmen Gözü (gemini-helium) gerçek Minecraft kaydını izleyip kurguluyor...", flush=True)
        OUT_DIR.mkdir(parents=True, exist_ok=True)
        final_name = f"qlinemc_real_mc_trappvp_{int(time.time())}.mp4"
        final_mp4 = OUT_DIR / final_name
        proc = subprocess.run(
            [
                sys.executable,
                str(DIRECTOR_SCRIPT),
                "--input", str(raw_out),
                "--output", str(final_mp4),
                "--game-mode", "TrapPvP",
                "--voice", "enerjik_erkek",
                "--hint", "Gerçek Minecraft oyun içi TrapPvP çekimi: köprüde ZenginPvP koşarken piston tuzağı açılıyor ve 30 blok kanyondaki ganimet odasına düşüyor",
            ],
            capture_output=True,
            text=True,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"AI Yönetmen hatası: {proc.stderr[-800:] or proc.stdout[-800:]}")
        trimmed = proc.stdout.strip()
        jpos = trimmed.rfind("\n{")
        dir_data = json.loads(trimmed[jpos + 1 :] if jpos != -1 else trimmed)
        plan = dir_data.get("plan", {})

        # Panel veritabanına ekle
        if DB_PATH.exists():
            db = json.loads(DB_PATH.read_text(encoding="utf-8"))
            db["videos"].insert(
                0,
                {
                    "id": f"vid-{int(time.time())}",
                    "title": plan.get("title") or "Gerçek Minecraft Otonom TrapPvP Çekimi",
                    "pillarId": "trappvp",
                    "format": "skit",
                    "gameMode": "TrapPvP",
                    "status": "Render Hazır",
                    "targetChannels": ["ch-trap-tt", "ch-trap-ig", "ch-trap-yt"],
                    "hook": plan.get("hook", ""),
                    "scriptText": " ".join(c.get("narration_tr", "") for c in plan.get("cuts", [])),
                    "caption": plan.get("caption_tiktok", ""),
                    "captionInstagram": plan.get("caption_instagram", ""),
                    "hashtags": plan.get("hashtags", ["#minecraft", "#trappvp", "#qlinemc"]),
                    "badgeTop": "PLAY.QLINEMC.NET",
                    "badgeSub": plan.get("badge_sub", "QLINEMC TRAPPVP"),
                    "canlandirma": True,
                    "outputFile": f"/outputs/{final_name}",
                    "createdAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                },
            )
            DB_PATH.write_text(json.dumps(db, ensure_ascii=False, indent=2), encoding="utf-8")

        summary["directed"] = {
            "fileName": final_name,
            "output_path": str(final_mp4),
            "duration": dir_data.get("duration"),
            "visual_summary": plan.get("visual_summary"),
            "title": plan.get("title"),
            "caption_instagram": plan.get("caption_instagram"),
        }

    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
