#!/usr/bin/env python3
"""
QLineBotLauncher Bağımsız Minecraft 1.21.4 + Fabric + Sodium + Iris Kurucusu
(vds-habitat/launcher/setup_mc_runtime.py)
----------------------------------------------------------------------------
Windows veya Ubuntu VDS üzerinde sıfırdan tek komutla `vds-habitat/mc-runtime`
içine bağımsız Minecraft 1.21.4 + Fabric Loader + Sodium + Iris + QLineSoft v1.0
shader + temiz `options.txt` kurar (0 PrismLauncher bağımlılığı!).
"""

import argparse
import json
import sys
import urllib.request
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
HABITAT_DIR = ROOT_DIR / "vds-habitat"
MC_DIR = HABITAT_DIR / "mc-runtime"
MC_VERSION = "1.21.4"

sys.path.insert(0, str(HABITAT_DIR / "launcher"))
from qline_launcher import build_shader_zip, set_active_shader


def download_modrinth_mod(slug: str, mc_version: str, mods_dir: Path) -> str:
    existing = list(mods_dir.glob(f"{slug}*.jar"))
    if existing:
        return existing[0].name
    hdr = {"User-Agent": "QLineMC-Runtime-Setup/2.1"}
    url = f"https://api.modrinth.com/v2/project/{slug}/version"
    req = urllib.request.Request(url, headers=hdr)
    with urllib.request.urlopen(req, timeout=20) as r:
        versions = json.loads(r.read().decode("utf-8"))
    pick = next(
        (v for v in versions if mc_version in v.get("game_versions", []) and "fabric" in v.get("loaders", [])),
        None,
    )
    if not pick:
        raise RuntimeError(f"Modrinth üzerinde {slug} ({mc_version} fabric) bulunamadı.")
    f = next((x for x in pick.get("files", []) if x.get("primary") or x["filename"].endswith(".jar")), pick["files"][0])
    dst = mods_dir / f["filename"]
    dreq = urllib.request.Request(f["url"], headers=hdr)
    with urllib.request.urlopen(dreq, timeout=45) as resp:
        dst.write_bytes(resp.read())
    return dst.name


def setup_runtime(width: int = 540, height: int = 960, render_distance: int = 8) -> dict:
    import minecraft_launcher_lib as mll

    MC_DIR.mkdir(parents=True, exist_ok=True)
    mods_dir = MC_DIR / "mods"
    mods_dir.mkdir(parents=True, exist_ok=True)

    installed = [v["id"] for v in mll.utils.get_installed_versions(str(MC_DIR))]
    fabric_id = next((v for v in installed if "fabric-loader" in v and MC_VERSION in v), None)

    if not fabric_id:
        print(f"[MC-Runtime] Minecraft {MC_VERSION} + Fabric Loader indiriliyor...", flush=True)
        mll.fabric.install_fabric(MC_VERSION, str(MC_DIR))
        installed = [v["id"] for v in mll.utils.get_installed_versions(str(MC_DIR))]
        fabric_id = next((v for v in installed if "fabric-loader" in v and MC_VERSION in v), MC_VERSION)

    mods = []
    for slug in ("sodium", "iris", "fabric-api"):
        try:
            mods.append(download_modrinth_mod(slug, MC_VERSION, mods_dir))
        except Exception as exc:
            mods.append(f"{slug}:atlandi({exc})")

    # QLineSoft v1.0 VDS shader'ını derle ve varsayılan olarak kilitle (GPU'suz Ubuntu VDS dostu!)
    build_shader_zip()
    iris_cfg = MC_DIR / "config" / "iris.properties"
    if not iris_cfg.exists():
        set_active_shader("QLineSoft_v1.0.zip")

    # Temiz options.txt (sohbet kapalı, ses kapalı, pause kapalı, 9:16 pencere)
    opts_path = MC_DIR / "options.txt"
    if not opts_path.exists():
        opts_path.write_text(
            "\n".join(
                [
                    f"renderDistance:{render_distance}",
                    "maxFps:60",
                    "pauseOnLostFocus:false",
                    "chatVisibility:2",
                    "soundCategory_master:0.0",
                    f"overrideWidth:{width}",
                    f"overrideHeight:{height}",
                    "fullscreen:false",
                    "fov:0.0",
                    "gamma:1.0",
                ]
            )
            + "\n",
            encoding="utf-8",
        )

    return {
        "ok": True,
        "mc_dir": str(MC_DIR),
        "fabric_version": fabric_id,
        "mods": mods,
        "shader_ready": (MC_DIR / "shaderpacks" / "QLineSoft_v1.0.zip").exists(),
    }


def main():
    parser = argparse.ArgumentParser(description="QLineBotLauncher Bağımsız MC 1.21.4 Runtime Kurucu")
    parser.add_argument("--width", type=int, default=540)
    parser.add_argument("--height", type=int, default=960)
    parser.add_argument("--rd", type=int, default=8)
    args = parser.parse_args()

    sys.stdout.reconfigure(encoding="utf-8")
    res = setup_runtime(width=args.width, height=args.height, render_distance=args.rd)
    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
