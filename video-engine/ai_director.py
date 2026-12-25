#!/usr/bin/env python3
"""
QLineMC AI Yönetmen Gözü (video-engine/ai_director.py)
------------------------------------------------------
Gerçek bir ham Minecraft oyun kaydını (play.qlinemc.net / ReplayMod / OBS / mc_capture)
Gemini 4 Neon Video Analizi ile saniye saniye GÖZÜYLE İZLER:
  1. Ham videoyu hafif proxy (480p 2fps) olarak Files API ile Gemini 4 Neon'a yükler.
  2. Videoda gerçekte ne olduğunu saniyesiyle analiz eder ve en heyecanlı 3-5 anı (EDL) çıkarır:
     - start_sec, end_sec, zoom, sfx, ve tam o görüntüye uyan Türkçe @craftavia repliği!
  3. Orijinal yüksek kaliteli ham videodan o anları keser, 9:16 (1080x1920) kırpar,
     dinamik punch-in zoom & hızlandırma uygular.
  4. Her kesiti Google Gemini 3.8 Flash TTS ile duygulu Türkçe seslendirir ve
     görüntü kesitini sesin süresine birebir senkronize eder!
  5. Resmi QLINE logosu + QLINEMC TRAPPVP üst kartı + sarı vurgulu kinetik ASS altyazı +
     ritmik müzik/SFX ile yayına hazır 9:16 MP4'ü çıkarır.
  6. Instagram için tamamen linksiz/ban-korumalı, TikTok/YouTube için IP'li hazır açıklama üretir.
"""

import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from google import genai

from cinematic_scenes import generate_upbeat_minecraft_bgm
from pro_studio import (
    create_craftavia_pro_overlay,
    escape_ass_path,
    extract_word_timestamps,
    synthesize_gemini_tts,
)
from tts_subtitles import probe_duration, write_craftavia_ass

ROOT_DIR = Path(__file__).resolve().parent.parent


