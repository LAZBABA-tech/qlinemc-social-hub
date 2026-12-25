#!/usr/bin/env python3
"""
QLineMC 3 Farklı Video Tek Oturumda Otonom Çekim & Kurgu Motoru (batch_real_shoot.py)
- Temiz QLineCam-Studio (1.21.4 + QLineSoft v1.0 GLSL Shader) kamerasını SADECE 1 KEZ açar (HWND_TOPMOST kilidiyle).
- Sıfırdan kurulan 3 farklı bölgede 3 ayrı gerçek Minecraft videosunu art arda 9:16 çeker:
    1. Kış Kalesi & Piston Köprü Tuzağı  (0, -29, 0)  -> bridge_trap + trappvp 20-TPS kamera
    2. Gladyatör PvP Düello Kolizyumu   (60, -45, 0) -> pvp_duel    + duel 20-TPS kamera
    3. Zengin vs Fakir Pusu Vadisi      (-60, -45, 0)-> ambush_3v1  + richpoor 20-TPS kamera
- Kamera penceresini hemen kapatır, ardından 3 ham kaydı AI Yönetmen Gözü (gemini-helium +
  gemini-3.8-flash-tts + resmi QLINE logosu + sarı vurgulu altyazı) ile yayına hazır MP4'lere kurgular.
"""

import json
import subprocess
import sys
import threading
import time
from pathlib import Path

from autonomous_shoot import (
    ACTOR_SCRIPT,
    DB_PATH,
    DIRECTOR_SCRIPT,
    OUT_DIR,
    RAW_DIR,
    WM_CLOSE,
    ensure_camera_in_server,
    focus_and_hide_hud,
    trigger_trap_drop,
    user32,
)
from mc_capture import record_minecraft
from rcon_director import MinecraftRCON, load_config

SCENES = [
    {
        "key": "v1_kis_kalesi_tuzak",
        "scenario": "bridge_trap",
        "cam_path": "trappvp",
        "game_mode": "TrapPvP",
        "pillar_id": "trappvp",
        "voice": "enerjik_erkek",
        "duration": 14,
        "hint": "QLineMC Kış Kalesi TrapPvP köprüsünde tam set Netherite ZenginPvP koşarken koordinatlı piston tuzağı açılıyor ve 30 blok aşağı ganimet tapınağına düşüyor",
        "equip_cmds": [
            "time set 4500",
            "qcam trap close",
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
        ],
        "has_trap": True,
    },
    {
        "key": "v2_gladyator_pvp_duello",
        "scenario": "pvp_duel",
        "cam_path": "duel",
        "game_mode": "BoxPvP",
        "pillar_id": "pvp",
        "voice": "epik_anlatici",
        "duration": 14,
        "hint": "QLineMC Gladyatör PvP Kolizyum arenasında iki tam zırhlı savaşçı alev sütunları arasında 1v1 jump-crit ve strafe düellosu yapıyor",
        "equip_cmds": [
            "time set 12500",  # Gün batımı alev parlaması!
            "gamemode survival ZenginPvP",
            "gamemode survival TuzakciPRO",
            "tp ZenginPvP 60 -44 -5 0 0",
            "tp TuzakciPRO 60 -44 5 180 0",
            "item replace entity ZenginPvP armor.head with minecraft:netherite_helmet",
            "item replace entity ZenginPvP armor.chest with minecraft:netherite_chestplate",
            "item replace entity ZenginPvP armor.legs with minecraft:netherite_leggings",
            "item replace entity ZenginPvP armor.feet with minecraft:netherite_boots",
            "item replace entity ZenginPvP weapon.mainhand with minecraft:netherite_sword",
            "item replace entity ZenginPvP weapon.offhand with minecraft:golden_apple",
            "item replace entity TuzakciPRO armor.head with minecraft:diamond_helmet",
            "item replace entity TuzakciPRO armor.chest with minecraft:diamond_chestplate",
            "item replace entity TuzakciPRO armor.legs with minecraft:diamond_leggings",
            "item replace entity TuzakciPRO armor.feet with minecraft:diamond_boots",
            "item replace entity TuzakciPRO weapon.mainhand with minecraft:diamond_sword",
            "item replace entity TuzakciPRO weapon.offhand with minecraft:shield",
        ],
        "has_trap": False,
    },
    {
        "key": "v3_zengin_vs_fakir_vadi",
        "scenario": "ambush_3v1",
        "cam_path": "richpoor",
        "game_mode": "TrapPvP",
        "pillar_id": "stories",
        "voice": "komedi_skec",
        "duration": 14,
        "hint": "Zengin vs Fakir Bölüm 1: Zümrüt-elmas malikaneden çıkan ZenginPvP dar orman köprüsünden geçerken toprak kulübedeki Fakir TuzakciPRO ve arkadaşı pusu kuruyor",
        "equip_cmds": [
            "time set 3500",
            "gamemode survival ZenginPvP",
            "gamemode survival TuzakciPRO",
            "gamemode survival DestekPvP",
            "tp ZenginPvP -60 -45 -6 0 0",
            "tp TuzakciPRO -60 -45 6 180 0",
            "tp DestekPvP -58 -45 7 180 0",
            "item replace entity ZenginPvP armor.head with minecraft:golden_helmet",
            "item replace entity ZenginPvP armor.chest with minecraft:diamond_chestplate",
            "item replace entity ZenginPvP armor.legs with minecraft:diamond_leggings",
            "item replace entity ZenginPvP armor.feet with minecraft:diamond_boots",
            "item replace entity ZenginPvP weapon.mainhand with minecraft:diamond_sword",
            "item replace entity TuzakciPRO armor.head with minecraft:leather_helmet",
            "item replace entity TuzakciPRO armor.chest with minecraft:leather_chestplate",
            "item replace entity TuzakciPRO weapon.mainhand with minecraft:wooden_sword",
            "item replace entity DestekPvP armor.chest with minecraft:iron_chestplate",
            "item replace entity DestekPvP weapon.mainhand with minecraft:stone_axe",
        ],
        "has_trap": False,
    },
]


