#!/usr/bin/env python3
"""
QLineMC Minecraft Pencere Gözü & 9:16 Otomatik Kaydedici (camera-eye/mc_capture.py)
- Windows'ta açık Minecraft penceresini (PrismLauncher / Fabric / Lunar / Vanilla) otomatik bulur
- Anlık ekran görüntüsü alıp Gemini 4 Neon ile "şu an oyunda ne oluyor?" analizi yapabilir (Canlı Göz)
- FFmpeg gdigrab ile Minecraft penceresini doğrudan 9:16 (1080x1920) veya ham yüksek kalite MP4 olarak kaydeder
"""

import argparse
import base64
import ctypes
import json
import os
import subprocess
import sys
import time
from ctypes import wintypes
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT_DIR / "assets" / "raw_captures"
SNAP_DIR = ROOT_DIR / "assets" / "snapshots"

user32 = ctypes.windll.user32


class RECT(ctypes.Structure):
    _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long), ("right", ctypes.c_long), ("bottom", ctypes.c_long)]


def list_minecraft_windows(hint: str = "Minecraft") -> list[dict]:
    found = []
    EnumWindowsProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def callback(hwnd, _lparam):
        if not user32.IsWindowVisible(hwnd):
            return True
        length = user32.GetWindowTextLengthW(hwnd)
        if length <= 0:
            return True
        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buf, length + 1)
        title = buf.value
        low = title.lower()
        if (hint.lower() in low or "minecraft" in low or "fabric" in low or "lunar client" in low) and "qlinemc social" not in low:
            rect = RECT()
            user32.GetWindowRect(hwnd, ctypes.byref(rect))
            w = rect.right - rect.left
            h = rect.bottom - rect.top
            if w >= 200 and h >= 200:
                found.append({"hwnd": int(hwnd), "title": title, "x": rect.left, "y": rect.top, "width": w, "height": h})
        return True

    user32.EnumWindows(EnumWindowsProc(callback), 0)
    return found


def capture_snapshot(window_title: str, out_png: Path, analyze_with_ai: bool = False) -> dict:
    out_png.parent.mkdir(parents=True, exist_ok=True)
    input_spec = f"title={window_title}" if window_title else "desktop"
    cmd = [
        "ffmpeg", "-y",
        "-f", "gdigrab",
        "-i", input_spec,
        "-vframes", "1",
        str(out_png),
    ]
    proc = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    if proc.returncode != 0 or not out_png.exists():
        raise RuntimeError(f"Ekran yakalama hatası: {proc.stderr[-500:]}")

    analysis = None
    if analyze_with_ai and os.environ.get("GEMINI_API_KEY"):
        from google import genai
        client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
        img_b64 = base64.b64encode(out_png.read_bytes()).decode("utf-8")
        resp = client.models.generate_content(
            model="gemini-helium",
            contents=[
                {"inline_data": {"mime_type": "image/png", "data": img_b64}},
                (
                    "Sen QLineMC TrapPvP sunucusunun AI kamera yönetmenisin. "
                    "Bu Minecraft ekran görüntüsünde şu an tam olarak ne görüyorsun? "
                    "Kısa Türkçe özet ver: mekan/harita, oyuncular, tuzak/PvP aksiyonu var mı ve "
                    "buradan nasıl bir viral TikTok/Reels kancası çıkar? (Max 4 kısa madde)"
                ),
            ],
        )
        analysis = (resp.text or "").strip()

    return {
        "ok": True,
        "snapshot_path": str(out_png.resolve()),
        "source": input_spec,
        "ai_vision": analysis,
    }


def get_client_rect_screen(hwnd: int) -> tuple[int, int, int, int] | None:
    """Pencerenin başlık çubuğu hariç gerçek oyun içi client koordinatlarını ekran sınırlarına kırparak döndürür."""
    class POINT(ctypes.Structure):
        _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

    crect = RECT()
    if not user32.GetClientRect(hwnd, ctypes.byref(crect)):
        return None
    pt = POINT(0, 0)
    user32.ClientToScreen(hwnd, ctypes.byref(pt))
    scr_w = user32.GetSystemMetrics(0)
    scr_h = user32.GetSystemMetrics(1)
    x1 = max(0, min(scr_w - 2, pt.x))
    y1 = max(0, min(scr_h - 2, pt.y))
    x2 = max(x1 + 2, min(scr_w, pt.x + (crect.right - crect.left)))
    y2 = max(y1 + 2, min(scr_h, pt.y + (crect.bottom - crect.top)))
    w = (x2 - x1) & ~1
    h = (y2 - y1) & ~1
    if w < 200 or h < 200:
        return None
    return x1, y1, w, h


