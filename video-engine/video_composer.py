#!/usr/bin/env python3
"""
QLineMC 9:16 Dikey Viral Video Birleştirme ve Render Motoru.
@craftavia estetiğini (üst altın çerçeveli koyu marka rozeti, kelime vurgulu
sarı/beyaz kinetik altyazı, isteğe bağlı Canlandırma etiketi, alt IP watermark)
QLineMC marka kimliğiyle (zümrüt & altın) tek komutla MP4 olarak üretir.

Desteklenen görsel kaynak modları:
  - gameplay: assets/gameplay içindeki Minecraft klibini 9:16 kırpar ve düzenler.
  - ai:       Gemini Omni 1.2 Flash (gemini-omni-flash-api) ile 9:16 AI klip üretir.
  - demo:     Minecraft blok estetiğinde dinamik sinematik 9:16 demo klip oluşturur.
"""

import argparse
import asyncio
import json
import math
import random
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from tts_subtitles import DEFAULT_VOICES, synthesize

BASE_DIR = Path(__file__).resolve().parent.parent
OMNI_SCRIPT = Path(
    r"C:\Users\yusuf\.gemini\config\plugins\gemini-api\skills\gemini-omni-flash-api\scripts\video\generate_video.py"
)


def load_font(size: int, bold: bool = True) -> ImageFont.FreeTypeFont:
    candidates = [
        r"C:\Windows\Fonts\ariblk.ttf" if bold else r"C:\Windows\Fonts\arial.ttf",
        r"C:\Windows\Fonts\segoeuib.ttf" if bold else r"C:\Windows\Fonts\segoeui.ttf",
        r"C:\Windows\Fonts\arialbd.ttf",
    ]
    for path in candidates:
        if Path(path).exists():
            return ImageFont.truetype(path, size=size)
    return ImageFont.load_default()


