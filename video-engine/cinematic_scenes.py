#!/usr/bin/env python3
"""
QLineMC Sinematik Çok Sahneli 9:16 Master Video Motoru (@craftavia Stili)
- Gemini 3.8 Flash TTS (ElevenLabs seviyesinde enerjik/duygulu Türkçe ses)
- Faster-Whisper ile gerçek ses -> milisaniyelik Türkçe kelime zamanlaması
- 5 adet 9:16 3D Complementary Shaders Minecraft sahnesi üzerinde:
    * Yumuşak Ken Burns zoom-in / punch-in / pan kamera hareketleri
    * Patlama / twist sahnesinde kamera sarsıntısı (screen shake) + beyaz parlama (flash)
    * Sahne geçişlerinde ses efektleri (whoosh / impact pop)
    * Neşeli ritmik marimba-arcade arka plan müziği
    * Üstte 3D QLineMC amblemli marka kartı + sol altta Canlandırma etiketi
    * Kelime-kelime sarı vurgulu, kalın siyah konturlu kinetik ASS altyazı
"""

import argparse
import json
import math
import struct
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

from PIL import Image

from pro_studio import (
    create_craftavia_pro_overlay,
    escape_ass_path,
    extract_word_timestamps,
    synthesize_gemini_tts,
)
from tts_subtitles import write_craftavia_ass

BASE_DIR = Path(__file__).resolve().parent.parent


def _read_adaptive_ffmpeg_threads() -> str:
    prof = BASE_DIR / "vds-habitat" / "adaptive_profile.json"
    if prof.exists():
        try:
            d = json.loads(prof.read_text(encoding="utf-8"))
            t = int((d.get("settings") or {}).get("ffmpeg_threads", 2))
            return str(max(1, min(6, t)))
        except Exception:
            pass
    return "2"