def record_minecraft(
    window_title: str,
    out_mp4: Path,
    duration: int = 15,
    fps: int = 30,
    vertical_crop: bool = True,
    hwnd: int = 0,
) -> dict:
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    # OpenGL/Minecraft pencereleri gdigrab title=... ile donabildiği için
    # pencerenin ekran koordinatlarından DWM desktop yakalama kullanıyoruz!
    geom = get_client_rect_screen(hwnd) if hwnd else None
    if not geom and window_title:
        wins = list_minecraft_windows()
        match = next((w for w in wins if w["title"] == window_title), wins[0] if wins else None)
        if match:
            geom = get_client_rect_screen(match["hwnd"])

    vf = (
        "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,setsar=1"
        if vertical_crop
        else "scale=trunc(iw/2)*2:trunc(ih/2)*2"
    )
    if geom:
        ox, oy, gw, gh = geom
        grab_args = ["-f", "gdigrab", "-framerate", str(fps), "-offset_x", str(ox), "-offset_y", str(oy), "-video_size", f"{gw}x{gh}", "-t", str(duration), "-i", "desktop"]
        source_desc = f"desktop@{ox},{oy} {gw}x{gh}"
    else:
        input_spec = f"title={window_title}" if window_title else "desktop"
        grab_args = ["-f", "gdigrab", "-framerate", str(fps), "-t", str(duration), "-i", input_spec]
        source_desc = input_spec

    cmd = [
        "ffmpeg", "-y", "-threads", "2",
        *grab_args,
        "-vf", vf,
        "-c:v", "libx264", "-preset", "ultrafast",
        "-x264-params", "rc-lookahead=8:ref=1:bframes=0",
        "-b:v", "5500k", "-maxrate", "7000k", "-bufsize", "10000k",
        "-pix_fmt", "yuv420p",
        "-movflags", "+faststart",
        str(out_mp4),
    ]
    proc = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    if proc.returncode != 0 or not out_mp4.exists():
        raise RuntimeError(f"Kayıt hatası: {proc.stderr[-600:]}")

    return {
        "ok": True,
        "raw_path": str(out_mp4.resolve()),
        "file_name": out_mp4.name,
        "duration": duration,
        "fps": fps,
        "vertical_crop": vertical_crop,
        "source": source_desc,
        "size_mb": round(out_mp4.stat().st_size / (1024 * 1024), 2),
    }


def main():
    parser = argparse.ArgumentParser(description="QLineMC Minecraft Pencere Gözü & Kaydedici")
    parser.add_argument("--action", required=True, choices=["windows", "snapshot", "record"])
    parser.add_argument("--title", default="", help="Minecraft pencere başlığı (boşsa otomatik bulur)")
    parser.add_argument("--duration", type=int, default=15)
    parser.add_argument("--fps", type=int, default=30)
    parser.add_argument("--analyze", action="store_true")
    parser.add_argument("--keep-landscape", action="store_true")
    parser.add_argument("--out", default="")
    args = parser.parse_args()

    wins = list_minecraft_windows()
    chosen_title = args.title or (wins[0]["title"] if wins else "")

    if args.action == "windows":
        res = {"ok": True, "windows": wins, "selected": chosen_title}
    elif args.action == "snapshot":
        out = Path(args.out) if args.out else SNAP_DIR / f"snap_{int(time.time())}.png"
        res = capture_snapshot(chosen_title, out, analyze_with_ai=args.analyze)
    else:
        out = Path(args.out) if args.out else RAW_DIR / f"mc_raw_{int(time.time())}.mp4"
        res = record_minecraft(
            chosen_title,
            out,
            duration=args.duration,
            fps=args.fps,
            vertical_crop=not args.keep_landscape,
        )

    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