def create_brand_overlay(
    out_png: Path,
    badge_top: str = "PLAY.QLINEMC.NET",
    badge_sub: str = "QLINEMC SKYBLOCK",
    hook_header: str = "",
    canlandirma: bool = False,
) -> None:
    """1080x1920 şeffaf PNG marka katmanı üretir."""
    W, H = 1080, 1920
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Üst koyu degrade (okunabilirlik)
    for y in range(360):
        alpha = int(170 * (1 - y / 360))
        draw.line([(0, y), (W, y)], fill=(6, 12, 10, alpha))

    # Alt koyu degrade
    for y in range(H - 420, H):
        alpha = int(185 * ((y - (H - 420)) / 420))
        draw.line([(0, y), (W, y)], fill=(6, 12, 10, alpha))

    # Üst altın-zümrüt pill rozet (PLAY.QLINEMC.NET)
    font_top = load_font(38, bold=True)
    font_sub = load_font(28, bold=True)
    bbox_top = draw.textbbox((0, 0), badge_top, font=font_top)
    tw = bbox_top[2] - bbox_top[0]
    pill_w = max(460, tw + 110)
    pill_h = 74
    px1 = (W - pill_w) // 2
    py1 = 92
    draw.rounded_rectangle(
        [px1, py1, px1 + pill_w, py1 + pill_h],
        radius=37,
        fill=(10, 22, 18, 225),
        outline=(16, 217, 138, 255),
        width=4,
    )
    # Sol zümrüt elmas ikonu
    cx, cy = px1 + 42, py1 + pill_h // 2
    draw.polygon(
        [(cx, cy - 16), (cx + 16, cy), (cx, cy + 16), (cx - 16, cy)],
        fill=(16, 217, 138, 255),
        outline=(255, 223, 93, 255),
    )
    draw.text((px1 + 78, py1 + 13), badge_top, font=font_top, fill=(255, 255, 255, 255))

    # Alt mod rozeti (örn. QLINEMC SKYBLOCK)
    if badge_sub:
        bbox_sub = draw.textbbox((0, 0), badge_sub, font=font_sub)
        sw = bbox_sub[2] - bbox_sub[0]
        sp_w = sw + 64
        spx1 = (W - sp_w) // 2
        spy1 = py1 + pill_h + 14
        draw.rounded_rectangle(
            [spx1, spy1, spx1 + sp_w, spy1 + 48],
            radius=24,
            fill=(24, 18, 6, 215),
            outline=(250, 204, 21, 235),
            width=2,
        )
        draw.text((spx1 + 32, spy1 + 8), badge_sub, font=font_sub, fill=(253, 224, 71, 255))

    # Opsiyonel üst kanca başlığı (PvP promo / rehber stili)
    if hook_header:
        font_hook = load_font(44, bold=True)
        hb = draw.textbbox((0, 0), hook_header, font=font_hook)
        hw = hb[2] - hb[0]
        hx = max(40, (W - hw) // 2)
        hy = 258
        for dx, dy in [(-3, -3), (3, -3), (-3, 3), (3, 3), (0, 4)]:
            draw.text((hx + dx, hy + dy), hook_header, font=font_hook, fill=(0, 0, 0, 230))
        draw.text((hx, hy), hook_header, font=font_hook, fill=(255, 240, 120, 255))

    # Sol alt Canlandırma etiketi (@craftavia şeffaflık stili)
    if canlandirma:
        font_tag = load_font(24, bold=False)
        draw.rounded_rectangle(
            [42, H - 170, 238, H - 122],
            radius=12,
            fill=(0, 0, 0, 150),
            outline=(255, 255, 255, 90),
            width=1,
        )
        draw.text((66, H - 159), "Canlandırma", font=font_tag, fill=(235, 235, 235, 220))

    # Alt orta marka imzası
    font_wm = load_font(28, bold=True)
    wm = "play.qlinemc.net  •  Java & Bedrock"
    wb = draw.textbbox((0, 0), wm, font=font_wm)
    ww = wb[2] - wb[0]
    draw.text(((W - ww) // 2 + 2, H - 102), wm, font=font_wm, fill=(0, 0, 0, 200))
    draw.text(((W - ww) // 2, H - 104), wm, font=font_wm, fill=(220, 255, 240, 235))

    img.save(out_png)


def create_demo_background(out_mp4: Path, duration: float, game_mode: str = "Skyblock") -> None:
    """Minecraft blok estetiğinde hareketli 9:16 1080x1920 sinematik arka plan üretir."""
    W, H = 1080, 1920
    BW, BH = 1080, 1920
    bg = Image.new("RGB", (BW, BH), (8, 16, 14))
    draw = ImageDraw.Draw(bg)

    # Gökyüzü / zümrüt aurora gradyanı
    palettes = {
        "BoxPvP": ((18, 10, 28), (64, 18, 52), (245, 158, 11)),
        "TrapPvP": ((24, 10, 14), (88, 20, 28), (239, 68, 68)),
        "Practice": ((10, 18, 36), (22, 60, 112), (56, 189, 248)),
        "Skyblock": ((8, 24, 20), (16, 84, 62), (16, 217, 138)),
    }
    top_c, mid_c, accent_c = palettes.get(game_mode, palettes["Skyblock"])

    for y in range(BH):
        ratio = y / BH
        r = int(top_c[0] + (mid_c[0] - top_c[0]) * math.sin(ratio * math.pi))
        g = int(top_c[1] + (mid_c[1] - top_c[1]) * math.sin(ratio * math.pi))
        b = int(top_c[2] + (mid_c[2] - top_c[2]) * math.sin(ratio * math.pi))
        draw.line([(0, y), (BW, y)], fill=(r, g, b))

    # Voxel / Minecraft blok silüetleri ve parlayan cevher blokları
    rng = random.Random(42 + len(game_mode))
    block = 80
    for gx in range(0, BW, block):
        col_h = rng.randint(4, 11)
        for gy in range(col_h):
            y0 = BH - (gy + 1) * block
            shade = 22 + gy * 7
            fill = (
                min(255, top_c[0] + shade),
                min(255, top_c[1] + shade + 8),
                min(255, top_c[2] + shade + 4),
            )
            draw.rectangle([gx + 2, y0 + 2, gx + block - 2, y0 + block - 2], fill=fill, outline=(6, 12, 10))
            if rng.random() < 0.16:
                # Parlayan zümrüt / elmas cevher pikselleri
                for _ in range(5):
                    px = gx + rng.randint(12, block - 24)
                    py = y0 + rng.randint(12, block - 24)
                    draw.rectangle([px, py, px + 12, py + 12], fill=accent_c)

    # Gökyüzünde uçan Skyblock adacıkları ve yıldızlar
    for _ in range(90):
        sx, sy = rng.randint(20, BW - 20), rng.randint(60, BH // 2)
        sz = rng.choice([4, 6, 8])
        draw.rectangle([sx, sy, sx + sz, sy + sz], fill=(220, 255, 240))

    # Orta alan büyük QLineMC piksel amblem
    cx, cy = BW // 2, BH // 2 - 120
    draw.rounded_rectangle(
        [cx - 260, cy - 130, cx + 260, cy + 130],
        radius=36,
        fill=(10, 20, 18),
        outline=accent_c,
        width=6,
    )
    f_big = load_font(86, bold=True)
    f_sm = load_font(34, bold=True)
    tb = draw.textbbox((0, 0), "QLineMC", font=f_big)
    draw.text((cx - (tb[2] - tb[0]) // 2, cy - 72), "QLineMC", font=f_big, fill=(255, 255, 255))
    sub = f"{game_mode.upper()}  •  SEZON 2026"
    sb = draw.textbbox((0, 0), sub, font=f_sm)
    draw.text((cx - (sb[2] - sb[0]) // 2, cy + 36), sub, font=f_sm, fill=accent_c)

    tmp_img = out_mp4.with_suffix(".png")
    bg.save(tmp_img)

    cmd = [
        "ffmpeg",
        "-y",
        "-threads",
        "2",
        "-loop",
        "1",
        "-framerate",
        "30",
        "-i",
        str(tmp_img),
        "-t",
        f"{duration:.2f}",
        "-c:v",
        "libx264",
        "-preset",
        "ultrafast",
        "-pix_fmt",
        "yuv420p",
        str(out_mp4),
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    tmp_img.unlink(missing_ok=True)


def generate_ai_background(out_mp4: Path, prompt: str, duration: int = 10) -> bool:
    if not OMNI_SCRIPT.exists():
        return False
    dur = max(3, min(15, int(duration)))
    cmd = [
        sys.executable,
        str(OMNI_SCRIPT),
        prompt,
        "--aspect-ratio",
        "9:16",
        "--resolution",
        "720p",
        "--duration",
        str(dur),
        "--output",
        str(out_mp4),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    return proc.returncode == 0 and out_mp4.exists()


def escape_ass_path_for_ffmpeg(path: Path) -> str:
    # Windows FFmpeg subtitles/ass filtresi için kaçış formatı: C\:/path/to/file.ass
    p = path.resolve().as_posix()
    return p.replace(":", r"\:").replace("'", r"\'")


def pick_gameplay_clip(explicit_clip: str = "") -> Path | None:
    if explicit_clip and Path(explicit_clip).exists():
        return Path(explicit_clip)
    clips_dir = BASE_DIR / "assets" / "gameplay"
    clips = list(clips_dir.glob("*.mp4")) + list(clips_dir.glob("*.mov"))
    return random.choice(clips) if clips else None


def pick_music_track() -> Path | None:
    music_dir = BASE_DIR / "assets" / "music"
    tracks = list(music_dir.glob("*.mp3")) + list(music_dir.glob("*.wav"))
    return random.choice(tracks) if tracks else None


def compose_video(
    script_text: str,
    output_mp4: Path,
    mode: str = "demo",
    game_mode: str = "Skyblock",
    badge_top: str = "PLAY.QLINEMC.NET",
    badge_sub: str = "QLINEMC SKYBLOCK",
    hook_header: str = "",
    canlandirma: bool = False,
    voice: str = "male",
    rate: str = "+10%",
    gameplay_clip: str = "",
    ai_prompt: str = "",
) -> dict:
    output_mp4.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="qlinemc_render_") as tmp:
        tmp_dir = Path(tmp)
        audio_mp3 = tmp_dir / "voice.mp3"
        sub_ass = tmp_dir / "subs.ass"
        overlay_png = tmp_dir / "overlay.png"
        bg_mp4 = tmp_dir / "bg.mp4"

        # 1. TTS + Kelime Vurgulu Kinetik Altyazı
        tts_meta = asyncio.run(
            synthesize(
                text=script_text,
                voice=DEFAULT_VOICES.get(voice, voice),
                rate=rate,
                audio_path=audio_mp3,
                ass_path=sub_ass,
            )
        )
        duration = tts_meta["duration"] + 0.6

        # 2. Marka Overlay PNG
        create_brand_overlay(
            overlay_png,
            badge_top=badge_top,
            badge_sub=badge_sub,
            hook_header=hook_header,
            canlandirma=canlandirma,
        )

        # 3. Görsel Arka Plan
        used_mode = mode
        src_clip = None
        if mode == "ai" and ai_prompt:
            ok = generate_ai_background(bg_mp4, ai_prompt, duration=min(15, max(8, int(duration))))
            if ok:
                src_clip = bg_mp4
            else:
                used_mode = "demo_fallback"
        elif mode == "gameplay":
            src_clip = pick_gameplay_clip(gameplay_clip)
            if not src_clip:
                used_mode = "demo_fallback"

        if src_clip is None:
            create_demo_background(bg_mp4, duration=duration, game_mode=game_mode)
            src_clip = bg_mp4

        # 4. FFmpeg Final 1080x1920 30fps Render (Pro Edit + Kulak Koruyucu -16 LUFS / -2.0 dBTP)
        from sfx_pack_manager import MASTER_LOUDNORM_FILTER, VOICE_CLEAN_FILTER, get_preferred_bgm
        ass_escaped = escape_ass_path_for_ffmpeg(sub_ass)
        music_track = pick_music_track() or get_preferred_bgm(game_mode)

        if music_track:
            filter_complex = (
                "[0:v]scale=1080:1920:force_original_aspect_ratio=increase,"
                "crop=1080:1920,setsar=1,fps=30,eq=contrast=1.06:saturation=1.14,vignette=PI/6[base];"
                "[base][1:v]overlay=0:0[branded];"
                f"[branded]ass='{ass_escaped}'[vout];"
                f"[2:a]{VOICE_CLEAN_FILTER},asplit=2[voice_mix][voice_sc];"
                "[3:a]aresample=44100,aformat=channel_layouts=stereo,lowpass=f=4200,volume=0.14[bgm_raw];"
                "[bgm_raw][voice_sc]sidechaincompress=threshold=0.02:ratio=5:attack=20:release=280[bgm_ducked];"
                f"[voice_mix][bgm_ducked]amix=inputs=2:duration=first:dropout_transition=2:normalize=0,{MASTER_LOUDNORM_FILTER}[aout]"
            )
            cmd = [
                "ffmpeg",
                "-y",
                "-threads",
                "2",
                "-stream_loop",
                "-1",
                "-i",
                str(src_clip),
                "-i",
                str(overlay_png),
                "-i",
                str(audio_mp3),
                "-stream_loop",
                "-1",
                "-i",
                str(music_track),
                "-filter_complex",
                filter_complex,
                "-map",
                "[vout]",
                "-map",
                "[aout]",
                "-t",
                f"{duration:.2f}",
                "-c:v",
                "libx264",
                "-preset",
                "ultrafast",
                "-x264-params",
                "rc-lookahead=8:ref=1:bframes=0",
                "-crf",
                "21",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                "-movflags",
                "+faststart",
                str(output_mp4),
            ]
        else:
            filter_complex = (
                "[0:v]scale=1080:1920:force_original_aspect_ratio=increase,"
                "crop=1080:1920,setsar=1,fps=30[base];"
                "[base][1:v]overlay=0:0[branded];"
                f"[branded]ass='{ass_escaped}'[vout]"
            )
            cmd = [
                "ffmpeg",
                "-y",
                "-threads",
                "2",
                "-stream_loop",
                "-1",
                "-i",
                str(src_clip),
                "-i",
                str(overlay_png),
                "-i",
                str(audio_mp3),
                "-filter_complex",
                filter_complex,
                "-map",
                "[vout]",
                "-map",
                "2:a",
                "-t",
                f"{duration:.2f}",
                "-c:v",
                "libx264",
                "-preset",
                "ultrafast",
                "-x264-params",
                "rc-lookahead=8:ref=1:bframes=0",
                "-crf",
                "21",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                "-movflags",
                "+faststart",
                str(output_mp4),
            ]
        proc = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
        if proc.returncode != 0:
            raise RuntimeError(f"FFmpeg hatası ({proc.returncode}):\n{proc.stderr[-1200:]}")

        return {
            "output_path": str(output_mp4.resolve()),
            "duration": round(duration, 2),
            "resolution": "1080x1920",
            "fps": 30,
            "mode_requested": mode,
            "mode_used": used_mode,
            "bgm_used": music_track.name if music_track else None,
            "tts": tts_meta,
        }


def main():
    parser = argparse.ArgumentParser(description="QLineMC 9:16 Viral Video Composer")
    parser.add_argument("--script", required=True, help="Seslendirme ve altyazı metni")
    parser.add_argument("--output", required=True, help="Çıktı MP4 yolu")
    parser.add_argument("--mode", default="demo", choices=["demo", "gameplay", "ai"])
    parser.add_argument("--game-mode", default="Skyblock")
    parser.add_argument("--badge-top", default="PLAY.QLINEMC.NET")
    parser.add_argument("--badge-sub", default="QLINEMC SKYBLOCK")
    parser.add_argument("--hook-header", default="")
    parser.add_argument("--canlandirma", action="store_true")
    parser.add_argument("--voice", default="male")
    parser.add_argument("--rate", default="+10%")
    parser.add_argument("--gameplay-clip", default="")
    parser.add_argument("--ai-prompt", default="")
    args = parser.parse_args()

    result = compose_video(
        script_text=args.script,
        output_mp4=Path(args.output),
        mode=args.mode,
        game_mode=args.game_mode,
        badge_top=args.badge_top,
        badge_sub=args.badge_sub,
        hook_header=args.hook_header,
        canlandirma=args.canlandirma,
        voice=args.voice,
        rate=args.rate,
        gameplay_clip=args.gameplay_clip,
        ai_prompt=args.ai_prompt,
    )
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
