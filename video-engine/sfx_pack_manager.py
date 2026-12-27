#!/usr/bin/env python3
"""
QLineMC Viral SFX & Yayın Kalitesi Ses Mastering Yöneticisi v2.1
(video-engine/sfx_pack_manager.py)
------------------------------------------------------------------------------
Önceki sürümdeki sert clipping (+0.5 dBFS / -9.8 LUFS) ve patlayan üst üste
bindirilmiş SFX sorunlarını tamamen çözen, kulaklık & telefon dostu stüdyo motoru:
  - Tüm SFX'ler gerçek peak ölçümüne göre yumuşak seviyeye (-16 dBFS civarı) normalize edilir.
  - Keskin kulak tırmalayan yüksek frekanslar (6 kHz+) yumuşak low-pass ile törpülenir.
  - Varsayılan BGM olarak yumuşak, sıcak `qlinemc_ambient_loop.mp3` veya
    düşük frekansları dengelenmiş, distorsiyonsuz yeni `qlinemc_soft_beat.wav` kullanılır.
  - Ortak `MASTER_LOUDNORM_FILTER` (-16 LUFS integrated, -2.0 dBTP max true peak!)
    tüm video motorlarında (ai_director, pro_studio, cinematic_scenes, video_composer)
    zorunlu olarak uygulanır.
"""

import argparse
import json
import re
import shutil
import subprocess
import sys
import urllib.request
import wave
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
SFX_DIR = ROOT_DIR / "assets" / "sfx"
VIRAL_DIR = SFX_DIR / "viral"
MC_SFX_DIR = SFX_DIR / "minecraft"
MUSIC_DIR = ROOT_DIR / "assets" / "music"
MC_RUNTIME_ASSETS = ROOT_DIR / "vds-habitat" / "mc-runtime" / "assets"

# Yayın standardı: TikTok / Reels / Shorts için temiz, kulak yormayan mastering
MASTER_LOUDNORM_FILTER = "loudnorm=I=-16:TP=-2.0:LRA=10,alimiter=limit=0.79:level=false"
VOICE_CLEAN_FILTER = (
    "aresample=44100,aformat=channel_layouts=stereo,"
    "highpass=f=90,lowpass=f=11000,"
    "acompressor=threshold=-20dB:ratio=2.4:attack=10:release=110:makeup=1"
)

RAW_BASE = "https://raw.githubusercontent.com/editin-labs/free-sound-effects-for-video/main/"

VIRAL_MANIFEST = {
    "sub_bass_hit.mp3": "sounds/impacts/sub-bass-hit.mp3",
    "punch_impact.mp3": "sounds/impacts/punch-impact.mp3",
    "punch_hit.mp3": "sounds/impacts/punch-hit.mp3",
    "whoosh_transition.mp3": "sounds/whooshes/whoosh-transition.mp3",
    "whoosh_hit.mp3": "sounds/whooshes/whoosh-hit-short.mp3",
    "swipe_whip.mp3": "sounds/whooshes/swipe-whip.mp3",
    "swipe_fast.mp3": "sounds/whooshes/swipe-fast.mp3",
    "whoosh_trailer.mp3": "sounds/whooshes/whoosh-trailer-slide.mp3",
    "drop_short.mp3": "sounds/risers/drop-short.mp3",
    "riser_long.mp3": "sounds/risers/riser-long.mp3",
    "pop_blop.mp3": "sounds/pops/pop-blop.mp3",
    "glitch_digital.mp3": "sounds/glitches/glitch-digital.mp3",
    "camera_flash.mp3": "sounds/camera/camera-flash.mp3",
    "success_chime.mp3": "sounds/notifications/success-chime.mp3",
    "tada_fanfare.mp3": "sounds/notifications/tada-fanfare.mp3",
    "notification_ping.mp3": "sounds/notifications/notification-ping.mp3",
}