def make_analysis_proxy(raw_mp4: Path, proxy_mp4: Path) -> Path:
    """Gemini video analizi için hızlı upload sağlayan hafif 480p 2fps kopya çıkarır."""
    cmd = [
        "ffmpeg", "-y", "-threads", "2",
        "-i", str(raw_mp4),
        "-vf", "fps=2,scale=-2:480",
        "-an",
        "-c:v", "libx264", "-preset", "ultrafast", "-crf", "28",
        "-pix_fmt", "yuv420p",
        str(proxy_mp4),
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return proxy_mp4


def analyze_gameplay_with_gemini(raw_mp4: Path, game_mode: str, user_hint: str = "") -> dict:
    """Gemini 4 Neon ile ham Minecraft videosunu saniye saniye izleyip kurgu planı (EDL) çıkarır."""
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY ayarlı değil.")

    total_dur = probe_duration(raw_mp4)
    client = genai.Client(api_key=api_key)

    with tempfile.TemporaryDirectory(prefix="qlinemc_eye_") as tmp:
        proxy = Path(tmp) / "proxy.mp4"
        make_analysis_proxy(raw_mp4, proxy)

        uploaded = client.files.upload(file=str(proxy))
        # ACTIVE olana kadar bekle
        for _ in range(45):
            info = client.files.get(name=uploaded.name)
            state = str(getattr(info, "state", "")).upper()
            if "ACTIVE" in state:
                break
            if "FAILED" in state:
                raise RuntimeError("Gemini video yükleme başarısız.")
            time.sleep(2)

        prompt = f"""
Sen QLineMC ({game_mode}) Minecraft sunucusunun profesyonel @craftavia tarzı AI video yönetmenisin.
Bu ham Minecraft videosunu (toplam süre: {total_dur:.1f} saniye) GÖZÜNLE İZLE.
Ek bağlam / kullanıcı notu: "{user_hint or 'Yok'}"

Görevin:
1. Videoda GERÇEKTEN gördüğün aksiyonu analiz et (uydurma yapma; zırh, bloklar, tuzak, düşme, PvP, harita ne görüyorsan onu anlat).
2. En heyecanlı 3 ila 5 sahne kesitini (cuts) seç. Her kesit 2.5 - 6.0 saniye arası olsun ve 0.0 ile {total_dur:.1f} aralığında kalsın.
3. Her kesit için tam o ekrandaki görüntüyle eşleşen, akıcı, enerjik, kısa Türkçe seslendirme cümlesi (narration_tr) yaz. Toplam tüm replikler 15-26 saniye sürecek uzunlukta (40-65 kelime) olsun.
4. Son kesitte mutlaka QLineMC {game_mode} çağrısı olsun.
5. Instagram açıklaması (caption_instagram) içinde KESİNLİKLE link, URL veya noktalı alan adı (play.qlinemc.net / qlinemc.net vb.) OLMASIN (Instagram ban koruması!).

SADECE geçerli bir JSON objesi döndür:
{{
  "visual_summary": "Videoda gördüğün olayın 1-2 cümlelik Türkçe özeti",
  "title": "Kısa viral başlık",
  "hook": "İlk 2 saniye kancası",
  "badge_sub": "QLINEMC {game_mode.upper()}",
  "canlandirma": false,
  "cuts": [
    {{
      "start_sec": 0.0,
      "end_sec": 4.5,
      "zoom": 1.08,
      "impact_flash": false,
      "narration_tr": "Bu kesitte ekranda olanı anlatan enerjik Türkçe cümle"
    }}
  ],
  "caption_tiktok": "TikTok/YouTube açıklaması + soru CTA + IP: play.qlinemc.net + etiketler",
  "caption_instagram": "Linksiz, domainsiz güvenli Instagram açıklaması + soru CTA + Sunucu: QLineMC + etiketler",
  "hashtags": ["#minecraft", "#trappvp", "#minecraftpvp", "#qlinemc", "#fyp"]
}}
""".strip()

        resp = None
        last_err = None
        for model_name in ("gemini-helium", "gemini-3.5-flash-lite", "gemini-4-neon"):
            try:
                resp = client.models.generate_content(
                    model=model_name,
                    contents=[uploaded, prompt],
                )
                break
            except Exception as exc:
                last_err = exc
                continue
        if resp is None:
            raise RuntimeError(f"Gemini video analizi başarısız: {last_err}")
        try:
            client.files.delete(name=uploaded.name)
        except Exception:
            pass

        raw = (resp.text or "").strip()
        if raw.startswith("```"):
            raw = raw.split("\n", 1)[1]
            if raw.endswith("```"):
                raw = raw[:-3]
        plan = json.loads(raw.strip())
        # Kesit sınırlarını güvene al
        safe_cuts = []
        for c in plan.get("cuts", []):
            s = max(0.0, min(total_dur - 1.0, float(c.get("start_sec", 0.0))))
            e = max(s + 1.2, min(total_dur, float(c.get("end_sec", s + 3.5))))
            txt = str(c.get("narration_tr", "")).strip()
            if txt:
                safe_cuts.append(
                    {
                        "start_sec": round(s, 2),
                        "end_sec": round(e, 2),
                        "zoom": max(1.0, min(1.25, float(c.get("zoom", 1.06)))),
                        "impact_flash": bool(c.get("impact_flash", False)),
                        "narration_tr": txt,
                    }
                )
        if not safe_cuts:
            safe_cuts = [
                {
                    "start_sec": 0.0,
                    "end_sec": min(total_dur, 15.0),
                    "zoom": 1.05,
                    "impact_flash": False,
                    "narration_tr": "QLineMC TrapPvP arenasında bu ana inanamayacaksın! Sen de hemen katıl!",
                }
            ]
        plan["cuts"] = safe_cuts
        return plan


def cut_and_fit_segment(raw_mp4: Path, out_mp4: Path, start_sec: float, end_sec: float, target_dur: float, zoom: float = 1.06) -> None:
    """Ham Minecraft klibinden ilgili kesiti çıkarır, 9:16 (1080x1920) kırpar ve ses süresine göre hız/süre eşler."""
    src_dur = max(0.8, end_sec - start_sec)
    # Görüntüyü ses süresine zarifçe oturt (çok hızlandırmadan 0.6x - 1.6x arasında setpts)
    pts_ratio = max(0.65, min(1.65, target_dur / src_dur))
    sw = int(1080 * zoom)
    sh = int(1920 * zoom)
    sw += sw % 2
    sh += sh % 2

    vf = (
        f"setpts={pts_ratio:.4f}*PTS,"
        f"scale={sw}:{sh}:force_original_aspect_ratio=increase,"
        f"crop=1080:1920,setsar=1,fps=30,eq=contrast=1.06:saturation=1.12"
    )
    cmd = [
        "ffmpeg", "-y", "-threads", "2",
        "-ss", f"{start_sec:.2f}",
        "-t", f"{src_dur:.2f}",
        "-i", str(raw_mp4),
        "-an",
        "-vf", vf,
        "-t", f"{target_dur:.2f}",
        "-c:v", "libx264", "-preset", "ultrafast",
        "-x264-params", "rc-lookahead=8:ref=1:bframes=0",
        "-crf", "20", "-pix_fmt", "yuv420p",
        str(out_mp4),
    ]
    proc = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"Kesit çıkarma hatası: {proc.stderr[-600:]}")


