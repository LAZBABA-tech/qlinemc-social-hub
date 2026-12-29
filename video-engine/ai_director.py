#!/usr/bin/env python3
"""
QLineMC AI Yönetmen Gözü v2.0 — Pro Viral Kurgu & 3 Kanallı Ses Mikseri
(video-engine/ai_director.py)
-----------------------------------------------------------------------
Ham Minecraft kaydını Gemini Video Analizi ile saniye saniye izleyip
gerçek CapCut / @craftavia seviyesinde ağır kurgulanmış 9:16 MP4 üretir:
  1. Otomatik Ses Paketi Senkronu (`sfx_pack_manager.py`):
       - 16 adet CC0 Viral Kurgu SFX (sub_bass_hit, punch_impact, whoosh, swipe,
         riser, drop, glitch, camera_flash, pop, success_chime vb.)
       - 12 adet Gerçek Minecraft 1.21.4 Oyun SFX (piston, explode, totem,
         levelup, xp_orb, anvil_land, pvp_hit, chest_open vb.)
       - 132 BPM TrapPvP 808 Beat BGM (Sidechain Auto-Ducking ile!)
  2. Dinamik Görsel Kurgu Efektleri:
       - Kesit bazlı akıcı kamera hareketi (zoom_in, punch_in, shake_impact,
         slow_mo_drop, wide_reveal)
       - Patlama / tuzak anında gerçek beyaz Impact Flash + sönümlü kamera sarsıntısı
       - Kesitler arasında hızlı viral xfade geçişleri (zoomin, wipeleft, smoothleft, fadefast)
       - Sinematik renk tonlama + keskinleştirme + yumuşak vignette
       - İlk 2.4 sn üstte vurucu Kanca Başlığı (Hook Banner) + 3D QLINE Logosu
       - Kelime-kelime sarı vurgulu kinetik ASS altyazı
  3. 3 Kanallı Yayın Kalitesi Ses Miksi:
       - Kanal 1: Gemini 3.8 Flash TTS (Broadcast EQ + Compressor)
       - Kanal 2: 132 BPM TrapPvP Beat (Sesin altında otomatik kısılan Sidechain Ducking)
       - Kanal 3: Her kesit ve aksiyona milisaniyelik yerleştirilmiş gerçek Viral + Minecraft SFX
"""

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from google import genai

from pro_studio import (
    create_craftavia_pro_overlay,
    escape_ass_path,
    extract_word_timestamps,
    synthesize_gemini_tts,
)
from sfx_pack_manager import (
    MASTER_LOUDNORM_FILTER,
    VOICE_CLEAN_FILTER,
    build_sfx_track,
    ensure_sfx_packs,
    get_preferred_bgm,
)
from tts_subtitles import probe_duration, write_craftavia_ass

ROOT_DIR = Path(__file__).resolve().parent.parent


def _read_adaptive_threads() -> str:
    prof = ROOT_DIR / "vds-habitat" / "adaptive_profile.json"
    if prof.exists():
        try:
            d = json.loads(prof.read_text(encoding="utf-8"))
            return str(max(1, min(6, int((d.get("settings") or {}).get("ffmpeg_threads", 2)))))
        except Exception:
            pass
    return "2"


def clean_turkish_script(text: str) -> str:
    """AI senaryolarında çıkabilecek yaygın Türkçe yazım hatalarını ve fazlalıkları düzeltir."""
    fixes = {
        r"\btuzu çekti\b": "pimi çekti",
        r"\btuzu patlattı\b": "tuzağı patlattı",
        r"\s+": " ",
    }
    out = text.strip()
    for pat, rep in fixes.items():
        out = re.sub(pat, rep, out, flags=re.IGNORECASE)
    return out.strip()


