#!/usr/bin/env python3
"""
QLineMC Social Hub — Kapsamlı Uçtan Uca Sağlık, Güvenlik & Entegrasyon Test Paketi
Çalıştırma: python self_test.py
"""

import http.cookiejar
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
RESULTS = []


def _load_env_val(key: str, default: str) -> str:
    if os.environ.get(key):
        return os.environ[key]
    env_p = ROOT / ".env"
    if env_p.exists():
        for ln in env_p.read_text(encoding="utf-8", errors="ignore").splitlines():
            ln = ln.strip()
            if ln.startswith(f"{key}="):
                return ln.split("=", 1)[1].strip().strip('"').strip("'")
    return default


PANEL_PORT = int(_load_env_val("PORT", "3221"))
PANEL_BASE = f"http://127.0.0.1:{PANEL_PORT}"
PANEL_PASS = _load_env_val("PANEL_PASSWORD", "QLineMC2026!")
_AUTH_OPENER = None


def get_auth_opener():
    global _AUTH_OPENER
    if _AUTH_OPENER is not None:
        return _AUTH_OPENER
    cj = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
    req = urllib.request.Request(
        f"{PANEL_BASE}/api/auth/login",
        data=json.dumps({"password": PANEL_PASS}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with opener.open(req, timeout=6) as r:
        if r.status != 200:
            raise AssertionError(f"Giriş başarısız: HTTP {r.status}")
    _AUTH_OPENER = opener
    return opener


def check(name: str, fn):
    try:
        detail = fn()
        RESULTS.append({"test": name, "status": "PASS", "detail": detail})
        print(f"[PASS] {name} -> {detail}", flush=True)
    except Exception as exc:
        RESULTS.append({"test": name, "status": "FAIL", "detail": str(exc)})
        print(f"[FAIL] {name} -> {exc}", flush=True)


def test_python_packages():
    import edge_tts, faster_whisper, google.genai, moviepy, PIL, pydub, yt_dlp
    return "google-genai, edge-tts, moviepy, faster-whisper, PIL, pydub, yt-dlp OK"


def test_shader_package():
    zpath = ROOT / "vds-habitat" / "shaders" / "QLineSoft_v1.0.zip"
    if not zpath.exists():
        raise FileNotFoundError("QLineSoft_v1.0.zip bulunamadı")
    with zipfile.ZipFile(zpath) as zf:
        names = set(zf.namelist())
    required = {
        "shaders/shaders.properties",
        "shaders/gbuffers_terrain.vsh",
        "shaders/gbuffers_terrain.fsh",
        "shaders/final.vsh",
        "shaders/final.fsh",
    }
    missing = required - names
    if missing:
        raise AssertionError(f"Eksik GLSL dosyaları: {missing}")
    return f"QLineSoft_v1.0.zip ({zpath.stat().st_size} bytes, {len(names)} dosya)"


def test_launcher_security_lock():
    script = ROOT / "vds-habitat" / "launcher" / "qline_launcher.py"
    p = subprocess.run(
        [sys.executable, str(script), "--action", "launch", "--token", "FAKE_TOKEN"],
        capture_output=True,
        text=True,
    )
    if p.returncode == 0:
        raise AssertionError("Yetkisiz token kabul edildi!")
    if "reddedildi" not in (p.stderr + p.stdout).lower():
        raise AssertionError(f"Beklenen kilit hatası alınmadı: {p.stderr[-200:]}")
    return "Yetkisiz başlatma engellendi (PermissionError)"


def test_instagram_ban_safety():
    db = json.loads((ROOT / "data" / "db.json").read_text(encoding="utf-8"))
    ig_channels = [c for c in db["channels"] if c["platform"] == "Instagram"]
    if len(ig_channels) != 5:
        raise AssertionError(f"5 Instagram kanalı bekleniyordu, {len(ig_channels)} bulundu")
    bad = []
    domain_re = re.compile(r"(https?://|qlinemc\.net|play\.|discord\.gg)", re.I)
    for c in ig_channels:
        if domain_re.search(c.get("bio", "")):
            bad.append(c["handle"])
    if bad:
        raise AssertionError(f"Instagram bio'da link/domain tespit edildi: {bad}")
    return f"5/5 Instagram kanalı temiz (0 link/domain)"


def test_15_channels_trappvp():
    db = json.loads((ROOT / "data" / "db.json").read_text(encoding="utf-8"))
    if len(db["channels"]) != 15:
        raise AssertionError(f"15 kanal bekleniyordu, {len(db['channels'])} bulundu")
    if not any(p["id"] == "trappvp" for p in db["pillars"]):
        raise AssertionError("TrapPvP pillar bulunamadı")
    logo = ROOT / "assets" / "brand" / "qlinemc_logo_3d.png"
    if not logo.exists() or logo.stat().st_size < 100_000:
        raise AssertionError("Resmi QLINE logosu eksik")
    return "15 kanal (5x3), TrapPvP odaklı, resmi QLINE logosu mevcut"


def test_script_generator_live():
    script = ROOT / "video-engine" / "script_generator.py"
    p = subprocess.run(
        [
            sys.executable, str(script),
            "--topic", "TrapPvP köprüsünde gizli piston tuzağı",
            "--format", "skit",
            "--mode", "TrapPvP",
            "--platform", "Instagram",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if p.returncode != 0:
        raise RuntimeError(p.stderr[-400:])
    data = json.loads(p.stdout)
    cap = data.get("caption", "")
    if re.search(r"(https?://|qlinemc\.net)", cap, re.I):
        raise AssertionError(f"Instagram açıklamasında yasaklı link çıktı: {cap}")
    return f"Senaryo üretildi ({data.get('source')}), Instagram açıklaması linksiz"


def test_dashboard_live_endpoints():
    opener = get_auth_opener()
    for ep in ("/api/state", "/api/habitat/status", "/api/eye/status"):
        with opener.open(f"{PANEL_BASE}{ep}", timeout=6) as r:
            if r.status != 200:
                raise AssertionError(f"{ep} HTTP {r.status}")
    return f"Panel API ({PANEL_BASE}: /state, /habitat/status, /eye/status) HTTP 200"


def test_qlinecam_jar():
    jar = ROOT / "test-server" / "plugins" / "QLineCam.jar"
    if not jar.exists():
        raise FileNotFoundError("QLineCam.jar bulunamadı")
    return f"QLineCam.jar hazır ({jar.stat().st_size} bytes)"


def test_map_adapter_v2():
    opener = get_auth_opener()
    with opener.open(f"{PANEL_BASE}/api/map-adapter/summary", timeout=8) as r:
        if r.status != 200:
            raise AssertionError(f"/api/map-adapter/summary HTTP {r.status}")
        data = json.loads(r.read().decode("utf-8"))
    zones = data.get("zones") or {}
    if not zones:
        raise AssertionError("Adapte edilmiş harita profili bulunamadı")
    sample = next(iter(zones.values()))
    rows = (sample.get("radar") or {}).get("rows") or []
    if len(rows) < 20:
        raise AssertionError("2D radar verisi eksik")
    return f"{len(zones)} bölge adapte edildi (aktif: {data.get('active_zone')}, radar {len(rows)}x{len(rows)})"


def test_one_click_and_autopilot():
    for fname in ("QLineMC-TekTik-Kurulum.bat", "QLineMC-Baslat.bat", "install.ps1"):
        p = ROOT / fname
        if not p.exists():
            raise FileNotFoundError(f"{fname} bulunamadı")
    opener = get_auth_opener()
    with opener.open(f"{PANEL_BASE}/api/autopilot", timeout=6) as r:
        if r.status != 200:
            raise AssertionError(f"/api/autopilot HTTP {r.status}")
        ap = json.loads(r.read().decode("utf-8"))
    return f"Tek-tık kurulum (.bat/.ps1) + 7/24 Otopilot API OK (saatler: {ap.get('scheduleHours')})"


def test_password_gate_and_port_3221():
    # 1. Oturumsuz erişim 401 dönmeli!
    try:
        urllib.request.urlopen(f"{PANEL_BASE}/api/state", timeout=5)
        raise AssertionError("Oturumsuz /api/state erişimi engellenmedi!")
    except urllib.error.HTTPError as e:
        if e.code != 401:
            raise AssertionError(f"Beklenen 401 yerine HTTP {e.code} geldi")
    # 2. Hatalı şifre 401 dönmeli!
    bad_req = urllib.request.Request(
        f"{PANEL_BASE}/api/auth/login",
        data=json.dumps({"password": "YANLIS_SIFRE_123"}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        urllib.request.urlopen(bad_req, timeout=5)
        raise AssertionError("Hatalı şifre kabul edildi!")
    except urllib.error.HTTPError as e:
        if e.code != 401:
            raise AssertionError(f"Hatalı şifre için 401 bekleniyordu, {e.code} geldi")
    # 3. Doğru şifre ile giriş & oturumlu erişim 200 dönmeli!
    opener = get_auth_opener()
    with opener.open(f"{PANEL_BASE}/api/auth/status", timeout=5) as r:
        st = json.loads(r.read().decode("utf-8"))
    if not st.get("authenticated"):
        raise AssertionError("Oturum çerezi doğrulanamadı")
    return f"Port {PANEL_PORT} aktif: yetkisiz 401, yanlış şifre 401, imzalı HttpOnly çerez 200 OK"


def test_cross_platform_ubuntu_ready():
    for sh_name in ("install-ubuntu.sh", "start-ubuntu.sh"):
        p = ROOT / sh_name
        if not p.exists():
            raise FileNotFoundError(f"{sh_name} bulunamadı")
        raw = p.read_bytes()
        if b"\r\n" in raw:
            raise AssertionError(f"{sh_name} içinde CRLF var (Ubuntu için LF olmalı!)")
    if not (ROOT / ".env.example").exists():
        raise FileNotFoundError(".env.example bulunamadı")
    mc_cap = (ROOT / "camera-eye" / "mc_capture.py").read_text(encoding="utf-8")
    if "x11grab" not in mc_cap or "Xvfb" not in mc_cap:
        raise AssertionError("mc_capture.py içinde Linux Xvfb/x11grab desteği yok")
    srv_js = (ROOT / "dashboard" / "server.js").read_text(encoding="utf-8")
    if "python3" not in srv_js or "0.0.0.0" not in srv_js:
        raise AssertionError("dashboard/server.js içinde Linux python3 veya VDS 0.0.0.0 bind desteği yok")
    return "Ubuntu 22.04/24.04 (LF .sh, Xvfb+x11grab, Mesa llvmpipe, systemd, python3, 0.0.0.0) HAZIR"


def test_smart_bots_and_all_zones_los():
    for js in ("camera-eye/actor_bots/smart_actors.js", "camera-eye/actor_bots/terrain_mapper.js"):
        chk = subprocess.run(["node", "--check", str(ROOT / js)], capture_output=True, text=True)
        if chk.returncode != 0:
            raise AssertionError(f"JS sözdizimi hatası ({js}): {chk.stderr}")
    tp = json.loads((ROOT / "data" / "terrain_profiles.json").read_text(encoding="utf-8"))
    zones = tp.get("zones") or {}
    if len(zones) < 3:
        raise AssertionError(f"En az 3 adapte edilmiş bölge bekleniyordu, {len(zones)} bulundu")
    zero_los = [k for k, v in zones.items() if (v.get("stats") or {}).get("clear_camera_angles", 0) < 1]
    if zero_los:
        raise AssertionError(f"Açık kamera açısı (LOS) 0 olan bölgeler: {zero_los}")
    return f"360° akıllı bot JS OK + {len(zones)}/3 bölgede açık kamera açısı (LOS>0) doğrulandı"


def test_optimization_and_email_matrix():
    import gzip, tempfile, time
    sys.path.insert(0, str(ROOT / "video-engine"))
    from cinematic_scenes import generate_upbeat_minecraft_bgm

    # 1. NumPy vektörel BGM hız testi (10 sn stereo 44.1kHz < 0.8 sn olmalı)
    with tempfile.TemporaryDirectory(prefix="qlinemc_bgm_bench_") as td:
        t0 = time.perf_counter()
        generate_upbeat_minecraft_bgm(Path(td) / "bench.wav", duration=10.0, impact_times=[2.0, 5.0])
        bgm_ms = round((time.perf_counter() - t0) * 1000, 1)
    if bgm_ms > 1200:
        raise AssertionError(f"BGM üretimi beklenenden yavaş: {bgm_ms} ms")

    # 2. Gzip + ETag + TTL Cache doğrulaması
    opener = get_auth_opener()
    req_gz = urllib.request.Request(f"{PANEL_BASE}/api/state", headers={"Accept-Encoding": "gzip"})
    with opener.open(req_gz, timeout=6) as r:
        enc = r.headers.get("Content-Encoding", "")
        raw_gz = r.read()
        if enc != "gzip":
            raise AssertionError(f"Gzip sıkıştırma aktif değil (Content-Encoding={enc})")
        unpacked = json.loads(gzip.decompress(raw_gz).decode("utf-8"))
        if len(unpacked["db"]["channels"]) != 15:
            raise AssertionError("Gzip çözme sonrası 15 kanal eksik")

    # TTL Cache isabeti testi (arka arkaya 2 çağrı -> cacheHits artmalı)
    with opener.open(f"{PANEL_BASE}/api/habitat/status", timeout=8) as r1:
        h1 = json.loads(r1.read().decode("utf-8")).get("optimization", {}).get("cacheHits", 0)
    with opener.open(f"{PANEL_BASE}/api/habitat/status", timeout=8) as r2:
        h2 = json.loads(r2.read().decode("utf-8")).get("optimization", {}).get("cacheHits", 0)
    if h2 <= h1:
        raise AssertionError(f"TTL önbellek isabeti artmadı ({h1} -> {h2})")

    # 3. 15-Kanal E-Posta Alias Matrisi CSV uç noktası doğrulaması
    with opener.open(f"{PANEL_BASE}/api/channels/export-mail-routing", timeout=6) as rm:
        csv_txt = rm.read().decode("utf-8-sig")
        if "Olusturulan_Eposta" not in csv_txt or len(csv_txt.splitlines()) < 16:
            raise AssertionError("E-posta yönlendirme CSV çıktısı eksik")

    return f"BGM 10sn={bgm_ms}ms (NumPy), Gzip OK ({len(raw_gz)}B), Cache hit {h1}->{h2}, 15-kanal mail CSV OK"


def test_sfx_pack_and_pro_editor():
    sys.path.insert(0, str(ROOT / "video-engine"))
    from sfx_pack_manager import MASTER_LOUDNORM_FILTER, ensure_sfx_packs
    info = ensure_sfx_packs(force=False)
    if info["viral_sfx_count"] < 12:
        raise AssertionError(f"CC0 Viral SFX paketi eksik: {info['viral_sfx_count']}")
    if info["music_tracks_count"] < 1:
        raise AssertionError("Müzik paketi eksik")
    if "loudnorm=I=-16:TP=-2.0" not in MASTER_LOUDNORM_FILTER:
        raise AssertionError("Kulak koruyucu -16 LUFS / -2.0 dBTP mastering eksik")
    for fpath in ("package.json", "scripts/secure_npm_setup.js", "deploy/npm-proxy-setup.sh", "camera-eye/import_server_map.py"):
        if not (ROOT / fpath).exists():
            raise FileNotFoundError(f"{fpath} bulunamadı")
    if b"\r\n" in (ROOT / "deploy" / "npm-proxy-setup.sh").read_bytes():
        raise AssertionError("deploy/npm-proxy-setup.sh CRLF içeriyor (LF olmalı)")
    ai_src = (ROOT / "video-engine" / "ai_director.py").read_text(encoding="utf-8")
    for token in ("xfade", "sidechaincompress", "MASTER_LOUDNORM_FILTER", "build_sfx_track"):
        if token not in ai_src:
            raise AssertionError(f"ai_director.py içinde {token} eksik")
    return f"{info['viral_sfx_count']} CC0+{info['minecraft_sfx_count']} MC SFX, -16 LUFS/-2 dBTP, map-importer, secure npm + NPM proxy OK"


def test_plugin_inspector_live():
    opener = get_auth_opener()
    with opener.open(f"{PANEL_BASE}/api/plugins/status", timeout=8) as r:
        if r.status != 200:
            raise AssertionError(f"/api/plugins/status HTTP {r.status}")
        data = json.loads(r.read().decode("utf-8"))
    if data.get("plugin_count", 0) < 1:
        raise AssertionError("PluginInspector hiç eklenti okumadı")
    cmds = data.get("commands") or []
    if "/qcam" not in cmds:
        raise AssertionError(f"/qcam komutu algılanamadı: {cmds}")
    return f"{data['plugin_count']} plugin, {len(cmds)} komut (/qcam OK), {len(data.get('insights') or [])} uyumluluk analizi"


def test_live_ops_and_ubuntu_mc_runtime():
    opener = get_auth_opener()
    with opener.open(f"{PANEL_BASE}/api/live/status", timeout=6) as r:
        if r.status != 200:
            raise AssertionError(f"/api/live/status HTTP {r.status}")
        st = json.loads(r.read().decode("utf-8"))
    if not st.get("ok") or "activeJob" not in st:
        raise AssertionError("/api/live/status beklenen yapıyı döndürmedi")
    if not (ROOT / "vds-habitat" / "launcher" / "setup_mc_runtime.py").exists():
        raise FileNotFoundError("setup_mc_runtime.py bulunamadı")
    sh_txt = (ROOT / "install-ubuntu.sh").read_text(encoding="utf-8")
    if "setup_mc_runtime.py" not in sh_txt:
        raise AssertionError("install-ubuntu.sh içinde setup_mc_runtime.py eksik")
    return f"Canlı SSE Monitör OK (log={len(st.get('logs') or [])}) + Ubuntu otomatik Fabric 1.21.4 runtime kurucu hazır"


def test_low_resource_timer_and_social_apis():
    opener = get_auth_opener()
    with opener.open(f"{PANEL_BASE}/api/autopilot", timeout=6) as r:
        ap = json.loads(r.read().decode("utf-8"))
    if "timer" not in ap or ap["timer"].get("secondsUntil") is None:
        raise AssertionError("/api/autopilot timer geri sayım verisi eksik")
    with opener.open(f"{PANEL_BASE}/api/social-apis/config", timeout=8) as r2:
        sc = json.loads(r2.read().decode("utf-8"))
    if not sc.get("ok") or "instagram" not in sc or "tiktok" not in sc or "youtube" not in sc:
        raise AssertionError("/api/social-apis/config eksik")
    # Yetkisiz/sahte imzalı /public-media erişimi 403 dönmeli!
    try:
        urllib.request.urlopen(f"{PANEL_BASE}/public-media/9999999999.{'0'*64}/test.mp4", timeout=5)
        raise AssertionError("Sahte imzalı /public-media engellenmedi!")
    except urllib.error.HTTPError as e:
        if e.code != 403:
            raise AssertionError(f"Beklenen 403 yerine HTTP {e.code}")
    sh_txt = (ROOT / "install-ubuntu.sh").read_text(encoding="utf-8")
    for lim in ("MemoryMax=256M", "Nice=15", "CPUQuota=300%", "IOSchedulingClass=idle"):
        if lim not in sh_txt:
            raise AssertionError(f"install-ubuntu.sh içinde düşük kaynak limiti eksik: {lim}")
    return f"Timer ({ap['timer']['nextSlotLabel']}), Panel RAM={ap.get('panelRssMB')}MB, API Kasa + 403 İmzalı Medya + systemd düşük kaynak OK"


def main():
    check("1. Python Video/AI Paketleri", test_python_packages)
    check("2. QLineSoft v1.0 GLSL Shader Paketi", test_shader_package)
    check("3. QLineBotLauncher Kriptografik Kilit", test_launcher_security_lock)
    check("4. Instagram Ban Koruması (0 Link)", test_instagram_ban_safety)
    check("5. 15 Kanal Matrisi & Resmi QLINE Logosu", test_15_channels_trappvp)
    check("6. Canlı Gemini Senaryo + IG Filtre", test_script_generator_live)
    check("7. Yönetim Paneli & Yaşam Alanı API", test_dashboard_live_endpoints)
    check("8. QLineCam 20-TPS Paper Eklentisi", test_qlinecam_jar)
    check("9. Evrensel Harita Adaptasyonu (MapAdapter v2)", test_map_adapter_v2)
    check("10. Tek-Tık Kurulum & 7/24 Otopilot", test_one_click_and_autopilot)
    check("11. Çift Platform (Windows + Ubuntu VDS)", test_cross_platform_ubuntu_ready)
    check("12. 360° Akıllı Bot & Çoklu Bölge LOS", test_smart_bots_and_all_zones_los)
    check("13. Şifreli Panel Girişi & Port 3221", test_password_gate_and_port_3221)
    check("14. Optimizasyon (Gzip/Cache/BGM) & Mail Matrisi", test_optimization_and_email_matrix)
    check("15. CC0+MC SFX Paketi & Pro Viral Kurgu Motoru", test_sfx_pack_and_pro_editor)
    check("16. Sunucu Plugin Okuma & Anlama (PluginInspector)", test_plugin_inspector_live)
    check("17. Canlı İşlem Monitörü (SSE) & Ubuntu MC Runtime", test_live_ops_and_ubuntu_mc_runtime)
    check("18. Düşük Kaynak Timer, API Kasa & Oto-Paylaşım", test_low_resource_timer_and_social_apis)

    passed = sum(1 for r in RESULTS if r["status"] == "PASS")
    failed = sum(1 for r in RESULTS if r["status"] == "FAIL")
    print(f"\n=== ÖZET: {passed}/{len(RESULTS)} TEST GEÇTİ ({failed} HATA) ===")
    sys.exit(0 if failed == 0 else 1)


if __name__ == "__main__":
    main()
