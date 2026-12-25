#!/usr/bin/env python3
"""
QLineBotLauncher — Yalnızca Kod/API ile Açılan Özel QLineMC Kamera Launcher'ı
-----------------------------------------------------------------------------
- İnsan GUI'si veya masaüstü kısayolu yoktur; yalnızca dahili kriptografik
  token (vds-habitat/launcher/.launcher_secret) ile kod tarafından çalıştırılır.
- GPU'suz Windows Server VDS desteği:
    * --software-gl aktifse Mesa3D llvmpipe (vds-habitat/mesa/opengl32.dll)
      ortamını enjekte ederek ekran kartsız sunucuda OpenGL 4.5 açar!
- Kendine has QLineSoft_v1.0.zip shader paketini Iris yapılandırmasına otomatik kilitler.
- Hile/PvP modu barındırmaz; sadece saf Fabric 1.21.4 + Sodium + Iris + QLineSoft.
- Doğrudan Java prosesini başlatabilir veya yerel kurulu QLineCam-Studio ortamını
  başsız/pencere kontrollü olarak yönetip PID kaydını tutar.
"""

import argparse
import hashlib
import json
import os
import secrets
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
HABITAT_DIR = ROOT_DIR / "vds-habitat"
LAUNCHER_DIR = HABITAT_DIR / "launcher"
SHADER_SRC = HABITAT_DIR / "shaders" / "QLineSoft_v1.0"
SHADER_ZIP = HABITAT_DIR / "shaders" / "QLineSoft_v1.0.zip"
MESA_DIR = HABITAT_DIR / "mesa"
SECRET_FILE = LAUNCHER_DIR / ".launcher_secret"
STATE_FILE = LAUNCHER_DIR / "launcher_state.json"

PRISM_INST = Path(os.environ.get("APPDATA", "")) / "PrismLauncher" / "instances" / "QLineCam-Studio"
PRISM_EXE = Path(r"C:\Users\yusuf\AppData\Local\Programs\PrismLauncher\prismlauncher.exe")
VDS_MC_DIR = HABITAT_DIR / "mc-runtime"


def ensure_secret() -> str:
    LAUNCHER_DIR.mkdir(parents=True, exist_ok=True)
    if not SECRET_FILE.exists():
        token = "qline_bot_" + secrets.token_hex(24)
        SECRET_FILE.write_text(token, encoding="utf-8")
    return SECRET_FILE.read_text(encoding="utf-8").strip()


def verify_token(provided: str) -> None:
    expected = ensure_secret()
    if not provided or not secrets.compare_digest(provided.strip(), expected):
        raise PermissionError("Erişim reddedildi: QLineBotLauncher yalnızca yetkili kod tokenı ile açılabilir.")


def build_shader_zip() -> Path:
    """QLineSoft_v1.0 GLSL shader kaynaklarından Iris/OptiFine uyumlu .zip paketi oluşturur."""
    SHADER_ZIP.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(SHADER_ZIP, "w", zipfile.ZIP_DEFLATED) as zf:
        for file_path in SHADER_SRC.rglob("*"):
            if file_path.is_file():
                rel = file_path.relative_to(SHADER_SRC).as_posix()
                zf.write(file_path, arcname=rel)
    return SHADER_ZIP


def sync_shader_to_runtime() -> list[str]:
    """QLineSoft_v1.0.zip shader paketini hem VDS runtime hem yerel QLineCam-Studio klasörüne kilitler."""
    zip_path = build_shader_zip()
    synced = []
    targets = [VDS_MC_DIR]
    if PRISM_INST.exists():
        targets.append(PRISM_INST / ".minecraft")

    for mc_dir in targets:
        sp_dir = mc_dir / "shaderpacks"
        cfg_dir = mc_dir / "config"
        sp_dir.mkdir(parents=True, exist_ok=True)
        cfg_dir.mkdir(parents=True, exist_ok=True)
        dst = sp_dir / zip_path.name
        shutil.copy2(zip_path, dst)
        (cfg_dir / "iris.properties").write_text(
            f"shaderPack={zip_path.name}\n"
            "enableShaders=true\n"
            "maxShadowRenderDistance=0\n"
            "allowUnknownShaders=true\n",
            encoding="utf-8",
        )
        synced.append(str(dst))
    return synced


def detect_gpu_and_mesa() -> dict:
    has_mesa = (MESA_DIR / "opengl32.dll").exists()
    gpu_name = "Bilinmiyor"
    try:
        out = subprocess.check_output(
            ["powershell", "-NoProfile", "-Command", "(Get-CimInstance Win32_VideoController | Select-Object -ExpandProperty Name) -join ', '"],
            text=True,
            timeout=5,
        ).strip()
        if out:
            gpu_name = out
    except Exception:
        pass
    is_headless_vds = any(k in gpu_name.lower() for k in ("microsoft basic", "virtio", "vmware", "qemu", "hyper-v", "remote"))
    return {
        "gpu_detected": gpu_name,
        "vds_gpu_less_detected": is_headless_vds,
        "mesa_llvmpipe_ready": has_mesa,
        "mesa_dir": str(MESA_DIR),
    }


