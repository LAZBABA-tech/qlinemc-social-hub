#!/usr/bin/env python3
"""
QLineMC Kendine Adapte Sistem & Ortam Dengeleyici (vds-habitat/adaptive_governor.py)
- CPU çekirdeği, boş RAM, GPU / GPU'suz VDS (Mesa3D) durumunu canlı ölçer.
- Sistemi en uygun profile otomatik adapte eder:
    * ULTRA_GPU    : Gerçek GPU + yeterli RAM -> 30fps, 540x960, RD=12, full QLineSoft bloom
    * BALANCED_VDS : GPU'suz çok çekirdekli VDS -> 24fps, 480x854, RD=8, Mesa llvmpipe dengeli
    * ECO_SAFE     : Sıkışık RAM (>%78) veya ≤4 vCPU -> 24fps, RD=6, hafif bloom, 1-2 thread FFmpeg
- Eski geçici render dosyalarını (Temp/qlinemc_*) temizleyerek bellek/disk dengesini korur.
"""

import argparse
import ctypes
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
HABITAT_DIR = ROOT_DIR / "vds-habitat"
PROFILE_PATH = HABITAT_DIR / "adaptive_profile.json"
MC_OPTIONS = HABITAT_DIR / "mc-runtime" / "options.txt"

sys.path.insert(0, str(HABITAT_DIR / "launcher"))
from qline_launcher import detect_gpu_and_mesa, update_shader_tuning


