#!/usr/bin/env python3
"""
QLineBotLauncher v2.0 — %100 Bağımsız, Yalnızca Kod/Panel ile Açılan Özel Minecraft Launcher
--------------------------------------------------------------------------------------------
- PrismLauncher veya başka hiçbir harici launcher'a bağımlılığı YOKTUR!
- Kendi izole runtime'ında (vds-habitat/mc-runtime) resmi Fabric 1.21.4 + Sodium + Iris
  üzerinden doğrudan java.exe ile Minecraft'ı 540x960 (9:16) dikey açar ve
  --quickPlayMultiplayer ile doğrudan hedef sunucuya bağlanır.
- Yalnızca dahili SHA-256 token (.launcher_secret) ile açılır.
- GPU'suz Windows Server VDS için Mesa3D llvmpipe (opengl32.dll) enjeksiyonu destekler.
- Tek komutla / panelden aktif Shader paketini (MakeUp-UltraFast, Complementary Unbound,
  QLineSoft v1.0) değiştirir.
"""

import argparse
import hashlib
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import time
import uuid
import zipfile
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
HABITAT_DIR = ROOT_DIR / "vds-habitat"
LAUNCHER_DIR = HABITAT_DIR / "launcher"
SHADER_SRC = HABITAT_DIR / "shaders" / "QLineSoft_v1.0"
SHADER_ZIP = HABITAT_DIR / "shaders" / "QLineSoft_v1.0.zip"
MESA_DIR = HABITAT_DIR / "mesa"
VDS_MC_DIR = HABITAT_DIR / "mc-runtime"
SECRET_FILE = LAUNCHER_DIR / ".launcher_secret"
STATE_FILE = LAUNCHER_DIR / "launcher_state.json"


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
    SHADER_ZIP.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(SHADER_ZIP, "w", zipfile.ZIP_DEFLATED) as zf:
        for file_path in SHADER_SRC.rglob("*"):
            if file_path.is_file():
                zf.write(file_path, arcname=file_path.relative_to(SHADER_SRC).as_posix())
    sp = VDS_MC_DIR / "shaderpacks"
    sp.mkdir(parents=True, exist_ok=True)
    shutil.copy2(SHADER_ZIP, sp / SHADER_ZIP.name)
    return SHADER_ZIP


def list_available_shaders() -> list[str]:
    sp = VDS_MC_DIR / "shaderpacks"
    sp.mkdir(parents=True, exist_ok=True)
    return sorted([f.name for f in sp.glob("*.zip")])


def get_active_shader() -> str:
    iris_cfg = VDS_MC_DIR / "config" / "iris.properties"
    if iris_cfg.exists():
        for ln in iris_cfg.read_text(encoding="utf-8-sig", errors="ignore").splitlines():
            if ln.startswith("shaderPack="):
                return ln.split("=", 1)[1].strip()
    return ""


def set_active_shader(shader_filename: str) -> dict:
    available = list_available_shaders()
    if shader_filename not in available:
        raise FileNotFoundError(f"Shader bulunamadı: {shader_filename}. Mevcutlar: {available}")
    cfg_dir = VDS_MC_DIR / "config"
    cfg_dir.mkdir(parents=True, exist_ok=True)
    shadow_dist = 0 if "qlinesoft" in shader_filename.lower() else 12
    (cfg_dir / "iris.properties").write_text(
        f"shaderPack={shader_filename}\n"
        "enableShaders=true\n"
        f"maxShadowRenderDistance={shadow_dist}\n"
        "allowUnknownShaders=true\n",
        encoding="utf-8",
    )
    return {"ok": True, "active_shader": shader_filename, "shadow_distance": shadow_dist, "available": available}


def find_fabric_version() -> str:
    import minecraft_launcher_lib as mll

    installed = [v["id"] for v in mll.utils.get_installed_versions(str(VDS_MC_DIR))]
    for vid in installed:
        if "fabric-loader" in vid and "1.21.4" in vid:
            return vid
    for vid in installed:
        if "fabric-loader" in vid:
            return vid
    if "1.21.4" in installed:
        return "1.21.4"
    raise RuntimeError("Bağımsız Fabric 1.21.4 runtime kurulmamış (vds-habitat/mc-runtime).")


