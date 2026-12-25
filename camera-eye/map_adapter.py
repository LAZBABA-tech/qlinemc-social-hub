#!/usr/bin/env python3
"""
QLineMC Evrensel Harita Adaptasyon Köprüsü (camera-eye/map_adapter.py)
----------------------------------------------------------------------
Herhangi bir Minecraft haritasını (yerel stüdyo bölgeleri veya play.qlinemc.net)
tarar, sınıflandırır ve hem QLineCam hem de akıllı PvP aktör botları için
çarpışmasız kamera rotaları + güvenli spawn noktaları üretir.

Kullanım:
  python camera-eye/map_adapter.py --action summary
  python camera-eye/map_adapter.py --action scan --host 127.0.0.1 --port 25565 --zone winter_citadel
  python camera-eye/map_adapter.py --action scan-all-studio
"""

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

from rcon_director import MinecraftRCON, load_config

ROOT_DIR = Path(__file__).resolve().parent.parent
TERRAIN_FILE = ROOT_DIR / "data" / "terrain_profiles.json"
MAPPER_JS = ROOT_DIR / "camera-eye" / "actor_bots" / "terrain_mapper.js"

STUDIO_ZONES = {
    "winter_citadel": {"x": 0, "y": -29, "z": 0, "label": "Kış Kalesi TrapPvP"},
    "gladiator_colosseum": {"x": 60, "y": -44, "z": 0, "label": "Gladyatör Düello Kolezyumu"},
    "rich_poor_valley": {"x": -60, "y": -44, "z": 0, "label": "Zengin vs Fakir Vadisi"},
}


def load_profiles() -> dict:
    if not TERRAIN_FILE.exists():
        return {"updated_at": None, "active_zone": None, "zones": {}}
    try:
        return json.loads(TERRAIN_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {"updated_at": None, "active_zone": None, "zones": {}}


def build_camera_script(profile: dict) -> dict:
    """Harita profilindeki açık kamera açılarından QLineCam / Spectator uyumlu plan üretir."""
    pts = profile.get("camera_points") or []
    tactics = profile.get("tactics") or {}
    focus = profile.get("focus_point") or profile.get("origin") or {"x": 0, "y": -29, "z": 0}
    cam_path = tactics.get("recommended_cam_path", "orbit")

    tp_commands = []
    for p in pts[:6]:
        tp_commands.append(
            f"tp QLineCam {p['x']} {p['y']} {p['z']} {p.get('yaw', 0)} {p.get('pitch', 15)}"
        )

    return {
        "zone": profile.get("zone_name"),
        "terrain_class": profile.get("terrain_class"),
        "recommended_cam_path": cam_path,
        "recommended_scenario": tactics.get("recommended_scenario", "bridge_trap"),
        "combat_style": tactics.get("combat_style", "open_skirmish"),
        "focus_point": focus,
        "qcam_command": f"qcam start QLineCam {cam_path} 16 ZenginPvP",
        "spectator_keyframes": tp_commands,
    }


def scan_zone(host: str, port: int, zone: str, radius: int = 26, rcon_tp: tuple[int, int, int] | None = None) -> dict:
    """QLineScout botuyla haritayı tarar. RCON teleport verilirse botu önce o bölgeye ışınlar."""
    proc = subprocess.Popen(
        [
            "node",
            str(MAPPER_JS),
            "--host",
            host,
            "--port",
            str(port),
            "--zone",
            zone,
            "--radius",
            str(radius),
            "--delay",
            "3000" if rcon_tp else "1800",
        ],
        cwd=str(ROOT_DIR),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
    )

    if rcon_tp:
        cfg = load_config()
        x, y, z = rcon_tp
        # QLineScout gerçekten sunucuya bağlanana kadar kısa polling yapıp hedef bölgeye ışınla
        for _ in range(14):
            time.sleep(0.35)
            try:
                with MinecraftRCON(cfg["host"], int(cfg["port"]), cfg["password"], timeout=4.0) as rcon:
                    lst = rcon.command("list") or ""
                    if "QLineScout" in lst:
                        rcon.command("gamemode spectator QLineScout")
                        rcon.command(f"tp QLineScout {x} {y} {z}")
                        time.sleep(0.4)
                        rcon.command(f"tp QLineScout {x} {y} {z}")
                        break
            except Exception:
                pass

    stdout, stderr = proc.communicate(timeout=40)
    if proc.returncode != 0:
        raise RuntimeError((stderr or stdout or f"terrain_mapper exit {proc.returncode}")[-600:])

    return json.loads(stdout.strip())


def scan_all_studio(host: str = "127.0.0.1", port: int = 25565) -> dict:
    results = {}
    for zone_id, coords in STUDIO_ZONES.items():
        res = scan_zone(
            host=host,
            port=port,
            zone=zone_id,
            radius=24,
            rcon_tp=(coords["x"], coords["y"], coords["z"]),
        )
        results[zone_id] = {
            "terrain_class": res["profile"]["terrain_class"],
            "stats": res["profile"]["stats"],
            "tactics": res["profile"]["tactics"],
        }
        time.sleep(0.8)

    # Varsayılan aktif bölgeyi tekrar winter_citadel yap
    store = load_profiles()
    if "winter_citadel" in store.get("zones", {}):
        store["active_zone"] = "winter_citadel"
        TERRAIN_FILE.write_text(json.dumps(store, ensure_ascii=False, indent=2), encoding="utf-8")

    return {"ok": True, "scanned_zones": results, "total": len(results)}


def get_summary() -> dict:
    store = load_profiles()
    zones = store.get("zones") or {}
    plans = {z: build_camera_script(p) for z, p in zones.items()}
    return {
        "ok": True,
        "updated_at": store.get("updated_at"),
        "active_zone": store.get("active_zone"),
        "zone_count": len(zones),
        "zones": zones,
        "adaptation_plans": plans,
    }


def main():
    parser = argparse.ArgumentParser(description="QLineMC Evrensel Harita Adaptasyon Köprüsü")
    parser.add_argument("--action", choices=["summary", "scan", "scan-all-studio"], default="summary")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=25565)
    parser.add_argument("--zone", default="winter_citadel")
    parser.add_argument("--radius", type=int, default=26)
    args = parser.parse_args()

    sys.stdout.reconfigure(encoding="utf-8")
    if args.action == "summary":
        print(json.dumps(get_summary(), ensure_ascii=False, indent=2))
    elif args.action == "scan":
        tp = None
        if args.zone in STUDIO_ZONES:
            c = STUDIO_ZONES[args.zone]
            tp = (c["x"], c["y"], c["z"])
        res = scan_zone(args.host, args.port, args.zone, args.radius, rcon_tp=tp)
        print(json.dumps(res, ensure_ascii=False, indent=2))
    elif args.action == "scan-all-studio":
        print(json.dumps(scan_all_studio(args.host, args.port), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