def get_memory_stats() -> dict:
    if sys.platform == "win32":
        class MEMORYSTATUSEX(ctypes.Structure):
            _fields_ = [
                ("dwLength", ctypes.c_ulong),
                ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong),
                ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong),
                ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong),
                ("ullAvailVirtual", ctypes.c_ulonglong),
                ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
            ]
        st = MEMORYSTATUSEX()
        st.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st))
        return {
            "ram_total_gb": round(st.ullTotalPhys / (1024 ** 3), 2),
            "ram_avail_gb": round(st.ullAvailPhys / (1024 ** 3), 2),
            "ram_load_pct": int(st.dwMemoryLoad),
            "page_avail_gb": round(st.ullAvailPageFile / (1024 ** 3), 2),
        }

    # Linux (/proc/meminfo)
    info = {}
    try:
        for ln in Path("/proc/meminfo").read_text(encoding="utf-8").splitlines():
            parts = ln.split(":")
            if len(parts) == 2:
                info[parts[0].strip()] = int(parts[1].strip().split()[0])  # kB
    except Exception:
        pass
    total_kb = max(1, info.get("MemTotal", 4 * 1024 * 1024))
    avail_kb = info.get("MemAvailable", info.get("MemFree", total_kb // 2))
    swap_free_kb = info.get("SwapFree", 0)
    load_pct = int(round((1 - (avail_kb / total_kb)) * 100))
    return {
        "ram_total_gb": round(total_kb / (1024 ** 2), 2),
        "ram_avail_gb": round(avail_kb / (1024 ** 2), 2),
        "ram_load_pct": max(0, min(100, load_pct)),
        "page_avail_gb": round(swap_free_kb / (1024 ** 2), 2),
    }


def cleanup_temp_files(prune_raw: bool = False, keep_raw: int = 8) -> dict:
    tmp_root = Path(tempfile.gettempdir())
    removed = 0
    freed_mb = 0.0
    raw_pruned = 0
    for item in tmp_root.glob("qlinemc_*"):
        try:
            if item.is_dir():
                size = sum(f.stat().st_size for f in item.rglob("*") if f.is_file())
                shutil.rmtree(item, ignore_errors=True)
                removed += 1
                freed_mb += size / (1024 * 1024)
        except Exception:
            pass
    if prune_raw:
        raw_dir = ROOT_DIR / "assets" / "raw_captures"
        if raw_dir.exists():
            raws = sorted(raw_dir.glob("*.mp4"), key=lambda p: p.stat().st_mtime, reverse=True)
            for old_f in raws[keep_raw:]:
                try:
                    freed_mb += old_f.stat().st_size / (1024 * 1024)
                    old_f.unlink(missing_ok=True)
                    raw_pruned += 1
                except Exception:
                    pass
        snap_dir = ROOT_DIR / "assets" / "snapshots"
        if snap_dir.exists():
            snaps = sorted(snap_dir.glob("*.png"), key=lambda p: p.stat().st_mtime, reverse=True)
            for old_s in snaps[15:]:
                try:
                    freed_mb += old_s.stat().st_size / (1024 * 1024)
                    old_s.unlink(missing_ok=True)
                    raw_pruned += 1
                except Exception:
                    pass
    disk = shutil.disk_usage(ROOT_DIR)
    return {
        "temp_dirs_cleaned": removed,
        "stale_media_pruned": raw_pruned,
        "freed_mb": round(freed_mb, 2),
        "disk_free_gb": round(disk.free / (1024 ** 3), 2),
    }


def decide_profile() -> dict:
    cpus = os.cpu_count() or 4
    mem = get_memory_stats()
    hw = detect_gpu_and_mesa()

    if mem["ram_load_pct"] >= 82 or mem["ram_avail_gb"] < 2.2 or cpus <= 4:
        mode = "ECO_SAFE"
        cfg = {
            "render_distance": 6,
            "fps": 24,
            "width": 480,
            "height": 854,
            "ffmpeg_threads": 2,
            "mesa_threads": max(2, cpus - 1),
            "shader": {"warmth": 1.03, "bloom": 0.12, "saturation": 1.14, "vignette": 0.20},
            "reason": f"RAM yükü %{mem['ram_load_pct']} (boş {mem['ram_avail_gb']} GB) -> Düşük bellek korumalı ECO_SAFE profili seçildi.",
        }
    elif hw["vds_gpu_less_detected"]:
        mode = "BALANCED_VDS"
        cfg = {
            "render_distance": 8,
            "fps": 24,
            "width": 480,
            "height": 854,
            "ffmpeg_threads": max(2, min(4, cpus // 2)),
            "mesa_threads": max(2, cpus - 2),
            "shader": {"warmth": 1.04, "bloom": 0.18, "saturation": 1.16, "vignette": 0.22},
            "reason": f"GPU'suz Windows Server VDS algılandı ({cpus} vCPU) -> Mesa3D llvmpipe BALANCED_VDS profili seçildi.",
        }
    else:
        mode = "ULTRA_GPU"
        cfg = {
            "render_distance": 12,
            "fps": 30,
            "width": 540,
            "height": 960,
            "ffmpeg_threads": 2,
            "mesa_threads": 0,
            "shader": {"warmth": 1.05, "bloom": 0.24, "saturation": 1.18, "vignette": 0.22},
            "reason": f"Yerel GPU ({hw['gpu_detected']}) + {cpus} CPU + {mem['ram_avail_gb']} GB boş RAM -> ULTRA_GPU profili seçildi.",
        }

    return {
        "ok": True,
        "mode": mode,
        "cpus": cpus,
        "memory": mem,
        "hardware": hw,
        "settings": cfg,
        "evaluated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }


def apply_profile(profile: dict, prune_raw: bool = False) -> dict:
    s = profile["settings"]
    sh = s["shader"]

    # 1. QLineSoft v1.0 GLSL shader'ını mevcut donanıma göre kalibre et & paketle
    shader_res = update_shader_tuning(sh["warmth"], sh["bloom"], sh["saturation"], sh["vignette"])

    # 2. Bağımsız QLineBotLauncher mc-runtime/options.txt ayarlarını dengele
    if MC_OPTIONS.exists():
        lines = MC_OPTIONS.read_text(encoding="utf-8", errors="ignore").splitlines()
        kv = {}
        for ln in lines:
            if ":" in ln:
                k, v = ln.split(":", 1)
                kv[k.strip()] = v.strip()
        kv["renderDistance"] = str(s["render_distance"])
        kv["maxFps"] = str(max(30, s["fps"] * 2))
        kv["pauseOnLostFocus"] = "false"
        kv["chatVisibility"] = "2"
        kv["overrideWidth"] = str(s["width"])
        kv["overrideHeight"] = str(s["height"])
        MC_OPTIONS.write_text("\n".join(f"{k}:{v}" for k, v in kv.items()) + "\n", encoding="utf-8")

    # 3. Geçici klasör & eski ham klip temizliği
    cleaned = cleanup_temp_files(prune_raw=prune_raw)
    profile["cleanup"] = cleaned
    profile["shader_sync"] = shader_res.get("synced", [])
    PROFILE_PATH.write_text(json.dumps(profile, ensure_ascii=False, indent=2), encoding="utf-8")
    return profile


def main():
    parser = argparse.ArgumentParser(description="QLineMC Adaptif Ortam Dengeleyici")
    parser.add_argument("--apply", action="store_true", help="Seçilen profili shader ve istemciye uygula")
    parser.add_argument("--prune-raw", action="store_true", help="Eski ham klipleri (son 8 hariç) ve eski snapshotları temizle")
    args = parser.parse_args()

    prof = decide_profile()
    if args.apply:
        prof = apply_profile(prof, prune_raw=args.prune_raw)

    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(prof, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
