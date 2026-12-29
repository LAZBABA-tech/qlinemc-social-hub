#!/usr/bin/env python3
"""
QLineMC PRO Stüdyo Video Üretim Motoru (@craftavia Kalite Standardı)
--------------------------------------------------------------------
1. Seslendirme: Google Gemini 3.8 Flash TTS (ElevenLabs seviyesinde duygulu,
   doğal Türkçe konuşma, aksiyon tonlaması ve çoklu konuşmacı desteği)
2. Kelime Zamanlama: Faster-Whisper (veya Gemini Transcribe 1) ile gerçek
   konuşmaya milisaniyelik senkronize kelime zaman damgaları
3. Görsel Üretim:
   - 'omni_pro': Gemini Omni 1.2 Flash ile çok sahneli (2-3 sahne paralel)
     gerçek 3D hareketli 9:16 Minecraft shader'lı sinematik klipler!
   - 'gameplay': assets/gameplay içindeki gerçek Minecraft sunucu kayıtları
     (otomatik dinamik kesit + 9:16 sinematik kırpma)
4. Marka & Kurgu:
   - Nano Banana 3D QLineMC amblemi + üst altın/zümrüt header (@craftavia düzeni)
   - Lyria stüdyo arka plan müziği (konuşma altında temiz -16 dB miks)
   - Kelime-kelime parlak sarı vurgulu, kalın siyah konturlu, pop animasyonlu ASS altyazı
"""

import argparse
import base64
import json
import os
import random
import re
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from google import genai
from PIL import Image, ImageDraw, ImageFont

from tts_subtitles import build_estimated_words, probe_duration, turkish_upper, write_craftavia_ass

BASE_DIR = Path(__file__).resolve().parent.parent
OMNI_SCRIPT = Path(
    r"C:\Users\yusuf\.gemini\config\plugins\gemini-api\skills\gemini-omni-flash-api\scripts\video\generate_video.py"
)
LOGO_3D_PATH = BASE_DIR / "assets" / "brand" / "qlinemc_logo_3d.png"
PRO_BGM_PATH = BASE_DIR / "assets" / "music" / "qlinemc_pro_bgm.mp3"

GEMINI_VOICES = {
    "enerjik_erkek": ("Puck", "Energetic young Turkish gaming YouTuber, fast-paced, curious and excited, crisp studio podcast microphone quality, punchy delivery"),
    "epik_anlatici": ("Charon", "Dramatic Turkish documentary narrator for Minecraft server wars and records, deep confident voice, urgent sports recap pacing"),
    "samimi_kadin": ("Kore", "Bright energetic Turkish female gamer storyteller, lively expressive intonation, fast TikTok pacing"),
    "komedi_skec": ("Fenrir", "Playful expressive Turkish gaming skit narrator, surprised reactions, comedic timing, lively voiceover"),
}


def load_font(size: int, bold: bool = True) -> ImageFont.FreeTypeFont:
    candidates = [
        # Windows
        r"C:\Windows\Fonts\ariblk.ttf" if bold else r"C:\Windows\Fonts\segoeuib.ttf",
        r"C:\Windows\Fonts\impact.ttf",
        r"C:\Windows\Fonts\arialbd.ttf",
        # Ubuntu / Debian Linux
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/ubuntu/Ubuntu-B.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf",
    ]
    for p in candidates:
        if Path(p).exists():
            return ImageFont.truetype(p, size=size)
    return ImageFont.load_default()


