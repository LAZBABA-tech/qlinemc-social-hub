#!/usr/bin/env python3
"""
QLineMC Türkçe AI Seslendirme (Edge-TTS) ve @craftavia Tarzı
Kelime Vurgulu Sarı/Beyaz Kinetik ASS Altyazı Motoru.
"""

import argparse
import asyncio
import json
import re
import subprocess
import sys
from pathlib import Path

import edge_tts

DEFAULT_VOICES = {
    "male": "tr-TR-AhmetNeural",
    "female": "tr-TR-EmelNeural",
}


def format_ass_time(seconds: float) -> str:
    seconds = max(0.0, seconds)
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = int(seconds % 60)
    cs = int(round((seconds - int(seconds)) * 100))
    if cs >= 100:
        cs = 99
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def probe_duration(audio_path: Path) -> float:
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        str(audio_path),
    ]
    out = subprocess.check_output(cmd, text=True).strip()
    return float(out)


def turkish_upper(text: str) -> str:
    return (
        text.replace("i", "İ")
        .replace("ı", "I")
        .upper()
    )


def build_estimated_words(text: str, total_duration: float) -> list[dict]:
    words = [w for w in re.split(r"\s+", text.strip()) if w]
    if not words:
        return []
    weights = [max(2, len(re.sub(r"[^\wçğıöşüÇĞİÖŞÜ]", "", w))) for w in words]
    total_w = sum(weights)
    usable = max(0.5, total_duration - 0.15)
    t = 0.05
    result = []
    for word, w in zip(words, weights):
        dur = usable * (w / total_w)
        result.append({"text": word, "start": t, "end": t + dur})
        t += dur
    return result


def write_craftavia_ass(words: list[dict], ass_path: Path, group_size: int = 3) -> None:
    """
    @craftavia tarzı: alt-orta hizalı, büyük kalın büyük harf sans-serif,
    kalın siyah kontur, konuşulan kelime parlak altın sarısı (&H0000D7FF),
    diğer kelimeler beyaz (&H00FFFFFF).
    """
    header = """[Script Info]
Title: QLineMC Kinetic Subtitles
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Arial Black,74,&H00FFFFFF,&H0000D7FF,&H00000000,&H80000000,-1,0,0,0,100,100,1,0,1,7,3,2,70,70,380,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = [header.strip()]

    groups = [words[i : i + group_size] for i in range(0, len(words), group_size)]
    for group in groups:
        for idx, active in enumerate(group):
            start_ts = format_ass_time(active["start"])
            end_ts = format_ass_time(max(active["end"], active["start"] + 0.08))
            rendered = []
            for j, item in enumerate(group):
                token = turkish_upper(item["text"]).replace("{", "").replace("}", "")
                if j == idx:
                    rendered.append(r"{\c&H0000E5FF&\fscx108\fscy108}" + token + r"{\c&H00FFFFFF&\fscx100\fscy100}")
                else:
                    rendered.append(token)
            text_line = " ".join(rendered)
            lines.append(f"Dialogue: 0,{start_ts},{end_ts},Default,,0,0,0,,{text_line}")

    ass_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


async def synthesize(text: str, voice: str, rate: str, audio_path: Path, ass_path: Path) -> dict:
    communicate = edge_tts.Communicate(text=text, voice=voice, rate=rate, boundary="WordBoundary")
    word_events = []
    with audio_path.open("wb") as f:
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                f.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                start_s = chunk["offset"] / 10_000_000.0
                dur_s = chunk["duration"] / 10_000_000.0
                word_events.append(
                    {
                        "text": chunk["text"],
                        "start": start_s,
                        "end": start_s + dur_s,
                    }
                )

    duration = probe_duration(audio_path)
    if not word_events:
        word_events = build_estimated_words(text, duration)

    write_craftavia_ass(word_events, ass_path, group_size=3)
    return {
        "audio_path": str(audio_path),
        "ass_path": str(ass_path),
        "duration": round(duration, 2),
        "word_count": len(word_events),
        "voice": voice,
        "word_boundary_exact": len(word_events) > 0,
    }


def main():
    parser = argparse.ArgumentParser(description="QLineMC TTS + Kinetik Altyazı Üretici")
    parser.add_argument("--text", required=True, help="Seslendirilecek Türkçe metin")
    parser.add_argument("--voice", default="male", help="male | female | tam edge-tts ses adı")
    parser.add_argument("--rate", default="+10%", help="Konuşma hızı (örn. +10%)")
    parser.add_argument("--audio-out", required=True, help="Çıktı MP3 yolu")
    parser.add_argument("--ass-out", required=True, help="Çıktı ASS altyazı yolu")
    args = parser.parse_args()

    voice = DEFAULT_VOICES.get(args.voice, args.voice)
    audio_path = Path(args.audio_out)
    ass_path = Path(args.ass_out)
    audio_path.parent.mkdir(parents=True, exist_ok=True)
    ass_path.parent.mkdir(parents=True, exist_ok=True)

    meta = asyncio.run(synthesize(args.text, voice, args.rate, audio_path, ass_path))
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(meta, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
