#!/usr/bin/env python3
"""
QLineMC Sunucu RCON Kamera & Sahne Yönetmeni (camera-eye/rcon_director.py)
Standart Minecraft Source RCON TCP protokolü (sıfır dış bağımlılık).
- Sunucuya bağlanır, online oyuncuları listeler
- Kamera hesabını (QLineCam) spectator/görünmez moda alır
- Belirtilen oyuncuya veya TrapPvP aksiyon koordinatına ışınlar
- Belirli bir arena/tuzak noktası etrafında akıcı 360° sinematik drone uçuşu yaptırır
"""

import argparse
import json
import math
import socket
import struct
import sys
import time
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT_DIR / "data" / "camera_config.json"


class MinecraftRCON:
    def __init__(self, host: str, port: int, password: str, timeout: float = 6.0):
        self.host = host
        self.port = int(port)
        self.password = password
        self.timeout = timeout
        self.sock: socket.socket | None = None
        self._req_id = 1

    def __enter__(self):
        self.connect()
        return self

    def __exit__(self, exc_type, exc, tb):
        self.close()

    def _send_packet(self, ptype: int, payload: str) -> int:
        assert self.sock is not None
        req_id = self._req_id
        self._req_id += 1
        data = payload.encode("utf-8")
        body = struct.pack("<ii", req_id, ptype) + data + b"\x00\x00"
        packet = struct.pack("<i", len(body)) + body
        self.sock.sendall(packet)
        return req_id

    def _recv_exact(self, n: int) -> bytes:
        assert self.sock is not None
        buf = bytearray()
        while len(buf) < n:
            chunk = self.sock.recv(n - len(buf))
            if not chunk:
                raise ConnectionError("RCON bağlantısı kapandı.")
            buf.extend(chunk)
        return bytes(buf)

    def _read_packet(self) -> tuple[int, int, str]:
        raw_len = self._recv_exact(4)
        length = struct.unpack("<i", raw_len)[0]
        body = self._recv_exact(length)
        req_id, ptype = struct.unpack("<ii", body[:8])
        payload = body[8:-2].decode("utf-8", errors="replace")
        return req_id, ptype, payload

    def connect(self):
        self.sock = socket.create_connection((self.host, self.port), timeout=self.timeout)
        self.sock.settimeout(self.timeout)
        req_id = self._send_packet(3, self.password)  # SERVERDATA_AUTH
        resp_id, _, _ = self._read_packet()
        if resp_id == -1 or resp_id != req_id:
            self.close()
            raise PermissionError("RCON kimlik doğrulaması başarısız (şifre veya IP/port hatalı).")

    def command(self, cmd: str) -> str:
        self._send_packet(2, cmd)  # SERVERDATA_EXECCOMMAND
        _, _, resp = self._read_packet()
        return resp.strip()

    def close(self):
        if self.sock:
            try:
                self.sock.close()
            except Exception:
                pass
            self.sock = None


def load_config() -> dict:
    if CONFIG_PATH.exists():
        return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    return {
        "host": "127.0.0.1",
        "port": 25575,
        "password": "",
        "cameraAccount": "QLineCam",
        "defaultMode": "TrapPvP",
        "windowTitleHint": "Minecraft",
    }


def save_config(cfg: dict) -> dict:
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    CONFIG_PATH.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    return cfg


def cinematic_orbit(
    rcon: MinecraftRCON,
    cam_player: str,
    cx: float,
    cy: float,
    cz: float,
    radius: float = 12.0,
    height: float = 6.0,
    duration: float = 8.0,
    steps_per_sec: int = 12,
) -> dict:
    """Belirtilen merkez koordinat etrafında yumuşak 360° sinematik kamera uçuşu yaptırır."""
    rcon.command(f"gamemode spectator {cam_player}")
    total_steps = max(12, int(duration * steps_per_sec))
    dt = duration / total_steps
    for i in range(total_steps):
        angle = (2.0 * math.pi * i) / total_steps
        px = cx + radius * math.cos(angle)
        pz = cz + radius * math.sin(angle)
        py = cy + height + math.sin(angle * 2.0) * 1.2
        dx, dy, dz = cx - px, cy - py, cz - pz
        horiz = math.hypot(dx, dz)
        yaw = math.degrees(math.atan2(-dx, dz))
        pitch = math.degrees(-math.atan2(dy, max(0.001, horiz)))
        rcon.command(f"tp {cam_player} {px:.2f} {py:.2f} {pz:.2f} {yaw:.1f} {pitch:.1f}")
        time.sleep(dt)
    return {"ok": True, "steps": total_steps, "duration": duration}


def main():
    parser = argparse.ArgumentParser(description="QLineMC RCON Kamera Kontrolcüsü")
    parser.add_argument("--action", required=True, choices=["test", "cmd", "prep_cam", "follow", "orbit"])
    parser.add_argument("--host", default="")
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--password", default="")
    parser.add_argument("--cam", default="")
    parser.add_argument("--target", default="")
    parser.add_argument("--command", default="")
    parser.add_argument("--x", type=float, default=0.0)
    parser.add_argument("--y", type=float, default=80.0)
    parser.add_argument("--z", type=float, default=0.0)
    parser.add_argument("--radius", type=float, default=12.0)
    parser.add_argument("--height", type=float, default=6.0)
    parser.add_argument("--duration", type=float, default=8.0)
    args = parser.parse_args()

    cfg = load_config()
    host = args.host or cfg.get("host", "127.0.0.1")
    port = args.port or int(cfg.get("port", 25575))
    password = args.password or cfg.get("password", "")
    cam = args.cam or cfg.get("cameraAccount", "QLineCam")

    if not password:
        print(json.dumps({"ok": False, "error": "RCON şifresi girilmemiş. Panelden RCON ayarlarını kaydedin."}, ensure_ascii=False))
        sys.exit(1)

    with MinecraftRCON(host, port, password) as rcon:
        if args.action == "test":
            res = rcon.command("list")
            out = {"ok": True, "host": host, "port": port, "list": res}
        elif args.action == "cmd":
            res = rcon.command(args.command)
            out = {"ok": True, "command": args.command, "response": res}
        elif args.action == "prep_cam":
            r1 = rcon.command(f"gamemode spectator {cam}")
            r2 = rcon.command(f"effect give {cam} minecraft:invisibility 9999 0 true")
            r3 = rcon.command(f"effect give {cam} minecraft:night_vision 9999 0 true")
            out = {"ok": True, "camera": cam, "responses": [r1, r2, r3]}
        elif args.action == "follow":
            if not args.target:
                raise ValueError("--target oyuncu adı gerekli")
            r1 = rcon.command(f"gamemode spectator {cam}")
            r2 = rcon.command(f"tp {cam} {args.target}")
            out = {"ok": True, "camera": cam, "target": args.target, "responses": [r1, r2]}
        elif args.action == "orbit":
            out = cinematic_orbit(rcon, cam, args.x, args.y, args.z, args.radius, args.height, args.duration)
        else:
            out = {"ok": False}

    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