def sanitize_instagram_caption(cap: str) -> str:
    """Instagram ban koruması: tüm URL ve noktalı domainleri temizler."""
    cleaned = re.sub(r"https?://\S+", "", cap or "", flags=re.IGNORECASE)
    cleaned = re.sub(r"\b(?:play\.)?qlinemc\.net\b", "QLineMC", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\bdiscord\.gg/\S+", "Discord topluluğumuz", cleaned, flags=re.IGNORECASE)
    return re.sub(r"\s{2,}", " ", cleaned).strip()


def make_analysis_proxy(raw_mp4: Path, proxy_mp4: Path) -> Path:
    cmd = [
        "ffmpeg", "-y", "-threads", _read_adaptive_threads(),
        "-i", str(raw_mp4),
        "-vf", "fps=2,scale=-2:480",
        "-an",
        "-c:v", "libx264", "-preset", "ultrafast", "-crf", "28",
        "-pix_fmt", "yuv420p",
        str(proxy_mp4),
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return proxy_mp4


def _build_offline_edl(total_dur: float, game_mode: str, user_hint: str = "") -> dict:
    """GEMINI_API_KEY eksik/geçersizse sıfır hata ile 4 kesitli dinamik Pro EDL üretir."""
    d = max(4.0, float(total_dur or 12.0))
    cuts = [
        {
            "start_sec": 0.0,
            "end_sec": round(min(d, d * 0.28), 2),
            "zoom": 1.12,
            "motion": "punch_in",
            "sfx_cue": "whoosh",
            "transition": "zoomin",
            "impact_flash": False,
            "narration_tr": "Full Netherite oyuncu köprüye girdiği an gizli tuzağı hiç fark etmedi!",
        },
        {
            "start_sec": round(d * 0.25, 2),
            "end_sec": round(min(d, d * 0.55), 2),
            "zoom": 1.18,
            "motion": "shake_impact",
            "sfx_cue": "trap_boom",
            "transition": "fadefast",
            "impact_flash": True,
            "narration_tr": "Tek bir hamleyle piston tuzağı açıldı ve rakip aşağıya çakıldı!",
        },
        {
            "start_sec": round(d * 0.52, 2),
            "end_sec": round(min(d, d * 0.78), 2),
            "zoom": 1.14,
            "motion": "slow_mo_drop",
            "sfx_cue": "pvp_hit",
            "transition": "wipeleft",
            "impact_flash": False,
            "narration_tr": "Bütün elmas ve Netherite ganimet saniyeler içinde sandığa aktı!",
        },
        {
            "start_sec": round(d * 0.75, 2),
            "end_sec": round(d, 2),
            "zoom": 1.10,
            "motion": "wide_reveal",
            "sfx_cue": "loot_chime",
            "transition": "smoothleft",
            "impact_flash": False,
            "narration_tr": f"Sen bu tuzaktan kaçabilir miydin? QLineMC {game_mode} arenasında hemen dene!",
        },
    ]
    return {
        "visual_summary": user_hint or f"QLineMC {game_mode} otomatik pro kurgu planı",
        "title": f"QLineMC {game_mode} Gizli Tuzak!",
        "hook": "Gizli piston tuzağı rakibi şok etti!",
        "hook_header": "GİZLİ PİSTON TUZAĞI!",
        "badge_sub": f"QLINEMC {game_mode.upper()}",
        "canlandirma": False,
        "cuts": cuts,
        "caption_tiktok": f"QLineMC {game_mode} arenasında efsane tuzak! Sen olsan kaçabilir miydin? IP: play.qlinemc.net #minecraft #trappvp #qlinemc #fyp",
        "caption_instagram": sanitize_instagram_caption(f"QLineMC {game_mode} arenasında efsane tuzak! Sen olsan kaçabilir miydin? Sunucu: QLineMC #minecraft #trappvp #qlinemc #fyp"),
        "hashtags": ["#minecraft", "#trappvp", "#minecraftpvp", "#qlinemc", "#fyp"],
    }


def analyze_gameplay_with_gemini(raw_mp4: Path, game_mode: str, user_hint: str = "") -> dict:
    """Gemini Video Vision ile ham Minecraft kaydını izleyip profesyonel kurgu planı (EDL) çıkarır."""
    total_dur = probe_duration(raw_mp4)
    api_key = (os.environ.get("GEMINI_API_KEY") or "").strip()
    if not api_key or api_key.startswith("BURAYA_"):
        print("[Director] GEMINI_API_KEY ayarlı değil -> Otomatik 4-kesitli Pro EDL kullanılıyor...", flush=True)
        return _build_offline_edl(total_dur, game_mode, user_hint)

    try:
        from google.genai import types as genai_types
        client = genai.Client(api_key=api_key, http_options=genai_types.HttpOptions(timeout=45_000))
    except Exception as exc:
        print(f"[Director] Gemini istemcisi başlatılamadı ({str(exc)[:100]}) -> Otomatik Pro EDL kullanılıyor...", flush=True)
        return _build_offline_edl(total_dur, game_mode, user_hint)

    try:
        return _analyze_gameplay_gemini_inner(client, raw_mp4, total_dur, game_mode, user_hint)
    except Exception as exc:
        print(f"[Director] Gemini video analizi atlandı ({str(exc)[:120]}) -> Otomatik Pro EDL kullanılıyor...", flush=True)
        return _build_offline_edl(total_dur, game_mode, user_hint)


def _analyze_gameplay_gemini_inner(client, raw_mp4: Path, total_dur: float, game_mode: str, user_hint: str = "") -> dict:

    with tempfile.TemporaryDirectory(prefix="qlinemc_eye_") as tmp:
        proxy = Path(tmp) / "proxy.mp4"
        make_analysis_proxy(raw_mp4, proxy)

        uploaded = client.files.upload(file=str(proxy))
        for _ in range(20):
            info = client.files.get(name=uploaded.name)
            state = str(getattr(info, "state", "")).upper()
            if "ACTIVE" in state:
                break
            if "FAILED" in state:
                raise RuntimeError("Gemini video yükleme başarısız.")
            time.sleep(1.5)

        prompt = f"""
Sen QLineMC ({game_mode}) Minecraft sunucusunun profesyonel CapCut / @craftavia tarzı viral video yönetmenisin.
Bu ham Minecraft videosunu (toplam süre: {total_dur:.1f} saniye) GÖZÜNLE İZLE.
Ek bağlam / kullanıcı notu: "{user_hint or 'Yok'}"

Görevin:
1. Videoda GERÇEKTEN gördüğün aksiyonu analiz et (zırh, köprü, tuzak, düşme, PvP, ganimet).
2. Hızlı tempolu, izleyiciyi 1 saniye bile sıkmayan 4 ila 5 sahne kesiti (cuts) seç. Her kesit 1.8 - 4.5 saniye arası ve 0.0 - {total_dur:.1f} aralığında olsun.
3. Her kesit için:
   - `motion`: "zoom_in" | "punch_in" | "shake_impact" | "slow_mo_drop" | "wide_reveal"
   - `sfx_cue`: "whoosh" | "trap_boom" | "pvp_hit" | "loot_chime" | "riser" | "glitch"
   - `transition`: "zoomin" | "wipeleft" | "smoothleft" | "fadefast"
   - `impact_flash`: Patlama / tuzak açılma / kritik vuruş anında true, diğerlerinde false
   - `narration_tr`: Hatasız, doğal, akıcı ve enerjik Türkçe seslendirme (yazım hatası yapma!). Toplam replikler 38-58 kelime olsun.
4. `hook_header`: İlk 2 saniyede ekranda parlayacak 2-4 kelimelik BÜYÜK HARF kanca başlığı (örn: "GİZLİ PİSTON TUZAĞI!").
5. Son kesitte mutlaka QLineMC {game_mode} çağrısı olsun.
6. `caption_instagram` içinde KESİNLİKLE link, URL veya noktalı alan adı (play.qlinemc.net / qlinemc.net vb.) OLMASIN!

SADECE geçerli bir JSON objesi döndür:
{{
  "visual_summary": "Videoda gördüğün olayın 1-2 cümlelik Türkçe özeti",
  "title": "Kısa viral başlık",
  "hook": "İlk 2 saniye sözlü kancası",
  "hook_header": "DEV PİSTON TUZAĞI!",
  "badge_sub": "QLINEMC {game_mode.upper()}",
  "canlandirma": false,
  "cuts": [
    {{
      "start_sec": 0.0,
      "end_sec": 3.2,
      "zoom": 1.10,
      "motion": "punch_in",
      "sfx_cue": "whoosh",
      "transition": "zoomin",
      "impact_flash": false,
      "narration_tr": "Full Netherite oyuncu köprüye girdiği an tuzağı hiç fark etmedi!"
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

        valid_motions = {"zoom_in", "punch_in", "shake_impact", "slow_mo_drop", "wide_reveal"}
        valid_sfx = {"whoosh", "trap_boom", "pvp_hit", "loot_chime", "riser", "glitch"}
        valid_trans = {"zoomin", "wipeleft", "smoothleft", "fadefast"}

        safe_cuts = []
        for idx, c in enumerate(plan.get("cuts", [])):
            s = max(0.0, min(total_dur - 0.8, float(c.get("start_sec", 0.0))))
            e = max(s + 1.0, min(total_dur, float(c.get("end_sec", s + 3.0))))
            txt = clean_turkish_script(str(c.get("narration_tr", "")))
            if txt:
                mot = str(c.get("motion", "zoom_in"))
                cue = str(c.get("sfx_cue", "whoosh"))
                trn = str(c.get("transition", "zoomin"))
                safe_cuts.append(
                    {
                        "start_sec": round(s, 2),
                        "end_sec": round(e, 2),
                        "zoom": max(1.04, min(1.24, float(c.get("zoom", 1.10)))),
                        "motion": mot if mot in valid_motions else ("shake_impact" if c.get("impact_flash") else "zoom_in"),
                        "sfx_cue": cue if cue in valid_sfx else ("trap_boom" if c.get("impact_flash") else "whoosh"),
                        "transition": trn if trn in valid_trans else "zoomin",
                        "impact_flash": bool(c.get("impact_flash", False)),
                        "narration_tr": txt,
                    }
                )
        if not safe_cuts:
            safe_cuts = [
                {
                    "start_sec": 0.0,
                    "end_sec": min(total_dur, 4.5),
                    "zoom": 1.12,
                    "motion": "punch_in",
                    "sfx_cue": "whoosh",
                    "transition": "zoomin",
                    "impact_flash": False,
                    "narration_tr": "Full Netherite oyuncu köprüden koştu, gizli tuzağı fark etmedi bile!",
                },
                {
                    "start_sec": min(total_dur * 0.3, max(0.0, total_dur - 4.0)),
                    "end_sec": min(total_dur * 0.7, total_dur),
                    "zoom": 1.18,
                    "motion": "shake_impact",
                    "sfx_cue": "trap_boom",
                    "transition": "fadefast",
                    "impact_flash": True,
                    "narration_tr": "Piston tuzağı patladı ve tam otuz blok aşağıya çakıldı!",
                },
                {
                    "start_sec": min(total_dur * 0.65, max(0.0, total_dur - 3.0)),
                    "end_sec": total_dur,
                    "zoom": 1.08,
                    "motion": "wide_reveal",
                    "sfx_cue": "loot_chime",
                    "transition": "smoothleft",
                    "impact_flash": False,
                    "narration_tr": "Ganimetler bizim! Sen de QLineMC TrapPvP arenasına hemen katıl!",
                },
            ]
        # En az bir climax kesitinde impact_flash & shake olsun
        if not any(c["impact_flash"] for c in safe_cuts) and len(safe_cuts) >= 2:
            mid = len(safe_cuts) // 2
            safe_cuts[mid]["impact_flash"] = True
            safe_cuts[mid]["motion"] = "shake_impact"
            safe_cuts[mid]["sfx_cue"] = "trap_boom"

        plan["cuts"] = safe_cuts
        plan["caption_instagram"] = sanitize_instagram_caption(plan.get("caption_instagram", ""))
        plan["hook_header"] = str(plan.get("hook_header") or plan.get("title") or "QLINEMC TRAPPVP").upper()[:28]
        return plan


def cut_and_edit_segment(
    raw_mp4: Path,
    out_mp4: Path,
    start_sec: float,
    end_sec: float,
    target_dur: float,
    zoom: float = 1.10,
    motion: str = "zoom_in",
    impact_flash: bool = False,
) -> None:
    """
    Ham kesiti CapCut tarzı hareketli kamera + renk derecelendirme + vignette +
    sarsıntı/flash efektleriyle 1080x1920 30fps sinematik segmente dönüştürür.
    """
    src_dur = max(0.8, end_sec - start_sec)
    # slow_mo_drop kesitinde düşüş anını hafif yavaşlat
    if motion == "slow_mo_drop":
        pts_ratio = max(1.05, min(1.75, target_dur / src_dur))
    else:
        pts_ratio = max(0.62, min(1.55, target_dur / src_dur))

    # Hareketli crop ve sarsıntı için güvenlik paylı büyütme (1248x2218 civarı)
    base_scale = max(1.14, min(1.26, zoom + 0.08))
    sw = int(1080 * base_scale)
    sh = int(1920 * base_scale)
    sw += sw % 2
    sh += sh % 2
    mx = max(4, (sw - 1080) // 2)
    my = max(4, (sh - 1920) // 2)
    dur_safe = max(0.5, target_dur)

    if motion == "shake_impact":
        # İlk 0.9 sn güçlü sönümlü kamera sarsıntısı + hafif yukarı pan
        cx = f"max(0,min({sw-1080},{mx}+round(exp(-t*3.8)*sin(t*46)*{min(32, mx-2)})))"
        cy = f"max(0,min({sh-1920},{my}+round(exp(-t*3.8)*cos(t*52)*{min(36, my-2)})))"
    elif motion == "punch_in":
        # Dinamik içeri doğru agresif odaklanma + hafif sağ-sol hareket
        cx = f"max(0,min({sw-1080},{mx}+round(sin(t*2.1)*{min(24, mx-2)})))"
        cy = f"max(0,min({sh-1920},{my}-round((t/{dur_safe:.2f})*{min(42, my-2)})))"
    elif motion == "wide_reveal":
        # Soldan sağa akıcı sinematik kaydırma
        cx = f"max(0,min({sw-1080},round({mx*0.4}+({mx*1.2})*(t/{dur_safe:.2f}))))"
        cy = f"max(0,min({sh-1920},{my}))"
    else:
        # zoom_in / slow_mo_drop: yumuşak sinematik dikey takip
        cx = f"max(0,min({sw-1080},{mx}+round(sin(t*1.4)*{min(16, mx-2)})))"
        cy = f"max(0,min({sh-1920},round({my*1.25}-({my*0.5})*(t/{dur_safe:.2f}))))"

    filters = [
        f"setpts={pts_ratio:.4f}*PTS",
        f"scale={sw}:{sh}:force_original_aspect_ratio=increase:flags=lanczos",
        f"crop=1080:1920:'{cx}':'{cy}'",
        "setsar=1",
        "fps=30",
        "eq=contrast=1.10:saturation=1.20:brightness=0.015",
        "unsharp=5:5:0.70:3:3:0.0",
        "vignette=PI/6",
    ]
    if impact_flash:
        filters.append("fade=t=in:st=0:d=0.16:color=white")

    cmd = [
        "ffmpeg", "-y", "-threads", _read_adaptive_threads(),
        "-ss", f"{start_sec:.2f}",
        "-t", f"{src_dur:.2f}",
        "-i", str(raw_mp4),
        "-an",
        "-vf", ",".join(filters),
        "-t", f"{target_dur:.2f}",
        "-c:v", "libx264", "-preset", "veryfast",
        "-x264-params", "rc-lookahead=8:ref=1:bframes=0",
        "-crf", "19", "-pix_fmt", "yuv420p",
        str(out_mp4),
    ]
    proc = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"Kesit kurgu hatası: {proc.stderr[-700:]}")


def merge_segments_with_xfade(seg_files: list[Path], seg_durs: list[float], transitions: list[str], out_mp4: Path, fade_dur: float = 0.16) -> Path:
    """Kesitleri hızlı viral xfade geçişleriyle (zoomin/wipeleft/smoothleft/fadefast) birleştirir."""
    if len(seg_files) == 1:
        subprocess.run(["ffmpeg", "-y", "-i", str(seg_files[0]), "-c", "copy", str(out_mp4)], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return out_mp4

    inputs = []
    for f in seg_files:
        inputs.extend(["-i", str(f)])

    fc_parts = []
    prev_lbl = "[0:v]"
    timeline = seg_durs[0]
    for i in range(1, len(seg_files)):
        tr = transitions[i] if i < len(transitions) else "zoomin"
        offset = max(0.2, timeline - fade_dur)
        out_lbl = "[vxf]" if i == len(seg_files) - 1 else f"[vx{i}]"
        fc_parts.append(f"{prev_lbl}[{i}:v]xfade=transition={tr}:duration={fade_dur:.2f}:offset={offset:.3f}{out_lbl}")
        prev_lbl = out_lbl
        timeline = offset + seg_durs[i]

    cmd = [
        "ffmpeg", "-y", "-threads", _read_adaptive_threads(),
        *inputs,
        "-filter_complex", ";".join(fc_parts),
        "-map", "[vxf]",
        "-c:v", "libx264", "-preset", "veryfast",
        "-x264-params", "rc-lookahead=8:ref=1:bframes=0",
        "-crf", "19", "-pix_fmt", "yuv420p",
        str(out_mp4),
    ]
    proc = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    if proc.returncode != 0:
        # xfade herhangi bir nedenle başarısız olursa güvenli concat fallback
        concat_txt = out_mp4.parent / "concat_fallback.txt"
        concat_txt.write_text("\n".join(f"file '{p.as_posix()}'" for p in seg_files) + "\n", encoding="utf-8")
        subprocess.run(
            ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_txt), "-c", "copy", str(out_mp4)],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    return out_mp4


def build_viral_sfx_events(cuts: list[dict], cut_starts: list[float], total_dur: float) -> list[dict]:
    """
    Kulak yormayan, profesyonel yayın dengeli SFX zaman çizelgesi:
    Her önemli ana en fazla 1 temiz efekt (patlayan 3-katmanlı çakışma YOK!).
    """
    events = [
        {"time": 0.05, "sfx": "whoosh", "vol": 0.55},
    ]
    whoosh_cycle = ["swipe", "fast_swipe", "whoosh"]
    for idx, (cut, t_start) in enumerate(zip(cuts, cut_starts)):
        cue = cut.get("sfx_cue", "whoosh")
        if cue == "trap_boom" or cut.get("impact_flash"):
            # Temiz tek darbe: gerçek Minecraft piston + çok yumuşak sub dokunuşu
            events.append({"time": t_start, "sfx": "mc_piston", "vol": 0.80})
            events.append({"time": t_start + 0.06, "sfx": "sub_boom", "vol": 0.55})
        elif cue == "pvp_hit":
            events.append({"time": t_start + 0.08, "sfx": "mc_hit", "vol": 0.72})
        elif cue == "loot_chime":
            events.append({"time": t_start + 0.08, "sfx": "mc_orb", "vol": 0.65})
            events.append({"time": t_start + 0.25, "sfx": "chime", "vol": 0.45})
        elif cue == "glitch":
            events.append({"time": t_start, "sfx": "glitch", "vol": 0.48})
        elif idx > 0:
            events.append({"time": max(0.0, t_start - 0.12), "sfx": whoosh_cycle[idx % len(whoosh_cycle)], "vol": 0.50})

    # Yumuşak kapanış chime (asla kulak patlatan totem.ogg değil!)
    events.append({"time": max(0.5, total_dur - 0.85), "sfx": "mc_pling", "vol": 0.55})
    return events


def direct_and_edit(
    raw_mp4: Path,
    output_mp4: Path,
    game_mode: str = "TrapPvP",
    voice_preset: str = "enerjik_erkek",
    user_hint: str = "",
    server_ip: str = "play.qlinemc.net",
) -> dict:
    output_mp4.parent.mkdir(parents=True, exist_ok=True)

    # 0. Gerçek SFX & Müzik paketlerinin hazır olduğundan emin ol!
    pack_info = ensure_sfx_packs(force=False)
    print(
        f"[0/5] Ses paketleri hazır: {pack_info['viral_sfx_count']} CC0 Viral SFX + "
        f"{pack_info['minecraft_sfx_count']} Gerçek Minecraft SFX + {pack_info['music_tracks_count']} Müzik",
        flush=True,
    )

    print(f"[1/5] AI Yönetmen Gözü videoyu izliyor: {raw_mp4.name} ...", flush=True)
    plan = analyze_gameplay_with_gemini(raw_mp4, game_mode=game_mode, user_hint=user_hint)
    print(f"      Görülen olay: {plan.get('visual_summary', '')}", flush=True)
    print(f"      Seçilen kesit sayısı: {len(plan['cuts'])} | Kanca: {plan.get('hook_header')}", flush=True)

    with tempfile.TemporaryDirectory(prefix="qlinemc_director_") as tmp:
        tmp_dir = Path(tmp)
        full_narration = clean_turkish_script(" ".join(c["narration_tr"] for c in plan["cuts"]))

        # 2. Gemini 3.8 Flash TTS ile stüdyo Türkçe seslendirme
        print("[2/5] Gemini 3.8 Flash TTS ile duygulu Türkçe anlatım üretiliyor...", flush=True)
        voice_wav = tmp_dir / "voice.wav"
        tts_meta = synthesize_gemini_tts(full_narration, voice_wav, voice_preset=voice_preset)
        total_dur = tts_meta["duration"] + 0.75

        # 3. Kelime zamanlaması & ASS altyazı
        print("[3/5] Kinetik sarı vurgulu altyazı hizalanıyor...", flush=True)
        words = extract_word_timestamps(voice_wav, full_narration, tts_meta["duration"])
        sub_ass = tmp_dir / "subs.ass"
        write_craftavia_ass(words, sub_ass, group_size=3)

        # 4. Her kesiti hareketli kamera + sarsıntı/flash + xfade geçişleriyle kurgula!
        print("[4/5] Pro Viral Kurgu: hareketli kamera, shake/flash ve xfade geçişleri işleniyor...", flush=True)
        fade_dur = 0.16
        char_counts = [max(10, len(c["narration_tr"])) for c in plan["cuts"]]
        total_chars = sum(char_counts)
        extra_overlap = fade_dur * max(0, len(plan["cuts"]) - 1)
        seg_files = []
        seg_durs = []
        transitions = []
        cut_starts = []
        acc = 0.0

        for idx, (cut, ch_n) in enumerate(zip(plan["cuts"], char_counts)):
            base_dur = (total_dur + extra_overlap) * (ch_n / total_chars)
            seg_dur = max(1.15, base_dur)
            seg_out = tmp_dir / f"seg_{idx+1}.mp4"
            cut_and_edit_segment(
                raw_mp4,
                seg_out,
                cut["start_sec"],
                cut["end_sec"],
                seg_dur,
                zoom=cut["zoom"],
                motion=cut.get("motion", "zoom_in"),
                impact_flash=bool(cut.get("impact_flash", False)),
            )
            seg_files.append(seg_out)
            seg_durs.append(seg_dur)
            transitions.append(cut.get("transition", "zoomin"))
            cut_starts.append(acc)
            acc += max(0.3, seg_dur - fade_dur)

        merged_vid = tmp_dir / "merged_xfade.mp4"
        merge_segments_with_xfade(seg_files, seg_durs, transitions, merged_vid, fade_dur=fade_dur)

        # 5. 2 Aşamalı Marka Katmanı (İlk 2.4sn Hook Banner'lı + Sonrası Temiz Logo) + 3 Kanallı Ses Miksi!
        print("[5/5] 3 Kanallı Ses Miksi (Broadcast Ses + Sidechain TrapPvP Beat + Gerçek SFX) renderlanıyor...", flush=True)
        overlay_hook = tmp_dir / "overlay_hook.png"
        overlay_main = tmp_dir / "overlay_main.png"
        create_craftavia_pro_overlay(
            overlay_hook,
            badge_top=plan.get("badge_sub") or f"QLINEMC {game_mode.upper()}",
            server_ip=server_ip,
            hook_header=plan.get("hook_header") or "",
            canlandirma=bool(plan.get("canlandirma", False)),
        )
        create_craftavia_pro_overlay(
            overlay_main,
            badge_top=plan.get("badge_sub") or f"QLINEMC {game_mode.upper()}",
            server_ip=server_ip,
            hook_header="",
            canlandirma=bool(plan.get("canlandirma", False)),
        )

        sfx_events = build_viral_sfx_events(plan["cuts"], cut_starts, total_dur)
        sfx_wav = tmp_dir / "sfx_layer.wav"
        build_sfx_track(sfx_events, duration=total_dur + 0.5, out_wav=sfx_wav)

        bgm_file = get_preferred_bgm(game_mode)

        ass_esc = escape_ass_path(sub_ass)
        fc = (
            # İlk 2.4 sn kanca başlığı + logo, sonrası temiz logo + sarı kinetik altyazı
            "[0:v][1:v]overlay=0:0:enable='lt(t,2.4)'[vh];"
            "[vh][2:v]overlay=0:0:enable='gte(t,2.4)'[branded];"
            f"[branded]ass='{ass_esc}'[vout];"
            # Kanal 1: Temiz Broadcast Türkçe Seslendirme (başrol)
            f"[3:a]{VOICE_CLEAN_FILTER},asplit=2[voice_mix][voice_sc];"
            # Kanal 2: Yumuşak, kulak yormayan BGM yatağı (konuşurken otomatik -6 dB kısılır!)
            "[4:a]aresample=44100,aformat=channel_layouts=stereo,lowpass=f=4200,volume=0.14[bgm_raw];"
            "[bgm_raw][voice_sc]sidechaincompress=threshold=0.02:ratio=5:attack=20:release=280[bgm_ducked];"
            # Kanal 3: Peak-normalize edilmiş yumuşak SFX vurguları
            "[5:a]aresample=44100,aformat=channel_layouts=stereo,volume=0.55[sfx_mix];"
            # Master Yayın Loudness: -16 LUFS / -2.0 dBTP (SIFIR clipping!)
            "[voice_mix][bgm_ducked][sfx_mix]amix=inputs=3:duration=first:dropout_transition=2:normalize=0,"
            f"{MASTER_LOUDNORM_FILTER}[aout]"
        )
        cmd = [
            "ffmpeg", "-y", "-threads", _read_adaptive_threads(),
            "-stream_loop", "-1", "-i", str(merged_vid),
            "-i", str(overlay_hook),
            "-i", str(overlay_main),
            "-i", str(voice_wav),
            "-stream_loop", "-1", "-i", str(bgm_file),
            "-i", str(sfx_wav),
            "-filter_complex", fc,
            "-map", "[vout]", "-map", "[aout]",
            "-t", f"{total_dur:.2f}",
            "-c:v", "libx264", "-preset", "veryfast",
            "-x264-params", "rc-lookahead=8:ref=1:bframes=0",
            "-b:v", "5000k", "-maxrate", "6500k", "-bufsize", "10000k",
            "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart",
            str(output_mp4),
        ]
        proc = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
        if proc.returncode != 0:
            raise RuntimeError(f"Final kurgu hatası: {proc.stderr[-900:]}")

        return {
            "ok": True,
            "output_path": str(output_mp4.resolve()),
            "duration": round(total_dur, 2),
            "resolution": "1080x1920",
            "editor_version": "ai_director_v2_pro_sfx",
            "sfx_events_placed": len(sfx_events),
            "bgm_track": bgm_file.name,
            "audio_packs": {
                "viral_sfx": pack_info["viral_sfx_count"],
                "minecraft_sfx": pack_info["minecraft_sfx_count"],
                "source_repo": pack_info["source_repo"],
            },
            "plan": plan,
            "tts": tts_meta,
            "word_count": len(words),
        }


def main():
    parser = argparse.ArgumentParser(description="QLineMC AI Yönetmen Gözü v2.0 (Pro Viral Kurgu + SFX Paketi)")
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