def save_state(st: dict) -> None:
    STATE_FILE.write_text(json.dumps(st, ensure_ascii=False, indent=2), encoding="utf-8")


def read_state() -> dict:
    if STATE_FILE.exists():
        try:
            return json.loads(STATE_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"running": False, "pid": None}


def launch_camera(server: str, profile: str, software_gl: bool) -> dict:
    synced = sync_shader_to_runtime()
    env = os.environ.copy()
    if software_gl or (MESA_DIR / "opengl32.dll").exists():
        # GPU'suz Windows Server VDS icin Mesa3D llvmpipe software OpenGL 4.5 enjeksiyonu
        env["GALLIUM_DRIVER"] = "llvmpipe"
        env["MESA_GL_VERSION_OVERRIDE"] = "4.5"
        env["MESA_GLSL_VERSION_OVERRIDE"] = "450"
        env["LP_NUM_THREADS"] = str(max(2, (os.cpu_count() or 4) - 1))
        env["PATH"] = f"{MESA_DIR};{env.get('PATH', '')}"

    if PRISM_EXE.exists() and PRISM_INST.exists():
        cmd = [str(PRISM_EXE), "--launch", "QLineCam-Studio", "--profile", profile, "--server", server]
        mode = "qlinecam_isolated_runtime"
    else:
        raise FileNotFoundError(
            "VDS Minecraft runtime henüz kurulmamış. Önce vds-habitat/setup-vds-windows-server.ps1 scriptini çalıştırın."
        )

    proc = subprocess.Popen(cmd, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    st = {
        "running": True,
        "pid": proc.pid,
        "mode": mode,
        "server": server,
        "profile": profile,
        "shader": SHADER_ZIP.name,
        "software_gl": software_gl,
        "started_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    save_state(st)
    return {"ok": True, **st, "synced_shaders": synced}


def update_shader_tuning(warmth: float, bloom: float, saturation: float, vignette: float) -> dict:
    fsh = SHADER_SRC / "shaders" / "final.fsh"
    text = fsh.read_text(encoding="utf-8")
    import re
    text = re.sub(r"#define QLINE_WARMTH [0-9.]+", f"#define QLINE_WARMTH {warmth:.2f}", text)
    text = re.sub(r"#define QLINE_BLOOM [0-9.]+", f"#define QLINE_BLOOM {bloom:.2f}", text)
    text = re.sub(r"#define QLINE_SATURATION [0-9.]+", f"#define QLINE_SATURATION {saturation:.2f}", text)
    text = re.sub(r"#define QLINE_VIGNETTE [0-9.]+", f"#define QLINE_VIGNETTE {vignette:.2f}", text)
    fsh.write_text(text, encoding="utf-8")
    synced = sync_shader_to_runtime()
    return {"ok": True, "shader": SHADER_ZIP.name, "warmth": warmth, "bloom": bloom, "saturation": saturation, "vignette": vignette, "synced": synced}


def main():
    parser = argparse.ArgumentParser(description="QLineBotLauncher (Code-Only Controlled Minecraft Camera Launcher)")
    parser.add_argument("--action", required=True, choices=["status", "build-shader", "tune-shader", "launch", "stop"])
    parser.add_argument("--token", default="", help="Yetkili dahili launcher tokenı")
    parser.add_argument("--server", default="127.0.0.1:25565")
    parser.add_argument("--profile", default="zenginadamlar")
    parser.add_argument("--software-gl", action="store_true")
    parser.add_argument("--warmth", type=float, default=1.04)
    parser.add_argument("--bloom", type=float, default=0.22)
    parser.add_argument("--saturation", type=float, default=1.16)
    parser.add_argument("--vignette", type=float, default=0.24)
    args = parser.parse_args()

    token = ensure_secret()
    if args.action == "status":
        zip_ready = SHADER_ZIP.exists()
        res = {
            "ok": True,
            "launcher_locked": True,
            "token_fingerprint": hashlib.sha256(token.encode()).hexdigest()[:12],
            "shader_name": "QLineSoft v1.0",
            "shader_zip_ready": zip_ready,
            "shader_zip_path": str(SHADER_ZIP),
            "runtime_state": read_state(),
            "hardware": detect_gpu_and_mesa(),
        }
    elif args.action == "build-shader":
        synced = sync_shader_to_runtime()
        res = {"ok": True, "shader_zip": str(SHADER_ZIP), "size_bytes": SHADER_ZIP.stat().st_size, "synced": synced}
    elif args.action == "tune-shader":
        verify_token(args.token)
        res = update_shader_tuning(args.warmth, args.bloom, args.saturation, args.vignette)
    elif args.action == "launch":
        verify_token(args.token)
        res = launch_camera(args.server, args.profile, args.software_gl)
    else:
        verify_token(args.token)
        st = read_state()
        if st.get("pid"):
            subprocess.run(["taskkill", "/PID", str(st["pid"]), "/T", "/F"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        save_state({"running": False, "pid": None})
        res = {"ok": True, "stopped": True}

    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