MINECRAFT_MANIFEST = {
    "piston_out.ogg": "minecraft/sounds/tile/piston/out.ogg",
    "explode.ogg": "minecraft/sounds/random/explode1.ogg",
    "totem.ogg": "minecraft/sounds/item/totem/use_totem.ogg",
    "levelup.ogg": "minecraft/sounds/random/levelup.ogg",
    "xp_orb.ogg": "minecraft/sounds/random/orb.ogg",
    "anvil_land.ogg": "minecraft/sounds/random/anvil_land.ogg",
    "pvp_hit.ogg": "minecraft/sounds/damage/hit1.ogg",
    "glass_break.ogg": "minecraft/sounds/random/glass1.ogg",
    "mc_pop.ogg": "minecraft/sounds/random/pop.ogg",
    "chest_open.ogg": "minecraft/sounds/block/chest/open.ogg",
    "shield_block.ogg": "minecraft/sounds/item/shield/block1.ogg",
    "pling.ogg": "minecraft/sounds/note/pling.ogg",
}

SFX_ALIASES = {
    "whoosh": ("viral", "whoosh_transition.mp3"),
    "swipe": ("viral", "swipe_whip.mp3"),
    "fast_swipe": ("viral", "swipe_fast.mp3"),
    "whoosh_hit": ("viral", "whoosh_hit.mp3"),
    "boom": ("viral", "sub_bass_hit.mp3"),
    "sub_boom": ("viral", "sub_bass_hit.mp3"),
    "impact": ("viral", "punch_impact.mp3"),
    "punch": ("viral", "punch_hit.mp3"),
    "drop": ("viral", "drop_short.mp3"),
    "riser": ("viral", "riser_long.mp3"),
    "pop": ("viral", "pop_blop.mp3"),
    "glitch": ("viral", "glitch_digital.mp3"),
    "flash": ("viral", "camera_flash.mp3"),
    "chime": ("viral", "success_chime.mp3"),
    "fanfare": ("viral", "tada_fanfare.mp3"),
    "ping": ("viral", "notification_ping.mp3"),
    "mc_piston": ("minecraft", "piston_out.ogg"),
    "mc_explode": ("minecraft", "explode.ogg"),
    "mc_totem": ("minecraft", "totem.ogg"),
    "mc_levelup": ("minecraft", "levelup.ogg"),
    "mc_orb": ("minecraft", "xp_orb.ogg"),
    "mc_anvil": ("minecraft", "anvil_land.ogg"),
    "mc_hit": ("minecraft", "pvp_hit.ogg"),
    "mc_glass": ("minecraft", "glass_break.ogg"),
    "mc_pop": ("minecraft", "mc_pop.ogg"),
    "mc_chest": ("minecraft", "chest_open.ogg"),
    "mc_shield": ("minecraft", "shield_block.ogg"),
    "mc_pling": ("minecraft", "pling.ogg"),
}

# Kulak koruyucu yumuşak tavan (her bir SFX için maksimum dB)
SFX_MAX_PEAK_DB = {
    "sub_bass_hit.mp3": -14.0,
    "punch_impact.mp3": -15.0,
    "punch_hit.mp3": -15.0,
    "whoosh_transition.mp3": -18.0,
    "whoosh_hit.mp3": -18.0,
    "swipe_whip.mp3": -19.0,
    "swipe_fast.mp3": -19.0,
    "drop_short.mp3": -19.0,
    "riser_long.mp3": -20.0,
    "pop_blop.mp3": -18.0,
    "glitch_digital.mp3": -20.0,
    "camera_flash.mp3": -21.0,
    "success_chime.mp3": -18.0,
    "tada_fanfare.mp3": -19.0,
    "notification_ping.mp3": -20.0,
    "piston_out.ogg": -16.0,
    "explode.ogg": -17.0,
    "totem.ogg": -18.0,
    "levelup.ogg": -18.0,
    "xp_orb.ogg": -17.0,
    "anvil_land.ogg": -18.0,
    "pvp_hit.ogg": -16.0,
    "glass_break.ogg": -19.0,
    "mc_pop.ogg": -17.0,
    "chest_open.ogg": -18.0,
    "shield_block.ogg": -18.0,
    "pling.ogg": -18.0,
}

# Hangi SFX'lere ekstra yumuşak low-pass EQ uygulansın (tiz cızırtıyı siler)
SFX_LPF_HZ = {
    "sub_bass_hit.mp3": 260,
    "explode.ogg": 1800,
    "drop_short.mp3": 3200,
    "glitch_digital.mp3": 3500,
    "whoosh_transition.mp3": 4200,
    "swipe_whip.mp3": 4500,
    "swipe_fast.mp3": 4500,
    "totem.ogg": 3800,
    "shield_block.ogg": 3200,
    "anvil_land.ogg": 3400,
    "camera_flash.mp3": 4200,
}