def direct_and_edit(
    raw_mp4: Path,
    output_mp4: Path,
    game_mode: str = "TrapPvP",
    voice_preset: str = "enerjik_erkek",
    user_hint: str = "",
    server_ip: str = "play.qlinemc.net",
) -> dict:
    output_mp4.parent.mkdir(parents=True, exist_ok=True)
    print(f"[1/5] AI Yönetmen Gözü videoyu izliyor: {raw_mp4.name} ...", flush=True)
    plan = analyze_gameplay_with_gemini(raw_mp4, game_mode=game_mode, user_hint=user_hint)
    print(f"      Görülen olay: {plan.get('visual_summary', '')}", flush=True)
    print(f"      Seçilen kesit sayısı: {len(plan['cuts'])}", flush=True)

    with tempfile.TemporaryDirectory(prefix="qlinemc_director_") as tmp:
        tmp_dir = Path(tmp)
        full_narration = " ".join(c["narration_tr"] for c in plan["cuts"])

        # 2. Gemini 3.8 Flash TTS ile stüdyo Türkçe seslendirme
        print("[2/5] Gemini 3.8 Flash TTS ile duygulu Türkçe anlatım üretiliyor...", flush=True)
        voice_wav = tmp_dir / "voice.wav"
        tts_meta = synthesize_gemini_tts(full_narration, voice_wav, voice_preset=voice_preset)
        total_dur = tts_meta["duration"] + 0.6

        # 3. Kelime zamanlaması & ASS altyazı
        print("[3/5] Kinetik sarı vurgulu altyazı hizalanıyor...", flush=True)
        words = extract_word_timestamps(voice_wav, full_narration, tts_meta["duration"])
        sub_ass = tmp_dir / "subs.ass"
        write_craftavia_ass(words, sub_ass, group_size=3)

        # 4. Kesitleri kelime oranına göre sesle senkron kes & birleştir
        print("[4/5] Orijinal Minecraft klibinden en iyi anlar kesilip kurgulanıyor...", flush=True)
        char_counts = [max(10, len(c["narration_tr"])) for c in plan["cuts"]]
        total_chars = sum(char_counts)
        seg_files = []
        impact_times = []
        acc = 0.0
        for idx, (cut, ch_n) in enumerate(zip(plan["cuts"], char_counts)):
            seg_dur = total_dur * (ch_n / total_chars)
            seg_out = tmp_dir / f"seg_{idx+1}.mp4"
            cut_and_fit_segment(raw_mp4, seg_out, cut["start_sec"], cut["end_sec"], seg_dur, zoom=cut["zoom"])
            seg_files.append(seg_out)
            if cut.get("impact_flash") or idx > 0:
                impact_times.append(acc)
            acc += seg_dur

        concat_txt = tmp_dir / "concat.txt"
        concat_txt.write_text("\n".join(f"file '{p.as_posix()}'" for p in seg_files) + "\n", encoding="utf-8")
        merged_vid = tmp_dir / "merged.mp4"
        subprocess.run(
            ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_txt), "-c", "copy", str(merged_vid)],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

        # 5. Resmi QLINE Logo + Müzik/SFX + Altyazı Master Render
        print("[5/5] Resmi QLINE logosu, ses ve altyazı birleştiriliyor...", flush=True)
        overlay_png = tmp_dir / "overlay.png"
        create_craftavia_pro_overlay(
            overlay_png,
            badge_top=plan.get("badge_sub") or f"QLINEMC {game_mode.upper()}",
            server_ip=server_ip,
            canlandirma=bool(plan.get("canlandirma", False)),
        )
        bgm_wav = tmp_dir / "bgm.wav"
        generate_upbeat_minecraft_bgm(bgm_wav, duration=total_dur + 0.5, impact_times=impact_times)

        ass_esc = escape_ass_path(sub_ass)
        fc = (
            "[0:v][1:v]overlay=0:0[branded];"
            f"[branded]ass='{ass_esc}'[vout];"
            "[2:a]aresample=44100,aformat=channel_layouts=stereo,volume=1.22[voice];"
            "[3:a]aresample=44100,aformat=channel_layouts=stereo,volume=0.20[bgm];"
            "[voice][bgm]amix=inputs=2:duration=first:dropout_transition=2:normalize=0[aout]"
        )
        cmd = [
            "ffmpeg", "-y", "-threads", "2",
            "-stream_loop", "-1", "-i", str(merged_vid),
            "-i", str(overlay_png),
            "-i", str(voice_wav),
            "-i", str(bgm_wav),
            "-filter_complex", fc,
            "-map", "[vout]", "-map", "[aout]",
            "-t", f"{total_dur:.2f}",
            "-c:v", "libx264", "-preset", "veryfast",
            "-x264-params", "rc-lookahead=8:ref=1:bframes=0",
            "-b:v", "4500k", "-maxrate", "6000k", "-bufsize", "9000k",
            "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart",
            str(output_mp4),
        ]
        proc = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
        if proc.returncode != 0:
            raise RuntimeError(f"Final kurgu hatası: {proc.stderr[-800:]}")

        return {
            "ok": True,
            "output_path": str(output_mp4.resolve()),
            "duration": round(total_dur, 2),
            "resolution": "1080x1920",
            "plan": plan,
            "tts": tts_meta,
            "word_count": len(words),
        }


def main():
    parser = argparse.ArgumentParser(description="QLineMC AI Yönetmen Gözü (Ham Klip -> Viral 9:16 Video)")
    parser.add_argument("--input", required=True, help="Ham Minecraft MP4 klibi")
    parser.add_argument("--output", required=True, help="Çıktı 9:16 kurgulanmış MP4")
    parser.add_argument("--game-mode", default="TrapPvP")
    parser.add_argument("--voice", default="enerjik_erkek")
    parser.add_argument("--hint", default="", help="Videoyla ilgili opsiyonel not")
    args = parser.parse_args()

    res = direct_and_edit(
        raw_mp4=Path(args.input),
        output_mp4=Path(args.output),
        game_mode=args.game_mode,
        voice_preset=args.voice,
        user_hint=args.hint,
    )
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