def main():
    only_keys = set(sys.argv[1:]) if len(sys.argv) > 1 else None
    scenes_to_run = [s for s in SCENES if not only_keys or s["key"] in only_keys]
    cfg = load_config()
    cam = cfg.get("cameraAccount", "zenginadamlar")
    instance = cfg.get("prismInstance", "QLineCam-Studio")
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    raw_records = []

    with MinecraftRCON(cfg["host"], int(cfg["port"]), cfg["password"]) as rcon:
        rcon.command(f"op {cam}")
        print("[BATCH] Temiz QLineCam-Studio (QLineSoft v1.0 Shader) tek seferliğine açılıyor...", flush=True)
        win_info, launched_by_us = ensure_camera_in_server(rcon, cam, instance, "127.0.0.1:25565", True)
        if not win_info:
            raise RuntimeError("Kamera penceresi açılamadı.")

        rcon.command(f"gamemode spectator {cam}")
        rcon.command(f"effect give {cam} minecraft:night_vision 9999 0 true")
        focus_and_hide_hud(win_info["hwnd"])

        for idx, sc in enumerate(scenes_to_run, 1):
            print(f"\n[ÇEKİM {idx}/{len(scenes_to_run)}] {sc['key']} ({sc['scenario']} / {sc['cam_path']}) başlıyor...", flush=True)
            actor_proc = subprocess.Popen(
                [
                    "node", str(ACTOR_SCRIPT),
                    "--host", "127.0.0.1",
                    "--port", "25565",
                    "--scenario", sc["scenario"],
                    "--hold", str(sc["duration"] + 3),
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
            )
            time.sleep(3.5)
            for c in sc["equip_cmds"]:
                rcon.command(c)

            # Kamerayı hemen o bölgeye taşı ve 20-TPS smooth spline yolunu başlat
            rcon.command(f"qcam path {cam} {sc['cam_path']} {sc['duration']} ZenginPvP")
            time.sleep(0.7)  # Chunk yüklenmesi & ilk kamera oturması

            raw_path = RAW_DIR / f"{sc['key']}_{int(time.time())}.mp4"
            rec_res = {}
            rec_err = []

            def _rec():
                try:
                    rec_res.update(record_minecraft(win_info["title"], raw_path, duration=sc["duration"], fps=30, vertical_crop=True, hwnd=win_info["hwnd"]))
                except Exception as exc:
                    rec_err.append(str(exc))

            t = threading.Thread(target=_rec)
            t.start()

            if sc["has_trap"]:
                triggered = False
                dl = time.time() + 7.5
                if actor_proc.stdout:
                    while time.time() < dl:
                        ln = actor_proc.stdout.readline()
                        if not ln:
                            time.sleep(0.05)
                            continue
                        if "EVENT:TRAP_TRIGGER" in ln:
                            print(f"   [ACTION] {ln.strip()} -> /qcam trap open!", flush=True)
                            rcon.command("qcam trap open")
                            trigger_trap_drop(rcon)
                            triggered = True
                            break
                if not triggered:
                    rcon.command("qcam trap open")
                    trigger_trap_drop(rcon)

            t.join()
            rcon.command(f"qcam stop {cam}")
            actor_proc.terminate()
            time.sleep(0.8)

            if rec_err:
                raise RuntimeError(f"Çekim {idx} hatası: {rec_err[0]}")
            print(f"   ✓ Ham kayıt tamam: {raw_path.name} ({rec_res.get('size_mb')} MB)", flush=True)
            raw_records.append((sc, raw_path, rec_res))

        # 3 çekim bitince kamera penceresini temizce kapat!
        if launched_by_us:
            try:
                user32.PostMessageW(win_info["hwnd"], WM_CLOSE, 0, 0)
            except Exception:
                pass

    # Şimdi 3 ham Minecraft klibini AI Yönetmen Gözü ile kurgula ve panele kaydet!
    final_results = []
    db = json.loads(DB_PATH.read_text(encoding="utf-8")) if DB_PATH.exists() else {"videos": []}
    pillar_targets = {
        "trappvp": ["ch-trap-tt", "ch-trap-ig", "ch-trap-yt"],
        "pvp": ["ch-pvp-tt", "ch-pvp-ig", "ch-pvp-yt"],
        "stories": ["ch-story-tt", "ch-story-ig", "ch-story-yt"],
    }

    for idx, (sc, raw_path, rec_res) in enumerate(raw_records, 1):
        print(f"\n[AI KURGU {idx}/3] {sc['key']} -> AI Yönetmen Gözü izliyor ve kurguluyor...", flush=True)
        out_name = f"qlinemc_{sc['key']}_{int(time.time())}.mp4"
        out_path = OUT_DIR / out_name
        proc = subprocess.run(
            [
                sys.executable,
                str(DIRECTOR_SCRIPT),
                "--input", str(raw_path),
                "--output", str(out_path),
                "--game-mode", sc["game_mode"],
                "--voice", sc["voice"],
                "--hint", sc["hint"],
            ],
            capture_output=True,
            text=True,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"Kurgu {idx} hatası: {proc.stderr[-600:] or proc.stdout[-600:]}")
        trimmed = proc.stdout.strip()
        jpos = trimmed.rfind("\n{")
        d = json.loads(trimmed[jpos + 1 :] if jpos != -1 else trimmed)
        plan = d.get("plan", {})

        db["videos"].insert(
            0,
            {
                "id": f"vid-{int(time.time())}-{idx}",
                "title": plan.get("title") or sc["key"],
                "pillarId": sc["pillar_id"],
                "format": "skit" if idx != 2 else "pvp_promo",
                "gameMode": sc["game_mode"],
                "status": "Render Hazır",
                "targetChannels": pillar_targets.get(sc["pillar_id"], ["ch-trap-tt", "ch-trap-ig", "ch-trap-yt"]),
                "hook": plan.get("hook", ""),
                "scriptText": " ".join(c.get("narration_tr", "") for c in plan.get("cuts", [])),
                "caption": plan.get("caption_tiktok", ""),
                "captionInstagram": plan.get("caption_instagram", ""),
                "hashtags": plan.get("hashtags", ["#minecraft", "#trappvp", "#qlinemc"]),
                "badgeTop": "PLAY.QLINEMC.NET",
                "badgeSub": plan.get("badge_sub") or f"QLINEMC {sc['game_mode'].upper()}",
                "canlandirma": True,
                "outputFile": f"/outputs/{out_name}",
                "createdAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            },
        )
        final_results.append(
            {
                "video_num": idx,
                "key": sc["key"],
                "fileName": out_name,
                "output_path": str(out_path),
                "duration": d.get("duration"),
                "title": plan.get("title"),
                "visual_summary": plan.get("visual_summary"),
                "raw_mb": rec_res.get("size_mb"),
            }
        )

    DB_PATH.write_text(json.dumps(db, ensure_ascii=False, indent=2), encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps({"ok": True, "count": len(final_results), "videos": final_results}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