_PEAK_CACHE: dict[str, float] = {}


def measure_max_volume_db(audio_path: Path) -> float:
    key = str(audio_path.resolve())
    if key in _PEAK_CACHE:
        return _PEAK_CACHE[key]
    proc = subprocess.run(
        ["ffmpeg", "-i", str(audio_path), "-af", "volumedetect", "-f", "null", "NUL" if sys.platform == "win32" else "/dev/null"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        text=True,
        errors="ignore",
    )
    m = re.search(r"max_volume:\s*(-?[0-9.]+)\s*dB", proc.stderr or "")
    val = float(m.group(1)) if m else 0.0
    _PEAK_CACHE[key] = val
    return val


def download_viral_sfx(force: bool = False) -> dict:
    VIRAL_DIR.mkdir(parents=True, exist_ok=True)
    downloaded, skipped, failed = [], [], []
    headers = {"User-Agent": "QLineMC-SFX-Pack/2.1"}
    for fname, rel_path in VIRAL_MANIFEST.items():
        dst = VIRAL_DIR / fname
        if dst.exists() and dst.stat().st_size > 500 and not force:
            skipped.append(fname)
            continue
        url = RAW_BASE + rel_path
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=15) as resp:
                data = resp.read()
            if len(data) > 500:
                dst.write_bytes(data)
                downloaded.append(fname)
            else:
                failed.append(f"{fname}: küçük dosya")
        except Exception as exc:
            failed.append(f"{fname}: {exc}")
    return {"downloaded": downloaded, "cached": skipped, "failed": failed}