def generate_upbeat_minecraft_bgm(out_wav: Path, duration: float, impact_times: list[float] | None = None) -> None:
    """
    Neşeli, tempolu marimba + pizzicato + hafif ritim + sahne geçiş SFX (whoosh/pop)
    içeren temiz 44.1kHz stereo telifsiz Minecraft skeç müziği üretir.
    NumPy vektörleştirme ile saf Python döngüsüne göre ~50x daha hızlı (<0.08 sn).
    """
    sr = 44100
    n_samples = int(sr * duration)
    bpm = 128.0
    step_dur = 60.0 / bpm / 2.0  # 8'lik nota

    melody = [
        523.25, 659.25, 783.99, 659.25, 880.00, 783.99, 659.25, 587.33,
        523.25, 587.33, 659.25, 783.99, 1046.50, 783.99, 659.25, 587.33,
        440.00, 523.25, 659.25, 523.25, 698.46, 659.25, 587.33, 523.25,
        392.00, 493.88, 587.33, 783.99, 659.25, 587.33, 523.25, 0.0,
    ]
    bass_notes = [130.81, 130.81, 110.00, 110.00, 87.31, 87.31, 98.00, 98.00]
    impacts = impact_times or []

    try:
        import numpy as np

        t = np.arange(n_samples, dtype=np.float64) / sr
        step_idx = (t / step_dur).astype(np.int64)
        st = t - step_idx * step_dur
        mel_arr = np.array(melody, dtype=np.float64)
        bass_arr = np.array(bass_notes, dtype=np.float64)
        note = mel_arr[step_idx % len(melody)]
        bass_f = bass_arr[(step_idx // 4) % len(bass_notes)]
        bt = np.mod(t, step_dur * 4.0)

        env = np.exp(-st * 11.0) * np.minimum(1.0, st * 220.0)
        val = np.where(
            note > 0.0,
            (0.24 * np.sin(2.0 * np.pi * note * t) + 0.06 * np.sin(6.0 * np.pi * note * t) * np.exp(-st * 28.0)) * env,
            0.0,
        )
        b_env = np.exp(-bt * 4.5) * np.minimum(1.0, bt * 90.0)
        val += 0.22 * np.sin(2.0 * np.pi * bass_f * t) * b_env

        beat_t = np.mod(t, step_dur * 2.0)
        k_mask = beat_t < 0.09
        k_f = 130.0 * np.exp(-beat_t * 28.0) + 42.0
        val += np.where(k_mask, 0.20 * np.sin(2.0 * np.pi * k_f * beat_t) * np.exp(-beat_t * 32.0), 0.0)

        sfx = np.zeros(n_samples, dtype=np.float64)
        for it in impacts:
            s_i = max(0, int((it - 0.18) * sr))
            e_i = min(n_samples, int((it + 0.35) * sr))
            if e_i <= s_i:
                continue
            ts = t[s_i:e_i]
            dt = ts - it
            pre = dt < 0.0
            w_env = (dt + 0.18) / 0.18
            sfx_seg = np.where(
                pre,
                0.18 * np.sin(2.0 * np.pi * (280.0 + 900.0 * w_env) * ts) * w_env,
                0.38 * np.sin(2.0 * np.pi * (140.0 * np.exp(-np.maximum(0.0, dt) * 12.0) + 48.0) * np.maximum(0.0, dt)) * np.exp(-np.maximum(0.0, dt) * 10.0)
                + 0.14 * np.sin(2.0 * np.pi * 880.0 * np.maximum(0.0, dt)) * np.exp(-np.maximum(0.0, dt) * 14.0),
            )
            sfx[s_i:e_i] += sfx_seg

        left = np.clip(val * 0.85 + sfx, -0.95, 0.95)
        right = np.clip(val * 0.82 + sfx, -0.95, 0.95)
        stereo = np.empty(n_samples * 2, dtype="<i2")
        stereo[0::2] = (left * 32767.0).astype("<i2")
        stereo[1::2] = (right * 32767.0).astype("<i2")
        raw_bytes = stereo.tobytes()
    except ImportError:
        buf = bytearray(n_samples * 4)
        for i in range(n_samples):
            t = i / sr
            step_idx = int(t / step_dur)
            st = t - step_idx * step_dur
            note = melody[step_idx % len(melody)]
            bar_idx = (step_idx // 4) % len(bass_notes)
            bass_f = bass_notes[bar_idx]
            bt = t % (step_dur * 4)
            val = 0.0
            if note > 0:
                env = math.exp(-st * 11.0) * min(1.0, st * 220.0)
                val += (0.24 * math.sin(2 * math.pi * note * t) + 0.06 * math.sin(2 * math.pi * note * 3.0 * t) * math.exp(-st * 28.0)) * env
            b_env = math.exp(-bt * 4.5) * min(1.0, bt * 90.0)
            val += 0.22 * math.sin(2 * math.pi * bass_f * t) * b_env
            beat_t = t % (step_dur * 2)
            if beat_t < 0.09:
                k_f = 130.0 * math.exp(-beat_t * 28.0) + 42.0
                val += 0.20 * math.sin(2 * math.pi * k_f * beat_t) * math.exp(-beat_t * 32.0)
            sfx = 0.0
            for it in impacts:
                dt = t - it
                if -0.18 <= dt <= 0.35:
                    if dt < 0:
                        w_env = (dt + 0.18) / 0.18
                        sfx += 0.18 * math.sin(2 * math.pi * (280 + 900 * w_env) * t) * w_env
                    else:
                        sfx += 0.38 * math.sin(2 * math.pi * (140 * math.exp(-dt * 12) + 48) * dt) * math.exp(-dt * 10)
                        sfx += 0.14 * math.sin(2 * math.pi * 880 * dt) * math.exp(-dt * 14)
            l_val = max(-0.95, min(0.95, val * 0.85 + sfx))
            r_val = max(-0.95, min(0.95, val * 0.82 + sfx))
            struct.pack_into("<hh", buf, i * 4, int(l_val * 32767), int(r_val * 32767))
        raw_bytes = bytes(buf)

    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(raw_bytes)


def render_animated_scene_clip(
    image_path: Path,
    out_mp4: Path,
    duration: float,
    motion: str = "zoom_in",
    flash_in: bool = False,
) -> None:
    """
    9:16 3D Minecraft sahnesini ultra düşük RAM ile dinamik kamera hareketli
    (zoom-in, punch-in, shake, pan, flash) 1080x1920 30fps klibe çevirir.
    """
    W, H = 1080, 1920
    fps = 30
    total_frames = max(15, int(math.ceil(duration * fps)))

    # Görseli 1260x2240 (1.16x) çözünürlüğe temiz Lanczos ile hazırlayıp hızlı crop hareketi uygulayalım
    BW, BH = 1260, 2240
    im = Image.open(image_path).convert("RGB")
    src_ratio = im.width / im.height
    tgt_ratio = BW / BH
    if src_ratio > tgt_ratio:
        new_w = int(im.height * tgt_ratio)
        left = (im.width - new_w) // 2
        im = im.crop((left, 0, left + new_w, im.height))
    else:
        new_h = int(im.width / tgt_ratio)
        top = (im.height - new_h) // 2
        im = im.crop((0, top, im.width, top + new_h))
    im = im.resize((BW, BH), Image.Resampling.LANCZOS)

    # Raw video frame'lerini doğrudan FFmpeg stdin'e pipe et -> sıfır RAM şişmesi, tam yaratıcı kontrol!
    ff_threads = _read_adaptive_ffmpeg_threads()
    cmd = [
        "ffmpeg", "-y", "-threads", ff_threads,
        "-f", "rawvideo", "-pix_fmt", "rgb24",
        "-s", f"{W}x{H}", "-r", str(fps),
        "-i", "pipe:0",
        "-c:v", "libx264", "-preset", "ultrafast",
        "-x264-params", "rc-lookahead=8:ref=1:bframes=0",
        "-crf", "19", "-pix_fmt", "yuv420p",
        str(out_mp4),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    assert proc.stdin is not None
    white_flash = Image.new("RGB", (W, H), (255, 252, 235)) if flash_in else None

    for f in range(total_frames):
        p = f / max(1, total_frames - 1)
        # Smooth ease
        ease = p * p * (3 - 2 * p)

        if motion == "zoom_in":
            scale = 1.0 + 0.13 * ease
            dx, dy = 0, int(-24 * ease)
        elif motion == "punch_in":
            scale = 1.02 + 0.14 * (p ** 1.4)
            dx, dy = int(18 * math.sin(p * math.pi)), int(14 * ease)
        elif motion == "shake_burst":
            scale = 1.15 - 0.11 * ease
            amp = 26 * math.exp(-p * 5.0)
            dx = int(amp * math.sin(f * 1.9))
            dy = int(amp * math.cos(f * 2.3))
        elif motion == "reveal_zoom":
            scale = 1.14 - 0.12 * ease
            dx, dy = int(-18 * (1 - ease)), int(20 * (1 - ease))
        else:  # epic_pan
            scale = 1.06 + 0.08 * ease
            dx = int(-55 + 110 * ease)
            dy = int(20 - 40 * ease)

        cw = int(BW / scale)
        ch = int(BH / scale)
        cx = max(0, min(BW - cw, (BW - cw) // 2 + dx))
        cy = max(0, min(BH - ch, (BH - ch) // 2 + dy))

        frame = im.crop((cx, cy, cx + cw, cy + ch)).resize((W, H), Image.Resampling.BILINEAR)

        # Sahne başı kısa beyaz impact flash (ilk 5 kare, önceden ayrılmış kare)
        if white_flash is not None and f < 6:
            alpha = (6 - f) / 6.0 * 0.72
            frame = Image.blend(frame, white_flash, alpha)

        proc.stdin.write(frame.tobytes())

    proc.stdin.close()
    err = proc.stderr.read().decode("utf-8", errors="ignore") if proc.stderr else ""
    code = proc.wait()
    if code != 0:
        raise RuntimeError(f"Sahne render hatası: {err[-600:]}")


def produce_cinematic_master(
    script_text: str,
    scene_images: list[Path],
    output_mp4: Path,
    badge_sub: str = "QLINEMC SKYBLOCK",
    server_ip: str = "play.qlinemc.net",
    hook_header: str = "",
    canlandirma: bool = True,
    voice_preset: str = "komedi_skec",
) -> dict:
    output_mp4.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="qlinemc_master_") as tmp:
        tmp_dir = Path(tmp)
        voice_wav = tmp_dir / "voice_gemini.wav"
        bgm_wav = tmp_dir / "bgm_sfx.wav"
        sub_ass = tmp_dir / "subs.ass"
        overlay_png = tmp_dir / "overlay.png"
        concat_list = tmp_dir / "concat.txt"
        video_only = tmp_dir / "video_only.mp4"

        # 1. Gemini 3.8 Flash TTS (stüdyo kalitesi duygulu Türkçe ses)
        print("[1/5] Gemini 3.8 Flash TTS ile duygulu Türkçe seslendirme üretiliyor...", flush=True)
        tts_meta = synthesize_gemini_tts(script_text, voice_wav, voice_preset=voice_preset)
        total_dur = tts_meta["duration"] + 0.7
        print(f"      Ses hazır: {tts_meta['duration']} sn ({tts_meta['voice']})", flush=True)

        # 2. Faster-Whisper ile gerçek konuşmaya milisaniyelik Türkçe kelime zamanlaması
        print("[2/5] Faster-Whisper ile milisaniyelik Türkçe kelime zamanlaması çıkarılıyor...", flush=True)
        words = extract_word_timestamps(voice_wav, script_text, tts_meta["duration"])
        write_craftavia_ass(words, sub_ass, group_size=3)

        # 3. 5 sahneli dinamik kamera hareketli klipler
        motions = ["zoom_in", "punch_in", "shake_burst", "reveal_zoom", "epic_pan"]
        # Hikaye ritmine göre sahne ağırlıkları (Hook -> Gerilim -> Patlama -> Twist -> Sunucu CTA)
        weights = [0.22, 0.18, 0.16, 0.22, 0.22][: len(scene_images)]
        w_sum = sum(weights)
        durations = [total_dur * (w / w_sum) for w in weights]

        impact_times = []
        acc = 0.0
        scene_clips = []
        print(f"[3/5] {len(scene_images)} adet 3D shader'lı Minecraft sahnesi hareketlendiriliyor...", flush=True)
        for idx, (img_p, dur) in enumerate(zip(scene_images, durations)):
            if idx in (2, 3):  # Patlama ve Twist anlarına ses efekti & flash
                impact_times.append(acc)
            clip_p = tmp_dir / f"sc_{idx+1}.mp4"
            render_animated_scene_clip(
                img_p,
                clip_p,
                duration=dur,
                motion=motions[idx % len(motions)],
                flash_in=(idx in (2, 3)),
            )
            scene_clips.append(clip_p)
            acc += dur
            print(f"      Sahne {idx+1}/{len(scene_images)} hazır ({dur:.2f}s, {motions[idx % len(motions)]})", flush=True)

        concat_list.write_text(
            "\n".join(f"file '{c.as_posix()}'" for c in scene_clips) + "\n",
            encoding="utf-8",
        )
        subprocess.run(
            ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_list), "-c", "copy", str(video_only)],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

        # 4. Gerçek CC0 + Minecraft SFX paketi + Yumuşak BGM + 3D Marka Overlay
        print("[4/5] Temiz müzik + normalize SFX + 3D QLineMC marka katmanı hazırlanıyor...", flush=True)
        from sfx_pack_manager import (
            MASTER_LOUDNORM_FILTER,
            VOICE_CLEAN_FILTER,
            build_sfx_track,
            ensure_sfx_packs,
            get_preferred_bgm,
        )
        ensure_sfx_packs(force=False)
        sfx_events = [{"time": 0.05, "sfx": "whoosh", "vol": 0.50}]
        for idx_i, t_imp in enumerate(impact_times):
            sfx_events.append({"time": t_imp, "sfx": "mc_piston" if idx_i == 0 else "mc_orb", "vol": 0.70})
            if idx_i == 0:
                sfx_events.append({"time": t_imp + 0.06, "sfx": "sub_boom", "vol": 0.45})
        sfx_events.append({"time": max(0.5, total_dur - 0.8), "sfx": "mc_pling", "vol": 0.50})
        build_sfx_track(sfx_events, duration=total_dur + 0.5, out_wav=bgm_wav)
        bgm_file = get_preferred_bgm("TrapPvP")
        create_craftavia_pro_overlay(
            overlay_png,
            badge_top=badge_sub,
            server_ip=server_ip,
            hook_header=hook_header,
            canlandirma=canlandirma,
        )

        # 5. Master Final Render (Broadcast -16 LUFS / -2.0 dBTP, SIFIR clipping!)
        print("[5/5] 1080x1920 30fps master MP4 birleştiriliyor...", flush=True)
        ass_esc = escape_ass_path(sub_ass)
        fc = (
            "[0:v]eq=contrast=1.06:saturation=1.14,unsharp=5:5:0.5:3:3:0.0,vignette=PI/6[vid];"
            "[vid][1:v]overlay=0:0[branded];"
            f"[branded]ass='{ass_esc}'[vout];"
            f"[2:a]{VOICE_CLEAN_FILTER},asplit=2[voice_mix][voice_sc];"
            "[3:a]aresample=44100,aformat=channel_layouts=stereo,volume=0.55[sfx_mix];"
            "[4:a]aresample=44100,aformat=channel_layouts=stereo,lowpass=f=4200,volume=0.14[bgm_raw];"
            "[bgm_raw][voice_sc]sidechaincompress=threshold=0.02:ratio=5:attack=20:release=280[bgm_ducked];"
            f"[voice_mix][bgm_ducked][sfx_mix]amix=inputs=3:duration=first:dropout_transition=2:normalize=0,{MASTER_LOUDNORM_FILTER}[aout]"
        )
        cmd = [
            "ffmpeg", "-y", "-threads", "2",
            "-i", str(video_only),
            "-i", str(overlay_png),
            "-i", str(voice_wav),
            "-i", str(bgm_wav),
            "-stream_loop", "-1", "-i", str(bgm_file),
            "-filter_complex", fc,
            "-map", "[vout]", "-map", "[aout]",
            "-t", f"{total_dur:.2f}",
            "-c:v", "libx264", "-preset", "veryfast",
            "-x264-params", "rc-lookahead=8:ref=1:bframes=0",
            "-b:v", "4500k", "-maxrate", "6000k", "-bufsize", "9000k", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart",
            str(output_mp4),
        ]
        proc = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
        if proc.returncode != 0:
            raise RuntimeError(f"Master render hatası:\n{proc.stderr[-1000:]}")

        return {
            "output_path": str(output_mp4.resolve()),
            "duration": round(total_dur, 2),
            "resolution": "1080x1920",
            "fps": 30,
            "scenes_count": len(scene_images),
            "tts": tts_meta,
            "word_count": len(words),
        }


def main():
    parser = argparse.ArgumentParser(description="QLineMC Sinematik Master Video Üretici")
    parser.add_argument("--script", required=True)
    parser.add_argument("--scenes", nargs="+", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--badge-sub", default="QLINEMC SKYBLOCK")
    parser.add_argument("--server-ip", default="play.qlinemc.net")
    parser.add_argument("--hook-header", default="")
    parser.add_argument("--canlandirma", action="store_true")
    parser.add_argument("--voice", default="komedi_skec")
    args = parser.parse_args()

    res = produce_cinematic_master(
        script_text=args.script,
        scene_images=[Path(s) for s in args.scenes],
        output_mp4=Path(args.output),
        badge_sub=args.badge_sub,
        server_ip=args.server_ip,
        hook_header=args.hook_header,
        canlandirma=args.canlandirma,
        voice_preset=args.voice,
    )
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