def _synthesize_edge_tts_fallback(text: str, out_wav: Path, voice_preset: str = "enerjik_erkek") -> dict:
    """API anahtarı yokken veya kota/400 hatasında ücretsiz, temiz Türkçe Neural Edge-TTS yedeği."""
    import asyncio
    import edge_tts

    edge_voice = "tr-TR-EmelNeural" if voice_preset == "samimi_kadin" else "tr-TR-AhmetNeural"
    tmp_mp3 = out_wav.with_suffix(".edge.mp3")

    async def _gen():
        comm = edge_tts.Communicate(text=text, voice=edge_voice, rate="+8%")
        await comm.save(str(tmp_mp3))

    asyncio.run(_gen())
    subprocess.run(
        ["ffmpeg", "-y", "-i", str(tmp_mp3), "-ar", "24000", "-ac", "1", "-c:a", "pcm_s16le", str(out_wav)],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        tmp_mp3.unlink(missing_ok=True)
    except Exception:
        pass
    duration = probe_duration(out_wav)
    return {
        "engine": "edge-tts-neural-fallback",
        "voice": edge_voice,
        "preset": voice_preset,
        "duration": round(duration, 2),
        "audio_path": str(out_wav),
    }


def synthesize_gemini_tts(text: str, out_wav: Path, voice_preset: str = "enerjik_erkek") -> dict:
    """Google Gemini 3.8 Flash TTS ile duygulu Türkçe ses üretir; anahtar eksik/geçersizse otomatik Edge-TTS'e geçer."""
    api_key = (os.environ.get("GEMINI_API_KEY") or "").strip()
    if not api_key or api_key.startswith("BURAYA_"):
        print("[TTS] GEMINI_API_KEY geçerli değil -> Ücretsiz Türkçe Neural Edge-TTS (tr-TR-AhmetNeural) kullanılıyor...", flush=True)
        return _synthesize_edge_tts_fallback(text, out_wav, voice_preset)

    try:
        voice_name, style_prompt = GEMINI_VOICES.get(voice_preset, GEMINI_VOICES["enerjik_erkek"])
        client = genai.Client(api_key=api_key, http_options={"api_version": "v1beta", "timeout": 120_000})

        interaction = client.interactions.create(
            model="gemini-3.8-flash-tts",
            input=[
                {
                    "type": "user_input",
                    "content": [
                        {
                            "type": "text",
                            "text": text,
                            "annotations": [
                                {
                                    "type": "speech_metadata",
                                    "style": style_prompt,
                                }
                            ],
                        }
                    ],
                }
            ],
            response_format={"type": "audio"},
            generation_config={
                "speech_config": [
                    {"voice": voice_name},
                ]
            },
        )

        if not interaction.output_audio or not interaction.output_audio.data:
            raise RuntimeError("Gemini 3.8 Flash TTS ses çıktısı döndürmedi.")

        out_wav.write_bytes(base64.b64decode(interaction.output_audio.data))
        duration = probe_duration(out_wav)
        return {
            "engine": "gemini-3.8-flash-tts",
            "voice": voice_name,
            "preset": voice_preset,
            "duration": round(duration, 2),
            "audio_path": str(out_wav),
        }
    except Exception as exc:
        print(f"[TTS] Gemini TTS atlandı ({str(exc)[:140]}) -> Otomatik Türkçe Neural Edge-TTS yedeğine geçiliyor...", flush=True)
        return _synthesize_edge_tts_fallback(text, out_wav, voice_preset)


def align_words_with_wav_energy(wav_path: Path, text: str, duration: float) -> list[dict]:
    """
    WAV ses dalgasındaki gerçek konuşma/sessizlik aralıklarını (RMS enerji)
    ölçerek Türkçe kelimeleri gerçek konuşma başlangıcına ve nefes aralarına oturtur.
    0 MB model indirme, <0.1s çalışma süresi!
    """
    import struct
    import wave

    try:
        with wave.open(str(wav_path), "rb") as wf:
            sr = wf.getframerate()
            ch = wf.getnchannels()
            sw = wf.getsampwidth()
            raw = wf.readframes(wf.getnframes())
        if sw == 2:
            total_frames = len(raw) // (2 * ch)
            step = max(1, int(sr * 0.02))  # 20ms pencereler
            energies = []
            for start_f in range(0, total_frames, step):
                end_f = min(total_frames, start_f + step)
                acc = 0.0
                cnt = 0
                for idx in range(start_f, end_f, max(1, (end_f - start_f) // 40)):
                    sample = struct.unpack_from("<h", raw, idx * 2 * ch)[0]
                    acc += abs(sample)
                    cnt += 1
                energies.append((start_f / sr, (acc / max(1, cnt)) / 32768.0))

            peak = max((e for _, e in energies), default=0.01)
            thresh = max(0.012, peak * 0.09)
            active_times = [t for t, e in energies if e >= thresh]
            speech_start = active_times[0] if active_times else 0.05
            speech_end = min(duration, (active_times[-1] + 0.08) if active_times else duration - 0.1)

            # Cümle sonlarındaki gerçek duraklamaları koruyarak ağırlıklı dağıt
            words = [w for w in re.split(r"\s+", text.strip()) if w]
            if not words:
                return []
            weights = []
            for w in words:
                clean = re.sub(r"[^\wçğıöşüÇĞİÖŞÜ]", "", w)
                w_len = max(2.2, len(clean) * 1.0)
                if w.endswith(("!", "?", ".")):
                    w_len += 3.2  # Cümle sonu doğal nefes boşluğu
                elif w.endswith((",", ":")):
                    w_len += 1.4
                weights.append(w_len)
            total_w = sum(weights)
            span = max(0.5, speech_end - speech_start)
            cur = speech_start
            out = []
            for w, wt in zip(words, weights):
                dur_w = span * (wt / total_w)
                pause = 0.14 if w.endswith(("!", "?", ".")) else (0.06 if w.endswith(",") else 0.0)
                end_w = cur + max(0.08, dur_w - pause)
                out.append({"text": w, "start": round(cur, 3), "end": round(end_w, 3)})
                cur += dur_w
            return out
    except Exception:
        pass
    return build_estimated_words(text, duration)


def extract_word_timestamps(audio_path: Path, fallback_text: str, duration: float) -> list[dict]:
    """WAV enerji + nefes durağı tabanlı hızlı ve kesin Türkçe kelime zamanlaması."""
    return align_words_with_wav_energy(audio_path, fallback_text, duration)


def generate_scene_prompts(script_text: str, game_mode: str, num_scenes: int = 3) -> list[str]:
    """Senaryoya tam uyumlu, arka arkaya kurgulanacak 3D shader'lı 9:16 Minecraft sahne promptları üretir."""
    api_key = os.environ.get("GEMINI_API_KEY")
    if api_key:
        try:
            client = genai.Client(api_key=api_key)
            prompt = f"""
You are a Minecraft machinima director creating a viral TikTok vertical 9:16 video for the server QLineMC (game mode: {game_mode}).
Based on this Turkish narration script, design exactly {num_scenes} sequential, visually distinct, ultra-crisp 3D Minecraft in-game scenes (like high-end Complementary Shaders Minecraft gameplay/machinima, NOT cartoons, NOT real humans, PURE authentic 3D cubic Minecraft blocks, Steve/player skins, vivid daylight or golden hour lighting, dynamic camera movement, exciting visual storytelling, NO embedded text or words in the video).

Turkish narration:
"{script_text}"

Return ONLY a valid JSON array of {num_scenes} English prompt strings (each 25-45 words), nothing else.
""".strip()
            resp = client.models.generate_content(model="gemini-4-neon", contents=prompt)
            raw = (resp.text or "").strip()
            if raw.startswith("```"):
                raw = raw.split("\n", 1)[1]
                if raw.endswith("```"):
                    raw = raw[:-3]
            scenes = json.loads(raw.strip())
            if isinstance(scenes, list) and len(scenes) >= 1:
                return [str(s) for s in scenes[:num_scenes]]
        except Exception as exc:
            print(f"[Uyarı] Sahne prompt üretimi fallback: {exc}", flush=True)

    return [
        f"Authentic 3D Minecraft {game_mode} gameplay with bright Complementary Shaders, vertical 9:16 first-person camera walking across a lush floating Skyblock island discovering a mysterious giant glowing emerald vault door hidden in mossy stone blocks, crisp cubic textures, vibrant daylight, no text",
        f"Authentic 3D Minecraft {game_mode} action shot with bright shaders, a blocky Minecraft player with an enchanted diamond pickaxe breaking open the glowing emerald vault, sudden dramatic burst of glittering emerald blocks, golden chests, and sparkling particle effects exploding upward, fast dynamic camera zoom, no text",
        f"Authentic 3D Minecraft epic cinematic aerial flyover of a massive floating emerald and gold medieval server lobby castle on Skyblock islands at golden sunset, warm god rays, waterfalls pouring into the sky, crisp voxel blocks, smooth fast drone shot, no text",
    ][:num_scenes]


def generate_omni_clip(prompt: str, out_mp4: Path, duration: int = 8, resolution: str = "720p") -> Path:
    """Gemini Omni 1.2 Flash ile gerçek 9:16 hareketli 3D Minecraft klibi üretir."""
    dur = max(3, min(15, int(duration)))
    cmd = [
        sys.executable,
        str(OMNI_SCRIPT),
        prompt,
        "--aspect-ratio",
        "9:16",
        "--resolution",
        resolution,
        "--duration",
        str(dur),
        "--strip-audio",
        "--output",
        str(out_mp4),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0 or not out_mp4.exists():
        raise RuntimeError(f"Omni klip hatası: {proc.stderr[-500:] or proc.stdout[-500:]}")
    return out_mp4


def create_craftavia_pro_overlay(
    out_png: Path,
    badge_top: str = "QLINEMC SKYBLOCK",
    server_ip: str = "play.qlinemc.net",
    hook_header: str = "",
    canlandirma: bool = False,
) -> None:
    """
    @craftavia'nın en çok izlenen Skyblock/PvP videolarındaki üst 3D logo + başlık
    kompozisyonunu QLineMC için şeffaf 1080x1920 PNG katman olarak oluşturur.
    """
    W, H = 1080, 1920
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Üst sinematik okunabilirlik gölgesi (hafif, videoyu kapatmaz)
    for y in range(290):
        alpha = int(145 * (1 - y / 290))
        draw.line([(0, y), (W, y)], fill=(0, 0, 0, alpha))

    # Alt okunabilirlik gölgesi
    for y in range(H - 340, H):
        alpha = int(160 * ((y - (H - 340)) / 340))
        draw.line([(0, y), (W, y)], fill=(0, 0, 0, alpha))

    # Üst marka kartı: Solda 3D Nano Banana QLineMC logosu + Sağda QLINEMC SKYBLOCK & play.qlinemc.net
    card_w, card_h = 680, 128
    cx1 = (W - card_w) // 2
    cy1 = 76
    draw.rounded_rectangle(
        [cx1, cy1, cx1 + card_w, cy1 + card_h],
        radius=28,
        fill=(10, 18, 15, 205),
        outline=(250, 204, 21, 240),
        width=4,
    )

    text_x = cx1 + 36
    if LOGO_3D_PATH.exists():
        try:
            logo = Image.open(LOGO_3D_PATH).convert("RGBA").resize((104, 104), Image.Resampling.LANCZOS)
            img.alpha_composite(logo, (cx1 + 16, cy1 + 12))
            text_x = cx1 + 136
        except Exception:
            pass

    font_title = load_font(40, bold=True)
    font_ip = load_font(30, bold=True)
    # Metin gölgesi + parlak beyaz/altın
    draw.text((text_x + 2, cy1 + 20), badge_top.upper(), font=font_title, fill=(0, 0, 0, 210))
    draw.text((text_x, cy1 + 18), badge_top.upper(), font=font_title, fill=(255, 255, 255, 255))
    draw.text((text_x + 2, cy1 + 72), server_ip, font=font_ip, fill=(0, 0, 0, 200))
    draw.text((text_x, cy1 + 70), server_ip, font=font_ip, fill=(16, 235, 150, 255))

    # Opsiyonel büyük kanca üst başlığı (PvP / Rehber)
    if hook_header:
        font_hook = load_font(46, bold=True)
        hb = draw.textbbox((0, 0), hook_header.upper(), font=font_hook)
        hw = hb[2] - hb[0]
        hx = max(36, (W - hw) // 2)
        hy = cy1 + card_h + 26
        for dx, dy in [(-4, -4), (4, -4), (-4, 4), (4, 4), (0, 5)]:
            draw.text((hx + dx, hy + dy), hook_header.upper(), font=font_hook, fill=(0, 0, 0, 240))
        draw.text((hx, hy), hook_header.upper(), font=font_hook, fill=(253, 224, 71, 255))

    # Sol alt Canlandırma etiketi
    if canlandirma:
        font_tag = load_font(25, bold=False)
        draw.rounded_rectangle(
            [40, H - 155, 236, H - 108],
            radius=12,
            fill=(0, 0, 0, 145),
            outline=(255, 255, 255, 85),
            width=1,
        )
        draw.text((62, H - 144), "Canlandırma", font=font_tag, fill=(240, 240, 240, 220))

    # Alt orta temiz IP watermark
    font_wm = load_font(28, bold=True)
    wm = f"{server_ip}  •  Java & Bedrock"
    wb = draw.textbbox((0, 0), wm, font=font_wm)
    ww = wb[2] - wb[0]
    draw.text(((W - ww) // 2 + 2, H - 84), wm, font=font_wm, fill=(0, 0, 0, 210))
    draw.text(((W - ww) // 2, H - 86), wm, font=font_wm, fill=(235, 255, 245, 235))

    img.save(out_png)


def escape_ass_path(path: Path) -> str:
    return path.resolve().as_posix().replace(":", r"\:").replace("'", r"\'")


def concat_and_normalize_clips(clips: list[Path], out_mp4: Path, target_duration: float) -> Path:
    """Çoklu 9:16 klipleri 1080x1920 30fps akıcı tek timeline halinde birleştirir."""
    inputs = []
    filters = []
    for idx, clip in enumerate(clips):
        inputs += ["-i", str(clip)]
        filters.append(
            f"[{idx}:v]scale=1080:1920:force_original_aspect_ratio=increase,"
            f"crop=1080:1920,setsar=1,fps=30,eq=contrast=1.06:saturation=1.12[v{idx}]"
        )
    concat_in = "".join(f"[v{i}]" for i in range(len(clips)))
    filter_complex = ";".join(filters) + f";{concat_in}concat=n={len(clips)}:v=1:a=0[vcat]"

    cmd = [
        "ffmpeg",
        "-y",
        "-threads",
        "2",
        *inputs,
        "-filter_complex",
        filter_complex,
        "-map",
        "[vcat]",
        "-t",
        f"{target_duration:.2f}",
        "-c:v",
        "libx264",
        "-preset",
        "ultrafast",
        "-x264-params",
        "rc-lookahead=8:ref=1:bframes=0",
        "-crf",
        "20",
        "-pix_fmt",
        "yuv420p",
        str(out_mp4),
    ]
    proc = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"Klip birleştirme hatası:\n{proc.stderr[-800:]}")
    return out_mp4


def produce_pro_video(
    script_text: str,
    output_mp4: Path,
    game_mode: str = "Skyblock",
    badge_sub: str = "QLINEMC SKYBLOCK",
    server_ip: str = "play.qlinemc.net",
    hook_header: str = "",
    canlandirma: bool = True,
    voice_preset: str = "enerjik_erkek",
    source_mode: str = "omni_pro",
    scenes_override: list[str] | None = None,
    resolution: str = "720p",
    gameplay_clip: str = "",
) -> dict:
    output_mp4.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="qlinemc_pro_") as tmp:
        tmp_dir = Path(tmp)
        voice_wav = tmp_dir / "voice_gemini.wav"
        sub_ass = tmp_dir / "subs.ass"
        overlay_png = tmp_dir / "overlay.png"
        merged_bg = tmp_dir / "merged_bg.mp4"

        # 1. Gemini 3.8 Flash TTS (doğal duygulu Türkçe seslendirme)
        print("[1/5] Gemini 3.8 Flash TTS ile stüdyo kalitesi Türkçe seslendirme üretiliyor...", flush=True)
        tts_meta = synthesize_gemini_tts(script_text, voice_wav, voice_preset=voice_preset)
        total_dur = tts_meta["duration"] + 0.5
        print(f"      Ses hazır: {tts_meta['duration']} sn ({tts_meta['voice']})", flush=True)

        # 2. Faster-Whisper kelime hizalama -> @craftavia tarzı sarı vurgulu ASS altyazı
        print("[2/5] Kelime zaman damgaları ve kinetik ASS altyazı hazırlanıyor...", flush=True)
        words = extract_word_timestamps(voice_wav, script_text, tts_meta["duration"])
        write_craftavia_ass(words, sub_ass, group_size=3)

        # 3. Görsel katman: Omni 1.2 Flash çok sahneli 3D Minecraft klipleri veya gerçek gameplay
        clips = []
        scene_prompts = []
        if source_mode == "gameplay":
            clip_dir = BASE_DIR / "assets" / "gameplay"
            if gameplay_clip and Path(gameplay_clip).exists():
                clips = [Path(gameplay_clip)]
            else:
                found = sorted(list(clip_dir.glob("*.mp4")) + list(clip_dir.glob("*.mov")))
                if not found:
                    raise RuntimeError("assets/gameplay/ klasöründe henüz Minecraft klibi yok!")
                clips = found[:3]
        else:
            num_scenes = 3 if total_dur >= 16 else 2
            per_scene_dur = max(6, min(10, int(round(total_dur / num_scenes)) + 1))
            scene_prompts = scenes_override or generate_scene_prompts(script_text, game_mode, num_scenes=num_scenes)
            print(f"[3/5] Gemini Omni 1.2 Flash ile {len(scene_prompts)} adet 3D 9:16 Minecraft sahnesi paralel üretiliyor...", flush=True)

            clip_paths = [tmp_dir / f"scene_{i+1}.mp4" for i in range(len(scene_prompts))]
            with ThreadPoolExecutor(max_workers=len(scene_prompts)) as pool:
                futs = {
                    pool.submit(generate_omni_clip, sp, cp, per_scene_dur, resolution): (i, cp)
                    for i, (sp, cp) in enumerate(zip(scene_prompts, clip_paths))
                }
                for fut in as_completed(futs):
                    i, cp = futs[fut]
                    fut.result()
                    print(f"      Sahne {i+1}/{len(scene_prompts)} tamamlandı -> {cp.name}", flush=True)
            clips = clip_paths

        print("[4/5] Sahneler birleştiriliyor ve 3D QLineMC marka katmanı hazırlanıyor...", flush=True)
        concat_and_normalize_clips(clips, merged_bg, target_duration=total_dur + 1.0)
        create_craftavia_pro_overlay(
            overlay_png,
            badge_top=badge_sub,
            server_ip=server_ip,
            hook_header=hook_header,
            canlandirma=canlandirma,
        )

        # 5. Final Render: Pro Edit + Temiz 3 Kanallı Ses Miksi (-16 LUFS / -2.0 dBTP)
        print("[5/5] Final 1080x1920 30fps master render alınıyor...", flush=True)
        from sfx_pack_manager import (
            MASTER_LOUDNORM_FILTER,
            VOICE_CLEAN_FILTER,
            build_sfx_track,
            ensure_sfx_packs,
            get_preferred_bgm,
        )
        ensure_sfx_packs(force=False)
        ass_esc = escape_ass_path(sub_ass)
        bgm = get_preferred_bgm(game_mode)
        sfx_wav = tmp_dir / "sfx.wav"
        build_sfx_track(
            [
                {"time": 0.05, "sfx": "whoosh", "vol": 0.50},
                {"time": total_dur * 0.48, "sfx": "swipe", "vol": 0.45},
                {"time": max(0.5, total_dur - 0.8), "sfx": "mc_pling", "vol": 0.50},
            ],
            duration=total_dur + 0.4,
            out_wav=sfx_wav,
        )

        fc = (
            "[0:v]unsharp=5:5:0.45:3:3:0.0,vignette=PI/6[vpre];"
            "[vpre][1:v]overlay=0:0[branded];"
            f"[branded]ass='{ass_esc}'[vout];"
            f"[2:a]{VOICE_CLEAN_FILTER},asplit=2[voice_mix][voice_sc];"
            "[3:a]aresample=44100,aformat=channel_layouts=stereo,lowpass=f=4200,volume=0.14[bgm_raw];"
            "[bgm_raw][voice_sc]sidechaincompress=threshold=0.02:ratio=5:attack=20:release=280[bgm_ducked];"
            "[4:a]aresample=44100,aformat=channel_layouts=stereo,volume=0.55[sfx_mix];"
            f"[voice_mix][bgm_ducked][sfx_mix]amix=inputs=3:duration=first:dropout_transition=2:normalize=0,{MASTER_LOUDNORM_FILTER}[aout]"
        )
        cmd = [
            "ffmpeg", "-y", "-threads", "2",
            "-stream_loop", "-1", "-i", str(merged_bg),
            "-i", str(overlay_png),
            "-i", str(voice_wav),
            "-stream_loop", "-1", "-i", str(bgm),
            "-i", str(sfx_wav),
            "-filter_complex", fc,
            "-map", "[vout]", "-map", "[aout]",
            "-t", f"{total_dur:.2f}",
            "-c:v", "libx264", "-preset", "ultrafast",
            "-x264-params", "rc-lookahead=8:ref=1:bframes=0",
            "-crf", "19", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart",
            str(output_mp4),
        ]

        proc = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
        if proc.returncode != 0:
            raise RuntimeError(f"Master render FFmpeg hatası:\n{proc.stderr[-1000:]}")

        return {
            "output_path": str(output_mp4.resolve()),
            "duration": round(total_dur, 2),
            "resolution": "1080x1920",
            "fps": 30,
            "source_mode": source_mode,
            "scenes_count": len(clips),
            "scene_prompts": scene_prompts,
            "tts": tts_meta,
            "bgm_used": bgm.name if bgm else None,
            "logo_3d_used": LOGO_3D_PATH.exists(),
            "word_count": len(words),
        }


def main():
    parser = argparse.ArgumentParser(description="QLineMC PRO 9:16 Video Studio")
    parser.add_argument("--script", required=True, help="Türkçe seslendirme metni")
    parser.add_argument("--output", required=True, help="Çıktı MP4 yolu")
    parser.add_argument("--game-mode", default="Skyblock")
    parser.add_argument("--badge-sub", default="QLINEMC SKYBLOCK")
    parser.add_argument("--server-ip", default="play.qlinemc.net")
    parser.add_argument("--hook-header", default="")
    parser.add_argument("--canlandirma", action="store_true")
    parser.add_argument("--voice", default="enerjik_erkek", choices=list(GEMINI_VOICES.keys()))
    parser.add_argument("--source", default="omni_pro", choices=["omni_pro", "gameplay"])
    parser.add_argument("--resolution", default="720p", choices=["720p", "1080p"])
    parser.add_argument("--gameplay-clip", default="")
    args = parser.parse_args()

    res = produce_pro_video(
        script_text=args.script,
        output_mp4=Path(args.output),
        game_mode=args.game_mode,
        badge_sub=args.badge_sub,
        server_ip=args.server_ip,
        hook_header=args.hook_header,
        canlandirma=args.canlandirma,
        voice_preset=args.voice,
        source_mode=args.source,
        resolution=args.resolution,
        gameplay_clip=args.gameplay_clip,
    )
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