def extract_minecraft_sfx(force: bool = False) -> dict:
    MC_SFX_DIR.mkdir(parents=True, exist_ok=True)
    idx_dir = MC_RUNTIME_ASSETS / "indexes"
    obj_dir = MC_RUNTIME_ASSETS / "objects"
    extracted, skipped, missing = [], [], []
    if not idx_dir.exists():
        return {"extracted": [], "cached": [], "missing": ["mc-runtime assets index yok"]}
    idx_files = sorted(idx_dir.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not idx_files:
        return {"extracted": [], "cached": [], "missing": ["index json bulunamadı"]}
    objects = json.loads(idx_files[0].read_text(encoding="utf-8")).get("objects", {})

    for fname, mc_key in MINECRAFT_MANIFEST.items():
        dst = MC_SFX_DIR / fname
        if dst.exists() and dst.stat().st_size > 200 and not force:
            skipped.append(fname)
            continue
        entry = objects.get(mc_key)
        if not entry:
            missing.append(fname)
            continue
        h = entry["hash"]
        src = obj_dir / h[:2] / h
        if src.exists():
            shutil.copy2(src, dst)
            extracted.append(fname)
        else:
            missing.append(fname)
    return {"extracted": extracted, "cached": skipped, "missing": missing}


def generate_soft_trappvp_beat_bgm(out_wav: Path, duration: float = 32.0) -> Path:
    """
    Distorsiyonsuz, kulak yormayan, sıcak Lo-Fi / Soft Gaming TrapPvP arka plan müziği:
    - Sıcak D minör pad akorları (yumuşak sinüs katmanları)
    - Yumuşak yuvarlak kick & hafif sub (tanh clipping YOK!)
    - Cızırtılı np.diff hi-hat YOK! Yerine yumuşak ahşap marimba ritmi
    - Peak güvenli -10 dBFS headroom ile kaydedilir
    """
    import numpy as np

    MUSIC_DIR.mkdir(parents=True, exist_ok=True)
    sr = 44100
    n = int(sr * duration)
    t = np.arange(n, dtype=np.float64) / sr
    bpm = 112.0
    beat = 60.0 / bpm
    eighth = beat / 2.0

    step8 = (t / eighth).astype(np.int64)
    st8 = t - step8 * eighth
    bar_idx = (step8 // 8) % 4
    bar_t = np.mod(t, beat * 4.0)

    # Sıcak pad akorları (Dmin -> Bbmaj -> Fmaj -> Cmaj)
    chords = np.array([
        [146.83, 174.61, 220.00],  # Dm
        [116.54, 146.83, 174.61],  # Bb
        [174.61, 220.00, 261.63],  # F
        [130.81, 164.81, 196.00],  # C
    ], dtype=np.float64)
    pad_env = np.sin(np.pi * np.clip(bar_t / (beat * 4.0), 0.0, 1.0)) ** 0.5
    pad = np.zeros(n, dtype=np.float64)
    for k in range(3):
        fk = chords[bar_idx, k]
        pad += 0.075 * np.sin(2.0 * np.pi * fk * t)
    pad *= (0.45 + 0.55 * pad_env)

    # Yumuşak, yuvarlak kalp atışı kick (vuruş 1 & 3)
    beat_pos = step8 % 8
    kick_hits = np.isin(beat_pos, [0, 4])
    kick_f = 95.0 * np.exp(-st8 * 24.0) + 48.0
    kick = np.where(kick_hits, 0.24 * np.sin(2.0 * np.pi * kick_f * st8) * np.exp(-st8 * 14.0), 0.0)

    # Yumuşak marimba pluck melodisi (cızırtısız, temiz temel frekans)
    pluck_notes = np.array([
        293.66, 0.0, 349.23, 440.00, 392.00, 0.0, 349.23, 261.63,
        293.66, 0.0, 440.00, 523.25, 440.00, 0.0, 392.00, 329.63,
    ], dtype=np.float64)
    pf = pluck_notes[step8 % len(pluck_notes)]
    p_env = np.exp(-st8 * 9.5) * np.minimum(1.0, st8 * 140.0)
    pluck = np.where(pf > 0.0, 0.14 * np.sin(2.0 * np.pi * pf * t) * p_env, 0.0)

    # Yumuşak bas
    bass_roots = np.array([73.42, 58.27, 87.31, 65.41], dtype=np.float64)
    bf = bass_roots[bar_idx]
    bass = 0.18 * np.sin(2.0 * np.pi * bf * t) * (0.65 + 0.35 * pad_env)

    # Temiz lineer miks (0.32 peak hedef = -10 dBFS, SIFIR clipping!)
    mix_l = pad + kick + bass + pluck * 0.92
    mix_r = pad + kick + bass + pluck * 1.05
    peak = max(1e-6, float(max(np.max(np.abs(mix_l)), np.max(np.abs(mix_r)))))
    gain = min(1.0, 0.34 / peak)
    stereo = np.empty(n * 2, dtype="<i2")
    stereo[0::2] = (mix_l * gain * 32767.0).astype("<i2")
    stereo[1::2] = (mix_r * gain * 32767.0).astype("<i2")

    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(stereo.tobytes())
    return out_wav


# Eski isimle uyumluluk
generate_trappvp_beat_bgm = generate_soft_trappvp_beat_bgm


def get_preferred_bgm(game_mode: str = "TrapPvP") -> Path | None:
    """Rahat, cızırtısız ve kulak dostu arka plan müziğini seçer."""
    ambient = MUSIC_DIR / "qlinemc_ambient_loop.mp3"
    soft_beat = MUSIC_DIR / "qlinemc_soft_beat.wav"
    if ambient.exists() and ambient.stat().st_size > 10_000:
        return ambient
    if soft_beat.exists() and soft_beat.stat().st_size > 10_000:
        return soft_beat
    MUSIC_DIR.mkdir(parents=True, exist_ok=True)
    return generate_soft_trappvp_beat_bgm(soft_beat, duration=32.0)


def resolve_sfx(name: str) -> Path | None:
    if name in SFX_ALIASES:
        sub, fname = SFX_ALIASES[name]
        p = (VIRAL_DIR if sub == "viral" else MC_SFX_DIR) / fname
        if p.exists():
            return p
    for folder in (VIRAL_DIR, MC_SFX_DIR):
        p = folder / name
        if p.exists():
            return p
    return None


def ensure_sfx_packs(force: bool = False) -> dict:
    viral = download_viral_sfx(force=force)
    mc = extract_minecraft_sfx(force=force)
    soft_beat_path = MUSIC_DIR / "qlinemc_soft_beat.wav"
    old_harsh = MUSIC_DIR / "qlinemc_trappvp_beat.wav"
    if old_harsh.exists():
        try:
            old_harsh.unlink()
        except Exception:
            pass
    if not soft_beat_path.exists() or force:
        generate_soft_trappvp_beat_bgm(soft_beat_path, duration=32.0)
    viral_files = sorted(f.name for f in VIRAL_DIR.glob("*.mp3")) if VIRAL_DIR.exists() else []
    mc_files = sorted(f.name for f in MC_SFX_DIR.glob("*.ogg")) if MC_SFX_DIR.exists() else []
    music_files = sorted(f.name for f in MUSIC_DIR.glob("*") if f.suffix.lower() in (".mp3", ".wav", ".ogg")) if MUSIC_DIR.exists() else []
    return {
        "ok": True,
        "viral_sfx_count": len(viral_files),
        "minecraft_sfx_count": len(mc_files),
        "music_tracks_count": len(music_files),
        "viral": viral,
        "minecraft": mc,
        "music_tracks": music_files,
        "loudness_target": "-16 LUFS / -2.0 dBTP (Kulak Koruyucu)",
        "source_repo": "https://github.com/editin-labs/free-sound-effects-for-video (CC0) + Minecraft 1.21.4 Native Audio",
    }


def build_sfx_track(events: list[dict], duration: float, out_wav: Path) -> Path:
    """
    Her SFX'i kendi gerçek max_volume ölçümüne göre yumuşak tavanına (-16..-21 dBFS)
    normalize edip kulak tırmalayan tizleri filtreleyerek temiz bir WAV miksi üretir.
    """
    valid = []
    for ev in events:
        p = resolve_sfx(str(ev.get("sfx", "")))
        if p and p.exists():
            t_ms = max(0, int(round(float(ev.get("time", 0.0)) * 1000)))
            scale = max(0.05, min(1.0, float(ev.get("vol", 0.75))))
            target_db = SFX_MAX_PEAK_DB.get(p.name, -18.0)
            actual_db = measure_max_volume_db(p)
            gain_db = min(3.0, target_db - actual_db)
            lin_gain = (10.0 ** (gain_db / 20.0)) * scale
            lpf = SFX_LPF_HZ.get(p.name, 5200)
            valid.append((p, t_ms, lin_gain, lpf))

    if not valid:
        subprocess.run(
            [
                "ffmpeg", "-y",
                "-f", "lavfi", "-i", f"anullsrc=r=44100:cl=stereo:d={duration:.2f}",
                "-c:a", "pcm_s16le", str(out_wav),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        return out_wav

    inputs = ["-f", "lavfi", "-i", f"anullsrc=r=44100:cl=stereo:d={duration:.2f}"]
    filters = []
    mix_labels = ["[0:a]"]
    for idx, (p, t_ms, lin_gain, lpf) in enumerate(valid, start=1):
        inputs.extend(["-i", str(p)])
        lbl = f"[s{idx}]"
        filters.append(
            f"[{idx}:a]aresample=44100,aformat=channel_layouts=stereo,"
            f"highpass=f=45,lowpass=f={lpf},"
            f"volume={lin_gain:.4f},adelay={t_ms}|{t_ms}{lbl}"
        )
        mix_labels.append(lbl)

    # Yumuşak stereo limit (-8 dBFS tavan: SFX asla seslendirmeyi bastıramaz!)
    filters.append(
        f"{''.join(mix_labels)}amix=inputs={len(mix_labels)}:duration=first:dropout_transition=0:normalize=0,"
        f"alimiter=limit=0.38:level=false[sfxout]"
    )
    cmd = [
        "ffmpeg", "-y", "-threads", "2",
        *inputs,
        "-filter_complex", ";".join(filters),
        "-map", "[sfxout]",
        "-t", f"{duration:.2f}",
        "-c:a", "pcm_s16le",
        str(out_wav),
    ]
    proc = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"SFX miks hatası: {proc.stderr[-600:]}")
    return out_wav


def main():
    parser = argparse.ArgumentParser(description="QLineMC Viral & Minecraft SFX Paketi Yöneticisi v2.1")
    parser.add_argument("--action", choices=["sync", "list"], default="sync")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()

    sys.stdout.reconfigure(encoding="utf-8")
    if args.action == "sync":
        res = ensure_sfx_packs(force=args.force)
    else:
        res = {
            "viral": sorted(f.name for f in VIRAL_DIR.glob("*.mp3")) if VIRAL_DIR.exists() else [],
            "minecraft": sorted(f.name for f in MC_SFX_DIR.glob("*.ogg")) if MC_SFX_DIR.exists() else [],
            "music": sorted(f.name for f in MUSIC_DIR.glob("*")) if MUSIC_DIR.exists() else [],
            "aliases": list(SFX_ALIASES.keys()),
        }
    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
