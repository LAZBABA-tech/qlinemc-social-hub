#!/usr/bin/env python3
"""
Minecraft Gameplay / Sesli Kayıt için Faster-Whisper Kelime Zamanlı ASS Altyazı Aracı.
Kendi sesinizle kaydettiğiniz Minecraft kliplerini otomatik deşifre edip
@craftavia tarzı sarı kelime vurgulu ASS altyazıya çevirir.
"""

import argparse
import json
import sys
from pathlib import Path

from faster_whisper import WhisperModel
from tts_subtitles import write_craftavia_ass


def transcribe_to_ass(input_media: Path, ass_out: Path, model_size: str = "small", language: str = "tr") -> dict:
    model = WhisperModel(model_size, device="cpu", compute_type="int8")
    segments, info = model.transcribe(str(input_media), language=language, word_timestamps=True)
    words = []
    for seg in segments:
        if seg.words:
            for w in seg.words:
                txt = (w.word or "").strip()
                if txt:
                    words.append({"text": txt, "start": float(w.start), "end": float(w.end)})
    write_craftavia_ass(words, ass_out, group_size=3)
    return {
        "input": str(input_media),
        "ass_out": str(ass_out),
        "language": info.language,
        "duration": round(info.duration, 2),
        "word_count": len(words),
    }


def main():
    parser = argparse.ArgumentParser(description="Faster-Whisper -> QLineMC Kinetik ASS Altyazı")
    parser.add_argument("--input", required=True, help="Giriş MP4/MP3/WAV dosyası")
    parser.add_argument("--ass-out", required=True, help="Çıktı ASS altyazı yolu")
    parser.add_argument("--model", default="small", help="tiny | base | small | medium")
    parser.add_argument("--lang", default="tr")
    args = parser.parse_args()

    meta = transcribe_to_ass(Path(args.input), Path(args.ass_out), args.model, args.lang)
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(meta, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