def detect_gpu_and_mesa() -> dict:
    is_win = sys.platform == "win32"
    gpu_name = "Bilinmiyor"
    if is_win:
        has_mesa = (MESA_DIR / "opengl32.dll").exists()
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
    else:
        has_mesa = any(
            Path(p).exists()
            for p in (
                "/usr/lib/x86_64-linux-gnu/dri/swrast_dri.so",
                "/usr/lib/aarch64-linux-gnu/dri/swrast_dri.so",
                "/usr/lib64/dri/swrast_dri.so",
            )
        )
        try:
            out = subprocess.check_output(["lspci"], text=True, stderr=subprocess.DEVNULL, timeout=4)
            vga = [ln.split(":", 2)[-1].strip() for ln in out.splitlines() if "VGA" in ln or "3D" in ln or "Display" in ln]
            gpu_name = ", ".join(vga) if vga else "Headless Linux VDS"
        except Exception:
            gpu_name = "Headless Linux VDS"

    is_headless_vds = any(
        k in gpu_name.lower()
        for k in ("microsoft basic", "virtio", "vmware", "qemu", "hyper-v", "remote", "cirrus", "bochs", "headless", "llvmpipe", "red hat")
    )
    return {
        "platform": sys.platform,
        "gpu_detected": gpu_name,
        "vds_gpu_less_detected": is_headless_vds,
        "mesa_llvmpipe_ready": has_mesa,
        "mesa_dir": str(MESA_DIR),
    }


def save_state(st: dict) -> None:
    STATE_FILE.write_text(json.dumps(st, ensure_ascii=False, indent=2), encoding="utf-8")


def _pid_alive(pid: int) -> bool:
    if sys.platform == "win32":
        chk = subprocess.run(["tasklist", "/FI", f"PID eq {pid}"], capture_output=True, text=True)
        return str(pid) in chk.stdout
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def read_state() -> dict:
    if STATE_FILE.exists():
        try:
            st = json.loads(STATE_FILE.read_text(encoding="utf-8"))
            pid = st.get("pid")
            if st.get("running") and pid and not _pid_alive(int(pid)):
                st["running"] = False
                st["pid"] = None
                save_state(st)
            return st
        except Exception:
            pass
    return {"running": False, "pid": None}


