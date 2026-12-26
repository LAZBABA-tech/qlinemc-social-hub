#!/usr/bin/env python3
"""
QLineMC Viral SFX & Müzik Paketi Yöneticisi (video-engine/sfx_pack_manager.py)
------------------------------------------------------------------------------
Açık kaynak CC0 GitHub reposundan (`editin-labs/free-sound-effects-for-video`)
ve yerel Minecraft 1.21.4 ses indeksinden gerçek, yüksek kaliteli ses efektlerini
otomatik indirir/çıkarır, önbelleğe alır ve zamanlanmış çoklu kanal SFX miksi üretir.

Kategoriler:
  - assets/sfx/viral/      : 16 adet CC0 viral kurgu SFX (sub_bass_hit, punch_impact,
                             whoosh_transition, swipe_whip, drop_short, riser_long,
                             glitch_digital, camera_flash, pop_blop, success_chime vb.)
  - assets/sfx/minecraft/  : 12 adet gerçek Minecraft 1.21.4 oyun SFX (piston_out,
                             explode, totem, levelup, xp_orb, anvil_land, pvp_hit,
                             chest_open, glass_break, shield_block, pop, pling)
  - assets/music/          : Enerjik 132 BPM TrapPvP 808 Beat + mevcut ambient loop
"""

import argparse
import json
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

# Kısa alias -> gerçek dosya yolu çözümleme haritası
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


def download_viral_sfx(force: bool = False) -> dict:
    VIRAL_DIR.mkdir(parents=True, exist_ok=True)
    downloaded, skipped, failed = [], [], []
    headers = {"User-Agent": "QLineMC-SFX-Pack/2.0"}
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


def generate_trappvp_beat_bgm(out_wav: Path, duration: float = 32.0) -> Path:
    """
    132 BPM enerjik, derin 808 bas + crisp trap hi-hat + punchy kick/snare + karanlık
    zümrüt synth arpej içeren stüdyo miksli TrapPvP arka plan müziği üretir (NumPy < 0.2 sn).
    """
    import numpy as np

    MUSIC_DIR.mkdir(parents=True, exist_ok=True)
    sr = 44100
    n = int(sr * duration)
    t = np.arange(n, dtype=np.float64) / sr
    bpm = 132.0
    beat = 60.0 / bpm
    sixteenth = beat / 4.0

    # 1. Punchy Trap Kick + 808 Sub-Bass (D minor: D1=36.7, F1=43.65, G1=49.0, A#0=29.14 -> octave up for phone speakers)
    step16 = (t / sixteenth).astype(np.int64)
    st16 = t - step16 * sixteenth
    bar_step = step16 % 16
    bar_idx = (step16 // 16) % 4

    bass_roots = np.array([73.42, 73.42, 58.27, 65.41], dtype=np.float64)  # D2, D2, Bb1, C2
    sub_f = bass_roots[bar_idx]
    kick_hits = np.isin(bar_step, [0, 3, 6, 10])
    kick_env = np.where(kick_hits, np.exp(-st16 * 22.0), 0.0)
    kick_pitch = 155.0 * np.exp(-st16 * 36.0) + 46.0
    kick = 0.42 * np.sin(2.0 * np.pi * kick_pitch * st16) * kick_env

    # 808 sustain (telefon hoparlöründe de duyulması için hafif doygun 2. harmonik)
    sub_env = np.exp(-np.mod(t, beat * 2.0) * 2.4) * np.minimum(1.0, np.mod(t, beat * 2.0) * 60.0)
    sub_wave = np.tanh(1.6 * np.sin(2.0 * np.pi * sub_f * t) + 0.35 * np.sin(4.0 * np.pi * sub_f * t))
    sub = 0.28 * sub_wave * sub_env

    # 2. Snare / Clap (beat 2 ve 4 -> step 4 ve 12)
    rng = np.random.default_rng(42)
    noise = rng.uniform(-1.0, 1.0, n)
    snare_hits = np.isin(bar_step, [4, 12])
    snare_env = np.where(snare_hits, np.exp(-st16 * 26.0), 0.0)
    snare = (0.24 * noise + 0.16 * np.sin(2.0 * np.pi * 210.0 * st16)) * snare_env

    # 3. Crisp Trap Hi-Hat (16'lık + bar sonu hızlı roll)
    hat_hits = (bar_step % 2 == 0) | (bar_step >= 13)
    hat_env = np.where(hat_hits, np.exp(-st16 * 65.0), 0.0)
    # Basit yüksek geçiren fark filtresi ile parlak zil dokusu
    hp_noise = np.diff(noise, prepend=0.0)
    hihat = 0.11 * hp_noise * hat_env

    # 4. Karanlık Zümrüt Pluck Arpej (D minör pentatonik — TikTok viral aksiyon hissi)
    arp_notes = np.array(
        [293.66, 349.23, 440.00, 523.25, 587.33, 523.25, 440.00, 349.23,
         293.66, 349.23, 440.00, 587.33, 698.46, 587.33, 440.00, 392.00],
        dtype=np.float64,
    )
    arp_f = arp_notes[bar_step]
    arp_env = np.exp(-st16 * 14.0) * np.minimum(1.0, st16 * 180.0)
    arp = (0.17 * np.sin(2.0 * np.pi * arp_f * t) + 0.06 * np.sin(4.0 * np.pi * arp_f * t)) * arp_env

    mix_l = np.tanh((kick + sub + snare + hihat * 0.9 + arp * 1.05) * 0.92)
    mix_r = np.tanh((kick + sub + snare + hihat * 1.1 + arp * 0.95) * 0.92)
    stereo = np.empty(n * 2, dtype="<i2")
    stereo[0::2] = (np.clip(mix_l, -0.96, 0.96) * 32767.0).astype("<i2")
    stereo[1::2] = (np.clip(mix_r, -0.96, 0.96) * 32767.0).astype("<i2")

    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(stereo.tobytes())
    return out_wav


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
    beat_path = MUSIC_DIR / "qlinemc_trappvp_beat.wav"
    if not beat_path.exists() or force:
        generate_trappvp_beat_bgm(beat_path, duration=32.0)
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
        "source_repo": "https://github.com/editin-labs/free-sound-effects-for-video (CC0) + Minecraft 1.21.4 Native Audio",
    }


def build_sfx_track(events: list[dict], duration: float, out_wav: Path) -> Path:
    """
    Zamanlanmış gerçek SFX olaylarını (`[{"time": 1.2, "sfx": "whoosh", "vol": 0.9}, ...]`)
    tek bir 44.1kHz stereo WAV miksine birleştirir.
    """
    valid = []
    for ev in events:
        p = resolve_sfx(str(ev.get("sfx", "")))
        if p and p.exists():
            t_ms = max(0, int(round(float(ev.get("time", 0.0)) * 1000)))
            vol = max(0.1, min(2.5, float(ev.get("vol", 0.95))))
            valid.append((p, t_ms, vol))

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
    for idx, (p, t_ms, vol) in enumerate(valid, start=1):
        inputs.extend(["-i", str(p)])
        lbl = f"[s{idx}]"
        filters.append(
            f"[{idx}:a]aresample=44100,aformat=channel_layouts=stereo,volume={vol:.2f},adelay={t_ms}|{t_ms}{lbl}"
        )
        mix_labels.append(lbl)

    filters.append(
        f"{''.join(mix_labels)}amix=inputs={len(mix_labels)}:duration=first:dropout_transition=0:normalize=0,"
        f"alimiter=limit=0.92[sfxout]"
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
    parser = argparse.ArgumentParser(description="QLineMC Viral & Minecraft SFX Paketi Yöneticisi")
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