def launch_standalone(server: str, username: str, software_gl: bool, width: int = 540, height: int = 960) -> dict:
    import minecraft_launcher_lib as mll

    ver_id = find_fabric_version()
    java_exe = shutil.which("java") or "java"
    offline_uuid = str(uuid.uuid3(uuid.NAMESPACE_DNS, f"OfflinePlayer:{username}"))

    options = {
        "username": username,
        "uuid": offline_uuid,
        "token": "0",
        "executablePath": java_exe,
        "jvmArguments": ["-Xms1G", "-Xmx3G", "-XX:+UseG1GC"],
        "customResolution": True,
        "resolutionWidth": str(width),
        "resolutionHeight": str(height),
        "launcherName": "QLineBotLauncher",
        "launcherVersion": "2.0",
    }
    if server:
        options["server"] = server.split(":")[0]
        if ":" in server:
            options["port"] = server.split(":")[1]

    cmd = mll.command.get_minecraft_command(ver_id, str(VDS_MC_DIR), options)
    if server and "--quickPlayMultiplayer" not in cmd:
        cmd.extend(["--quickPlayMultiplayer", server])

    env = os.environ.copy()
    is_win = sys.platform == "win32"
    if not is_win:
        env["DISPLAY"] = env.get("DISPLAY") or ":99"
    if software_gl or (is_win and (MESA_DIR / "opengl32.dll").exists()) or (not is_win and detect_gpu_and_mesa()["vds_gpu_less_detected"]):
        env["LIBGL_ALWAYS_SOFTWARE"] = "1"
        env["GALLIUM_DRIVER"] = "llvmpipe"
        env["MESA_GL_VERSION_OVERRIDE"] = "4.5"
        env["MESA_GLSL_VERSION_OVERRIDE"] = "450"
        env["LP_NUM_THREADS"] = str(max(2, (os.cpu_count() or 4) - 1))
        if is_win:
            env["PATH"] = f"{MESA_DIR};{env.get('PATH', '')}"

    proc = subprocess.Popen(
        cmd,
        cwd=str(VDS_MC_DIR),
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    st = {
        "running": True,
        "pid": proc.pid,
        "mode": "standalone_qline_launcher_v2",
        "version": ver_id,
        "server": server,
        "profile": username,
        "shader": get_active_shader(),
        "software_gl": software_gl,
        "resolution": f"{width}x{height}",
        "started_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    save_state(st)
    return {"ok": True, **st}


def update_shader_tuning(warmth: float, bloom: float, saturation: float, vignette: float) -> dict:
    fsh = SHADER_SRC / "shaders" / "final.fsh"
    text = fsh.read_text(encoding="utf-8")
    text = re.sub(r"#define QLINE_WARMTH [0-9.]+", f"#define QLINE_WARMTH {warmth:.2f}", text)
    text = re.sub(r"#define QLINE_BLOOM [0-9.]+", f"#define QLINE_BLOOM {bloom:.2f}", text)
    text = re.sub(r"#define QLINE_SATURATION [0-9.]+", f"#define QLINE_SATURATION {saturation:.2f}", text)
    text = re.sub(r"#define QLINE_VIGNETTE [0-9.]+", f"#define QLINE_VIGNETTE {vignette:.2f}", text)
    fsh.write_text(text, encoding="utf-8")
    build_shader_zip()
    return {"ok": True, "shader": SHADER_ZIP.name, "warmth": warmth, "bloom": bloom, "saturation": saturation, "vignette": vignette}


def main():
    parser = argparse.ArgumentParser(description="QLineBotLauncher v2.0 (Standalone Zero-Prism Minecraft Launcher)")
    parser.add_argument("--action", required=True, choices=["status", "build-shader", "set-shader", "tune-shader", "launch", "stop"])
    parser.add_argument("--token", default="")
    parser.add_argument("--server", default="127.0.0.1:25565")
    parser.add_argument("--profile", default="QLineCam")
    parser.add_argument("--shader", default="")
    parser.add_argument("--software-gl", action="store_true")
    parser.add_argument("--width", type=int, default=540)
    parser.add_argument("--height", type=int, default=960)
    parser.add_argument("--warmth", type=float, default=1.04)
    parser.add_argument("--bloom", type=float, default=0.22)
    parser.add_argument("--saturation", type=float, default=1.16)
    parser.add_argument("--vignette", type=float, default=0.24)
    args = parser.parse_args()

    token = ensure_secret()
    if args.action == "status":
        try:
            ver_id = find_fabric_version()
            runtime_ready = True
        except Exception:
            ver_id = "Kurulum Gerekli"
            runtime_ready = False
        res = {
            "ok": True,
            "standalone": True,
            "prism_dependency": False,
            "launcher_locked": True,
            "token_fingerprint": hashlib.sha256(token.encode()).hexdigest()[:12],
            "runtime_ready": runtime_ready,
            "fabric_version": ver_id,
            "shader_name": get_active_shader() or "Seçilmedi",
            "available_shaders": list_available_shaders(),
            "shader_zip_ready": SHADER_ZIP.exists(),
            "runtime_state": read_state(),
            "hardware": detect_gpu_and_mesa(),
        }
    elif args.action == "build-shader":
        z = build_shader_zip()
        res = {"ok": True, "shader_zip": str(z), "size_bytes": z.stat().st_size, "available": list_available_shaders()}
    elif args.action == "set-shader":
        verify_token(args.token)
        res = set_active_shader(args.shader)
    elif args.action == "tune-shader":
        verify_token(args.token)
        res = update_shader_tuning(args.warmth, args.bloom, args.saturation, args.vignette)
    elif args.action == "launch":
        verify_token(args.token)
        res = launch_standalone(args.server, args.profile, args.software_gl, args.width, args.height)
    else:
        verify_token(args.token)
        st = read_state()
        if st.get("pid"):
            if sys.platform == "win32":
                subprocess.run(["taskkill", "/PID", str(st["pid"]), "/T", "/F"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            else:
                try:
                    import signal
                    os.kill(int(st["pid"]), signal.SIGTERM)
                except OSError:
                    pass
        save_state({"running": False, "pid": None})
        res = {"ok": True, "stopped": True}

    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
